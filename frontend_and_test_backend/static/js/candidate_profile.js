// 教師甄選系統 - 考生唯讀個人履歷與歷次應考紀錄頁面邏輯 (candidate_profile.js)

const profileView = document.getElementById("candidate-profile-view");
const profileUserId = profileView ? profileView.dataset.userId : "";
const profileEventCode = profileView ? profileView.dataset.eventCode : "";
const isLockedProfile = profileView ? profileView.dataset.isLocked === "true" : false;

const PHOTO_FALLBACK_SVG =
  "data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22110%22 height=%22140%22 viewBox=%220 0 110 140%22><rect width=%22110%22 height=%22140%22 fill=%22%23e2e8f0%22/><text x=%2255%22 y=%2275%22 font-size=%2214%22 text-anchor=%22middle%22 fill=%22%2394a3b8%22>2吋大頭照</text></svg>";

function handleAdminLogout() {
  window.location.href = "/admin_logout";
}

// 匯出此考生的履歷表（統一呼叫 /api/admin/export-resumes，鎖定履歷帶入場次代碼，最新履歷帶入 null）
async function exportCurrentProfileResume() {
  if (!profileUserId) return;
  const res = await fetch("/api/admin/export-resumes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      targets: [
        {
          id: String(profileUserId),
          event: isLockedProfile && profileEventCode ? String(profileEventCode) : null,
        },
      ],
    }),
  });
  await downloadPdfResponse(res, "匯出履歷表失敗");
}

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value !== null && value !== undefined && value !== "" ? value : "—";
}

// 取得指定考生的個人履歷（若為場次鎖定檢視，則向 /api/<event_code>/locked_profile/<user_id> 取送出當下快照）
async function loadCandidateProfile() {
  if (!profileUserId) return;

  const apiUrl =
    isLockedProfile && profileEventCode
      ? `/api/${encodeURIComponent(profileEventCode)}/locked_profile/${encodeURIComponent(profileUserId)}`
      : `/api/profile/${encodeURIComponent(profileUserId)}`;

  const res = await fetch(apiUrl);
  const data = await res.json();
  if (!data.ok) {
    alert(data.error || "無法載入考生個人履歷資料");
    return;
  }

  const p = data.profile || {};
  if (Object.keys(p).length === 0) {
    // 查無該考生資料時，維持空白模板呈現
    document.title = `應考人個人資料檔 (#${profileUserId})`;
    const photoEl = document.getElementById("pf-photo");
    if (photoEl) photoEl.src = PHOTO_FALLBACK_SVG;
    setText("pf-user-id-badge", `ID: #${profileUserId}`);
    return;
  }

  const b = p.basic || {};
  const s = p.stats || {};
  const pre = p.pre_service_education || {};

  // 更新分頁標題與照片
  document.title = `應考人個人資料檔：${b.full_name || ""} (#${p.user_id})`;
  const photoEl = document.getElementById("pf-photo");
  if (photoEl) {
    photoEl.src = p.photo_url || PHOTO_FALLBACK_SVG;
    photoEl.alt = `${b.full_name || "考生"} 證件照`;
    photoEl.onerror = () => {
      photoEl.onerror = null;
      photoEl.src = PHOTO_FALLBACK_SVG;
    };
  }

  // Hero 總覽區
  setText("pf-full-name", b.full_name);
  setText("pf-user-id-badge", `ID: #${p.user_id}`);
  setText("pf-gender-badge", b.gender);
  setText("pf-military-badge", b.military_status);

  const certBadgesEl = document.getElementById("pf-cert-subject-badges");
  if (certBadgesEl) {
    certBadgesEl.innerHTML = (p.certificates || [])
      .map((c) => `<span class="p-badge p-badge-success">${c.subject_name}</span>`)
      .join("");
  }

  setText("pf-meta-id-number", b.id_number);
  setText("pf-meta-birth", b.birth_date);
  setText("pf-meta-phone", b.phone);
  setText("pf-meta-email", b.email);
  setText("pf-meta-internship", b.internship_school);
  setText("pf-meta-education", b.highest_education);
  setText("pf-meta-experience", b.latest_experience);

  // 統計卡片：報名次數、未繳費次數、初試平均（含次數）、複試平均（含次數）
  const applicationCount = s.application_count ?? (p.exam_records || []).length;
  const unpaidCount = s.unpaid_count ?? 0;
  const prelimCount = s.prelim_count ?? 0;
  const secondaryCount = s.secondary_count ?? 0;

  setText("pf-stat-applications", applicationCount);
  setText("pf-stat-unpaid", unpaidCount);
  const unpaidWrap = document.getElementById("pf-stat-unpaid-wrap");
  if (unpaidWrap) {
    unpaidWrap.style.color = unpaidCount > 0 ? "#dc2626" : "#64748b";
  }

  setText(
    "pf-stat-prelim-avg",
    prelimCount > 0 && s.prelim_avg !== null && s.prelim_avg !== undefined ? Number(s.prelim_avg).toFixed(2) : "—"
  );
  setText("pf-stat-prelim-count", `共計 ${prelimCount} 次`);

  setText(
    "pf-stat-secondary-avg",
    secondaryCount > 0 && s.secondary_avg !== null && s.secondary_avg !== undefined
      ? Number(s.secondary_avg).toFixed(2)
      : "—"
  );
  setText("pf-stat-secondary-count", `共計 ${secondaryCount} 次`);

  // 區塊一：基本個人資料
  setText("pf-last-name", b.last_name);
  setText("pf-first-name", b.first_name);
  setText("pf-id-number", b.id_number);
  setText("pf-gender", b.gender);
  setText("pf-birth-date", b.birth_date);
  setText("pf-military-status", b.military_status);
  setText("pf-phone", b.phone);
  setText("pf-internship-school", b.internship_school);
  setText("pf-email", b.email);
  setText("pf-mailing-address", b.mailing_address);
  setText("pf-residence-address", b.residence_address);

  // 區塊一：修畢師資職前教育證明書
  const preBadge = document.getElementById("pf-preservice-status-badge");
  if (preBadge) {
    preBadge.textContent = pre.registered ? "已登記" : "未登記";
    preBadge.className = `p-badge ${pre.registered ? "p-badge-success" : "p-badge-gray"}`;
  }
  const preInstEl = document.getElementById("pf-preservice-institution");
  if (preInstEl) preInstEl.innerHTML = pre.institution ? `<strong>${pre.institution}</strong>` : "—";
  setText("pf-preservice-cert-no", pre.certificate_no);
  const preSubjEl = document.getElementById("pf-preservice-subject");
  if (preSubjEl) {
    preSubjEl.innerHTML = pre.subject_name
      ? `<span class="p-badge p-badge-primary">${pre.subject_code || ""}</span><strong>${pre.subject_name}</strong>`
      : "—";
  }
  setText("pf-preservice-special-ed", pre.has_special_ed_credits ? "是" : "否");
  setText("pf-preservice-prof-credits", pre.professional_credits !== undefined ? `${pre.professional_credits} 學分` : "—");
  setText("pf-preservice-spec-credits", pre.specialized_credits !== undefined ? `${pre.specialized_credits} 學分` : "—");

  // 區塊一：學歷背景
  const eduTbody = document.getElementById("pf-educations-tbody");
  if (eduTbody) {
    const edus = p.educations || [];
    eduTbody.innerHTML =
      edus.length === 0
        ? `<tr><td colspan="6" style="text-align: center; color: #94a3b8; padding: 20px;">尚無學歷資料</td></tr>`
        : edus
            .map(
              (e, i) => `
              <tr>
                <td style="text-align: center; color: #94a3b8; font-weight: 600;">${i + 1}</td>
                <td><strong>${e.school || e.school_name || "—"}</strong></td>
                <td>${e.department || "—"}</td>
                <td style="text-align: center;"><span class="p-badge p-badge-gray">${e.degree || "—"}</span></td>
                <td style="text-align: center;"><span class="p-badge p-badge-success">${e.status || "—"}</span></td>
                <td class="mono" style="text-align: center;">${e.graduation_ym || e.period || "—"}</td>
              </tr>
            `
            )
            .join("");
  }

  // 區塊一：合格教師證書
  const certTbody = document.getElementById("pf-certificates-tbody");
  if (certTbody) {
    const certs = p.certificates || [];
    certTbody.innerHTML =
      certs.length === 0
        ? `<tr><td colspan="4" style="text-align: center; color: #94a3b8; padding: 20px;">尚無教師證書資料</td></tr>`
        : certs
            .map(
              (c, i) => `
              <tr>
                <td style="text-align: center; color: #94a3b8; font-weight: 600;">${i + 1}</td>
                <td><span class="p-badge p-badge-primary">${c.subject_code || "—"}</span> <strong>${c.subject_name || "—"}</strong></td>
                <td class="mono">${c.certificate_no || "—"}</td>
                <td class="mono" style="text-align: center;">${c.issue_date || "—"}</td>
              </tr>
            `
            )
            .join("");
  }

  // 區塊一：學校服務經歷
  const expTbody = document.getElementById("pf-experiences-tbody");
  if (expTbody) {
    const exps = p.experiences || [];
    expTbody.innerHTML =
      exps.length === 0
        ? `<tr><td colspan="5" style="text-align: center; color: #94a3b8; padding: 20px;">尚無服務經歷資料</td></tr>`
        : exps
            .map(
              (x, i) => `
              <tr>
                <td style="text-align: center; color: #94a3b8; font-weight: 600;">${i + 1}</td>
                <td><strong>${x.school || x.school_name || "—"}</strong></td>
                <td style="text-align: center;"><span class="p-badge p-badge-gray">${x.title || x.job_title || "—"}</span></td>
                <td class="mono" style="text-align: center;">${x.start_date || "—"}</td>
                <td class="mono" style="text-align: center;">${x.end_date || "—"}</td>
              </tr>
            `
            )
            .join("");
  }

  // 區塊二：歷次甄選應考紀錄表
  const recTbody = document.getElementById("pf-exam-records-tbody");
  if (recTbody) {
    const recs = p.exam_records || [];
    recTbody.innerHTML =
      recs.length === 0
        ? `<tr><td colspan="11" style="text-align: center; color: #94a3b8; padding: 20px;">尚無歷次應考紀錄</td></tr>`
        : recs
            .map((r, i) => {
              const prelimScoreHtml =
                r.prelim_score !== null && r.prelim_score !== undefined
                  ? `<span class="score-pass">${Number(r.prelim_score).toFixed(2)}</span>`
                  : `<span style="color: #94a3b8;">未登分</span>`;
              const prelimResultHtml = r.prelim_result
                ? `<span class="p-badge ${r.prelim_result === "通過" || r.prelim_result === "錄取複試" ? "p-badge-success" : "p-badge-gray"}">${r.prelim_result}</span>`
                : `<span class="p-badge p-badge-gray">—</span>`;
              const secEligibleHtml = r.secondary_eligible
                ? `<span class="p-badge ${r.secondary_eligible === "具備資格" ? "p-badge-success" : "p-badge-gray"}">${r.secondary_eligible}</span>`
                : `<span style="color: #94a3b8; font-size: 12px;">—</span>`;
              const secScoreHtml =
                r.secondary_score !== null && r.secondary_score !== undefined
                  ? `<span class="score-pass">${Number(r.secondary_score).toFixed(2)}</span>`
                  : `<span style="color: #94a3b8; font-size: 12px;">${r.secondary_eligible === "具備資格" ? "未登分" : r.secondary_eligible === "不具資格" ? "無資格" : "—"}</span>`;
              const secResultHtml = r.secondary_result
                ? `<span class="p-badge ${r.secondary_result.startsWith("正取") ? "p-badge-success" : "p-badge-primary"}">${r.secondary_result}</span>`
                : `<span class="p-badge p-badge-gray">—</span>`;

              return `
                <tr>
                  <td style="text-align: center; color: #94a3b8; font-weight: 600;">${i + 1}</td>
                  <td>
                    <a
                      href="/admin/event/${r.event_code}"
                      style="color: #0f766e; font-weight: 700; text-decoration: none;"
                      onmouseover="this.style.textDecoration='underline'"
                      onmouseout="this.style.textDecoration='none'"
                    >${r.event_title}</a>
                    <div class="mono" style="font-size: 12px; color: #64748b;">場次代碼：${r.event_code}</div>
                  </td>
                  <td style="text-align: center;">${r.subject_code ? `<span class="p-badge p-badge-primary">${r.subject_code}</span> ` : ""}<strong>${r.subject_name || "—"}</strong></td>
                  <td class="mono" style="text-align: center; font-weight: 700; color: #334155;">${r.ticket_no || "—"}</td>
                  <td style="text-align: center;">${r.payment_status ? `<span class="p-badge p-badge-success">${r.payment_status}</span>` : "—"}</td>
                  <td style="text-align: center;">${prelimScoreHtml}</td>
                  <td style="text-align: center;">${prelimResultHtml}</td>
                  <td style="text-align: center;">${secEligibleHtml}</td>
                  <td style="text-align: center;">${secScoreHtml}</td>
                  <td style="text-align: center;">${secResultHtml}</td>
                  <td style="font-size: 12.5px; color: #475569;">${r.note || "—"}</td>
                </tr>
              `;
            })
            .join("");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadCandidateProfile();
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
