// 教師甄選系統 - 考生登記報名邏輯 (candidate_apply.js)

const applyView = document.getElementById("candidate-apply-view");
const applyEventCode = applyView ? applyView.dataset.eventCode : "";
let candidateIdNumber = "";
let currentApplyEvent = null;

function updateRemarkCode() {
  const subj = document.getElementById("apply-subject-select")?.value || "";
  const codeEl = document.getElementById("apply-remark-code");
  if (codeEl) {
    codeEl.textContent = `${applyEventCode}${subj}_${candidateIdNumber}`;
  }
}

function copyApplyRemark() {
  const text = document.getElementById("apply-remark-code")?.textContent || "";
  if (!text || text === "—") return;
  navigator.clipboard?.writeText(text).then(() => {
    alert(`已複製匯款備註：${text}`);
  });
}

function addConflictRow() {
  const container = document.getElementById("conflict-rows-container");
  if (!container) return;

  const row = document.createElement("div");
  row.className = "subject-pill-row";
  row.style.cssText = "display: grid; grid-template-columns: 1fr 1fr 1fr auto; gap: 10px; align-items: center; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px;";
  row.innerHTML = `
    <input type="text" class="coi-name" placeholder="關係人姓名 *" required />
    <input type="text" class="coi-relation" placeholder="與應考人關係（如：配偶、三親等內）*" required />
    <input type="text" class="coi-dept" placeholder="本校服務單位／職稱 *" required />
    <button type="button" class="btn btn-outline-red" style="padding: 6px 10px;" onclick="this.parentElement.remove()">&times;</button>
  `;
  container.appendChild(row);
}

async function loadApplyInfo() {
  if (!applyEventCode) return;

  const res = await fetch(`/api/candidate/get-event-apply/${encodeURIComponent(applyEventCode)}`);
  const data = await res.json();
  if (!data.ok) {
    alert(data.error || "無法載入場次報名資料");
    window.location.href = "/candidate_home";
    return;
  }

  const ev = data.data.event || {};
  const pf = data.data.profile || {};
  const basic = pf.basic || {};
  currentApplyEvent = ev;
  candidateIdNumber = basic.id_number || "";

  document.getElementById("apply-event-title").textContent = `一、選擇報考科別 — ${ev.title || ev.code}`;
  document.getElementById("apply-event-subtitle").textContent = `場次代碼：${ev.code} ｜ 類型：${ev.type}（一人一場次限報一科）`;

  const selectEl = document.getElementById("apply-subject-select");
  selectEl.innerHTML = (ev.subjects || [])
    .map((s) => `<option value="${s.code}">${s.code} - ${s.name}（招考 ${s.quota} 名）</option>`)
    .join("");
  selectEl.addEventListener("change", updateRemarkCode);

  document.getElementById("apply-fee").textContent = `新臺幣 ${ev.fee ?? 0} 元整`;
  document.getElementById("apply-bank-name").textContent = ev.bank_name || "—";
  document.getElementById("apply-bank-account").textContent = ev.bank_account || "—";
  document.getElementById("apply-account-name").textContent = ev.account_name || "—";
  updateRemarkCode();

  // 依場次三個布林門檻動態顯示必要切結
  const showCert = Boolean(ev.require_teaching_cert);
  const showCte = Boolean(ev.require_cte);
  const showBachelor = Boolean(ev.require_bachelor);

  document.getElementById("row-require-cert").style.display = showCert ? "flex" : "none";
  document.getElementById("check-require-cert").required = showCert;
  document.getElementById("row-require-cte").style.display = showCte ? "flex" : "none";
  document.getElementById("check-require-cte").required = showCte;
  document.getElementById("row-require-bachelor").style.display = showBachelor ? "flex" : "none";
  document.getElementById("check-require-bachelor").required = showBachelor;

  // 履歷快照預覽
  document.getElementById("prev-name").textContent = basic.full_name || "—";
  document.getElementById("prev-id").textContent = basic.id_number || "—";
  document.getElementById("prev-phone").textContent = basic.phone || "—";
  document.getElementById("prev-email").textContent = basic.email || "—";
  document.getElementById("prev-edu").textContent = basic.highest_education || "—";
  const certsText = (pf.certificates || []).map((c) => `${c.subject_name}（${c.certificate_no}）`).join("、");
  document.getElementById("prev-certs").textContent = certsText || "無";
}

const applyForm = document.getElementById("candidate-apply-form");
if (applyForm) {
  applyForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    const conflicts = Array.from(document.querySelectorAll("#conflict-rows-container > div")).map((row) => ({
      name: row.querySelector(".coi-name").value.trim(),
      relation: row.querySelector(".coi-relation").value.trim(),
      department: row.querySelector(".coi-dept").value.trim(),
    }));

    const payload = {
      subject_code: document.getElementById("apply-subject-select").value,
      payment_confirmed: document.getElementById("check-payment-confirmed").checked,
      eligibility_confirmed: true,
      conflicts,
    };

    const res = await fetch(`/api/candidate/submit-application/${encodeURIComponent(applyEventCode)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();

    if (data.ok) {
      alert(`報名申請已送出！報名編號：${data.application_id}`);
      window.location.href = "/candidate_home";
    } else {
      alert(data.error || "送出報名失敗");
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  loadApplyInfo();
});
