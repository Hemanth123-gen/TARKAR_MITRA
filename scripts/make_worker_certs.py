"""Creates the private certificate authority (CA) for the AI worker link, and one client certificate per laptop.

    backend/.venv/Scripts/python scripts/make_worker_certs.py              # CA (once) + laptop certificate
    backend/.venv/Scripts/python scripts/make_worker_certs.py --name gpu2  # another worker later

Writes (all git-ignored):
    secrets/worker-pki/ca.key            CA private key   - never leaves this laptop
    secrets/worker-pki/ca.crt            CA certificate   - public; Caddy uses it to check workers
    infra/caddy/worker-ca.crt            copy of ca.crt that Caddy mounts (uploaded by deploy.sh)
    ai-worker/certs/<name>.crt / .key    the worker's client certificate + key (stays on the laptop)
Nothing secret is printed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

ROOT = Path(__file__).resolve().parents[1]
PKI = ROOT / "secrets" / "worker-pki"
CADDY_CA = ROOT / "infra" / "caddy" / "worker-ca.crt"
WORKER_CERTS = ROOT / "ai-worker" / "certs"


def _write_key(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    os.chmod(path, 0o600)


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Takrar Mitra"),
                      x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def ensure_ca() -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
    PKI.mkdir(parents=True, exist_ok=True)
    key_path, crt_path = PKI / "ca.key", PKI / "ca.crt"
    if key_path.exists() and crt_path.exists():
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        return key, x509.load_pem_x509_certificate(crt_path.read_bytes())
    key = ec.generate_private_key(ec.SECP384R1())
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(_name("Takrar Mitra Worker CA")).issuer_name(
        _name("Takrar Mitra Worker CA")).public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                     crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA384()))
    _write_key(key_path, key)
    crt_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print("created CA:", crt_path.relative_to(ROOT))
    return key, cert


def issue(name: str, ca_key, ca_cert: x509.Certificate) -> Path:
    WORKER_CERTS.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP384R1())
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(_name(name)).issuer_name(ca_cert.subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=90))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA384()))
    _write_key(WORKER_CERTS / f"{name}.key", key)
    crt = WORKER_CERTS / f"{name}.crt"
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print("issued client certificate:", crt.relative_to(ROOT), "(valid 90 days)")
    return crt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="worker", help="certificate file name for this worker")
    args = parser.parse_args()
    ca_key, ca_cert = ensure_ca()
    shutil.copyfile(PKI / "ca.crt", CADDY_CA)
    if not (WORKER_CERTS / f"{args.name}.crt").exists():
        issue(args.name, ca_key, ca_cert)
    else:
        print("client certificate already exists:", (WORKER_CERTS / f"{args.name}.crt").relative_to(ROOT))


if __name__ == "__main__":
    main()
