#!/usr/bin/env python3
"""匯入九張業務表。

--check：只讀本機 CSV 並檢查科目、日期、外鍵對應等，不連 PostgreSQL。
--commit：確認資料庫 Subject 與 43 科 CSV 相同，且九張業務表為空，再交易匯入。
保留 CSV 內所有時間欄位（updated_at、created_at、applied_at）。
"""
from __future__ import annotations

import argparse
import csv
import getpass
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
ORDER = [
    'Exam_Session', 'Session_Subject_Quota', 'Candidate_Profile',
    'Candidate_Education', 'Candidate_CTE', 'Teacher_Certificate',
    'Candidate_Experience', 'Exam_Application', 'Application_COI_Declaration',
]
# 明列欄位，避免新版 CSV 少欄或多欄時 COPY 錯位。
HEADERS = {
    'Exam_Session': 'session_id session_name inquiry_start_at inquiry_end_at registration_start_at registration_end_at prelim_exam_date secondary_exam_date require_teaching_cert require_cte require_bachelor fee is_ticket_open ticket_open_at is_prelim_open prelim_open_at is_secondary_open secondary_open_at',
    'Session_Subject_Quota': 'session_id subject_id quota prelim_threshold secondary_threshold',
    'Candidate_Profile': 'candidate_id version email last_name first_name gender phone_number birth_date contact_address permanent_address military_status internship_school photo_url updated_at',
    'Candidate_Education': 'edu_id candidate_id degree_level school_name major_department edu_status graduation_year_month created_at deleted_at',
    'Candidate_CTE': 'cte_id candidate_id cert_number program_school te_credits has_special_edu_credits subject_id subject_credits created_at deleted_at',
    'Teacher_Certificate': 'teacher_cert_id candidate_id certificate_number subject_id issue_date created_at deleted_at',
    'Candidate_Experience': 'experience_id candidate_id school_name job_title start_date end_date created_at deleted_at',
    'Exam_Application': 'application_id candidate_id profile_version session_id subject_id is_paid ticket_number prelim_score prelim_result is_secondary_qualified secondary_score secondary_result applied_at secondary_rank',
    'Application_COI_Declaration': 'application_id stakeholder_name relationship',
}
HEADERS = {name: cols.split() for name, cols in HEADERS.items()}
START = datetime(2026, 8, 20)
END_EXCLUSIVE = datetime(2026, 11, 29)
INTERN_LABEL = '實習教師身分報考'


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


def boolean(value: str) -> bool:
    s = value.strip().lower()
    if s in ('true', 't', '1'):
        return True
    if s in ('false', 'f', '0'):
        return False
    raise ValueError(f'不合法的 BOOLEAN 值：{value!r}')


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value)


def validate_csvs():
    data = {}
    for table in ORDER:
        header, rows = read_csv(DATA / f'{table}.csv')
        if header != HEADERS[table]:
            raise ValueError(f'{table}.csv 欄位順序或名稱不符 Schema\n實際：{header}\n預期：{HEADERS[table]}')
        if not rows:
            raise ValueError(f'{table}.csv 沒有資料')
        data[table] = rows
        print(f'{table}: {len(rows)} 筆，{len(header)} 欄')

    subject_header, subjects = read_csv(DATA / 'Subject.csv')
    if subject_header != ['subject_id', 'subject_name']:
        raise ValueError('Subject.csv 應有 subject_id, subject_name 兩欄')
    subject_map = {r['subject_id']: r['subject_name'] for r in subjects}
    if len(subjects) != 43 or len(subject_map) != 43 or len(set(subject_map.values())) != 43:
        raise ValueError('Subject.csv 必須包含 43 個不重複的科目代碼與名稱')
    if {'CI', 'PH', 'CE'} & set(subject_map):
        raise ValueError('Subject.csv 仍有舊科目代碼 CI/PH/CE')

    profiles = data['Candidate_Profile']
    candidates = {r['candidate_id'] for r in profiles}
    if len(candidates) != 1000:
        raise ValueError(f'應有 1000 位不同考生，但現在為 {len(candidates)}')
    profile_keys = {(r['candidate_id'], r['version']) for r in profiles}
    if len(profile_keys) != len(profiles):
        raise ValueError('Candidate_Profile 有重複的 (candidate_id, version)')

    education = data['Candidate_Education']
    graduated = {
        r['candidate_id'] for r in education
        if r['degree_level'] in {'學士', '副學士'}
        and r['edu_status'] == '畢業'
        and r['graduation_year_month'] and r['graduation_year_month'] < '202609'
    }
    missing = candidates - graduated
    if len(missing) > 0:
        raise ValueError(
            f'有 {len(missing)} 位考生在 2026/9/1 前尚未取得學士或副學士'
        )

    for table in ('Candidate_CTE', 'Teacher_Certificate', 'Session_Subject_Quota', 'Exam_Application'):
        unknown = {r['subject_id'] for r in data[table]} - set(subject_map)
        if unknown:
            raise ValueError(f'{table}.csv 有不存在於 43 科的科目代碼：{sorted(unknown)}')
    teacher_cert_ids = {r['candidate_id'] for r in data['Teacher_Certificate']}
    sessions = {r['session_id']: r for r in data['Exam_Session']}
    if len(sessions) != len(data['Exam_Session']):
        raise ValueError('Exam_Session.csv 的 session_id 重複')
    for sid, r in sessions.items():
        reg_start = timestamp(r['registration_start_at'])
        reg_end = timestamp(r['registration_end_at'])
        if not (START <= reg_start < reg_end < END_EXCLUSIVE):
            raise ValueError(f'{sid} 報名期間不在 2026/8/20～11/28')
        if not (START <= timestamp(r['inquiry_start_at']) <= reg_start):
            raise ValueError(f'{sid} 查詢起始時間不合理')
        if not (reg_end <= timestamp(r['prelim_exam_date']) < END_EXCLUSIVE):
            raise ValueError(f'{sid} 初試日期不合理')
        if not (timestamp(r['prelim_exam_date']) <= timestamp(r['secondary_exam_date']) < END_EXCLUSIVE):
            raise ValueError(f'{sid} 複試日期不合理')
        if not (timestamp(r['secondary_exam_date']) <= timestamp(r['inquiry_end_at']) < END_EXCLUSIVE):
            raise ValueError(f'{sid} 查詢結束時間不合理')

    quota_keys = {(r['session_id'], r['subject_id']) for r in data['Session_Subject_Quota']}
    if len(quota_keys) != len(data['Session_Subject_Quota']):
        raise ValueError('Session_Subject_Quota 複合主鍵重複')
    if any(sid not in sessions for sid, _ in quota_keys):
        raise ValueError('Session_Subject_Quota 參照不存在的場次')

    app_keys = set()
    app_ids = set()
    application_rows = data['Exam_Application']
    unpaid_count = intern_count = 0
    for r in application_rows:
        sid = r['session_id']
        key = (r['candidate_id'], sid)
        if key in app_keys or r['application_id'] in app_ids:
            raise ValueError('Exam_Application 出現重複 application_id 或同一人同場重複報名')
        app_keys.add(key)
        app_ids.add(r['application_id'])
        if sid not in sessions or (sid, r['subject_id']) not in quota_keys:
            raise ValueError(f'報名 {r["application_id"]} 參照不存在的場次科目')
        if (r['candidate_id'], r['profile_version']) not in profile_keys:
            raise ValueError(f'報名 {r["application_id"]} 參照不存在的履歷版本')
        if not (timestamp(sessions[sid]['registration_start_at']) <= timestamp(r['applied_at']) <= timestamp(sessions[sid]['registration_end_at'])):
            raise ValueError(f'報名 {r["application_id"]} 的 applied_at 不在報名期間')
        if not boolean(r['is_paid']):
            unpaid_count += 1
            if any(r[k] for k in ('ticket_number', 'prelim_score', 'prelim_result', 'secondary_score', 'secondary_result')) or boolean(r['is_secondary_qualified']):
                raise ValueError(f'未繳費報名 {r["application_id"]} 卻有准考證、考試資格或結果')
        if INTERN_LABEL in (r.get('remarks') or ''):  # remarks 欄已從 CSV 移除，沒有這欄時略過
            intern_count += 1
            if r['candidate_id'] in teacher_cert_ids:
                raise ValueError(f'實習教師考生 {r["candidate_id"]} 卻有教師證紀錄')

    coi_ids = {r['application_id'] for r in data['Application_COI_Declaration']}
    if not coi_ids.issubset(app_ids):
        raise ValueError('APPLICATION_COI_DECLARATION 參照不存在的 application_id')
    print(f'CSV 驗證完成：43 科、1000 位考生、{unpaid_count} 筆未繳費、{intern_count} 筆實習教師報名。')
    return data, subject_map, candidates


def connect():
    try:
        import psycopg
    except ImportError as exc:
        raise SystemExit('匯入 PostgreSQL 前請先執行：python -m pip install "psycopg[binary]"') from exc
    dbname = os.getenv('PGDATABASE')
    if not dbname:
        raise ValueError('為避免誤連資料庫，請先設定 PGDATABASE')
    pwd = os.getenv('PGPASSWORD')
    if pwd is None:
        pwd = getpass.getpass('PostgreSQL 資料庫密碼：')
    return psycopg.connect(
        host=os.getenv('PGHOST', 'localhost'),
        port=os.getenv('PGPORT', '5432'),
        dbname=dbname,
        user=os.getenv('PGUSER', 'postgres'),
        password=pwd,
    )


def main():
    parser = argparse.ArgumentParser(description='CSV 檢查及九張業務表匯入')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='只讀 CSV，不連資料庫（預設）')
    group.add_argument('--commit', action='store_true', help='真正寫入資料庫')
    args = parser.parse_args()

    data, expected_subjects, candidates = validate_csvs()
    if not args.commit:
        print('僅檢查 CSV，未修改 PostgreSQL。如需匯入，使用 --commit。')
        return

    with connect() as conn:
        from psycopg import sql
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            print('目前連線資料庫：', cur.fetchone()[0])
            cur.execute('SELECT subject_id, subject_name FROM subject')
            actual_subjects = {code.strip(): name for code, name in cur.fetchall()}
            if actual_subjects != expected_subjects:
                missing = set(expected_subjects) - set(actual_subjects)
                extra = set(actual_subjects) - set(expected_subjects)
                wrong_names = {code for code in set(actual_subjects) & set(expected_subjects)
                               if actual_subjects[code] != expected_subjects[code]}
                raise ValueError(
                    '資料庫 SUBJECT 尚未與新版 43 科同步。請先在已備份的測試資料庫更新 seed。'
                    f' 缺少={sorted(missing)}、多出={sorted(extra)}、名稱不同={sorted(wrong_names)}'
                )
            cur.execute('SELECT candidate_id FROM candidate_account')
            db_candidates = {r[0] for r in cur.fetchall()}
            if db_candidates != candidates:
                raise ValueError(
                    f'CANDIDATE_ACCOUNT 的考生 ID 與 CSV 不一致：'
                    f'資料庫有 {len(db_candidates)} 人、CSV 有 {len(candidates)} 人。'
                    '請先完成 02_import_accounts_bcrypt.py --all。'
                )
            # COPY 不是重複匯入工具：只允許九張業務表全部為空時使用。
            for table in ORDER:
                q = sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier(table.lower()))
                cur.execute(q)
                count = cur.fetchone()[0]
                if count:
                    raise ValueError(
                        f'{table} 已有 {count} 筆資料。為避免重複主鍵，請先備份並清空測試資料；本程式不會刪除資料。'
                    )

            for table in ORDER:
                columns = HEADERS[table]
                query = sql.SQL('COPY {} ({}) FROM STDIN').format(
                    sql.Identifier(table.lower()),
                    sql.SQL(', ').join(sql.Identifier(c) for c in columns),
                )
                with cur.copy(query) as copy:
                    for row in data[table]:
                        copy.write_row(tuple(None if row[c] == '' else row[c] for c in columns))
                print(f'已匯入 {table}：{len(data[table])} 筆')

            # CSV 直接指定 identity PK，因此需將 Sequence 推進到最大 ID。
            for table, column in (
                ('candidate_education', 'edu_id'),
                ('candidate_cte', 'cte_id'),
                ('teacher_certificate', 'teacher_cert_id'),
                ('candidate_experience', 'experience_id'),
                ('exam_application', 'application_id'),
            ):
                cur.execute(
                    sql.SQL('SELECT setval(pg_get_serial_sequence(%s, %s), '
                            '(SELECT MAX({col}) FROM {tbl}), true)').format(
                        col=sql.Identifier(column), tbl=sql.Identifier(table)
                    ),
                    (table, column),
                )
    print('所有九張業務表匯入完成並 COMMIT；SUBJECT 與既有照片沒有更動。')


if __name__ == '__main__':
    main()
