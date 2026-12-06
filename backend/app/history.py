"""計畫書 2.2 節的歷史保存與還原規則。

1. 個資：附加插入新版本，version = MAX(version) + 1。
2. 學經歷：修改 = 舊列 deleted_at = T，同交易新增 created_at = T 的新列；刪除只關閉有效期間。
3. 同一考生的報名與所有履歷異動共用 CANDIDATE_ACCOUNT 列鎖（SELECT ... FOR UPDATE）。
4. 事件時間 T 必須嚴格晚於該考生前一次事件：T = MAX(目前時間, 前一事件 + 1 微秒)。
5. 還原報名時間 t 的履歷：個資取 profile_version；學經歷取
   created_at <= t AND (deleted_at IS NULL OR t < deleted_at)。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg
from fastapi import HTTPException
from pydantic import BaseModel

from . import schemas


@dataclass(frozen=True)
class HistoryTable:
    key: str  # 用在網址上的名稱
    table: str
    pk: str
    fields: tuple[str, ...]
    model: type[BaseModel]
    label: str


HISTORY_TABLES: dict[str, HistoryTable] = {
    t.key: t
    for t in (
        HistoryTable(
            "education", "candidate_education", "edu_id",
            ("degree_level", "school_name", "major_department", "edu_status", "graduation_year_month"),
            schemas.EducationIn, "學歷",
        ),
        HistoryTable(
            "cte", "candidate_cte", "cte_id",
            ("cert_number", "program_school", "te_credits", "has_special_edu_credits", "subject_id", "subject_credits"),
            schemas.CteIn, "師資職前教育證明",
        ),
        HistoryTable(
            "certificates", "teacher_certificate", "teacher_cert_id",
            ("certificate_number", "subject_id", "issue_date"),
            schemas.CertificateIn, "教師證書",
        ),
        HistoryTable(
            "experience", "candidate_experience", "experience_id",
            ("school_name", "job_title", "start_date", "end_date"),
            schemas.ExperienceIn, "學校服務經歷",
        ),
    )
}

PROFILE_FIELDS = (
    "email", "last_name", "first_name", "gender", "phone_number", "birth_date",
    "contact_address", "permanent_address", "military_status", "internship_school", "photo_url",
)


def lock_candidate(cur: psycopg.Cursor, candidate_id: str) -> None:
    """取得考生帳號列鎖；同一考生的其他異動交易必須等待。"""
    cur.execute(
        "SELECT candidate_id FROM candidate_account WHERE candidate_id = %s FOR UPDATE",
        (candidate_id,),
    )
    if cur.fetchone() is None:
        raise HTTPException(404, "找不到此考生帳號")


def next_event_time(cur: psycopg.Cursor, candidate_id: str) -> datetime:
    """在已持有列鎖的交易內，計算嚴格晚於前一事件的事件時間 T。

    所有履歷異動（註冊、個資、學經歷）與報名都會呼叫這裡，所以順便記下「這位考生有異動」，
    交易 COMMIT 後由 snapshots.after_commit 寫入 MongoDB 履歷快照。
    """
    from . import snapshots  # 避免循環匯入
    snapshots.touch(cur.connection, candidate_id)
    parts = ["SELECT created_at AS t FROM candidate_account WHERE candidate_id = %(c)s",
             "SELECT updated_at FROM candidate_profile WHERE candidate_id = %(c)s",
             "SELECT applied_at FROM exam_application WHERE candidate_id = %(c)s"]
    for h in HISTORY_TABLES.values():
        parts.append(
            f"SELECT GREATEST(created_at, COALESCE(deleted_at, created_at)) FROM {h.table} "
            "WHERE candidate_id = %(c)s"
        )
    cur.execute(
        f"""
        SELECT GREATEST(
                 clock_timestamp()::timestamp(6),
                 COALESCE((SELECT MAX(t) FROM ({' UNION ALL '.join(parts)}) AS ev)
                          + INTERVAL '1 microsecond', '-infinity'::timestamp)
               ) AS t
        """,
        {"c": candidate_id},
    )
    return cur.fetchone()["t"]


def latest_profile(cur: psycopg.Cursor, candidate_id: str) -> dict[str, Any] | None:
    cur.execute(
        "SELECT * FROM candidate_profile WHERE candidate_id = %s ORDER BY version DESC LIMIT 1",
        (candidate_id,),
    )
    return cur.fetchone()


def insert_profile_version(cur: psycopg.Cursor, candidate_id: str, data: dict, t: datetime) -> dict:
    cur.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 AS v FROM candidate_profile WHERE candidate_id = %s",
        (candidate_id,),
    )
    version = cur.fetchone()["v"]
    cols = ("candidate_id", "version", *PROFILE_FIELDS, "updated_at")
    vals = (candidate_id, version, *(data[f] for f in PROFILE_FIELDS), t)
    cur.execute(
        f"INSERT INTO candidate_profile ({', '.join(cols)}) "
        f"VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
        vals,
    )
    return cur.fetchone()


def active_rows(cur: psycopg.Cursor, h: HistoryTable, candidate_id: str) -> list[dict]:
    cur.execute(
        f"SELECT * FROM {h.table} WHERE candidate_id = %s AND deleted_at IS NULL "
        f"ORDER BY created_at, {h.pk}",
        (candidate_id,),
    )
    return cur.fetchall()


def rows_at(cur: psycopg.Cursor, h: HistoryTable, candidate_id: str, t: datetime) -> list[dict]:
    cur.execute(
        f"SELECT * FROM {h.table} WHERE candidate_id = %(c)s AND created_at <= %(t)s "
        f"AND (deleted_at IS NULL OR %(t)s < deleted_at) ORDER BY created_at, {h.pk}",
        {"c": candidate_id, "t": t},
    )
    return cur.fetchall()


def insert_history_row(cur, h: HistoryTable, candidate_id: str, data: dict, t: datetime) -> dict:
    cols = ("candidate_id", *h.fields, "created_at")
    vals = (candidate_id, *(data[f] for f in h.fields), t)
    cur.execute(
        f"INSERT INTO {h.table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        "RETURNING *",
        vals,
    )
    return cur.fetchone()


def close_history_row(cur, h: HistoryTable, candidate_id: str, row_id: int, t: datetime) -> None:
    cur.execute(
        f"UPDATE {h.table} SET deleted_at = %s "
        f"WHERE {h.pk} = %s AND candidate_id = %s AND deleted_at IS NULL",
        (t, row_id, candidate_id),
    )
    if cur.rowcount != 1:
        raise HTTPException(404, f"找不到這筆有效的{h.label}資料")


def current_resume(cur: psycopg.Cursor, candidate_id: str) -> dict:
    """目前有效的完整履歷（送出報名前預覽用）。"""
    return {
        "candidate_id": candidate_id,
        "profile": latest_profile(cur, candidate_id),
        **{key: active_rows(cur, h, candidate_id) for key, h in HISTORY_TABLES.items()},
    }


def resume_snapshot(cur: psycopg.Cursor, candidate_id: str, profile_version: int, t: datetime) -> dict:
    """還原報名當下（時間 t、個資版本 profile_version）的履歷。"""
    cur.execute(
        "SELECT * FROM candidate_profile WHERE candidate_id = %s AND version = %s",
        (candidate_id, profile_version),
    )
    return {
        "candidate_id": candidate_id,
        "as_of": t,
        "profile": cur.fetchone(),
        **{key: rows_at(cur, h, candidate_id, t) for key, h in HISTORY_TABLES.items()},
    }
