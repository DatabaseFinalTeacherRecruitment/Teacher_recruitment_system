"""不需登入即可查詢：科別、查詢期間內的甄選場次。"""
from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, HTTPException

from ..db import db_now, get_conn

router = APIRouter(tags=["公開資訊"])

PUBLIC_SESSION_COLS = """
    s.session_id, s.session_name, s.inquiry_start_at, s.inquiry_end_at,
    s.registration_start_at, s.registration_end_at, s.prelim_exam_date, s.secondary_exam_date,
    s.require_teaching_cert, s.require_cte, s.require_bachelor, s.fee
"""


def session_status(s: dict, now) -> str:
    if now < s["registration_start_at"]:
        return "尚未開放報名"
    if now <= s["registration_end_at"]:
        return "報名中"
    return "報名已截止"


def quotas(cur, session_id: str) -> list[dict]:
    cur.execute(
        """SELECT q.subject_id, sb.subject_name, q.quota
           FROM session_subject_quota q JOIN subject sb ON sb.subject_id = q.subject_id
           WHERE q.session_id = %s ORDER BY q.subject_id""",
        (session_id,),
    )
    return cur.fetchall()


@router.get("/subjects", summary="所有科別")
def list_subjects(conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT subject_id, subject_name FROM subject ORDER BY subject_id")
        return cur.fetchall()


@router.get("/sessions", summary="查詢期間內的甄選場次")
def list_sessions(conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        now = db_now(cur)
        cur.execute(
            f"SELECT {PUBLIC_SESSION_COLS} FROM exam_session s "
            "WHERE %s BETWEEN s.inquiry_start_at AND s.inquiry_end_at ORDER BY s.session_id",
            (now,),
        )
        rows = cur.fetchall()
    for r in rows:
        r["status"] = session_status(r, now)
    return rows


@router.get("/sessions/{session_id}", summary="單一場次資訊與招考科別、員額")
def get_session(session_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        now = db_now(cur)
        cur.execute(
            f"SELECT {PUBLIC_SESSION_COLS} FROM exam_session s WHERE s.session_id = %s "
            "AND %s BETWEEN s.inquiry_start_at AND s.inquiry_end_at",
            (session_id, now),
        )
        s = cur.fetchone()
        if not s:
            raise HTTPException(404, "找不到此場次，或不在查詢期間內")
        s["status"] = session_status(s, now)
        s["subjects"] = quotas(cur, session_id)
        return s
