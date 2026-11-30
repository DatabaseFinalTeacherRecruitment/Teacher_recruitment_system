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
          <div style="position: relative; display: flex; align-items: center; height: 100%; padding-left: 40px;">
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
  inputs.forEach((el) => {
    const score = el.value === "" ? null : Number(el.value);
    const target = issuedApplicants.find((a) => a.ticket_no === el.dataset.ticket);
    if (target) {
      if (mode === "prelim") target.prelim_score = score;
      else target.secondary_score = score;
    }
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
    subtitleEl.textContent = "請輸入各科錄取進入複試的前 N 名人數，由伺服器自動更新初試結果。";
    bodyEl.innerHTML = currentEvent.subjects
      .map(
        (s) => `
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 12px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
            <span style="font-weight: 600; color: #0f172a; font-size: 14px;">${s.name}（${s.code}）</span>
            <div style="display: flex; align-items: center; gap: 6px; font-size: 13px; color: #475569;">
              <span>錄取前</span>
              <input type="number" min="0" value="${s.quota * 2}" data-subject="${s.code}" class="quota-prelim-input" style="width: 72px; height: 32px; padding: 0 8px; text-align: center;" required />
              <span>名進入複試</span>
            </div>
          </div>
        `
      )
      .join("");
  } else {
    titleEl.textContent = "設定各科複試錄取標準";
    subtitleEl.textContent = "請輸入各科正取與備取人數，由伺服器自動更新複試結果。";
    bodyEl.innerHTML = currentEvent.subjects
      .map(
        (s) => `
          <div style="display: grid; grid-template-columns: 1fr auto auto; align-items: center; gap: 14px; padding: 10px 14px; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;">
            <span style="font-weight: 600; color: #0f172a; font-size: 14px; line-height: 1;">${s.name}（${s.code}）</span>
            <div style="display: inline-flex; align-items: center; gap: 5px; font-size: 13px; color: #475569; margin: 0; padding: 0;">
              <span>正取</span>
              <input type="number" min="0" value="${s.quota}" data-subject="${s.code}" class="quota-admitted-input" style="width: 60px; height: 32px; padding: 0 6px; text-align: center;" required />
              <span>名</span>
            </div>
            <div style="display: inline-flex; align-items: center; gap: 5px; font-size: 13px; color: #475569; margin: 0; padding: 0;">
              <span>備取</span>
              <input type="number" min="0" value="1" data-subject="${s.code}" class="quota-waitlist-input" style="width: 60px; height: 32px; padding: 0 6px; text-align: center;" required />
              <span>名</span>
            </div>
          </div>
        `
      )
      .join("");
  }

  modal.style.display = "flex";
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

    // 依各科初試分數由高到低排序，判定前 N 名為「錄取複試」、其餘為「未錄取」
    const bySubject = {};
    issuedApplicants.forEach((a) => {
      if (!bySubject[a.subject_code]) bySubject[a.subject_code] = [];
      bySubject[a.subject_code].push(a);
    });

    Object.entries(bySubject).forEach(([subjectCode, list]) => {
      const limit = cutoffs[subjectCode] ?? 0;
      const scored = list
        .filter((a) => a.prelim_score !== null && a.prelim_score !== undefined)
        .sort((a, b) => b.prelim_score - a.prelim_score);

      scored.forEach((a, idx) => {
        a.prelim_result = idx < limit ? "錄取複試" : "未錄取";
      });
      list
        .filter((a) => a.prelim_score === null || a.prelim_score === undefined)
        .forEach((a) => {
          a.prelim_result = "";
        });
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
  } else if (activeQuotaModalType === "secondary") {
    const quotas = {};
    document.querySelectorAll(".quota-admitted-input").forEach((el) => {
      const code = el.dataset.subject;
      const waitEl = document.querySelector(`.quota-waitlist-input[data-subject="${code}"]`);
      quotas[code] = {
        admitted: Number(el.value),
        waitlist: waitEl ? Number(waitEl.value) : 0,
      };
    });

    // 依各科複試分數由高到低排序，判定正取、備取與未錄取
    const bySubject = {};
    issuedApplicants.forEach((a) => {
      if (!bySubject[a.subject_code]) bySubject[a.subject_code] = [];
      bySubject[a.subject_code].push(a);
    });

    Object.entries(bySubject).forEach(([subjectCode, list]) => {
      const { admitted = 0, waitlist = 0 } = quotas[subjectCode] || {};
      const scored = list
        .filter((a) => a.prelim_result === "錄取複試" && a.secondary_score !== null && a.secondary_score !== undefined)
        .sort((a, b) => b.secondary_score - a.secondary_score);

      scored.forEach((a, idx) => {
        if (idx < admitted) {
          a.secondary_result = `正取${idx + 1}`;
        } else if (idx < admitted + waitlist) {
          a.secondary_result = `備取${idx - admitted + 1}`;
        } else {
          a.secondary_result = "未錄取";
        }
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
  }

  renderSessionApplicants();
  closeResultQuotaModal();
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
    <button class="btn btn-success" style="font-size: 13px; padding: 6px 14px;" onclick="issueTicketsToSelectedApplicants()">為勾選考生配發准考證</button>
    <button class="btn" style="font-size: 13px; padding: 6px 12px; background: #fef3c7; color: #b45309; border: 1px solid #fde68a;" onclick="exportSelectedResumes('unissued')">匯出勾選考生履歷表</button>
  `;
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
    const target = unissuedApplicants.find((a) => a.applicant_id === el.dataset.applicantId);
    if (target) target.note = note;
  });

  // 建立整份尚未配發名單的「申請編號: 備註」鍵值對字典
  const noteMap = {};
  unissuedApplicants.forEach((a) => {
    noteMap[a.applicant_id] = a.note || "";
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
      if (Object.prototype.hasOwnProperty.call(data.notes, a.applicant_id)) {
        a.note = data.notes[a.applicant_id];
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
                data-applicant-id="${a.applicant_id}"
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
    .map(
      (a) => `
        <tr>
          <td style="padding: 12px 8px; text-align: center;">
            <input type="checkbox" class="unissued-checkbox" value="${a.applicant_id}" ${selectedUnissuedIds.has(a.applicant_id) ? "checked" : ""} onchange="syncUnissuedSelectionState()" style="cursor: pointer; width: 16px; height: 16px;" />
          </td>
          <td style="padding: 12px 8px; text-align: left; font-weight: 600; color: #0f172a;">${a.name}</td>
          <td style="padding: 12px 8px; text-align: center; font-family: monospace;">${a.id_number}</td>
          <td style="padding: 12px 8px; text-align: center;"><span class="badge">${a.subject_name}</span></td>
          <td style="padding: 12px 8px; text-align: center;">${eligibilityBadgeHtml(a.eligibility_status)}</td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: ${a.conflict_declaration === "無" ? "#64748b" : "#b45309"};">${a.conflict_declaration}</td>
          <td style="padding: 12px 8px; text-align: center;"><button class="btn btn-outline" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="window.location.href='/${eventCode}/locked_profile/${a.user_id}'">查看履歷</button></td>
          <td style="padding: 12px 8px; text-align: left; font-size: 12.5px; color: #475569;">${a.note || "-"}</td>
        </tr>
      `
    )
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
  const keyField = listType === "issued" ? "ticket_no" : "applicant_id";
  const targets = selectedKeys.map((key) => {
    const found = sourceList.find((a) => String(a[keyField]) === String(key));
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

// 匯出本場次全體考生名冊（對帳／試務使用，呼叫 /api/admin/export-roster/<event_code>）
async function exportAllApplicantsRoster() {
  if (!eventCode) return;

  const res = await fetch(`/api/admin/export-roster/${encodeURIComponent(eventCode)}`, {
    method: "GET",
  });
  const data = await res.json();
  if (!data.ok) {
    alert(data.error || "匯出全體考生名冊失敗");
    return;
  }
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
