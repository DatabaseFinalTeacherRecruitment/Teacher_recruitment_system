"""報名資格與公告開放的業務規則（計畫書 1.1.2、1.1.4）。"""
from __future__ import annotations

from datetime import datetime

import psycopg


def is_published(flag: bool, open_at: datetime | None, now: datetime) -> bool:
    """公告開關打開，且已到開放查詢時間。"""
    return bool(flag) and open_at is not None and now >= open_at


def eligibility_problems(cur: psycopg.Cursor, session: dict, candidate_id: str, subject_id: str) -> list[str]:
    """依場次資格檢查考生目前有效的學經歷；回傳不符合的原因（空串列表示符合）。

    - require_teaching_cert：持有「該科」有效教師證書
    - require_cte：持有「該科」有效師資職前教育證明
    - require_bachelor：有效學歷中有已畢業的學士以上學位
    """
    problems: list[str] = []
    if session["require_teaching_cert"]:
        cur.execute(
            "SELECT 1 FROM teacher_certificate WHERE candidate_id = %s AND subject_id = %s "
            "AND deleted_at IS NULL LIMIT 1",
            (candidate_id, subject_id),
        )
        if cur.fetchone() is None:
            problems.append("本場次須持有該科教師證書")
    if session["require_cte"]:
        cur.execute(
            "SELECT 1 FROM candidate_cte WHERE candidate_id = %s AND subject_id = %s "
            "AND deleted_at IS NULL LIMIT 1",
            (candidate_id, subject_id),
        )
        if cur.fetchone() is None:
            problems.append("本場次須具備該科修畢師資職前教育證明")
    if session["require_bachelor"]:
        cur.execute(
            "SELECT 1 FROM candidate_education WHERE candidate_id = %s AND deleted_at IS NULL "
            "AND degree_level IN ('學士', '碩士', '博士') AND edu_status = '畢業' LIMIT 1",
            (candidate_id,),
        )
        if cur.fetchone() is None:
            problems.append("本場次須大學以上畢業")
    return problems
