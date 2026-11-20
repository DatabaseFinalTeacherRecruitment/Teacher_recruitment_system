"""密碼雜湊（bcrypt）與登入權杖（JWT）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

_bearer = HTTPBearer(auto_error=False, description="登入後取得的 access_token")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_token(subject: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def _decode(creds: HTTPAuthorizationCredentials | None, role: str) -> str:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "請先登入")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "登入已過期，請重新登入")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "無效的登入權杖")
    if payload.get("role") != role:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "沒有權限使用此功能")
    return payload["sub"]


def current_candidate(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    """回傳登入考生的 candidate_id（身分證字號）。"""
    return _decode(creds, "candidate")


def current_admin(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    """回傳登入管理者的 admin_username。"""
    return _decode(creds, "admin")
