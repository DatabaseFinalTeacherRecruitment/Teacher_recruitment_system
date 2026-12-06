#!/usr/bin/env python3
"""幫 CSV 補上合理的時間欄位（只改 data/*.csv，不連資料庫）。

為什麼需要：原本 CSV 沒有時間欄位，匯入時全部變成「匯入當下」同一個時間，
報名時間、個資版本時間、學經歷建立時間都一樣，看不出歷史先後。

產生規則（對應計畫書 2.2 節）：
1. 每位考生先註冊（個資第 1 版），幾分鐘內陸續填寫學經歷，之後才報名。
2. 報名時間落在該場次的報名期間內（報名開始 ~ 截止前 1 小時）。
3. 同一考生所有事件的時間嚴格遞增，且不會有兩個事件同一時間。
4. 個資第 2 版的時間：若某次報名鎖定第 2 版，就放在那次報名之前、上一次報名之後；
   若沒有報名用到第 2 版，就放在最後一次報名之後。
5. 報名鎖定的版本 = 報名當下最新的版本。原始資料有 7 筆是「較晚的場次卻鎖定較舊的版本」，
   不可能發生，本程式會把它們改成當時最新的版本，並列出修改了哪幾筆。

6. 准考證號碼依報名時間重新編號（場次+科別+4 位流水號），與系統配發規則一致。

固定亂數種子，重跑結果相同。用法：
    python scripts/01_generate_timestamps.py          # 只顯示會改什麼
    python scripts/01_generate_timestamps.py --write  # 寫回 CSV
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SEED = 20261129
SITE_OPEN = datetime(2026, 8, 20, 9, 0)      # 系統開放註冊（第一個場次查詢開始前）
DATA_END = datetime(2026, 11, 28, 22, 0)     # 模擬資料的最後時間
HISTORY = {  # 表格 -> 主鍵
    "Candidate_Education": "edu_id",
    "Candidate_CTE": "cte_id",
    "Teacher_Certificate": "teacher_cert_id",
    "Candidate_Experience": "experience_id",
}
FMT = "%Y-%m-%d %H:%M:%S.%f"


def read(name):
    with (DATA / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames), list(r)


def write(name, head, rows):
    with (DATA / f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def rand_between(rng: random.Random, lo: datetime, hi: datetime, waking=True) -> datetime:
    """lo~hi 之間的隨機時間；waking=True 時盡量落在 07:00~23:59。"""
    span = (hi - lo).total_seconds()
    assert span > 0, (lo, hi)
    for _ in range(50):
        t = lo + timedelta(seconds=rng.uniform(0, span))
        if not waking or 7 <= t.hour:
            break
    return t.replace(microsecond=rng.randrange(1_000_000))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="寫回 data/*.csv")
    args = ap.parse_args()
    rng = random.Random(SEED)

    _, sessions = read("Exam_Session")
    reg = {s["session_id"]: (ts(s["registration_start_at"]), ts(s["registration_end_at"])) for s in sessions}
    p_head, profiles = read("Candidate_Profile")
    a_head, apps = read("Exam_Application")
    hist = {t: read(t) for t in HISTORY}

    versions = defaultdict(list)
    for p in profiles:
        versions[p["candidate_id"]].append(p)
    apps_of = defaultdict(list)
    for a in apps:
        apps_of[a["candidate_id"]].append(a)
    rows_of = defaultdict(list)
    for t, (_, rows) in hist.items():
        for r in rows:
            rows_of[r["candidate_id"]].append((t, r))

    fixed = []
    for cid in sorted(versions):
        vs = sorted(versions[cid], key=lambda p: int(p["version"]))
        mine = sorted(apps_of[cid], key=lambda a: reg[a["session_id"]][0])

        # 報名時間：各場次報名期間內，同一考生依場次先後
        for a in mine:
            lo, hi = reg[a["session_id"]]
            a["applied_at"] = rand_between(rng, lo, hi - timedelta(hours=1))
        # 場次報名期間可能重疊（例如 11503 與 11504），改依實際報名時間排序
        mine.sort(key=lambda a: a["applied_at"])
        # 鎖定版本 = 當時最新版本（只會往上修正）
        best = 1
        for a in mine:
            v = int(a["profile_version"])
            if v < best:
                fixed.append((a["application_id"], cid, a["session_id"], v, best))
                a["profile_version"] = str(best)
            best = max(best, int(a["profile_version"]))

        # 註冊時間：第一次報名前 3 小時 ~ 30 天
        first = mine[0]["applied_at"] if mine else DATA_END
        lo = max(SITE_OPEN, first - timedelta(days=30))
        registered = rand_between(rng, lo, first - timedelta(hours=3))
        vs[0]["updated_at"] = registered

        # 學經歷：註冊後每筆間隔 1~6 分鐘
        t = registered
        rows = sorted(rows_of[cid], key=lambda x: (list(HISTORY).index(x[0]), int(x[1][HISTORY[x[0]]])))
        for _, r in rows:
            t += timedelta(seconds=rng.uniform(60, 360))
            r["created_at"] = t.replace(microsecond=rng.randrange(1_000_000))
            t = r["created_at"]
        last_setup = t

        # 之後的個資版本
        for p in vs[1:]:
            v = int(p["version"])
            users = [a for a in mine if int(a["profile_version"]) >= v]
            before = [a["applied_at"] for a in mine if int(a["profile_version"]) < v]
            lo = max([last_setup, *before]) + timedelta(minutes=5)
            hi = users[0]["applied_at"] - timedelta(minutes=5) if users else DATA_END
            p["updated_at"] = rand_between(rng, lo, hi)
            last_setup = p["updated_at"]

    renumbered = renumber_tickets(apps)
    check(versions, apps_of, rows_of, reg)
    check_tickets(apps)

    print(f"准考證號碼依報名時間重編：{renumbered} 張號碼有變動。")
    print(f"個資版本 {len(profiles)} 筆、報名 {len(apps)} 筆、學經歷 "
          f"{sum(len(r) for _, r in hist.values())} 筆已排好時間。")
    print(f"修正鎖定版本 {len(fixed)} 筆（報名序號, 考生, 場次, 原版本 -> 新版本）：")
    for f in fixed:
        print("  ", *f)
    if not args.write:
        print("只顯示結果，沒有寫檔。確認後加 --write。")
        return

    def add(head, col):
        return head if col in head else head + [col]

    for p in profiles:
        p["updated_at"] = p["updated_at"].strftime(FMT)
    write("Candidate_Profile", add(p_head, "updated_at"), profiles)
    for a in apps:
        a["applied_at"] = a["applied_at"].strftime(FMT)
    write("Exam_Application", add(a_head, "applied_at"), apps)
    for t, (head, rows) in hist.items():
        for r in rows:
            r["created_at"] = r["created_at"].strftime(FMT)
        head = [c for c in head if c != "created_at"]
        head.insert(head.index("deleted_at"), "created_at")
        write(t, head, rows)
    print("已寫回 data/*.csv。")


def renumber_tickets(apps) -> int:
    """准考證號碼 = 場次代碼 + 科別代碼 + 4 位流水號，依報名時間先後編號（與系統配發規則相同）。

    只重排「已經有准考證」的報名，不新增也不移除准考證；回傳號碼有變動的張數。
    """
    groups = defaultdict(list)
    for a in apps:
        if a["ticket_number"]:
            groups[(a["session_id"], a["subject_id"])].append(a)
    changed = 0
    for (sid, subj), rows in groups.items():
        rows.sort(key=lambda a: (a["applied_at"], int(a["application_id"])))
        for i, a in enumerate(rows, 1):
            new = f"{sid}{subj}{i:04d}"
            changed += a["ticket_number"] != new
            a["ticket_number"] = new
    return changed


def check_tickets(apps):
    """自我檢查：同場次同科別的准考證號碼不重複，且號碼越大報名時間越晚。"""
    seen = set()
    groups = defaultdict(list)
    for a in apps:
        if a["ticket_number"]:
            assert a["ticket_number"] not in seen, a
            seen.add(a["ticket_number"])
            groups[a["ticket_number"][:7]].append(a)
    for rows in groups.values():
        rows.sort(key=lambda a: a["ticket_number"])
        assert all(x["applied_at"] <= y["applied_at"] for x, y in zip(rows, rows[1:])), rows[0]["ticket_number"]


def check(versions, apps_of, rows_of, reg):
    """自我檢查：時間嚴格遞增、在報名期間內、鎖定版本為當時最新版。"""
    for cid, vs in versions.items():
        events = [p["updated_at"] for p in vs] + [r["created_at"] for _, r in rows_of[cid]] \
            + [a["applied_at"] for a in apps_of[cid]]
        assert len(set(events)) == len(events), cid
        v1 = min(vs, key=lambda p: int(p["version"]))["updated_at"]
        assert all(e >= v1 for e in events), cid
        for a in apps_of[cid]:
            lo, hi = reg[a["session_id"]]
            assert lo <= a["applied_at"] <= hi, a
            assert all(r["created_at"] < a["applied_at"] for _, r in rows_of[cid]), a
            current = max((p for p in vs if p["updated_at"] <= a["applied_at"]), key=lambda p: int(p["version"]))
            assert current["version"] == a["profile_version"], a


if __name__ == "__main__":
    main()
