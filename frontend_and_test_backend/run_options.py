"""兩個網站共用的啟動設定（由環境變數決定，預設最安全）。

    FLASK_HOST=0.0.0.0   讓同網路的其他電腦連線（預設 127.0.0.1，只有本機）
    FLASK_HTTPS=1        用 https（需先執行 backend/scripts/make_dev_cert.py 產生憑證）
    FLASK_DEBUG=1        開 debug（錯誤頁可直接執行程式，對外開放時務必不要開）
"""
import os
import sys
from pathlib import Path

CERT_DIR = Path(__file__).resolve().parent.parent / "backend" / "certs"
CERT_FILE = CERT_DIR / "dev-cert.pem"
KEY_FILE = CERT_DIR / "dev-key.pem"


def run_kwargs(app, port: int) -> dict:
    kwargs = {"host": os.getenv("FLASK_HOST", "127.0.0.1"), "port": port,
              "debug": os.getenv("FLASK_DEBUG") == "1"}
    if os.getenv("FLASK_HTTPS") == "1":
        if not (CERT_FILE.exists() and KEY_FILE.exists()):
            sys.exit("找不到 HTTPS 憑證：請先在 backend 資料夾執行 .venv\\Scripts\\python scripts\\make_dev_cert.py")
        kwargs["ssl_context"] = (str(CERT_FILE), str(KEY_FILE))
        app.config["SESSION_COOKIE_SECURE"] = True  # 登入 Cookie 只走加密連線
    if kwargs["debug"] and kwargs["host"] != "127.0.0.1":
        print("警告：對外開放時開啟 debug，同網路的人可能透過錯誤頁在這台電腦執行程式！", file=sys.stderr)
    return kwargs
