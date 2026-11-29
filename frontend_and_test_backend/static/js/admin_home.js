// 教師甄選系統 - 管理員後台首頁邏輯 (admin_home.js)

const eventTableBody = document.getElementById("session-table-tbody");
const subjectTableBody = document.getElementById("subject-management-tbody");
const subjectCountStats = document.getElementById("subject-count-stats");
const subjectSearchInput = document.getElementById("subject-search-input");

let allEvents = {}; // 暫存從後端撈回的場次資料，供前端快速篩選
let hideEndedEvents = false; // 預設關閉，開啟時於前端隱藏「已結束查詢」場次
let allCandidates = []; // 暫存從後端撈回的全體註冊考生資料
let allSubjects = []; // 暫存從後端撈回的完整科別資料，供前端即時搜尋篩選
let editingSubjectCode = null; // 記錄目前正在行內編輯的科別代碼
let onlyOpenedSubjects = false; // 預設關閉，開啟時僅顯示曾經開過缺的科別

// 登出管理系統：清除後端 Session 並返回登入頁
function handleAdminLogout() {
  window.location.href = "/admin_logout";
}

// 切換後台主要功能頁籤
function switchAdminTab(tabId) {
  document.querySelectorAll(".tab-pane").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach((el) => el.classList.remove("active"));

  const targetPane = document.getElementById(tabId);
  if (targetPane) targetPane.classList.add("active");

  const navMap = {
    "tab-sessions": "tab-nav-sessions",
    "tab-all-candidates": "tab-nav-candidates",
    "tab-subjects": "tab-nav-subjects",
  };
  const navBtn = document.getElementById(navMap[tabId]);
  if (navBtn) navBtn.classList.add("active");

  if (tabId === "tab-all-candidates") {
    loadCandidates();
  } else if (tabId === "tab-subjects") {
    loadSubjects();
  }
}

// 切換「隱藏已結束」篩選狀態（純前端過濾）
function toggleHideEndedEvents() {
  hideEndedEvents = !hideEndedEvents;
  const btn = document.getElementById("hide-ended-events-btn");
  if (btn) {
    btn.style.background = hideEndedEvents ? "#0f766e" : "#ffffff";
    btn.style.color = hideEndedEvents ? "#ffffff" : "#64748b";
    btn.style.borderColor = hideEndedEvents ? "#0f766e" : "#cbd5e1";
  }
  renderEventsTable();
}

// 取得甄選場次資料並渲染表格
async function loadEvents() {
  if (!eventTableBody) return;

  const res = await fetch("/api/admin/get-events");
  const data = await res.json();
  if (!data.ok) return;

  allEvents = data.events || {};
  renderEventsTable();
}

// 依目前篩選狀態於前端渲染甄選場次表格
function renderEventsTable() {
  if (!eventTableBody) return;

  const entries = Object.entries(allEvents)
    .filter(([, ev]) => !hideEndedEvents || ev.status !== "已結束查詢")
    .sort(([a], [b]) => Number(b) - Number(a)); // 依場次代碼由大到小排序

  if (entries.length === 0) {
    eventTableBody.innerHTML = `
      <tr>
        <td colspan="7" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的甄選場次</td>
      </tr>
    `;
    return;
  }

  const rows = entries.map(([code, ev]) => {
    const isEnded = ev.status === "已結束查詢";
    const subjectTags = Object.entries(ev.subjects)
      .map(
        ([name, quota]) =>
          `<span class="badge" style="${isEnded ? "color: #94a3b8; background: transparent; border-color: transparent;" : ""}">${name} (${quota}名)</span>`
      )
      .join(" ");

    const codeColor = isEnded ? "#94a3b8" : "#0f766e";
    const titleColor = isEnded ? "#94a3b8" : "#0f172a";
    const subColor = isEnded ? "#cbd5e1" : "#64748b";
    const dateColor = isEnded ? "#94a3b8" : "#334155";

    return `
      <tr>
        <td style="text-align: center; font-weight: 700; color: ${codeColor};">${code}</td>
        <td>
          <div style="font-weight: 600; color: ${titleColor};">${ev.title}</div>
          <div style="font-size: 12.5px; color: ${subColor};">${ev.type}</div>
        </td>
        <td><div style="display: flex; flex-wrap: wrap; gap: 4px; margin-left: -8px;">${subjectTags}</div></td>
        <td style="text-align: center; font-size: 12.5px; white-space: nowrap; line-height: 1.35; color: ${dateColor};">
          <div>${ev.reg_start}</div>
          <div style="color: ${isEnded ? "#cbd5e1" : "#94a3b8"};">~</div>
          <div>${ev.reg_end}</div>
        </td>
        <td style="text-align: center; white-space: nowrap; color: ${dateColor};">${ev.prelim_date}</td>
        <td style="text-align: center; white-space: nowrap; color: ${dateColor};">${ev.retest_date}</td>
        <td style="text-align: center;"><button class="btn btn-outline" style="white-space: nowrap;" onclick="window.location.href='/admin/event/${code}'">查看詳情</button></td>
      </tr>
    `;
  });

  eventTableBody.innerHTML = rows.join("");
}

// 取得招考科別代碼資料並渲染表格
async function loadSubjects() {
  if (!subjectTableBody) return;

  const res = await fetch("/api/admin/get-subjects");
  const data = await res.json();
  if (!data.ok) return;

  allSubjects = data.subjects;
  renderSubjectManagementTable();
}

// 切換「僅看曾開缺」篩選狀態
function toggleOpenedSubjectsOnly() {
  onlyOpenedSubjects = !onlyOpenedSubjects;
  const btn = document.getElementById("subject-opened-only-btn");
  if (btn) {
    btn.style.background = onlyOpenedSubjects ? "#0f766e" : "#ffffff";
    btn.style.color = onlyOpenedSubjects ? "#ffffff" : "#64748b";
    btn.style.borderColor = onlyOpenedSubjects ? "#0f766e" : "#cbd5e1";
  }
  renderSubjectManagementTable();
}

// 依據搜尋欄關鍵字，在前端即時篩選並渲染科別表格
function renderSubjectManagementTable() {
  if (!subjectTableBody) return;

  const keyword = (subjectSearchInput ? subjectSearchInput.value : "").trim().toLowerCase(); // 去除前後空白並轉小寫比對
  const filtered = allSubjects
    .filter(
      (sub) =>
        (!onlyOpenedSubjects || sub.count > 0) &&
        (sub.code.toLowerCase().includes(keyword) ||
          sub.name.toLowerCase().includes(keyword))
    )
    .sort((a, b) => a.code.localeCompare(b.code)); // 無條件依科別代碼升冪排列

  if (subjectCountStats) {
    subjectCountStats.textContent = `共 ${filtered.length} 個科別代碼`;
  }

  if (filtered.length === 0) {
    subjectTableBody.innerHTML = `
      <tr>
        <td colspan="4" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的科別代碼</td>
      </tr>
    `;
    return;
  }

  const rows = filtered.map((sub) => {
    const countHtml =
      sub.count > 0
        ? `<button type="button" onclick="openSubjectEventsModal('${sub.code}', '${sub.name}')" style="background: none; border: none; padding: 4px 8px; cursor: pointer; font-size: 13px; color: #0284c7; text-decoration: underline; text-underline-offset: 3px;"><strong>${sub.count}</strong> 個場次招考</button>`
        : `<span style="color: #94a3b8;">不曾開缺</span>`;

    if (editingSubjectCode === sub.code) {
      return `
        <tr>
          <td style="text-align: center; height: 52px; padding: 0 14px; vertical-align: middle;">
            <input
              type="text"
              id="edit-subject-code"
              value="${sub.code}"
              style="width: 84px; height: 34px; padding: 0 6px; text-align: center; font-family: monospace; font-size: 15px; font-weight: 700; letter-spacing: 0.5px; color: #0f766e;"
            />
          </td>
          <td style="height: 52px; padding: 0 14px; vertical-align: middle;">
            <input
              type="text"
              id="edit-subject-name"
              value="${sub.name}"
              style="width: 100%; max-width: 280px; height: 34px; padding: 0 8px; margin-left: -9px; font-size: 14.5px; font-weight: 700; color: #0f172a;"
            />
          </td>
          <td style="text-align: center; font-size: 13px; height: 52px; padding: 0 14px; vertical-align: middle;">${countHtml}</td>
          <td style="text-align: center; height: 52px; padding: 0 14px; vertical-align: middle;">
            <div style="display: flex; gap: 6px; justify-content: center;">
              <button class="btn btn-success" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="saveSubjectEdit('${sub.code}')">儲存</button>
              <button class="btn btn-outline" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="cancelSubjectEdit()">取消</button>
            </div>
          </td>
        </tr>
      `;
    }

    return `
      <tr>
        <td style="text-align: center; height: 52px; padding: 0 14px; vertical-align: middle;">
          <strong style="color: #0f766e; font-family: monospace; font-size: 15px; letter-spacing: 0.5px;">${sub.code}</strong>
        </td>
        <td style="height: 52px; padding: 0 14px; vertical-align: middle;">
          <strong style="color: #0f172a; font-size: 14.5px;">${sub.name}</strong>
        </td>
        <td style="text-align: center; font-size: 13px; height: 52px; padding: 0 14px; vertical-align: middle;">${countHtml}</td>
        <td style="text-align: center; height: 52px; padding: 0 14px; vertical-align: middle;">
          <div style="display: flex; gap: 6px; justify-content: center;">
            <button class="btn btn-outline" style="font-size: 12px; padding: 4px 10px; white-space: nowrap;" onclick="startSubjectEdit('${sub.code}')">編輯</button>
          </div>
        </td>
      </tr>
    `;
  });

  subjectTableBody.innerHTML = rows.join("");
}

// 進入該列科別的行內編輯模式
function startSubjectEdit(code) {
  editingSubjectCode = code;
  renderSubjectManagementTable();
}

// 取消編輯模式
function cancelSubjectEdit() {
  editingSubjectCode = null;
  renderSubjectManagementTable();
}

// 儲存修改後的科別代碼與名稱，以 JSON 送回後端更新
async function saveSubjectEdit(oldCode) {
  const newCode = document.getElementById("edit-subject-code").value.trim().toUpperCase(); // 去除空白並轉大寫
  const newName = document.getElementById("edit-subject-name").value.trim(); // 去除前後空白
  const original = allSubjects.find((s) => s.code === oldCode);

  // 若代碼與名稱皆未修改，直接退出編輯模式，不發送請求到後端
  if (original && newCode === original.code && newName === original.name) {
    cancelSubjectEdit();
    return;
  }

  const res = await fetch("/api/admin/update-subject", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ old_code: oldCode, new_code: newCode, new_name: newName }),
  });

  const data = await res.json();
  if (data.ok) {
    editingSubjectCode = null;
    await loadSubjects();
  } else {
    alert(data.error || "儲存失敗");
  }
}

// 開啟新增科別代碼彈窗
function openCreateSubjectModal() {
  const modal = document.getElementById("subject-modal");
  const codeInput = document.getElementById("modal-subject-code");
  const nameInput = document.getElementById("modal-subject-name");
  if (!modal) return;

  codeInput.value = "";
  nameInput.value = "";
  modal.style.display = "flex";
  codeInput.focus();
}

// 關閉新增科別代碼彈窗
function closeSubjectModal() {
  const modal = document.getElementById("subject-modal");
  if (modal) modal.style.display = "none";
}

// 送出新增科別請求至後端，並以後端回傳的最新科別資料重新渲染表格
async function handleSubjectSubmit(event) {
  event.preventDefault();

  const code = document.getElementById("modal-subject-code").value.trim().toUpperCase();
  const name = document.getElementById("modal-subject-name").value.trim();

  const res = await fetch("/api/admin/add-subject", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, name }),
  });

  const data = await res.json();
  if (data.ok) {
    allSubjects = data.subjects;
    closeSubjectModal();
    renderSubjectManagementTable();
  } else {
    alert(data.error || "新增失敗");
  }
}

// 開啟指定科別的歷次招考場次紀錄彈窗
async function openSubjectEventsModal(subjectCode, subjectName) {
  const modal = document.getElementById("subject-events-modal");
  const titleEl = document.getElementById("subject-events-modal-title");
  const tbody = document.getElementById("subject-events-modal-tbody");
  if (!modal || !titleEl || !tbody) return;

  titleEl.textContent = `${subjectName}（${subjectCode}）— 歷次招考場次紀錄`;
  tbody.innerHTML = `<tr><td colspan="3" style="text-align: center; color: #94a3b8; padding: 20px;">載入中...</td></tr>`;
  modal.style.display = "flex";

  const res = await fetch(`/api/admin/get-subject-events/${subjectCode}`);
  const data = await res.json();
  if (!data.ok || !Array.isArray(data.events) || data.events.length === 0) {
    tbody.innerHTML = `<tr><td colspan="3" style="text-align: center; color: #94a3b8; padding: 20px;">查無招考場次紀錄</td></tr>`;
    return;
  }

  tbody.innerHTML = data.events
    .map(
      (ev) => `
        <tr>
          <td style="padding: 12px; text-align: center; font-weight: 700; font-family: monospace; color: #0f766e;">${ev.code}</td>
          <td style="padding: 12px; text-align: left; font-weight: 600; color: #0f172a;">${ev.title}</td>
          <td style="padding: 12px; text-align: center;">
            <button type="button" class="btn btn-outline" style="font-size: 12.5px; padding: 5px 12px; white-space: nowrap;" onclick="window.location.href='/admin/event/${ev.code}'">查看詳情</button>
          </td>
        </tr>
      `
    )
    .join("");
}

// 關閉科別招考場次紀錄彈窗
function closeSubjectEventsModal() {
  const modal = document.getElementById("subject-events-modal");
  if (modal) modal.style.display = "none";
}

// 取得全體註冊考生資料並渲染表格
async function loadCandidates() {
  const tbody = document.getElementById("all-candidates-master-tbody");
  if (!tbody) return;

  const res = await fetch("/api/admin/get-candidates");
  const data = await res.json();
  if (!data.ok) return;

  allCandidates = data.candidates || [];

  // 更新教師證科別篩選下拉選單
  const certFilter = document.getElementById("candidate-cert-filter");
  if (certFilter) {
    const currentVal = certFilter.value;
    const certSet = new Set();
    allCandidates.forEach((c) => (c.cert_subjects || []).forEach((s) => certSet.add(s)));
    certFilter.innerHTML =
      `<option value="">全部教師證科別</option>` +
      Array.from(certSet)
        .map((s) => `<option value="${s}">${s}</option>`)
        .join("");
    certFilter.value = currentVal;
  }

  renderMasterCandidatesTable();
}

// 渲染全體註冊考生資料表格（支援搜尋與教師證科別篩選）
function renderMasterCandidatesTable() {
  const tbody = document.getElementById("all-candidates-master-tbody");
  const statsEl = document.getElementById("candidate-count-stats");
  const searchInput = document.getElementById("candidate-search-input");
  const certFilter = document.getElementById("candidate-cert-filter");
  const clearBtn = document.getElementById("candidate-search-clear-btn");
  if (!tbody) return;

  const keyword = (searchInput ? searchInput.value : "").trim().toLowerCase();
  const certVal = certFilter ? certFilter.value : "";
  if (clearBtn) clearBtn.style.display = keyword || certVal ? "inline-flex" : "none";

  const filtered = allCandidates.filter((c) => {
    const matchCert = !certVal || (c.cert_subjects || []).includes(certVal);
    const idStr = String(c.user_id || "").toLowerCase();
    const matchKeyword =
      !keyword ||
      idStr.includes(keyword) ||
      `#${idStr}`.includes(keyword) ||
      c.name.toLowerCase().includes(keyword) ||
      c.id_number.toLowerCase().includes(keyword) ||
      (c.highest_education || "").toLowerCase().includes(keyword) ||
      (c.latest_experience || "").toLowerCase().includes(keyword);
    return matchCert && matchKeyword;
  });

  if (statsEl) {
    statsEl.textContent = `共 ${filtered.length} 位`;
  }

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; color: #94a3b8; padding: 24px;">查無符合條件的註冊考生</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((c) => {
      const certTags =
        (c.cert_subjects || []).length > 0
          ? `<div style="display: flex; flex-direction: column; gap: 6px;">${(c.cert_subjects || [])
              .map((s) => `<div style="white-space: nowrap;">${s}</div>`)
              .join("")}</div>`
          : "-";

      const prelimCount = Number(c.prelim_count || 0);
      const prelimHtml =
        prelimCount > 0 && c.prelim_avg !== null && c.prelim_avg !== undefined
          ? `<div style="font-family: monospace; font-weight: 600; color: #0f766e;">${Number(c.prelim_avg).toFixed(2)}</div>
             <div style="font-size: 11.5px; color: #64748b; margin-top: 2px;">共計 ${prelimCount} 次</div>`
          : `<span style="color: #94a3b8;">-</span>`;

      const secondaryCount = Number(c.secondary_count || 0);
      const secondaryHtml =
        secondaryCount > 0 && c.secondary_avg !== null && c.secondary_avg !== undefined
          ? `<div style="font-family: monospace; font-weight: 600; color: #0284c7;">${Number(c.secondary_avg).toFixed(2)}</div>
             <div style="font-size: 11.5px; color: #64748b; margin-top: 2px;">共計 ${secondaryCount} 次</div>`
          : `<span style="color: #94a3b8;">-</span>`;

      return `
        <tr>
          <td style="text-align: center; font-family: monospace; font-weight: 700; color: #0f766e;">#${c.user_id}</td>
          <td style="font-weight: 600; color: #0f172a;">${c.name}</td>
          <td style="font-family: monospace;">${c.id_number}</td>
          <td>${certTags || "-"}</td>
          <td>${c.highest_education || "-"}</td>
          <td>${c.latest_experience || "-"}</td>
          <td style="text-align: center; white-space: nowrap;">${prelimHtml}</td>
          <td style="text-align: center; white-space: nowrap;">${secondaryHtml}</td>
          <td style="text-align: center;">
            <div style="display: inline-flex; flex-direction: column; gap: 5px; align-items: center;">
              <button type="button" class="btn btn-outline" style="font-size: 12px; padding: 4px 12px; white-space: nowrap;" onclick="window.location.href='/profile/${c.user_id}'">瀏覽</button>
              <button type="button" class="btn btn-outline" style="font-size: 12px; padding: 4px 12px; white-space: nowrap;" onclick="window.location.href='/profile/${c.user_id}/edit'">修改</button>
              <button type="button" class="btn btn-outline" style="font-size: 12px; padding: 4px 12px; white-space: nowrap;" onclick="downloadCandidateResume('${c.user_id}')">下載</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

// 清除全體註冊考生搜尋與篩選條件
function clearCandidateSearch() {
  const searchInput = document.getElementById("candidate-search-input");
  const certFilter = document.getElementById("candidate-cert-filter");
  if (searchInput) searchInput.value = "";
  if (certFilter) certFilter.value = "";
  renderMasterCandidatesTable();
}

// 下載指定考生的最新個人履歷（統一呼叫 /api/admin/export-resumes，event 設為 null 代表最新履歷）
async function downloadCandidateResume(userId) {
  const res = await fetch("/api/admin/export-resumes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ targets: [{ id: String(userId), event: null }] }),
  });
  await downloadPdfResponse(res, "下載履歷失敗");
}

// ================= 建立新甄選場次 彈窗邏輯 =================

const EXAM_TYPE_ELIGIBILITY_TEXT = {
  regular: "持有該科教師證書者",
  parttime: "持有該科教師證書者",
  sub_1: "持有該科教師證書者",
  sub_2: "修畢師資職前教育課程者",
  sub_3: "大學以上畢業者",
};

const CREATE_EXAM_TIMELINE_STEPS = [
  { id: "date-inquiry-start", label: "查詢開放" },
  { id: "date-reg-start", label: "報名起始" },
  { id: "date-reg-end", label: "報名截止" },
  { id: "modal-ticket-open-at", label: "准考證號碼開放查詢" },
  { id: "date-prelim", label: "初選日期" },
  { id: "modal-prelim-open-at", label: "初試成績與結果開放查詢" },
  { id: "date-secondary-exam", label: "複選日期" },
  { id: "modal-secondary-open-at", label: "複試成績與結果開放查詢" },
  { id: "date-inquiry-end", label: "查詢截止日" },
];

// 檢查時間軸所有節點順序：若某節點早於前一節點，於輸入框左側顯示紅色叉叉並加上紅色邊框
// 回傳第一個發生時間錯誤的輸入框元素（皆合法時回傳 null）
function validateCreateExamTimeline() {
  let prevVal = "";
  let prevLabel = "";
  let firstInvalidEl = null;

  CREATE_EXAM_TIMELINE_STEPS.forEach((step) => {
    const el = document.getElementById(step.id);
    if (!el) return;

    const wrap = el.closest(".create-exam-timeline-input");
    if (!wrap) return;

    let icon = wrap.querySelector(".create-exam-timeline-error-icon");
    if (!icon) {
      icon = document.createElement("span");
      icon.className = "create-exam-timeline-error-icon";
      icon.textContent = "✕";
      wrap.insertBefore(icon, el);
    }

    el.removeAttribute("min");

    if (prevVal && el.value && el.value < prevVal) {
      wrap.classList.add("is-invalid");
      icon.title = `不可早於「${prevLabel}」（${prevVal.replace("T", " ")}）`;
      if (!firstInvalidEl) firstInvalidEl = el;
    } else {
      wrap.classList.remove("is-invalid");
      icon.removeAttribute("title");
    }

    if (el.value && (!prevVal || el.value >= prevVal)) {
      prevVal = el.value;
      prevLabel = step.label;
    }
  });

  const submitBtn = document.querySelector("#create-exam-form .create-exam-submit-btn");
  if (submitBtn) {
    submitBtn.classList.toggle("is-disabled", Boolean(firstInvalidEl));
  }

  return firstInvalidEl;
}

// 產生科別下拉選單選項 HTML
function buildSubjectOptionsHtml(selectedCode = "") {
  const options = allSubjects
    .slice()
    .sort((a, b) => a.code.localeCompare(b.code))
    .map(
      (sub) =>
        `<option value="${sub.code}" ${sub.code === selectedCode ? "selected" : ""}>${sub.code} - ${sub.name}</option>`
    );
  return `<option value="">-- 請選擇科別 --</option>${options.join("")}`;
}

// 重新同步所有科別下拉選單（確保不重複選擇相同科別）
function refreshSubjectSelectOptions() {
  const selects = Array.from(document.querySelectorAll("#subject-rows-container .subject-select"));
  const chosenCodes = new Set(selects.map((s) => s.value).filter(Boolean));

  selects.forEach((sel) => {
    const currentVal = sel.value;
    Array.from(sel.options).forEach((opt) => {
      if (!opt.value) return;
      opt.disabled = chosenCodes.has(opt.value) && opt.value !== currentVal;
    });
  });
}

// 開啟建立新甄選場次彈窗
async function openCreateExamModal() {
  const modal = document.getElementById("create-exam-modal");
  if (!modal) return;

  if (allSubjects.length === 0) {
    await loadSubjects();
  }

  // 初始化科別下拉選單
  const container = document.getElementById("subject-rows-container");
  if (container) {
    container.innerHTML = `
      <div class="subject-pill-row" data-row-idx="0">
        <select class="subject-select" style="flex: 2;" required onchange="handleSubjectSelectChange(this)">
          ${buildSubjectOptionsHtml(allSubjects[0] ? allSubjects[0].code : "")}
        </select>
        <div style="display: flex; align-items: center; gap: 4px;">
          <label style="font-size: 12px;">招考缺額：</label>
          <input type="number" class="quota-input" value="1" min="1" style="width: 75px;" required />
          <span style="font-size: 12px;">名</span>
        </div>
        <button type="button" class="btn btn-outline-red" style="padding: 4px 8px;" onclick="removeSubjectRow(this)">&times;</button>
      </div>
    `;
    refreshSubjectSelectOptions();
  }

  const examTypeEl = document.getElementById("modal-exam-type");
  if (examTypeEl) handleExamTypeChange(examTypeEl.value);

  validateCreateExamTimeline();
  modal.style.display = "flex";
}

// 關閉建立新甄選場次彈窗
function closeCreateExamModal() {
  const modal = document.getElementById("create-exam-modal");
  if (modal) modal.style.display = "none";
}

// 切換甄選類型時自動更新唯讀法定應考門檻顯示
function handleExamTypeChange(examType) {
  const displayEl = document.getElementById("modal-eligibility-display");
  if (displayEl) {
    displayEl.value = EXAM_TYPE_ELIGIBILITY_TEXT[examType] || "";
  }
}

// 新增一列招考科別與缺額
function addSubjectRow() {
  const container = document.getElementById("subject-rows-container");
  if (!container) return;

  const rowIdx = container.children.length;
  const row = document.createElement("div");
  row.className = "subject-pill-row";
  row.dataset.rowIdx = String(rowIdx);
  row.innerHTML = `
    <select class="subject-select" style="flex: 2;" required onchange="handleSubjectSelectChange(this)">
      ${buildSubjectOptionsHtml("")}
    </select>
    <div style="display: flex; align-items: center; gap: 4px;">
      <label style="font-size: 12px;">招考缺額：</label>
      <input type="number" class="quota-input" value="1" min="1" style="width: 75px;" required />
      <span style="font-size: 12px;">名</span>
    </div>
    <button type="button" class="btn btn-outline-red" style="padding: 4px 8px;" onclick="removeSubjectRow(this)">&times;</button>
  `;
  container.appendChild(row);
  refreshSubjectSelectOptions();
}

// 科別下拉選單變更時更新禁用狀態避免重複選取
function handleSubjectSelectChange() {
  refreshSubjectSelectOptions();
}

// 移除一列招考科別（至少保留一列）
function removeSubjectRow(btn) {
  const container = document.getElementById("subject-rows-container");
  if (!container || container.children.length <= 1) {
    alert("至少須保留一個招考科別。");
    return;
  }
  const row = btn.closest(".subject-pill-row");
  if (row) row.remove();
  refreshSubjectSelectOptions();
}

// 送出建立新甄選場次表單至後端，並依伺服器回傳的最新場次列表重繪表格
async function handleCreateExamSubmit(event) {
  event.preventDefault();

  const firstInvalidEl = validateCreateExamTimeline();
  if (firstInvalidEl) {
    firstInvalidEl.scrollIntoView({ behavior: "smooth", block: "center" });
    firstInvalidEl.focus({ preventScroll: true });
    return;
  }

  const sessionId = document.getElementById("modal-session-id").value.trim();
  const sessionName = document.getElementById("modal-session-name").value.trim();
  const examType = document.getElementById("modal-exam-type").value;
  const fee = Number(document.getElementById("modal-fee").value);

  const subjectRows = Array.from(document.querySelectorAll("#subject-rows-container .subject-pill-row"));
  const subjects = [];
  for (const row of subjectRows) {
    const code = row.querySelector(".subject-select").value;
    const quota = Number(row.querySelector(".quota-input").value);
    if (!code || !quota || quota < 1) {
      alert("請完整選擇所有招考科別並填寫有效缺額（至少 1 名）。");
      return;
    }
    const found = allSubjects.find((s) => s.code === code);
    subjects.push({
      code,
      name: found ? found.name : code,
      quota,
    });
  }

  const payload = {
    session_id: sessionId,
    session_name: sessionName,
    exam_type: examType,
    fee,
    subjects,
    dates: {
      inquiry_start: document.getElementById("date-inquiry-start").value,
      reg_start: document.getElementById("date-reg-start").value,
      reg_end: document.getElementById("date-reg-end").value,
      prelim_date: document.getElementById("date-prelim").value,
      secondary_date: document.getElementById("date-secondary-exam").value,
      inquiry_end: document.getElementById("date-inquiry-end").value,
    },
    announcements: {
      ticket_is_ready: {
        open_at: document.getElementById("modal-ticket-open-at").value,
        is_open: false,
      },
      prelim_score_is_ready: {
        open_at: document.getElementById("modal-prelim-open-at").value,
        is_open: false,
      },
      secondary_score_is_ready: {
        open_at: document.getElementById("modal-secondary-open-at").value,
        is_open: false,
      },
    },
  };

  const res = await fetch("/api/admin/create-event", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();

  // 無論成功或失敗，皆依後端回傳的最新場次資料覆蓋並重新渲染
  if (data.events && typeof data.events === "object") {
    allEvents = data.events;
    renderEventsTable();
  }

  if (data.ok) {
    closeCreateExamModal();
  } else {
    alert(data.error || "建立甄選場次失敗");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadEvents();
  CREATE_EXAM_TIMELINE_STEPS.forEach((step) => {
    const el = document.getElementById(step.id);
    if (el) {
      el.addEventListener("input", validateCreateExamTimeline);
      el.addEventListener("change", validateCreateExamTimeline);
    }
  });
  const initialTab = new URLSearchParams(window.location.search).get("tab");
  if (initialTab) switchAdminTab(initialTab);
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
