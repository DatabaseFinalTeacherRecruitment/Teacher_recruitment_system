// 教師甄選系統 - 考生登入邏輯 (candidate_login.js)

const candForm = document.getElementById("candidate-login-form");
const candIdInput = document.getElementById("candidate-id");
const candPwdInput = document.getElementById("candidate-pwd");
const btnCandSubmit = document.getElementById("btn-candidate-submit");
const togglePwdBtn = document.getElementById("toggle-pwd-btn");
const eyeIcon = document.getElementById("eye-icon");
const loginErrorBox = document.getElementById("login-error");

const EYE_OPEN_SVG = `
  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
  <circle cx="12" cy="12" r="3"></circle>
`;
const EYE_CLOSED_SVG = `
  <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path>
  <line x1="1" y1="1" x2="23" y2="23"></line>
`;

function toggleCandidatePasswordVisibility() {
  if (!candPwdInput || !eyeIcon || !togglePwdBtn) return;

  if (candPwdInput.type === "password") {
    candPwdInput.type = "text";
    togglePwdBtn.title = "隱藏密碼";
    togglePwdBtn.setAttribute("aria-label", "隱藏密碼");
    eyeIcon.innerHTML = EYE_CLOSED_SVG;
  } else {
    candPwdInput.type = "password";
    togglePwdBtn.title = "查看密碼";
    togglePwdBtn.setAttribute("aria-label", "查看密碼");
    eyeIcon.innerHTML = EYE_OPEN_SVG;
  }
}

function checkCandidateForm() {
  if (!candIdInput || !candPwdInput || !btnCandSubmit) return;
  const idVal = candIdInput.value.trim();
  const pwdVal = candPwdInput.value.trim();

  if (idVal === "" || pwdVal === "") {
    btnCandSubmit.disabled = true;
    btnCandSubmit.innerHTML = "請輸入帳號與密碼";
  } else {
    btnCandSubmit.disabled = false;
    btnCandSubmit.innerHTML = "登入";
  }
}

if (candForm) {
  candForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id_number = candIdInput.value.trim().toUpperCase();
    const password = candPwdInput.value.trim();
    loginErrorBox.style.display = "none";
    loginErrorBox.textContent = "";

    const res = await fetch("/candidate_login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id_number, password }),
    });

    const data = await res.json();
    if (data.ok) {
      window.location.href = data.redirect_url;
    } else {
      loginErrorBox.textContent = data.error || "登入失敗";
      loginErrorBox.style.display = "block";
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  if (candIdInput) candIdInput.addEventListener("input", checkCandidateForm);
  if (candPwdInput) candPwdInput.addEventListener("input", checkCandidateForm);
  checkCandidateForm();
});
