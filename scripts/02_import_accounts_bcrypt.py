#!/usr/bin/env python3
"""從獨立教學明文密碼表讀入 -> bcrypt -> INSERT 至既有 PostgreSQL 帳號表。
不建立 Table，不把雜湊輸出到磁碟，不在日誌顯示密碼。
預設只匯入 3 名考生；確認操作後使用 --all 產生 1000 筆 + 3 名管理員。
"""
from __future__ import annotations
import argparse, csv, getpass, os, sys
from pathlib import Path

try:
 import bcrypt
 import psycopg
except ImportError:
 print('請先在 VS Code 終端機執行：python -m pip install bcrypt "psycopg[binary]"')
 raise

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
SECRETS = DATA / 'test_credentials'


def pg_connect():
 params={'host':os.getenv('PGHOST','localhost'), 'port':os.getenv('PGPORT','5432'),
         'dbname':os.getenv('PGDATABASE','teacher_selection'), 'user':os.getenv('PGUSER','postgres')}
 pw=os.getenv('PGPASSWORD')
 if pw is None:pw=getpass.getpass('PostgreSQL 資料庫密碼（只用於連線，不寫入檔案）：')
 params['password']=pw
 return psycopg.connect(**params)

def read_csv(path):
 with open(path,'r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def main():
 cli=argparse.ArgumentParser(description='教學：bcrypt 產生密碼雜湊，寫入已建立的資料庫')
 group=cli.add_mutually_exclusive_group()
 group.add_argument('--all',action='store_true',help='匯入完整 1000 名考生以及 3 位管理員')
 group.add_argument('--limit',type=int,default=3,help='先測試前 N 名考生（預設 3）')
 args=cli.parse_args()
 candidate_passwords=read_csv(SECRETS/'Candidate_Passwords_Training.csv')
 admin_passwords=read_csv(SECRETS/'Admin_Passwords_Training.csv')
 
 profile_rows = read_csv(DATA / 'Candidate_Profile.csv')

 profile_ids = {row['candidate_id'] for row in profile_rows}
 password_ids = [row['candidate_id'] for row in candidate_passwords]

 if len(password_ids) != len(set(password_ids)):
    raise ValueError('密碼 CSV 中有重複的 candidate_id')

 if set(password_ids) != profile_ids:
    raise ValueError('密碼 CSV 與 Candidate_Profile.csv 的考生編號不一致')

 target=candidate_passwords if args.all else candidate_passwords[:args.limit]
 if not target:raise ValueError('沒有需要匯入的考生')
 print(f'本次預計處理 {len(target)} 名考生；帳號將儲存 bcrypt hash，絕不儲存明文。')
 if args.all:print('同時處理管理員帳號。')
 inserted_candidate=inserted_admin=0
 with pg_connect() as conn:  # psycopg transaction context commits when successful
  with conn.cursor() as cur:
   for i,row in enumerate(target,1):
    cid=row['candidate_id'];p=row['plaintext_password'].encode('utf-8')
    if len(p)>72:raise ValueError('bcrypt 限制密碼最長 72 bytes')
    cur.execute('SELECT 1 FROM candidate_account WHERE candidate_id=%s',(cid,))
    if cur.fetchone():continue
    hashed=bcrypt.hashpw(p,bcrypt.gensalt(rounds=12)).decode('utf-8')
    cur.execute('INSERT INTO candidate_account(candidate_id,password_hash) VALUES (%s,%s)',(cid,hashed))
    inserted_candidate+=1
    if i%100==0:print('已處理考生帳號：',i)
   if args.all:
    for row in admin_passwords:
     name=row['admin_username']
     cur.execute('SELECT 1 FROM admin_user WHERE admin_username=%s',(name,))
     if cur.fetchone():continue
     p=row['plaintext_password'].encode('utf-8')
     hashed=bcrypt.hashpw(p,bcrypt.gensalt(rounds=12)).decode('utf-8')
     cur.execute('INSERT INTO admin_user(admin_username,password_hash) VALUES (%s,%s)',(name,hashed))
     inserted_admin+=1
 print('成功新增考生',inserted_candidate,'人；管理員',inserted_admin,'人。已存在的帳號略過。')
 print('請用 SELECT candidate_id, LEFT(password_hash, 7) FROM candidate_account LIMIT 3; 檢查 $2b$12$ 前綴。')

if __name__=='__main__':main()
