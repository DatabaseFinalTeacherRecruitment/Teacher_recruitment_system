"""試務管理端：完整試務流程（繳費 → 准考證 → 登分 → 核定 → 公告 → 匯出）與場次管理。"""
from __future__ import annotations

import threading
from datetime import timedelta

import psycopg
from psycopg.rows import dict_row

from app import history


def _closed_session_applicant(client, new_candidate, db, subject: str, minutes: int):
    """在已截止的 11591 場次中，直接寫入一筆報名（報名期間內的時間）。"""
    cid, h = new_candidate()
    start = db.execute("SELECT registration_start_at FROM exam_session WHERE session_id='11591'").fetchone()[0]
    app_id = db.execute(
        "INSERT INTO exam_application (candidate_id, profile_version, session_id, subject_id, applied_at) "
        "VALUES (%s, 1, '11591', %s, %s) RETURNING application_id",
        (cid, subject, start + timedelta(minutes=minutes)),
    ).fetchone()[0]
    return cid, h, app_id


def test_full_exam_workflow(client, admin_headers, new_candidate, db):
    A = admin_headers
    c = [_closed_session_applicant(client, new_candidate, db, "CH", m) for m in (10, 20, 30, 40)]
    en = _closed_session_applicant(client, new_candidate, db, "EN", 50)

    # 繳費：出納名單用身分證字號，也可用報名序號；找不到的會列出
    r = client.post("/admin/sessions/11591/payments", headers=A, json={
        "candidate_ids": [c[0][0], c[1][0].lower(), "Z999999999"], "application_ids": [c[2][2], en[2]]}).json()
    assert r["updated"] == 4 and r["not_found_candidate_ids"] == ["Z999999999"]

    # 配發准考證：只給已繳費者，依報名時間排序
    r = client.post("/admin/sessions/11591/tickets", headers=A).json()
    assert [t["ticket_number"] for t in r["tickets"]] == ["11591CH0001", "11591CH0002", "11591CH0003", "11591EN0001"]
    assert client.post("/admin/sessions/11591/tickets", headers=A).json()["assigned"] == 0
    client.post("/admin/sessions/11591/payments", headers=A, json={"application_ids": [c[3][2]]})
    assert client.post("/admin/sessions/11591/tickets", headers=A).json()["tickets"][0]["ticket_number"] == "11591CH0004"
    # 已有准考證者不可改成未繳費（資料表 CHECK）
    r = client.post("/admin/sessions/11591/payments", headers=A, json={"application_ids": [c[0][2]], "is_paid": False})
    assert r.status_code == 400

    # 公告前考生看不到准考證，公告後看得到
    h1 = c[0][1]
    assert client.get("/me/applications", headers=h1).json()[0]["ticket_number"] is None
    client.post("/admin/sessions/11591/publish", headers=A, json={"stage": "ticket"})
    assert client.get("/me/applications", headers=h1).json()[0]["ticket_number"] == "11591CH0001"

    # 初試登分（依准考證號碼）
    r = client.put("/admin/sessions/11591/scores/prelim", headers=A, json={"items": [
        {"ticket_number": "11591CH0001", "score": 80}, {"ticket_number": "11591CH0002", "score": 65},
        {"ticket_number": "11591CH0003", "score": 50}, {"ticket_number": "11591CH0004", "score": None},
        {"ticket_number": "11591CH9999", "score": 90}]}).json()
    assert r == {"updated": 4, "not_found": ["11591CH9999"]}

    # 英文科未設門檻 → 不能產生結果；設定後才可以
    assert client.post("/admin/sessions/11591/prelim/decide", headers=A).status_code == 400
    client.put("/admin/sessions/11591/subjects/EN", headers=A,
               json={"quota": 1, "prelim_threshold": 60, "secondary_threshold": 60})
    r = client.post("/admin/sessions/11591/prelim/decide", headers=A).json()
    assert r["by_subject"]["CH"] == {"通過": 2, "未通過": 2}

    # 沒有複試資格者不能登複試成績
    r = client.put("/admin/sessions/11591/scores/secondary", headers=A,
                   json={"items": [{"ticket_number": "11591CH0003", "score": 90}]})
    assert r.status_code == 400
    client.put("/admin/sessions/11591/scores/secondary", headers=A, json={"items": [
        {"ticket_number": "11591CH0001", "score": 75}, {"ticket_number": "11591CH0002", "score": 72}]})
    r = client.post("/admin/sessions/11591/secondary/decide", headers=A).json()
    assert r["by_subject"]["CH"] == {"正取": 1, "備取": 1}

    # 人工備註
    r = client.patch(f"/admin/applications/{c[1][2]}", headers=A, json={"remarks": "備取第 1 名"})
    assert r.json()["remarks"] == "備取第 1 名"

    # 公告成績
    view = client.get("/me/applications", headers=h1).json()[0]
    assert view["prelim_score"] is None
    client.post("/admin/sessions/11591/publish", headers=A, json={"stage": "prelim"})
    client.post("/admin/sessions/11591/publish", headers=A, json={"stage": "secondary"})
    view = client.get("/me/applications", headers=h1).json()[0]
    assert view["prelim_result"] == "通過" and view["secondary_result"] == "正取"
    assert client.get("/me/applications", headers=c[1][1]).json()[0]["secondary_result"] == "備取"

    # 名單與匯出
    assert len(client.get("/admin/sessions/11591/applications?subject_id=CH", headers=A).json()) == 4
    csv_text = client.get("/admin/sessions/11591/export?format=csv", headers=A).text
    assert "11591CH0001" in csv_text and "准考證號碼" in csv_text
    assert "報名表" in client.get("/admin/sessions/11591/export?format=html", headers=A).text
    assert len(client.get("/admin/sessions/11591/export?format=json&subject_id=EN", headers=A).json()) == 1
    detail = client.get(f"/admin/candidates/{c[0][0]}", headers=A).json()
    assert detail["applications"][0]["ticket_number"] == "11591CH0001"


def test_tickets_need_registration_closed(client, admin_headers):
    assert client.post("/admin/sessions/11590/tickets", headers=admin_headers).status_code == 400


def test_session_management(client, admin_headers):
    A = admin_headers
    base = {"session_name": "116學年度第1次正式教師甄選", "inquiry_start_at": "2027-05-01T08:00:00",
            "inquiry_end_at": "2027-08-31T17:00:00", "registration_start_at": "2027-05-10T09:00:00",
            "registration_end_at": "2027-05-20T17:00:00", "prelim_exam_date": "2027-06-01",
            "secondary_exam_date": "2027-06-20", "require_teaching_cert": True, "fee": 1500}
    r = client.post("/admin/sessions", headers=A, json={**base, "session_id": "11601"})
    assert r.status_code == 201, r.text
    assert client.post("/admin/sessions", headers=A, json={**base, "session_id": "11601"}).status_code == 409
    bad = {**base, "session_id": "11602", "registration_end_at": "2027-05-01T00:00:00"}
    assert client.post("/admin/sessions", headers=A, json=bad).status_code == 400  # 截止早於開始
    assert client.patch("/admin/sessions/11601", headers=A, json={"fee": 1200}).json()["fee"] == 1200
    assert client.put("/admin/sessions/11601/subjects/MA", headers=A, json={"quota": 3}).status_code == 200
    assert client.delete("/admin/sessions/11601/subjects/MA", headers=A).status_code == 204
    # 已有人報名的科別不能移除
    assert client.delete("/admin/sessions/11591/subjects/CH", headers=A).status_code == 409
    sessions = {s["session_id"]: s for s in client.get("/admin/sessions", headers=A).json()}
    assert "11601" in sessions and sessions["11591"]["application_count"] >= 5


def test_concurrent_profile_updates_are_serialized(test_dsn, new_candidate):
    """多個交易同時更正同一考生個資：版本號不重複，事件時間嚴格遞增。"""
    cid, _ = new_candidate()
    errors: list[Exception] = []

    def worker(i: int):
        try:
            with psycopg.connect(test_dsn, row_factory=dict_row) as conn, conn.cursor() as cur:
                history.lock_candidate(cur, cid)
                t = history.next_event_time(cur, cid)
                p = history.latest_profile(cur, cid)
                history.insert_profile_version(cur, cid, {**p, "first_name": f"版{i}"}, t)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    with psycopg.connect(test_dsn) as conn:
        rows = conn.execute("SELECT version, updated_at FROM candidate_profile WHERE candidate_id = %s "
                            "ORDER BY version", (cid,)).fetchall()
    assert [r[0] for r in rows] == list(range(1, 10))
    times = [r[1] for r in rows]
    assert all(a < b for a, b in zip(times, times[1:]))
