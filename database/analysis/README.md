# 3.3 資料處理與分析

[返回專案 README](../../README.md) · [3.4 SQL 效能優化與索引分析](../bench/README.md)

本目錄提供系統管理者／資料分析師直接操作資料庫的五項分析功能，涵蓋 PostgreSQL、MongoDB 及跨資料庫分析。無須啟動網站或透過前端操作。所有分析腳本皆為唯讀，不修改資料、Schema 或索引。

## 1. 執行前準備

1. 依[專案安裝說明](../../README.md)安裝 PostgreSQL、MongoDB 與 Python 相依套件。
2. 依[效能測試資料庫建置說明](../bench/README.md#1-建立獨立測試資料庫)建立 `teacher_selection_bench`（PostgreSQL 與 MongoDB 同名）。若只重現 3.3，不必執行大量資料生成腳本；若要重現 3.4，請完成大量資料生成及驗證。
3. PostgreSQL 可使用 VS Code 的 PostgreSQL 擴充套件、pgAdmin Query Tool 或 psql。選擇測試資料庫後，先單獨執行：

   ```sql
   SELECT current_database();
   ```

   預期為 `teacher_selection_bench`。若不是，停止並切換連線；部分分析 SQL 並未內建拒絕其他資料庫的檢查。
4. MongoDB 使用 VS Code MongoDB Playground，連線至本機 `mongodb://127.0.0.1:27017`，確認 `teacher_selection_bench.resume_snapshots` 存在且有資料。所有指令以本機預設連線為例。

## 2. 功能清單

| 功能 | 執行檔案 | 資料來源 | 決策價值 |
| --- | --- | --- | --- |
| 3.3.1 報名概況與競爭程度 | [01_application_statistics.sql](01_application_statistics.sql) | PostgreSQL | 規劃各科員額與場次 |
| 3.3.2 初試成績與分布 | [02_prelim_score_analysis.sql](02_prelim_score_analysis.sql) | PostgreSQL | 評估試題難度、成績分布與通過情況 |
| 3.3.3 歷史報名資格符合率 | [03_qualification_analysis.sql](03_qualification_analysis.sql) | PostgreSQL | 檢查資格審查一致性與資料品質 |
| 3.3.4 報名時間與尖峰 | [04_registration_time.sql](04_registration_time.sql) | PostgreSQL | 安排行政人力與系統資源 |
| 3.3.5 履歷修改行為 | [05_resume_analysis.mongodb.js](05_resume_analysis.mongodb.js)、[05_resume_before_application.py](05_resume_before_application.py) | MongoDB、PostgreSQL | 評估是否需要提前提醒更新履歷 |

## 3. PostgreSQL 分析操作

開啟相應 SQL 檔案；有多個 Query 的檔案請分別反白執行各段完整 SQL（包括 `WITH` 到最後分號），並保留結果表格。也可以在專案根目錄使用 psql，例如：

```powershell
psql -X -h localhost -p 5432 -U postgres -d teacher_selection_bench -W -v ON_ERROR_STOP=1 -f "database/analysis/01_application_statistics.sql"
```

若 `psql` 不在 PATH，請使用安裝目錄下 `psql.exe` 的完整路徑；其他 SQL 檔案同理。

### 3.3.1 報名概況與競爭程度

- 使用 `exam_session`、`subject`、`session_subject_quota`、`exam_application`。
- 依場次與科目統計員額、報名筆數、已繳費及未繳費筆數、繳費率、報名競爭倍率與繳費後競爭倍率。
- 使用 `LEFT JOIN` 保留有員額但無人報名的組合，並以 `FILTER` 進行條件式計數。
- 繳費率 = 已繳費筆數 / 報名筆數；競爭倍率 = 報名筆數 / 員額。無人報名時繳費率為 NULL；繳費後競爭倍率不等於實際到考競爭倍率。

### 3.3.2 初試成績與分數分布

- 使用 `exam_session`、`subject`、`session_subject_quota`、`exam_application`。
- Query A：各場次、各科的成績筆數、平均、樣本標準差、最高／最低分、通過與未通過筆數及通過率。
- Query B：用 `width_bucket` 將分數分成十級，保留零筆的區間；最後一級包含 100 分。
- 通過率以已登錄初試結果的筆數為分母，而非所有報名筆數。樣本不足時標準差可能為 NULL。
- 實際初試最低通過分數若以 `actual_cutoff_score` 顯示，指已登錄「通過」者的最低分，並非場次設定的 `prelim_threshold`；若無通過者則為 NULL。以目前檔案欄位為準。

### 3.3.3 歷史報名資格符合率

- 使用 `exam_session`、`exam_application`、`candidate_education`、`candidate_cte`、`teacher_certificate`；Query B 另用 `subject`。
- Query A：依 `require_teaching_cert`、`require_cte`、`require_bachelor` 的組合統計場次數、報名筆數、資格具備情況及符合率。
- Query B：列出不符合必要資格、需要人工複核的報名紀錄，不輸出考生姓名或身分證字號。
- Query C：使用 `VALUES` 驗證歷史時間邊界；預期 `test_passed` 均為 true。

歷史資料有效條件：

```sql
created_at <= applied_at
AND (deleted_at IS NULL OR applied_at < deleted_at)
```

教師證須為同報考科目、報名當下有效且核發日期不晚於報名日；CTE 以任一科有效的修畢證明為準；學士資格包含已畢業的學士、碩士、博士，畢業年月不晚於報名年月。副學士仍為合法學歷資料，但不屬於學士以上資格。場次不要求某項資格時，不會因缺少該項而判定不合格。

限制：使用目前儲存的場次資格旗標還原歷史履歷；若旗標事後變更，無法還原原始場次要求。畢業年月只有月精度，CTE 科別及其他審查條件須以實際業務規則確認。本分析僅涵蓋已儲存報名紀錄，不代表所有潛在考生。大量合成資料的報名皆符合目前資格，不能據此推論真實考生皆符合資格。

### 3.3.4 報名時間分布與尖峰

- 使用 `exam_session`、`exam_application`。
- Query A：各場次報名總數、期間內外報名數、最後 72 小時報名量及比例。
- Query B：使用 `generate_series` 補齊每日日期及視窗函數計算累積報名量。
- Query C：使用 `DENSE_RANK` 找出各場次最高報名量日期，保留並列第一。
- Query D：以 `VALUES` 驗證時間邊界；另執行檔案末尾的筆數對帳查詢。

報名期間為閉區間 `[registration_start_at, registration_end_at]`；最後 72 小時不早於報名開始時間。分析包含未繳費紀錄；期間外資料另行統計。尚未到達的日期若為零筆，不代表預測結果。若報名期限曾修改，本分析無法完整還原舊期限。

## 4. MongoDB 履歷快照分析

使用 VS Code MongoDB 擴充套件，連線本機 MongoDB，開啟 [05_resume_analysis.mongodb.js](05_resume_analysis.mongodb.js) 作為 Playground。檔案已指定 `use('teacher_selection_bench')`。

先將 `const QUERY` 設為 `'CHECK'` 並執行 Run All；確認有資料、欄位型別正確，且各異常檢查無紀錄，再依序將 `QUERY` 改成下列值、各執行一次：

| QUERY | 用途 |
| --- | --- |
| `CHECK` | 檢查欄位型別、時間格式、重複時間、trigger、changes 等 |
| `A` | 各考生後續履歷快照次數分布，包含零次者 |
| `B` | 初始／後續快照的 trigger 類型與次數 |
| `C` | changes 類型、出現次數與涉及的快照數 |
| `D` | 快照總數、考生數、初始與後續快照、changes 對帳 |
| `TYPES` / `FIELDS` | 選用：欄位型別與欄位名稱檢查 |

每位考生最早的快照作為初始基準，不計入後續修改次數。快照數並不必然等於實際使用者操作次數。聚合中的 `$set` 只產生查詢暫時欄位，不更新集合。Playground 版 CHECK 以本專案已驗證的本地 ISO 時間字串為前提；若時間型別或格式不符，先停止核對，不直接執行其他分析。

本次實測的 MongoDB 資料範圍為 1,000 位考生、5,528 份快照（1,000 份初始、4,528 份後續）。3.4 新增的 PostgreSQL 合成資料未同步重建 MongoDB，因此不能將兩者視為完全相同的樣本。

## 5. 跨資料庫分析：報名前七天履歷修改（Query E）

[05_resume_before_application.py](05_resume_before_application.py) 由 PostgreSQL 讀取報名時間、MongoDB 讀取快照時間，使用 candidate_id 對應，輸出整體與各場次的 JSON 統計，不輸出考生 ID 或履歷內容。

在專案根目錄的 PowerShell 執行（使用本專案 `backend/.venv`，不要使用其他 Python 專案的虛擬環境）：

```powershell
.\backend\.venv\Scripts\python.exe -B database/analysis/05_resume_before_application.py
```

程式需要 `psycopg` 與 `pymongo`；若缺少套件，先依根目錄 README 安裝後端依賴，確認正確虛擬環境。程式預設連線 PostgreSQL `localhost:5432`、帳號 `postgres` 及 MongoDB `127.0.0.1:27017`，兩者皆指定 `teacher_selection_bench`。依本機配置調整連線參數；密碼在執行時由 `getpass` 輸入，不要寫入版本庫。

時間區間為 `[applied_at - 7 days, applied_at)`，排除最早的初始快照。無報名前初始基準者列為 `unknown`；有基準且沒有觀察到後續修改者為 `not_observed`；有後續修改者為 `modified`。比例以具有報名前基準的報名紀錄為分母，另提供不重複考生數與 unknown 筆數。同一考生多次報名可能產生多筆配對。

若 MongoDB 為 BSON Date，必須先確認其 UTC 與台灣本地時間儲存慣例一致，再使用 `--bson-utc-taipei`；字串時間正常時不需此參數。若 PostgreSQL 已放大而 MongoDB 尚未重建，新增的報名可能被歸為 unknown，不可視為沒有修改。

## 6. 結果保存

建議在本機建立 `database/analysis/results/` 儲存查詢結果、截圖或 JSON；該資料夾已由根目錄 `.gitignore` 排除。提交版本庫的內容為分析腳本及說明，不包含本機履歷快照、密碼、個人資料或原始查詢輸出。
