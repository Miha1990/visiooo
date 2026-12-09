import hashlib
import importlib.util
from io import BytesIO
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('install_max_ca', Path(__file__).parents[1] / 'install_max_ca.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class MaxCaInstallerTests(unittest.TestCase):
    def setUp(self):
        # Use a public CA from the runtime trust store as test input, never a secret.
        der = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
        self.pem = ssl.DER_cert_to_PEM_cert(der).encode('ascii')
        self.pin = hashlib.sha256(der).hexdigest()

    def test_accepts_exact_certificate_and_rejects_unexpected_or_oversized_input(self):
        self.assertIn('BEGIN CERTIFICATE', installer.checked_certificate(self.pem, {self.pin}))
        for raw, pins in [(self.pem, {'0' * 64}), (self.pem * 2, {self.pin}), (b'x' * 32769, {self.pin}),
                          (b'<html>unavailable</html>', {self.pin})]:
            with self.subTest(length=len(raw)), self.assertRaises(ValueError):
                installer.checked_certificate(raw, pins)

    def test_downloads_only_official_files_and_publishes_complete_bundle(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'certs' / 'bundle.crt'
            with patch.object(installer, 'CERTIFICATES', {'one.crt': {self.pin}, 'two.crt': {self.pin}}), \
                 patch.object(installer, 'urlopen', side_effect=[BytesIO(self.pem), BytesIO(self.pem)]) as download:
                installer.install(target)
            self.assertEqual(target.read_bytes().count(b'BEGIN CERTIFICATE'), 2)
            self.assertEqual([call.args[0] for call in download.call_args_list], [installer.SOURCE+'one.crt', installer.SOURCE+'two.crt'])

    def test_failed_pin_check_preserves_existing_bundle(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'bundle.crt'
            target.write_bytes(b'previous bundle')
            with patch.object(installer, 'CERTIFICATES', {'one.crt': {self.pin}, 'two.crt': {'0' * 64}}), \
                 patch.object(installer, 'urlopen', side_effect=[BytesIO(self.pem), BytesIO(self.pem)]), self.assertRaises(ValueError):
                installer.install(target)
            self.assertEqual(target.read_bytes(), b'previous bundle')
