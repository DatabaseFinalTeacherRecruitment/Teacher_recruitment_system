// 教師甄選系統 - 考生個人履歷編輯頁面邏輯 (candidate_resume_edit.js)

const editView = document.getElementById("candidate-resume-edit-view");
const editUserId = editView ? editView.dataset.userId : "";

const PHOTO_FALLBACK_SVG =
  "data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22110%22 height=%22140%22 viewBox=%220 0 110 140%22><rect width=%22110%22 height=%22140%22 fill=%22%23e2e8f0%22/><text x=%2255%22 y=%2275%22 font-size=%2214%22 text-anchor=%22middle%22 fill=%22%2394a3b8%22>2吋大頭照</text></svg>";

let subjectOptions = [
  { code: "CH", name: "國文科" },
  { code: "EN", name: "英文科" },
  { code: "MA", name: "數學科" },
  { code: "PY", name: "物理科" },
  { code: "CM", name: "化學科" },
  { code: "BI", name: "生物科" },
];

function handleAdminLogout() {
  window.location.href = "/admin_logout";
}

function buildSubjectOptionsHtml(selectedCode = "") {
  const placeholder = `<option value="">請選擇科別</option>`;
  const opts = subjectOptions
    .map(
      (s) =>
        `<option value="${s.code}" ${s.code === selectedCode ? "selected" : ""}>${s.name}（${s.code}）</option>`
    )
    .join("");
  return placeholder + opts;
}

function previewNewPhoto(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => {
    const dataUrl = e.target.result;
    const img = document.getElementById("current-user-photo");
    const hidden = document.getElementById("user-photo-data");
    if (img) img.src = dataUrl;
    if (hidden) hidden.value = dataUrl;
  };
  reader.readAsDataURL(file);
}

// 新增一筆學歷輸入列（fixedDegree 為 "高中職" 或 "學士" 時為固定必填列；其餘新增列皆必填，可移除）
function addEducationRow(item = {}, fixedDegree = null) {
  const container = document.getElementById("edu-list");
  if (!container) return;

  const isFixed = Boolean(fixedDegree);
  const degreeVal = fixedDegree || item.degree || "";
  const statusVal = item.status || "";
  const headLabel =
    fixedDegree === "高中職"
      ? "學歷 1：高中職"
      : fixedDegree === "學士"
      ? "學歷 2：大學（學士）"
      : "其他學歷";
  const removeBtnHtml = isFixed
    ? ""
    : `<button type="button" class="btn btn-outline" style="font-size: 12px; padding: 3px 10px; color: #dc2626; border-color: #fecaca;" onclick="this.closest('.edu-row').remove()">移除</button>`;

  const degreeControlHtml = isFixed
    ? `<select class="edu-degree" disabled style="background: #f1f5f9; color: #334155;" required>
         <option value="${fixedDegree}" selected>${fixedDegree}</option>
       </select>`
    : `<select class="edu-degree" required>
         <option value="" ${!degreeVal ? "selected" : ""} disabled>請選擇</option>
         <option value="高中職" ${degreeVal === "高中職" ? "selected" : ""}>高中職</option>
         <option value="副學士" ${degreeVal === "副學士" ? "selected" : ""}>副學士</option>
         <option value="學士" ${degreeVal === "學士" ? "selected" : ""}>學士</option>
         <option value="碩士" ${degreeVal === "碩士" ? "selected" : ""}>碩士</option>
         <option value="博士" ${degreeVal === "博士" ? "selected" : ""}>博士</option>
       </select>`;

  const deptPlaceholder = fixedDegree === "高中職" ? "例：普通科" : "請填寫科系全銜";

  const row = document.createElement("div");
  row.className = "multi-item-card edu-row";
  row.innerHTML = `
    <div class="multi-item-head">
      <span>${headLabel}</span>
      ${removeBtnHtml}
    </div>
    <div class="grid-3">
      <div class="form-group">
        <label class="required">學校名稱</label>
        <input type="text" class="edu-school" value="${item.school || ""}" placeholder="請填寫學校全銜" required />
      </div>
      <div class="form-group">
        <label class="required">就讀科系 / 科別</label>
        <input type="text" class="edu-dept" value="${item.department || ""}" placeholder="${deptPlaceholder}" required />
      </div>
      <div class="form-group">
        <label class="required">學歷層級</label>
        ${degreeControlHtml}
      </div>
    </div>
    <div class="grid-2" style="margin-top: 10px;">
      <div class="form-group">
        <label class="required">畢肄業狀況</label>
        <select class="edu-status" required>
          <option value="" ${!statusVal ? "selected" : ""} disabled>請選擇</option>
          <option value="畢業" ${statusVal === "畢業" ? "selected" : ""}>畢業</option>
          <option value="肄業" ${statusVal === "肄業" ? "selected" : ""}>肄業</option>
          <option value="在學" ${statusVal === "在學" ? "selected" : ""}>在學</option>
        </select>
      </div>
      <div class="form-group">
        <label class="required">畢業 / 離校年月</label>
        <input type="text" class="edu-ym" maxlength="6" inputmode="numeric" value="${item.graduation_ym || ""}" placeholder="例如：202006" required />
      </div>
    </div>
  `;
  container.appendChild(row);
}

// 新增一筆合格教師證書輸入列
function addCertRow(item = {}) {
  const container = document.getElementById("cert-list");
  if (!container) return;

  const row = document.createElement("div");
  row.className = "multi-item-card cert-row";
  row.innerHTML = `
    <div class="multi-item-head">
      <span>合格教師證書</span>
      <button type="button" class="btn btn-outline" style="font-size: 12px; padding: 3px 10px; color: #dc2626; border-color: #fecaca;" onclick="this.closest('.cert-row').remove()">移除</button>
    </div>
    <div class="grid-3">
      <div class="form-group">
        <label class="required">科別名稱</label>
        <select class="cert-subject" required>${buildSubjectOptionsHtml(item.subject_code || "")}</select>
      </div>
      <div class="form-group">
        <label class="required">教師證書字號</label>
        <input type="text" class="cert-no" value="${item.certificate_no || ""}" placeholder="例如：中檢字第 10901234 號" required />
      </div>
      <div class="form-group">
        <label class="required">核發日期</label>
        <input type="date" class="cert-date" value="${item.issue_date || ""}" required />
      </div>
    </div>
  `;
  container.appendChild(row);
}

// 新增一筆學校服務經歷輸入列
function addExpRow(item = {}) {
  const container = document.getElementById("exp-list");
  if (!container) return;

  const row = document.createElement("div");
  row.className = "multi-item-card exp-row";
  row.innerHTML = `
    <div class="multi-item-head">
      <span>學校服務經歷</span>
      <button type="button" class="btn btn-outline" style="font-size: 12px; padding: 3px 10px; color: #dc2626; border-color: #fecaca;" onclick="this.closest('.exp-row').remove()">移除</button>
    </div>
    <div class="grid-2">
      <div class="form-group">
        <label class="required">服務學校</label>
        <input type="text" class="exp-school" value="${item.school || ""}" placeholder="例如：新北市立板橋高級中學" required />
      </div>
      <div class="form-group">
        <label class="required">職稱</label>
        <input type="text" class="exp-title" value="${item.title || ""}" placeholder="例如：代理教師" required />
      </div>
    </div>
    <div class="grid-2" style="margin-top: 10px;">
      <div class="form-group">
        <label class="required">服務起始日</label>
        <input type="date" class="exp-start" value="${item.start_date || ""}" required />
      </div>
      <div class="form-group">
        <label>服務終止日（非必填，留空代表在職）</label>
        <input type="date" class="exp-end" value="${item.end_date || ""}" />
      </div>
    </div>
  `;
  container.appendChild(row);
}

// 載入科別選項與考生個人履歷資料並填入表單
async function initResumeEditForm() {
  if (!editUserId) return;

  // 嘗試載入完整招考科別清單供下拉選單使用
  try {
    const subRes = await fetch("/api/admin/get-subjects");
    const subData = await subRes.json();
    if (subData.ok && Array.isArray(subData.subjects) && subData.subjects.length > 0) {
      subjectOptions = subData.subjects;
    }
  } catch (err) {
    // 非管理員或載入失敗時使用預設科別清單
  }

  const cteSubjectEl = document.getElementById("cte-subject");
  if (cteSubjectEl) cteSubjectEl.innerHTML = buildSubjectOptionsHtml();

  const res = await fetch(`/api/profile/${encodeURIComponent(editUserId)}`);
  const data = await res.json();
  if (!data.ok) {
    alert(data.error || "無法載入考生個人履歷資料");
    return;
  }

  const p = data.profile || {};
  const photoEl = document.getElementById("current-user-photo");
  if (photoEl) {
    photoEl.src = p.photo_url || PHOTO_FALLBACK_SVG;
    photoEl.onerror = () => {
      photoEl.onerror = null;
      photoEl.src = PHOTO_FALLBACK_SVG;
    };
  }

  if (Object.keys(p).length === 0) {
    addEducationRow({}, "高中職");
    addEducationRow({}, "學士");
    return;
  }

  const b = p.basic || {};
  const pre = p.pre_service_education || {};

  // 填入基本個人資料
  document.getElementById("user-nid").value = b.id_number || "";
  document.getElementById("user-lastname").value = b.last_name || "";
  document.getElementById("user-firstname").value = b.first_name || "";
  document.getElementById("user-gender").value = b.gender || "女";
  document.getElementById("user-birth").value = b.birth_date || "";
  document.getElementById("user-military").value = b.military_status || "免役";
  document.getElementById("user-phone").value = (b.phone || "").replace(/\D/g, "");
  document.getElementById("user-email").value = b.email || "";
  document.getElementById("user-contact-addr").value = b.mailing_address || "";
  document.getElementById("user-perm-addr").value = b.residence_address || "";

  // 填入修畢師資職前教育證明書
  document.getElementById("cte-school").value = pre.institution || "";
  document.getElementById("cte-cert-num").value = pre.certificate_no || "";
  if (cteSubjectEl) cteSubjectEl.innerHTML = buildSubjectOptionsHtml(pre.subject_code || "");
  document.getElementById("cte-intern-school").value = b.internship_school || "";
  document.getElementById("cte-special").value = pre.has_special_ed_credits ? "true" : "false";
  document.getElementById("cte-prof-credits").value =
    pre.professional_credits !== undefined && pre.professional_credits !== null ? pre.professional_credits : "";
  document.getElementById("cte-spec-credits").value =
    pre.specialized_credits !== undefined && pre.specialized_credits !== null ? pre.specialized_credits : "";

  // 填入多筆學歷（固定由高中職、大學起填，後方接續碩士／博士／第二學士等）
  const rawEdus = Array.isArray(p.educations) ? p.educations.slice() : [];
  const hsIdx = rawEdus.findIndex((e) => e.degree === "高中職");
  const hsItem = hsIdx >= 0 ? rawEdus.splice(hsIdx, 1)[0] : {};
  const baIdx = rawEdus.findIndex((e) => e.degree === "學士");
  const baItem = baIdx >= 0 ? rawEdus.splice(baIdx, 1)[0] : {};

  addEducationRow(hsItem, "高中職");
  addEducationRow(baItem, "學士");
  rawEdus.forEach((item) => addEducationRow(item));

  (p.certificates || []).forEach((item) => addCertRow(item));
  (p.experiences || []).forEach((item) => addExpRow(item));
}

// 蒐集所有可修改欄位並以 JSON 送回後端更新（不含歷次應考紀錄）
async function handleResumeSave(event) {
  event.preventDefault();

  const editForm = document.getElementById("resume-edit-form");
  const editErrorBox = document.getElementById("resume-edit-error");
  if (editErrorBox) {
    editErrorBox.style.display = "none";
    editErrorBox.textContent = "";
  }

  if (window.ResumeValidator && editForm) {
    const result = window.ResumeValidator.validateForm(editForm);
    if (!result.valid) {
      if (editErrorBox) {
        editErrorBox.textContent = result.firstError || "部分欄位格式不正確或尚未填寫，請依紅色提示修正。";
        editErrorBox.style.display = "block";
      }
      return;
    }
  }

  const lastName = document.getElementById("user-lastname").value.trim();
  const firstName = document.getElementById("user-firstname").value.trim();
  const cteSubjectCode = document.getElementById("cte-subject").value;
  const cteSubjectObj = subjectOptions.find((s) => s.code === cteSubjectCode);

  const educations = Array.from(document.querySelectorAll("#edu-list .edu-row")).map((row) => ({
    school: row.querySelector(".edu-school").value.trim(),
    department: row.querySelector(".edu-dept").value.trim(),
    degree: row.querySelector(".edu-degree").value,
    status: row.querySelector(".edu-status").value,
    graduation_ym: row.querySelector(".edu-ym").value.trim(),
  }));

  const certificates = Array.from(document.querySelectorAll("#cert-list .cert-row")).map((row) => {
    const code = row.querySelector(".cert-subject").value;
    const subj = subjectOptions.find((s) => s.code === code);
    return {
      subject_code: code,
      subject_name: subj ? subj.name : "",
      certificate_no: row.querySelector(".cert-no").value.trim(),
      issue_date: row.querySelector(".cert-date").value,
    };
  });

  const experiences = Array.from(document.querySelectorAll("#exp-list .exp-row")).map((row) => ({
    school: row.querySelector(".exp-school").value.trim(),
    title: row.querySelector(".exp-title").value.trim(),
    start_date: row.querySelector(".exp-start").value,
    end_date: row.querySelector(".exp-end").value,
  }));

  const profCreditsRaw = document.getElementById("cte-prof-credits").value;
  const specCreditsRaw = document.getElementById("cte-spec-credits").value;

  const payload = {
    basic: {
      last_name: lastName,
      first_name: firstName,
      full_name: `${lastName}${firstName}`,
      id_number: document.getElementById("user-nid").value.trim(),
      gender: document.getElementById("user-gender").value,
      birth_date: document.getElementById("user-birth").value,
      military_status: document.getElementById("user-military").value,
      phone: document.getElementById("user-phone").value.trim(),
      internship_school: document.getElementById("cte-intern-school").value.trim(),
      email: document.getElementById("user-email").value.trim(),
      mailing_address: document.getElementById("user-contact-addr").value.trim(),
      residence_address: document.getElementById("user-perm-addr").value.trim(),
    },
    pre_service_education: {
      institution: document.getElementById("cte-school").value.trim(),
      certificate_no: document.getElementById("cte-cert-num").value.trim(),
      subject_code: cteSubjectCode,
      subject_name: cteSubjectObj ? cteSubjectObj.name : "",
      has_special_ed_credits: document.getElementById("cte-special").value === "true",
      professional_credits: profCreditsRaw === "" ? null : Number(profCreditsRaw),
      specialized_credits: specCreditsRaw === "" ? null : Number(specCreditsRaw),
    },
    educations,
    certificates,
    experiences,
  };

  const photoData = document.getElementById("user-photo-data").value;
  if (photoData) {
    payload.photo_data = photoData;
  }

  const res = await fetch(`/api/profile/${encodeURIComponent(editUserId)}/update`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!data.ok) {
    alert(data.error || "儲存履歷變更失敗");
    return;
  }

  alert("個人履歷變更已送出儲存！");
  window.location.href = `/profile/${encodeURIComponent(editUserId)}`;
}

document.addEventListener("DOMContentLoaded", () => {
  const editForm = document.getElementById("resume-edit-form");
  if (window.ResumeValidator && editForm) {
    window.ResumeValidator.attach(editForm);
  }
  initResumeEditForm();
});
