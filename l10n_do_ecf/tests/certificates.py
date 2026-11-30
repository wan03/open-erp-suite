"""Test certificates and test CAs, generated at test time (standards/testing.md §6).

Every value is fictional: the subject serialNumber is the spec's test cédula, or a
fictional RNC for buyers.
"""

import datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

PASSWORD = "prueba"


def make_ca(
    common_name="CA Ficticia de Prueba",
    not_before=datetime.datetime(2025, 1, 1),
    not_after=datetime.datetime(2035, 1, 1),
    issuer=None,
):
    """Return (private key, certificate) of a test certification authority: a
    self-signed root, or an intermediate CA when `issuer` is (key, certificate)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    issuer_key, issuer_certificate = issuer or (key, None)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer_certificate.subject if issuer_certificate else name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(issuer_key, hashes.SHA256())
    )
    return key, certificate


def make_certificate(
    serial_number="00100000001",
    common_name="Prueba Ficticia SRL",
    not_before=datetime.datetime(2025, 1, 1),
    not_after=datetime.datetime(2030, 1, 1),
    with_serial=True,
    issuer=None,
):
    """Return (pkcs12 bytes, private key, certificate).

    :param issuer: (key, certificate) of the CA that signs the certificate; by
        default it is self-signed. A CA-issued certificate is an end entity
        (basicConstraints CA false), as accredited CAs issue them.
    """
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attributes = [x509.NameAttribute(NameOID.COMMON_NAME, common_name)]
    if with_serial:
        attributes.append(x509.NameAttribute(NameOID.SERIAL_NUMBER, serial_number))
    name = x509.Name(attributes)
    issuer_key, issuer_certificate = issuer or (key, None)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer_certificate.subject if issuer_certificate else name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
    )
    if issuer:
        builder = builder.add_extension(
            x509.BasicConstraints(ca=False, path_length=None), critical=True
        )
    certificate = builder.sign(issuer_key, hashes.SHA256())
    data = pkcs12.serialize_key_and_certificates(
        b"prueba",
        key,
        certificate,
        None,
        serialization.BestAvailableEncryption(PASSWORD.encode()),
    )
    return data, key, certificate
