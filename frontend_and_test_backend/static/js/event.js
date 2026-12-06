// 教師甄選系統 - 單一場次詳情頁邏輯 (event.js)

const detailView = document.getElementById("session-detail-view");
const eventCode = detailView ? detailView.dataset.eventCode : "";

let currentEvent = null;
let issuedApplicants = [];
let unissuedApplicants = [];
let selectedIssuedTickets = new Set();
let selectedUnissuedIds = new Set();
let issuedEditMode = null; // null | "prelim" | "secondary" | "note"
let unissuedNoteEditMode = false; // 尚未配發准考證名單的備註編輯模式
let activeQuotaModalType = null; // "prelim" | "secondary"
let secondaryTieState = null; // 複試同分人工排序狀態

// 登出管理系統
function handleAdminLogout() {
  window.location.href = "/admin_logout";
}

// 返回甄選場次清單
function backToSessionList() {
  window.location.href = "/admin_home";
}

// 取得場次基本資訊、期程、招考科別與公告開關
async function loadEventDetail() {
  if (!eventCode) return;

  const res = await fetch(`/api/admin/get-event-detail/${eventCode}`);
  const data = await res.json();
  if (!data.ok || !data.event) return;

  currentEvent = data.event;
  const ev = currentEvent;

  document.getElementById("sd-banner-title").textContent = ev.title;
  document.getElementById("sd-banner-session-id").textContent = ev.code;
  document.getElementById("sd-banner-type-text").textContent = ev.type;
  document.getElementById("sd-banner-eligibility").textContent = ev.eligibility;
  document.getElementById("sd-banner-fee").textContent = `NT$ ${ev.fee}`;

  const statusBadge = document.getElementById("sd-banner-status-badge");
  statusBadge.textContent = ev.status;
  statusBadge.className = `badge ${ev.status === "開放查詢中" ? "badge-green" : ""}`;

  // 招考科別標籤與篩選下拉選單
  document.getElementById("sd-banner-subjects").innerHTML = ev.subjects
    .map((s) => `<span class="badge">${s.name} (${s.quota}名)</span>`)
    .join("");

  const subjectFilter = document.getElementById("session-subject-filter");
  subjectFilter.innerHTML =
    `<option value="ALL">全部招考科別</option>` +
    ev.subjects.map((s) => `<option value="${s.code}">${s.name}</option>`).join("");

  renderUnifiedTimeline();
}

// 合併後的單一時間軸：依目前實際時間動態渲染進度，並支援直接修改日期時間與勾選開放
function renderUnifiedTimeline() {
  const container = document.getElementById("event-unified-timeline");
  if (!container || !currentEvent) return;

  const d = currentEvent.dates;
  const a = currentEvent.announcements;

  const steps = [
    { key: "inquiry_start", label: "查詢開放", time: d.inquiry_start, isToggle: false },
    { key: "reg_start", label: "報名起始", time: d.reg_start, isToggle: false },
    { key: "reg_end", label: "報名截止", time: d.reg_end, isToggle: false },
    { key: "ticket_is_ready", label: "准考證號碼開放查詢", time: a.ticket_is_ready.open_at, isToggle: true, isOpen: a.ticket_is_ready.is_open },
    { key: "prelim_date", label: "初選日期", time: d.prelim_date, isToggle: false },
    { key: "prelim_score_is_ready", label: "初試成績與結果開放查詢", time: a.prelim_score_is_ready.open_at, isToggle: true, isOpen: a.prelim_score_is_ready.is_open },
    { key: "secondary_date", label: "複選日期", time: d.secondary_date, isToggle: false },
    { key: "secondary_score_is_ready", label: "複試成績與結果開放查詢", time: a.secondary_score_is_ready.open_at, isToggle: true, isOpen: a.secondary_score_is_ready.is_open },
    { key: "inquiry_end", label: "查詢截止日", time: d.inquiry_end, isToggle: false },
  ];

  const now = new Date();
  // 找出目前實際時間所處的階段（最後一個已到達的節點）
  let currentStageIdx = -1;
  steps.forEach((s, i) => {
    if (s.time && new Date(s.time) <= now) currentStageIdx = i;
  });

  container.innerHTML = steps
    .map((step, idx) => {
      const isReached = idx <= currentStageIdx;
      const isCurrent = idx === currentStageIdx;
      const isLast = idx === steps.length - 1;

      const dotColor = isReached ? "#0f766e" : "#cbd5e1";

      // 箭頭位置：介於兩節點之間時放在正中間 (top: 100%)；早於第一節點放最上方；已過最後節點放最後節點旁
      let arrowHtml = "";
      if (currentStageIdx === -1 && idx === 0) {
        arrowHtml = `<div title="目前時間位置" style="position: absolute; left: 0; top: 0; transform: translateY(-50%); width: 16px; text-align: center; color: #0f766e; font-size: 11px; line-height: 1;">▶</div>`;
      } else if (isCurrent && !isLast) {
        arrowHtml = `<div title="目前時間位置" style="position: absolute; left: 0; top: 100%; transform: translateY(-50%); width: 16px; text-align: center; color: #0f766e; font-size: 11px; line-height: 1;">▶</div>`;
      } else if (isCurrent && isLast) {
        arrowHtml = `<div title="目前時間位置" style="position: absolute; left: 0; top: 50%; transform: translateY(-50%); width: 16px; text-align: center; color: #0f766e; font-size: 11px; line-height: 1;">▶</div>`;
      }

      // 垂直連接線：目前所處區段的上半段（到箭頭處）為青綠色、下半段為灰色
      let lineHtml = "";
      if (!isLast) {
        if (idx < currentStageIdx) {
          lineHtml = `<div style="position: absolute; left: 23px; top: 50%; height: 100%; width: 2px; background: #0f766e;"></div>`;
        } else if (isCurrent) {
          lineHtml = `
            <div style="position: absolute; left: 23px; top: 50%; height: 50%; width: 2px; background: #0f766e;"></div>
            <div style="position: absolute; left: 23px; top: 100%; height: 50%; width: 2px; background: #cbd5e1;"></div>
          `;
        } else {
          lineHtml = `<div style="position: absolute; left: 23px; top: 50%; height: 100%; width: 2px; background: #cbd5e1;"></div>`;
        }
      }

      let toggleHtml = "";
      if (step.isToggle) {
        let badgeText = "未開放查詢";
        let badgeClass = "badge-gray";
        if (step.isOpen) {
          if (step.time && new Date(step.time) > now) {
            badgeText = "已排定";
            badgeClass = "badge-amber";
          } else {
            badgeText = "可查詢";
            badgeClass = "badge-green";
          }
        }
        toggleHtml = `
          <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
            <label style="display: inline-flex; align-items: center; gap: 5px; cursor: pointer; font-size: 12.5px; color: #1e293b; font-weight: 500; white-space: nowrap;">
              <input
                type="checkbox"
                ${step.isOpen ? "checked" : ""}
                style="cursor: pointer; width: 14px; height: 14px; accent-color: #0f766e;"
                onchange="updateTimelineToggle('${step.key}', this.checked)"
              />
              <span>資料已就緒</span>
            </label>
            <span class="badge ${badgeClass}" style="font-size: 11px; white-space: nowrap;">${badgeText}</span>
          </div>
        `;
      }

      return `
        <div style="display: grid; grid-template-columns: 230px 210px 1fr; align-items: center; gap: 12px; height: 42px;">
          <!-- 欄 1：左箭頭 + 時間軸節點 + 名稱 -->
          <div style="position: relative; display: flex; align-items: center; height: 100%; padding-left: 40px; min-width: 640px;">
            ${arrowHtml}
            ${lineHtml}
            <div style="position: absolute; left: 18px; top: 50%; transform: translateY(-50%); width: 12px; height: 12px; border-radius: 50%; background: ${dotColor}; border: 2px solid #ffffff; box-shadow: 0 0 0 1.5px ${dotColor}; z-index: 1;"></div>
            <span style="font-size: 13px; font-weight: ${isCurrent ? "700" : "600"}; color: ${isReached ? "#0f766e" : "#334155"}; white-space: nowrap;">${step.label}</span>
          </div>

          <!-- 欄 2：日期時間輸入框（全欄齊頭靠左） -->
          <div>
            <input
              type="datetime-local"
              value="${step.time || ""}"
              onchange="updateTimelineTime('${step.key}', ${step.isToggle}, this.value)"
              style="width: 195px; height: 30px; padding: 2px 8px; font-size: 12.5px; border: 1px solid #cbd5e1; border-radius: 6px; color: #1e293b; background: #ffffff;"
            />
          </div>

          <!-- 欄 3：後台勾選開放與狀態註記 -->
          <div>${toggleHtml}</div>
        </div>
      `;
    })
    .join("");
}

// 更新時間軸任一節點的日期時間，送回後端並依伺服器回傳的最新資料重繪畫面
async function updateTimelineTime(key, isToggle, value) {
  if (!currentEvent) return;

  const res = await fetch(`/api/admin/update-event-schedule/${eventCode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, time: value }),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新 key 與 time_value 覆蓋並重新渲染 DOM
  if (data.key && data.time_value !== undefined) {
    if (isToggle) {
      currentEvent.announcements[data.key].open_at = data.time_value;
    } else {
      currentEvent.dates[data.key] = data.time_value;
    }
    renderUnifiedTimeline();
  }

  // 若更新失敗，跳出警告訊息
  if (!data.ok) {
    alert(data.error || "更新失敗");
  }
}

// 更新三個查詢項目的「資料已就緒」勾選狀態，送回後端並依伺服器回傳的最新資料重繪畫面
async function updateTimelineToggle(key, checked) {
  if (!currentEvent) return;

  const res = await fetch(`/api/admin/update-event-ready/${eventCode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, is_open: checked }),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新 key 與 is_open 覆蓋並重新渲染 DOM
  if (data.key && typeof data.is_open === "boolean") {
    currentEvent.announcements[data.key].is_open = data.is_open;
    renderUnifiedTimeline();
  }

  // 若更新失敗，跳出警告訊息
  if (!data.ok) {
    alert(data.error || "更新失敗");
  }
}

// 取得已配發與尚未配發准考證考生名單
async function loadEventApplicants() {
  if (!eventCode) return;

  const res = await fetch(`/api/admin/get-event-applicants/${eventCode}`);
  const data = await res.json();
  if (!data.ok) return;

  issuedApplicants = (data.issued || []).sort((a, b) => a.ticket_no.localeCompare(b.ticket_no));
  unissuedApplicants = data.unissued || [];

  const total = issuedApplicants.length + unissuedApplicants.length;
  document.getElementById("session-applicant-stats-text").textContent =
    `本場次報名總人數：${total} 人 ｜ 已配發准考證：${issuedApplicants.length} 人`;

  renderSessionApplicants();
  renderUnissuedApplicants();
}

// 取得資格判斷徽章 HTML
function eligibilityBadgeHtml(status) {
  if (status === "符合") return `<span class="badge badge-green">${status}</span>`;
  if (status === "待複核") return `<span class="badge badge-amber">${status}</span>`;
  return `<span class="badge badge-gray">${status}</span>`;
}

// 進入獨立編輯模式（prelim / secondary / note）
function enterIssuedEditMode(mode) {
  issuedEditMode = mode;
  renderIssuedEditButtons();
  renderSessionApplicants();

  const firstInput = document.querySelector("#session-issued-tbody input.inline-edit-input");
  if (firstInput) firstInput.focus();
}

// 取消編輯模式
function cancelIssuedEditMode() {
  issuedEditMode = null;
  renderIssuedEditButtons();
  renderSessionApplicants();
}

// 更新已配發准考證名單右上角的操作按鈕
function renderIssuedEditButtons() {
  const container = document.getElementById("issued-edit-actions");
  if (!container) return;

  if (!issuedEditMode) {
    container.innerHTML = `
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="enterIssuedEditMode('prelim')">輸入初試分數</button>
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="openResultQuotaModal('prelim')">設定初試錄取門檻</button>
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="enterIssuedEditMode('secondary')">輸入複試分數</button>
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="openResultQuotaModal('secondary')">設定複試錄取標準</button>
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="enterIssuedEditMode('note')">輸入備註</button>
      <button class="btn" style="font-size: 13px; padding: 6px 12px; background: #fef3c7; color: #b45309; border: 1px solid #fde68a;" onclick="exportSelectedResumes('issued')">匯出勾選考生履歷表</button>
    `;
    return;
  }

  const saveLabel =
    issuedEditMode === "prelim"
      ? "儲存初試分數"
      : issuedEditMode === "secondary"
      ? "儲存複試分數"
      : "儲存備註";

  container.innerHTML = `
    <button class="btn btn-success" style="font-size: 13px; padding: 6px 14px;" onclick="saveIssuedEditMode()">${saveLabel}</button>
    <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="cancelIssuedEditMode()">取消</button>
  `;
}

// 編輯模式下按 Enter 自動跳至目前顯示清單的下一位可編輯考生輸入框
function handleInlineEditKeydown(event, currentEl) {
  if (event.key !== "Enter") return;
  event.preventDefault();
  const inputs = Array.from(document.querySelectorAll("#session-issued-tbody input.inline-edit-input"));
  const currentIdx = inputs.indexOf(currentEl);
  if (currentIdx !== -1 && inputs[currentIdx + 1]) {
    inputs[currentIdx + 1].focus();
    inputs[currentIdx + 1].select();
  }
}

// 渲染已配發准考證考生名冊（支援科別、關鍵字篩選與三種獨立編輯模式）
function renderSessionApplicants() {
  const thead = document.getElementById("session-issued-thead");
  const tbody = document.getElementById("session-issued-tbody");
  const table = document.getElementById("session-issued-table");
  if (!thead || !tbody || !table) return;

  const selectedSubject = document.getElementById("session-subject-filter").value;
  const keyword = document.getElementById("session-applicant-search").value.trim().toLowerCase();

  const filtered = issuedApplicants
    .filter((a) => {
      const matchSubject = selectedSubject === "ALL" || a.subject_code === selectedSubject;
      const matchKeyword =
        !keyword ||
        a.name.toLowerCase().includes(keyword) ||
        a.id_number.toLowerCase().includes(keyword) ||
        a.ticket_no.toLowerCase().includes(keyword);
      return matchSubject && matchKeyword;
    })
    .sort((a, b) => a.ticket_no.localeCompare(b.ticket_no));

  if (issuedEditMode) {
    table.style.minWidth = "600px";
    const colTitle =
      issuedEditMode === "prelim"
        ? "初試分數"
        : issuedEditMode === "secondary"
        ? "複試分數"
        : "備註";

    thead.innerHTML = `
      <tr style="background: #f8fafc; border-bottom: 1px solid #e2e8f0; font-size: 13px; color: #475569;">
        <th style="padding: 10px 12px; text-align: left; width: 140px;">准考證號</th>
        <th style="padding: 10px 12px; text-align: left; width: 120px;">姓名</th>
        <th style="padding: 10px 12px; text-align: center; width: 120px;">報考科別</th>
        <th style="padding: 10px 12px; text-align: left;">${colTitle}（按 Enter 跳下一筆）</th>
      </tr>
    `;

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的考生資料</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map((a) => {
        const isSecondaryBlocked = issuedEditMode === "secondary" && a.prelim_result !== "錄取複試";
        const val =
          issuedEditMode === "prelim"
            ? a.prelim_score ?? ""
            : issuedEditMode === "secondary"
            ? a.secondary_score ?? ""
            : a.note ?? "";

        let inputHtml = "";
        if (isSecondaryBlocked) {
          inputHtml = `<span style="color: #94a3b8; font-size: 13px;">未通過初試（不可輸入）</span>`;
        } else if (issuedEditMode === "note") {
          inputHtml = `<input
                type="text"
                class="inline-edit-input"
                data-ticket="${a.ticket_no}"
                value="${val}"
                placeholder="輸入備註..."
                onkeydown="handleInlineEditKeydown(event, this)"
                style="width: 100%; max-width: 380px; height: 32px; padding: 0 8px; font-size: 13.5px;"
              />`;
        } else {
          inputHtml = `<input
                type="number"
                step="0.1"
                min="0"
                max="100"
                class="inline-edit-input"
                data-ticket="${a.ticket_no}"
                value="${val}"
                placeholder="輸入分數"
                onkeydown="handleInlineEditKeydown(event, this)"
                style="width: 120px; height: 32px; padding: 0 8px; font-size: 13.5px;"
              />`;
        }

        const rowCodeColor = isSecondaryBlocked ? "#94a3b8" : "#0f766e";
        const rowNameColor = isSecondaryBlocked ? "#94a3b8" : "#0f172a";

        return `
          <tr>
            <td style="height: 50px; padding: 0 12px; text-align: left; vertical-align: middle; font-family: monospace; font-weight: 700; color: ${rowCodeColor};">${a.ticket_no}</td>
            <td style="height: 50px; padding: 0 12px; text-align: left; vertical-align: middle; font-weight: 600; color: ${rowNameColor};">${a.name}</td>
            <td style="height: 50px; padding: 0 12px; text-align: center; vertical-align: middle;"><span class="badge" style="${isSecondaryBlocked ? "color: #94a3b8; background: transparent; border-color: transparent;" : ""}">${a.subject_name}</span></td>
            <td style="height: 50px; padding: 0 12px; text-align: left; vertical-align: middle;">${inputHtml}</td>
          </tr>
        `;
      })
      .join("");
    return;
  }

  // 一般檢視模式：完整欄位
  table.style.minWidth = "1290px";
  thead.innerHTML = `
    <tr style="background: #f8fafc; border-bottom: 1px solid #e2e8f0; font-size: 13px; color: #475569;">
      <th style="padding: 10px 8px; text-align: center; width: 46px;">
        <input type="checkbox" id="issued-header-checkbox" onchange="toggleSelectAllIssued(this.checked)" title="全選/取消全選" style="cursor: pointer; width: 16px; height: 16px;" />
      </th>
      <th style="padding: 10px 8px; text-align: left; width: 110px;">准考證號</th>
      <th style="padding: 10px 8px; text-align: left; width: 85px;">姓名</th>
      <th style="padding: 10px 8px; text-align: center; width: 110px;">身分證字號</th>
      <th style="padding: 10px 8px; text-align: center; width: 90px;">報考科別</th>
      <th style="padding: 10px 8px; text-align: center; width: 105px;">報考資格初步判斷</th>
      <th style="padding: 10px 8px; text-align: left; width: 155px;">利益衝突迴避申報</th>
      <th style="padding: 10px 8px; text-align: center; width: 85px;">查看履歷</th>
      <th style="padding: 10px 8px; text-align: left; width: 95px;">初試分數</th>
      <th style="padding: 10px 8px; text-align: left; width: 115px;">初試結果</th>
      <th style="padding: 10px 8px; text-align: left; width: 95px;">複試分數</th>
      <th style="padding: 10px 8px; text-align: left; width: 115px;">複試結果</th>
      <th style="padding: 10px 8px; text-align: left; min-width: 135px;">備註</th>
    </tr>
  `;

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="13" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的考生資料</td></tr>`;
    syncIssuedSelectionState();
    return;
  }

  tbody.innerHTML = filtered
    .map(
      (a) => `
        <tr>
          <td style="padding: 12px 8px; text-align: center;">
            <input type="checkbox" class="issued-checkbox" value="${a.ticket_no}" ${selectedIssuedTickets.has(a.ticket_no) ? "checked" : ""} onchange="syncIssuedSelectionState()" style="cursor: pointer; width: 16px; height: 16px;" />
          </td>
          <td style="padding: 12px 8px; text-align: left; font-family: monospace; font-weight: 700; color: #0f766e;">${a.ticket_no}</td>
          <td style="padding: 12px 8px; text-align: left; font-weight: 600; color: #0f172a;">${a.name}</td>
          <td style="padding: 12px 8px; text-align: center; font-family: monospace;">${a.id_number}</td>
          <td style="padding: 12px 8px; text-align: center;"><span class="badge">${a.subject_name}</span></td>
          <td style="padding: 12px 8px; text-align: center;">${eligibilityBadgeHtml(a.eligibility_status)}</td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: ${a.conflict_declaration === "無" ? "#64748b" : "#b45309"};">${a.conflict_declaration}</td>
          <td style="padding: 12px 8px; text-align: center;"><button class="btn btn-outline" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="window.location.href='/${eventCode}/locked_profile/${a.user_id}'">查看履歷</button></td>
          <td style="padding: 12px 8px; text-align: left;">${a.prelim_score !== null && a.prelim_score !== undefined ? a.prelim_score : "-"}</td>
          <td style="padding: 12px 8px; text-align: left;">${a.prelim_result || "-"}</td>
          <td style="padding: 12px 8px; text-align: left;">${a.secondary_score !== null && a.secondary_score !== undefined ? a.secondary_score : "-"}</td>
          <td style="padding: 12px 8px; text-align: left;">${a.secondary_result || "-"}</td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: #475569;">${a.note || "-"}</td>
        </tr>
      `
    )
    .join("");

  syncIssuedSelectionState();
}

// 同步已配發名單的左上角全選框狀態與「已勾選 N 人」計數（僅計算目前畫面顯示中且勾選者）
function syncIssuedSelectionState() {
  const checkboxes = Array.from(document.querySelectorAll("#session-issued-tbody input.issued-checkbox"));
  checkboxes.forEach((cb) => {
    if (cb.checked) selectedIssuedTickets.add(cb.value);
    else selectedIssuedTickets.delete(cb.value);
  });
  const checkedCount = checkboxes.filter((cb) => cb.checked).length;

  const headerCheckbox = document.getElementById("issued-header-checkbox");
  if (headerCheckbox) {
    headerCheckbox.checked = checkboxes.length > 0 && checkedCount === checkboxes.length;
  }

  const badge = document.getElementById("issued-selected-count-badge");
  if (badge) {
    badge.textContent = `已勾選 ${checkedCount} 人`;
  }
}

// 左上角全選框：切換已配發名單的全選狀態
function toggleSelectAllIssued(forceChecked) {
  const checkboxes = Array.from(document.querySelectorAll("#session-issued-tbody input.issued-checkbox"));
  if (checkboxes.length === 0) {
    syncIssuedSelectionState();
    return;
  }

  const shouldCheck =
    typeof forceChecked === "boolean"
      ? forceChecked
      : !checkboxes.every((cb) => cb.checked);

  checkboxes.forEach((cb) => {
    cb.checked = shouldCheck;
  });
  syncIssuedSelectionState();
}

// 儲存目前編輯模式的輸入資料至伺服器；若為初試或複試分數，儲存後彈出各科錄取人數設定視窗
async function saveIssuedEditMode() {
  const inputs = Array.from(document.querySelectorAll("#session-issued-tbody input.inline-edit-input"));

  if (issuedEditMode === "note") {
    inputs.forEach((el) => {
      const note = el.value.trim();
      const target = issuedApplicants.find((a) => a.ticket_no === el.dataset.ticket);
      if (target) target.note = note;
    });

    // 建立整份已配發准考證名單的「准考證號: 備註」鍵值對字典
    const noteMap = {};
    issuedApplicants.forEach((a) => {
      noteMap[a.ticket_no] = a.note || "";
    });

    const res = await fetch(`/api/admin/update-event-notes/${eventCode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(noteMap),
    });
    const data = await res.json();

    // 無論成功或失敗，皆依後端回傳的最新備註覆蓋並重新渲染
    if (data.notes && typeof data.notes === "object") {
      issuedApplicants.forEach((a) => {
        if (Object.prototype.hasOwnProperty.call(data.notes, a.ticket_no)) {
          a.note = data.notes[a.ticket_no];
        }
      });
      renderSessionApplicants();
    }

    if (!data.ok) {
      alert(data.error || "儲存備註失敗");
      return;
    }
    cancelIssuedEditMode();
    return;
  }

  const mode = issuedEditMode; // "prelim" | "secondary"
  const hadPrelimResults = issuedApplicants.some((a) => Boolean((a.prelim_result || "").trim()));
  const hadSecondaryResults = issuedApplicants.some((a) => Boolean((a.secondary_result || "").trim()));
  const hadExistingResults = mode === "prelim" ? hadPrelimResults : hadSecondaryResults;

  // 先檢查是否有分數異動（尚未改動原資料，確保取消確認時不會異動名單）
  const pendingScores = [];
  let hasScoreChanged = false;
  inputs.forEach((el) => {
    const score = el.value === "" ? null : Number(el.value);
    const target = issuedApplicants.find((a) => a.ticket_no === el.dataset.ticket);
    if (target) {
      const prevScore = mode === "prelim" ? target.prelim_score : target.secondary_score;
      const normalizedPrev = prevScore === "" || prevScore === undefined ? null : prevScore;
      if (normalizedPrev !== score) {
        hasScoreChanged = true;
      }
      pendingScores.push({ target, score });
    }
  });

  // 若修改分數會導致刪除既有初試結果或複試結果，送出前先跳出確認提示
  if (hasScoreChanged) {
    if (mode === "prelim" && (hadPrelimResults || hadSecondaryResults)) {
      const clearedItems = [];
      if (hadPrelimResults) clearedItems.push("「初試結果」");
      if (hadSecondaryResults) clearedItems.push("「複試結果」");
      const confirmed = window.confirm(
        `修改初試成績將會刪除目前所有的${clearedItems.join("與")}，後續須重新設定錄取門檻。\n\n確認要儲存修改嗎？`
      );
      if (!confirmed) return;
    } else if (mode === "secondary" && hadSecondaryResults) {
      const confirmed = window.confirm(
        `修改複試成績將會刪除目前所有的「複試結果」，後續須重新設定複試錄取標準。\n\n確認要儲存修改嗎？`
      );
      if (!confirmed) return;
    }
  }

  pendingScores.forEach(({ target, score }) => {
    if (mode === "prelim") target.prelim_score = score;
    else target.secondary_score = score;
  });

  // 建立整份已配發准考證名單的「准考證號: 分數」鍵值對字典（未通過初試者複試分數固定為 null）
  const scoreMap = {};
  issuedApplicants.forEach((a) => {
    if (mode === "secondary" && a.prelim_result !== "錄取複試") {
      a.secondary_score = null;
    }
    scoreMap[a.ticket_no] = mode === "prelim" ? a.prelim_score : a.secondary_score;
  });

  const apiUrl =
    mode === "prelim"
      ? `/api/admin/update-prelim-scores/${eventCode}`
      : `/api/admin/update-secondary-scores/${eventCode}`;

  const res = await fetch(apiUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(scoreMap),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新分數與連動結果覆蓋並重新渲染
  if (mode === "prelim") {
    issuedApplicants.forEach((a) => {
      if (data.prelim_scores && Object.prototype.hasOwnProperty.call(data.prelim_scores, a.ticket_no)) {
        a.prelim_score = data.prelim_scores[a.ticket_no];
      }
      if (data.prelim_results && Object.prototype.hasOwnProperty.call(data.prelim_results, a.ticket_no)) {
        a.prelim_result = data.prelim_results[a.ticket_no];
      }
      if (data.secondary_results && Object.prototype.hasOwnProperty.call(data.secondary_results, a.ticket_no)) {
        a.secondary_result = data.secondary_results[a.ticket_no];
      }
    });
    renderSessionApplicants();
  } else {
    issuedApplicants.forEach((a) => {
      if (data.secondary_scores && Object.prototype.hasOwnProperty.call(data.secondary_scores, a.ticket_no)) {
        a.secondary_score = data.secondary_scores[a.ticket_no];
      }
      if (data.secondary_results && Object.prototype.hasOwnProperty.call(data.secondary_results, a.ticket_no)) {
        a.secondary_result = data.secondary_results[a.ticket_no];
      }
    });
    renderSessionApplicants();
  }

  if (!data.ok) {
    alert(data.error || "儲存分數失敗");
    return;
  }

  // 退出編輯模式並重新渲染表格，錄取門檻／標準改由對應按鈕獨立設定
  cancelIssuedEditMode();

  // 若在已有結果的情況下修改了分數，提醒管理員重新輸入門檻／錄取名單
  if (hasScoreChanged && hadExistingResults) {
    if (mode === "prelim") {
      alert("初試成績已修改，請重新輸入初試通過門檻。");
    } else {
      alert("複試成績已修改，請重新輸入錄取名單。");
    }
  }
}

// 開啟各科錄取門檻／標準設定彈窗（初試：進入複試前 N 名；複試：正取與備取人數）
function openResultQuotaModal(mode) {
  if (!currentEvent) return;
  activeQuotaModalType = mode;

  const modal = document.getElementById("result-quota-modal");
  const titleEl = document.getElementById("result-quota-title");
  const subtitleEl = document.getElementById("result-quota-subtitle");
  const bodyEl = document.getElementById("result-quota-body");

  if (mode === "prelim") {
    titleEl.textContent = "設定各科初試錄取門檻";
    subtitleEl.textContent = "請輸入各科錄取進入複試的前 N 名人數（預設為各科名額的 8 倍），或點選「全員逕行複試」讓該科全數進入複試。";
    bodyEl.innerHTML = currentEvent.subjects
      .map(
        (s) => `
          <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; padding: 8px 12px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
            <span style="font-weight: 600; color: #0f172a; font-size: 14px;">${s.name}（${s.code}）</span>
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <div style="display: flex; align-items: center; gap: 6px; font-size: 13px; color: #475569;">
                <span>錄取前</span>
                <input type="number" min="0" value="${s.quota * 8}" data-subject="${s.code}" class="quota-prelim-input" style="width: 72px; height: 32px; padding: 0 8px; text-align: center;" required />
                <span>名進入複試</span>
              </div>
              <button
                type="button"
                class="btn btn-outline quota-direct-btn"
                data-subject="${s.code}"
                data-direct="false"
                onclick="togglePrelimDirectPass(this)"
                style="font-size: 12px; padding: 5px 10px; white-space: nowrap;"
              >
                全員逕行複試
              </button>
            </div>
          </div>
        `
      )
      .join("");
  } else {
    titleEl.textContent = "設定各科複試錄取標準";
    subtitleEl.textContent = "請輸入各科正取與備取人數（預設備取人數與正取相同；若正取為 0，備取必須為 0）。";
    bodyEl.innerHTML = currentEvent.subjects
      .map((s) => {
        const defaultAdmitted = Number(s.quota) || 0;
        const isZero = defaultAdmitted === 0;
        return `
          <div style="display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 14px; padding: 10px 14px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
            <span style="font-weight: 600; color: #0f172a; font-size: 14px; line-height: 1;">${s.name}（${s.code}）</span>
            <div style="display: inline-flex; align-items: center; gap: 5px; font-size: 13px; color: #475569; margin: 0; padding: 0;">
              <span>正取</span>
              <input
                type="number"
                min="0"
                value="${defaultAdmitted}"
                data-subject="${s.code}"
                class="quota-admitted-input"
                oninput="syncSecondaryQuotaInputs('${s.code}')"
                onchange="syncSecondaryQuotaInputs('${s.code}')"
                style="width: 60px; height: 32px; padding: 0 6px; text-align: center;"
                required
              />
              <span>名</span>
            </div>
            <div style="display: inline-flex; align-items: center; gap: 5px; font-size: 13px; color: #475569; margin: 0; padding: 0;">
              <span>備取</span>
              <input
                type="number"
                min="0"
                value="${defaultAdmitted}"
                data-subject="${s.code}"
                class="quota-waitlist-input"
                ${isZero ? 'disabled title="正取人數為 0 時，備取人數必須為 0"' : ""}
                style="width: 60px; height: 32px; padding: 0 6px; text-align: center;${isZero ? " background: #f1f5f9;" : ""}"
                required
              />
              <span>名</span>
            </div>
          </div>
        `;
      })
      .join("");
  }

  modal.style.display = "flex";
}

// 當複試正取人數設為 0 時，自動將該科備取人數歸 0 並鎖定不可修改
function syncSecondaryQuotaInputs(subjectCode) {
  const admittedEl = document.querySelector(`.quota-admitted-input[data-subject="${subjectCode}"]`);
  const waitEl = document.querySelector(`.quota-waitlist-input[data-subject="${subjectCode}"]`);
  if (!admittedEl || !waitEl) return;

  const admittedVal = admittedEl.value === "" ? null : Number(admittedEl.value);
  if (admittedVal === 0) {
    waitEl.value = "0";
    waitEl.disabled = true;
    waitEl.style.background = "#f1f5f9";
    waitEl.title = "正取人數為 0 時，備取人數必須為 0";
  } else {
    waitEl.disabled = false;
    waitEl.style.background = "";
    waitEl.removeAttribute("title");
  }
}

// 切換單一科別的「全員逕行複試」狀態
function togglePrelimDirectPass(btn) {
  const isDirect = btn.dataset.direct === "true";
  const nextDirect = !isDirect;
  btn.dataset.direct = String(nextDirect);

  const code = btn.dataset.subject;
  const input = document.querySelector(`.quota-prelim-input[data-subject="${code}"]`);
  if (input) {
    input.disabled = nextDirect;
    input.required = !nextDirect;
  }

  if (nextDirect) {
    btn.style.background = "#0f766e";
    btn.style.color = "#ffffff";
    btn.style.borderColor = "#0f766e";
    btn.textContent = "✓ 全員逕行複試";
  } else {
    btn.style.background = "";
    btn.style.color = "";
    btn.style.borderColor = "";
    btn.textContent = "全員逕行複試";
  }
}

// 關閉錄取門檻／標準設定彈窗
function closeResultQuotaModal() {
  const modal = document.getElementById("result-quota-modal");
  if (modal) modal.style.display = "none";
  activeQuotaModalType = null;
}

// 依各科錄取名額於前端判定初試／複試結果，並將「准考證號: 結果」鍵值對字典送回後端
async function submitResultQuotas(event) {
  event.preventDefault();

  if (activeQuotaModalType === "prelim") {
    const cutoffs = {};
    document.querySelectorAll(".quota-prelim-input").forEach((el) => {
      cutoffs[el.dataset.subject] = Number(el.value);
    });

    const directSubjects = new Set();
    document.querySelectorAll(".quota-direct-btn").forEach((btn) => {
      if (btn.dataset.direct === "true") {
        directSubjects.add(btn.dataset.subject);
      }
    });

    // 依各科初試分數由高到低排序，檢查錄取門檻是否出現同分並計算預計結果（未確認前不改動原資料）
    const bySubject = {};
    issuedApplicants.forEach((a) => {
      if (!bySubject[a.subject_code]) bySubject[a.subject_code] = [];
      bySubject[a.subject_code].push(a);
    });

    const proposedResults = {};
    const tieWarnings = [];

    Object.entries(bySubject).forEach(([subjectCode, list]) => {
      // 若該科啟用「全員逕行複試」，不論是否有初試分數或分數高低，一律進入複試
      if (directSubjects.has(subjectCode)) {
        list.forEach((a) => {
          proposedResults[a.ticket_no] = "錄取複試";
        });
        return;
      }

      const limit = cutoffs[subjectCode] ?? 0;
      const subjectName = list[0]?.subject_name || subjectCode;
      const scored = list
        .filter((a) => a.prelim_score !== null && a.prelim_score !== undefined)
        .sort((a, b) => b.prelim_score - a.prelim_score);

      let cutoffScore = null;
      if (limit > 0 && scored.length > limit && scored[limit].prelim_score === scored[limit - 1].prelim_score) {
        cutoffScore = scored[limit - 1].prelim_score;
        const admittedCount = scored.filter((a) => a.prelim_score >= cutoffScore).length;
        tieWarnings.push(
          `・${subjectName}：第 ${limit} 名門檻分數 ${cutoffScore} 分出現同分，同分增額後共 ${admittedCount} 名進入複試（原定 ${limit} 名）`
        );
      }

      scored.forEach((a, idx) => {
        if (limit <= 0) {
          proposedResults[a.ticket_no] = "未錄取";
        } else if (cutoffScore !== null) {
          proposedResults[a.ticket_no] = a.prelim_score >= cutoffScore ? "錄取複試" : "未錄取";
        } else {
          proposedResults[a.ticket_no] = idx < limit ? "錄取複試" : "未錄取";
        }
      });

      list
        .filter((a) => a.prelim_score === null || a.prelim_score === undefined)
        .forEach((a) => {
          proposedResults[a.ticket_no] = "";
        });
    });

    // 若任一科別在錄取門檻處出現同分，跳出提示確認；取消則停留在錄取人數設定彈窗
    if (tieWarnings.length > 0) {
      const confirmed = window.confirm(
        `以下科別於初試錄取門檻出現同分：\n\n${tieWarnings.join("\n")}\n\n確認送出將以「同分增額」方式一併通過進入複試；點擊「取消」可返回調整錄取人數。\n\n確認送出嗎？`
      );
      if (!confirmed) return;
    }

    // 檢查是否有「已有複試成績」的考生因新門檻變成未進入複試，若有則先跳出提示確認是否刪除其複試成績
    const affectedSecondaryApplicants = issuedApplicants.filter((a) => {
      const hasSecondaryScore =
        a.secondary_score !== null && a.secondary_score !== undefined && a.secondary_score !== "";
      const willPassPrelim = (proposedResults[a.ticket_no] ?? "") === "錄取複試";
      return hasSecondaryScore && !willPassPrelim;
    });

    const hadSecondaryResults = issuedApplicants.some((a) => Boolean((a.secondary_result || "").trim()));
    if (affectedSecondaryApplicants.length > 0) {
      const affectedLines = affectedSecondaryApplicants.map(
        (a) => `${a.ticket_no} ${a.subject_name} ${a.name}`
      );
      const secondaryResultNote = hadSecondaryResults ? "，並連動刪除目前所有的「複試結果」" : "";
      const confirmDeleteSecondary = window.confirm(
        `修改初試通過門檻後，以下考生將變成未進入複試，將刪除以下考生的複試成績${secondaryResultNote}：\n\n${affectedLines.join("\n")}\n\n確認送出嗎？`
      );
      if (!confirmDeleteSecondary) return;
    }

    issuedApplicants.forEach((a) => {
      a.prelim_result = proposedResults[a.ticket_no] ?? "";
    });

    const resultMap = {};
    issuedApplicants.forEach((a) => {
      resultMap[a.ticket_no] = a.prelim_result || "";
    });

    const res = await fetch(`/api/admin/update-prelim-results/${eventCode}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(resultMap),
    });
    const data = await res.json();

    // 無論成功或失敗，皆依後端回傳的最新初試結果覆蓋並重新渲染
    if (data.prelim_results && typeof data.prelim_results === "object") {
      issuedApplicants.forEach((a) => {
        if (Object.prototype.hasOwnProperty.call(data.prelim_results, a.ticket_no)) {
          a.prelim_result = data.prelim_results[a.ticket_no];
        }
      });
      renderSessionApplicants();
    }

    if (!data.ok) {
      alert(data.error || "更新初試結果失敗");
      return;
    }

    // 若有考生因未進入複試而須刪除複試成績，同步清空其複試分數並送回後端更新
    if (affectedSecondaryApplicants.length > 0) {
      const secondaryScoreMap = {};
      issuedApplicants.forEach((a) => {
        if (a.prelim_result !== "錄取複試") {
          a.secondary_score = null;
          a.secondary_result = "";
        }
        secondaryScoreMap[a.ticket_no] = a.secondary_score;
      });

      const secRes = await fetch(`/api/admin/update-secondary-scores/${eventCode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(secondaryScoreMap),
      });
      const secData = await secRes.json();

      if (secData.secondary_scores && typeof secData.secondary_scores === "object") {
        issuedApplicants.forEach((a) => {
          if (Object.prototype.hasOwnProperty.call(secData.secondary_scores, a.ticket_no)) {
            a.secondary_score = secData.secondary_scores[a.ticket_no];
          }
          if (secData.secondary_results && Object.prototype.hasOwnProperty.call(secData.secondary_results, a.ticket_no)) {
            a.secondary_result = secData.secondary_results[a.ticket_no];
          }
        });
      }

      if (!secData.ok) {
        alert(secData.error || "清除未進入複試考生的複試成績失敗");
        renderSessionApplicants();
        return;
      }
    }

    // 彙整並提示各科的最低通過分數
    const prelimSummaryLines = (currentEvent?.subjects || []).map((s) => {
      const subjList = issuedApplicants.filter((a) => a.subject_code === s.code);
      const passed = subjList.filter((a) => a.prelim_result === "錄取複試");
      if (directSubjects.has(s.code)) {
        return `・${s.name}：全員逕行複試（共 ${passed.length} 人進入複試）`;
      }
      const passedScores = passed
        .map((a) => a.prelim_score)
        .filter((v) => v !== null && v !== undefined && !Number.isNaN(Number(v)))
        .map(Number);
      if (passedScores.length === 0) {
        return `・${s.name}：無通過人數`;
      }
      const minScore = Math.min(...passedScores);
      return `・${s.name}：${minScore} 分（共 ${passed.length} 人進入複試）`;
    });

    renderSessionApplicants();
    closeResultQuotaModal();
    alert(`初試結果已更新！\n\n各科最低通過分數：\n${prelimSummaryLines.join("\n")}`);
    return;
  } else if (activeQuotaModalType === "secondary") {
    const quotas = {};
    let invalidZeroRuleSubject = null;
    document.querySelectorAll(".quota-admitted-input").forEach((el) => {
      const code = el.dataset.subject;
      const waitEl = document.querySelector(`.quota-waitlist-input[data-subject="${code}"]`);
      const admitted = Number(el.value);
      const waitlist = waitEl ? Number(waitEl.value) : 0;
      if (admitted === 0 && waitlist !== 0 && !invalidZeroRuleSubject) {
        const subjectMeta = (currentEvent?.subjects || []).find((s) => s.code === code);
        invalidZeroRuleSubject = subjectMeta ? subjectMeta.name : code;
      }
      quotas[code] = {
        admitted,
        waitlist: admitted === 0 ? 0 : waitlist,
      };
    });

    if (invalidZeroRuleSubject) {
      alert(`「${invalidZeroRuleSubject}」的正取人數為 0，備取人數也必須為 0。`);
      return;
    }

    // 依各科整理通過初試且有複試分數的考生，並偵測是否出現影響正取／備取名次的同分
    const bySubject = {};
    issuedApplicants.forEach((a) => {
      if (!bySubject[a.subject_code]) bySubject[a.subject_code] = [];
      bySubject[a.subject_code].push(a);
    });

    const scoredBySubject = {};
    const tieSubjects = [];
    const subjectOrder = (currentEvent?.subjects || []).map((s) => s.code);
    Object.keys(bySubject).forEach((code) => {
      if (!subjectOrder.includes(code)) subjectOrder.push(code);
    });

    subjectOrder.forEach((subjectCode) => {
      const list = bySubject[subjectCode] || [];
      const { admitted = 0, waitlist = 0 } = quotas[subjectCode] || {};
      const totalSlots = admitted + waitlist;
      const scored = list
        .filter((a) => a.prelim_result === "錄取複試" && a.secondary_score !== null && a.secondary_score !== undefined)
        .sort((a, b) => b.secondary_score - a.secondary_score);
      scoredBySubject[subjectCode] = scored;

      // 找出同分區段；只要該同分組別起始位置落在正取+備取名額內，就需要人工排序
      const groups = [];
      let i = 0;
      while (i < scored.length) {
        let j = i + 1;
        while (j < scored.length && scored[j].secondary_score === scored[i].secondary_score) {
          j++;
        }
        if (j - i > 1 && i < totalSlots) {
          groups.push({
            score: scored[i].secondary_score,
            startIdx: i,
            count: j - i,
          });
        }
        i = j;
      }

      if (groups.length > 0) {
        const subjectMeta = (currentEvent?.subjects || []).find((s) => s.code === subjectCode);
        tieSubjects.push({
          subjectCode,
          subjectName: subjectMeta?.name || list[0]?.subject_name || subjectCode,
          admitted,
          waitlist,
          groups,
        });
      }
    });

    // 若有任一科別出現同分，隱藏人數設定彈窗並開啟網頁內同分人工排序視窗
    if (tieSubjects.length > 0) {
      const quotaModal = document.getElementById("result-quota-modal");
      if (quotaModal) quotaModal.style.display = "none";
      secondaryTieState = {
        quotas,
        scoredBySubject,
        tieSubjects,
        currentIdx: 0,
        dragInfo: null,
      };
      openSecondaryTieModal();
      return;
    }

    await finalizeSecondaryResults(quotas, scoredBySubject);
    return;
  }

  renderSessionApplicants();
  closeResultQuotaModal();
}

// 依名次索引計算複試結果文字
function getSecondaryRankLabel(idx, admitted, waitlist) {
  if (idx < admitted) return `正取${idx + 1}`;
  if (idx < admitted + waitlist) return `備取${idx - admitted + 1}`;
  return "未錄取";
}

// 依複試結果文字回傳徽章樣式
function getSecondaryRankBadgeClass(label) {
  if (label.startsWith("正取")) return "badge-green";
  if (label.startsWith("備取")) return "badge-amber";
  return "badge-gray";
}

// 動態建立網頁內的複試同分人工排序彈窗（不需更動 HTML 模板）
function ensureSecondaryTieModal() {
  let modal = document.getElementById("secondary-tie-modal");
  if (modal) return modal;

  modal = document.createElement("div");
  modal.id = "secondary-tie-modal";
  modal.className = "modal-backdrop";
  modal.innerHTML = `
    <div class="modal-content" style="max-width: 620px; width: 100%; padding: 24px;">
      <div class="modal-header" style="padding: 0 0 14px 0;">
        <div>
          <div style="display: flex; align-items: center; gap: 10px;">
            <h3 id="secondary-tie-title" style="margin: 0; font-size: 18px; color: #0f172a;">複試同分人工排序</h3>
            <span id="secondary-tie-progress" class="badge badge-blue" style="font-size: 12px;"></span>
          </div>
          <p id="secondary-tie-subtitle" style="font-size: 12.5px; color: #64748b; margin: 4px 0 0 0;">
            以下考生於複試成績同分，請拖曳或使用「上移／下移」按鈕決定錄取優先順序。
          </p>
        </div>
        <button type="button" class="modal-close-btn" onclick="cancelSecondaryTieModal()">&times;</button>
      </div>

      <div id="secondary-tie-body" style="display: flex; flex-direction: column; gap: 16px; margin-top: 16px; max-height: 55vh; overflow-y: auto; padding-right: 4px;"></div>

      <div style="margin-top: 20px; padding-top: 14px; border-top: 1px solid #e2e8f0; display: flex; justify-content: space-between; align-items: center; gap: 10px;">
        <button type="button" class="btn btn-outline" onclick="cancelSecondaryTieModal()">返回設定人數</button>
        <div style="display: flex; gap: 8px;">
          <button type="button" id="secondary-tie-prev-btn" class="btn btn-outline" style="display: none;" onclick="prevSecondaryTieSubject()">上一科</button>
          <button type="button" id="secondary-tie-next-btn" class="btn btn-primary" style="padding: 8px 18px;" onclick="handleSecondaryTieNextOrSubmit()">確認送出</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  return modal;
}

// 開啟複試同分人工排序視窗
function openSecondaryTieModal() {
  if (!secondaryTieState) return;
  const modal = ensureSecondaryTieModal();
  renderSecondaryTieModal();
  modal.style.display = "flex";
}

// 渲染目前科別的同分考生排序介面
function renderSecondaryTieModal() {
  if (!secondaryTieState) return;
  const { tieSubjects, currentIdx, scoredBySubject } = secondaryTieState;
  const item = tieSubjects[currentIdx];
  if (!item) return;

  const titleEl = document.getElementById("secondary-tie-title");
  const progressEl = document.getElementById("secondary-tie-progress");
  const bodyEl = document.getElementById("secondary-tie-body");
  const prevBtn = document.getElementById("secondary-tie-prev-btn");
  const nextBtn = document.getElementById("secondary-tie-next-btn");

  titleEl.textContent = `複試同分人工排序 — ${item.subjectName}（${item.subjectCode}）`;
  if (tieSubjects.length > 1) {
    progressEl.textContent = `第 ${currentIdx + 1} / ${tieSubjects.length} 科`;
    progressEl.style.display = "inline-block";
  } else {
    progressEl.style.display = "none";
  }

  prevBtn.style.display = currentIdx > 0 ? "inline-flex" : "none";
  const isLastSubject = currentIdx === tieSubjects.length - 1;
  nextBtn.textContent = isLastSubject ? "確認送出" : "確認下一科";

  const scored = scoredBySubject[item.subjectCode] || [];
  bodyEl.innerHTML = item.groups
    .map((group, groupIdx) => {
      const members = scored.slice(group.startIdx, group.startIdx + group.count);
      const firstRank = getSecondaryRankLabel(group.startIdx, item.admitted, item.waitlist);
      const lastRank = getSecondaryRankLabel(group.startIdx + group.count - 1, item.admitted, item.waitlist);
      const rangeText = firstRank === lastRank ? firstRank : `${firstRank} ～ ${lastRank}`;

      const rowsHtml = members
        .map((a, i) => {
          const globalIdx = group.startIdx + i;
          const rankLabel = getSecondaryRankLabel(globalIdx, item.admitted, item.waitlist);
          const rankBadgeClass = getSecondaryRankBadgeClass(rankLabel);
          const prelimText = a.prelim_score !== null && a.prelim_score !== undefined ? `${a.prelim_score} 分` : "-";

          return `
            <div
              draggable="true"
              ondragstart="onSecondaryTieDragStart(${groupIdx}, ${i})"
              ondragover="onSecondaryTieDragOver(event)"
              ondrop="onSecondaryTieDrop(event, ${groupIdx}, ${i})"
              style="display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 12px; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; cursor: grab;"
            >
              <div style="display: flex; align-items: center; gap: 10px; min-width: 0;">
                <span title="拖曳調整順序" style="color: #94a3b8; font-size: 14px; user-select: none;">⋮⋮</span>
                <span class="badge ${rankBadgeClass}" style="min-width: 56px; text-align: center; font-size: 12px;">${rankLabel}</span>
                <div style="display: flex; flex-direction: column; gap: 2px;">
                  <div style="font-weight: 700; color: #0f172a; font-size: 14px;">
                    ${a.name}
                    <span style="font-family: monospace; font-weight: 500; color: #64748b; font-size: 12.5px; margin-left: 6px;">${a.ticket_no}</span>
                  </div>
                  <div style="font-size: 12px; color: #64748b;">
                    複試：<strong style="color: #0f766e;">${a.secondary_score} 分</strong> ｜ 初試參考：${prelimText}
                  </div>
                </div>
              </div>
              <div style="display: flex; align-items: center; gap: 4px; flex-shrink: 0;">
                <button
                  type="button"
                  class="btn btn-outline"
                  style="padding: 4px 8px; font-size: 12px;"
                  ${i === 0 ? "disabled" : ""}
                  onclick="moveSecondaryTieItem(${groupIdx}, ${i}, -1)"
                  title="上移"
                >↑</button>
                <button
                  type="button"
                  class="btn btn-outline"
                  style="padding: 4px 8px; font-size: 12px;"
                  ${i === members.length - 1 ? "disabled" : ""}
                  onclick="moveSecondaryTieItem(${groupIdx}, ${i}, 1)"
                  title="下移"
                >↓</button>
              </div>
            </div>
          `;
        })
        .join("");

      return `
        <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px;">
          <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;">
            <span style="font-size: 13.5px; font-weight: 700; color: #0f172a;">同分分數：${group.score} 分（共 ${group.count} 人）</span>
            <span style="font-size: 12px; color: #475569;">影響名次：<strong>${rangeText}</strong></span>
          </div>
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${rowsHtml}
          </div>
        </div>
      `;
    })
    .join("");
}

// 上移／下移同分組別內的考生順序
function moveSecondaryTieItem(groupIdx, itemIdx, delta) {
  if (!secondaryTieState) return;
  const item = secondaryTieState.tieSubjects[secondaryTieState.currentIdx];
  const group = item?.groups[groupIdx];
  if (!group) return;

  const targetIdx = itemIdx + delta;
  if (targetIdx < 0 || targetIdx >= group.count) return;

  const scored = secondaryTieState.scoredBySubject[item.subjectCode];
  const fromGlobal = group.startIdx + itemIdx;
  const toGlobal = group.startIdx + targetIdx;
  const temp = scored[fromGlobal];
  scored[fromGlobal] = scored[toGlobal];
  scored[toGlobal] = temp;

  renderSecondaryTieModal();
}

// 拖曳排序：開始拖曳
function onSecondaryTieDragStart(groupIdx, itemIdx) {
  if (!secondaryTieState) return;
  secondaryTieState.dragInfo = { groupIdx, itemIdx };
}

// 拖曳排序：允許放置
function onSecondaryTieDragOver(event) {
  event.preventDefault();
}

// 拖曳排序：放下並重新排列該同分組別
function onSecondaryTieDrop(event, groupIdx, targetItemIdx) {
  event.preventDefault();
  if (!secondaryTieState || !secondaryTieState.dragInfo) return;
  const { groupIdx: fromGroupIdx, itemIdx: fromItemIdx } = secondaryTieState.dragInfo;
  secondaryTieState.dragInfo = null;

  if (fromGroupIdx !== groupIdx || fromItemIdx === targetItemIdx) return;
  const item = secondaryTieState.tieSubjects[secondaryTieState.currentIdx];
  const group = item?.groups[groupIdx];
  if (!group) return;

  const scored = secondaryTieState.scoredBySubject[item.subjectCode];
  const [moved] = scored.splice(group.startIdx + fromItemIdx, 1);
  scored.splice(group.startIdx + targetItemIdx, 0, moved);

  renderSecondaryTieModal();
}

// 返回上一科同分排序
function prevSecondaryTieSubject() {
  if (!secondaryTieState || secondaryTieState.currentIdx <= 0) return;
  secondaryTieState.currentIdx -= 1;
  renderSecondaryTieModal();
}

// 取消同分排序並回到複試錄取人數設定彈窗
function cancelSecondaryTieModal() {
  const tieModal = document.getElementById("secondary-tie-modal");
  if (tieModal) tieModal.style.display = "none";
  secondaryTieState = null;

  const quotaModal = document.getElementById("result-quota-modal");
  if (quotaModal) quotaModal.style.display = "flex";
}

// 點擊「確認下一科」或「確認送出」
async function handleSecondaryTieNextOrSubmit() {
  if (!secondaryTieState) return;
  const isLastSubject = secondaryTieState.currentIdx === secondaryTieState.tieSubjects.length - 1;
  if (!isLastSubject) {
    secondaryTieState.currentIdx += 1;
    renderSecondaryTieModal();
    return;
  }

  const { quotas, scoredBySubject } = secondaryTieState;
  await finalizeSecondaryResults(quotas, scoredBySubject);
}

// 依最終排序（含人工排序結果）寫入複試結果並送回後端儲存
async function finalizeSecondaryResults(quotas, scoredBySubject) {
  const bySubject = {};
  issuedApplicants.forEach((a) => {
    if (!bySubject[a.subject_code]) bySubject[a.subject_code] = [];
    bySubject[a.subject_code].push(a);
  });

  Object.entries(bySubject).forEach(([subjectCode, list]) => {
    const { admitted = 0, waitlist = 0 } = quotas[subjectCode] || {};
    const scored = scoredBySubject[subjectCode] || [];

    scored.forEach((a, idx) => {
      a.secondary_result = getSecondaryRankLabel(idx, admitted, waitlist);
    });
    list
      .filter((a) => a.prelim_result !== "錄取複試" || a.secondary_score === null || a.secondary_score === undefined)
      .forEach((a) => {
        a.secondary_result = "";
      });
  });

  const resultMap = {};
  issuedApplicants.forEach((a) => {
    resultMap[a.ticket_no] = a.secondary_result || "";
  });

  const res = await fetch(`/api/admin/update-secondary-results/${eventCode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(resultMap),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新複試結果覆蓋並重新渲染
  if (data.secondary_results && typeof data.secondary_results === "object") {
    issuedApplicants.forEach((a) => {
      if (Object.prototype.hasOwnProperty.call(data.secondary_results, a.ticket_no)) {
        a.secondary_result = data.secondary_results[a.ticket_no];
      }
    });
    renderSessionApplicants();
  }

  if (!data.ok) {
    alert(data.error || "更新複試結果失敗");
    return;
  }

  const tieModal = document.getElementById("secondary-tie-modal");
  if (tieModal) tieModal.style.display = "none";
  secondaryTieState = null;

  // 彙整並提示各科正取最低分數與備取最低分數
  const secondarySummaryLines = (currentEvent?.subjects || []).map((s) => {
    const subjList = issuedApplicants.filter((a) => a.subject_code === s.code);
    const admittedScores = subjList
      .filter((a) => String(a.secondary_result || "").startsWith("正取"))
      .map((a) => a.secondary_score)
      .filter((v) => v !== null && v !== undefined && !Number.isNaN(Number(v)))
      .map(Number);
    const waitlistScores = subjList
      .filter((a) => String(a.secondary_result || "").startsWith("備取"))
      .map((a) => a.secondary_score)
      .filter((v) => v !== null && v !== undefined && !Number.isNaN(Number(v)))
      .map(Number);

    const admittedText = admittedScores.length > 0 ? `${Math.min(...admittedScores)} 分` : "無";
    const waitlistText = waitlistScores.length > 0 ? `${Math.min(...waitlistScores)} 分` : "無";
    return `・${s.name}：正取最低分數 ${admittedText} ｜ 備取最低分數 ${waitlistText}`;
  });

  renderSessionApplicants();
  closeResultQuotaModal();
  alert(`複試結果已更新！\n\n各科最低錄取分數：\n${secondarySummaryLines.join("\n")}`);
}

// 同時重新渲染「已配發」與「尚未配發」兩張考生名單
function renderAllApplicantTables() {
  renderSessionApplicants();
  renderUnissuedApplicants();
}

// 進入「尚未配發准考證考生名單」的備註編輯模式
function enterUnissuedNoteEditMode() {
  unissuedNoteEditMode = true;
  renderUnissuedHeaderButtons();
  renderUnissuedApplicants();

  const firstInput = document.querySelector("#session-unissued-tbody input.unissued-note-input");
  if (firstInput) firstInput.focus();
}

// 取消尚未配發准考證名單的備註編輯模式
function cancelUnissuedNoteEditMode() {
  unissuedNoteEditMode = false;
  renderUnissuedHeaderButtons();
  renderUnissuedApplicants();
}

// 取得尚未配發准考證考生的唯一報名編號（優先讀取 application_id，並相容舊欄位 applicant_id）
function getUnissuedAppId(a) {
  return String(a?.application_id ?? a?.applicant_id ?? "");
}

// 更新尚未配發准考證名單右上角按鈕
function renderUnissuedHeaderButtons() {
  const container = document.getElementById("unissued-header-actions");
  if (!container) return;

  if (unissuedNoteEditMode) {
    container.innerHTML = `
      <button class="btn btn-success" style="font-size: 13px; padding: 6px 14px;" onclick="saveUnissuedNotes()">儲存備註</button>
      <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="cancelUnissuedNoteEditMode()">取消</button>
    `;
    return;
  }

  container.innerHTML = `
    <button class="btn btn-outline" style="font-size: 13px; padding: 6px 12px;" onclick="enterUnissuedNoteEditMode()">輸入備註</button>
    <button class="btn btn-success" style="font-size: 13px; padding: 6px 12px;" onclick="openPaymentNoteSelectModal()">依繳費備註勾選考生</button>
    <button class="btn btn-success" style="font-size: 13px; padding: 6px 14px;" onclick="issueTicketsToSelectedApplicants()">為勾選考生配發准考證</button>
    <button class="btn" style="font-size: 13px; padding: 6px 12px; background: #fef3c7; color: #b45309; border: 1px solid #fde68a;" onclick="exportSelectedResumes('unissued')">匯出勾選考生履歷表</button>
  `;
}

// 開啟「依繳費備註勾選考生」彈窗
function openPaymentNoteSelectModal() {
  const modal = document.getElementById("payment-note-select-modal");
  const textarea = document.getElementById("payment-note-select-textarea");
  const submitBtn = document.getElementById("payment-note-select-submit-btn");
  if (textarea) textarea.value = "";
  if (submitBtn) {
    submitBtn.textContent = selectedUnissuedIds.size > 0 ? "確認補充勾選以上考生" : "確認勾選";
  }
  if (modal) modal.style.display = "flex";
  if (textarea) textarea.focus();
}

// 關閉「依繳費備註勾選考生」彈窗
function closePaymentNoteSelectModal() {
  const modal = document.getElementById("payment-note-select-modal");
  if (modal) modal.style.display = "none";
}

// 解析貼上的繳費備註（全形數字轉半形、移除空白與逗號等非數字字元）並自動勾選對應 application_id
function applyPaymentNoteSelection() {
  const textarea = document.getElementById("payment-note-select-textarea");
  if (!textarea) return;

  // 將全形數字（０-９）轉為半形數字（0-9）
  const halfWidthText = textarea.value.replace(/[\uFF10-\uFF19]/g, (ch) =>
    String.fromCharCode(ch.charCodeAt(0) - 0xfee0)
  );

  // 依換行、空白、全半形逗號、頓號或分號切分後，僅保留數字並去除空值與重複項
  const parsedIds = Array.from(
    new Set(
      halfWidthText
        .split(/[\s,，、;；]+/)
        .map((token) => token.replace(/\D/g, ""))
        .filter(Boolean)
    )
  );

  if (parsedIds.length === 0) {
    alert("請輸入至少一筆數字代號。");
    return;
  }

  const unissuedIdSet = new Set(unissuedApplicants.map((a) => getUnissuedAppId(a)));
  const notFoundIds = [];

  parsedIds.forEach((id) => {
    if (unissuedIdSet.has(id)) {
      selectedUnissuedIds.add(id);
    } else {
      notFoundIds.push(id);
    }
  });

  closePaymentNoteSelectModal();
  renderUnissuedApplicants();

  if (notFoundIds.length > 0) {
    alert(`未找到 ${notFoundIds.join("、")}`);
  }
}

// 尚未配發名單備註輸入按 Enter 跳下一筆
function handleUnissuedNoteKeydown(event, idx) {
  if (event.key !== "Enter") return;
  event.preventDefault();
  const inputs = Array.from(document.querySelectorAll("#session-unissued-tbody input.unissued-note-input"));
  if (inputs[idx + 1]) {
    inputs[idx + 1].focus();
    inputs[idx + 1].select();
  }
}

// 儲存尚未配發准考證考生的備註至後端
async function saveUnissuedNotes() {
  const inputs = Array.from(document.querySelectorAll("#session-unissued-tbody input.unissued-note-input"));
  inputs.forEach((el) => {
    const note = el.value.trim();
    const target = unissuedApplicants.find((a) => getUnissuedAppId(a) === el.dataset.applicantId);
    if (target) target.note = note;
  });

  // 建立整份尚未配發名單的「申請編號: 備註」鍵值對字典
  const noteMap = {};
  unissuedApplicants.forEach((a) => {
    noteMap[getUnissuedAppId(a)] = a.note || "";
  });

  const res = await fetch(`/api/admin/update-event-notes/${eventCode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(noteMap),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新備註覆蓋並重新渲染
  if (data.notes && typeof data.notes === "object") {
    unissuedApplicants.forEach((a) => {
      const appId = getUnissuedAppId(a);
      if (Object.prototype.hasOwnProperty.call(data.notes, appId)) {
        a.note = data.notes[appId];
      }
    });
    renderUnissuedApplicants();
  }

  if (!data.ok) {
    alert(data.error || "儲存備註失敗");
    return;
  }
  cancelUnissuedNoteEditMode();
}

// 渲染尚未配發准考證考生名單（套用上方共用的科別與關鍵字篩選，並支援備註編輯模式）
function renderUnissuedApplicants() {
  const thead = document.getElementById("session-unissued-thead");
  const tbody = document.getElementById("session-unissued-tbody");
  const table = document.getElementById("session-unissued-table");
  if (!thead || !tbody || !table) return;

  const selectedSubject = document.getElementById("session-subject-filter").value;
  const keyword = document.getElementById("session-applicant-search").value.trim().toLowerCase();

  const filtered = unissuedApplicants.filter((a) => {
    const matchSubject = selectedSubject === "ALL" || a.subject_code === selectedSubject;
    const matchKeyword =
      !keyword ||
      a.name.toLowerCase().includes(keyword) ||
      a.id_number.toLowerCase().includes(keyword);
    return matchSubject && matchKeyword;
  });

  if (unissuedNoteEditMode) {
    table.style.minWidth = "600px";
    thead.innerHTML = `
      <tr style="background: #f8fafc; border-bottom: 1px solid #e2e8f0; font-size: 13px; color: #475569;">
        <th style="padding: 10px 12px; text-align: left; width: 120px;">姓名</th>
        <th style="padding: 10px 12px; text-align: center; width: 140px;">身分證字號</th>
        <th style="padding: 10px 12px; text-align: center; width: 120px;">報考科別</th>
        <th style="padding: 10px 12px; text-align: left;">備註（按 Enter 跳下一筆）</th>
      </tr>
    `;

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的尚未配發准考證考生</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (a, idx) => `
          <tr>
            <td style="height: 50px; padding: 0 12px; text-align: left; vertical-align: middle; font-weight: 600; color: #0f172a;">${a.name}</td>
            <td style="height: 50px; padding: 0 12px; text-align: center; vertical-align: middle; font-family: monospace;">${a.id_number}</td>
            <td style="height: 50px; padding: 0 12px; text-align: center; vertical-align: middle;"><span class="badge">${a.subject_name}</span></td>
            <td style="height: 50px; padding: 0 12px; text-align: left; vertical-align: middle;">
              <input
                type="text"
                class="unissued-note-input"
                data-applicant-id="${getUnissuedAppId(a)}"
                value="${a.note || ""}"
                placeholder="輸入備註..."
                onkeydown="handleUnissuedNoteKeydown(event, ${idx})"
                style="width: 100%; max-width: 380px; height: 32px; padding: 0 8px; font-size: 13.5px;"
              />
            </td>
          </tr>
        `
      )
      .join("");
    return;
  }

  table.style.minWidth = "820px";
  thead.innerHTML = `
    <tr style="background: #f8fafc; border-bottom: 1px solid #e2e8f0; font-size: 13px; color: #475569;">
      <th style="padding: 10px 8px; text-align: center; width: 50px;">
        <input type="checkbox" id="unissued-header-checkbox" onchange="toggleSelectAllUnissued(this.checked)" title="全選/取消全選" style="cursor: pointer; width: 16px; height: 16px;" />
      </th>
      <th style="padding: 10px 8px; text-align: left; width: 90px;">姓名</th>
      <th style="padding: 10px 8px; text-align: center; width: 115px;">身分證字號</th>
      <th style="padding: 10px 8px; text-align: center; width: 95px;">報考科別</th>
      <th style="padding: 10px 8px; text-align: center; width: 115px;">報考資格初步判斷</th>
      <th style="padding: 10px 8px; text-align: left; width: 170px;">利益衝突迴避申報</th>
      <th style="padding: 10px 8px; text-align: center; width: 90px;">查看履歷</th>
      <th style="padding: 10px 8px; text-align: left; min-width: 150px;">備註</th>
    </tr>
  `;

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的尚未配發准考證考生</td></tr>`;
    syncUnissuedSelectionState();
    return;
  }

  tbody.innerHTML = filtered
    .map((a) => {
      const appId = getUnissuedAppId(a);
      return `
        <tr>
          <td style="padding: 12px 8px; text-align: center;">
            <input type="checkbox" class="unissued-checkbox" value="${appId}" ${selectedUnissuedIds.has(appId) ? "checked" : ""} onchange="syncUnissuedSelectionState()" style="cursor: pointer; width: 16px; height: 16px;" />
          </td>
          <td style="padding: 12px 8px; text-align: left; font-weight: 600; color: #0f172a;">${a.name}</td>
          <td style="padding: 12px 8px; text-align: center; font-family: monospace;">${a.id_number}</td>
          <td style="padding: 12px 8px; text-align: center;"><span class="badge">${a.subject_name}</span></td>
          <td style="padding: 12px 8px; text-align: center;">${eligibilityBadgeHtml(a.eligibility_status)}</td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: ${a.conflict_declaration === "無" ? "#64748b" : "#b45309"};">${a.conflict_declaration}</td>
          <td style="padding: 12px 8px; text-align: center;"><button class="btn btn-outline" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="window.location.href='/${eventCode}/locked_profile/${a.user_id}'">查看履歷</button></td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: #475569;">${a.note || "-"}</td>
        </tr>
      `;
    })
    .join("");

  syncUnissuedSelectionState();
}

// 同步尚未配發名單的左上角全選框狀態與「已勾選 N 人」計數（僅計算目前畫面顯示中且勾選者）
function syncUnissuedSelectionState() {
  const checkboxes = Array.from(document.querySelectorAll("#session-unissued-tbody input.unissued-checkbox"));
  checkboxes.forEach((cb) => {
    if (cb.checked) selectedUnissuedIds.add(cb.value);
    else selectedUnissuedIds.delete(cb.value);
  });
  const checkedCount = checkboxes.filter((cb) => cb.checked).length;

  const headerCheckbox = document.getElementById("unissued-header-checkbox");
  if (headerCheckbox) {
    headerCheckbox.checked = checkboxes.length > 0 && checkedCount === checkboxes.length;
  }

  const badge = document.getElementById("unissued-selected-count-badge");
  if (badge) {
    badge.textContent = `已勾選 ${checkedCount} 人`;
  }
}

// 左上角全選框或「全選 / 取消全選」按鈕：切換目前顯示清單的全選狀態
function toggleSelectAllUnissued(forceChecked) {
  const checkboxes = Array.from(document.querySelectorAll("#session-unissued-tbody input.unissued-checkbox"));
  if (checkboxes.length === 0) {
    syncUnissuedSelectionState();
    return;
  }

  const shouldCheck =
    typeof forceChecked === "boolean"
      ? forceChecked
      : !checkboxes.every((cb) => cb.checked);

  checkboxes.forEach((cb) => {
    cb.checked = shouldCheck;
  });
  syncUnissuedSelectionState();
}

// 為目前畫面上「顯示中且已勾選」的尚未配發考生配發准考證，並依後端回傳的最新兩張名單重繪頁面
async function issueTicketsToSelectedApplicants() {
  const selectedIds = Array.from(
    document.querySelectorAll("#session-unissued-tbody input.unissued-checkbox:checked")
  ).map((cb) => cb.value);

  if (selectedIds.length === 0) {
    alert("請先勾選至少一位尚未配發准考證的考生。");
    return;
  }

  if (!window.confirm("確認為已勾選的考生配發准考證？")) {
    return;
  }

  const res = await fetch(`/api/admin/issue-tickets/${eventCode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ applicants: selectedIds }),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新已配發與尚未配發名單覆蓋並重新渲染兩個區塊
  if (Array.isArray(data.issued) && Array.isArray(data.unissued)) {
    issuedApplicants = data.issued.sort((a, b) => a.ticket_no.localeCompare(b.ticket_no));
    unissuedApplicants = data.unissued;
    selectedUnissuedIds.clear();

    const total = issuedApplicants.length + unissuedApplicants.length;
    const statsEl = document.getElementById("session-applicant-stats-text");
    if (statsEl) {
      statsEl.textContent = `本場次報名總人數：${total} 人 ｜ 已配發准考證：${issuedApplicants.length} 人`;
    }

    renderSessionApplicants();
    renderUnissuedApplicants();
  }

  if (!data.ok) {
    alert(data.error || "配發准考證失敗");
  }
}

// 匯出目前畫面上「顯示中且已勾選」考生的履歷表（統一呼叫 /api/admin/export-resumes，帶入場次代碼以匯出鎖定履歷快照）
async function exportSelectedResumes(listType) {
  const selector =
    listType === "issued"
      ? "#session-issued-tbody input.issued-checkbox:checked"
      : "#session-unissued-tbody input.unissued-checkbox:checked";

  const selectedKeys = Array.from(document.querySelectorAll(selector)).map((cb) => cb.value);

  if (selectedKeys.length === 0) {
    alert("未勾選任何考生");
    return;
  }

  const sourceList = listType === "issued" ? issuedApplicants : unissuedApplicants;
  const targets = selectedKeys.map((key) => {
    const found =
      listType === "issued"
        ? sourceList.find((a) => String(a.ticket_no) === String(key))
        : sourceList.find((a) => getUnissuedAppId(a) === String(key));
    return {
      id: found ? String(found.user_id) : String(key),
      event: String(eventCode),
    };
  });

  const res = await fetch("/api/admin/export-resumes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ targets }),
  });
  await downloadPdfResponse(res, "匯出履歷表失敗");
}

// 匯出本場次全體考生名冊（對帳／試務使用，呼叫 /api/admin/export-roster/<event_code> 下載 CSV 檔案）
async function exportAllApplicantsRoster() {
  if (!eventCode) return;

  const res = await fetch(`/api/admin/export-roster/${encodeURIComponent(eventCode)}`, {
    method: "GET",
  });
  const type = res.headers.get("Content-Type") || "";
  if (!res.ok || !type.includes("text/csv")) {
    let msg = "匯出全體考生名冊失敗";
    try {
      const data = await res.json();
      msg = data.error || msg;
    } catch (e) {
      // 非 JSON 回應時使用預設錯誤訊息
    }
    alert(msg);
    return;
  }

  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = m ? decodeURIComponent(m[1]) : `考生名冊_${eventCode}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

document.addEventListener("DOMContentLoaded", () => {
  loadEventDetail();
  loadEventApplicants();
});

// 下載後端回傳的 PDF 履歷表；失敗時後端回傳 JSON 錯誤訊息
async function downloadPdfResponse(res, fallbackError) {
  const type = res.headers.get("Content-Type") || "";
  if (!res.ok || !type.includes("pdf")) {
    let msg = fallbackError;
    try {
      const data = await res.json();
      msg = data.error || msg;
    } catch (e) {
      /* 非 JSON 回應時使用預設訊息 */
    }
    alert(msg);
    return;
  }
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
  const name = m ? decodeURIComponent(m[1]) : "履歷表.pdf";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
