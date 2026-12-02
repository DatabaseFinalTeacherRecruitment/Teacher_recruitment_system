"""site_guard：請求大小上限與通行碼。"""
import sys
from pathlib import Path

from flask import Flask, request

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "frontend_and_test_backend"))
import site_guard  # noqa: E402


def _app(monkeypatch, passcode=""):
    monkeypatch.setenv("FLASK_SITE_PASSCODE", passcode)
    site_guard._fails.clear()
    app = Flask(__name__)
    app.secret_key = "test"
    app.add_url_rule("/", "home", lambda: "home")
    app.add_url_rule("/api/x", "api", lambda: {"ok": True, "n": len(request.get_data())}, methods=["GET", "POST"])
    site_guard.install(app)
    return app.test_client()


def test_no_passcode_only_size_limit(monkeypatch):
    c = _app(monkeypatch)
    assert c.get("/").data == b"home"
    big = b"x" * (site_guard.MAX_REQUEST_MB * 1024 * 1024 + 1)
    assert c.post("/api/x", data=big).status_code == 413


def test_passcode_gate(monkeypatch):
    c = _app(monkeypatch, "team05-secret")
    r = c.get("/")
    assert r.status_code == 302 and r.headers["Location"].startswith("/_gate")
    assert c.get("/api/x").status_code == 401
    assert c.post("/_gate", data={"passcode": "wrong", "next": "/"}).status_code == 403
    r = c.post("/_gate", data={"passcode": "team05-secret", "next": "//evil.example"})
    assert r.status_code == 302 and r.headers["Location"] == "/"  # 不會被導到外站
    assert c.get("/").data == b"home" and c.get("/api/x").json["ok"]


def test_passcode_lockout(monkeypatch):
    c = _app(monkeypatch, "team05-secret")
    for _ in range(site_guard.MAX_FAILS):
        c.post("/_gate", data={"passcode": "nope"})
    assert c.post("/_gate", data={"passcode": "team05-secret"}).status_code == 429
