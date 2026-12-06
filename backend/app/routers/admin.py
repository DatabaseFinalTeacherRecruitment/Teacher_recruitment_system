"""試務管理端：場次、招考科別、繳費、准考證、登分、核定、公告、匯出。"""
from __future__ import annotations

import csv
import html
import io
import json
from decimal import Decimal
from typing import Literal, Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, Response

from .. import history, pdf, rules, schemas, snapshots
from ..db import db_now, get_conn
from ..security import current_admin

router = APIRouter(prefix="/admin", tags=["試務管理"], dependencies=[Depends(current_admin)])

STAGE_COLS = {
    "ticket": ("is_ticket_open", "ticket_open_at"),
    "prelim": ("is_prelim_open", "prelim_open_at"),
    "secondary": ("is_secondary_open", "secondary_open_at"),
}


def _session(cur, session_id: str, lock: bool = False) -> dict:
    cur.execute("SELECT * FROM exam_session WHERE session_id = %s" + (" FOR UPDATE" if lock else ""),
                (session_id,))
    s = cur.fetchone()
    if not s:
        raise HTTPException(404, "找不到此場次")
    return s


def _typed_name(name: str, exam_type: str) -> str:
    named = rules.name_with_type(name, exam_type)
    if len(named) > 100:
        raise HTTPException(400, "場次名稱加上甄選類型後超過 100 字，請縮短名稱")
    return named


# ---------------- 場次 ----------------
@router.get("/sessions", summary="所有場次（含各場報名統計）")
def list_sessions(conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute(
            """SELECT s.*,
                      COUNT(a.application_id) AS application_count,
                      COUNT(a.application_id) FILTER (WHERE a.is_paid) AS paid_count,
                      COUNT(a.ticket_number) AS ticket_count
               FROM exam_session s LEFT JOIN exam_application a ON a.session_id = s.session_id
               GROUP BY s.session_id ORDER BY s.session_id"""
        )
        return cur.fetchall()


@router.post("/sessions", status_code=201, summary="建立甄選場次")
def create_session(body: schemas.SessionCreate, conn: psycopg.Connection = Depends(get_conn)):
    data = body.model_dump()
    exam_type = data.pop("exam_type")
    if exam_type:
        data.update(rules.EXAM_TYPES[exam_type])
        data["session_name"] = _typed_name(data["session_name"], exam_type)
    cols = list(data)
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO exam_session ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *",
            [data[c] for c in cols],
        )
        return cur.fetchone()


@router.get("/sessions/{session_id}", summary="場次詳細資料（含招考科別、員額、門檻與統計）")
def get_session(session_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        s = _session(cur, session_id)
        cur.execute(
            """SELECT q.*, sb.subject_name,
                      COUNT(a.application_id) AS application_count,
                      COUNT(a.application_id) FILTER (WHERE a.is_paid) AS paid_count,
                      COUNT(a.application_id) FILTER (WHERE a.prelim_result = '通過') AS prelim_passed,
                      COUNT(a.application_id) FILTER (WHERE a.secondary_result = '正取') AS admitted
               FROM session_subject_quota q
               JOIN subject sb ON sb.subject_id = q.subject_id
               LEFT JOIN exam_application a ON a.session_id = q.session_id AND a.subject_id = q.subject_id
               WHERE q.session_id = %s
               GROUP BY q.session_id, q.subject_id, sb.subject_name ORDER BY q.subject_id""",
            (session_id,),
        )
        s["subjects"] = cur.fetchall()
        return s


@router.patch("/sessions/{session_id}", summary="修改場次設定（只傳要改的欄位）")
def update_session(session_id: str, body: schemas.SessionUpdate, conn: psycopg.Connection = Depends(get_conn)):
    data = body.model_dump(exclude_unset=True)
    exam_type = data.pop("exam_type", None)
    if not data and not exam_type:
        raise HTTPException(400, "沒有要修改的欄位")
    with conn.cursor() as cur:
        s = _session(cur, session_id, lock=True)
        if exam_type:
            data.update(rules.EXAM_TYPES[exam_type])  # 類型優先於個別勾選
            data["session_name"] = _typed_name(data.get("session_name") or s["session_name"], exam_type)
        sets = ", ".join(f"{c} = %s" for c in data)
        cur.execute(f"UPDATE exam_session SET {sets} WHERE session_id = %s RETURNING *",
                    [*data.values(), session_id])
        return cur.fetchone()


@router.post("/sessions/{session_id}/publish", summary="開放或關閉准考證／初試／複試查詢")
def publish(session_id: str, body: schemas.PublishIn, conn: psycopg.Connection = Depends(get_conn)):
    flag, at = STAGE_COLS[body.stage]
    with conn.cursor() as cur:
        _session(cur, session_id, lock=True)
        open_at = body.open_at or db_now(cur)
        if body.open:
            cur.execute(f"UPDATE exam_session SET {flag} = TRUE, {at} = %s WHERE session_id = %s RETURNING *",
                        (open_at, session_id))
        else:
            cur.execute(f"UPDATE exam_session SET {flag} = FALSE WHERE session_id = %s RETURNING *",
                        (session_id,))
        return cur.fetchone()


# ---------------- 招考科別與員額 ----------------
@router.put("/sessions/{session_id}/subjects/{subject_id}", summary="新增或修改招考科別的員額與門檻")
def upsert_quota(session_id: str, subject_id: str, body: schemas.QuotaIn,
                 conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        _session(cur, session_id)
        cur.execute(
            """INSERT INTO session_subject_quota (session_id, subject_id, quota, prelim_threshold, secondary_threshold)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (session_id, subject_id) DO UPDATE
               SET quota = EXCLUDED.quota, prelim_threshold = EXCLUDED.prelim_threshold,
                   secondary_threshold = EXCLUDED.secondary_threshold
               RETURNING *""",
            (session_id, subject_id, body.quota, body.prelim_threshold, body.secondary_threshold),
        )
        return cur.fetchone()


@router.delete("/sessions/{session_id}/subjects/{subject_id}", status_code=204,
               summary="移除招考科別（已有人報名則不可移除）")
def delete_quota(session_id: str, subject_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM session_subject_quota WHERE session_id = %s AND subject_id = %s",
                    (session_id, subject_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "本場次沒有這個科別")


# ---------------- 報名名單 ----------------
_MISS = rules.missing_sql("a.candidate_id", "a.subject_id", "a.applied_at")  # 以報名當下的履歷檢查資格
ADMIN_APP_SELECT = f"""
    SELECT a.*, sb.subject_name, p.last_name || p.first_name AS candidate_name,
           p.email, p.phone_number,
           s.require_teaching_cert AND {_MISS['cert']} AS _no_cert,
           s.require_cte AND {_MISS['cte']} AS _no_cte,
           s.require_bachelor AND {_MISS['bachelor']} AS _no_bachelor
    FROM exam_application a
    JOIN exam_session s ON s.session_id = a.session_id
    JOIN subject sb ON sb.subject_id = a.subject_id
    JOIN candidate_profile p ON p.candidate_id = a.candidate_id AND p.version = a.profile_version
"""


def _with_eligibility(a: dict) -> dict:
    """把資格檢查結果整理成 eligibility_status（符合／待複核）與原因，供試務人員核定。"""
    problems = [msg for key, msg in (("_no_cert", rules.MSG_CERT), ("_no_cte", rules.MSG_CTE),
                                     ("_no_bachelor", rules.MSG_BACHELOR)) if a.pop(key)]
    a["eligibility_status"] = rules.status_of(problems)
    a["eligibility_problems"] = problems
    return a


@router.get("/sessions/{session_id}/applications",
            summary="報名名單（含資格檢查：符合／待複核；可依科別、繳費、資格篩選）")
def list_applications(session_id: str, subject_id: Optional[str] = None, is_paid: Optional[bool] = None,
                      eligibility_status: Optional[Literal["符合", "待複核"]] = None,
                      conn: psycopg.Connection = Depends(get_conn)):
    sql = ADMIN_APP_SELECT + " WHERE a.session_id = %s"
    params: list = [session_id]
    if subject_id:
        sql += " AND a.subject_id = %s"
        params.append(subject_id)
    if is_paid is not None:
        sql += " AND a.is_paid = %s"
        params.append(is_paid)
    sql += " ORDER BY a.subject_id, a.ticket_number NULLS LAST, a.applied_at"
    with conn.cursor() as cur:
        _session(cur, session_id)
        cur.execute(sql, params)
        rows = [_with_eligibility(a) for a in cur.fetchall()]
    if eligibility_status:
        rows = [a for a in rows if a["eligibility_status"] == eligibility_status]
    return rows


@router.get("/applications/{application_id}", summary="單筆報名詳細（含報名當下履歷與利益衝突申報）")
def get_application(application_id: int, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        a = _application_detail(cur, application_id)
        if not a:
            raise HTTPException(404, "找不到此報名")
        return a


def _application_detail(cur, application_id: int) -> dict | None:
    cur.execute(ADMIN_APP_SELECT + " WHERE a.application_id = %s", (application_id,))
    a = cur.fetchone()
    if not a:
        return None
    _with_eligibility(a)
    cur.execute("SELECT stakeholder_name, relationship FROM application_coi_declaration "
                "WHERE application_id = %s ORDER BY stakeholder_name", (application_id,))
    a["coi_declarations"] = cur.fetchall()
    a["resume_snapshot"] = history.resume_snapshot(cur, a["candidate_id"], a["profile_version"], a["applied_at"])
    return a


@router.patch("/applications/{application_id}", summary="人工登錄或核定單筆報名的成績、結果、備註")
def update_application(application_id: int, body: schemas.ApplicationAdminUpdate,
                       conn: psycopg.Connection = Depends(get_conn)):
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "沒有要修改的欄位")
    with conn.cursor() as cur:
        sets = ", ".join(f"{c} = %s" for c in data)
        cur.execute(f"UPDATE exam_application SET {sets} WHERE application_id = %s RETURNING *",
                    [*data.values(), application_id])
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "找不到此報名")
        return row


@router.get("/candidates/{candidate_id}", summary="查詢考生目前履歷、個資版本與報名紀錄")
def get_candidate(candidate_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT candidate_id, created_at FROM candidate_account WHERE candidate_id = %s",
                    (candidate_id,))
        acct = cur.fetchone()
        if not acct:
            raise HTTPException(404, "找不到此考生")
        result = history.current_resume(cur, candidate_id)
        result["created_at"] = acct["created_at"]
        cur.execute("SELECT version, updated_at FROM candidate_profile WHERE candidate_id = %s ORDER BY version",
                    (candidate_id,))
        result["profile_versions"] = cur.fetchall()
        cur.execute("SELECT application_id, session_id, subject_id, applied_at, is_paid, ticket_number, "
                    "prelim_result, secondary_result FROM exam_application WHERE candidate_id = %s "
                    "ORDER BY applied_at", (candidate_id,))
        result["applications"] = cur.fetchall()
        return result


# ---------------- 繳費與准考證 ----------------
@router.post("/sessions/{session_id}/payments", summary="登錄出納組回傳的已繳費名單")
def mark_payments(session_id: str, body: schemas.PaymentIn, conn: psycopg.Connection = Depends(get_conn)):
    if not body.application_ids and not body.candidate_ids:
        raise HTTPException(400, "請提供 application_ids 或 candidate_ids")
    with conn.cursor() as cur:
        _session(cur, session_id)
        cur.execute(
            """UPDATE exam_application SET is_paid = %s
               WHERE session_id = %s AND (application_id = ANY(%s) OR candidate_id = ANY(%s))
               RETURNING application_id, candidate_id""",
            (body.is_paid, session_id, body.application_ids, [c.upper() for c in body.candidate_ids]),
        )
        updated = cur.fetchall()
    found_apps = {r["application_id"] for r in updated}
    found_cids = {r["candidate_id"] for r in updated}
    return {
        "updated": len(updated),
        "not_found_application_ids": [i for i in body.application_ids if i not in found_apps],
        "not_found_candidate_ids": [c for c in body.candidate_ids if c.upper() not in found_cids],
    }


@router.post("/sessions/{session_id}/tickets", summary="為已繳費、尚無准考證的考生配發准考證號碼")
def assign_tickets(session_id: str, body: Optional[schemas.TicketIn] = None,
                   conn: psycopg.Connection = Depends(get_conn)):
    """號碼 = 場次ID + 科別ID + 4 位流水號，各科依報名時間排序，接續已配發的最大號。

    可傳 application_ids 只配發給試務人員核定的報名（例如排除資格待複核者）；
    其中未繳費、已有號碼或不屬於本場次的，列在 skipped_application_ids。
    """
    ids = body.application_ids if body else None
    with conn.cursor() as cur:
        s = _session(cur, session_id, lock=True)  # 鎖場次，避免兩人同時配號
        if db_now(cur) <= s["registration_end_at"]:
            raise HTTPException(400, "報名尚未截止，不能配發准考證")
        cur.execute(
            """WITH base AS (
                   SELECT subject_id, COALESCE(MAX(RIGHT(ticket_number, 4)::int), 0) AS last_no
                   FROM exam_application WHERE session_id = %(s)s AND ticket_number IS NOT NULL
                   GROUP BY subject_id),
               todo AS (
                   SELECT a.application_id, a.subject_id,
                          COALESCE(b.last_no, 0)
                            + ROW_NUMBER() OVER (PARTITION BY a.subject_id ORDER BY a.applied_at, a.application_id) AS no
                   FROM exam_application a LEFT JOIN base b ON b.subject_id = a.subject_id
                   WHERE a.session_id = %(s)s AND a.is_paid AND a.ticket_number IS NULL
                     AND (%(ids)s::bigint[] IS NULL OR a.application_id = ANY(%(ids)s::bigint[])))
               UPDATE exam_application a
               SET ticket_number = %(s)s || t.subject_id || LPAD(t.no::text, 4, '0')
               FROM todo t WHERE a.application_id = t.application_id
               RETURNING a.application_id, a.candidate_id, a.subject_id, a.ticket_number""",
            {"s": session_id, "ids": ids},
        )
        rows = cur.fetchall()  # 流水號超過 9999 時，資料表的 CHECK 會擋下並回傳 400
    done = {r["application_id"] for r in rows}
    return {"assigned": len(rows), "tickets": sorted(rows, key=lambda r: r["ticket_number"]),
            "skipped_application_ids": [i for i in (ids or []) if i not in done]}


# ---------------- 登分 ----------------
def _record_scores(cur, session_id: str, stage: Literal["prelim", "secondary"], items) -> dict:
    col = f"{stage}_score"
    updated, missing = 0, []
    for it in items:
        if it.ticket_number is not None:
            where, key = "ticket_number = %s", it.ticket_number
        else:
            where, key = "application_id = %s", it.application_id
        cur.execute(
            f"UPDATE exam_application SET {col} = %s WHERE session_id = %s AND {where} "
            "AND ticket_number IS NOT NULL",
            (it.score, session_id, key),
        )
        if cur.rowcount == 1:
            updated += 1
        else:
            missing.append(key)
    return {"updated": updated, "not_found": missing}


@router.put("/sessions/{session_id}/scores/prelim", summary="批次登錄初試成績（依准考證號碼或報名序號）")
def record_prelim(session_id: str, body: schemas.ScoresIn, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        _session(cur, session_id)
        return _record_scores(cur, session_id, "prelim", body.items)


@router.put("/sessions/{session_id}/scores/secondary",
            summary="批次登錄複試成績（只限具複試資格者）")
def record_secondary(session_id: str, body: schemas.ScoresIn, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        _session(cur, session_id)
        return _record_scores(cur, session_id, "secondary", body.items)


# ---------------- 初試／複試結果：試務人員核定 ----------------
# 計畫書：「結果及資格由試務人員核定」，且「不假定由分數及門檻唯一決定」。
# 因此：
#   1. suggest：只依門檻（與員額）算出「建議結果」，不寫入資料庫，供試務人員參考。
#   2. results：試務人員逐筆核定結果（主要流程），可以和建議不同。
#   3. decide：試務人員也可一鍵「採用建議」；預設只填尚未核定的，不覆蓋已人工核定的結果。
PRELIM_SUGGEST = """
    SELECT a.application_id, a.ticket_number, a.candidate_id, a.subject_id,
           a.prelim_score, q.prelim_threshold,
           CASE WHEN q.prelim_threshold IS NULL THEN NULL
                WHEN a.prelim_score >= q.prelim_threshold THEN '通過' ELSE '未通過' END AS suggested_result,
           CASE WHEN q.prelim_threshold IS NULL THEN '尚未設定門檻'
                WHEN a.prelim_score IS NULL THEN '缺考或尚未登分'
                WHEN a.prelim_score >= q.prelim_threshold THEN '達門檻' ELSE '未達門檻' END AS reason,
           a.prelim_result AS current_result, a.is_secondary_qualified
    FROM exam_application a
    JOIN session_subject_quota q ON q.session_id = a.session_id AND q.subject_id = a.subject_id
    WHERE a.session_id = %(s)s AND a.ticket_number IS NOT NULL
"""

SECONDARY_SUGGEST = """
    WITH ranked AS (
        SELECT a.application_id, a.ticket_number, a.candidate_id, a.subject_id,
               a.secondary_score, q.secondary_threshold, q.quota, a.secondary_result,
               a.secondary_score >= q.secondary_threshold AS passed,
               ROW_NUMBER() OVER (PARTITION BY a.subject_id
                                  ORDER BY (a.secondary_score >= q.secondary_threshold) DESC NULLS LAST,
                                           a.secondary_score DESC NULLS LAST, a.application_id) AS rk
        FROM exam_application a
        JOIN session_subject_quota q ON q.session_id = a.session_id AND q.subject_id = a.subject_id
        WHERE a.session_id = %(s)s AND a.is_secondary_qualified)
    SELECT application_id, ticket_number, candidate_id, subject_id, secondary_score, secondary_threshold, quota,
           CASE WHEN secondary_threshold IS NULL THEN NULL
                WHEN passed AND rk <= quota THEN '正取'
                WHEN passed THEN '備取' ELSE '未錄取' END AS suggested_result,
           CASE WHEN secondary_threshold IS NULL THEN '尚未設定門檻'
                WHEN secondary_score IS NULL THEN '缺考或尚未登分'
                WHEN passed AND rk <= quota THEN '達門檻且在員額內（第 ' || rk || ' 名）'
                WHEN passed THEN '達門檻但超出員額（第 ' || rk || ' 名）' ELSE '未達門檻' END AS reason,
           secondary_result AS current_result, rk
    FROM ranked
"""


def _suggestions(cur, session_id: str, stage: Literal["prelim", "secondary"]) -> list[dict]:
    sql = PRELIM_SUGGEST if stage == "prelim" else SECONDARY_SUGGEST
    cur.execute(sql + " ORDER BY subject_id, ticket_number", {"s": session_id})
    return cur.fetchall()


@router.get("/sessions/{session_id}/prelim/suggest",
            summary="初試建議結果（依門檻計算，不寫入；供試務人員核定參考）")
def suggest_prelim(session_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        _session(cur, session_id)
        return _suggestions(cur, session_id, "prelim")


@router.get("/sessions/{session_id}/secondary/suggest",
            summary="複試建議結果（依門檻與員額排序計算，不寫入；供試務人員核定參考）")
def suggest_secondary(session_id: str, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        _session(cur, session_id)
        return _suggestions(cur, session_id, "secondary")


def _key_where(it) -> tuple[str, object]:
    if it.ticket_number is not None:
        return "ticket_number = %s", it.ticket_number
    return "application_id = %s", it.application_id


@router.put("/sessions/{session_id}/results/prelim",
            summary="試務人員核定初試結果與複試資格（可與門檻建議不同）")
def set_prelim_results(session_id: str, body: schemas.PrelimResultsIn,
                       conn: psycopg.Connection = Depends(get_conn)):
    updated, missing = 0, []
    with conn.cursor() as cur:
        _session(cur, session_id, lock=True)
        for it in body.items:
            where, key = _key_where(it)
            qualified = it.is_secondary_qualified
            if qualified is None:
                qualified = it.result == "通過"
            cur.execute(
                f"UPDATE exam_application SET prelim_result = %s, is_secondary_qualified = %s "
                f"WHERE session_id = %s AND {where} AND ticket_number IS NOT NULL",
                (it.result, qualified, session_id, key),
            )
            if cur.rowcount == 1:
                updated += 1
            else:
                missing.append(key)
    return {"updated": updated, "not_found": missing}


@router.put("/sessions/{session_id}/results/secondary",
            summary="試務人員核定複試結果（正取／備取／未錄取；限具複試資格者）")
def set_secondary_results(session_id: str, body: schemas.SecondaryResultsIn,
                          conn: psycopg.Connection = Depends(get_conn)):
    updated, missing, found = 0, [], []
    with conn.cursor() as cur:
        _session(cur, session_id, lock=True)
        # 先把這批全部清空，再依序寫入：名次有 UNIQUE 限制，直接互換名次會在中途撞號
        for it in body.items:
            where, key = _key_where(it)
            cur.execute(
                f"UPDATE exam_application SET secondary_result = NULL, secondary_rank = NULL "
                f"WHERE session_id = %s AND {where} AND is_secondary_qualified RETURNING application_id",
                (session_id, key),
            )
            row = cur.fetchone()
            if row:
                updated += 1
                found.append((it, row["application_id"]))
            else:
                missing.append(key)
        # 有指定名次的先寫，沒指定的再接在該組最後
        for it, app_id in sorted(found, key=lambda x: x[0].rank is None):
            _write_secondary(cur, app_id, it.result, it.rank)
    return {"updated": updated, "not_found": missing}


def _write_secondary(cur, application_id: int, result: Optional[str], rank: Optional[int]) -> None:
    """寫入複試結果與名次；正取／備取沒給名次時，排在同場次同科同結果的最後一名之後。"""
    if result not in ("正取", "備取"):
        rank = None
    elif rank is None:
        cur.execute("""SELECT COALESCE(MAX(y.secondary_rank), 0) + 1 AS next
                       FROM exam_application y JOIN exam_application a ON a.application_id = %s
                       WHERE y.session_id = a.session_id AND y.subject_id = a.subject_id
                         AND y.secondary_result = %s""", (application_id, result))
        rank = cur.fetchone()["next"]
    cur.execute("UPDATE exam_application SET secondary_result = %s, secondary_rank = %s WHERE application_id = %s",
                (result, rank, application_id))


def _apply_suggestions(cur, session_id: str, stage: Literal["prelim", "secondary"], overwrite: bool) -> dict:
    _session(cur, session_id, lock=True)
    rows = _suggestions(cur, session_id, stage)
    no_threshold = sorted({r["subject_id"] for r in rows if r["suggested_result"] is None})
    todo = [r for r in rows if r["suggested_result"] is not None
            and (overwrite or r["current_result"] is None)]
    if stage == "secondary":  # 先清空再依建議名次順序寫入（名次不可重複）
        todo.sort(key=lambda r: (r["subject_id"], r["rk"]))
        for r in todo:
            cur.execute("UPDATE exam_application SET secondary_result = NULL, secondary_rank = NULL "
                        "WHERE application_id = %s", (r["application_id"],))
    for r in todo:
        if stage == "prelim":
            cur.execute("UPDATE exam_application SET prelim_result = %s, is_secondary_qualified = %s "
                        "WHERE application_id = %s",
                        (r["suggested_result"], r["suggested_result"] == "通過", r["application_id"]))
        else:
            _write_secondary(cur, r["application_id"], r["suggested_result"], None)
    out = _summary([{"subject_id": r["subject_id"], "result": r["suggested_result"]} for r in todo], "result")
    out["kept_manual"] = sum(1 for r in rows if r["suggested_result"] is not None
                             and r["current_result"] is not None and not overwrite)
    out["subjects_without_threshold"] = no_threshold
    return out


@router.post("/sessions/{session_id}/prelim/decide",
             summary="採用初試建議結果（預設只填尚未核定者，不覆蓋人工核定）")
def decide_prelim(session_id: str, overwrite: bool = False, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        return _apply_suggestions(cur, session_id, "prelim", overwrite)


@router.post("/sessions/{session_id}/secondary/decide",
             summary="採用複試建議結果（預設只填尚未核定者，不覆蓋人工核定）")
def decide_secondary(session_id: str, overwrite: bool = False, conn: psycopg.Connection = Depends(get_conn)):
    """建議規則：各科複試成績 >= 門檻者依分數高低排序，前 quota 名正取，其餘達門檻者備取，其他未錄取。"""
    with conn.cursor() as cur:
        return _apply_suggestions(cur, session_id, "secondary", overwrite)


def _summary(rows: list[dict], col: str) -> dict:
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        out.setdefault(r["subject_id"], {}).setdefault(r[col], 0)
        out[r["subject_id"]][r[col]] += 1
    return {"updated": len(rows), "by_subject": out}


# ---------------- 匯出（報名當下履歷）----------------
@router.get("/sessions/{session_id}/export",
            summary="匯出本場次所有報名者當初留存的履歷（json / csv / html 可列印 / pdf 書面履歷表）")
def export(session_id: str, format: Literal["json", "csv", "html", "pdf"] = Query("json"),
           subject_id: Optional[str] = None, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        s = _session(cur, session_id)
        sql, params = "SELECT application_id, candidate_id FROM exam_application WHERE session_id = %s", [session_id]
        if subject_id:
            sql += " AND subject_id = %s"
            params.append(subject_id)
        cur.execute(sql + " ORDER BY subject_id, ticket_number NULLS LAST, applied_at", params)
        rows = cur.fetchall()
        filename = f"{session_id}{'_' + subject_id if subject_id else ''}_applications"
        if format == "pdf":
            items = [pdf.resume_data(cur, r["candidate_id"], session_id) for r in rows]
            return _pdf_response(items, filename)
        apps = [_application_detail(cur, r["application_id"]) for r in rows]
    if format == "json":
        body = json.dumps(jsonable_encoder(apps), ensure_ascii=False, indent=2)
        return Response(body, media_type="application/json; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}.json"'})
    if format == "csv":
        return Response("﻿" + _to_csv(apps), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'})
    return HTMLResponse(_to_html(s, apps))


@router.post("/resumes/pdf", summary="批次匯出書面履歷表 PDF（最新履歷或某場次報名當下的履歷）")
def export_resumes_pdf(body: schemas.ResumeExportIn, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        items = [pdf.resume_data(cur, t.candidate_id, t.session_id) for t in body.targets]
    name = body.targets[0].session_id or "latest" if len(body.targets) > 1 else body.targets[0].candidate_id
    return _pdf_response(items, f"resumes_{name}")


def _pdf_response(items: list[dict], filename: str) -> Response:
    if not items:
        raise HTTPException(404, "沒有可匯出的履歷")
    return Response(pdf.build_pdf(items), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'})


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    return str(v)


def _edu_text(rows):
    return "；".join(f"{r['degree_level']} {r['school_name']} {r['major_department']} {r['edu_status']}"
                    f"{(' ' + r['graduation_year_month']) if r['graduation_year_month'] else ''}" for r in rows)


def _cte_text(rows):
    return "；".join(f"{r['subject_id']} {r['cert_number']}（{r['program_school']}）" for r in rows)


def _cert_text(rows):
    return "；".join(f"{r['subject_id']} {r['certificate_number']}（{r['issue_date']}）" for r in rows)


def _exp_text(rows):
    return "；".join(f"{r['school_name']} {r['job_title']} {r['start_date']}~{_fmt(r['end_date']) or '迄今'}"
                    for r in rows)


def _to_csv(apps: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["報名序號", "准考證號碼", "科別", "身分證字號", "姓名", "性別", "生日", "電話", "Email",
                "通訊地址", "戶籍地址", "兵役", "實習學校", "學歷", "師資職前教育證明", "教師證書", "服務經歷",
                "利益衝突申報", "已繳費", "初試成績", "初試結果", "複試資格", "複試成績", "複試結果", "報名時間"])
    for a in apps:
        snap, p = a["resume_snapshot"], a["resume_snapshot"]["profile"]
        w.writerow([
            a["application_id"], _fmt(a["ticket_number"]), a["subject_name"], a["candidate_id"],
            p["last_name"] + p["first_name"], p["gender"], p["birth_date"], p["phone_number"], p["email"],
            p["contact_address"], p["permanent_address"], p["military_status"], _fmt(p["internship_school"]),
            _edu_text(snap["education"]), _cte_text(snap["cte"]), _cert_text(snap["certificates"]),
            _exp_text(snap["experience"]),
            "；".join(f"{c['stakeholder_name']}（{c['relationship']}）" for c in a["coi_declarations"]),
            _fmt(a["is_paid"]), _fmt(a["prelim_score"]), _fmt(a["prelim_result"]),
            _fmt(a["is_secondary_qualified"]), _fmt(a["secondary_score"]), _fmt(a["secondary_result"]),
            a["applied_at"],
        ])
    return buf.getvalue()


def _to_html(s: dict, apps: list[dict]) -> str:
    e = lambda v: html.escape(_fmt(v))  # noqa: E731
    pages = []
    for a in apps:
        snap, p = a["resume_snapshot"], a["resume_snapshot"]["profile"]
        rows = [
            ("准考證號碼", a["ticket_number"]), ("報考科別", a["subject_name"]),
            ("身分證字號", a["candidate_id"]), ("姓名", p["last_name"] + p["first_name"]),
            ("性別", p["gender"]), ("出生日期", p["birth_date"]), ("電話", p["phone_number"]),
            ("Email", p["email"]), ("通訊地址", p["contact_address"]), ("戶籍地址", p["permanent_address"]),
            ("兵役狀況", p["military_status"]), ("實習學校", p["internship_school"]),
            ("學歷", _edu_text(snap["education"])), ("師資職前教育證明", _cte_text(snap["cte"])),
            ("教師證書", _cert_text(snap["certificates"])), ("學校服務經歷", _exp_text(snap["experience"])),
            ("利益衝突申報", "；".join(f"{c['stakeholder_name']}（{c['relationship']}）"
                                    for c in a["coi_declarations"]) or "無"),
            ("報名時間", a["applied_at"]), ("履歷版本", f"第 {a['profile_version']} 版"),
        ]
        trs = "".join(f"<tr><th>{html.escape(k)}</th><td>{e(v)}</td></tr>" for k, v in rows)
        pages.append(f'<section><h2>{e(s["session_name"])}　報名表</h2>'
                     f'<p>報名序號 {a["application_id"]}</p><table>{trs}</table></section>')
    return f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>{e(s['session_id'])} 報名資料匯出</title>
<style>body{{font-family:"Noto Sans TC","Microsoft JhengHei",sans-serif;margin:24px}}
section{{page-break-after:always;margin-bottom:32px}}table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #888;padding:6px 8px;text-align:left;vertical-align:top}}th{{width:9em;background:#f0f0f0}}
</style></head><body>{''.join(pages) or '<p>本場次沒有報名資料</p>'}</body></html>"""


# ---------------- NoSQL（MongoDB）履歷快照：展示查詢 ----------------
def _mongo(fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"MongoDB 目前無法使用：{e.__class__.__name__}") from e


@router.get("/candidates/{candidate_id}/resume-snapshots",
            summary="某位考生的所有履歷修改紀錄（MongoDB 快照，新的在前）")
def resume_snapshots(candidate_id: str, conn: psycopg.Connection = Depends(get_conn)):
    return _mongo(snapshots.history_of, conn.info.dbname, candidate_id.strip().upper())


@router.get("/resume-snapshots/stats", summary="各種履歷修改原因（trigger）的次數統計（MongoDB aggregation）")
def resume_snapshot_stats(start: Optional[str] = Query(None, description="起始時間，例如 2026-09-01"),
                          end: Optional[str] = Query(None, description="結束時間（不含），例如 2026-10-01"),
                          conn: psycopg.Connection = Depends(get_conn)):
    return _mongo(snapshots.trigger_stats, conn.info.dbname, start, end)
