// 教師甄選系統 - 管理員登入邏輯 (admin_login.js)

const adminForm = document.getElementById("admin-login-form");
const adminUserInput = document.getElementById("admin-user");
const adminPwdInput = document.getElementById("admin-pwd");
const btnAdminSubmit = document.getElementById("btn-admin-submit");
const togglePwdBtn = document.getElementById("toggle-pwd-btn");
const eyeIcon = document.getElementById("eye-icon");
const loginErrorBox = document.getElementById("login-error");

// 眼睛圖示的 SVG 路徑常數 (睜眼 / 閉眼)
const EYE_OPEN_SVG = `
  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
  <circle cx="12" cy="12" r="3"></circle>
`;
const EYE_CLOSED_SVG = `
  <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path>
  <line x1="1" y1="1" x2="23" y2="23"></line>
`;

// 切換密碼顯示與隱藏
function togglePasswordVisibility() {
  if (!adminPwdInput || !eyeIcon || !togglePwdBtn) return;

  if (adminPwdInput.type === "password") {
    adminPwdInput.type = "text";
    togglePwdBtn.title = "隱藏密碼";
    togglePwdBtn.setAttribute("aria-label", "隱藏密碼");
    eyeIcon.innerHTML = EYE_CLOSED_SVG;
  } else {
    adminPwdInput.type = "password";
    togglePwdBtn.title = "查看密碼";
    togglePwdBtn.setAttribute("aria-label", "查看密碼");
    eyeIcon.innerHTML = EYE_OPEN_SVG;
  }
}

// 檢查帳號密碼是否皆已填寫，控制登入按鈕狀態
function checkAdminForm() {
  if (!adminUserInput || !adminPwdInput || !btnAdminSubmit) return;
  const user = adminUserInput.value.trim(); // 去除前後空白
  const pwd = adminPwdInput.value.trim(); // 去除前後空白

  if (user === "" || pwd === "") {
    btnAdminSubmit.disabled = true;
    btnAdminSubmit.innerHTML = "請輸入帳號與密碼";
  } else {
    btnAdminSubmit.disabled = false;
    btnAdminSubmit.innerHTML = "登入";
  }
}

// 送出登入表單，透過 POST 請求傳給後端驗證
if (adminForm) {
  adminForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const username = adminUserInput.value.trim(); // 去除前後空白
    const password = adminPwdInput.value.trim(); // 去除前後空白
    loginErrorBox.style.display = "none";
    loginErrorBox.textContent = "";

    const res = await fetch("/admin_login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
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

// 頁面載入後綁定輸入監聽並初始化按鈕狀態
document.addEventListener("DOMContentLoaded", () => {
  if (adminUserInput) adminUserInput.addEventListener("input", checkAdminForm);
  if (adminPwdInput) adminPwdInput.addEventListener("input", checkAdminForm);

  checkAdminForm();
});
