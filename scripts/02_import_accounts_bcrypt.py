#!/usr/bin/env python3
"""將測試明碼密碼轉為 bcrypt 並寫入既有 PostgreSQL 帳號表。

預設先處理 3 位考生；--all 匯入全部考生及管理員。
已有帳號會先核對密碼是否吻合；不吻合時中止，不會靜默略過。
不建立資料表、不輸出明碼密碼或 bcrypt hash 到檔案。
"""
from __future__ import annotations

import argparse
import csv
import getpass
import os
from pathlib import Path

try:
    import bcrypt
    import psycopg
except ImportError as exc:
    raise SystemExit('請先執行：python -m pip install bcrypt "psycopg[binary]"') from exc

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
SECRETS = DATA / 'test_credentials'


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def connect():
    dbname = os.getenv('PGDATABASE')
    if not dbname:
        raise ValueError('為避免誤連資料庫，請先設定 PGDATABASE（PowerShell：$env:PGDATABASE="資料庫名稱"）')
    password = os.getenv('PGPASSWORD')
    if password is None:
        password = getpass.getpass('PostgreSQL 資料庫密碼：')
    return psycopg.connect(
        host=os.getenv('PGHOST', 'localhost'),
        port=os.getenv('PGPORT', '5432'),
        dbname=dbname,
        user=os.getenv('PGUSER', 'postgres'),
        password=password,
    )


def checked_password(row: dict[str, str]) -> bytes:
    value = row.get('plaintext_password', '')
    if not value:
        raise ValueError('密碼 CSV 有空白 plaintext_password')
    encoded = value.encode('utf-8')
    if len(encoded) > 72:
        raise ValueError('bcrypt 密碼不能超過 72 bytes')
    return encoded


def ensure_existing_password_matches(plain: bytes, hashed: str, account: str) -> None:
    try:
        matches = bcrypt.checkpw(plain, hashed.encode('utf-8'))
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{account} 的既有密碼不是可驗證的 bcrypt hash；請先備份並檢查資料庫') from exc
    if not matches:
        raise ValueError(
            f'{account} 已存在，但資料庫 hash 與新版密碼 CSV 不相符。'
            '為避免覆蓋正式帳號，本程式不會自動重設。請先確認備份和清空測試資料的步驟。'
        )


def main() -> None:
    parser = argparse.ArgumentParser(description='測試帳號 bcrypt 安全匯入')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--all', action='store_true', help='匯入完整考生及管理員帳號')
    group.add_argument('--limit', type=int, default=3, help='先處理前 N 位考生（預設 3）')
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error('--limit 必須至少為 1')

    candidate_passwords = read_csv(SECRETS / 'Candidate_Passwords_Training.csv')
    admin_passwords = read_csv(SECRETS / 'Admin_Passwords_Training.csv')
    profile_rows = read_csv(DATA / 'Candidate_Profile.csv')
    profile_ids = {r['candidate_id'] for r in profile_rows}
    password_ids = [r['candidate_id'] for r in candidate_passwords]
    if len(password_ids) != 1000 or len(set(password_ids)) != 1000:
        raise ValueError('考生密碼 CSV 應有 1,000 個不重複的 candidate_id')
    if set(password_ids) != profile_ids:
        raise ValueError('考生密碼 CSV 與 Candidate_Profile.csv 的 candidate_id 不一致')
    admin_names = [r['admin_username'] for r in admin_passwords]
    if len(admin_names) != len(set(admin_names)):
        raise ValueError('管理員密碼 CSV 有重複的 admin_username')

    candidates = candidate_passwords if args.all else candidate_passwords[:args.limit]
    admins = admin_passwords if args.all else []
    # 在任何資料庫寫入前，先確認所有明碼密碼符合 bcrypt 限制
    for r in candidates:
        checked_password(r)
    for r in admins:
        checked_password(r)

    created_candidates = created_admins = 0
    with connect() as conn:  # 成功時 COMMIT；有異常時 ROLLBACK
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            print('目前連線資料庫：', cur.fetchone()[0])
            # 先驗證所有「已存在」的密碼，避免處理到一半才發現版本不一致。
            cur.execute('SELECT candidate_id, password_hash FROM candidate_account')
            existing_candidates = dict(cur.fetchall())
            cur.execute('SELECT admin_username, password_hash FROM admin_user')
            existing_admins = dict(cur.fetchall())
            for row in candidates:
                cid = row['candidate_id']
                if cid in existing_candidates:
                    ensure_existing_password_matches(
                        checked_password(row), existing_candidates[cid], f'考生 {cid}'
                    )
            for row in admins:
                name = row['admin_username']
                if name in existing_admins:
                    ensure_existing_password_matches(
                        checked_password(row), existing_admins[name], f'管理員 {name}'
                    )

            for i, row in enumerate(candidates, 1):
                cid = row['candidate_id']
                if cid not in existing_candidates:
                    hashed = bcrypt.hashpw(
                        checked_password(row), bcrypt.gensalt(rounds=12)
                    ).decode('utf-8')
                    cur.execute(
                        'INSERT INTO candidate_account (candidate_id, password_hash) VALUES (%s, %s)',
                        (cid, hashed),
                    )
                    created_candidates += 1
                if i % 100 == 0:
                    print(f'已處理 {i}/{len(candidates)} 位考生帳號')
            for row in admins:
                name = row['admin_username']
                if name not in existing_admins:
                    hashed = bcrypt.hashpw(
                        checked_password(row), bcrypt.gensalt(rounds=12)
                    ).decode('utf-8')
                    cur.execute(
                        'INSERT INTO admin_user (admin_username, password_hash) VALUES (%s, %s)',
                        (name, hashed),
                    )
                    created_admins += 1
    print(f'完成：新增考生 {created_candidates} 人、管理員 {created_admins} 人；已存在且密碼一致者略過。')


if __name__ == '__main__':
    main()