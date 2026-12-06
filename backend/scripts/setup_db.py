"""一鍵建立資料庫並匯入組員準備的測試資料。

用法（在 backend 資料夾）：
    .venv\\Scripts\\python scripts\\setup_db.py          # 資料庫不存在時建立並匯入
    .venv\\Scripts\\python scripts\\setup_db.py --reset  # 刪掉重建（會清空所有資料！）

連線資訊讀自 backend/.env 的 DATABASE_URL。
流程對應倉庫 README 的 Data Import Order：
schema.sql -> 02_import_accounts_bcrypt.py --all -> 03_import_related_data.py --commit
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
from app.config import settings  # noqa: E402


def admin_conninfo(info: dict) -> dict:
    return {**info, "dbname": "postgres"}


def apply_schema(conn: psycopg.Connection) -> None:
    conn.execute((REPO / "database" / "schema.sql").read_text(encoding="utf-8"))
    conn.execute((REPO / "database" / "seed.sql").read_text(encoding="utf-8"))  # 科目（教育部科目列表）
    conn.execute((BACKEND / "sql" / "extras.sql").read_text(encoding="utf-8"))


def create_database(info: dict, reset: bool) -> bool:
    """回傳 True 表示新建了資料庫。"""
    dbname = info["dbname"]
    with psycopg.connect(**admin_conninfo(info), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)).fetchone()
        if exists and not reset:
            return False
        if exists:
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(dbname)))
        conn.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
            sql.Identifier(dbname)))
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="刪除並重建資料庫")
    args = ap.parse_args()

    info = conninfo_to_dict(settings.database_url)
    info.setdefault("host", "localhost")
    info.setdefault("port", "5432")
    info.setdefault("user", "postgres")

    if not create_database(info, args.reset):
        print(f"資料庫 {info['dbname']} 已存在，未做任何變更。要重建請加 --reset。")
        return
    print(f"已建立資料庫 {info['dbname']}")
    with psycopg.connect(**info) as conn:
        apply_schema(conn)
    print("已建立 12 張表與科目資料（seed.sql）")

    env = {**os.environ, "PGHOST": str(info["host"]), "PGPORT": str(info["port"]),
           "PGDATABASE": info["dbname"], "PGUSER": info["user"],
           "PGPASSWORD": info.get("password") or os.environ.get("PGPASSWORD", ""),"PYTHONIOENCODING": "utf-8"}
    scripts = REPO / "scripts"
    print("匯入 1000 名考生與 3 名管理員帳號（bcrypt 加密，約需數分鐘）...")
    subprocess.run([sys.executable, str(scripts / "02_import_accounts_bcrypt.py"), "--all"], env=env, check=True)
    print("匯入其餘測試資料...")
    subprocess.run([sys.executable, str(scripts / "03_import_related_data.py"), "--commit"], env=env, check=True)
    # 帳號建立時間 = 個資第 1 版前 1 秒（註冊時先建帳號、再建第 1 版個資；CSV 沒有這個時間）
    with psycopg.connect(**info) as conn:
        n = conn.execute("""UPDATE candidate_account a SET created_at = p.updated_at - INTERVAL '1 second'
                            FROM candidate_profile p WHERE p.candidate_id = a.candidate_id AND p.version = 1""").rowcount
    print(f"已設定帳號建立時間：{n} 筆")
    # 測試資料沒有正在報名中的場次：以今天為準建一個展示用場次（11507）
    subprocess.run([sys.executable, str(BACKEND / "scripts" / "create_demo_session.py")], env=env, check=True)
    # NoSQL：依匯入的歷史資料補建 MongoDB 履歷快照
    from rebuild_resume_snapshots import rebuild
    rebuild(make_conninfo(**info))
    print("完成！")


if __name__ == "__main__":
    main()
