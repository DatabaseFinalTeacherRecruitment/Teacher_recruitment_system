"""試務管理端：完整試務流程（繳費 → 准考證 → 登分 → 核定 → 公告 → 匯出）與場次管理。"""
from __future__ import annotations

import sys
import threading
from datetime import timedelta
from pathlib import Path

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
    # 試務人員也可只配發給核定的報名；不存在或不符條件的列在 skipped
    client.post("/admin/sessions/11591/payments", headers=A, json={"application_ids": [c[3][2]]})
    r = client.post("/admin/sessions/11591/tickets", headers=A, json={"application_ids": [c[3][2], 999999]}).json()
    assert [t["ticket_number"] for t in r["tickets"]] == ["11591CH0004"]
    assert r["skipped_application_ids"] == [999999]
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

    # 依門檻的「建議」只供參考，不寫入
    s = {x["ticket_number"]: x for x in client.get("/admin/sessions/11591/prelim/suggest", headers=A).json()}
    assert s["11591CH0001"]["suggested_result"] == "通過" and s["11591CH0003"]["suggested_result"] == "未通過"
    assert s["11591CH0004"]["reason"] == "缺考或尚未登分"
    assert s["11591EN0001"]["suggested_result"] is None and s["11591EN0001"]["reason"] == "尚未設定門檻"
    assert all(x["current_result"] is None for x in s.values())

    # 試務人員核定：CH0003 未達門檻，但核定為通過（計畫書：結果不由分數及門檻唯一決定）
    r = client.put("/admin/sessions/11591/results/prelim", headers=A, json={"items": [
        {"ticket_number": "11591CH0003", "result": "通過"}, {"ticket_number": "11591CH9999", "result": "通過"}]})
    assert r.json() == {"updated": 1, "not_found": ["11591CH9999"]}

    # 一鍵採用建議：只填尚未核定者，不覆蓋人工核定；未設門檻的科別略過並列出
    r = client.post("/admin/sessions/11591/prelim/decide", headers=A).json()
    assert r["by_subject"]["CH"] == {"通過": 2, "未通過": 1}
    assert r["kept_manual"] == 1 and r["subjects_without_threshold"] == ["EN"]
    rows = {a["ticket_number"]: a for a in client.get("/admin/sessions/11591/applications", headers=A).json()}
    assert rows["11591CH0003"]["prelim_result"] == "通過" and rows["11591CH0003"]["is_secondary_qualified"]
    assert rows["11591CH0004"]["prelim_result"] == "未通過" and not rows["11591CH0004"]["is_secondary_qualified"]

    # 沒有複試資格者不能登複試成績、也不能核定複試結果
    r = client.put("/admin/sessions/11591/scores/secondary", headers=A,
                   json={"items": [{"ticket_number": "11591CH0004", "score": 90}]})
    assert r.status_code == 400  # 資料表 CHECK：有複試成績者須具複試資格
    r = client.put("/admin/sessions/11591/results/secondary", headers=A,
                   json={"items": [{"ticket_number": "11591CH0004", "result": "正取"}]})
    assert r.json()["not_found"] == ["11591CH0004"]
    client.put("/admin/sessions/11591/scores/secondary", headers=A, json={"items": [
        {"ticket_number": "11591CH0001", "score": 75}, {"ticket_number": "11591CH0002", "score": 72}]})
    s = {x["ticket_number"]: x for x in client.get("/admin/sessions/11591/secondary/suggest", headers=A).json()}
    assert s["11591CH0001"]["suggested_result"] == "正取" and s["11591CH0002"]["suggested_result"] == "備取"
    r = client.post("/admin/sessions/11591/secondary/decide", headers=A).json()
    assert r["by_subject"]["CH"] == {"正取": 1, "備取": 1, "未錄取": 1}

    # 複試名次存進 secondary_rank：同分時試務人員人工排定的順序要保留，互換名次不會撞到 UNIQUE
    def ranks():
        return dict(db.execute("SELECT ticket_number, secondary_result || secondary_rank FROM exam_application "
                               "WHERE ticket_number IN ('11591CH0001', '11591CH0002')").fetchall())
    assert ranks() == {"11591CH0001": "正取1", "11591CH0002": "備取1"}
    put = lambda items: client.put("/admin/sessions/11591/results/secondary", headers=A, json={"items": items})
    assert put([{"ticket_number": "11591CH0001", "result": "正取", "rank": 2},
                {"ticket_number": "11591CH0002", "result": "正取", "rank": 1}]).status_code == 200
    assert ranks() == {"11591CH0001": "正取2", "11591CH0002": "正取1"}
    assert put([{"ticket_number": "11591CH0001", "result": "正取", "rank": 1},
                {"ticket_number": "11591CH0002", "result": "備取", "rank": 1}]).status_code == 200
    assert ranks() == {"11591CH0001": "正取1", "11591CH0002": "備取1"}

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


def test_exam_type_sets_eligibility_and_name(client, admin_headers):
    """甄選類型依計畫書 1.1.2 換算成三個資格勾選，並補進場次名稱。"""
    A = admin_headers
    base = {"inquiry_start_at": "2027-07-01T08:00:00", "inquiry_end_at": "2027-09-30T17:00:00",
            "registration_start_at": "2027-07-10T09:00:00", "registration_end_at": "2027-07-20T17:00:00",
            "prelim_exam_date": "2027-07-25", "secondary_exam_date": "2027-08-01"}
    r = client.post("/admin/sessions", headers=A, json={
        **base, "session_id": "11603", "session_name": "116學年度代理代課教師甄選",
        "exam_type": "代理代課第二招", "require_teaching_cert": True})  # 類型優先於個別勾選
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["session_name"] == "116學年度代理代課教師甄選（代理代課第二招）"
    assert (s["require_teaching_cert"], s["require_cte"], s["require_bachelor"]) == (False, True, True)
    assert "exam_type" not in s
    # 名稱已含類型就不重複補
    r = client.post("/admin/sessions", headers=A, json={
        **base, "session_id": "11604", "session_name": "116學年度正式教師甄選", "exam_type": "正式教師"})
    assert r.json()["session_name"] == "116學年度正式教師甄選"
    assert r.json()["require_teaching_cert"] is True
    # 修改類型：重設勾選，並補在原名稱後面
    s = client.patch("/admin/sessions/11603", headers=A, json={"exam_type": "代理代課第三招以上"}).json()
    assert (s["require_teaching_cert"], s["require_cte"], s["require_bachelor"]) == (False, False, True)
    assert s["session_name"].endswith("（代理代課第三招以上）")
    assert client.post("/admin/sessions", headers=A, json={
        **base, "session_id": "11605", "session_name": "x", "exam_type": "博士後"}).status_code == 422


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


def test_demo_session_script(test_dsn):
    """create_demo_session：建立正在報名中的場次；重跑不變；過期後重跑會把日期往後排。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from create_demo_session import ensure_demo_session

    code = "11597"
    with psycopg.connect(test_dsn, row_factory=dict_row) as conn:
        assert "已建立" in ensure_demo_session(conn, code)
        s = conn.execute("SELECT *, LOCALTIMESTAMP AS now FROM exam_session WHERE session_id = %s", (code,)).fetchone()
        assert s["registration_start_at"] <= s["now"] <= s["registration_end_at"]
        assert conn.execute("SELECT count(*) AS n FROM session_subject_quota WHERE session_id = %s",
                            (code,)).fetchone()["n"] == 3
        assert "未變更" in ensure_demo_session(conn, code)
        conn.execute("""UPDATE exam_session SET inquiry_start_at = '2020-01-01', registration_start_at = '2020-01-01',
                        registration_end_at = '2020-02-01', prelim_exam_date = '2020-02-10',
                        secondary_exam_date = '2020-02-20', inquiry_end_at = '2020-03-31' WHERE session_id = %s""", (code,))
        assert "已更新" in ensure_demo_session(conn, code)
        s = conn.execute("SELECT *, LOCALTIMESTAMP AS now FROM exam_session WHERE session_id = %s", (code,)).fetchone()
        assert s["registration_start_at"] <= s["now"] <= s["registration_end_at"]


def test_concurrent_ticket_assignment_has_no_duplicates(test_dsn, client, new_candidate, db):
    """多位試務人員同時對同一場次配發准考證：號碼不重複、流水號連續（場次列鎖）。"""
    from app import schemas
    from app.routers import admin as A

    apps = [_closed_session_applicant(client, new_candidate, db, "EN", 100 + m)[2] for m in range(8)]
    before = db.execute("SELECT COALESCE(MAX(RIGHT(ticket_number, 4)::int), 0) FROM exam_application "
                        "WHERE session_id = '11591' AND subject_id = 'EN'").fetchone()[0]
    start, errors = threading.Barrier(len(apps)), []

    def worker(app_id: int):  # 每個執行緒 = 一位試務人員、一條自己的連線、一筆交易
        try:
            with psycopg.connect(test_dsn, row_factory=dict_row) as conn:
                start.wait()
                A.mark_payments("11591", schemas.PaymentIn(application_ids=[app_id]), conn=conn)
                A.assign_tickets("11591", schemas.TicketIn(application_ids=[app_id]), conn=conn)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in apps]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    tickets = [r[0] for r in db.execute("SELECT ticket_number FROM exam_application "
                                        "WHERE application_id = ANY(%s)", (apps,)).fetchall()]
    assert sorted(tickets) == [f"11591EN{n:04d}" for n in range(before + 1, before + len(apps) + 1)]
