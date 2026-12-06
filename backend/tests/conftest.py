"""測試環境：每次測試都重建一個獨立的 <資料庫名>_test，不碰正式資料。"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict, make_conninfo

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas import _ID_LETTER  # noqa: E402
from app.security import hash_password  # noqa: E402
from scripts.setup_db import apply_schema, create_database  # noqa: E402

ADMIN = ("admin_test", "AdminPass123")


def make_tw_id(letter: str, gender_digit: str, serial: str) -> str:
    """產生檢查碼正確的身分證字號（serial 為 7 位數字）。"""
    n = _ID_LETTER[letter]
    body = gender_digit + serial
    total = n // 10 + (n % 10) * 9 + sum(int(d) * w for d, w in zip(body, range(8, 0, -1)))
    return f"{letter}{body}{(10 - total % 10) % 10}"


@pytest.fixture(scope="session")
def test_dsn() -> str:
    info = conninfo_to_dict(settings.database_url)
    info.setdefault("host", "localhost")
    info.setdefault("user", "postgres")
    info["dbname"] = info.get("dbname", "teacher_selection") + "_test"
    create_database(info, reset=True)
    with psycopg.connect(**info) as conn:
        apply_schema(conn)
        conn.execute("INSERT INTO admin_user VALUES (%s, %s)", (ADMIN[0], hash_password(ADMIN[1])))
        _seed_sessions(conn)
    try:  # MongoDB 履歷快照：測試資料庫專用的集合也清空（MongoDB 沒開時略過）
        from app import snapshots
        snapshots.collection(info["dbname"]).delete_many({})
    except Exception:  # noqa: BLE001
        pass
    return make_conninfo(**info)


def _seed_sessions(conn: psycopg.Connection) -> None:
    now = conn.execute("SELECT LOCALTIMESTAMP(0) AS t").fetchone()[0]
    d = timedelta(days=1)

    def session(sid, name, reg_start, reg_end, cert=False, cte=False, bachelor=True):
        conn.execute(
            """INSERT INTO exam_session (session_id, session_name, inquiry_start_at, inquiry_end_at,
                   registration_start_at, registration_end_at, prelim_exam_date, secondary_exam_date,
                   require_teaching_cert, require_cte, require_bachelor, fee)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1000)""",
            (sid, name, reg_start - d, now + 60 * d, reg_start, reg_end,
             (reg_end + 2 * d).date(), (reg_end + 10 * d).date(), cert, cte, bachelor),
        )

    # 11590：報名中，正式教師（需該科教師證）
    session("11590", "測試正式教師甄選（報名中）", now - d, now + d, cert=True)
    # 11591：報名已截止，只需大學畢業（試務流程用）
    session("11591", "測試代理教師甄選第3招（已截止）", now - 5 * d, now - d)
    # 11592：報名中，需師資職前教育證明
    session("11592", "測試代理教師甄選第2招（報名中）", now - d, now + d, cte=True)
    conn.execute("""INSERT INTO session_subject_quota VALUES
        ('11590','CH',1,60,60), ('11590','MA',2,NULL,NULL),
        ('11591','CH',1,60,70), ('11591','EN',1,NULL,NULL),
        ('11592','CH',1,NULL,NULL)""")


@pytest.fixture(scope="session")
def client(test_dsn):
    with TestClient(create_app(test_dsn)) as c:
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    r = client.post("/auth/admin/login", json={"username": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


_serial = iter(range(1000000, 9999999))


def profile_payload(**over):
    p = {
        "email": "test@example.org", "last_name": "王", "first_name": "小明", "gender": "男",
        "phone_number": "0912345678", "birth_date": "1995-05-05",
        "contact_address": "臺北市大安區羅斯福路四段1號", "permanent_address": "臺北市大安區羅斯福路四段1號",
        "military_status": "役畢", "internship_school": "臺北市立建國高級中學",
        "photo_url": "photos/test.jpg",
    }
    p.update(over)
    return p


@pytest.fixture
def new_candidate(client):
    """建立一位新考生，回傳 (candidate_id, headers)。"""
    def make(with_bachelor: bool = True):
        cid = make_tw_id("A", "1", str(next(_serial)))
        r = client.post("/auth/candidate/register",
                        json={"candidate_id": cid, "password": "Password123", "profile": profile_payload()})
        assert r.status_code == 201, r.text
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        if with_bachelor:
            r = client.post("/me/education", headers=h, json={
                "degree_level": "學士", "school_name": "國立臺灣師範大學", "major_department": "國文學系",
                "edu_status": "畢業", "graduation_year_month": "201706"})
            assert r.status_code == 201, r.text
        return cid, h
    return make


@pytest.fixture
def db(test_dsn):
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        yield conn
