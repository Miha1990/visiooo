"""Build-time MAX-only CA bundle from the official Gosuslugi HTTPS download."""
import argparse
import hashlib
from pathlib import Path
import ssl
from urllib.request import urlopen


SOURCE = 'https://gu-st.ru/content/lending/'
# DER SHA-256, independent of PEM whitespace. A rotated certificate requires review.
CERTIFICATES = {
    'russian_trusted_root_ca_pem.crt': {
        'd26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31',
    },
    'russian_trusted_sub_ca_pem.crt': {
        'bbbde2103e790b999ec62bd03cf625a5a2e7c316e10afe6a490eedead8b3fd9b',
        '2155785036c900dbb5f1bb2a1569c80c55595bd6bf94867a29bbddbc7d88a3f2',
    },
}


def checked_certificate(raw, allowed):
    if len(raw) > 32768 or raw.count(b'-----BEGIN CERTIFICATE-----') != 1:
        raise ValueError('Unexpected MAX CA certificate response')
    pem = raw.decode('ascii').strip() + '\n'
    der = ssl.PEM_cert_to_DER_cert(pem)
    fingerprint = hashlib.sha256(der).hexdigest()
    if fingerprint not in allowed:
        raise ValueError('MAX CA fingerprint changed; review the official certificate before updating the pin')
    ssl.create_default_context().load_verify_locations(cadata=pem)
    return pem


def install(output):
    certificates = []
    for name, allowed in CERTIFICATES.items():
        with urlopen(SOURCE + name, timeout=30) as response:
            raw = response.read(32769)
        certificates.append(checked_certificate(raw, allowed))
    # Do not publish a partial bundle if either download or fingerprint check fails.
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(certificates), encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    install(parser.parse_args().output)
    print('Installed verified CA bundle for MAX API only; system trust store unchanged.')
