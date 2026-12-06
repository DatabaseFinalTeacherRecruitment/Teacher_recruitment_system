"""NoSQL（MongoDB）履歷快照：考生每修改一次履歷，就存一份「修改後的整份履歷」。

文件結構（資料庫組員確認：照草案＋報名紀錄），集合 resume_snapshots：
{
  "candidate_id": "A123456789",
  "snapshot_at": "2026-12-06T14:03:21.123456",   # 事件時間（與 PostgreSQL 的時間相同，到微秒）
  "trigger": "修改學歷",                          # 觸發原因；同一次儲存改了多項時以「、」串接
  "changes": ["修改學歷"],                        # 觸發原因逐項列出（統計用）
  "profile_version": 3,
  "resume": {"profile": {...}, "education": [...], "cte": [...], "certificates": [...],
             "experience": [...], "applications": [...]}
}

做法：PostgreSQL 的每個履歷異動都有精確的事件時間（個資 updated_at、學經歷 created_at／deleted_at、
報名 applied_at），所以快照一律「從 PostgreSQL 推導」：
- sync_candidate(conn, cid) 找出該考生在 MongoDB 最後一份快照之後的所有事件，逐一還原當下履歷並寫入；
- 交易 COMMIT 後才同步（hooks：app.db.get_conn 與前端橋接的 tx()），失敗的交易不會留下快照；
- MongoDB 沒開或寫入失敗：只記警告，不影響系統；下次同步會補上（以 PostgreSQL 為準）；
- 既有資料補建、資料庫還原後重建：rebuild_all() 對所有考生做同一件事。
(candidate_id, snapshot_at) 設唯一索引，重跑不會重複。
"""
from __future__ import annotations

import logging
import os
import weakref
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from .history import HISTORY_TABLES, PROFILE_FIELDS

log = logging.getLogger("snapshots")
COLLECTION = "resume_snapshots"
MONGO_URL = os.getenv("MONGO_URL", "mongodb://127.0.0.1:27017")

# 觸發原因名稱（依資料庫組員確認的草案）
LABELS = {"education": "學歷", "cte": "師資職前教育", "certificates": "教師證", "experience": "經歷"}
ORDER = ["註冊", "修改個資"] + [f"{op}{LABELS[k]}" for k in LABELS for op in ("新增", "修改", "刪除")] + ["報名"]

_clients: dict[str, object] = {}
_touched: "weakref.WeakKeyDictionary[psycopg.Connection, set[str]]" = weakref.WeakKeyDictionary()


# ---------------- 連線 ----------------
def mongo_db_name(conn: psycopg.Connection) -> str:
    """MongoDB 資料庫名稱 = PostgreSQL 資料庫名稱（正式 teacher_selection、測試 teacher_selection_test 互不干擾）。"""
    return conn.info.dbname


def collection(dbname: str):
    from pymongo import ASCENDING, DESCENDING, MongoClient
    if MONGO_URL not in _clients:
        _clients[MONGO_URL] = MongoClient(MONGO_URL, serverSelectionTimeoutMS=1500, tz_aware=False)
    col = _clients[MONGO_URL][dbname][COLLECTION]
    col.create_index([("candidate_id", ASCENDING), ("snapshot_at", DESCENDING)], unique=True,
                     name="candidate_time")
    return col


# ---------------- 交易後同步 ----------------
def touch(conn: psycopg.Connection, candidate_id: str) -> None:
    """在交易內記下「這位考生的履歷有異動」（history.next_event_time 會呼叫）。"""
    _touched.setdefault(conn, set()).add(candidate_id)


def after_commit(conn: psycopg.Connection, pool) -> None:
    """交易 COMMIT 之後呼叫：替有異動的考生補上快照。任何錯誤都只記警告。"""
    cids = _touched.pop(conn, set())
    if not cids:
        return
    try:
        with pool.connection() as c2:
            for cid in sorted(cids):
                sync_candidate(c2, cid)
    except Exception as e:  # noqa: BLE001  MongoDB 掛掉不能影響主系統
        log.warning("履歷快照同步失敗（稍後會自動補上）：%s", e)


def discard(conn: psycopg.Connection) -> None:
    """交易失敗（ROLLBACK）時丟掉記錄。"""
    _touched.pop(conn, None)


# ---------------- 從 PostgreSQL 推導快照 ----------------
def _json(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat(timespec="microseconds")
    if isinstance(v, date):
        return v.isoformat()
    return v


def _load(cur, cid: str) -> dict:
    cur.execute("SELECT * FROM candidate_profile WHERE candidate_id = %s ORDER BY version", (cid,))
    data = {"profile": cur.fetchall()}
    for key, h in HISTORY_TABLES.items():
        cur.execute(f"SELECT * FROM {h.table} WHERE candidate_id = %s ORDER BY created_at, {h.pk}", (cid,))
        data[key] = cur.fetchall()
    cur.execute("SELECT application_id, session_id, subject_id, applied_at, profile_version "
                "FROM exam_application WHERE candidate_id = %s ORDER BY applied_at", (cid,))
    data["applications"] = cur.fetchall()
    return data


def _events(data: dict) -> dict[datetime, list[str]]:
    ev: dict[datetime, list[str]] = defaultdict(list)
    for p in data["profile"]:
        ev[p["updated_at"]].append("註冊" if p["version"] == 1 else "修改個資")
    for key in HISTORY_TABLES:
        added, closed = defaultdict(int), defaultdict(int)
        for r in data[key]:
            added[r["created_at"]] += 1
            if r["deleted_at"] is not None:
                closed[r["deleted_at"]] += 1
        for t in set(added) | set(closed):
            op = "修改" if added[t] and closed[t] else ("新增" if added[t] else "刪除")
            ev[t].append(op + LABELS[key])
    for a in data["applications"]:
        ev[a["applied_at"]].append("報名")
    return {t: sorted(set(c), key=ORDER.index) for t, c in ev.items()}


def _resume_at(data: dict, t: datetime) -> tuple[int | None, dict]:
    versions = [p for p in data["profile"] if p["updated_at"] <= t]
    p = versions[-1] if versions else None
    resume = {"profile": {f: _json(p[f]) for f in PROFILE_FIELDS} if p else None}
    for key, h in HISTORY_TABLES.items():
        resume[key] = [{f: _json(r[f]) for f in h.fields} for r in data[key]
                       if r["created_at"] <= t and (r["deleted_at"] is None or t < r["deleted_at"])]
    resume["applications"] = [{k: _json(v) for k, v in a.items()} for a in data["applications"]
                              if a["applied_at"] <= t]
    return (p["version"] if p else None), resume


def build_documents(cur, cid: str, after: datetime | None = None) -> list[dict]:
    """該考生在 after 之後（不含）每個事件時間的快照文件。"""
    data = _load(cur, cid)
    docs = []
    for t, changes in sorted(_events(data).items()):
        if after is not None and t <= after:
            continue
        version, resume = _resume_at(data, t)
        docs.append({"candidate_id": cid, "snapshot_at": _json(t), "trigger": "、".join(changes),
                     "changes": changes, "profile_version": version, "resume": resume})
    return docs


def _insert(col, docs: list[dict]) -> int:
    from pymongo.errors import BulkWriteError
    if not docs:
        return 0
    try:
        return len(col.insert_many(docs, ordered=False).inserted_ids)
    except BulkWriteError as e:  # 已存在的（唯一索引重複）略過
        if any(err.get("code") != 11000 for err in e.details.get("writeErrors", [])):
            raise
        return e.details.get("nInserted", 0)


def sync_candidate(conn: psycopg.Connection, cid: str) -> int:
    col = collection(mongo_db_name(conn))
    last = col.find_one({"candidate_id": cid}, sort=[("snapshot_at", -1)], projection={"snapshot_at": 1})
    after = datetime.fromisoformat(last["snapshot_at"]) if last else None
    with conn.cursor(row_factory=dict_row) as cur:
        return _insert(col, build_documents(cur, cid, after))


def rebuild_all(dsn: str) -> int:
    """清空並依 PostgreSQL 重建所有考生的快照（補建既有資料、資料庫還原後使用）。"""
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        col = collection(conninfo_to_dict(dsn).get("dbname") or conn.info.dbname)
        col.delete_many({})
        total = 0
        with conn.cursor() as cur:
            cur.execute("SELECT candidate_id FROM candidate_account ORDER BY candidate_id")
            for cid in [r["candidate_id"] for r in cur.fetchall()]:
                total += _insert(col, build_documents(cur, cid))
        return total


# ---------------- 展示查詢（資料庫組員指定）----------------
def history_of(dbname: str, cid: str) -> list[dict]:
    """某位考生的所有修改紀錄（新的在前）：db.resume_snapshots.find({candidate_id}).sort({snapshot_at: -1})"""
    return list(collection(dbname).find({"candidate_id": cid}, {"_id": 0}).sort("snapshot_at", -1))


def trigger_stats(dbname: str, start: str | None = None, end: str | None = None) -> list[dict]:
    """各種 trigger 的次數統計（aggregation：$match → $unwind changes → $group → $sort）。"""
    match: dict = {}
    if start or end:
        match["snapshot_at"] = {k: v for k, v in (("$gte", start), ("$lt", end)) if v}
    pipeline = [{"$match": match}, {"$unwind": "$changes"},
                {"$group": {"_id": "$changes", "count": {"$sum": 1}}},
                {"$sort": {"count": -1, "_id": 1}},
                {"$project": {"_id": 0, "trigger": "$_id", "count": 1}}]
    return list(collection(dbname).aggregate(pipeline))
