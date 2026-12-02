"""產生測試用的自簽 HTTPS 憑證，讓兩個網站可以用 https 開給同網路的組員測試。

用法（在 backend 資料夾）：
    .venv\\Scripts\\python scripts\\make_dev_cert.py

產生 backend/certs/dev-cert.pem 與 dev-key.pem（私鑰，已在 .gitignore，不會上傳）。
憑證涵蓋：本機電腦名稱、電腦名稱.local、localhost、127.0.0.1 與目前的區網 IP，效期 1 年。
自簽憑證會加密連線，但瀏覽器不認得發行者，第一次開啟會顯示「不是私人連線」警告，
按「進階 → 繼續前往」即可。換網路後 IP 變了不用重產：用電腦名稱網址連即可。
"""
from __future__ import annotations

import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CERT_DIR = Path(__file__).resolve().parent.parent / "certs"
CERT_FILE = CERT_DIR / "dev-cert.pem"
KEY_FILE = CERT_DIR / "dev-key.pem"


def _local_ips() -> set[str]:
    ips = {"127.0.0.1"}
    try:  # 對外連線時使用的那張網卡 IP（不會真的送出封包）
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return ips


def main() -> None:
    host = socket.gethostname()
    names = [host, f"{host}.local", "localhost"]
    ips = sorted(_local_ips())
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Teacher recruitment system (dev)")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject).issuer_name(subject)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(
            [x509.DNSName(n) for n in names] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]),
            critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256())
    )
    CERT_DIR.mkdir(exist_ok=True)
    KEY_FILE.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    CERT_FILE.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"已產生憑證：{CERT_FILE}")
    print(f"涵蓋：{', '.join(names + ips)}；效期至 {cert.not_valid_after_utc:%Y-%m-%d}")


if __name__ == "__main__":
    main()
