"""讀取設定。所有可變設定都放在 backend/.env（不會上傳到 GitHub）。"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
PHOTO_DIR = REPO_DIR / "data" / "photos"          # 對應資料庫 photo_url 的 "photos/..."
UPLOAD_DIR = PHOTO_DIR / "uploads"                # 考生上傳的新照片（不上傳 GitHub）
load_dotenv(BACKEND_DIR / ".env")


def _jwt_secret() -> str:
    """未設定或太短（少於 32 bytes）時，改用每次啟動隨機產生的金鑰（重啟後需重新登入）。"""
    value = os.getenv("JWT_SECRET", "")
    if len(value.encode("utf-8")) >= 32 and "請換成" not in value:
        return value
    return secrets.token_urlsafe(48)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", "postgresql://postgres@localhost:5432/teacher_selection"
        )
    )
    jwt_secret: str = field(default_factory=lambda: _jwt_secret())
    jwt_expire_minutes: int = field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    )
    timezone: str = field(default_factory=lambda: os.getenv("APP_TIMEZONE", "Asia/Taipei"))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
        ]
    )


settings = Settings()
