#!/usr/bin/env python3
"""--check 只看 CSV。使用 --commit 才真的 INSERT。
在匯入前：02_import_accounts_bcrypt.py --all 必須先完成。
"""
import argparse, csv, getpass, os
from pathlib import Path
try: import psycopg
except ImportError:
 print('請先安裝 psycopg：python -m pip install "psycopg[binary]"')
 raise
from psycopg import sql

ROOT=Path(__file__).resolve().parent.parent
ORDER=['Exam_Session','Session_Subject_Quota','Candidate_Profile','Candidate_Education','Candidate_CTE',
       'Teacher_Certificate','Candidate_Experience','Exam_Application','Application_COI_Declaration']
# 時間欄位（created_at、updated_at、applied_at）由 01_generate_timestamps.py 產生；
# CSV 沒有這些欄位時才交給資料庫 DEFAULT CURRENT_TIMESTAMP(6)。
SUBJECT_IDS={'CH','MA','EN','HI','GE','CI','PH','CE','BI','ES','PE','AR','MU'}


def read_rows(table):
    path = ROOT / 'data' / f'{table}.csv'
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def connect():
 pwd=os.getenv('PGPASSWORD')
 if pwd is None:pwd=getpass.getpass('PostgreSQL 資料庫密碼：')
 return psycopg.connect(host=os.getenv('PGHOST','localhost'),port=os.getenv('PGPORT','5432'),
   dbname=os.getenv('PGDATABASE','teacher_selection'),user=os.getenv('PGUSER','postgres'),password=pwd)

def main():
 p=argparse.ArgumentParser()
 group=p.add_mutually_exclusive_group()
 group.add_argument('--check',action='store_true',help='預設：檢查預備匯入的筆數，完全不連 DB')
 group.add_argument('--commit',action='store_true',help='實際寫入 DB（建議資料庫是空的）')
 args=p.parse_args()
 for n in ORDER:
  head,rows=read_rows(n)
  print(f'{n}: {len(rows)} rows, {len(head)} source columns')
 if not args.commit:
  print('資料檢查模式：沒有執行任何 INSERT。準備好再加 --commit。')
  return
 with connect() as conn:
  with conn.cursor() as cur:
   cur.execute('SELECT subject_id FROM subject')
   present={s[0].strip() for s in cur.fetchall()}
   if not SUBJECT_IDS.issubset(present):
    raise ValueError(f'SUBJECT 缺少以下科目：{sorted(SUBJECT_IDS-present)}。請先執行你原本的 INSERT INTO SUBJECT。')
   cur.execute('SELECT COUNT(*) FROM candidate_account')
   if cur.fetchone()[0]<1000:raise ValueError('請先執行 02_import_accounts_bcrypt.py --all，完成 1000 個帳號。')
   for n in ORDER:
    head,rows=read_rows(n)
    cols=list(head)
    query=sql.SQL('COPY {} ({}) FROM STDIN').format(sql.Identifier(n.lower()),sql.SQL(', ').join(sql.Identifier(c) for c in cols))
    with cur.copy(query) as copy:
     for row in rows:
      copy.write_row(tuple(None if row[c]=='' else row[c] for c in cols))
    print(f'已匯入 {n}: {len(rows)} 筆')
   # 帳號建立時間 = 個資第 1 版前 1 秒（註冊時先建帳號、再建第 1 版個資）
   cur.execute("""UPDATE candidate_account a SET created_at = p.updated_at - INTERVAL '1 second'
                  FROM candidate_profile p WHERE p.candidate_id = a.candidate_id AND p.version = 1""")
   print(f'已設定帳號建立時間：{cur.rowcount} 筆')
   # Bring identities to maximum explicitly imported IDs.
   for table,col in [('candidate_education','edu_id'),('candidate_cte','cte_id'),
     ('teacher_certificate','teacher_cert_id'),('candidate_experience','experience_id'),('exam_application','application_id')]:
    cur.execute(f"SELECT setval(pg_get_serial_sequence(%s,%s), (SELECT MAX({col}) FROM {table}), true)",(table,col))
 print('匯入完成：所有表格在同一筆交易中成功 COMMIT。SUBJECT 未更動。')

if __name__=='__main__':main()
