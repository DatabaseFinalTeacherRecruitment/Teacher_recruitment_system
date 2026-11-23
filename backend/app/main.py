"""中學教師甄選系統 後端 API 入口。

啟動：在 backend 資料夾執行
    .venv\\Scripts\\python -m uvicorn app.main:app --reload
然後打開 http://127.0.0.1:8000/docs 查看與測試所有 API。
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import errors

from .config import settings
from .db import create_pool
from .routers import admin, auth, candidate, public

PHOTO_DIR = Path(__file__).resolve().parents[2] / "data" / "photos"

DESCRIPTION = """
第 05 組期末專案「中學教師甄選系統」的後端 API。

**使用方式**
1. 先呼叫 `/auth/candidate/login`（考生）或 `/auth/admin/login`（管理者）取得 `access_token`。
2. 點右上角 **Authorize**，貼上 token，之後就能測試需要登入的 API。

所有時間皆為台北時間；錯誤訊息放在回應的 `detail` 欄位。
"""


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = create_pool(database_url or settings.database_url, settings.timezone)
        try:
            yield
        finally:
            app.state.pool.close()

    app = FastAPI(title="中學教師甄選系統 API", version="1.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 資料庫限制被違反時，轉成前端看得懂的錯誤，而不是 500
    def _db_error(status: int, prefix: str):
        def handler(_: Request, exc: psycopg.Error):
            diag = exc.diag
            detail = prefix
            if diag.constraint_name:
                detail += f"（{diag.constraint_name}）"
            return JSONResponse(status_code=status, content={"detail": detail})
        return handler

    app.add_exception_handler(errors.UniqueViolation, _db_error(409, "資料重複"))
    app.add_exception_handler(errors.ForeignKeyViolation, _db_error(409, "資料關聯不符：參照的資料不存在或仍被使用"))
    app.add_exception_handler(errors.CheckViolation, _db_error(400, "資料不符合規則"))
    app.add_exception_handler(errors.NotNullViolation, _db_error(400, "必填欄位未填"))
    app.add_exception_handler(errors.InvalidTextRepresentation, _db_error(400, "資料格式錯誤"))

    app.include_router(auth.router)
    app.include_router(public.router)
    app.include_router(candidate.router)
    app.include_router(admin.router)

    # 考生照片：資料庫的 photo_url 是 "photos/<身分證字號>.jpg"，
    # 前端用 <img src="http://127.0.0.1:8000/" + photo_url> 即可顯示
    if PHOTO_DIR.is_dir():
        app.mount("/photos", StaticFiles(directory=PHOTO_DIR), name="photos")

    @app.get("/health", tags=["公開資訊"], summary="檢查後端與資料庫是否正常")
    def health(request: Request):
        with request.app.state.pool.connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    return app


app = create_app()
