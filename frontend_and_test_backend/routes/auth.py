from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

auth_bp = Blueprint("auth", __name__)


def redirect_by_role():
    """依目前 Session 角色導向對應首頁或登入頁。"""
    if session.get("role") == "admin":
        return redirect(url_for("auth.admin_home"))
    return redirect(url_for("auth.admin_login"))


# ==============================================================================
# GET 路由（頁面導向與登出）
# ==============================================================================


@auth_bp.route("/", methods=["GET"])
def index():
    """系統首頁：依目前登入身分自動導向。"""
    return redirect_by_role()


@auth_bp.route("/admin_home", methods=["GET"])
def admin_home():
    """
    渲染管理員後台主頁

    Returns:
        已登入管理員回傳 admin_home.html；否則導回登入頁。
    """
    # 確認身份
    if session.get("role") != "admin":
        return redirect(url_for("auth.admin_login"))

    return render_template("admin_home.html")


@auth_bp.route("/admin_logout", methods=["GET"])
def admin_logout():
    """清除目前登入 Session 並導回管理員登入頁。"""
    session.clear()
    return redirect(url_for("auth.admin_login"))


# ==============================================================================
# GET / POST 路由（管理員登入驗證）
# ==============================================================================

### 測試
def admin_login_check_from_db(username: str, password: str) -> dict:
    """
    驗證管理員帳號密碼（待後端實作，目前為測試用假資料）

    Args:
        username: 管理員帳號。
        password: 管理員密碼。

    Returns:
        dict: 包含 success（bool）與 username（str）的驗證結果字典。
            驗證成功回傳 {"success": True, "username": 管理員名稱}；
            驗證失敗回傳 {"success": False, "username": ""}。
    """
    print(f"管理員嘗試登入：username={username}, password={password}")

    if username == "qwer" and password == "qwer":
        print(f"管理員登入成功：{username}")
        return {"success": True, "username": username}
    else:
        print(f"管理員登入失敗：{username}")
        return {"success": False, "username": ""}


@auth_bp.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    """
    處理管理員登入頁面顯示與帳號密碼驗證

    Request JSON (POST):
        username: 管理員帳號。
        password: 管理員密碼。

    Returns:
        GET: 若已登入則依角色導向，否則渲染 admin_login.html。
        POST: JSON 回應，包含 ok、error 與 redirect_url。
    """
    # 若尚未登入
    if request.method == "POST":
        # 獲取輸入的登入帳號與密碼
        data = request.get_json(silent=True) or request.form
        username = (data.get("username") or "").strip()
        password = (data.get("password") or "").strip()

        # early return if nothing
        if not username or not password:
            return_json = {
                "ok": False,
                "error": "請輸入帳號與密碼。",
                "redirect_url": None,
            }
            return jsonify(return_json), 400

        # 呼叫驗證函式確認身分
        result = admin_login_check_from_db(username, password)

        # 回傳
        if result["success"]:
            session["role"] = "admin"
            session["username"] = result["username"]
            return_json = {
                "ok": True,
                "error": "",
                "redirect_url": url_for("auth.admin_home"),
            }
            return jsonify(return_json), 200
        else:
            return_json = {
                "ok": False,
                "error": "帳號或密碼錯誤，請重新輸入。",
                "redirect_url": None,
            }
            return jsonify(return_json), 401

    # 若已登入則直接依角色導向
    if session.get("role"):
        return redirect_by_role()

    return render_template("admin_login.html")
