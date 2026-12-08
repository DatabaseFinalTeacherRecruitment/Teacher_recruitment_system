# 中學教師甄選系統 | Teacher Recruitment System

資料庫系統期末專題 — 第 05 組

## 1. 專案簡介（Project Overview）

本專案建立一套中學教師甄選管理系統，將考生履歷管理、甄選報名、資格審查、繳費登錄、准考證配發、成績登錄與錄取結果公告等作業整合於網頁平台。

系統以 PostgreSQL 儲存關聯式資料，透過資料表限制、交易及歷史版本設計維護資料完整性，並使用 MongoDB 儲存履歷異動時的完整快照。考生可更新目前履歷，而已送出報名的場次仍可查閱報名當時的履歷內容。

| 使用者 | 主要功能 |
| --- | --- |
| 考生 | 註冊、登入、修改個人資料及學經歷、管理教師資格證明、甄選報名、查詢繳費資訊、准考證與成績結果 |
| 試務人員 | 管理場次、科別與員額、審查報考資格、登錄繳費、配發准考證、登錄成績、核定錄取結果與名次、公告結果、匯出 PDF 履歷 |
| 資料庫 | 履歷版本管理、報名時履歷鎖定、關聯式資料驗證、MongoDB 快照重建、測試資料重置與備份還原、資料分析與 SQL 效能實驗 |

## 2. 使用技術（Tech Stack）

- 網頁：HTML、CSS、JavaScript、Flask
- 後端：Python、FastAPI、REST API、JWT
- 資料庫：PostgreSQL（psycopg）、MongoDB（PyMongo）
- 密碼保護：bcrypt
- PDF 履歷匯出：ReportLab
- 自動化測試：pytest

網頁透過 `backend_bridge.py` 直接呼叫後端程式及 PostgreSQL；一般網頁操作不需要另外啟動 FastAPI 伺服器。FastAPI 可獨立啟動供 API 測試。

## 3. 安裝與設定（Installation & Setup）

以下以 Windows PowerShell 的本機環境為例。請依序完成步驟，再啟動網站。

### Step 1 — 安裝必要軟體

| 軟體 | 需求 | 下載網址 |
| --- | --- | --- |
| Python | 依專案測試文件為 3.10 以上；實際套件安裝須符合 `requirements.txt` | [Python](https://www.python.org/downloads/) |
| PostgreSQL | 15 以上；開發環境使用 17 | [PostgreSQL](https://www.postgresql.org/download/) |
| MongoDB Community Server | 本機 MongoDB 服務，供履歷快照功能使用 | [MongoDB](https://www.mongodb.com/try/download/community) |
| Git | 下載專案用；也可直接下載 ZIP | [Git](https://git-scm.com/downloads) |

pgAdmin 4 和 MongoDB Compass 為選用工具，可分別查看 PostgreSQL 資料及 MongoDB 文件。安裝 Python 時請勾選 Add Python to PATH；安裝 PostgreSQL 時請記下 `postgres` 密碼及連接埠（通常為 5432）。啟動 PostgreSQL 與 MongoDB 服務後再繼續。

### Step 2 — 下載專案

本說明對應 GitHub 的 `main` 分支：

```powershell
git clone https://github.com/DatabaseFinalTeacherRecruitment/Teacher_recruitment_system.git
cd Teacher_recruitment_system\backend
```

若不使用 Git，請開啟 [GitHub Repository](https://github.com/DatabaseFinalTeacherRecruitment/Teacher_recruitment_system)，選擇 Code → Download ZIP，解壓縮後在其中的 `backend` 資料夾開啟 PowerShell。

### Step 3 — 建立虛擬環境並安裝套件

在 `backend/` 資料夾執行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

以下指令均使用此虛擬環境的 Python，不需要另外啟用虛擬環境。macOS/Linux 使用者可將 `python` 改為 `python3`、`.\.venv\Scripts\python.exe` 改為 `./.venv/bin/python`，並將路徑分隔符改為 `/`。

### Step 4 — 設定資料庫連線

仍在 `backend/` 資料夾執行：

```powershell
Copy-Item .env.example .env
notepad .env
```

在 `.env` 中設定下列內容（請換成自己的 PostgreSQL 密碼）：

```dotenv
PGPASSWORD=你的PostgreSQL密碼
DATABASE_URL=postgresql://postgres@localhost:5432/teacher_selection
JWT_SECRET=請換成至少32位元組的隨機字串
JWT_EXPIRE_MINUTES=480
APP_TIMEZONE=Asia/Taipei
CORS_ORIGINS=*
```

可用下列指令產生隨機 JWT 金鑰，再貼至 `.env` 的 `JWT_SECRET`：

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

- 若 PostgreSQL 使用不同帳號、埠號，請修改 `DATABASE_URL`。
- 使用者必須有建立資料庫及資料表所需權限。
- MongoDB 預設連線為 `mongodb://127.0.0.1:27017`，資料庫名稱與 PostgreSQL 相同，預設為 `teacher_selection`。本機預設不需另外設定；若需要指定其他 MongoDB 連線，可在執行各 Python 程式前於該終端機設定 `$env:MONGO_URL`。
- `.env` 不應提交至 GitHub；不要使用正式營運的密碼或資料庫。

### Step 5 — 初始化資料庫及匯入測試資料

請確認 PostgreSQL 和 MongoDB 已啟動，並在 `backend/` 執行：

```powershell
.\.venv\Scripts\python.exe scripts\setup_db.py
```

此程式會自動完成以下工作：

1. 建立 PostgreSQL 資料庫 `teacher_selection`。
2. 執行 `database/schema.sql`、`database/seed.sql` 及 `backend/sql/extras.sql`。
3. 匯入 1,000 名考生和 3 名試務人員帳號，使用 bcrypt 儲存密碼雜湊。
4. 匯入其餘 CSV 測試資料，保留已設定的歷史時間。
5. 設定帳號建立時間，建立報名期間涵蓋執行當天的展示場次 `11507`。
6. 依 PostgreSQL 歷史資料重建 MongoDB `resume_snapshots` 集合。

帳號雜湊需逐筆計算，初始化可能需要數分鐘。請確認終端機顯示「完成！」，且沒有 MongoDB 重建失敗警告。若 MongoDB 沒有啟動，PostgreSQL 主系統仍可初始化，啟動 MongoDB 後執行下列指令補建快照：

```powershell
.\.venv\Scripts\python.exe scripts\rebuild_resume_snapshots.py --stats
```

> 不必事先手動建立 `teacher_selection`，也不必再逐一執行 SQL 或匯入程式。若同名資料庫已存在，`setup_db.py` 會略過初始化；若先前初始化中斷，請確認該資料庫是可刪除的測試資料庫後，使用第 7 節的重置方式重新建立。

## 4. 啟動系統（Running the System）

每次使用時，確認資料庫服務已啟動。在兩個獨立 PowerShell 終端機中進入專案的 `backend/` 資料夾，分別執行：

**終端機 1：試務管理端**

```powershell
.\.venv\Scripts\python.exe ..\frontend_and_test_backend\admin_app.py
```

**終端機 2：考生端**

```powershell
.\.venv\Scripts\python.exe ..\frontend_and_test_backend\candidate_app.py
```

| 網站 | 本機網址 |
| --- | --- |
| 試務管理端 | <http://127.0.0.1:41251> |
| 考生端 | <http://127.0.0.1:41252> |

使用期間請保持兩個終端機開啟。停止網站時在各終端機按 `Ctrl+C`。

### 選用：獨立測試後端 API

若需查看 REST API 文件，可另開終端機，在 `backend/` 執行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

開啟 <http://127.0.0.1:8000/docs>，可透過 Swagger UI 查看及測試 API。需要登入的 API 須先呼叫 `/auth/candidate/login` 或 `/auth/admin/login` 取得 `access_token`，再按 Authorize 輸入 token。一般網站測試不需要執行此步驟。

## 5. 簡短操作教學（Quick Start）

### 5.1 測試帳號

完成資料庫初始化後，使用下列測試帳號登入（僅供本機專題展示）：

| 網站 | 帳號 | 密碼 |
| --- | --- | --- |
| 試務管理端 | `selection_admin` | `Tch!KHqcc@9zXu!l7f` |
| 考生端 | `Q198038977` | `jXHH_2PA1UYkdj9l#` |

其他帳號可在以下檔案查詢：

- [Admin_Passwords_Training.csv](data/test_credentials/Admin_Passwords_Training.csv)
- [Candidate_Passwords_Training.csv](data/test_credentials/Candidate_Passwords_Training.csv)

### 5.2 示例：考生報名與歷史履歷驗證

1. 開啟考生端並登入。
2. 在「開放報名的場次」選擇展示場次 `11507`，點選「登記」。
3. 選擇國文、數學或英文其中一科，確認履歷及相關聲明後送出報名。
4. 確認報名成功，記下報名編號，並至「查看報名的場次」查看報名及繳費資訊。
5. 在「維護個人履歷表」修改電話或新增經歷，儲存後確認最新履歷已更新。
6. 回到報名紀錄查看該場次的鎖定履歷，確認仍保留報名當時的資料，不受後續履歷修改影響。
7. 登入試務管理端，開啟 `11507` 場次詳情，確認新報名考生出現在名單中，並可查看資格狀態及報名資料。

若 `11507` 已過報名期限，請在 `backend/` 執行：

```powershell
.\.venv\Scripts\python.exe scripts\create_demo_session.py
```

程式會建立或調整展示場次的日期，使其涵蓋當前時間。

### 5.3 示例：試務管理與甄選結果

1. 登入試務管理端，查看既有場次及報名名單。
2. 以已截止場次查看准考證、初試成績、複試成績及結果，或勾選考生匯出 PDF 履歷。
3. 若要測試完整試務流程，可建立新場次、讓考生報名，再於報名截止後登錄繳費及配發准考證。
4. 輸入初試及複試成績，由試務人員核定錄取結果與名次。
5. 設定准考證或成績結果的開放查詢時間，並確認資料已就緒；考生端在公告條件成立後即可查詢。

> 資格不符者仍可報名，系統標示「待複核」；成績門檻只提供建議，最終結果由試務人員核定。

### 5.4 示例：MongoDB 履歷快照

完成 5.2 的履歷修改後，使用 MongoDB Compass 連線至 `mongodb://127.0.0.1:27017`，開啟 `teacher_selection` → `resume_snapshots`，可按 `candidate_id` 篩選考生、依 `snapshot_at` 由新至舊排序。

也可在 mongosh 執行（本機另需安裝 MongoDB Shell）：

```javascript
use teacher_selection
db.resume_snapshots.find({ candidate_id: "Q198038977" }).sort({ snapshot_at: -1 })
```

每份文件包含 `candidate_id`、`snapshot_at`、`trigger`、`changes`、`profile_version` 及完整 `resume`。履歷異動在 PostgreSQL 交易成功後才同步；單純報名不會建立新的履歷異動快照。報名當時的鎖定履歷則由 PostgreSQL 的版本與有效期間還原，兩者用途不同。

## 6. 測試與驗證（Testing）

### 6.1 初始測試資料

以下是隨專案提供的 CSV 資料筆數，未計入初始化時額外建立的展示場次或後續使用者操作。

| 資料 | 筆數 |
| --- | ---: |
| 考生帳號 | 1,000 |
| 試務人員帳號 | 3 |
| 招考科目 | 43 |
| 個資版本 | 1,094 |
| 學歷 | 2,210 |
| 師資職前教育證明 | 776 |
| 教師證書 | 692 |
| 工作經歷 | 756 |
| 甄選場次 | 6 |
| 場次科別員額 | 221 |
| 報名紀錄 | 1,460 |
| 利益衝突申報 | 6 |

新建資料庫後，另有展示場次 `11507` 及 3 筆場次科別員額，因此初始 `exam_session` 應為 7 筆、`session_subject_quota` 應為 224 筆。

### 6.2 檢查 CSV 與資料庫

在 `backend/` 執行以下指令，可驗證 CSV 而不寫入 PostgreSQL：

```powershell
.\.venv\Scripts\python.exe ..\scripts\03_import_related_data.py --check
```

亦可在 pgAdmin 的 Query Tool 開啟 `teacher_selection`，執行以下 SQL 確認主要資料筆數：

```sql
SELECT 'candidate_account' AS table_name, COUNT(*) AS row_count FROM candidate_account
UNION ALL SELECT 'admin_user', COUNT(*) FROM admin_user
UNION ALL SELECT 'subject', COUNT(*) FROM subject
UNION ALL SELECT 'exam_session', COUNT(*) FROM exam_session
UNION ALL SELECT 'session_subject_quota', COUNT(*) FROM session_subject_quota
UNION ALL SELECT 'exam_application', COUNT(*) FROM exam_application;
```

原始資料驗證查詢另見 `database/verify_import.sql`。該檔部分日期條件是針對原始 CSV 的固定歷史期間設計，不適用於展示場次 `11507` 或後續新增的場次，請勿將其日期檢查結果直接視為整套系統失敗。

### 6.3 自動化測試

在 `backend/` 執行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

測試會另外建立（或重建）`teacher_selection_test` 資料庫，不修改正式的 `teacher_selection`。MongoDB 未啟動時，部分履歷快照測試會被跳過；如需驗證完整功能，請先啟動 MongoDB。以實際測試輸出是否有 failed/error 判斷結果。

### 6.4 歷史時間設計

測試資料的時間欄位已預先產生並儲存在 CSV，避免一次匯入使歷史履歷版本的建立時間過於接近。`scripts/01_generate_timestamps.py` 為歷史時間生成工具，正常安裝時不需再執行。

PostgreSQL 保留個資 `updated_at`、學經歷 `created_at`／`deleted_at` 與報名 `applied_at`；報名時鎖定當下的個資版本及時間。MongoDB 的 `snapshot_at` 對應 PostgreSQL 的履歷異動事件時間，而不是快照實際匯入 MongoDB 的時間，因此可從 PostgreSQL 重建原有歷史。

### 6.5 資料處理與分析

本專案另提供 PostgreSQL 與 MongoDB 的資料分析腳本，包含報名概況、初試成績、歷史報名資格符合率、報名時間分布及履歷快照分析，並支援跨資料庫分析報名前的履歷異動情形。

各項查詢的執行方式、統計口徑及注意事項請參閱 [資料處理與分析（報告第 3.3 節）](database/analysis/README.md)。

### 6.6 SQL 效能優化與索引分析

效能實驗於獨立測試資料庫 `teacher_selection_bench` 進行，在初始資料的基礎上新增 100,000 名合成考生及 600,000 筆報名紀錄，並比較歷史學歷查詢的索引效能、報名名單查詢的不同索引配置，以及資格符合率查詢的 SQL 改寫效能。

測試資料庫建置、資料完整性驗證、實驗執行方式及測量結果請參閱 [SQL 效能優化與索引分析（報告第 3.4 節）](database/bench/README.md)。

> 第 6.5、6.6 節為選用的資料分析與效能實驗。一般安裝及網站展示不需執行大量測試資料生成，請勿在展示資料庫 `teacher_selection` 執行生成腳本。

## 7. 資料庫重置與備份（Database Reset & Backup）

> 以下操作僅適用於本機測試資料庫。重置會刪除現有資料，請先關閉網站並備份重要資料。

### 7.1 恢復初始測試資料

在 `backend/` 執行：

```powershell
.\.venv\Scripts\python.exe scripts\setup_db.py --reset
```

程式會刪除並重建 `.env` 指定的 PostgreSQL 資料庫，重新匯入初始資料、建立展示場次，並嘗試重建 MongoDB 履歷快照。這是恢復初始測試資料的功能，不是重置為無資料的空白 schema。

### 7.2 備份及還原測試狀態

使用 `db_snapshot.py`（需要 PostgreSQL 的 `pg_dump` 與 `pg_restore`）。若找不到工具，請將 PostgreSQL 的 `bin` 資料夾加入 PATH，或設定 `$env:PG_BIN` 指向該資料夾，例如 `C:\Program Files\PostgreSQL\17\bin`。

```powershell
# 儲存快照
.\.venv\Scripts\python.exe scripts\db_snapshot.py save --label before-demo

# 列出快照
.\.venv\Scripts\python.exe scripts\db_snapshot.py list

# 還原最新快照（先關閉網站及 API）
.\.venv\Scripts\python.exe scripts\db_snapshot.py restore latest
```

備份存放於 `backend/db_snapshots/`。還原會取代資料庫並嘗試重建 MongoDB 快照；考生上傳的照片檔案不會隨資料庫還原。

### 7.3 專案資料庫備份檔

`database/backup/teacher_selection.dump` 是以 `setup_db.py` 建立的初始測試資料庫（PostgreSQL custom 格式，內容與第 6.1 節筆數相同，含展示場次 `11507`）。若不想執行 `setup_db.py`，也可以直接還原這份備份。請依自己的 PostgreSQL 安裝路徑、帳號及埠號調整，並在 `backend/` 執行：

```powershell
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres -p 5432 teacher_selection
& "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" -U postgres -p 5432 -d teacher_selection --no-owner ..\database\backup\teacher_selection.dump
.\.venv\Scripts\python.exe scripts\rebuild_resume_snapshots.py --stats
```

MongoDB 的履歷快照由 PostgreSQL 的歷史資料推導，最後一行會依還原後的資料重建 `resume_snapshots`。若展示場次 `11507` 已過報名期限，請執行第 5.2 節的 `create_demo_session.py`。

## 8. 專案結構（Project Structure）

```text
Teacher_recruitment_system/
├── backend/
│   ├── app/                  # 後端 API、交易、履歷歷史及快照
│   ├── scripts/              # 初始化、展示場次、快照重建與備份
│   ├── sql/extras.sql        # 額外資料庫索引
│   ├── tests/                # 自動化測試
│   ├── .env.example          # 環境變數範例
│   ├── requirements.txt      # Python 套件需求
│   └── README.md             # 後端 API 文件
├── frontend_and_test_backend/
│   ├── admin_app.py          # 試務管理端入口
│   ├── candidate_app.py      # 考生端入口
│   ├── backend_bridge.py     # 網頁與正式後端的橋接層
│   ├── routes/               # 網頁路由
│   ├── templates/            # HTML 樣板
│   └── static/               # 靜態資源
├── database/
│   ├── schema.sql            # PostgreSQL 資料表及限制
│   ├── seed.sql              # 科目初始資料
│   ├── verify_import.sql     # 資料匯入驗證查詢
│   ├── analysis/             # PostgreSQL、MongoDB 資料分析（見 6.5）
│   ├── bench/                # 大量測試資料與 SQL 效能實驗（見 6.6）
│   └── backup/               # 資料庫備份檔（見 7.3）
├── data/
│   ├── *.csv                 # 模擬考生及甄選資料
│   ├── photos/               # 測試照片
│   └── test_credentials/     # 測試帳號及密碼
├── scripts/
│   ├── 01_generate_timestamps.py
│   ├── 02_import_accounts_bcrypt.py
│   └── 03_import_related_data.py
├── docs/                     # 系統測試及流程文件
└── README.md
```

## 9. 常見問題（Troubleshooting）

| 問題 | 解決方式 |
| --- | --- |
| 找不到 Python 或套件 | 確認 Python 已加入 PATH，且在 `backend/` 使用虛擬環境的 Python 執行安裝與啟動指令。 |
| `password authentication failed` | 檢查 `backend/.env` 的 `PGPASSWORD`、帳號及資料庫設定。 |
| `connection refused` | 確認 PostgreSQL 已啟動、連線埠正確。 |
| 初始化顯示資料庫已存在 | 若已完整初始化可直接啟動；若上次失敗，確認是可刪除的測試資料庫後再使用 `--reset`。 |
| 找不到資料表或欄位 | 確認使用正確分支及資料庫，並依新版 schema 初始化。 |
| MongoDB 快照未重建 | 啟動 MongoDB，確認連線網址，再執行 `scripts/rebuild_resume_snapshots.py --stats`。 |
| 網頁無法開啟 | 確認對應 Flask 程式持續執行，41251、41252 埠未被其他程式占用。 |
| 考生無可報名場次 | 執行 `scripts/create_demo_session.py` 更新展示場次。 |
| 網站重啟後被登出 | 重新登入；預設 Flask 登入金鑰會在每次啟動時重新產生。 |
| `pg_dump` 或 `pg_restore` 找不到 | 依第 7.2 節設定 PostgreSQL 工具路徑。 |

## 10. 其他文件及資料安全

- [後端 API 說明](backend/README.md)
- [完整測試步驟](docs/測試步驟.md)
- [資料處理與分析](database/analysis/README.md)
- [SQL 效能優化與索引分析](database/bench/README.md)
- [GitHub Repository](https://github.com/DatabaseFinalTeacherRecruitment/Teacher_recruitment_system)

本專案提供的資料及帳密供課程測試使用。請勿輸入真實個資或使用正式密碼；本機 `.env`、資料庫備份、HTTPS 私鑰及實際上傳的個人照片不應提交至 GitHub。本安裝教學以本機開發及展示為目的，非正式對外部署指引。
