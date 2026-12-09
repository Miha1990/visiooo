from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
from unittest.mock import patch, MagicMock
from urllib.error import URLError, HTTPError

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings

from cards.max_bot import ssl_context, network_error


def certificates():
    now = datetime.now(timezone.utc)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Isolated MAX TLS test CA')])
    ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
          .not_valid_after(now + timedelta(days=1)).add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
              data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
              encipher_only=False, decipher_only=False), critical=True).sign(ca_key, hashes.SHA256()))
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')]))
            .issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    return ca.public_bytes(serialization.Encoding.PEM), leaf.public_bytes(serialization.Encoding.PEM), key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def handshake(client_context, server_context, hostname='localhost'):
    incoming, outgoing, server_in, server_out = [ssl.MemoryBIO() for _ in range(4)]
    client = client_context.wrap_bio(incoming, outgoing, server_hostname=hostname)
    server = server_context.wrap_bio(server_in, server_out, server_side=True)
    for _ in range(30):
        try:
            client.do_handshake()
            return
        except ssl.SSLWantReadError:
            pass
        server_in.write(outgoing.read())
        try:
            server.do_handshake()
        except ssl.SSLWantReadError:
            pass
        incoming.write(server_out.read())
    raise AssertionError('TLS handshake did not finish')


class MaxTlsTests(SimpleTestCase):
    def test_scoped_ca_fixes_chain_validation_and_preserves_hostname_checks(self):
        ca, leaf, key = certificates()
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder/'ca.crt').write_bytes(ca)
            (folder/'server.crt').write_bytes(leaf)
            (folder/'server.key').write_bytes(key)
            server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server.load_cert_chain(folder/'server.crt', folder/'server.key')
            with self.assertRaises(ssl.SSLCertVerificationError):
                handshake(ssl.create_default_context(), server)
            with override_settings(MAX_API_CA_BUNDLE=str(folder/'ca.crt')):
                context = ssl_context()
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                self.assertTrue(context.check_hostname)
                handshake(context, server)
                with self.assertRaises(ssl.SSLCertVerificationError):
                    handshake(context, server, 'wrong-host.invalid')
            # Loading the additional CA never changes Python's global/default trust.
            with self.assertRaises(ssl.SSLCertVerificationError):
                handshake(ssl.create_default_context(), server)

    def test_tls_and_connection_errors_have_distinct_safe_codes(self):
        for error, code in [(URLError(ssl.SSLCertVerificationError(1, 'secret detail')), 'tls_certificate'),
                            (URLError(TimeoutError('secret detail')), 'max_timeout'),
                            (URLError('secret detail'), 'max_connection')]:
            result = network_error(error)
            self.assertEqual(result.code, code)
            self.assertNotIn('secret detail', str(result))

    @override_settings(MAX_API_CA_BUNDLE='missing-ca-file.crt')
    def test_missing_custom_bundle_reports_configuration_error(self):
        from cards.max_bot import MaxError
        with self.assertRaises(MaxError) as caught:
            ssl_context()
        self.assertEqual(caught.exception.code, 'ca_bundle_invalid')

    @patch('cards.management.commands.check_max.build_opener')
    def test_read_only_probe_accepts_unauthorized_response_without_token(self, opener):
        opener.return_value.open.side_effect = HTTPError('https://api', 401, 'unauthorized', {}, None)
        output = StringIO()
        call_command('check_max', without_token=True, stdout=output)
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.get_method(), 'GET')
        self.assertFalse(request.has_header('Authorization'))
        self.assertIn('HTTPS MAX: OK', output.getvalue())

    @override_settings(MAX_BOT_TOKEN='private-test-token', MAX_BOT_USERNAME='TestBot')
    @patch('cards.management.commands.check_max.build_opener')
    def test_probe_validates_bot_without_exposing_credentials(self, opener):
        response = MagicMock()
        response.read.return_value = b'{"is_bot":true,"username":"TestBot"}'
        opener.return_value.open.return_value.__enter__.return_value = response
        output = StringIO()
        call_command('check_max', stdout=output)
        self.assertIn('Настройки бота: OK', output.getvalue())
        self.assertNotIn('private-test-token', output.getvalue())
        response.read.return_value = b'{"is_bot":true,"username":"AnotherBot"}'
        with self.assertRaises(CommandError):
            call_command('check_max', stdout=output)
