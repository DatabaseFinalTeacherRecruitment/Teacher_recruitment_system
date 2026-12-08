"""3.3.5 Query E：報名前七天內的後續履歷快照（PostgreSQL + MongoDB）。
只讀本機 teacher_selection_bench；不匯出個資、不新增 collection、不修改後端。
執行：python -B database/analysis/05_resume_before_application.py
若 snapshot_at 為 BSON Date，先確認 UTC -> 台灣本地時間的儲存慣例，
再加 --bson-utc-taipei；若格式不同則停止，不自行猜測。
"""
from __future__ import annotations
import argparse
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from getpass import getpass
import json
import re

BENCH = 'teacher_selection_bench'
LOCAL_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d{1,6})?')
TAIPEI = timezone(timedelta(hours=8))


def local_time(value, bson_confirmed=False):
    if isinstance(value, str) and LOCAL_PATTERN.fullmatch(value):
        return datetime.fromisoformat(value)
    if isinstance(value, datetime):
        if not bson_confirmed:
            raise ValueError('BSON Date 必須先確認 UTC 與台灣本地時間的對應，再加 --bson-utc-taipei')
        utc = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return utc.astimezone(TAIPEI).replace(tzinfo=None)
    raise ValueError('snapshot_at 不是支援的本地 ISO 字串或 BSON Date')


def classify(times, applied_at):
    """[applied_at-7 days, applied_at)，排除最早快照；沒有報名前初始基準則 unknown。"""
    if not times or times[0] >= applied_at:
        return 'unknown', 0
    left = bisect_left(times, applied_at - timedelta(days=7), lo=1)
    right = bisect_left(times, applied_at, lo=1)
    count = right - left
    return ('modified' if count else 'not_observed'), count


def summarize(records):
    total = len(records)
    known = [r for r in records if r[1] != 'unknown']
    modified = [r for r in records if r[1] == 'modified']
    unknown = [r for r in records if r[1] == 'unknown']
    return {
        'application_count': total,
        'applications_with_prior_baseline': len(known),
        'unknown_history_applications': len(unknown),
        'modified_application_count': len(modified),
        'no_observed_modification_count': len(known) - len(modified),
        'modified_application_pct_of_known': round(100*len(modified)/len(known), 2) if known else None,
        'distinct_applicants': len({r[0] for r in records}),
        'distinct_applicants_with_observed_modification': len({r[0] for r in modified}),
        'distinct_applicants_with_unknown_history': len({r[0] for r in unknown}),
        'matched_snapshot_application_pairs': sum(r[2] for r in modified),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bson-utc-taipei', action='store_true')
    args = parser.parse_args()
    import psycopg
    from pymongo import MongoClient
    password = getpass('本機 PostgreSQL postgres 密碼（不顯示）：')
    with psycopg.connect(host='localhost', port=5432, dbname=BENCH, user='postgres', password=password) as conn:
        del password
        conn.read_only = True
        if conn.execute('SELECT current_database()').fetchone()[0] != BENCH:
            raise RuntimeError('資料庫不是 bench，停止')
        apps = conn.execute('SELECT candidate_id, session_id, applied_at FROM public.exam_application ORDER BY application_id').fetchall()
    if not apps:
        raise RuntimeError('exam_application 無資料，停止')
    histories = defaultdict(list)
    types = set()
    with MongoClient('mongodb://127.0.0.1:27017', serverSelectionTimeoutMS=5000) as mongo:
        col = mongo[BENCH]['resume_snapshots']
        for doc in col.aggregate([{'$project': {'_id': 0, 'candidate_id': 1, 'snapshot_at': 1}}]):
            cid = doc.get('candidate_id')
            value = doc.get('snapshot_at')
            if not isinstance(cid, str) or not cid:
                raise ValueError('candidate_id 缺少或型別不符')
            types.add(type(value))
            histories[cid].append(local_time(value, args.bson_utc_taipei))
    if not histories or len(types) != 1:
        raise RuntimeError('MongoDB 快照為空或時間型別混用，停止')
    for times in histories.values():
        times.sort()
        if len(times) != len(set(times)):
            raise RuntimeError('同考生快照時間重複，需先核對，不自動修改')
    all_records = []
    by_session = defaultdict(list)
    for cid, session, applied_at in apps:
        if applied_at.tzinfo is not None:
            raise ValueError('applied_at 應為無時區 timestamp，請先核對')
        status, count = classify(histories.get(cid, []), applied_at)
        record = (cid, status, count)
        all_records.append(record)
        by_session[session].append(record)
    print(json.dumps({'overall': summarize(all_records), 'by_session': [dict(session_id=s, **summarize(rows)) for s, rows in sorted(by_session.items())]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
