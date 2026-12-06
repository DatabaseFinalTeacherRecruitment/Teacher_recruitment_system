"""前端（Flask）+ backend_bridge + 資料庫 的完整流程測試（使用獨立的測試資料庫）。

模擬真人操作：管理者建場次 → 考生註冊、登入、報名 → 考生改履歷 → 管理者配發准考證、
登分、核定結果、寫備註、開放查詢 → 考生查成績 → 匯出 PDF → 科別管理。
"""
from __future__ import annotations

import base64
import sys
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest

from tests.conftest import ADMIN, make_tw_id

FRONTEND = Path(__file__).resolve().parents[2] / "frontend_and_test_backend"
sys.path.insert(0, str(FRONTEND))

import backend_bridge as bridge  # noqa: E402

# 1x1 PNG
PNG = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6300010000000500010d0a2db40000000049454e44ae426082"
)).decode()


@pytest.fixture(scope="module")
def apps(test_dsn, tmp_path_factory, monkeypatch_module):
    from app.db import create_pool
    bridge._pool = create_pool(test_dsn, "Asia/Taipei")
    data_dir = tmp_path_factory.mktemp("data")   # 上傳的照片寫到暫存資料夾，不碰 data/photos
    monkeypatch_module.setattr(bridge, "DATA_DIR", data_dir)
    monkeypatch_module.setattr(bridge, "UPLOAD_DIR", data_dir / "photos" / "uploads")
    import admin_app
    import candidate_app
    from routes import profile
    monkeypatch_module.setattr(profile, "IMAGE_DIR", str(data_dir))
    admin_app.app.config["TESTING"] = candidate_app.app.config["TESTING"] = True
    yield admin_app.app.test_client(), candidate_app.app.test_client(), test_dsn
    bridge._pool.close()
    bridge._pool = None


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M")


def test_full_flow(apps):
    admin, cand, dsn = apps
    with psycopg.connect(dsn) as conn:
        now = conn.execute("SELECT LOCALTIMESTAMP(0)").fetchone()[0]
    d = timedelta(days=1)

    # ---- 管理者登入、建立場次 ----
    assert admin.post("/admin_login", json={"username": ADMIN[0], "password": "wrong"}).status_code == 401
    assert admin.post("/admin_login", json={"username": ADMIN[0], "password": ADMIN[1]}).json["ok"]
    event = {
        "session_id": "11593", "session_name": "測試前端代理教師甄選", "exam_type": "sub_3", "fee": 800,
        "subjects": [{"code": "CH", "name": "國文科", "quota": 1}],
        "dates": {"inquiry_start": iso(now - 2 * d), "reg_start": iso(now - d), "reg_end": iso(now + d),
                  "prelim_date": iso(now + 3 * d), "secondary_date": iso(now + 5 * d),
                  "inquiry_end": iso(now + 30 * d)},
        "announcements": {"ticket_is_ready": {"open_at": iso(now - d), "is_open": False},
                          "prelim_score_is_ready": {"open_at": iso(now - d), "is_open": False},
                          "secondary_score_is_ready": {"open_at": iso(now - d), "is_open": False}},
    }
    r = admin.post("/api/admin/create-event", json=event).json
    assert r["ok"], r
    assert r["events"]["11593"]["type"] == "代理代課三招"
    assert r["events"]["11593"]["subjects"] == {"國文": 1}  # 科別名稱原樣顯示，不自動補「科」
    bad = dict(event, session_id="11594", dates=dict(event["dates"], reg_end=iso(now - 2 * d)))
    r = admin.post("/api/admin/create-event", json=bad).json
    assert not r["ok"]
    detail = admin.get("/api/admin/get-event-detail/11593").json["event"]
    assert detail["eligibility"] == "大學以上畢業者" and detail["fee"] == 800

    # ---- 考生註冊（含照片、學歷）、登入 ----
    cid = make_tw_id("F", "2", "5550001")
    reg = {
        "id_number": cid, "password": "Passw0rd!", "photo_data": f"data:image/png;base64,{PNG}",
        "basic": {"last_name": "林", "first_name": "測試", "gender": "女", "birth_date": "1998-02-03",
                  "military_status": "免役", "phone": "0912000111", "email": "t@example.com",
                  "mailing_address": "臺北市大安區羅斯福路四段1號", "residence_address": "臺北市大安區羅斯福路四段1號",
                  "internship_school": "臺北市立第一女子高級中學"},
        "pre_service_education": {"institution": "", "certificate_no": "", "subject_code": ""},
        "educations": [{"school": "國立臺灣大學", "department": "中國文學系", "degree": "學士", "status": "畢業",
                        "graduation_ym": "202006"}],
        "certificates": [], "experiences": [],
    }
    r = cand.post("/candidate_register", json=reg)
    assert r.json["ok"], r.json
    assert cand.post("/candidate_register", json=reg).json["error"] == "此身分證字號已註冊"
    assert cand.post("/candidate_login", json={"id_number": cid, "password": "x"}).status_code == 401
    assert cand.post("/candidate_login", json={"id_number": cid.lower(), "password": "Passw0rd!"}).json["ok"]
    assert cand.get(f"/api/profile/{cid}/photo").status_code == 200

    # ---- 報名 ----
    events = cand.get("/api/candidate/get-events").json["events"]
    assert "11593" in [e["code"] for e in events]
    info = cand.get("/api/candidate/get-event-apply/11593").json["data"]
    assert info["event"]["subjects"][0]["code"] == "CH" and info["profile"]["basic"]["full_name"] == "林測試"
    r = cand.post("/api/candidate/submit-application/11593", json={
        "subject_code": "CH", "payment_confirmed": True, "eligibility_confirmed": True,
        "conflicts": [{"name": "王老師", "relation": "表姊"}]}).json
    assert r["ok"], r
    # 繳費資訊：全校共用帳號 + 報名編號當匯款備註；未報名的場次查不到
    pay = cand.get("/api/candidate/get-payment-info/11593").json["data"]
    assert pay["application_id"] == r["application_id"] and pay["bank_account"] and pay["fee"] == 800
    assert cand.get("/api/candidate/get-payment-info/11595").status_code == 404
    r = cand.post("/api/candidate/submit-application/11593", json={
        "subject_code": "CH", "payment_confirmed": True, "eligibility_confirmed": True}).json
    assert not r["ok"] and "已報名" in r["error"]

    # ---- 報名後改履歷：產生新版本，鎖定履歷不變 ----
    profile = cand.get(f"/api/profile/{cid}").json["profile"]
    edit = {"basic": dict(profile["basic"], phone="0988777666"),
            "pre_service_education": profile["pre_service_education"],
            "educations": profile["educations"] + [{"school": "國立臺灣師範大學", "department": "國文學系",
                                                    "degree": "碩士", "status": "在學", "graduation_ym": ""}],
            "certificates": [], "experiences": [{"school": "臺北市立建國高級中學", "title": "代理教師",
                                                 "start_date": "2024-08-01", "end_date": ""}]}
    r = cand.post(f"/api/profile/{cid}/update", json=edit).json
    assert r["ok"], r
    assert r["updated"]["basic"]["phone"] == "0988777666"
    assert r["updated"]["experiences"][0]["end_date"] == "至今"
    # MongoDB 履歷快照：網站一次儲存改了多項 → 一份快照，trigger 列出每一項
    from app import snapshots
    try:
        docs = snapshots.history_of(psycopg.conninfo.conninfo_to_dict(dsn)["dbname"], cid)
    except Exception:  # noqa: BLE001  MongoDB 沒開時略過
        docs = None
    if docs is not None:
        assert docs[0]["trigger"] == "修改個資、新增學歷、新增經歷"
        assert docs[0]["changes"] == ["修改個資", "新增學歷", "新增經歷"]
        assert [d["trigger"] for d in docs[1:]] == ["新增學歷", "註冊"]  # 報名不存快照
    locked = cand.get(f"/api/11593/locked_profile/{cid}").json["profile"]
    assert locked["basic"]["phone"] == "0912000111" and len(locked["educations"]) == 1
    assert locked["experiences"] == [] and locked["locked_profile_version"] == 1
    # 副學士：資料庫已允許（schema.sql 11/29 更新）
    asso_edit = dict(edit, educations=edit["educations"] + [{"school": "某專科學校", "department": "幼保科",
                                                             "degree": "副學士", "status": "畢業",
                                                             "graduation_ym": "201806"}])
    r = cand.post(f"/api/profile/{cid}/update", json=asso_edit).json
    assert r["ok"], r
    assert "副學士" in [e["degree"] for e in r["updated"]["educations"]]
    assert cand.post(f"/api/profile/{cid}/update", json=edit).json["ok"]  # 還原

    # ---- 管理端：名單、配發准考證 ----
    lst = admin.get("/api/admin/get-event-applicants/11593").json
    assert lst["issued"] == [] and len(lst["unissued"]) == 1
    app_row = lst["unissued"][0]
    assert app_row["conflict_declaration"] == "王老師（表姊）"
    assert app_row["eligibility_status"] == "符合"
    r = admin.post("/api/admin/issue-tickets/11593", json={"applicants": [app_row["application_id"]]}).json
    assert not r["ok"] and "尚未截止" in r["error"]
    r = admin.post("/api/admin/update-event-schedule/11593",
                   json={"key": "reg_end", "time": iso(now - d - timedelta(hours=1))}).json
    assert not r["ok"] and r["time_value"] == iso(now + d)   # 早於報名開始：資料庫 CHECK 擋下並還原
    r = admin.post("/api/admin/update-event-schedule/11593",
                   json={"key": "reg_end", "time": iso(now - timedelta(minutes=1))}).json
    assert r["ok"], r
    r = admin.post("/api/admin/issue-tickets/11593", json={"applicants": [app_row["application_id"]]}).json
    assert r["ok"], r
    ticket = r["issued"][0]["ticket_no"]
    assert ticket == "11593CH0001"

    # ---- 登分與核定（前端文字：錄取複試、正取1）----
    # 全員逕行複試：沒有初試分數也能直接核定「錄取複試」
    r = admin.post("/api/admin/update-prelim-results/11593", json={ticket: "錄取複試"}).json
    assert r["ok"] and r["prelim_results"][ticket] == "錄取複試"
    # 重新判定為未錄取 → 複試資格取消（下面登複試分數會被擋）
    r = admin.post("/api/admin/update-prelim-results/11593", json={ticket: "未錄取"}).json
    assert r["ok"] and r["prelim_results"][ticket] == "未錄取"
    # 改初試分數 → 初試結果清空，等前端重新依名額判定
    r = admin.post("/api/admin/update-prelim-scores/11593", json={ticket: 88.5}).json
    assert r["ok"] and r["prelim_scores"][ticket] == 88.5 and r["prelim_results"][ticket] == ""
    r = admin.post("/api/admin/update-secondary-scores/11593", json={ticket: 90}).json
    assert not r["ok"] and "複試資格" in r["error"]
    assert admin.post("/api/admin/update-prelim-results/11593", json={ticket: "錄取複試"}).json["ok"]
    assert admin.post("/api/admin/update-secondary-scores/11593", json={ticket: 91}).json["ok"]
    r = admin.post("/api/admin/update-secondary-results/11593", json={ticket: "正取1"}).json
    assert r["ok"] and r["secondary_results"][ticket] == "正取1"
    r = admin.post("/api/admin/update-event-notes/11593", json={ticket: "試教台風穩健"}).json
    assert r["ok"] and r["notes"][ticket] == "試教台風穩健"
    with psycopg.connect(dsn) as conn:
        row = conn.execute("SELECT prelim_result, is_secondary_qualified, secondary_result, remarks "
                           "FROM exam_application WHERE ticket_number = %s", (ticket,)).fetchone()
    assert row == ("通過", True, "正取", "試教台風穩健")

    # ---- 開放查詢：考生只看得到已公告的 ----
    rec = cand.get("/api/candidate/get-applied-events").json["applied_events"][0]
    assert rec["ticket_no"] == rec["prelim_score"] == "尚未開放查詢"
    assert not cand.get(f"/api/profile/{cid}").json["profile"]["exam_records"][0]["prelim_score"]
    for key in ("ticket_is_ready", "prelim_score_is_ready"):
        r = admin.post("/api/admin/update-event-ready/11593", json={"key": key, "is_open": True}).json
        assert r["ok"] and r["is_open"]
    rec = cand.get("/api/candidate/get-applied-events").json["applied_events"][0]
    assert rec["ticket_no"] == ticket and rec["prelim_score"] == "88.50" and rec["prelim_result"] == "錄取複試"
    assert rec["secondary_result"] == "尚未開放查詢"
    # 全員逕行複試（沒有初試分數）：考生端顯示「逕行複試」，不是「缺考」
    assert admin.post("/api/admin/update-prelim-scores/11593", json={ticket: ""}).json["ok"]
    assert admin.post("/api/admin/update-prelim-results/11593", json={ticket: "錄取複試"}).json["ok"]
    rec = cand.get("/api/candidate/get-applied-events").json["applied_events"][0]
    assert rec["prelim_score"] == "逕行複試" and rec["prelim_result"] == "錄取複試"
    assert admin.post("/api/admin/update-prelim-scores/11593", json={ticket: 88.5}).json["ok"]  # 還原
    assert admin.post("/api/admin/update-prelim-results/11593", json={ticket: "錄取複試"}).json["ok"]
    assert admin.post("/api/admin/update-secondary-results/11593", json={ticket: "正取1"}).json["ok"]

    # ---- 匯出 PDF ----
    r = admin.post("/api/admin/export-resumes", json={"targets": [{"id": cid, "event": "11593"}]})
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:4] == b"%PDF"
    r = admin.post("/api/admin/export-resumes", json={"targets": [{"id": cid, "event": None}]})
    assert r.data[:4] == b"%PDF"
    r = admin.post("/api/admin/export-resumes", json={"targets": [{"id": cid, "event": "11590"}]})
    assert r.status_code == 404 and "沒有報名" in r.json["error"]

    # ---- 匯出全體考生名冊（CSV）----
    r = admin.get("/api/admin/export-roster/11593")
    assert r.status_code == 200 and r.mimetype == "text/csv" and r.data[:3] == b"\xef\xbb\xbf"
    lines = r.data.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("報名編號（繳費代碼）,准考證號碼,身分證字號")
    assert any(ticket in ln and cid in ln and "已繳費" in ln and "正取1" in ln for ln in lines[1:])
    assert admin.get("/api/admin/export-roster/99999").status_code == 404

    # ---- 全體考生、科別管理 ----
    people = admin.get("/api/admin/get-candidates").json["candidates"]
    me = next(p for p in people if p["user_id"] == cid)
    assert me["prelim_avg"] == 88.5 and me["highest_education"].endswith("(碩士)")
    r = admin.post("/api/admin/add-subject", json={"code": "AI", "name": "人工智慧科"}).json
    assert r["ok"] and {"code": "AI", "name": "人工智慧科", "count": 0} in r["subjects"]
    # 前端只能改名稱（代碼不可修改）；名稱輸入什麼就顯示什麼，有沒有「科」都照原樣
    r = admin.post("/api/admin/update-subject", json={"code": "AI", "new_name": "人工智慧"}).json
    assert r["ok"] and {"code": "AI", "name": "人工智慧", "count": 0} in r["subjects"]
    r = admin.post("/api/admin/update-subject", json={"code": "CH", "new_name": "國文科"}).json
    assert r["ok"] and next(s for s in r["subjects"] if s["code"] == "CH")["name"] == "國文科"
    r = admin.post("/api/admin/update-subject", json={"code": "ZZ", "new_name": "不存在"}).json
    assert not r["ok"] and "找不到" in r["error"]
    assert {"code": "11593", "title": event["session_name"]} in \
        admin.get("/api/admin/get-subject-events/CH").json["events"]
    # 類型無法只靠資格推得時（正式／兼任／一招都需教師證），類型補進場次名稱
    r = admin.post("/api/admin/create-event", json=dict(event, session_id="11595", exam_type="parttime")).json
    assert r["ok"] and r["events"]["11595"]["title"].endswith("（兼任教師甄選）")
    assert r["events"]["11595"]["type"] == "兼任教師甄選"


def test_score_change_clears_all_results_in_session(apps):
    """前端提示「修改成績將刪除目前所有的初試／複試結果」：後端照做，清空整個場次的結果。"""
    admin, _, dsn = apps
    import candidate_app
    with psycopg.connect(dsn) as conn:
        now = conn.execute("SELECT LOCALTIMESTAMP(0)").fetchone()[0]
    d = timedelta(days=1)
    assert admin.post("/admin_login", json={"username": ADMIN[0], "password": ADMIN[1]}).json["ok"]
    event = {
        "session_id": "11596", "session_name": "測試改分清空結果", "exam_type": "sub_3", "fee": 500,
        "subjects": [{"code": "CH", "name": "國文", "quota": 1}, {"code": "MA", "name": "數學", "quota": 1}],
        "dates": {"inquiry_start": iso(now - 2 * d), "reg_start": iso(now - d), "reg_end": iso(now + d),
                  "prelim_date": iso(now + 3 * d), "secondary_date": iso(now + 5 * d),
                  "inquiry_end": iso(now + 30 * d)},
        "announcements": {k: {"open_at": iso(now - d), "is_open": False}
                          for k in ("ticket_is_ready", "prelim_score_is_ready", "secondary_score_is_ready")},
    }
    assert admin.post("/api/admin/create-event", json=event).json["ok"]
    for serial, subj in (("5550101", "CH"), ("5550102", "CH"), ("5550103", "MA")):
        cid = make_tw_id("G", "2", serial)
        c = candidate_app.app.test_client()
        reg = {"id_number": cid, "password": "Passw0rd!", "photo_data": f"data:image/png;base64,{PNG}",
               "basic": {"last_name": "陳", "first_name": "測", "gender": "女", "birth_date": "1998-02-03",
                         "military_status": "免役", "phone": "0912000111", "email": "t@example.com",
                         "mailing_address": "臺北市", "residence_address": "臺北市", "internship_school": ""},
               "pre_service_education": {"institution": "", "certificate_no": "", "subject_code": ""},
               "educations": [{"school": "國立臺灣大學", "department": "中國文學系", "degree": "學士",
                               "status": "畢業", "graduation_ym": "202006"}],
               "certificates": [], "experiences": []}
        assert c.post("/candidate_register", json=reg).json["ok"]
        assert c.post("/candidate_login", json={"id_number": cid, "password": "Passw0rd!"}).json["ok"]
        assert c.post("/api/candidate/submit-application/11596", json={
            "subject_code": subj, "payment_confirmed": True, "eligibility_confirmed": True}).json["ok"]
    assert admin.post("/api/admin/update-event-schedule/11596",
                      json={"key": "reg_end", "time": iso(now - timedelta(minutes=1))}).json["ok"]
    ids = [a["application_id"] for a in admin.get("/api/admin/get-event-applicants/11596").json["unissued"]]
    tickets = sorted(t["ticket_no"] for t in admin.post("/api/admin/issue-tickets/11596",
                                                        json={"applicants": ids}).json["issued"])
    ch1, ch2, ma = tickets  # 11596CH0001, 11596CH0002, 11596MA0001
    admin.post("/api/admin/update-prelim-scores/11596", json={ch1: 90, ch2: 80, ma: 70})
    admin.post("/api/admin/update-prelim-results/11596", json={ch1: "錄取複試", ch2: "錄取複試", ma: "錄取複試"})
    admin.post("/api/admin/update-secondary-scores/11596", json={ch1: 85, ch2: 80, ma: 75})
    r = admin.post("/api/admin/update-secondary-results/11596", json={ch1: "正取1", ch2: "備取1", ma: "正取1"}).json
    assert r["ok"]

    # 分數沒變（整份重送）→ 什麼都不清
    r = admin.post("/api/admin/update-secondary-scores/11596", json={ch1: 85, ch2: 80, ma: 75}).json
    assert r["secondary_results"] == {ch1: "正取1", ch2: "備取1", ma: "正取1"}
    # 只改一個人的複試分數 → 全場次複試結果清空；初試結果、分數保留
    r = admin.post("/api/admin/update-secondary-scores/11596", json={ch2: 86}).json
    assert r["ok"] and set(r["secondary_results"].values()) == {""}
    assert r["secondary_scores"] == {ch1: 85, ch2: 86, ma: 75}
    admin.post("/api/admin/update-secondary-results/11596", json={ch1: "備取1", ch2: "正取1", ma: "正取1"})
    # 只改一個人的初試分數 → 全場次初試、複試結果都清空；複試資格與複試分數先保留
    r = admin.post("/api/admin/update-prelim-scores/11596", json={ch1: 91}).json
    assert r["ok"] and set(r["prelim_results"].values()) == {""} and set(r["secondary_results"].values()) == {""}
    with psycopg.connect(dsn) as conn:
        rows = conn.execute("SELECT prelim_result, secondary_result, secondary_rank, is_secondary_qualified, "
                            "secondary_score FROM exam_application WHERE session_id = '11596'").fetchall()
    assert all(r[0] is None and r[1] is None and r[2] is None and r[3] and r[4] is not None for r in rows)
    # 重新設定初試門檻：有複試成績的人變成未錄取 → 刪除他的複試成績，並連動清空全場次複試結果（前端提示）
    admin.post("/api/admin/update-prelim-results/11596", json={ch1: "錄取複試", ch2: "錄取複試", ma: "錄取複試"})
    admin.post("/api/admin/update-secondary-results/11596", json={ch1: "正取1", ch2: "備取1", ma: "正取1"})
    r = admin.post("/api/admin/update-prelim-results/11596", json={ch1: "錄取複試", ch2: "未錄取", ma: "錄取複試"}).json
    assert r["ok"]
    with psycopg.connect(dsn) as conn:
        rows = dict(conn.execute("SELECT ticket_number, (secondary_score, secondary_result, secondary_rank)::text "
                                 "FROM exam_application WHERE session_id = '11596'").fetchall())
    assert rows == {ch1: "(85.00,,)", ch2: "(,,)", ma: "(75.00,,)"}
    # 沒有人因此失去複試資格（例如只是全部重送）→ 複試結果保留
    admin.post("/api/admin/update-prelim-results/11596", json={ch2: "錄取複試"})
    admin.post("/api/admin/update-secondary-results/11596", json={ch1: "正取1", ma: "正取1"})
    r = admin.post("/api/admin/update-prelim-results/11596", json={ch1: "錄取複試", ch2: "未錄取", ma: "錄取複試"}).json
    with psycopg.connect(dsn) as conn:
        kept = conn.execute("SELECT count(secondary_result) FROM exam_application WHERE session_id = '11596'").fetchone()[0]
    assert kept == 2
