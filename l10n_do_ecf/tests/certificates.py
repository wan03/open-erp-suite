"""Self-signed test certificates, generated at test time (standards/testing.md §6).

Every value is fictional: the subject serialNumber is the spec's test cédula.
"""

import datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

PASSWORD = "prueba"


def make_certificate(
    serial_number="00100000001",
    common_name="Prueba Ficticia SRL",
    not_before=datetime.datetime(2025, 1, 1),
    not_after=datetime.datetime(2030, 1, 1),
    with_serial=True,
):
    """Return (pkcs12 bytes, private key, certificate)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attributes = [x509.NameAttribute(NameOID.COMMON_NAME, common_name)]
    if with_serial:
        attributes.append(x509.NameAttribute(NameOID.SERIAL_NUMBER, serial_number))
    name = x509.Name(attributes)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .sign(key, hashes.SHA256())
    )
    data = pkcs12.serialize_key_and_certificates(
        b"prueba",
        key,
        certificate,
        None,
        serialization.BestAvailableEncryption(PASSWORD.encode()),
    )
    return data, key, certificate
