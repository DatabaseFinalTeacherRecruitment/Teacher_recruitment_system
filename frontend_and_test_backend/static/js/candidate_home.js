// 教師甄選系統 - 考生服務主頁邏輯 (candidate_home.js)

function handleCandidateLogout() {
  window.location.href = "/candidate_logout";
}

// 切換考生主頁頁籤（1. 開放報名的場次 / 2. 查看已報名的場次）
function switchCandidateTab(tabId) {
  document.querySelectorAll(".tab-pane").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach((el) => el.classList.remove("active"));

  const targetPane = document.getElementById(tabId);
  if (targetPane) targetPane.classList.add("active");

  const navMap = {
    "tab-open-events": "tab-nav-open-events",
    "tab-applied-events": "tab-nav-applied-events",
  };
  const navBtn = document.getElementById(navMap[tabId]);
  if (navBtn) navBtn.classList.add("active");

  if (tabId === "tab-applied-events") {
    loadAppliedEvents();
  } else {
    loadOpenEvents();
  }
}

// 取得「開放報名的場次」並渲染表格（不含場次代碼欄；名稱下方僅顯示門檻；科別改為垂直排列）
async function loadOpenEvents() {
  const tbody = document.getElementById("candidate-open-events-tbody");
  if (!tbody) return;

  const res = await fetch("/api/candidate/get-events");
  const data = await res.json();
  if (!data.ok) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #b91c1c; padding: 24px;">${data.error || "無法載入開放報名的場次"}</td></tr>`;
    return;
  }

  const events = data.events || [];
  if (events.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #94a3b8; padding: 24px;">目前尚無開放報名中的甄選場次</td></tr>`;
    return;
  }

  tbody.innerHTML = events
    .map((ev) => {
      const subjectTags = Object.entries(ev.subjects || {})
        .map(([name, quota]) => `<span class="badge">${name} (${quota}名)</span>`)
        .join("");

      const actionHtml = ev.has_applied
        ? `<span class="badge badge-green" style="font-size: 12.5px; padding: 5px 12px;">已登記</span>`
        : `<button type="button" class="btn btn-primary" style="font-size: 12.5px; padding: 6px 14px; white-space: nowrap;" onclick="window.location.href='/candidate/apply/${ev.code}'">登記</button>`;

      return `
        <tr>
          <td>
            <div style="font-weight: 600; color: #0f172a;">${ev.title}</div>
            <div style="font-size: 12.5px; color: #64748b; margin-top: 2px;">${ev.eligibility || ""}</div>
          </td>
          <td><div style="display: flex; flex-direction: column; align-items: flex-start; gap: 4px; margin-left: -8px;">${subjectTags}</div></td>
          <td style="text-align: center; font-size: 12.5px; white-space: nowrap; line-height: 1.35; color: #334155;">
            <div>${ev.reg_start}</div>
            <div style="color: #94a3b8;">~</div>
            <div>${ev.reg_end}</div>
          </td>
          <td style="text-align: center; white-space: nowrap; color: #334155;">${ev.prelim_date}</td>
          <td style="text-align: center; white-space: nowrap; color: #334155;">${ev.retest_date}</td>
          <td style="text-align: center;">${actionHtml}</td>
        </tr>
      `;
    })
    .join("");
}

function renderAppliedRows(tbody, list, emptyText) {
  if (!tbody) return;
  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align: center; color: #94a3b8; padding: 24px;">${emptyText}</td></tr>`;
    return;
  }

  tbody.innerHTML = list
    .map((item) => {
      const prelimScore = item.prelim_score || "尚未開放查詢";
      const prelimResult = item.prelim_result || "尚未開放查詢";
      const secondaryScore = item.secondary_score || "尚未開放查詢";
      const secondaryResult = item.secondary_result || "尚未開放查詢";

      const mutedStyle = (val) =>
        val === "尚未開放查詢" || val === "尚未配發" ? "color: #94a3b8; font-size: 12.5px;" : "color: #0f172a; font-weight: 600;";

      return `
        <tr>
          <td style="font-weight: 600; color: #0f172a;">${item.event_title}</td>
          <td style="text-align: center; white-space: nowrap;"><span class="badge">${item.subject_name}</span></td>
          <td style="text-align: center; font-family: monospace; font-weight: 700; color: #0f766e; white-space: nowrap;">${item.ticket_no || "尚未配發"}</td>
          <td style="text-align: center; white-space: nowrap; ${mutedStyle(prelimScore)}">${prelimScore}</td>
          <td style="text-align: center; white-space: nowrap; ${mutedStyle(prelimResult)}">${prelimResult}</td>
          <td style="text-align: center; white-space: nowrap; ${mutedStyle(secondaryScore)}">${secondaryScore}</td>
          <td style="text-align: center; white-space: nowrap; ${mutedStyle(secondaryResult)}">${secondaryResult}</td>
          <td style="color: #475569;">${item.remarks || "—"}</td>
          <td style="text-align: center; white-space: nowrap;">
            <button type="button" class="btn btn-outline" style="font-size: 12.5px; padding: 6px 10px; white-space: nowrap;" onclick="openPaymentInfoModal('${item.event_code}')">查看繳費資訊</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

async function openPaymentInfoModal(eventCode) {
  const modal = document.getElementById("payment-info-modal");
  if (!modal) return;

  const res = await fetch(`/api/candidate/get-payment-info/${encodeURIComponent(eventCode)}`);
  const result = await res.json();
  if (!result.ok) {
    alert(result.error || "無法載入繳費資訊");
    return;
  }

  const info = result.data || {};
  document.getElementById("modal-payment-event-title").textContent = info.event_title || eventCode;
  document.getElementById("modal-payment-bank-name").textContent = info.bank_name || "—";
  document.getElementById("modal-payment-bank-account").textContent = info.bank_account || "—";
  document.getElementById("modal-payment-account-name").textContent = info.account_name || "—";
  document.getElementById("modal-payment-fee").textContent = `新臺幣 ${info.fee ?? 0} 元整`;
  document.getElementById("modal-payment-code").textContent = info.application_id || "—";

  modal.style.display = "flex";
}

function closePaymentInfoModal() {
  const modal = document.getElementById("payment-info-modal");
  if (modal) {
    modal.style.display = "none";
  }
}

function copyPaymentCode() {
  const code = document.getElementById("modal-payment-code")?.textContent || "";
  if (!code || code === "—") return;
  navigator.clipboard?.writeText(code).then(() => {
    alert(`已複製代號：${code}`);
  });
}

// 取得「查看已報名的場次」並分別渲染「進行中的場次」與「過去的場次」
async function loadAppliedEvents() {
  const ongoingTbody = document.getElementById("candidate-ongoing-events-tbody");
  const pastTbody = document.getElementById("candidate-past-events-tbody");
  if (!ongoingTbody || !pastTbody) return;

  const res = await fetch("/api/candidate/get-applied-events");
  const data = await res.json();
  if (!data.ok) {
    const errRow = `<tr><td colspan="9" style="text-align: center; color: #b91c1c; padding: 24px;">${data.error || "無法載入已報名的場次"}</td></tr>`;
    ongoingTbody.innerHTML = errRow;
    pastTbody.innerHTML = errRow;
    return;
  }

  const list = data.applied_events || [];
  const ongoing = list.filter((item) => item.is_ongoing);
  const past = list.filter((item) => !item.is_ongoing);

  renderAppliedRows(ongoingTbody, ongoing, "目前尚無進行中的已報名場次");
  renderAppliedRows(pastTbody, past, "目前尚無過去的報名紀錄");
}

document.addEventListener("DOMContentLoaded", () => {
  const initialTab = new URLSearchParams(window.location.search).get("tab");
  if (initialTab === "tab-applied-events") {
    switchCandidateTab("tab-applied-events");
  } else {
    loadOpenEvents();
  }
});
