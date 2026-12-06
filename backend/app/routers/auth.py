"""註冊、登入、改密碼。"""
from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status

from .. import history, schemas
from ..db import get_conn
from ..security import (create_token, current_admin, current_candidate, hash_password,
                        verify_password)

router = APIRouter(prefix="/auth", tags=["登入與帳號"])


@router.post("/candidate/register", response_model=schemas.TokenOut, status_code=201,
             summary="考生註冊（建立帳號與第 1 版個資）")
def register(body: schemas.RegisterIn, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM candidate_account WHERE candidate_id = %s", (body.candidate_id,))
        if cur.fetchone():
            raise HTTPException(409, "此身分證字號已註冊")
        cur.execute(
            "INSERT INTO candidate_account (candidate_id, password_hash, created_at) "
            "VALUES (%s, %s, clock_timestamp()::timestamp(6))",
            (body.candidate_id, hash_password(body.password)),
        )
        t = history.next_event_time(cur, body.candidate_id)
        history.insert_profile_version(cur, body.candidate_id, body.profile.model_dump(), t)
    return schemas.TokenOut(access_token=create_token(body.candidate_id, "candidate"),
                            role="candidate", username=body.candidate_id)


@router.post("/candidate/login", response_model=schemas.TokenOut, summary="考生登入")
def candidate_login(body: schemas.LoginIn, conn: psycopg.Connection = Depends(get_conn)):
    cid = body.username.strip().upper()
    with conn.cursor() as cur:
        cur.execute("SELECT password_hash FROM candidate_account WHERE candidate_id = %s", (cid,))
        row = cur.fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號或密碼錯誤")
    return schemas.TokenOut(access_token=create_token(cid, "candidate"), role="candidate", username=cid)


@router.post("/admin/login", response_model=schemas.TokenOut, summary="試務管理者登入")
def admin_login(body: schemas.LoginIn, conn: psycopg.Connection = Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT password_hash FROM admin_user WHERE admin_username = %s", (body.username,))
        row = cur.fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "帳號或密碼錯誤")
    return schemas.TokenOut(access_token=create_token(body.username, "admin"), role="admin",
                            username=body.username)


@router.put("/candidate/password", status_code=204, summary="考生修改密碼")
def candidate_change_password(body: schemas.ChangePasswordIn, cid: str = Depends(current_candidate),
                              conn: psycopg.Connection = Depends(get_conn)):
    _change(conn, "candidate_account", "candidate_id", cid, body)


@router.put("/admin/password", status_code=204, summary="管理者修改密碼")
def admin_change_password(body: schemas.ChangePasswordIn, admin: str = Depends(current_admin),
                          conn: psycopg.Connection = Depends(get_conn)):
    _change(conn, "admin_user", "admin_username", admin, body)


def _change(conn, table: str, key: str, value: str, body: schemas.ChangePasswordIn) -> None:
    with conn.cursor() as cur:
        cur.execute(f"SELECT password_hash FROM {table} WHERE {key} = %s FOR UPDATE", (value,))
        row = cur.fetchone()
        if not row or not verify_password(body.old_password, row["password_hash"]):
            raise HTTPException(400, "舊密碼錯誤")
        cur.execute(f"UPDATE {table} SET password_hash = %s WHERE {key} = %s",
                    (hash_password(body.new_password), value))
