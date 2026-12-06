# 中學教師甄選系統 — 後端 API

Python + FastAPI + PostgreSQL。前後端以 **REST API + JSON** 溝通：前端用 `fetch` 呼叫下列網址，後端回傳 JSON。

## 一、啟動（在 `backend` 資料夾）

第一次：

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # 再打開 .env 填入自己的 PostgreSQL 密碼與埠號
.venv\Scripts\python scripts\setup_db.py   # 建資料庫 teacher_selection 並匯入組員的測試資料
```

之後每次：

```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload
```

打開 **http://127.0.0.1:8000/docs**：所有 API 的互動式說明，可直接在網頁上試用。

### 啟動完整系統（前端網站 + 資料庫）

前端組員的 Flask 網站（`frontend_and_test_backend/`）已經串接資料庫：原本「待後端實作」的函式都改成呼叫
`frontend_and_test_backend/backend_bridge.py`，它直接使用本資料夾的後端程式，所以**不需要另外開 FastAPI**。
裝好上面的套件、設定好 `.env` 後，開兩個終端機（都在 `backend` 資料夾）：

```powershell
.venv\Scripts\python ..\frontend_and_test_backend\admin_app.py       # 試務管理端 http://127.0.0.1:41251
```

```powershell
.venv\Scripts\python ..\frontend_and_test_backend\candidate_app.py   # 考生端     http://127.0.0.1:41252
```

測試帳號與密碼在 `data/test_credentials/`。目前資料中沒有「正在報名中」的場次，示範報名時請先在試務端建立一個報名期間包含今天的場次。

前端畫面文字與資料庫值的對照（以前端為主，由 `backend_bridge.py` 轉換）：
初試「錄取複試／未錄取」= 資料庫「通過／未通過」；複試「正取1、備取2」= 資料庫「正取／備取」＋依同科複試成績排出的名次；
科別「國文科」= 資料庫「國文」；學歷「高中職」= 資料庫「高中」（「副學士」資料庫不支援，會提示錯誤）。
在場次頁勾選尚未配發的考生並配發准考證時，系統會先把他們登錄為已繳費，再配發 4 位流水號。

跑自動測試（會另外建立 `teacher_selection_test`，不碰正式資料）：

```powershell
.venv\Scripts\python -m pytest -q
```

## 二、前端怎麼呼叫

### 1. 登入取得 token

```js
const res = await fetch("http://127.0.0.1:8000/auth/candidate/login", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ username: "V215229142", password: "測試密碼" }),
});
const { access_token } = await res.json();
```

測試帳號密碼在 `data/test_credentials/`（考生與管理者各一份 CSV）。管理者改呼叫 `/auth/admin/login`。

### 2. 之後的請求都帶上 token

```js
await fetch("http://127.0.0.1:8000/me/applications", {
  headers: { Authorization: `Bearer ${access_token}` },
});
```

### 3. 錯誤格式

失敗時 HTTP 狀態碼不是 2xx，訊息在 `detail`（中文，可直接顯示給使用者）：

| 狀態碼 | 意思 | 例子 |
|---|---|---|
| 400 | 不符合業務規則 | 不在報名期間、本場未開此科 |
| 401 | 未登入或登入過期 | 請重新登入 |
| 403 | 角色不對 | 考生呼叫管理端 API |
| 404 | 找不到 | 場次不存在 |
| 409 | 資料衝突 | 同場重複報名、身分證已註冊 |
| 422 | 欄位格式錯誤 | `detail` 是陣列，列出哪個欄位錯 |

時間格式為 ISO 8601（台北時間、不含時區），例如 `2026-11-20T10:30:00`；日期為 `2026-11-20`。

## 三、API 一覽

### 公開（不需登入）

| 方法 | 網址 | 功能 |
|---|---|---|
| GET | `/subjects` | 13 個科別 |
| GET | `/sessions` | 查詢期間內的場次，含 `status`：尚未開放報名／報名中／報名已截止 |
| GET | `/sessions/{session_id}` | 單一場次與招考科別、員額 |
| GET | `/photos/{身分證字號}.jpg` | 考生照片（來自 `data/photos/`）。個人資料的 `photo_url` 是 `photos/xxx.jpg`，前端直接接在後端網址後面即可：`<img src="http://127.0.0.1:8000/photos/xxx.jpg">` |
| POST | `/auth/candidate/register` | 考生註冊（身分證字號＋密碼＋個資），成功直接回傳 token |
| POST | `/auth/candidate/login`、`/auth/admin/login` | 登入 |

### 考生（帶考生 token）

| 方法 | 網址 | 功能 |
|---|---|---|
| PUT | `/auth/candidate/password` | 改密碼 |
| GET / PUT | `/me/profile` | 查看最新個資／更正個資（產生新版本，舊版保留） |
| POST | `/me/photo` | 上傳大頭照（`multipart/form-data`，欄位 `file`，JPG／PNG，2 MB 內）；新增一個個資版本，舊照片保留 |
| GET | `/me/profile/versions` | 所有個資版本 |
| GET / POST | `/me/education`、`/me/cte`、`/me/certificates`、`/me/experience` | 學歷、師資職前教育證明、教師證書、服務經歷：列出有效資料／新增 |
| PUT / DELETE | 同上加 `/{id}` | 修改（舊列失效、產生新列，**id 會變**）／刪除 |
| GET | 同上加 `?include_history=true` | 連同已失效的歷史列 |
| GET | `/me/resume` | 目前完整履歷（報名送出前預覽） |
| GET | `/me/eligibility?session_id=&subject_id=` | 檢查報考資格：`status` 為「符合」或「待複核」（不符仍可報名） |
| POST | `/me/applications` | 報名：`{session_id, subject_id, coi_declarations:[{stakeholder_name, relationship}], confirm:true}`；回傳 `eligibility_status`、`eligibility_problems` |
| GET | `/me/applications` | 我的報名；准考證號碼與成績**只在公告後**才有值，否則為 `null` |
| GET | `/me/applications/{id}` | 單筆報名＋報名當下鎖定的履歷 `resume_snapshot` |

### 試務管理（帶管理者 token）

| 方法 | 網址 | 功能 |
|---|---|---|
| GET / POST | `/admin/sessions` | 所有場次（含報名統計）／建立場次 ；可傳 `exam_type`（正式教師／兼任教師／代理代課第一招／第二招／第三招以上），自動設定資格勾選並補進名稱 |
| GET / PATCH | `/admin/sessions/{sid}` | 場次詳細（含各科員額、門檻、統計）／修改 |
| PUT / DELETE | `/admin/sessions/{sid}/subjects/{subject_id}` | 設定招考科別的員額與門檻／移除 |
| GET | `/admin/sessions/{sid}/applications?subject_id=&is_paid=&eligibility_status=` | 報名名單，含依報名當下履歷判斷的 `eligibility_status`（符合／待複核）與原因 |
| POST | `/admin/sessions/{sid}/payments` | 登錄繳費：`{candidate_ids:[...]}` 或 `{application_ids:[...]}` |
| POST | `/admin/sessions/{sid}/tickets` | 報名截止後配發准考證（場次＋科別＋4 位流水號）；可傳 `{application_ids:[...]}` 只配發給核定的報名 |
| POST | `/admin/sessions/{sid}/publish` | 開放查詢：`{stage:"ticket"/"prelim"/"secondary", open:true, open_at?}` |
| PUT | `/admin/sessions/{sid}/scores/prelim`、`.../scores/secondary` | 批次登分：`{items:[{ticket_number, score}]}` |
| GET | `/admin/sessions/{sid}/prelim/suggest`、`.../secondary/suggest` | 依門檻（與員額）算出的**建議結果**與原因，不寫入 |
| PUT | `/admin/sessions/{sid}/results/prelim` | **試務人員核定**初試結果：`{items:[{ticket_number, result:"通過"/"未通過", is_secondary_qualified?}]}` |
| PUT | `/admin/sessions/{sid}/results/secondary` | **試務人員核定**複試結果：`{items:[{ticket_number, result:"正取"/"備取"/"未錄取"}]}` |
| POST | `/admin/sessions/{sid}/prelim/decide`、`.../secondary/decide` | 一鍵採用建議；預設只填尚未核定者，`?overwrite=true` 才覆蓋 |
| GET / PATCH | `/admin/applications/{id}` | 單筆報名詳細／人工修改成績、結果、備註 |
| GET | `/admin/candidates/{candidate_id}` | 考生目前履歷、個資版本、報名紀錄 |
| GET | `/admin/sessions/{sid}/export?format=json\|csv\|html\|pdf` | 匯出報名當下的履歷；`html` 可直接列印；`pdf` 為書面履歷表（每人一頁起，含照片、簽名欄） |
| POST | `/admin/resumes/pdf` | 指定考生匯出 PDF：`{targets:[{candidate_id, session_id?}]}`；不填場次 = 最新履歷，填場次 = 報名當下鎖定的履歷 |

## 四、程式結構

```
backend/
├─ app/
│  ├─ main.py        建立 FastAPI、錯誤轉換、CORS
│  ├─ config.py      讀 .env
│  ├─ db.py          連線池；一個請求 = 一筆交易
│  ├─ security.py    bcrypt 密碼、JWT 登入權杖
│  ├─ schemas.py     請求欄位格式與驗證
│  ├─ history.py     個資版本、學經歷有效期間、列鎖、事件時間、履歷還原
│  ├─ rules.py       報考資格、公告開放判斷
│  ├─ pdf.py         書面履歷表 PDF（reportlab，內嵌中文字型）
│  └─ routers/       auth / public / candidate / admin
├─ scripts/setup_db.py   建資料庫並執行組員的匯入腳本
├─ sql/extras.sql        額外索引（不改 database/schema.sql）
└─ tests/                自動測試（test_frontend.py 走完前端網站的完整流程）

frontend_and_test_backend/backend_bridge.py   前端網站 ↔ 後端程式與資料庫的橋接層
scripts/01_generate_timestamps.py             幫 CSV 產生合理的時間欄位（已執行過，結果在 data/*.csv）
```

## 五、計畫書規則如何實作

- **個資更正**：鎖定 `candidate_account` 該考生列，交易內取 `MAX(version)+1` 新增一列。
- **學經歷修改**：舊列 `deleted_at = T`，同一交易新增 `created_at = T` 的新列；刪除只設 `deleted_at`。
- **事件時間 T**：`GREATEST(目前時間, 該考生前一事件 + 1 微秒)`，保證嚴格遞增。
- **報名**：同一把列鎖內檢查報名期間、科別、同場限報一科，記錄當下最新 `profile_version` 與 `applied_at = T`。
- **甄選類型**：計畫書 1.1.2 依類型規定資格。類型不另存欄位，建立或修改場次時傳 `exam_type`，後端換算成 `require_teaching_cert`／`require_cte`／`require_bachelor`，並在名稱後補「（類型）」（名稱已含類型則不補）。正式、兼任、代理第一招：教師證書；代理第二招：師資職前教育證明；代理第三招以上：大學畢業。
- **報考資格**：計畫書寫「結果及資格由試務人員核定」，所以資格不符**不擋報名**，標為「待複核」；管理端以報名當下的學經歷判斷，試務人員再決定是否繳費、配發准考證。
- **初試／複試結果**：計畫書寫結果「不假定由分數及門檻唯一決定」，所以門檻只產生建議；結果由試務人員核定（可與建議不同），一鍵採用建議時不覆蓋已人工核定的結果。
- **大頭照**：照片屬於個資，換照片＝新增一個個資版本，新檔存於 `data/photos/uploads/`（不上傳 GitHub），舊檔保留給已報名場次的快照。
- **還原報名當下履歷**：個資取 `profile_version`；學經歷取 `created_at <= t AND (deleted_at IS NULL OR t < deleted_at)`。
- **公告**：考生端只有在開關為開、且已到開放時間時，才回傳准考證號碼與成績。
