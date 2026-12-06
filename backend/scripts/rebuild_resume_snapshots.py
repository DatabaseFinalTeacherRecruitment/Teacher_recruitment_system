"""依 PostgreSQL 重建 MongoDB 履歷快照（resume_snapshots）。

用途：既有資料補建快照、資料庫還原後重建。快照一律由 PostgreSQL 的歷史推導，重跑結果相同。
用法（在 backend 資料夾）：
    .venv\Scripts\python scripts\rebuild_resume_snapshots.py          # 重建
    .venv\Scripts\python scripts\rebuild_resume_snapshots.py --stats  # 重建後印出各 trigger 次數
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict, make_conninfo

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from app import snapshots  # noqa: E402
from app.config import settings  # noqa: E402


def rebuild(dsn: str) -> None:
    """給 setup_db／db_snapshot 呼叫：MongoDB 沒開時只提醒，不中斷。"""
    try:
        n = snapshots.rebuild_all(dsn)
        print(f"已重建 MongoDB 履歷快照：{n} 份")
    except Exception as e:  # noqa: BLE001
        print(f"警告：MongoDB 履歷快照沒有重建（{e.__class__.__name__}）。"
              "MongoDB 開啟後請執行 scripts\rebuild_resume_snapshots.py")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="指定資料庫名稱（預設為 .env 裡的資料庫）")
    ap.add_argument("--stats", action="store_true", help="印出各 trigger 次數")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    info = conninfo_to_dict(settings.database_url)
    if args.db:
        info["dbname"] = args.db
    rebuild(make_conninfo(**info))
    if args.stats:
        for row in snapshots.trigger_stats(info["dbname"]):
            print(f"  {row['trigger']}: {row['count']}")


if __name__ == "__main__":
    main()
