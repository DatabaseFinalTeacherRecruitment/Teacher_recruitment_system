"""前端（Flask 網頁）與後端（backend/ 的 FastAPI 程式碼 + PostgreSQL）之間的橋接層。

前端 routes/*.py 裡原本「待後端實作」的 *_from_db / *_to_db 函式，全部改成呼叫這裡。
這裡直接使用 backend/app 的程式（個資版本、學經歷有效期間、考生列鎖、事件時間 T、
報名鎖定履歷、資格檢查、准考證配號、PDF 履歷表），所以只要啟動前端網站，
就是一套連到真正資料庫的完整系統，不需要另外開 FastAPI。

前端顯示文字與資料庫值的對照（前端為主，在這裡轉換）：
- 科別名稱：不轉換，前端輸入什麼就存什麼、顯示什麼
- 初試結果：資料庫「通過／未通過」→ 前端「錄取複試／未錄取」
- 複試結果：資料庫「正取／備取／未錄取」→ 前端「正取1、備取2…」（名次依同科複試成績由高到低計算）
- 學歷：資料庫「高中」→ 前端「高中職」
"""
from __future__ import annotations

import base64
import binascii
import csv
import io
import re
import sys
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

import psycopg  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app import history, pdf, rules, schemas, snapshots  # noqa: E402
from app.config import PHOTO_DIR, UPLOAD_DIR, settings  # noqa: E402
from app.db import create_pool, db_now  # noqa: E402
from app.routers import admin as A  # noqa: E402
from app.routers import auth as AU  # noqa: E402
from app.routers import candidate as C  # noqa: E402

DATA_DIR = PHOTO_DIR.parent           # photo_url 為 "photos/..."，相對於 data/
NO_PHOTO = "photos/none"              # 註冊時沒有上傳照片

# 報名頁顯示的匯款資訊（資料庫沒有這些欄位，沿用前端畫面的設定）
from school_config import PAYMENT_ACCOUNT_NAME, PAYMENT_BANK_ACCOUNT, PAYMENT_BANK_NAME  # noqa: E402

# 全校共用收款專戶（全組決定：所有場次同一帳號，匯款備註填報名編號 application_id）
BANK_INFO = {
    "bank_name": PAYMENT_BANK_NAME,
    "bank_account": PAYMENT_BANK_ACCOUNT,
    "account_name": PAYMENT_ACCOUNT_NAME,
}


class BridgeError(Exception):
    """要顯示給使用者的錯誤訊息。"""


# ==============================================================================
# 連線與錯誤處理
# ==============================================================================
_pool = None


def _get_pool():
    global _pool
    if _pool is None:
        _pool = create_pool(settings.database_url, settings.timezone)
    return _pool


FIELD_LABELS = {
    "email": "Email", "last_name": "姓", "first_name": "名", "gender": "性別", "phone_number": "電話",
    "birth_date": "出生日期", "contact_address": "通訊地址", "permanent_address": "戶籍地址",
    "military_status": "兵役狀況", "internship_school": "實習學校", "candidate_id": "身分證字號",
    "password": "密碼", "degree_level": "學位", "school_name": "學校名稱", "major_department": "系所",
    "edu_status": "就學狀態", "graduation_year_month": "畢業年月（YYYYMM）", "cert_number": "職前教育證明書字號",
    "program_school": "培育學校", "te_credits": "教育專業學分", "subject_credits": "專門學分",
    "subject_id": "科別", "certificate_number": "教師證書字號", "issue_date": "發證日期",
    "job_title": "職稱", "start_date": "起聘日期", "end_date": "離職日期", "session_name": "場次名稱",
    "session_id": "場次代碼（例如 11507）", "fee": "報名費", "quota": "缺額", "stakeholder_name": "關係人姓名",
    "relationship": "關係", "remarks": "備註", "score": "分數（0~100）",
}

_DATE_ORDER = "關鍵期程日期先後順序不符規定（查詢開放 ≤ 報名開放 < 報名截止 ≤ 初試日 ≤ 複試日 ≤ 查詢截止）"
CHECK_MESSAGES = {  # 資料表 CHECK 條件名稱 -> 白話訊息（名稱由 PostgreSQL 依 schema.sql 順序自動產生）
    **{f"exam_session_check{i}": _DATE_ORDER for i in ("", "1", "2", "3", "4", "5")},
    **{f"exam_session_check{i}": "勾選資料已就緒前，請先設定開放查詢時間" for i in ("6", "7", "8")},
    "exam_session_session_id_check": "場次代碼須為 5 碼數字（學年度 3 碼 + 序號 2 碼，例如 11507）",
    "exam_application_check1": "未繳費者不能配發准考證",
    "exam_application_check2": "未具複試資格（初試未錄取）者不可登錄複試成績",
    "exam_application_check3": "未具複試資格（初試未錄取）者不可登錄複試結果",
    "exam_application_prelim_score_check": "分數須介於 0 到 100",
    "exam_application_secondary_score_check": "分數須介於 0 到 100",
    "candidate_education_degree_level_check": "學位只能是高中、學士、碩士、博士",
    "chk_education_graduation": "畢業者必須填寫畢業年月",
}


def _validation_text(e: ValidationError) -> str:
    err = e.errors()[0]
    field = next((str(x) for x in reversed(err.get("loc", ())) if isinstance(x, str)), "")
    label = FIELD_LABELS.get(field, field)
    msg = err.get("msg", "")
    if msg.startswith("Value error, "):
        return msg.removeprefix("Value error, ")
    return f"「{label}」格式不正確或未填寫" if label else "資料格式不正確"


def _db_text(e: psycopg.Error) -> str:
    diag = getattr(e, "diag", None)
    name = (diag.constraint_name or "") if diag else ""
    table = (diag.table_name or "") if diag else ""
    if isinstance(e, psycopg.errors.CheckViolation):
        return CHECK_MESSAGES.get(name, f"資料不符合資料庫規則（{table}.{name}）")
    if isinstance(e, psycopg.errors.ForeignKeyViolation):
        return "這筆資料已被其他紀錄使用（或引用的資料不存在），無法執行"
    if isinstance(e, psycopg.errors.UniqueViolation):
        return "資料重複：同一代碼或名稱已存在"
    if isinstance(e, psycopg.errors.StringDataRightTruncation):
        return "文字太長，超過欄位長度"
    return "資料庫錯誤：" + str(e).splitlines()[0]


@contextmanager
def tx():
    """一次操作 = 一筆交易：成功 COMMIT；任何錯誤 ROLLBACK 並轉成 BridgeError。"""
    try:
        pool = _get_pool()
        with pool.connection() as conn:
            try:
                yield conn
            except BaseException:
                snapshots.discard(conn)
                raise
        snapshots.after_commit(conn, pool)  # COMMIT 成功後才寫 MongoDB 履歷快照
    except HTTPException as e:
        raise BridgeError(str(e.detail)) from e
    except ValidationError as e:
        raise BridgeError(_validation_text(e)) from e
    except psycopg.errors.DataError as e:
        raise BridgeError(_db_text(e)) from e
    except psycopg.errors.IntegrityError as e:
        raise BridgeError(_db_text(e)) from e


@contextmanager
def cursor():
    with tx() as conn, conn.cursor() as cur:
        yield cur


# ==============================================================================
# 格式轉換小工具
# ==============================================================================
def subject_label(name: str | None) -> str:
    """科別名稱原樣顯示（不再自動補「科」）。"""
    return name or ""


def subject_db_name(label: str) -> str:
    """科別名稱原樣儲存（只去掉前後空白，不再自動去掉「科」）。"""
    return label.strip()


def num(v):
    return float(v) if isinstance(v, Decimal) else v


def dt_text(v) -> str:
    """2026-11-25 09:00"""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    return str(v) if v is not None else ""


def dt_iso(v, default_time="09:00") -> str:
    """2026-11-25T09:00（datetime-local 輸入框用）"""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M")
    if isinstance(v, date):
        return f"{v.isoformat()}T{default_time}"
    return ""


def parse_dt(s: str) -> datetime:
    try:
        return datetime.fromisoformat(s.strip())
    except (AttributeError, ValueError):
        raise BridgeError(f"日期時間格式錯誤：{s}")


PRELIM_UI = {"通過": "錄取複試", "未通過": "未錄取"}
PRELIM_DB = {"錄取複試": "通過", "通過": "通過", "未錄取": "未通過", "未通過": "未通過", "": None}


def prelim_ui(v) -> str:
    return PRELIM_UI.get(v, v or "")


def prelim_db(v):
    v = (v or "").strip()
    if v not in PRELIM_DB:
        raise BridgeError(f"初試結果只能是「錄取複試」或「未錄取」：{v}")
    return PRELIM_DB[v]


def secondary_ui(result, rank) -> str:
    if result in ("正取", "備取") and rank:
        return f"{result}{rank}"
    return result or ""


def secondary_db(v):
    v = (v or "").strip()
    m = re.fullmatch(r"(正取|備取)\s*\d*", v)
    if m:
        return m.group(1)
    if v in ("未錄取", ""):
        return v or None
    raise BridgeError(f"複試結果只能是正取、備取或未錄取：{v}")


def secondary_rank_of(v):
    """前端的「正取2」「備取1」→ 名次 2、1；沒有數字時回傳 None（後端排在該組最後）。"""
    m = re.fullmatch(r"(?:正取|備取)\s*(\d+)", (v or "").strip())
    return int(m.group(1)) if m else None


def degree_ui(v) -> str:
    return "高中職" if v == "高中" else v


def degree_db(v: str) -> str:
    v = (v or "").strip()
    if v == "高中職":
        return "高中"
    return v


# 甄選類型（前端）：資料庫不另存類型欄位，由場次名稱與三個資格勾選推得
EXAM_TYPE_LABELS = ("正式教師甄選", "兼任教師甄選", "代理代課一招", "代理代課二招", "代理代課三招")
_ROUND = {"一": "1", "二": "2", "三": "3"}


def exam_type_of(s: dict) -> str:
    name = s["session_name"]
    if "兼任" in name:
        return "兼任教師甄選"
    if "正式" in name:
        return "正式教師甄選"
    m = re.search(r"第?\s*([1-3一二三])\s*招", name)
    if m:
        n = _ROUND.get(m.group(1), m.group(1))
        return ("代理代課一招", "代理代課二招", "代理代課三招")[int(n) - 1]
    if s["require_teaching_cert"]:
        return "正式教師甄選"
    return "代理代課二招" if s["require_cte"] else "代理代課三招"


def eligibility_text(s: dict) -> str:
    parts = []
    if s["require_teaching_cert"]:
        parts.append("持有該科教師證書者")
    if s["require_cte"]:
        parts.append("修畢師資職前教育課程者")
    if not parts:
        parts.append("大學以上畢業者" if s["require_bachelor"] else "不限")
    return "、".join(parts)


def session_status(s: dict, now: datetime) -> str:
    if now < s["inquiry_start_at"]:
        return "尚未開放查詢"
    return "開放查詢中" if now <= s["inquiry_end_at"] else "已結束查詢"


def _subject_names(cur) -> dict:
    cur.execute("SELECT subject_id, subject_name FROM subject")
    return {r["subject_id"]: r["subject_name"] for r in cur.fetchall()}


# 複試名次：同場次同科、同結果（正取／備取）中依複試成績高低排第幾
def _rank_sql(a: str = "a") -> str:
    """優先用資料庫存的名次（secondary_rank，含試務人員人工排定的同分順序）；沒有時才依成績排出。"""
    return f"""CASE WHEN {a}.secondary_result IN ('正取', '備取') THEN COALESCE({a}.secondary_rank, (
                 SELECT COUNT(*) + 1 FROM exam_application y
                 WHERE y.session_id = {a}.session_id AND y.subject_id = {a}.subject_id
                   AND y.secondary_result = {a}.secondary_result
                   AND (COALESCE(y.secondary_score, -1) > COALESCE({a}.secondary_score, -1)
                        OR (COALESCE(y.secondary_score, -1) = COALESCE({a}.secondary_score, -1)
                            AND y.application_id < {a}.application_id)))) END"""


# ==============================================================================
# 登入
# ==============================================================================
def admin_login(username: str, password: str) -> dict:
    try:
        with tx() as conn:
            AU.admin_login(schemas.LoginIn(username=username, password=password), conn=conn)
    except BridgeError:
        return {"success": False, "username": ""}
    return {"success": True, "username": username}


def candidate_login(id_number: str, password: str) -> dict:
    fail = {"success": False, "user_id": "", "name": "", "id_number": ""}
    try:
        with tx() as conn:
            AU.candidate_login(schemas.LoginIn(username=id_number, password=password), conn=conn)
            with conn.cursor() as cur:
                p = history.latest_profile(cur, id_number.upper())
    except BridgeError:
        return fail
    cid = id_number.upper()
    return {"success": True, "user_id": cid, "name": (p["last_name"] + p["first_name"]) if p else "",
            "id_number": cid}


# ==============================================================================
# 科別
# ==============================================================================
def get_subjects() -> list:
    with cursor() as cur:
        cur.execute("""SELECT sb.subject_id, sb.subject_name, COUNT(q.session_id) AS n
                       FROM subject sb LEFT JOIN session_subject_quota q ON q.subject_id = sb.subject_id
                       GROUP BY sb.subject_id ORDER BY sb.subject_id""")
        return [{"code": r["subject_id"], "name": subject_label(r["subject_name"]), "count": r["n"]}
                for r in cur.fetchall()]


def _subject_result(ok: bool, error: str = "") -> dict:
    return {"success": ok, "error": error, "subjects": get_subjects()}


def add_subject(code: str, name: str) -> dict:
    if not re.fullmatch(r"[A-Z]{2}", code):
        return _subject_result(False, "科別代碼須為 2 個大寫英文字母")
    try:
        with cursor() as cur:
            cur.execute("SELECT subject_id, subject_name FROM subject WHERE subject_id = %s OR subject_name = %s",
                        (code, subject_db_name(name)))
            dup = cur.fetchone()
            if dup:
                raise BridgeError(f"科別代碼 {code} 已存在" if dup["subject_id"] == code
                                  else f"科別名稱「{name}」已存在")
            cur.execute("INSERT INTO subject (subject_id, subject_name) VALUES (%s, %s)",
                        (code, subject_db_name(name)))
    except BridgeError as e:
        return _subject_result(False, str(e))
    return _subject_result(True)


def update_subject(old_code: str, new_code: str, new_name: str) -> dict:
    """名稱可隨時修改；代碼若已被場次或考生資料使用就不能改（計畫書：外鍵 RESTRICT 保護歷史）。"""
    if not re.fullmatch(r"[A-Z]{2}", new_code):
        return _subject_result(False, "科別代碼須為 2 個大寫英文字母")
    try:
        with cursor() as cur:
            cur.execute("SELECT 1 FROM subject WHERE subject_id = %s FOR UPDATE", (old_code,))
            if cur.fetchone() is None:
                raise BridgeError("找不到要修改的科別代碼")
            if new_code != old_code:
                cur.execute("""SELECT
                    (SELECT COUNT(*) FROM session_subject_quota WHERE subject_id = %(c)s) +
                    (SELECT COUNT(*) FROM candidate_cte WHERE subject_id = %(c)s) +
                    (SELECT COUNT(*) FROM teacher_certificate WHERE subject_id = %(c)s) AS n""", {"c": old_code})
                if cur.fetchone()["n"]:
                    raise BridgeError(f"科別 {old_code} 已被場次或考生資料使用，代碼不可修改（名稱可以改）")
            cur.execute("UPDATE subject SET subject_id = %s, subject_name = %s WHERE subject_id = %s",
                        (new_code, subject_db_name(new_name), old_code))
    except BridgeError as e:
        return _subject_result(False, str(e))
    return _subject_result(True)


def get_subject_events(subject_code: str) -> list:
    with cursor() as cur:
        cur.execute("""SELECT s.session_id, s.session_name FROM session_subject_quota q
                       JOIN exam_session s USING (session_id) WHERE q.subject_id = %s
                       ORDER BY s.session_id DESC""", (subject_code,))
        return [{"code": r["session_id"], "title": r["session_name"]} for r in cur.fetchall()]


# ==============================================================================
# 場次（管理端）
# ==============================================================================
def _quotas(cur, session_ids=None) -> dict:
    cur.execute("""SELECT q.session_id, q.subject_id, q.quota, sb.subject_name FROM session_subject_quota q
                   JOIN subject sb ON sb.subject_id = q.subject_id
                   WHERE %(ids)s::varchar[] IS NULL OR q.session_id = ANY(%(ids)s::varchar[])
                   ORDER BY q.session_id, q.subject_id""", {"ids": session_ids})
    out: dict[str, list] = {}
    for r in cur.fetchall():
        out.setdefault(r["session_id"], []).append(r)
    return out


def get_events() -> dict:
    with cursor() as cur:
        now = db_now(cur)
        cur.execute("SELECT * FROM exam_session ORDER BY session_id DESC")
        sessions = cur.fetchall()
        quotas = _quotas(cur)
    return {
        s["session_id"]: {
            "title": s["session_name"],
            "type": exam_type_of(s),
            "subjects": {subject_label(q["subject_name"]): q["quota"] for q in quotas.get(s["session_id"], [])},
            "reg_start": dt_text(s["registration_start_at"]),
            "reg_end": dt_text(s["registration_end_at"]),
            "prelim_date": str(s["prelim_exam_date"]),
            "retest_date": str(s["secondary_exam_date"]),
            "status": session_status(s, now),
        }
        for s in sessions
    }


EMPTY_EVENT = {
    "title": "", "code": "", "type": "", "eligibility": "", "fee": 0, "status": "", "subjects": [],
    "dates": {k: "" for k in ("inquiry_start", "reg_start", "reg_end", "prelim_date", "secondary_date", "inquiry_end")},
    "announcements": {k: {"open_at": "", "is_open": False}
                      for k in ("ticket_is_ready", "prelim_score_is_ready", "secondary_score_is_ready")},
}


def get_event_detail(code: str) -> dict:
    with cursor() as cur:
        now = db_now(cur)
        cur.execute("SELECT * FROM exam_session WHERE session_id = %s", (code,))
        s = cur.fetchone()
        if not s:
            return EMPTY_EVENT
        quotas = _quotas(cur, [code]).get(code, [])
    return {
        "title": s["session_name"],
        "code": s["session_id"],
        "type": exam_type_of(s),
        "eligibility": eligibility_text(s),
        "fee": s["fee"],
        "status": session_status(s, now),
        "subjects": [{"code": q["subject_id"], "name": subject_label(q["subject_name"]), "quota": q["quota"]}
                     for q in quotas],
        "dates": {
            "inquiry_start": dt_iso(s["inquiry_start_at"]),
            "reg_start": dt_iso(s["registration_start_at"]),
            "reg_end": dt_iso(s["registration_end_at"]),
            "prelim_date": dt_iso(s["prelim_exam_date"]),
            "secondary_date": dt_iso(s["secondary_exam_date"]),
            "inquiry_end": dt_iso(s["inquiry_end_at"]),
        },
        "announcements": {
            "ticket_is_ready": {"open_at": dt_iso(s["ticket_open_at"]), "is_open": s["is_ticket_open"]},
            "prelim_score_is_ready": {"open_at": dt_iso(s["prelim_open_at"]), "is_open": s["is_prelim_open"]},
            "secondary_score_is_ready": {"open_at": dt_iso(s["secondary_open_at"]),
                                         "is_open": s["is_secondary_open"]},
        },
    }


def create_event(event_data: dict) -> dict:
    d, ann = event_data["dates"], event_data.get("announcements") or {}
    label = event_data["exam_type_label"]
    name = event_data["session_name"]
    if exam_type_of({"session_name": name, "require_teaching_cert": False, "require_cte": False}) != label \
            and label not in name:
        name = f"{name}（{label}）"  # 類型不另存欄位，補進名稱讓之後看得出類型
    try:
        with tx() as conn:
            body = schemas.SessionCreate(
                session_id=event_data["session_id"], session_name=name,
                inquiry_start_at=parse_dt(d["inquiry_start"]), inquiry_end_at=parse_dt(d["inquiry_end"]),
                registration_start_at=parse_dt(d["reg_start"]), registration_end_at=parse_dt(d["reg_end"]),
                prelim_exam_date=parse_dt(d["prelim_date"]).date(),
                secondary_exam_date=parse_dt(d["secondary_date"]).date(),
                require_teaching_cert=event_data["require_teaching_cert"],
                require_cte=event_data["require_cte"], require_bachelor=event_data["require_bachelor"],
                fee=event_data["fee"],
            )
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM exam_session WHERE session_id = %s", (body.session_id,))
                if cur.fetchone():
                    raise BridgeError(f"場次代碼 {body.session_id} 已存在，請使用其他代碼。")
            A.create_session(body, conn=conn)
            for sub in event_data["subjects"]:
                A.upsert_quota(body.session_id, str(sub["code"]).upper(),
                               schemas.QuotaIn(quota=int(sub["quota"])), conn=conn)
            with conn.cursor() as cur:
                for key, (_, at_col) in ANNOUNCE_COLS.items():
                    open_at = (ann.get(key) or {}).get("open_at")
                    if open_at:
                        cur.execute(f"UPDATE exam_session SET {at_col} = %s WHERE session_id = %s",
                                    (parse_dt(open_at), body.session_id))
    except BridgeError as e:
        return {"success": False, "error": str(e), "events": get_events()}
    return {"success": True, "error": "", "events": get_events()}


SCHEDULE_COLS = {
    "inquiry_start": "inquiry_start_at", "inquiry_end": "inquiry_end_at",
    "reg_start": "registration_start_at", "reg_end": "registration_end_at",
    "prelim_date": "prelim_exam_date", "secondary_date": "secondary_exam_date",
    "ticket_is_ready": "ticket_open_at", "prelim_score_is_ready": "prelim_open_at",
    "secondary_score_is_ready": "secondary_open_at",
}
ANNOUNCE_COLS = {
    "ticket_is_ready": ("is_ticket_open", "ticket_open_at"),
    "prelim_score_is_ready": ("is_prelim_open", "prelim_open_at"),
    "secondary_score_is_ready": ("is_secondary_open", "secondary_open_at"),
}


def _schedule_value(code: str, col: str) -> str:
    with cursor() as cur:
        cur.execute(f"SELECT {col} AS v FROM exam_session WHERE session_id = %s", (code,))
        r = cur.fetchone()
    return dt_iso(r["v"]) if r else ""


def update_event_schedule(code: str, key: str, time_value: str) -> dict:
    col = SCHEDULE_COLS.get(key)
    if not col:
        return {"success": False, "error": f"不明的期程項目：{key}", "key": key, "time_value": ""}
    try:
        value = parse_dt(time_value)
        if col.endswith("_date"):
            value = value.date()
        with cursor() as cur:
            cur.execute(f"UPDATE exam_session SET {col} = %s WHERE session_id = %s", (value, code))
            if cur.rowcount != 1:
                raise BridgeError("找不到此場次")
    except BridgeError as e:
        return {"success": False, "error": str(e), "key": key, "time_value": _schedule_value(code, col)}
    return {"success": True, "error": "", "key": key, "time_value": _schedule_value(code, col)}


def update_event_ready(code: str, key: str, is_open: bool) -> dict:
    cols = ANNOUNCE_COLS.get(key)
    if not cols:
        return {"success": False, "error": f"不明的查詢項目：{key}", "key": key, "is_open": False}
    flag, at = cols
    try:
        with cursor() as cur:
            cur.execute(f"SELECT {at} AS at FROM exam_session WHERE session_id = %s FOR UPDATE", (code,))
            r = cur.fetchone()
            if not r:
                raise BridgeError("找不到此場次")
            if is_open and r["at"] is None:
                raise BridgeError("請先設定開放查詢的時間，再勾選資料已就緒")
            cur.execute(f"UPDATE exam_session SET {flag} = %s WHERE session_id = %s", (is_open, code))
    except BridgeError as e:
        ok, err = False, str(e)
    else:
        ok, err = True, ""
    with cursor() as cur:
        cur.execute(f"SELECT {flag} AS v FROM exam_session WHERE session_id = %s", (code,))
        r = cur.fetchone()
    return {"success": ok, "error": err, "key": key, "is_open": bool(r and r["v"])}


# ==============================================================================
# 報名名單、配發准考證、登分、核定結果、備註（管理端）
# ==============================================================================
_MISS = rules.missing_sql("a.candidate_id", "a.subject_id", "a.applied_at")
APPLICANTS_SQL = f"""
    SELECT a.*, sb.subject_name, p.last_name || p.first_name AS name,
           (s.require_teaching_cert AND {_MISS['cert']}) OR (s.require_cte AND {_MISS['cte']})
             OR (s.require_bachelor AND {_MISS['bachelor']}) AS needs_review,
           (SELECT string_agg(c.stakeholder_name || '（' || c.relationship || '）', '；' ORDER BY c.stakeholder_name)
              FROM application_coi_declaration c WHERE c.application_id = a.application_id) AS coi,
           {_rank_sql('a')} AS sec_rank
    FROM exam_application a
    JOIN exam_session s ON s.session_id = a.session_id
    JOIN subject sb ON sb.subject_id = a.subject_id
    JOIN candidate_profile p ON p.candidate_id = a.candidate_id AND p.version = a.profile_version
    WHERE a.session_id = %s
    ORDER BY a.subject_id, a.ticket_number NULLS LAST, a.applied_at
"""


def _applicant_rows(cur, code: str) -> list:
    cur.execute(APPLICANTS_SQL, (code,))
    return cur.fetchall()


def get_event_applicants(code: str) -> dict:
    with cursor() as cur:
        rows = _applicant_rows(cur, code)
    issued, unissued = [], []
    for a in rows:
        common = {
            "user_id": a["candidate_id"],
            "name": a["name"],
            "id_number": a["candidate_id"],
            "subject_code": a["subject_id"],
            "subject_name": subject_label(a["subject_name"]),
            "eligibility_status": rules.NEEDS_REVIEW if a["needs_review"] else rules.ELIGIBLE,
            "conflict_declaration": a["coi"] or "無",
            "note": a["remarks"] or "",
        }
        if a["ticket_number"]:
            issued.append({
                **common,
                "ticket_no": a["ticket_number"],
                "prelim_score": num(a["prelim_score"]),
                "prelim_result": prelim_ui(a["prelim_result"]),
                "secondary_score": num(a["secondary_score"]),
                "secondary_result": secondary_ui(a["secondary_result"], a["sec_rank"]),
            })
        else:
            unissued.append({**common, "application_id": str(a["application_id"]),
                             "note": common["note"] or ("" if a["is_paid"] else "尚未登錄繳費")})
    return {"issued": issued, "unissued": unissued}


ROSTER_HEADER = ["報名編號（繳費代碼）", "准考證號碼", "身分證字號", "姓名", "科別代碼", "科別", "報名時間",
                 "繳費狀態", "資格狀態", "利益衝突", "初試成績", "初試結果", "複試成績", "複試結果", "備註"]


def export_roster(code: str) -> tuple[bytes, str]:
    """全體報名考生名冊（對帳／試務用）：CSV（UTF-8 BOM，Excel 可直接開啟），依報名編號排序。"""
    with cursor() as cur:
        s = A._session(cur, code)
        rows = sorted(_applicant_rows(cur, code), key=lambda a: a["application_id"])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(ROSTER_HEADER)
    for a in rows:
        w.writerow([
            a["application_id"], a["ticket_number"] or "", a["candidate_id"], a["name"], a["subject_id"],
            subject_label(a["subject_name"]), a["applied_at"].strftime("%Y-%m-%d %H:%M:%S"),
            "已繳費" if a["is_paid"] else "未繳費",
            rules.NEEDS_REVIEW if a["needs_review"] else rules.ELIGIBLE, a["coi"] or "無",
            "" if a["prelim_score"] is None else num(a["prelim_score"]), prelim_ui(a["prelim_result"]),
            "" if a["secondary_score"] is None else num(a["secondary_score"]),
            secondary_ui(a["secondary_result"], a["sec_rank"]), a["remarks"] or "",
        ])
    return buf.getvalue().encode("utf-8-sig"), f"考生名冊_{code}_{s['session_name']}.csv"


def issue_tickets(code: str, application_ids: list) -> dict:
    """前端勾選 = 試務人員核定已繳費且可配發：先登錄已繳費，再依報名時間配發 4 位流水號。"""
    try:
        ids = [int(x) for x in application_ids]
    except (TypeError, ValueError):
        ids = []
    try:
        if not ids:
            raise BridgeError("未勾選任何考生")
        with tx() as conn:
            A.mark_payments(code, schemas.PaymentIn(application_ids=ids), conn=conn)
            A.assign_tickets(code, schemas.TicketIn(application_ids=ids), conn=conn)
    except BridgeError as e:
        return {"success": False, "error": str(e), **get_event_applicants(code)}
    return {"success": True, "error": "", **get_event_applicants(code)}


def _issued_map(code: str, col: str, conv=lambda v, a: v) -> dict:
    with cursor() as cur:
        rows = _applicant_rows(cur, code)
    return {a["ticket_number"]: conv(a[col], a) for a in rows if a["ticket_number"]}


def _score(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        return Decimal(str(v)).quantize(Decimal("0.01"))
    except Exception:
        raise BridgeError(f"分數格式錯誤：{v}")


def _scores_update(code: str, scores: dict, stage: str) -> None:
    """登錄分數；只要有任何一人的分數變動，就清空本場次「所有人」的後續結果（依前端提示的規則）。

    初試分數變動 → 清空本場次所有初試、複試結果（含名次），前端提示試務人員重新設定初試通過門檻；
    複試分數變動 → 清空本場次所有複試結果（含名次），前端提示重新設定錄取名單。
    複試資格與複試成績先保留，重新判定時由 update_prelim_results 依新結果決定
    （改成未錄取才清除複試資料），避免只是更正分數就把複試成績清掉。
    分數沒有變動（例如前端整份重送）時不清任何結果。
    """
    with tx() as conn, conn.cursor() as cur:
        A._session(cur, code, lock=True)
        changed = 0
        for ticket, raw in scores.items():
            value = _score(raw)
            if value is not None and not (0 <= value <= 100):
                raise BridgeError(f"{ticket} 的分數須介於 0 到 100")
            cur.execute(
                f"""UPDATE exam_application SET {stage}_score = %(v)s
                    WHERE session_id = %(s)s AND ticket_number = %(t)s
                      AND {stage}_score IS DISTINCT FROM %(v)s""",
                {"v": value, "s": code, "t": ticket},
            )
            changed += cur.rowcount
        if changed:
            clear = "prelim_result = NULL, secondary_result = NULL, secondary_rank = NULL" if stage == "prelim" \
                else "secondary_result = NULL, secondary_rank = NULL"
            cur.execute(f"UPDATE exam_application SET {clear} WHERE session_id = %s", (code,))


def update_prelim_scores(code: str, scores: dict) -> dict:
    try:
        _scores_update(code, scores, "prelim")
        ok, err = True, ""
    except BridgeError as e:
        ok, err = False, str(e)
    return {"success": ok, "error": err,
            "prelim_scores": _issued_map(code, "prelim_score", lambda v, a: num(v)),
            "prelim_results": _issued_map(code, "prelim_result", lambda v, a: prelim_ui(v)),
            "secondary_results": _issued_map(code, "secondary_result",
                                             lambda v, a: secondary_ui(v, a["sec_rank"]))}


def update_secondary_scores(code: str, scores: dict) -> dict:
    try:
        _scores_update(code, scores, "secondary")
        ok, err = True, ""
    except BridgeError as e:
        ok, err = False, str(e)
    return {"success": ok, "error": err,
            "secondary_scores": _issued_map(code, "secondary_score", lambda v, a: num(v)),
            "secondary_results": _issued_map(code, "secondary_result",
                                             lambda v, a: secondary_ui(v, a["sec_rank"]))}


def update_prelim_results(code: str, results: dict) -> dict:
    """試務人員核定初試結果；「錄取複試」= 具複試資格。改成未錄取時一併清除該考生的複試成績與結果。

    依前端提示「將刪除以下考生的複試成績，並連動刪除目前所有的『複試結果』」：
    只要有原本已有複試成績或結果的考生因此失去複試資格，本場次所有複試結果（含名次）都清空，
    等試務人員重新設定複試錄取名單。
    """
    try:
        with tx() as conn, conn.cursor() as cur:
            A._session(cur, code, lock=True)
            dropped = False
            for ticket, label in results.items():
                r = prelim_db(label)
                qualified = r == "通過"
                if not qualified:
                    cur.execute("""SELECT 1 FROM exam_application WHERE session_id = %s AND ticket_number = %s
                                     AND (secondary_score IS NOT NULL OR secondary_result IS NOT NULL)""",
                                (code, ticket))
                    dropped = dropped or cur.fetchone() is not None
                cur.execute(
                    """UPDATE exam_application SET prelim_result = %(r)s, is_secondary_qualified = %(q)s,
                           secondary_score = CASE WHEN %(q)s THEN secondary_score END,
                           secondary_result = CASE WHEN %(q)s THEN secondary_result END,
                           secondary_rank = CASE WHEN %(q)s THEN secondary_rank END
                       WHERE session_id = %(s)s AND ticket_number = %(t)s""",
                    {"r": r, "q": qualified, "s": code, "t": ticket},
                )
            if dropped:
                cur.execute("UPDATE exam_application SET secondary_result = NULL, secondary_rank = NULL "
                            "WHERE session_id = %s", (code,))
        ok, err = True, ""
    except BridgeError as e:
        ok, err = False, str(e)
    return {"success": ok, "error": err,
            "prelim_results": _issued_map(code, "prelim_result", lambda v, a: prelim_ui(v))}


def update_secondary_results(code: str, results: dict) -> dict:
    try:
        with tx() as conn:
            items = [schemas.SecondaryResultItem(ticket_number=t, result=secondary_db(v), rank=secondary_rank_of(v))
                     for t, v in results.items()]
            if items:
                out = A.set_secondary_results(code, schemas.SecondaryResultsIn(items=items), conn=conn)
                bad = [k for k, v in zip(results, items) if k in out["not_found"] and v.result]
                if bad:
                    raise BridgeError("以下准考證未具複試資格，不能登錄複試結果：" + "、".join(map(str, bad)))
        ok, err = True, ""
    except BridgeError as e:
        ok, err = False, str(e)
    return {"success": ok, "error": err,
            "secondary_results": _issued_map(code, "secondary_result",
                                             lambda v, a: secondary_ui(v, a["sec_rank"]))}


def update_event_notes(code: str, notes: dict) -> dict:
    """鍵可以是准考證號碼或報名序號（application_id）。"""
    try:
        with cursor() as cur:
            for key, text in notes.items():
                text = (text or "").strip() or None
                if text and len(text) > 255:
                    raise BridgeError("備註不可超過 255 字")
                key = str(key)
                cond = "application_id = %(k)s::bigint" if key.isdigit() else "ticket_number = %(k)s"
                cur.execute(f"UPDATE exam_application SET remarks = %(r)s WHERE session_id = %(s)s AND {cond}",
                            {"r": text, "s": code, "k": key})
        ok, err = True, ""
    except BridgeError as e:
        ok, err = False, str(e)
    with cursor() as cur:
        rows = _applicant_rows(cur, code)
    current = {}
    for a in rows:
        current[a["ticket_number"] or str(a["application_id"])] = a["remarks"] or ""
    return {"success": ok, "error": err, "notes": {k: current.get(str(k), "") for k in notes}}


# ==============================================================================
# 履歷（考生資料）
# ==============================================================================
DEGREE_ORDER = {"高中": 1, "副學士": 2, "學士": 3, "碩士": 4, "博士": 5}


def _highest_education(rows) -> str:
    if not rows:
        return ""
    e = max(rows, key=lambda r: (DEGREE_ORDER.get(r["degree_level"], 0), r["graduation_year_month"] or ""))
    return f"{e['school_name']} {e['major_department']} ({e['degree_level']})"


def _latest_experience(rows) -> str:
    if not rows:
        return ""
    x = max(rows, key=lambda r: r["start_date"])
    return f"{x['school_name']} ({x['job_title']})"


def _records(cur, cid: str, viewer_is_candidate: bool, session_id: str | None = None) -> list:
    """歷次應考紀錄；考生本人只看得到已公告的准考證與成績。"""
    now = db_now(cur)
    cur.execute(
        f"""SELECT a.*, s.session_name, sb.subject_name, s.is_ticket_open, s.ticket_open_at,
                   s.is_prelim_open, s.prelim_open_at, s.is_secondary_open, s.secondary_open_at,
                   {_rank_sql('a')} AS sec_rank
            FROM exam_application a JOIN exam_session s USING (session_id)
            JOIN subject sb ON sb.subject_id = a.subject_id
            WHERE a.candidate_id = %s AND (%s::varchar IS NULL OR a.session_id = %s)
            ORDER BY a.applied_at DESC""",
        (cid, session_id, session_id),
    )
    out = []
    for a in cur.fetchall():
        ticket = prelim = secondary = True
        if viewer_is_candidate:
            ticket = rules.is_published(a["is_ticket_open"], a["ticket_open_at"], now)
            prelim = rules.is_published(a["is_prelim_open"], a["prelim_open_at"], now)
            secondary = rules.is_published(a["is_secondary_open"], a["secondary_open_at"], now)
        out.append({
            "event_code": a["session_id"],
            "event_title": a["session_name"],
            "subject_code": a["subject_id"],
            "subject_name": subject_label(a["subject_name"]),
            "ticket_no": a["ticket_number"] if ticket else None,
            "payment_status": "已繳費" if a["is_paid"] else "未繳費",
            "prelim_score": num(a["prelim_score"]) if prelim else None,
            "prelim_result": prelim_ui(a["prelim_result"]) if prelim else "",
            "secondary_eligible": ("具備資格" if a["is_secondary_qualified"] else "不具資格") if prelim else "",
            "secondary_score": num(a["secondary_score"]) if secondary else None,
            "secondary_result": secondary_ui(a["secondary_result"], a["sec_rank"]) if secondary else "",
            "note": a["remarks"] or "",
        })
    return out


def _stats(records: list) -> dict:
    pre = [r["prelim_score"] for r in records if r["prelim_score"] is not None]
    sec = [r["secondary_score"] for r in records if r["secondary_score"] is not None]
    return {
        "application_count": len(records),
        "unpaid_count": sum(1 for r in records if r["payment_status"] == "未繳費"),
        "prelim_avg": round(sum(pre) / len(pre), 2) if pre else None,
        "prelim_count": len(pre),
        "secondary_avg": round(sum(sec) / len(sec), 2) if sec else None,
        "secondary_count": len(sec),
    }


def _resume_dict(resume: dict, names: dict, records: list) -> dict:
    p, cid = resume["profile"], resume["candidate_id"]
    cte = resume["cte"][0] if resume["cte"] else None
    return {
        "user_id": cid,
        "photo_url": f"/api/profile/{cid}/photo",
        "basic": {
            "last_name": p["last_name"],
            "first_name": p["first_name"],
            "full_name": p["last_name"] + p["first_name"],
            "id_number": cid,
            "gender": p["gender"],
            "birth_date": str(p["birth_date"]),
            "military_status": p["military_status"],
            "phone": p["phone_number"],
            "internship_school": p["internship_school"] or "",
            "email": p["email"],
            "mailing_address": p["contact_address"],
            "residence_address": p["permanent_address"],
            "highest_education": _highest_education(resume["education"]),
            "latest_experience": _latest_experience(resume["experience"]),
        },
        "stats": _stats(records),
        "pre_service_education": {
            "registered": cte is not None,
            "institution": cte["program_school"] if cte else "",
            "certificate_no": cte["cert_number"] if cte else "",
            "subject_code": cte["subject_id"] if cte else "",
            "subject_name": subject_label(names.get(cte["subject_id"])) if cte else "",
            "has_special_ed_credits": bool(cte and cte["has_special_edu_credits"]),
            "professional_credits": num(cte["te_credits"]) if cte else None,
            "specialized_credits": num(cte["subject_credits"]) if cte else None,
        },
        "educations": [{"school": e["school_name"], "department": e["major_department"],
                        "degree": degree_ui(e["degree_level"]), "status": e["edu_status"],
                        "graduation_ym": e["graduation_year_month"] or ""} for e in resume["education"]],
        "certificates": [{"certificate_no": c["certificate_number"], "subject_code": c["subject_id"],
                          "subject_name": subject_label(names.get(c["subject_id"])),
                          "issue_date": str(c["issue_date"])} for c in resume["certificates"]],
        "experiences": [{"school": x["school_name"], "title": x["job_title"], "start_date": str(x["start_date"]),
                         "end_date": str(x["end_date"]) if x["end_date"] else "至今"}
                        for x in resume["experience"]],
        "exam_records": records,
    }


def get_profile(user_id: str, viewer_is_candidate: bool) -> dict:
    with cursor() as cur:
        resume = history.current_resume(cur, user_id)
        if resume["profile"] is None:
            return {}
        return _resume_dict(resume, _subject_names(cur), _records(cur, user_id, viewer_is_candidate))


def get_locked_profile(code: str, user_id: str, viewer_is_candidate: bool) -> dict:
    """報名當下鎖定的履歷：個資取 profile_version，學經歷取報名時間有效的列。"""
    with cursor() as cur:
        cur.execute("""SELECT a.*, s.session_name FROM exam_application a JOIN exam_session s USING (session_id)
                       WHERE a.candidate_id = %s AND a.session_id = %s""", (user_id, code))
        a = cur.fetchone()
        if not a:
            return {}
        resume = history.resume_snapshot(cur, user_id, a["profile_version"], a["applied_at"])
        all_records = _records(cur, user_id, viewer_is_candidate)
        out = _resume_dict(resume, _subject_names(cur), [r for r in all_records if r["event_code"] == code])
        out["stats"] = _stats(all_records)
    out["photo_url"] = f"/api/profile/{user_id}/photo?event={code}"
    out.update({"locked_event_code": code, "locked_event_title": a["session_name"],
                "locked_at": a["applied_at"].strftime("%Y-%m-%d %H:%M:%S"),
                "locked_profile_version": a["profile_version"]})
    return out


def get_photo_path(user_id: str, event_code: str | None = None) -> str:
    """回傳 data/ 底下的照片相對路徑（指定場次 = 報名當下鎖定的照片）；沒有照片回傳空字串。"""
    with cursor() as cur:
        if event_code:
            cur.execute("""SELECT p.photo_url FROM exam_application a JOIN candidate_profile p
                           ON p.candidate_id = a.candidate_id AND p.version = a.profile_version
                           WHERE a.candidate_id = %s AND a.session_id = %s""", (user_id, event_code))
            p = cur.fetchone()
        else:
            p = history.latest_profile(cur, user_id)
    if not p or not p["photo_url"] or not (DATA_DIR / p["photo_url"]).is_file():
        return ""
    return p["photo_url"]


def get_candidates() -> list:
    with cursor() as cur:
        cur.execute("""
            SELECT acc.candidate_id, p.last_name || p.first_name AS name, p.phone_number,
                   (SELECT e.school_name || ' ' || e.major_department || ' (' || e.degree_level || ')'
                      FROM candidate_education e WHERE e.candidate_id = acc.candidate_id AND e.deleted_at IS NULL
                      ORDER BY CASE e.degree_level WHEN '博士' THEN 5 WHEN '碩士' THEN 4 WHEN '學士' THEN 3
                                                    WHEN '副學士' THEN 2 ELSE 1 END DESC,
                               e.graduation_year_month DESC NULLS LAST LIMIT 1) AS highest_education,
                   (SELECT array_agg(DISTINCT sb.subject_name ORDER BY sb.subject_name)
                      FROM teacher_certificate t JOIN subject sb ON sb.subject_id = t.subject_id
                      WHERE t.candidate_id = acc.candidate_id AND t.deleted_at IS NULL) AS certs,
                   (SELECT x.school_name || ' (' || x.job_title || ')' FROM candidate_experience x
                      WHERE x.candidate_id = acc.candidate_id AND x.deleted_at IS NULL
                      ORDER BY x.start_date DESC LIMIT 1) AS latest_experience,
                   COUNT(a.prelim_score) AS prelim_count, AVG(a.prelim_score) AS prelim_avg,
                   COUNT(a.secondary_score) AS secondary_count, AVG(a.secondary_score) AS secondary_avg
            FROM candidate_account acc
            JOIN LATERAL (SELECT * FROM candidate_profile cp WHERE cp.candidate_id = acc.candidate_id
                          ORDER BY cp.version DESC LIMIT 1) p ON TRUE
            LEFT JOIN exam_application a ON a.candidate_id = acc.candidate_id
            GROUP BY acc.candidate_id, p.last_name, p.first_name, p.phone_number
            ORDER BY acc.candidate_id""")
        rows = cur.fetchall()
    return [{
        "user_id": r["candidate_id"],
        "name": r["name"],
        "id_number": r["candidate_id"],
        "phone": r["phone_number"],
        "highest_education": r["highest_education"] or "",
        "cert_subjects": [subject_label(c) for c in (r["certs"] or [])],
        "latest_experience": r["latest_experience"] or "",
        "prelim_count": r["prelim_count"],
        "prelim_avg": round(float(r["prelim_avg"]), 2) if r["prelim_avg"] is not None else None,
        "secondary_count": r["secondary_count"],
        "secondary_avg": round(float(r["secondary_avg"]), 2) if r["secondary_avg"] is not None else None,
    } for r in rows]


# ---------------- 履歷寫入（註冊、修改）----------------
def _decode_photo(photo_data: str) -> tuple[bytes, str] | None:
    if not photo_data:
        return None
    b64 = photo_data.split(",", 1)[1] if photo_data.startswith("data:") else photo_data
    try:
        data = base64.b64decode(b64, validate=False)
    except (binascii.Error, ValueError):
        raise BridgeError("照片資料格式錯誤")
    if len(data) > C.MAX_PHOTO_BYTES:
        raise BridgeError("照片不可超過 2 MB")
    ext = C._image_ext(data)
    if ext is None:
        raise BridgeError("照片須為 JPG 或 PNG 格式")
    return data, ext


def _save_photo(cid: str, photo: tuple[bytes, str], t: datetime) -> str:
    data, ext = photo
    name = f"{cid}_{t:%Y%m%d%H%M%S%f}.{ext}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ignore = UPLOAD_DIR / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    (UPLOAD_DIR / name).write_bytes(data)
    return f"photos/uploads/{name}"


def _profile_in(basic: dict, photo_url: str) -> schemas.ProfileIn:
    return schemas.ProfileIn(
        email=(basic.get("email") or "").strip(),
        last_name=(basic.get("last_name") or "").strip(),
        first_name=(basic.get("first_name") or "").strip(),
        gender=basic.get("gender") or "",
        phone_number=(basic.get("phone") or "").strip(),
        birth_date=basic.get("birth_date") or None,
        contact_address=(basic.get("mailing_address") or "").strip(),
        permanent_address=(basic.get("residence_address") or "").strip(),
        military_status=basic.get("military_status") or "",
        internship_school=(basic.get("internship_school") or "").strip() or None,
        photo_url=photo_url,
    )


def _desired_rows(data: dict) -> dict[str, list[dict]]:
    """把前端表單轉成四類學經歷的資料列（已用後端的格式檢查）。"""
    out: dict[str, list[dict]] = {"education": [], "cte": [], "certificates": [], "experience": []}
    for e in data.get("educations") or []:
        if not ((e.get("school") or "").strip() or (e.get("department") or "").strip()):
            continue
        ym = re.sub(r"[-/.\s]", "", e.get("graduation_ym") or "") or None
        out["education"].append(schemas.EducationIn(
            degree_level=degree_db(e.get("degree")), school_name=(e.get("school") or "").strip(),
            major_department=(e.get("department") or "").strip(), edu_status=e.get("status") or "畢業",
            graduation_year_month=ym).model_dump())
    pre = data.get("pre_service_education") or {}
    if (pre.get("institution") or "").strip() or (pre.get("certificate_no") or "").strip():
        out["cte"].append(schemas.CteIn(
            cert_number=(pre.get("certificate_no") or "").strip(),
            program_school=(pre.get("institution") or "").strip(),
            te_credits=pre.get("professional_credits") or 0,
            has_special_edu_credits=bool(pre.get("has_special_ed_credits")),
            subject_id=pre.get("subject_code") or "", subject_credits=pre.get("specialized_credits") or 0,
        ).model_dump())
    for c in data.get("certificates") or []:
        if not ((c.get("certificate_no") or "").strip() or c.get("subject_code")):
            continue
        out["certificates"].append(schemas.CertificateIn(
            certificate_number=(c.get("certificate_no") or "").strip(), subject_id=c.get("subject_code") or "",
            issue_date=c.get("issue_date") or None).model_dump())
    for x in data.get("experiences") or []:
        school = (x.get("school") or x.get("school_name") or "").strip()
        title = (x.get("title") or x.get("job_title") or "").strip()
        if not (school or title):
            continue
        end = x.get("end_date") or None
        out["experience"].append(schemas.ExperienceIn(
            school_name=school, job_title=title, start_date=x.get("start_date") or None,
            end_date=None if end in (None, "", "至今") else end).model_dump())
    return out


def _sync_history(cur, cid: str, desired: dict[str, list[dict]], t: datetime) -> None:
    """只異動有變的列：不再出現的列關閉有效期間（deleted_at = T），新的列以 created_at = T 新增。"""
    for key, h in history.HISTORY_TABLES.items():
        active = history.active_rows(cur, h, cid)
        if key == "cte":
            active = active[:1]  # 前端只編輯第一筆職前教育證明，其餘保留不動
        remaining = list(desired[key])
        for row in active:
            current = {f: row[f] for f in h.fields}
            if current in remaining:
                remaining.remove(current)
            else:
                history.close_history_row(cur, h, cid, row[h.pk], t)
        for new in remaining:
            history.insert_history_row(cur, h, cid, new, t)


def register_candidate(payload: dict) -> dict:
    cid = (payload.get("id_number") or "").strip().upper()
    basic = payload.get("basic") or {}
    try:
        photo = _decode_photo(payload.get("photo_data") or "")
        with tx() as conn:
            desired = _desired_rows(payload)
            body = schemas.RegisterIn(candidate_id=cid, password=payload.get("password") or "",
                                      profile=_profile_in(basic, NO_PHOTO))
            AU.register(body, conn=conn)  # 建帳號與第 1 版個資
            with conn.cursor() as cur:
                history.lock_candidate(cur, cid)
                t = history.next_event_time(cur, cid)
                if photo:
                    url = _save_photo(cid, photo, t)
                    cur.execute("UPDATE candidate_profile SET photo_url = %s WHERE candidate_id = %s AND version = 1",
                                (url, cid))
                _sync_history(cur, cid, desired, t)
    except BridgeError as e:
        return {"success": False, "error": str(e), "user_id": "", "name": ""}
    return {"success": True, "error": "", "user_id": cid,
            "name": f"{basic.get('last_name', '')}{basic.get('first_name', '')}"}


def update_profile(user_id: str, data: dict, viewer_is_candidate: bool) -> dict:
    """一次儲存 = 一個事件時間 T：個資有變才新增版本；學經歷只異動有變的列。"""
    try:
        photo = _decode_photo(data.get("photo_data") or "")
        with tx() as conn, conn.cursor() as cur:
            history.lock_candidate(cur, user_id)
            t = history.next_event_time(cur, user_id)
            latest = history.latest_profile(cur, user_id)
            if latest is None:
                raise BridgeError("找不到此考生的個人資料")
            photo_url = _save_photo(user_id, photo, t) if photo else latest["photo_url"]
            new = _profile_in(data.get("basic") or {}, photo_url).model_dump()
            if any(new[f] != latest[f] for f in history.PROFILE_FIELDS):
                history.insert_profile_version(cur, user_id, new, t)
            _sync_history(cur, user_id, _desired_rows(data), t)
    except BridgeError as e:
        return {"success": False, "error": str(e), "updated": get_profile(user_id, viewer_is_candidate)}
    return {"success": True, "error": "", "updated": get_profile(user_id, viewer_is_candidate)}


# ==============================================================================
# 考生端：開放報名場次、報名、我的報名紀錄
# ==============================================================================
def get_open_events_for_candidate(user_id: str) -> list:
    with cursor() as cur:
        now = db_now(cur)
        cur.execute("""SELECT s.*, EXISTS (SELECT 1 FROM exam_application a WHERE a.session_id = s.session_id
                                           AND a.candidate_id = %s) AS has_applied
                       FROM exam_session s WHERE %s BETWEEN s.registration_start_at AND s.registration_end_at
                       ORDER BY s.registration_end_at""", (user_id, now))
        sessions = cur.fetchall()
        quotas = _quotas(cur, [s["session_id"] for s in sessions]) if sessions else {}
    return [{
        "code": s["session_id"], "title": s["session_name"], "type": exam_type_of(s),
        "eligibility": eligibility_text(s), "fee": s["fee"],
        "subjects": {subject_label(q["subject_name"]): q["quota"] for q in quotas.get(s["session_id"], [])},
        "reg_start": dt_text(s["registration_start_at"]), "reg_end": dt_text(s["registration_end_at"]),
        "prelim_date": str(s["prelim_exam_date"]), "retest_date": str(s["secondary_exam_date"]),
        "has_applied": s["has_applied"],
    } for s in sessions]


NOT_OPEN = "尚未開放查詢"


def get_candidate_applied_events(user_id: str) -> list:
    with cursor() as cur:
        now = db_now(cur)
        cur.execute(C.APP_SELECT.replace("SELECT a.*,", f"SELECT a.*, s.inquiry_end_at, {_rank_sql('a')} AS sec_rank,")
                    + " WHERE a.candidate_id = %s ORDER BY a.applied_at DESC", (user_id,))
        rows = cur.fetchall()
    out = []
    for a in rows:
        v = C.candidate_view(a, now)
        sc = lambda x: f"{x:.2f}" if x is not None else "缺考"  # noqa: E731
        if v["prelim_score"] is not None:
            prelim_text = sc(v["prelim_score"])
        elif not a["ticket_number"]:
            prelim_text = "—"            # 未配發准考證（未繳費）：沒有應考，不是缺考
        elif a["prelim_result"] == "通過":
            prelim_text = "逕行複試"      # 全員逕行複試：免初試，沒有初試分數
        else:
            prelim_text = "缺考"
        out.append({
            "event_code": a["session_id"],
            "event_title": a["session_name"],
            "subject_name": subject_label(a["subject_name"]),
            "ticket_no": (v["ticket_number"] or "尚未配發") if v["ticket_published"] else NOT_OPEN,
            "prelim_score": prelim_text if v["prelim_published"] else NOT_OPEN,
            "prelim_result": (prelim_ui(v["prelim_result"]) or "尚未核定") if v["prelim_published"] else NOT_OPEN,
            "secondary_score": (sc(v["secondary_score"]) if v["is_secondary_qualified"] else "—")
            if v["secondary_published"] else NOT_OPEN,
            "secondary_result": (secondary_ui(v["secondary_result"], a["sec_rank"])
                                 or ("尚未核定" if v["is_secondary_qualified"] else "—"))
            if v["secondary_published"] else NOT_OPEN,
            "remarks": a["remarks"] or "",
            "is_ongoing": now <= a["inquiry_end_at"],
        })
    return out


def get_event_apply_info(code: str, user_id: str) -> dict:
    with cursor() as cur:
        now = db_now(cur)
        cur.execute("SELECT * FROM exam_session WHERE session_id = %s", (code,))
        s = cur.fetchone()
        if not s or not (s["registration_start_at"] <= now <= s["registration_end_at"]):
            return {}
        quotas = _quotas(cur, [code]).get(code, [])
    return {
        "event": {
            "code": code, "title": s["session_name"], "type": exam_type_of(s), "fee": s["fee"],
            "require_teaching_cert": s["require_teaching_cert"], "require_cte": s["require_cte"],
            "require_bachelor": s["require_bachelor"], **BANK_INFO,
            "subjects": [{"code": q["subject_id"], "name": subject_label(q["subject_name"]), "quota": q["quota"]}
                         for q in quotas],
        },
        "profile": get_profile(user_id, viewer_is_candidate=True),
    }


def get_candidate_payment_info(code: str, user_id: str) -> dict:
    """考生已報名場次的繳費資訊：場次名稱、報名費、報名編號（匯款備註）。未報名該場次回傳 {}。"""
    with cursor() as cur:
        cur.execute("""
            SELECT s.session_name, s.fee, a.application_id
              FROM exam_application a JOIN exam_session s ON s.session_id = a.session_id
             WHERE a.candidate_id = %s AND a.session_id = %s""", ((user_id or "").upper(), code))
        r = cur.fetchone()
    if not r:
        return {}
    return {"event_title": r["session_name"], "fee": r["fee"], "application_id": str(r["application_id"])}


def submit_application(code: str, user_id: str, data: dict) -> dict:
    """送出報名：鎖定當下個資版本與學經歷（後端 apply）。資格不符仍可報名，標為待複核。"""
    try:
        coi = []
        for c in data.get("conflicts") or []:
            name = (c.get("name") or "").strip()
            if not name:
                continue
            rel = (c.get("relation") or "").strip() or "未填"
            coi.append(schemas.CoiIn(stakeholder_name=name, relationship=rel))
        with tx() as conn:
            body = schemas.ApplicationIn(session_id=code, subject_id=data["subject_code"],
                                         coi_declarations=coi, confirm=True)
            result = C.apply(body, cid=user_id, conn=conn)
    except BridgeError as e:
        return {"success": False, "error": str(e), "application_id": ""}
    return {"success": True, "error": "", "application_id": str(result["application_id"]),
            "eligibility_status": result["eligibility_status"],
            "eligibility_problems": result["eligibility_problems"]}


# ==============================================================================
# 書面履歷表 PDF
# ==============================================================================
def export_resumes_pdf(targets: list[dict], school_name: str = "") -> bytes:
    """targets：[{"id": 考生, "event": None（最新履歷）或場次代碼（報名當下鎖定履歷）}]"""
    with cursor() as cur:
        items = [pdf.resume_data(cur, str(t["id"]), str(t["event"]) if t.get("event") else None)
                 for t in targets]
    return pdf.build_pdf(items, school_name)
