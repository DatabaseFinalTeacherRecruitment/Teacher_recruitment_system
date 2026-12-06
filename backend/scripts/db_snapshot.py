"""資料庫快照：測試前先存一份，測試時誤操作把資料弄亂，就還原回存檔當時的樣子。

用法（在 backend 資料夾）：
    .venv\\Scripts\\python scripts\\db_snapshot.py save [--label 說明]   # 存一份快照
    .venv\\Scripts\\python scripts\\db_snapshot.py list                  # 列出所有快照
    .venv\\Scripts\\python scripts\\db_snapshot.py restore <編號|檔名|latest>  # 還原

說明：
- 快照存在 backend/db_snapshots/（已加入 .gitignore，內含考生個資與密碼雜湊，不會上傳 GitHub）。
- 還原會整個取代目前的資料庫；還原前會自動再存一份「before-restore」，還原錯了也能再回去。
- 還原前要先關掉兩個網站（stop_remote_test.ps1），否則會拒絕執行（可加 --force 強制）。
- 自動快照（label 以 auto- 開頭）只保留最新 10 份；手動快照不會自動刪除。
- 只還原資料庫；考生上傳的大頭照檔案不受影響。
- 還原後會依還原的資料重建 MongoDB 履歷快照（快照由 PostgreSQL 歷史推導）。
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from app.config import settings  # noqa: E402

SNAP_DIR = BACKEND / "db_snapshots"
KEEP_AUTO = 10
SITE_PORTS = (41251, 41252)


def pg_tool(name: str) -> str:
    """找 pg_dump / pg_restore：PG_BIN 環境變數 → PATH → 預設安裝位置。"""
    candidates = [os.environ.get("PG_BIN", ""), str(Path(shutil.which(name) or "").parent),
                  r"C:\Program Files\PostgreSQL\17\bin"]
    for d in candidates:
        if d and (Path(d) / f"{name}.exe").exists():
            return str(Path(d) / f"{name}.exe")
        if d and (Path(d) / name).exists():
            return str(Path(d) / name)
    sys.exit(f"找不到 {name}，請設定環境變數 PG_BIN 指向 PostgreSQL 的 bin 資料夾")


def conn_info(dbname: str | None) -> dict:
    info = conninfo_to_dict(settings.database_url)
    info.setdefault("host", "localhost")
    info.setdefault("port", "5432")
    info.setdefault("user", "postgres")
    if dbname:
        info["dbname"] = dbname
    return info


def pg_env(info: dict) -> dict:
    # 密碼只放在子程序的環境變數，不出現在指令列或畫面上
    return {**os.environ, "PGPASSWORD": info.get("password") or os.environ.get("PGPASSWORD", "")}


def pg_args(info: dict) -> list[str]:
    return ["-h", str(info["host"]), "-p", str(info["port"]), "-U", info["user"]]


def snapshots(dbname: str) -> list[Path]:
    """只列出這個資料庫的快照（檔名：時間__資料庫__說明.dump）。"""
    return sorted(SNAP_DIR.glob(f"*__{dbname}__*.dump"))


def save(info: dict, label: str) -> Path:
    SNAP_DIR.mkdir(exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in label) or "manual"
    path = SNAP_DIR / f"{datetime.now():%Y%m%d-%H%M%S}__{info['dbname']}__{safe}.dump"
    subprocess.run([pg_tool("pg_dump"), *pg_args(info), "-Fc", "-f", str(path), info["dbname"]],
                   env=pg_env(info), check=True)
    print(f"已存快照：{path.name}（{path.stat().st_size / 1024 / 1024:.1f} MB）")
    autos = [p for p in snapshots(info["dbname"]) if "__auto-" in p.name]
    for old in autos[:-KEEP_AUTO]:
        old.unlink()
        print(f"刪除較舊的自動快照：{old.name}")
    return path


def list_snapshots(dbname: str) -> None:
    snaps = snapshots(dbname)
    if not snaps:
        print("目前沒有快照。")
        return
    for i, p in enumerate(snaps, 1):
        print(f"{i:3}. {p.name}  ({p.stat().st_size / 1024 / 1024:.1f} MB)")


def pick(dbname: str, which: str) -> Path:
    snaps = snapshots(dbname)
    if not snaps:
        sys.exit("目前沒有快照。")
    if which == "latest":
        return snaps[-1]
    if which.isdigit() and 1 <= int(which) <= len(snaps):
        return snaps[int(which) - 1]
    match = [p for p in snaps if p.name == which or p.stem == which]
    if not match:
        sys.exit(f"找不到快照：{which}（用 list 查看編號）")
    return match[0]


def sites_running() -> list[int]:
    up = []
    for port in SITE_PORTS:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                up.append(port)
    return up


def restore(info: dict, which: str, force: bool) -> None:
    path = pick(info["dbname"], which)
    up = sites_running()
    if up and not force:
        sys.exit(f"網站還開著（port {up}），請先執行 stop_remote_test.ps1 關掉網站再還原。")
    save(info, "before-restore")
    dbname = info["dbname"]
    with psycopg.connect(**{**info, "dbname": "postgres"}, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(dbname)))
        conn.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
            sql.Identifier(dbname)))
    subprocess.run([pg_tool("pg_restore"), *pg_args(info), "--no-owner", "-d", dbname, str(path)],
                   env=pg_env(info), check=True)
    with psycopg.connect(**info) as conn:
        n = conn.execute("SELECT count(*) FROM exam_application").fetchone()[0]
    print(f"已還原到：{path.name}（報名筆數 {n}）")
    # MongoDB 履歷快照由 PostgreSQL 推導：還原後依還原的資料重建，兩邊保持一致
    from rebuild_resume_snapshots import rebuild
    rebuild(make_conninfo(**info))


def main() -> None:
    ap = argparse.ArgumentParser(description="資料庫快照：存檔、列出、還原")
    ap.add_argument("--db", help="指定資料庫名稱（預設為 .env 裡的資料庫；測試用）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("save", help="存一份快照")
    s.add_argument("--label", default="manual", help="快照說明，例如 before-meeting")
    sub.add_parser("list", help="列出所有快照")
    r = sub.add_parser("restore", help="還原快照")
    r.add_argument("which", help="快照編號（list 看得到）、檔名，或 latest")
    r.add_argument("--force", action="store_true", help="網站開著也強制還原")
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    info = conn_info(args.db)
    if args.cmd == "save":
        save(info, args.label)
    elif args.cmd == "list":
        list_snapshots(info["dbname"])
    else:
        restore(info, args.which, args.force)


if __name__ == "__main__":
    main()
