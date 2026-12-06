"""資料庫連線池。

每個 HTTP 請求取得一條連線，整個請求就是一筆交易：
成功時 COMMIT，發生任何例外（包含回傳錯誤給前端）時 ROLLBACK。
"""
from __future__ import annotations

from typing import Iterator

import psycopg
from fastapi import Request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def create_pool(dsn: str, timezone: str) -> ConnectionPool:
    return ConnectionPool(
        dsn,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row, "options": f"-c timezone={timezone}"},
        open=True,
    )


def get_conn(request: Request) -> Iterator[psycopg.Connection]:
    from . import snapshots
    pool: ConnectionPool = request.app.state.pool
    with pool.connection() as conn:  # 離開時自動 commit / 例外時 rollback
        try:
            yield conn
        except BaseException:
            snapshots.discard(conn)
            raise
    snapshots.after_commit(conn, pool)  # COMMIT 成功後才寫 MongoDB 履歷快照


def db_now(cur: psycopg.Cursor):
    """資料庫伺服器的目前時間（不含時區，與 EXAM_SESSION 的 TIMESTAMP 欄位一致）。"""
    cur.execute("SELECT LOCALTIMESTAMP(6) AS now")
    return cur.fetchone()["now"]
