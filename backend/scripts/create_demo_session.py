"""建立（或延長）一個「正在報名中」的展示用場次，方便 demo 考生報名。

測試資料的 6 個場次都不在報名期間（11501~11504 已截止、11505 起 2027 年才開始），
所以考生端看不到可報名的場次。這支程式以「執行當天」為準排日期：

    報名期間：昨天 00:00 ～ 30 天後 17:00
    初試：報名截止 7 天後；複試：初試 7 天後；查詢截止：複試 30 天後
    科別缺額：國文 2、數學 1、英文 1；報名費 600 元；類型：代理代課第一招

用法（在 backend 資料夾）：
    .venv\\Scripts\\python scripts\\create_demo_session.py            # 預設場次代碼 11507
    .venv\\Scripts\\python scripts\\create_demo_session.py --code 11508

場次已存在：已在報名期間就不動；已過期就把日期往後移（名稱、科別、報名資料都保留）。
setup_db.py 建完資料庫會自動執行一次。
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from app import schemas  # noqa: E402
from app.config import settings  # noqa: E402
from app.routers import admin as A  # noqa: E402

QUOTAS = {"CH": 2, "MA": 1, "EN": 1}


def demo_dates(today) -> dict:
    reg_start = datetime.combine(today - timedelta(days=1), time(0, 0))
    reg_end = datetime.combine(today + timedelta(days=30), time(17, 0))
    prelim = reg_end.date() + timedelta(days=7)
    secondary = prelim + timedelta(days=7)
    return {
        "inquiry_start_at": reg_start,
        "registration_start_at": reg_start,
        "registration_end_at": reg_end,
        "prelim_exam_date": prelim,
        "secondary_exam_date": secondary,
        "inquiry_end_at": datetime.combine(secondary + timedelta(days=30), time(23, 59)),
    }


def ensure_demo_session(conn: psycopg.Connection, code: str) -> str:
    with conn.cursor() as cur:
        now = cur.execute("SELECT LOCALTIMESTAMP AS t").fetchone()["t"]
        cur.execute("SELECT * FROM exam_session WHERE session_id = %s", (code,))
        s = cur.fetchone()
    dates = demo_dates(now.date())
    if s is None:
        A.create_session(schemas.SessionCreate(
            session_id=code, session_name=f"{code[:3]}學年度第{int(code[3:])}次教師甄選（展示用）",
            exam_type="代理代課第一招", fee=600, **dates), conn=conn)
        for subject, quota in QUOTAS.items():
            A.upsert_quota(code, subject, schemas.QuotaIn(quota=quota), conn=conn)
        return f"已建立展示場次 {code}，報名期間 {dates['registration_start_at']:%Y-%m-%d} ～ {dates['registration_end_at']:%Y-%m-%d %H:%M}"
    if s["registration_start_at"] <= now <= s["registration_end_at"]:
        return f"場次 {code} 目前已在報名期間（至 {s['registration_end_at']:%Y-%m-%d %H:%M}），未變更"
    # 已過期或尚未開始：日期整組往後排（先放寬查詢截止，避免中途違反 CHECK）
    A.update_session(code, schemas.SessionUpdate(inquiry_end_at=dates["inquiry_end_at"]), conn=conn)
    A.update_session(code, schemas.SessionUpdate(**dates), conn=conn)
    return f"場次 {code} 日期已更新，報名期間 {dates['registration_start_at']:%Y-%m-%d} ～ {dates['registration_end_at']:%Y-%m-%d %H:%M}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--code", default="11507", help="場次代碼（5 碼，預設 11507）")
    args = ap.parse_args()
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        print(ensure_demo_session(conn, args.code))


if __name__ == "__main__":
    main()
