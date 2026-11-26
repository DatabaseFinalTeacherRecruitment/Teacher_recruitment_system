// 教師甄選系統 - 考生註冊與個人履歷表單共用格式驗證模組 (resume_validation.js)
// 透過事件委派於各欄位失焦（focusout）時即時檢查預期格式，
// 並於表單送出時統一檢核所有必填欄位與格式規則。

(function (global) {
  const CHINESE_SURNAME_RE = /^[\u4E00-\u9FFF\u3400-\u4DBF]+$/;
  const CHINESE_GIVEN_NAME_RE = /^[\u4E00-\u9FFF\u3400-\u4DBF·•・]+$/;
  const NID_RE = /^[A-Z][0-9]{9}$/;
  const PHONE_RE = /^0\d{8,9}$/;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  const YYYYMM_RE = /^\d{6}$/;
  const CREDIT_RE = /^\d{1,3}(\.\d)?$/;
  const HAS_LETTER_OR_CJK_RE = /[\u4E00-\u9FFF\u3400-\u4DBFa-zA-Z]/;
  const HAS_ALNUM_OR_CJK_RE = /[\u4E00-\u9FFF\u3400-\u4DBFa-zA-Z0-9]/;

  function getTodayStr() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function isValidDateStr(str) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(str)) return false;
    const [y, m, d] = str.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    return dt.getFullYear() === y && dt.getMonth() === m - 1 && dt.getDate() === d;
  }

  function getFieldLabel(el) {
    const group = el.closest(".form-group");
    const label = group ? group.querySelector("label") : null;
    if (!label) return "此欄位";
    return label.textContent.replace(/\s*\*\s*$/, "").trim() || "此欄位";
  }

  function ensureErrorElement(el) {
    if (el.id === "user-nid") {
      const existingById = document.getElementById("user-nid-error");
      if (existingById) return existingById;
    }
    const group = el.closest(".form-group");
    if (!group) return null;
    let errEl = group.querySelector(".field-error-msg");
    if (!errEl) {
      errEl = document.createElement("span");
      errEl.className = "field-error-msg";
      errEl.setAttribute("role", "alert");
      group.appendChild(errEl);
    }
    return errEl;
  }

  function setFieldError(el, message) {
    const errEl = ensureErrorElement(el);
    if (message) {
      el.classList.add("input-invalid");
      el.setAttribute("aria-invalid", "true");
      if (errEl) {
        errEl.textContent = message;
        errEl.classList.add("is-visible");
      }
      return false;
    }
    el.classList.remove("input-invalid");
    el.removeAttribute("aria-invalid");
    if (errEl) {
      errEl.textContent = "";
      errEl.classList.remove("is-visible");
    }
    return true;
  }

  function checkField(el, showEmptyError = false) {
    if (!el || el.disabled || el.readOnly || el.type === "hidden" || el.type === "file") {
      return "";
    }

    const isSelect = el.tagName === "SELECT";
    const isPassword = el.type === "password";
    const isNumber = el.type === "number";
    const rawVal = el.value ?? "";
    const val = isPassword ? rawVal : rawVal.trim();
    const today = getTodayStr();

    // 處理瀏覽器 <input type="number"> 輸入非數字時的 badInput 狀態
    if (isNumber && el.validity && el.validity.badInput) {
      return "格式錯誤：請輸入有效的數字（例：26 或 26.5）。";
    }

    // 身分證字號自動轉大寫並去空白
    if (el.id === "user-nid") {
      const upper = val.toUpperCase();
      if (el.value !== upper) el.value = upper;
    }

    // 電話自動去除空白與破折號以外的非預期空白
    if (el.id === "user-phone" && el.value !== val) {
      el.value = val;
    }

    // 空值判斷
    if (!val) {
      if (showEmptyError && el.required) {
        const label = getFieldLabel(el);
        return isSelect ? `請選擇${label}。` : `請輸入${label}。`;
      }
      return "";
    }

    // 1. 身分證字號
    if (el.id === "user-nid") {
      if (!NID_RE.test(el.value)) {
        return "格式錯誤：須為 1 碼英文字母加 9 碼數字（例：A123456789）。";
      }
      return "";
    }

    // 2. 中文姓氏
    if (el.id === "user-lastname") {
      if (!CHINESE_SURNAME_RE.test(val) || val.length > 20) {
        return "格式錯誤：僅限輸入中文字（不可含英文、數字或空白），最多 20 字。";
      }
      return "";
    }

    // 3. 中文名字
    if (el.id === "user-firstname") {
      if (!CHINESE_GIVEN_NAME_RE.test(val) || val.length > 30) {
        return "格式錯誤：僅限輸入中文字（不可含英文、數字或空白），最多 30 字。";
      }
      return "";
    }

    // 4. 出生年月日
    if (el.id === "user-birth") {
      if (!isValidDateStr(val) || val < "1900-01-01" || val > today) {
        return "日期錯誤：請輸入有效的出生年月日（不可晚於今日）。";
      }
      return "";
    }

    // 5. 聯絡電話 / 手機
    if (el.id === "user-phone") {
      if (!PHONE_RE.test(val)) {
        return "格式錯誤：須為純數字，手機 10 碼（例：0912345678）或含區碼市話 9～10 碼。";
      }
      return "";
    }

    // 6. 電子郵件信箱
    if (el.id === "user-email") {
      if (!EMAIL_RE.test(val) || val.length > 100) {
        return "格式錯誤：請輸入有效的電子郵件信箱（例：name@example.com）。";
      }
      return "";
    }

    // 7. 密碼（至少 8 碼、不可含空白）
    if (el.id === "reg-password") {
      if (/\s/.test(val)) {
        return "格式錯誤：密碼不可包含空白字元。";
      }
      if (val.length < 8) {
        return "格式錯誤：密碼長度須至少 8 碼。";
      }
      return "";
    }

    // 8. 再次確認密碼
    if (el.id === "reg-password-confirm") {
      const pwdEl = document.getElementById("reg-password");
      const pwdVal = pwdEl ? pwdEl.value : "";
      if (val !== pwdVal) {
        return "兩次輸入的密碼不一致，請重新確認。";
      }
      return "";
    }

    // 9. 通訊地址 / 戶籍地址
    if (el.id === "user-contact-addr" || el.id === "user-perm-addr") {
      if (val.length < 6 || val.length > 255 || !HAS_LETTER_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入完整地址（至少 6 個字元，不可為純數字）。";
      }
      return "";
    }

    // 10. 學歷 - 畢業 / 離校年月 (YYYYMM)
    if (el.classList.contains("edu-ym")) {
      if (!YYYYMM_RE.test(val)) {
        return "格式錯誤：須為 6 碼西元年月 YYYYMM（例：202006）。";
      }
      const year = Number(val.slice(0, 4));
      const month = Number(val.slice(4, 6));
      if (year < 1950 || year > 2099 || month < 1 || month > 12) {
        return "格式錯誤：年份須介於 1950～2099，月份須為 01～12（例：202006）。";
      }
      return "";
    }

    // 11. 學歷 - 學校名稱 / 就讀科系
    if (el.classList.contains("edu-school") || el.classList.contains("edu-dept")) {
      if (val.length > 100 || !HAS_LETTER_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入正確名稱（不可為純數字，最多 100 字）。";
      }
      return "";
    }

    // 12. 師培學校名稱 / 教育實習服務學校
    if (el.id === "cte-school" || el.id === "cte-intern-school") {
      if (val.length > 100 || !HAS_LETTER_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入正確學校名稱（不可為純數字，最多 100 字）。";
      }
      return "";
    }

    // 13. 修畢證明書字號 / 教師證書字號
    if (
      el.id === "cte-cert-num" ||
      el.classList.contains("cert-num") ||
      el.classList.contains("cert-no")
    ) {
      if (val.length > 50 || !HAS_ALNUM_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入有效的證書字號（最多 50 字）。";
      }
      return "";
    }

    // 14. 教育專業 / 專門課程學分 (DECIMAL(4, 1), >= 0)
    if (el.id === "cte-prof-credits" || el.id === "cte-spec-credits") {
      if (!CREDIT_RE.test(val)) {
        return "格式錯誤：須為 0 至 999.9 的非負數，最多 1 位小數（例：26 或 26.5）。";
      }
      return "";
    }

    // 15. 教師證書發證 / 核發日期
    if (el.classList.contains("cert-date")) {
      if (!isValidDateStr(val) || val < "1950-01-01" || val > today) {
        return "日期錯誤：發證日期須為有效日期且不可晚於今日。";
      }
      return "";
    }

    // 16. 學校服務經歷 - 服務學校名稱 / 職稱
    if (el.classList.contains("exp-school")) {
      if (val.length > 100 || !HAS_LETTER_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入正確學校名稱（不可為純數字，最多 100 字）。";
      }
      return "";
    }
    if (el.classList.contains("exp-title")) {
      if (val.length > 50 || !HAS_LETTER_OR_CJK_RE.test(val)) {
        return "格式錯誤：請輸入正確職稱（不可為純數字，最多 50 字）。";
      }
      return "";
    }

    // 17. 學校服務經歷 - 起聘日期 / 離職日期
    if (el.classList.contains("exp-start")) {
      if (!isValidDateStr(val) || val < "1950-01-01" || val > today) {
        return "日期錯誤：起聘日期須為有效日期且不可晚於今日。";
      }
      return "";
    }
    if (el.classList.contains("exp-end")) {
      if (!isValidDateStr(val) || val < "1950-01-01") {
        return "日期錯誤：請輸入有效的離職日期。";
      }
      const row = el.closest(".exp-row");
      const startEl = row ? row.querySelector(".exp-start") : null;
      const startVal = startEl ? startEl.value.trim() : "";
      if (startVal && isValidDateStr(startVal) && val < startVal) {
        return "日期錯誤：離職日期不可早於起聘日期。";
      }
      return "";
    }

    return "";
  }

  function validateField(el, showEmptyError = false) {
    const errorMsg = checkField(el, showEmptyError);
    return setFieldError(el, errorMsg);
  }

  function syncRelatedFields(el) {
    // 密碼變動時，若「確認密碼」已有值或正處於錯誤狀態，連動重新檢查
    if (el.id === "reg-password") {
      const confirmEl = document.getElementById("reg-password-confirm");
      if (confirmEl && (confirmEl.value || confirmEl.classList.contains("input-invalid"))) {
        validateField(confirmEl, false);
      }
    }
    // 服務經歷起聘日變動時，若離職日已有值或正處於錯誤狀態，連動重新檢查
    if (el.classList.contains("exp-start")) {
      const row = el.closest(".exp-row");
      const endEl = row ? row.querySelector(".exp-end") : null;
      if (endEl && (endEl.value || endEl.classList.contains("input-invalid"))) {
        validateField(endEl, false);
      }
    }
  }

  function attach(formEl) {
    if (!formEl || formEl.dataset.resumeValidatorAttached === "true") return;
    formEl.dataset.resumeValidatorAttached = "true";

    const birthEl = formEl.querySelector("#user-birth");
    if (birthEl && !birthEl.max) {
      birthEl.max = getTodayStr();
    }

    // 失焦（focusout 可冒泡，自動涵蓋動態新增的學歷／證書／經歷列）
    formEl.addEventListener("focusout", (e) => {
      const target = e.target;
      if (!target || !target.matches("input, select")) return;
      validateField(target, false);
      syncRelatedFields(target);
    });

    // 已標示錯誤的欄位在輸入修正時即時消除紅框與提示
    formEl.addEventListener("input", (e) => {
      const target = e.target;
      if (!target || !target.matches("input, select")) return;
      if (target.classList.contains("input-invalid")) {
        validateField(target, false);
      }
      syncRelatedFields(target);
    });

    // 日期選擇器或下拉選單變更時即時更新檢查狀態
    formEl.addEventListener("change", (e) => {
      const target = e.target;
      if (!target || !target.matches("input[type='date'], select")) return;
      validateField(target, false);
      syncRelatedFields(target);
    });
  }

  function validateForm(formEl) {
    if (!formEl) return { valid: true, firstError: "", firstInvalidEl: null };

    const fields = Array.from(formEl.querySelectorAll("input, select"));
    let firstInvalidEl = null;
    let firstError = "";

    for (const el of fields) {
      const msg = checkField(el, true);
      setFieldError(el, msg);
      if (msg && !firstInvalidEl) {
        firstInvalidEl = el;
        firstError = msg;
      }
    }

    if (firstInvalidEl) {
      firstInvalidEl.focus();
      firstInvalidEl.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    return {
      valid: !firstInvalidEl,
      firstError,
      firstInvalidEl,
    };
  }

  global.ResumeValidator = {
    attach,
    validateField,
    validateForm,
  };
})(window);
