"""報名資格與公告開放的業務規則（計畫書 1.1.2、1.1.4）。

計畫書第 42 行：「結果及資格由試務人員核定」。因此系統只「檢查並提示」資格，
不符合者仍可報名，標為「待複核」，由試務人員決定是否繳費、配發准考證。
"""
from __future__ import annotations

from datetime import datetime

import psycopg

ELIGIBLE = "符合"
NEEDS_REVIEW = "待複核"

MSG_CERT = "本場次須持有該科教師證書"
MSG_CTE = "本場次須具備該科修畢師資職前教育證明"
MSG_BACHELOR = "本場次須大學以上畢業"


# 計畫書 1.1.2：甄選類型決定報考資格。類型不另存欄位，只換算成三個資格勾選，並寫進場次名稱。
EXAM_TYPES: dict[str, dict[str, bool]] = {
    "正式教師": {"require_teaching_cert": True, "require_cte": False, "require_bachelor": True},
    "兼任教師": {"require_teaching_cert": True, "require_cte": False, "require_bachelor": True},
    "代理代課第一招": {"require_teaching_cert": True, "require_cte": False, "require_bachelor": True},
    "代理代課第二招": {"require_teaching_cert": False, "require_cte": True, "require_bachelor": True},
    "代理代課第三招以上": {"require_teaching_cert": False, "require_cte": False, "require_bachelor": True},
}


def name_with_type(name: str, exam_type: str) -> str:
    """場次名稱沒提到類型時，在後面補上「（類型）」。"""
    return name if exam_type in name else f"{name}（{exam_type}）"


def is_published(flag: bool, open_at: datetime | None, now: datetime) -> bool:
    """公告開關打開，且已到開放查詢時間。"""
    return bool(flag) and open_at is not None and now >= open_at


def _valid(alias: str, at_sql: str) -> str:
    """學經歷列在某時間點有效的條件；at_sql 為 NULL 時表示「目前有效」。"""
    return (f"(({at_sql}) IS NULL AND {alias}.deleted_at IS NULL OR "
            f"{alias}.created_at <= ({at_sql}) AND ({alias}.deleted_at IS NULL OR ({at_sql}) < {alias}.deleted_at))")


def missing_sql(cand: str, subj: str, at_sql: str) -> dict[str, str]:
    """三項資格「缺少」的 SQL 布林運算式（不含場次是否要求）。"""
    return {
        "cert": f"""NOT EXISTS (SELECT 1 FROM teacher_certificate x WHERE x.candidate_id = {cand}
                    AND x.subject_id = {subj} AND {_valid('x', at_sql)})""",
        "cte": f"""NOT EXISTS (SELECT 1 FROM candidate_cte x WHERE x.candidate_id = {cand}
                   AND x.subject_id = {subj} AND {_valid('x', at_sql)})""",
        "bachelor": f"""NOT EXISTS (SELECT 1 FROM candidate_education x WHERE x.candidate_id = {cand}
                        AND x.degree_level IN ('學士', '碩士', '博士') AND x.edu_status = '畢業'
                        AND {_valid('x', at_sql)})""",
    }


def eligibility_problems(cur: psycopg.Cursor, session: dict, candidate_id: str, subject_id: str,
                         at: datetime | None = None) -> list[str]:
    """依場次資格檢查考生的學經歷；回傳不符合的原因（空串列表示符合）。

    at = None 檢查目前有效的資料；給報名時間則檢查報名當下有效的資料。
    - require_teaching_cert：持有「該科」教師證書
    - require_cte：持有「該科」師資職前教育證明
    - require_bachelor：學歷中有已畢業的學士以上學位
    """
    m = missing_sql("%(c)s", "%(s)s", "%(at)s::timestamp")
    cur.execute(f"SELECT {m['cert']} AS cert, {m['cte']} AS cte, {m['bachelor']} AS bachelor",
                {"c": candidate_id, "s": subject_id, "at": at})
    r = cur.fetchone()
    return problems_from_flags(session, r["cert"], r["cte"], r["bachelor"])


def problems_from_flags(session: dict, no_cert: bool, no_cte: bool, no_bachelor: bool) -> list[str]:
    problems: list[str] = []
    if session["require_teaching_cert"] and no_cert:
        problems.append(MSG_CERT)
    if session["require_cte"] and no_cte:
        problems.append(MSG_CTE)
    if session["require_bachelor"] and no_bachelor:
        problems.append(MSG_BACHELOR)
    return problems


def status_of(problems: list[str]) -> str:
    return NEEDS_REVIEW if problems else ELIGIBLE
