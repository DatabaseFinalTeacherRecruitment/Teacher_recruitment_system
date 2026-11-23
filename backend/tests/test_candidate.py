"""考生端：註冊登入、個資版本、學經歷歷史、報名規則、履歷快照。"""
from __future__ import annotations

from datetime import datetime

from conftest import profile_payload

CERT_CH = {"certificate_number": "中等教師證字第001號", "subject_id": "CH", "issue_date": "2020-08-01"}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_candidate_photos_are_served(client):
    r = client.get("/photos/V215229142.jpg")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert client.get("/photos/NOPE.jpg").status_code == 404


def test_subjects_are_seeded(client):
    subjects = client.get("/subjects").json()
    assert len(subjects) == 13 and {"subject_id": "CH", "subject_name": "國文"} in subjects


def test_register_rejects_bad_id_and_duplicates(client, new_candidate):
    r = client.post("/auth/candidate/register",
                    json={"candidate_id": "A123456788", "password": "Password123", "profile": profile_payload()})
    assert r.status_code == 422  # 檢查碼錯誤
    cid, _ = new_candidate()
    r = client.post("/auth/candidate/register",
                    json={"candidate_id": cid, "password": "Password123", "profile": profile_payload()})
    assert r.status_code == 409


def test_login_and_roles(client, new_candidate):
    cid, h = new_candidate()
    assert client.post("/auth/candidate/login", json={"username": cid, "password": "wrong"}).status_code == 401
    ok = client.post("/auth/candidate/login", json={"username": cid.lower(), "password": "Password123"})
    assert ok.status_code == 200
    assert client.get("/admin/sessions", headers=h).status_code == 403  # 考生不能用管理端
    assert client.get("/me/profile").status_code == 401  # 未登入


def test_change_password(client, new_candidate):
    cid, h = new_candidate()
    r = client.put("/auth/candidate/password", headers=h,
                   json={"old_password": "Password123", "new_password": "NewPass456"})
    assert r.status_code == 204
    assert client.post("/auth/candidate/login", json={"username": cid, "password": "NewPass456"}).status_code == 200


def test_profile_correction_appends_versions(client, new_candidate):
    _, h = new_candidate()
    client.put("/me/profile", headers=h, json=profile_payload(first_name="大明"))
    client.put("/me/profile", headers=h, json=profile_payload(first_name="中明"))
    versions = client.get("/me/profile/versions", headers=h).json()
    assert [v["version"] for v in versions] == [1, 2, 3]
    assert [v["first_name"] for v in versions] == ["小明", "大明", "中明"]
    times = [datetime.fromisoformat(v["updated_at"]) for v in versions]
    assert times == sorted(times) and len(set(times)) == 3  # 嚴格遞增
    assert client.get("/me/profile", headers=h).json()["version"] == 3


def test_history_update_closes_old_row_at_same_instant(client, new_candidate):
    _, h = new_candidate(with_bachelor=False)
    row = client.post("/me/experience", headers=h, json={
        "school_name": "臺北市立中山女中", "job_title": "代理教師", "start_date": "2020-08-01",
        "end_date": "2021-07-31"}).json()
    new = client.put(f"/me/experience/{row['experience_id']}", headers=h, json={
        "school_name": "臺北市立中山女子高級中學", "job_title": "代理教師", "start_date": "2020-08-01",
        "end_date": "2021-07-31"}).json()
    all_rows = client.get("/me/experience?include_history=true", headers=h).json()
    old = next(r for r in all_rows if r["experience_id"] == row["experience_id"])
    assert old["deleted_at"] == new["created_at"]
    assert [r["experience_id"] for r in client.get("/me/experience", headers=h).json()] == [new["experience_id"]]
    # 刪除只關閉有效期間，資料仍在
    assert client.delete(f"/me/experience/{new['experience_id']}", headers=h).status_code == 204
    assert client.get("/me/experience", headers=h).json() == []
    assert len(client.get("/me/experience?include_history=true", headers=h).json()) == 2
    # 已失效的列不能再改
    assert client.put(f"/me/experience/{row['experience_id']}", headers=h, json={
        "school_name": "x", "job_title": "y", "start_date": "2020-01-01"}).status_code == 404


def test_cannot_touch_other_candidates_rows(client, new_candidate):
    _, h1 = new_candidate()
    _, h2 = new_candidate()
    edu_id = client.get("/me/education", headers=h1).json()[0]["edu_id"]
    assert client.delete(f"/me/education/{edu_id}", headers=h2).status_code == 404


def test_validation_messages(client, new_candidate):
    _, h = new_candidate()
    r = client.post("/me/education", headers=h, json={
        "degree_level": "碩士", "school_name": "臺大", "major_department": "中文所", "edu_status": "畢業"})
    assert r.status_code == 422  # 畢業必須有畢業年月
    r = client.post("/me/certificates", headers=h, json={**CERT_CH, "subject_id": "ZZ"})
    assert r.status_code == 409  # 不存在的科別（外鍵）


def test_apply_rules(client, new_candidate):
    _, h = new_candidate()
    apply = lambda sid, subj: client.post("/me/applications", headers=h, json={  # noqa: E731
        "session_id": sid, "subject_id": subj, "confirm": True})
    r = apply("11590", "CH")
    assert r.status_code == 400 and "教師證書" in r.json()["detail"]
    client.post("/me/certificates", headers=h, json=CERT_CH)
    assert apply("11590", "MA").status_code == 400  # 教師證科別不符
    assert apply("11590", "EN").status_code == 400  # 本場未開此科
    assert apply("11591", "CH").status_code == 400  # 報名已截止
    assert apply("11592", "CH").status_code == 400  # 需師資職前教育證明
    r = apply("11590", "CH")
    assert r.status_code == 201, r.text
    assert r.json()["profile_version"] == 1
    assert apply("11590", "CH").status_code == 409  # 同場限報一科
    r = client.post("/me/applications", headers=h, json={"session_id": "11592", "subject_id": "CH",
                                                           "confirm": False})
    assert r.status_code == 422


def test_eligibility_endpoint(client, new_candidate):
    _, h = new_candidate()
    r = client.get("/me/eligibility?session_id=11590&subject_id=CH", headers=h).json()
    assert r == {"eligible": False, "problems": ["本場次須持有該科教師證書"]}


def test_application_snapshot_is_frozen(client, new_candidate):
    _, h = new_candidate()
    client.post("/me/certificates", headers=h, json=CERT_CH)
    r = client.post("/me/applications", headers=h, json={
        "session_id": "11590", "subject_id": "CH", "confirm": True,
        "coi_declarations": [{"stakeholder_name": "王大同", "relationship": "父親"}]})
    app_id = r.json()["application_id"]
    # 報名後修改個資與學歷
    client.put("/me/profile", headers=h, json=profile_payload(last_name="陳", phone_number="0999000111"))
    edu = client.get("/me/education", headers=h).json()[0]
    client.put(f"/me/education/{edu['edu_id']}", headers=h, json={
        "degree_level": "碩士", "school_name": "國立臺灣大學", "major_department": "中文所",
        "edu_status": "畢業", "graduation_year_month": "202006"})
    client.delete(f"/me/certificates/{client.get('/me/certificates', headers=h).json()[0]['teacher_cert_id']}",
                  headers=h)
    detail = client.get(f"/me/applications/{app_id}", headers=h).json()
    snap = detail["resume_snapshot"]
    assert snap["profile"]["version"] == 1 and snap["profile"]["last_name"] == "王"
    assert [e["degree_level"] for e in snap["education"]] == ["學士"]
    assert len(snap["certificates"]) == 1
    assert detail["coi_declarations"] == [{"stakeholder_name": "王大同", "relationship": "父親"}]
    # 目前履歷則是新的內容
    now = client.get("/me/resume", headers=h).json()
    assert now["profile"]["last_name"] == "陳" and now["certificates"] == []
    assert [e["degree_level"] for e in now["education"]] == ["碩士"]


def test_results_hidden_before_publish(client, new_candidate):
    _, h = new_candidate()
    client.post("/me/certificates", headers=h, json=CERT_CH)
    client.post("/me/applications", headers=h, json={"session_id": "11590", "subject_id": "CH", "confirm": True})
    app = client.get("/me/applications", headers=h).json()[0]
    assert app["ticket_published"] is False and app["ticket_number"] is None
    assert app["prelim_score"] is None and app["secondary_result"] is None


def test_public_sessions(client):
    sessions = {s["session_id"]: s for s in client.get("/sessions").json()}
    assert sessions["11590"]["status"] == "報名中"
    assert sessions["11591"]["status"] == "報名已截止"
    detail = client.get("/sessions/11590").json()
    assert [s["subject_id"] for s in detail["subjects"]] == ["CH", "MA"]
    assert client.get("/sessions/99999").status_code == 404
