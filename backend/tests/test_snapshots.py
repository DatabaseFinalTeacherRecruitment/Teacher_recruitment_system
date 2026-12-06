"""NoSQL（MongoDB）履歷快照：每次履歷異動存一份完整履歷；由 PostgreSQL 推導，可補建、可重建。"""
from __future__ import annotations

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from app import snapshots
from conftest import profile_payload

CERT_CH = {"certificate_number": "中等教師證字第009號", "subject_id": "CH", "issue_date": "2020-08-01"}


@pytest.fixture(scope="module")
def mongo(test_dsn):
    dbname = conninfo_to_dict(test_dsn)["dbname"]
    try:
        snapshots.collection(dbname).estimated_document_count()
    except Exception:  # noqa: BLE001
        pytest.skip("MongoDB 沒有開")
    return dbname


def test_every_change_creates_a_snapshot(client, new_candidate, admin_headers, mongo):
    cid, h = new_candidate()                      # 註冊 + 新增學歷（conftest）
    client.put("/me/profile", headers=h, json=profile_payload(phone_number="0911000222"))
    edu = client.get("/me/education", headers=h).json()[0]
    client.put(f"/me/education/{edu['edu_id']}", headers=h, json={
        "degree_level": "碩士", "school_name": "國立臺灣師範大學", "major_department": "國文學系",
        "edu_status": "畢業", "graduation_year_month": "201906"})
    cert = client.post("/me/certificates", headers=h, json=CERT_CH).json()
    client.delete(f"/me/certificates/{cert['teacher_cert_id']}", headers=h)
    client.post("/me/certificates", headers=h, json=CERT_CH)
    r = client.post("/me/applications", headers=h, json={"session_id": "11590", "subject_id": "CH", "confirm": True})
    assert r.status_code == 201
    # 失敗的交易（重複報名）不留快照
    assert client.post("/me/applications", headers=h, json={
        "session_id": "11590", "subject_id": "MA", "confirm": True}).status_code == 409

    docs = snapshots.history_of(mongo, cid)  # 新的在前
    assert [d["trigger"] for d in reversed(docs)] == [
        "註冊", "新增學歷", "修改個資", "修改學歷", "新增教師證", "刪除教師證", "新增教師證", "報名"]
    times = [d["snapshot_at"] for d in docs]
    assert times == sorted(times, reverse=True) and len(set(times)) == len(times)
    newest, first = docs[0], docs[-1]
    assert first["resume"]["education"] == [] and first["profile_version"] == 1
    assert newest["profile_version"] == 2 and newest["resume"]["profile"]["phone_number"] == "0911000222"
    assert [e["degree_level"] for e in newest["resume"]["education"]] == ["碩士"]
    assert len(newest["resume"]["certificates"]) == 1
    assert [(a["session_id"], a["subject_id"]) for a in newest["resume"]["applications"]] == [("11590", "CH")]
    assert docs[1]["resume"]["applications"] == []  # 報名前的快照沒有報名紀錄

    # 管理端查詢 API
    api = client.get(f"/admin/candidates/{cid.lower()}/resume-snapshots", headers=admin_headers).json()
    assert [d["snapshot_at"] for d in api] == times
    stats = {s["trigger"]: s["count"] for s in
             client.get("/admin/resume-snapshots/stats", headers=admin_headers).json()}
    assert stats["新增教師證"] >= 2 and stats["報名"] >= 1 and stats["註冊"] >= 1


def test_rebuild_reproduces_live_snapshots(test_dsn, client, new_candidate, mongo):
    """即時寫入的快照與「由 PostgreSQL 重建」的結果完全相同 → 既有資料補建、還原後重建都可靠。"""
    cid, h = new_candidate()
    client.put("/me/profile", headers=h, json=profile_payload(first_name="重建"))
    live = snapshots.history_of(mongo, cid)
    n = snapshots.rebuild_all(test_dsn)
    assert n >= len(live)
    assert snapshots.history_of(mongo, cid) == live


def test_mongo_down_does_not_break_system_and_catches_up(client, new_candidate, mongo, monkeypatch):
    cid, h = new_candidate()
    real = snapshots.collection

    def down(_):
        raise RuntimeError("MongoDB down")
    monkeypatch.setattr(snapshots, "collection", down)
    r = client.put("/me/profile", headers=h, json=profile_payload(first_name="離線"))
    assert r.status_code == 200  # 系統照常運作
    monkeypatch.setattr(snapshots, "collection", real)
    assert [d["trigger"] for d in snapshots.history_of(mongo, cid)][0] == "新增學歷"  # 離線那次還沒寫入
    client.put("/me/profile", headers=h, json=profile_payload(first_name="上線"))
    triggers = [d["trigger"] for d in snapshots.history_of(mongo, cid)]
    assert triggers[:2] == ["修改個資", "修改個資"]  # 下次異動時補上漏掉的那份


def test_backfill_from_imported_history(test_dsn, mongo):
    """既有資料（直接匯入 PostgreSQL、沒經過 API）也能補出每次修改的快照。"""
    with psycopg.connect(test_dsn, autocommit=True) as conn:
        cid = "B100000005"
        conn.execute("DELETE FROM candidate_account WHERE candidate_id = %s", (cid,))
        conn.execute("INSERT INTO candidate_account VALUES (%s, 'x', '2026-09-01 08:59')", (cid,))
        p = profile_payload()
        cols = ", ".join(p)
        conn.execute(f"INSERT INTO candidate_profile (candidate_id, version, {cols}, updated_at) "
                     f"VALUES (%s, 1, {', '.join(['%s'] * len(p))}, '2026-09-01 09:00')", (cid, *p.values()))
        conn.execute("""INSERT INTO candidate_experience (candidate_id, school_name, job_title, start_date,
                        created_at, deleted_at) VALUES (%s, '甲校', '代理', '2020-08-01', '2026-09-01 09:05',
                        '2026-09-03 10:00'), (%s, '乙校', '代理', '2020-08-01', '2026-09-03 10:00', NULL)""",
                     (cid, cid))
    snapshots.rebuild_all(test_dsn)
    docs = snapshots.history_of(mongo, cid)
    assert [d["trigger"] for d in docs] == ["修改經歷", "新增經歷", "註冊"]
    assert [x["school_name"] for x in docs[0]["resume"]["experience"]] == ["乙校"]
    assert docs[-1]["snapshot_at"] == "2026-09-01T09:00:00.000000"
