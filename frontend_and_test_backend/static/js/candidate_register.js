// 教師甄選系統 - 考生註冊與完整履歷建立邏輯 (candidate_register.js)

const regForm = document.getElementById("candidate-register-form");
const regErrorBox = document.getElementById("register-error");

const PHOTO_FALLBACK_SVG =
  "data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%22110%22 height=%22140%22 viewBox=%220 0 110 140%22><rect width=%22110%22 height=%22140%22 fill=%22%23e2e8f0%22/><text x=%2255%22 y=%2275%22 font-size=%2214%22 text-anchor=%22middle%22 fill=%22%2394a3b8%22>2吋大頭照</text></svg>";

let subjectOptions = [
  { code: "CH", name: "國文科" },
  { code: "EN", name: "英文科" },
  { code: "MA", name: "數學科" },
  { code: "CM", name: "化學科" },
  { code: "PY", name: "物理科" },
  { code: "BI", name: "生物科" },
];

function buildSubjectOptionsHtml(selectedCode = "") {
  const opts = subjectOptions
    .slice()
    .sort((a, b) => a.code.localeCompare(b.code))
    .map((s) => `<option value="${s.code}" ${s.code === selectedCode ? "selected" : ""}>${s.code} - ${s.name}</option>`)
    .join("");
  return `<option value="">-- 請選擇科別 --</option>${opts}`;
}

function previewRegisterPhoto(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => {
    const dataUrl = e.target.result;
    const imgEl = document.getElementById("current-user-photo");
    if (imgEl) imgEl.src = dataUrl;
    const hiddenEl = document.getElementById("user-photo-data");
    if (hiddenEl) hiddenEl.value = dataUrl;
  };
  reader.readAsDataURL(file);
}

// 新增學歷列（fixedDegree 為 "高中職" 或 "學士" 時為固定必填列；其餘新增列皆必填，可移除）
function addRegisterEducationRow(fixedDegree = null) {
  const container = document.getElementById("edu-list");
  if (!container) return;

  const isFixed = Boolean(fixedDegree);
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
         <option value="" selected disabled>請選擇</option>
         <option value="高中職">高中職</option>
         <option value="副學士">副學士</option>
         <option value="學士">學士</option>
         <option value="碩士">碩士</option>
         <option value="博士">博士</option>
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
        <input type="text" class="edu-school" placeholder="請填寫學校全銜" required />
      </div>
      <div class="form-group">
        <label class="required">就讀科系 / 科別</label>
        <input type="text" class="edu-dept" placeholder="${deptPlaceholder}" required />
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
          <option value="" selected disabled>請選擇</option>
          <option value="畢業">畢業</option>
          <option value="肄業">肄業</option>
          <option value="在學">在學</option>
        </select>
      </div>
      <div class="form-group">
        <label class="required">畢業 / 離校年月</label>
        <input type="text" class="edu-ym" maxlength="6" inputmode="numeric" placeholder="例如：202006" required />
      </div>
    </div>
  `;
  container.appendChild(row);
}

function addRegisterCertRow() {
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
        <select class="cert-subject" required>${buildSubjectOptionsHtml()}</select>
      </div>
      <div class="form-group">
        <label class="required">教師證書字號</label>
        <input type="text" class="cert-num" placeholder="例如：中檢字第108012345號" required />
      </div>
      <div class="form-group">
        <label class="required">發證日期</label>
        <input type="date" class="cert-date" required />
      </div>
    </div>
  `;
  container.appendChild(row);
}

function addRegisterExpRow() {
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
        <label class="required">服務學校名稱</label>
        <input type="text" class="exp-school" placeholder="例如：新北市立板橋高級中學" required />
      </div>
      <div class="form-group">
        <label class="required">職稱</label>
        <input type="text" class="exp-title" placeholder="例如：代理教師" required />
      </div>
    </div>
    <div class="grid-2" style="margin-top: 10px;">
      <div class="form-group">
        <label class="required">起聘日期</label>
        <input type="date" class="exp-start" required />
      </div>
      <div class="form-group">
        <label>離職日期（非必填，留空代表在職）</label>
        <input type="date" class="exp-end" />
      </div>
    </div>
  `;
  container.appendChild(row);
}

if (regForm) {
  regForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    regErrorBox.style.display = "none";
    regErrorBox.textContent = "";

    const showRegError = (msg) => {
      regErrorBox.textContent = msg;
      regErrorBox.style.display = "block";
      regErrorBox.scrollIntoView({ behavior: "smooth", block: "center" });
    };

    if (window.ResumeValidator) {
      const result = window.ResumeValidator.validateForm(regForm);
      if (!result.valid) {
        showRegError(result.firstError || "部分欄位格式不正確或尚未填寫，請依紅色提示修正。");
        return;
      }
    }

    const id_number = document.getElementById("user-nid").value.trim().toUpperCase();
    const password = document.getElementById("reg-password").value.trim();

    const educations = Array.from(document.querySelectorAll("#edu-list .edu-row"))
      .map((row) => ({
        school: row.querySelector(".edu-school").value.trim(),
        department: row.querySelector(".edu-dept").value.trim(),
        degree: row.querySelector(".edu-degree").value,
        status: row.querySelector(".edu-status").value,
        graduation_ym: row.querySelector(".edu-ym").value.trim(),
      }))
      .filter((item) => item.school || item.department);

    const certificates = Array.from(document.querySelectorAll("#cert-list .cert-row"))
      .map((row) => ({
        subject_code: row.querySelector(".cert-subject").value,
        certificate_no: row.querySelector(".cert-num").value.trim(),
        issue_date: row.querySelector(".cert-date").value,
      }))
      .filter((item) => item.subject_code || item.certificate_no);

    const experiences = Array.from(document.querySelectorAll("#exp-list .exp-row"))
      .map((row) => ({
        school_name: row.querySelector(".exp-school").value.trim(),
        job_title: row.querySelector(".exp-title").value.trim(),
        start_date: row.querySelector(".exp-start").value,
        end_date: row.querySelector(".exp-end").value,
      }))
      .filter((item) => item.school_name || item.job_title);

    const payload = {
      id_number,
      password,
      photo_data: document.getElementById("user-photo-data").value || "",
      basic: {
        id_number,
        last_name: document.getElementById("user-lastname").value.trim(),
        first_name: document.getElementById("user-firstname").value.trim(),
        gender: document.getElementById("user-gender").value,
        birth_date: document.getElementById("user-birth").value,
        military_status: document.getElementById("user-military").value,
        phone: document.getElementById("user-phone").value.trim(),
        email: document.getElementById("user-email").value.trim(),
        mailing_address: document.getElementById("user-contact-addr").value.trim(),
        residence_address: document.getElementById("user-perm-addr").value.trim(),
        internship_school: document.getElementById("cte-intern-school").value.trim(),
      },
      pre_service_education: {
        institution: document.getElementById("cte-school").value.trim(),
        certificate_no: document.getElementById("cte-cert-num").value.trim(),
        subject_code: document.getElementById("cte-subject").value,
        has_special_ed_credits: document.getElementById("cte-special").value === "true",
        professional_credits: document.getElementById("cte-prof-credits").value
          ? Number(document.getElementById("cte-prof-credits").value)
          : null,
        specialized_credits: document.getElementById("cte-spec-credits").value
          ? Number(document.getElementById("cte-spec-credits").value)
          : null,
      },
      educations,
      certificates,
      experiences,
    };

    const res = await fetch("/candidate_register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const data = await res.json();
    if (data.ok) {
      alert("註冊完成！請使用您的身分證字號與密碼登入。");
      window.location.href = data.redirect_url || "/candidate_login";
    } else {
      showRegError(data.error || "註冊失敗");
    }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  const imgEl = document.getElementById("current-user-photo");
  if (imgEl) imgEl.src = PHOTO_FALLBACK_SVG;

  // 掛載全表單失焦格式檢查與送出檢核（涵蓋所有欄位與動態新增列）
  if (window.ResumeValidator && regForm) {
    window.ResumeValidator.attach(regForm);
  }

  try {
    const res = await fetch("/api/subjects");
    const data = await res.json();
    if (data.ok && Array.isArray(data.subjects) && data.subjects.length > 0) {
      subjectOptions = data.subjects;
    }
  } catch (err) {
    // 載入失敗時使用預設科別清單
  }

  const cteSubjectEl = document.getElementById("cte-subject");
  if (cteSubjectEl) cteSubjectEl.innerHTML = buildSubjectOptionsHtml();

  // 預設建立前兩筆必填學歷：高中職、大學
  addRegisterEducationRow("高中職");
  addRegisterEducationRow("學士");
});
