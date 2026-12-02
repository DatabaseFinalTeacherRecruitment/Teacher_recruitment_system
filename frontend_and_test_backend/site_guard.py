"""網站對外開放時的保護（兩個網站共用）。

1. 請求大小上限：一律啟用。超過 MAX_REQUEST_MB 直接拒收，不會先讀進記憶體
   （照片上限 2 MB，以 base64 夾在 JSON 裡約 2.7 MB，8 MB 足夠）。
2. 通行碼：設定環境變數 FLASK_SITE_PASSCODE 才啟用。打開網站要先輸入通行碼，
   陌生人拿到網址也看不到登入頁、不能註冊或上傳。通行碼錯太多次會暫停一段時間。
"""
import hmac
import os
import threading
import time

from flask import jsonify, redirect, request, session

MAX_REQUEST_MB = 8
GATE_PATH = "/_gate"
GATE_KEY = "site_gate_ok"
MAX_FAILS, FAIL_WINDOW = 20, 600  # 10 分鐘內錯 20 次（全站合計）就暫停到視窗結束

_fails: list[float] = []
_lock = threading.Lock()

_PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>請輸入通行碼</title>
<style>body{{font-family:system-ui,"Microsoft JhengHei",sans-serif;background:#f1f5f9;display:flex;
align-items:center;justify-content:center;min-height:100vh;margin:0}}form{{background:#fff;padding:28px;
border-radius:12px;box-shadow:0 4px 16px rgba(0,0,0,.08);width:300px}}h1{{font-size:18px;margin:0 0 6px}}
p{{color:#64748b;font-size:13px;margin:0 0 16px}}input{{width:100%;box-sizing:border-box;padding:10px;
border:1px solid #cbd5e1;border-radius:8px;font-size:15px}}button{{margin-top:12px;width:100%;padding:10px;
border:0;border-radius:8px;background:#0f766e;color:#fff;font-size:15px;cursor:pointer}}
.err{{color:#b91c1c;font-size:13px;margin-top:10px}}</style></head><body>
<form method="post" action="{action}"><h1>中學教師甄選系統（測試站）</h1><p>請輸入組員通行碼</p>
<input type="password" name="passcode" autofocus autocomplete="off"><input type="hidden" name="next" value="{next}">
<button type="submit">進入</button>{error}</form></body></html>"""


def _page(next_url: str, error: str = "", status: int = 200):
    from markupsafe import escape
    err = f'<div class="err">{escape(error)}</div>' if error else ""
    return _PAGE.format(action=GATE_PATH, next=escape(next_url), error=err), status


def _locked() -> bool:
    now = time.time()
    with _lock:
        _fails[:] = [t for t in _fails if now - t < FAIL_WINDOW]
        return len(_fails) >= MAX_FAILS


def _safe_next(url: str) -> str:
    return url if url.startswith("/") and not url.startswith("//") else "/"


def install(app) -> None:
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_MB * 1024 * 1024

    @app.errorhandler(413)
    def _too_large(_e):
        return jsonify({"ok": False, "success": False, "error": f"資料太大（上限 {MAX_REQUEST_MB} MB）"}), 413

    passcode = os.getenv("FLASK_SITE_PASSCODE", "")
    if not passcode:
        return

    @app.route(GATE_PATH, methods=["GET", "POST"])
    def _gate():
        if request.method == "GET":
            return _page(_safe_next(request.args.get("next", "/")))
        next_url = _safe_next(request.form.get("next", "/"))
        if _locked():
            return _page(next_url, "嘗試次數過多，請 10 分鐘後再試。", 429)
        if hmac.compare_digest(request.form.get("passcode", "").encode(), passcode.encode()):
            session[GATE_KEY] = True
            return redirect(next_url)
        with _lock:
            _fails.append(time.time())
        return _page(next_url, "通行碼錯誤。", 403)

    @app.before_request
    def _require_gate():
        if request.path == GATE_PATH or session.get(GATE_KEY):
            return None
        if request.path.startswith("/api/") or request.method != "GET":
            return jsonify({"ok": False, "success": False, "error": "請先輸入通行碼"}), 401
        return redirect(f"{GATE_PATH}?next={request.full_path.rstrip('?')}")
