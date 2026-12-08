# 3.4 SQL 效能優化與索引分析

[返回專案 README](../../README.md) · [3.3 資料處理與分析](../analysis/README.md)

本目錄提供獨立效能測試資料庫的合成資料生成、完整性驗證及三項 PostgreSQL 效能實驗。展示資料庫 `teacher_selection` 保持原狀；所有測試僅在 `teacher_selection_bench` 進行，不需要修改前端、後端、Schema 或既有 CSV。

## 1. 建立獨立測試資料庫

先依[專案 README](../../README.md)完成 PostgreSQL、MongoDB、後端虛擬環境及 `.env` 的初始設定。下列流程依專案原有 `backend/scripts/setup_db.py` 設計，使用本機預設 PostgreSQL 帳號 `postgres` 與 port 5432。若本機設定不同，依實際連線資訊調整。

**已建立且驗證完成的 bench 不需重新初始化或重置；直接到第 2 節確認即可。** 初次建立時，從專案根目錄執行以下 PowerShell，以暫時環境變數指定測試資料庫，而不修改 `backend/.env`：

```powershell
$oldDatabaseUrl = $env:DATABASE_URL
Push-Location backend
try {
    $env:DATABASE_URL = 'postgresql://postgres@localhost:5432/teacher_selection_bench'
    .\.venv\Scripts\python.exe scripts/setup_db.py
    if ($LASTEXITCODE -ne 0) { throw 'Benchmark database setup failed.' }
} finally {
    if ($null -eq $oldDatabaseUrl) {
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    } else {
        $env:DATABASE_URL = $oldDatabaseUrl
    }
    Pop-Location
}
```

密碼依原專案設定取得，不要寫入 SQL、README 或 Git。執行前確認 setup_db 的目標為 bench；若初始化程式或連線設定有變更，依根目錄 README 核對。不要在網站使用的資料庫執行 `--reset`，也不要為了測試永久修改 `.env`。初始化預期建立 12 張 PostgreSQL 資料表、43 科、5 個額外索引、原始 1,000 位模擬考生與報名資料，以及同名 MongoDB 履歷快照。

## 2. 大量測試資料生成及驗證

### 2.1 連線與執行工具

在專案根目錄的 PowerShell 設定 psql 路徑（以 PostgreSQL 18 的 Windows 預設安裝路徑為例）：

```powershell
$psql = 'C:\Program Files\PostgreSQL\18\bin\psql.exe'
& $psql -X -h localhost -p 5432 -U postgres -d teacher_selection_bench -W -v ON_ERROR_STOP=1 -c 'SELECT current_database();'
```

只在輸出為 `teacher_selection_bench` 時繼續。也可在 VS Code PostgreSQL 擴充套件或 pgAdmin 選擇 bench 連線並執行 SQL。不要將網站的連線改到 bench。

### 2.2 生成合成資料（只執行一次）

[generate_bench_data_v2.sql](generate_bench_data_v2.sql) 使用 `generate_series`、集合式 `INSERT ... SELECT` 及固定 MD5 種子生成資料，建立完成後更新規劃器統計資訊。腳本只在 bench 執行，檢查原始資料與索引存在，並以單一 DO 敘述完成合成資料寫入。若合成 ID 或場次範圍已被使用，會拒絕重跑，不會自動刪除既有資料。

```powershell
& $psql -X -h localhost -p 5432 -U postgres -d teacher_selection_bench -W -v ON_ERROR_STOP=1 -f 'database/bench/generate_bench_data_v2.sql'
```

完整執行整份腳本，不要反白中間片段。若執行失敗，先查明錯誤及資料狀態，不要直接重置或刪除資料。合成帳號共用原始模擬帳號的一份密碼雜湊以避免十萬次 bcrypt；只可用於隔離的本機測試，不應用於公開登入或正式服務。

| 資料表 | 預期新增筆數 |
| --- | ---: |
| candidate_account | 100,000 |
| candidate_profile | 130,000 |
| candidate_education | 250,000 |
| candidate_cte | 90,000 |
| teacher_certificate | 70,000 |
| candidate_experience | 60,000 |
| exam_session | 60 |
| session_subject_quota | 1,800 |
| exam_application | 600,000 |

合成考生 ID 為 `X000000001` 至 `X000100000`，場次為民國 105–114 年每年六場（10501–11406），每場 30 科。部分考生具有多版本個資及歷史學歷。原始 1,000 位模擬考生保留，MongoDB 不因本腳本而重建。

### 2.3 驗證資料

執行 [validate_bench_data_v2.sql](validate_bench_data_v2.sql)。可在 SQL 編輯器分別反白 Query A、B、C、D1、D2，或一次使用 psql 執行全檔：

```powershell
& $psql -X -h localhost -p 5432 -U postgres -d teacher_selection_bench -W -v ON_ERROR_STOP=1 -f 'database/bench/validate_bench_data_v2.sql'
```

| 查詢 | 預期結果 |
| --- | --- |
| A | 合成筆數符合預期，`count_ok` 均為 true |
| B | 37 項完整性檢查，`violation_count` 均為 0、`passed` 均為 true |
| C | 5 個既有索引定義、欄位順序及 valid/ready 狀態皆正確 |
| D1 | 指定考生的舊學歷在 2021 年歷史時點有效、新學歷在目前有效 |
| D2 | 指定場次與科目的報名筆數大於 0 |

本次實測資料包含 601,460 筆報名、252,210 筆學歷、90,776 筆 CTE、70,692 筆教師證及 67 場甄選。若已完成上述驗證，不需再執行生成腳本。

## 3. 既有索引

以下為後端原有 [extras.sql](../../backend/sql/extras.sql) 的五個額外 B-tree 索引，實驗不永久修改這些索引。

| 索引 | 資料表 | 索引欄位（依順序） |
| --- | --- | --- |
| idx_education_history | candidate_education | candidate_id, created_at, deleted_at |
| idx_cte_history | candidate_cte | candidate_id, created_at, deleted_at |
| idx_certificate_history | teacher_certificate | candidate_id, created_at, deleted_at |
| idx_experience_history | candidate_experience | candidate_id, created_at, deleted_at |
| idx_application_session_subject | exam_application | session_id, subject_id |

例如原有學歷與報名名單索引之定義（僅供說明，無須另外執行）：

```sql
CREATE INDEX IF NOT EXISTS idx_education_history
ON candidate_education (candidate_id, created_at, deleted_at);

CREATE INDEX IF NOT EXISTS idx_application_session_subject
ON exam_application (session_id, subject_id);
```

## 4. 實驗操作與保存輸出

三項實驗均使用 `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`，每個測試條件暖機一次、正式執行三次，以正式執行時間中位數為代表值，並保留對應執行計畫、Buffers、結果一致性及索引驗證。

請使用本機獨立測試資料庫；關閉連線到 bench 的其他查詢與網站操作，避免鎖競爭。A、B 會在子交易內暫時執行索引 DDL 並回滾，請使用 autocommit 的 psql 執行整份檔案，不要單獨執行 DROP/CREATE INDEX；C 為 Repeatable Read、Read Only 交易。C 腳本本身包含 BEGIN / ROLLBACK，因此不要另外包在 `psql --single-transaction` 裡。

在專案根目錄執行以下 PowerShell（承接第 2 節 `$psql` 設定）。每個腳本分別執行並輸入 PostgreSQL 密碼，輸出保存在被 Git 忽略的 results 目錄：

```powershell
New-Item -ItemType Directory -Force 'database/bench/results' | Out-Null
$experiments = @(
    @{ Name = 'A'; File = 'benchmark_A_education_history_v3.sql' },
    @{ Name = 'B'; File = 'benchmark_B_application_list.sql' },
    @{ Name = 'C'; File = 'benchmark_C_qualification.sql' }
)
foreach ($experiment in $experiments) {
    $sqlFile = "database/bench/$($experiment.File)"
    $logFile = "database/bench/results/$($experiment.Name)_measurements.txt"
    & $psql -X -h localhost -p 5432 -U postgres -d teacher_selection_bench -W -v ON_ERROR_STOP=1 -f $sqlFile 2>&1 |
        ForEach-Object { $_.ToString() } |
        Set-Content -Encoding UTF8 -Path $logFile
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0 -or -not (Select-String -Quiet -Path $logFile -Pattern "$($experiment.Name)_STATUS=SUCCESS") -or (Select-String -Quiet -Path $logFile -Pattern "$($experiment.Name)_STATUS=FAILED")) {
        throw "Experiment $($experiment.Name) failed. Check $logFile."
    }
    Select-String -Path $logFile -Pattern 'STATUS=|RESULT_EQUAL|SPEEDUP|MEDIAN \|'
}
```

A 使用本次實測修正過的 v3 檔案（PostgreSQL 18 的 `Actual Rows` 可為 `2.00`，應以 numeric 轉型）。若遇到舊版本的 `invalid input syntax for type bigint`，請確認 `actual_rows` 的轉型與已提交的修正版一致。C 可能耗時較長；請保留完整輸出，不要將尚未完成的測量當作結果。若發生鎖逾時或 SQL 錯誤，先確認交易狀態及索引狀態，再重新執行該實驗；不要手動清除既有索引。

### 4.1 實驗 A：歷史學歷查詢

檔案：[benchmark_A_education_history_v3.sql](benchmark_A_education_history_v3.sql)。

```sql
SELECT * FROM public.candidate_education
WHERE candidate_id = 'X000012345'
  AND created_at <= TIMESTAMP '2021-05-10 10:00:00'
  AND (deleted_at IS NULL OR TIMESTAMP '2021-05-10 10:00:00' < deleted_at)
ORDER BY created_at, edu_id;
```

比較暫時移除 `idx_education_history` 與保留該索引的情況。以回滾還原原有索引，並確認兩組均返回相同的 2 筆歷史學歷。執行計畫由 Parallel Seq Scan / Gather / Sort 改為 Bitmap Index Scan / Bitmap Heap Scan / Sort。

### 4.2 實驗 B：場次科別報名名單

檔案：[benchmark_B_application_list.sql](benchmark_B_application_list.sql)。

```sql
SELECT a.application_id, a.candidate_id, a.applied_at, a.is_paid, a.ticket_number
FROM public.exam_application a
WHERE a.session_id = '11003' AND a.subject_id = 'EN'
ORDER BY a.applied_at;
```

- B0：無專用報名名單索引，保留 PK、UNIQUE 等其他索引（包含 `uq_secondary_rank`，可使用其前兩個欄位）。
- B1：原有 `(session_id, subject_id)` 索引。
- B2：用暫時的 `(session_id, subject_id, applied_at)` 索引替代原有專用索引。

B2 的比較索引如下（僅供說明，不要單獨執行）：

```sql
CREATE INDEX idx_bench_application_session_subject_applied_at
ON public.exam_application (session_id, subject_id, applied_at);
```

三組查詢結果均為 334 筆，並檢查內容完全一致。B2 省略 Sort，但實測未觀察到明顯加速，索引空間由約 6.69 MiB 增加至 23.31 MiB（約 3.49 倍），故不建議永久加入該索引。

### 4.3 實驗 C：歷史資格符合率 SQL 改寫

檔案：[benchmark_C_qualification.sql](benchmark_C_qualification.sql)。

選擇 3.3.3 Query A 作為高複雜度分析案例。C1 保留原始 `EXISTS` 相關子查詢；C2 將歷史資格判斷改寫為 `LEFT JOIN` 與 `GROUP BY`，以 `COUNT(資格主鍵) > 0` 判斷是否存在有效紀錄。兩組保留完全相同的時間、資格條件及最終統計方式，且 C2 先依報名分組，避免 JOIN 造成最終報名數重複計算。

C1 實際執行計畫反覆查詢歷史索引，六個 SubPlan 合計 2,746,840 次；C2 採 Seq Scan、Hash Join 及兩個平行工作程序，將 781,787 筆中間資料分組還原為 601,460 筆報名，減少大量重複存取。雖然暫存區塊讀寫增加，整體時間仍明顯改善。雙向 `EXCEPT ALL` 確認全部 601,460 筆資格判定及三組統計結果一致。未改動任何索引。

### 4.4 選用：3.3 SQL 初步效能篩選

[profile_33_queries.sql](profile_33_queries.sql) 對八段關聯式分析查詢各執行一次並依 Execution Time 排列；不包括純 VALUES 測試或 MongoDB。可用同樣的 psql 指令執行並保存為 `results/33_query_profile.txt`。

此腳本為初步篩選，不是嚴謹的速度排名；固定順序與快取可能影響結果。此外，02_A 沿用建立篩選腳本當時的 `prelim_threshold` 版本，與最終分析腳本的 `actual_cutoff_score` 欄位可能不同。若需要精確比較最終版本，先同步該段查詢並重新測量。實驗 C 的選擇理由為查詢複雜度及實驗指引，而非已確認的全體查詢速度排名。

## 5. 本次實測結果（PostgreSQL 18.6）

測量單位為 ms；以下均為正式執行三次的中位數，不含暖機及 Planning Time。Shared Hit / Read 代表 PostgreSQL 共享緩衝區存取次數，不等同實體磁碟讀取量。

| 條件 | Execution Time (ms) | Shared Hit | Shared Read |
| --- | ---: | ---: | ---: |
| A：無學歷歷史索引 | 106.029 | 3,681 | 0 |
| A：有學歷歷史索引 | 0.044 | 5 | 0 |
| B0：無專用索引 | 0.170 | 25 | 0 |
| B1：原有專用索引 | 0.176 | 8 | 0 |
| B2：暫時三欄索引 | 0.178 | 10 | 0 |
| C1：EXISTS | 159,106.704 | 11,305,647 | 6,367 |
| C2：JOIN + GROUP BY | 8,005.587 | 13,387 | 1,823 |

| 實驗 | 結論 |
| --- | --- |
| A | 加速約 2,409.75 倍，執行時間降低約 99.959%；保留既有歷史索引 |
| B | 三組時間差極小；維持原索引配置，不新增三欄索引 |
| C | 加速約 19.874 倍，執行時間降低約 94.968%；建議大量資格分析採用改寫 SQL |

本次結果取自 A_measurements.txt、B_measurements.txt、C_measurements.txt，實測原始輸出及整合 Excel 另存本機 `results/`（未納入版本庫）。實際重現時的執行時間會受硬體、快取、資料分布及 PostgreSQL 設定影響。固定測量順序及少量重複次數是本次實驗限制。大量合成資料以高中、學士、碩士為主，未額外生成副學士與博士；所有報名皆符合當前資格，對資格不符及高重複履歷資料的情境涵蓋有限。不可將本次速度比解讀為網站端完整請求延遲或所有查詢的一般性改善幅度。

## 6. 完成驗證及安全性

使用各實驗的最終 log 驗證：

| 實驗 | 必要條件 |
| --- | --- |
| A | `A_STATUS=SUCCESS`、`RESULT_EQUAL=true`、原索引 OID 恢復、`FINAL_INDEX_CHECK` 五項通過 |
| B | `B_STATUS=SUCCESS`、`RESULT_EQUAL=true`、`all_index_metadata_equal=true`、`proposed_index_absent=true`、五個原索引通過 |
| C | `C_STATUS=SUCCESS`、`RESULT_EQUAL=true`、雙向差異 0、`all_index_metadata_equal=true`、交易 ROLLBACK 完成 |

最後再執行 `validate_bench_data_v2.sql` 的 Query C，確認五個既有索引均存在且有效。A/B 的索引 DDL 由腳本內部交易回滾，C 全程唯讀；不需手動重建索引。若任何驗證失敗，不採用該次測量結果。

`database/bench/results/` 僅供本機實測紀錄，不提交大型測試資料庫備份或個人資料。不直接修改 `database/schema.sql`、`backend/sql/extras.sql`、展示 CSV 或網站程式。本次實驗僅提出索引保留與 SQL 改寫建議，未永久新增索引或將改寫套用於後端。
