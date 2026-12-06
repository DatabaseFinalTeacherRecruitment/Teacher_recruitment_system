"""考生端：個資版本、四類學經歷、履歷預覽、報名、查詢准考證與成績。"""
# 注意：本檔不可加 `from __future__ import annotations`，
# 否則 FastAPI 無法解析迴圈中動態指定的請求模型（Model）。
import psycopg
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from .. import history, schemas
from ..config import UPLOAD_DIR
from ..db import db_now, get_conn
from ..rules import eligibility_problems, is_published, status_of
from ..security import current_candidate

router = APIRouter(prefix="/me", tags=["考生"])


# ---------------- 個人資料 ----------------
@router.get("/profile", summary="目前（最新版）個人資料")
def get_profile(cid: str = Depends(current_candidate), conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        p = history.latest_profile(cur, cid)
    if not p:
        raise HTTPException(404, "尚未建立個人資料")
    return p


@router.get("/profile/versions", summary="個人資料所有歷史版本")
def profile_versions(cid: str = Depends(current_candidate), conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM candidate_profile WHERE candidate_id = %s ORDER BY version", (cid,))
        return cur.fetchall()


@router.put("/profile", summary="更正個人資料（新增一個版本，舊版保留）")
def update_profile(body: schemas.ProfileIn, cid: str = Depends(current_candidate),
                   conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        history.lock_candidate(cur, cid)
        t = history.next_event_time(cur, cid)
        return history.insert_profile_version(cur, cid, body.model_dump(), t)


MAX_PHOTO_BYTES = 2 * 1024 * 1024


def _image_ext(data: bytes):
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


@router.post("/photo", summary="上傳大頭照（JPG／PNG，2 MB 內；新增一個個資版本，舊照片保留）")
def upload_photo(file: UploadFile = File(...), cid: str = Depends(current_candidate),
                 conn: psycopg.Connection = Depends(get_conn)):
    """照片屬於個資（計畫書 1.1.1），換照片 = 更正個資：新增一版 photo_url 指向新檔，
    舊版本與舊檔案保留，已報名場次的履歷快照仍顯示當時的照片。"""
    data = file.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(400, "照片不可超過 2 MB")
    ext = _image_ext(data)
    if ext is None:
        raise HTTPException(400, "照片須為 JPG 或 PNG 格式")
    with conn.cursor() as cur:
        history.lock_candidate(cur, cid)
        t = history.next_event_time(cur, cid)
        p = history.latest_profile(cur, cid)
        if p is None:
            raise HTTPException(400, "請先填寫個人資料")
        name = f"{cid}_{t:%Y%m%d%H%M%S%f}.{ext}"
        fields = {f: p[f] for f in history.PROFILE_FIELDS}
        fields["photo_url"] = f"photos/uploads/{name}"
        new = history.insert_profile_version(cur, cid, fields, t)
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        ignore = UPLOAD_DIR / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n", encoding="utf-8")
        (UPLOAD_DIR / name).write_bytes(data)  # 寫檔失敗會拋例外，交易一併回滾
        return new


# ---------------- 四類學經歷（同一套規則）----------------
def _register_history_routes(h: history.HistoryTable) -> None:
    base = f"/{h.key}"
    Model = h.model

    @router.get(base, summary=f"目前有效的{h.label}", name=f"list_{h.key}")
    def list_rows(include_history: bool = False, cid: str = Depends(current_candidate),
                  conn: psycopg.Connection = Depends(get_conn)):
        with conn.cursor() as cur:
            if include_history:
                cur.execute(f"SELECT * FROM {h.table} WHERE candidate_id = %s "
                            f"ORDER BY created_at, {h.pk}", (cid,))
                return cur.fetchall()
            return history.active_rows(cur, h, cid)

    @router.post(base, status_code=201, summary=f"新增{h.label}", name=f"add_{h.key}")
    def add_row(body: Model, cid: str = Depends(current_candidate),  # type: ignore[valid-type]
                conn: psycopg.Connection = Depends(get_conn)):
        with conn.cursor() as cur:
            history.lock_candidate(cur, cid)
            t = history.next_event_time(cur, cid)
            return history.insert_history_row(cur, h, cid, body.model_dump(), t)

    @router.put(base + "/{row_id}", summary=f"修改{h.label}（舊列失效、新增新列）",
                name=f"update_{h.key}")
    def update_row(row_id: int, body: Model, cid: str = Depends(current_candidate),  # type: ignore[valid-type]
                   conn: psycopg.Connection = Depends(get_conn)):
        with conn.cursor() as cur:
            history.lock_candidate(cur, cid)
            t = history.next_event_time(cur, cid)
            history.close_history_row(cur, h, cid, row_id, t)
            return history.insert_history_row(cur, h, cid, body.model_dump(), t)

    @router.delete(base + "/{row_id}", status_code=204, summary=f"刪除{h.label}（只關閉有效期間）",
                   name=f"delete_{h.key}")
    def delete_row(row_id: int, cid: str = Depends(current_candidate),
                   conn: psycopg.Connection = Depends(get_conn)):
        with conn.cursor() as cur:
            history.lock_candidate(cur, cid)
            t = history.next_event_time(cur, cid)
            history.close_history_row(cur, h, cid, row_id, t)


for _h in history.HISTORY_TABLES.values():
    _register_history_routes(_h)


# ---------------- 履歷預覽 ----------------
@router.get("/resume", summary="目前完整履歷（送出報名前預覽）")
def resume(cid: str = Depends(current_candidate), conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        return history.current_resume(cur, cid)


@router.get("/eligibility", summary="檢查是否符合某場次某科別的報考資格")
def check_eligibility(session_id: str, subject_id: str, cid: str = Depends(current_candidate),
                      conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        session = _get_session(cur, session_id)
        problems = eligibility_problems(cur, session, cid, subject_id)
    return {"eligible": not problems, "status": status_of(problems), "problems": problems,
            "note": "不符合仍可報名，將由試務人員複核" if problems else ""}


# ---------------- 報名 ----------------
def _get_session(cur, session_id: str) -> dict:
    cur.execute("SELECT * FROM exam_session WHERE session_id = %s", (session_id,))
    s = cur.fetchone()
    if not s:
        raise HTTPException(404, "找不到此場次")
    return s


@router.post("/applications", status_code=201, summary="送出報名（鎖定當下履歷版本，送出後不可修改）")
def apply(body: schemas.ApplicationIn, cid: str = Depends(current_candidate),
          conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        history.lock_candidate(cur, cid)
        t = history.next_event_time(cur, cid)
        s = _get_session(cur, body.session_id)
        if not (s["registration_start_at"] <= t <= s["registration_end_at"]):
            raise HTTPException(400, "目前不在本場次的報名期間內")
        cur.execute("SELECT 1 FROM session_subject_quota WHERE session_id = %s AND subject_id = %s",
                    (body.session_id, body.subject_id))
        if cur.fetchone() is None:
            raise HTTPException(400, "本場次未開放此科別")
        cur.execute("SELECT 1 FROM exam_application WHERE candidate_id = %s AND session_id = %s",
                    (cid, body.session_id))
        if cur.fetchone():
            raise HTTPException(409, "同一場次限報一科，您已報名過本場次")
        # 資格由試務人員核定（計畫書 1.1.4）：不符者仍可報名，標為「待複核」並提示考生
        problems = eligibility_problems(cur, s, cid, body.subject_id)
        profile = history.latest_profile(cur, cid)
        if profile is None:
            raise HTTPException(400, "請先填寫個人資料")
        cur.execute(
            """INSERT INTO exam_application (candidate_id, profile_version, session_id, subject_id, applied_at)
               VALUES (%s, %s, %s, %s, %s) RETURNING application_id, applied_at""",
            (cid, profile["version"], body.session_id, body.subject_id, t),
        )
        app = cur.fetchone()
        for c in body.coi_declarations:
            cur.execute(
                "INSERT INTO application_coi_declaration (application_id, stakeholder_name, relationship) "
                "VALUES (%s, %s, %s)",
                (app["application_id"], c.stakeholder_name, c.relationship),
            )
        return {
            "application_id": app["application_id"],
            "session_id": body.session_id,
            "subject_id": body.subject_id,
            "profile_version": profile["version"],
            "applied_at": app["applied_at"],
            "fee": s["fee"],
            "eligibility_status": status_of(problems),
            "eligibility_problems": problems,
        }


APP_SELECT = """
    SELECT a.*, s.session_name, sb.subject_name, s.fee,
           s.is_ticket_open, s.ticket_open_at, s.is_prelim_open, s.prelim_open_at,
           s.is_secondary_open, s.secondary_open_at
    FROM exam_application a
    JOIN exam_session s ON s.session_id = a.session_id
    JOIN subject sb ON sb.subject_id = a.subject_id
"""


def candidate_view(a: dict, now) -> dict:
    """依公告開關與開放時間，只回傳考生目前可以看到的欄位。"""
    ticket = is_published(a["is_ticket_open"], a["ticket_open_at"], now)
    prelim = is_published(a["is_prelim_open"], a["prelim_open_at"], now)
    secondary = is_published(a["is_secondary_open"], a["secondary_open_at"], now)
    return {
        "application_id": a["application_id"],
        "session_id": a["session_id"],
        "session_name": a["session_name"],
        "subject_id": a["subject_id"],
        "subject_name": a["subject_name"],
        "profile_version": a["profile_version"],
        "applied_at": a["applied_at"],
        "fee": a["fee"],
        "is_paid": a["is_paid"],
        "ticket_published": ticket,
        "ticket_number": a["ticket_number"] if ticket else None,
        "prelim_published": prelim,
        "prelim_score": a["prelim_score"] if prelim else None,
        "prelim_result": a["prelim_result"] if prelim else None,
        "is_secondary_qualified": a["is_secondary_qualified"] if prelim else None,
        "secondary_published": secondary,
        "secondary_score": a["secondary_score"] if secondary else None,
        "secondary_result": a["secondary_result"] if secondary else None,
    }


@router.get("/applications", summary="我的報名紀錄（含已公告的准考證號碼與成績）")
def my_applications(cid: str = Depends(current_candidate), conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        now = db_now(cur)
        cur.execute(APP_SELECT + " WHERE a.candidate_id = %s ORDER BY a.applied_at DESC", (cid,))
        return [candidate_view(a, now) for a in cur.fetchall()]


@router.get("/applications/{application_id}", summary="單筆報名：報名當下鎖定的履歷與利益衝突申報")
def my_application(application_id: int, cid: str = Depends(current_candidate),
                   conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        now = db_now(cur)
        cur.execute(APP_SELECT + " WHERE a.application_id = %s AND a.candidate_id = %s",
                    (application_id, cid))
        a = cur.fetchone()
        if not a:
            raise HTTPException(404, "找不到此報名紀錄")
        view = candidate_view(a, now)
        cur.execute("SELECT stakeholder_name, relationship FROM application_coi_declaration "
                    "WHERE application_id = %s ORDER BY stakeholder_name", (application_id,))
        view["coi_declarations"] = cur.fetchall()
        view["resume_snapshot"] = history.resume_snapshot(cur, cid, a["profile_version"], a["applied_at"])
        return view
