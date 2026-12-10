import os
from flask import Blueprint, current_app, jsonify, redirect, render_template, request, send_from_directory, session, url_for

import backend_bridge as bridge

profile_bp = Blueprint("profile", __name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE_DIR = str(bridge.DATA_DIR)  # 照片放在 data/photos，資料庫的 photo_url 為 "photos/..."


def _can_access_profile(user_id):
    """確認目前登入者為管理員，或為該筆個人資料的本人。"""
    if session.get("role") == "admin":
        return True
    current_user_id = session.get("user_id")
    return current_user_id is not None and str(current_user_id) == str(user_id)


def _login_redirect():
    """依目前啟動的應用程式（考生端或管理員端）導回對應登入頁。"""
    if "candidate_portal.candidate_login" in current_app.view_functions:
        return redirect(url_for("candidate_portal.candidate_login"))
    return redirect(url_for("auth.admin_login"))


# ==============================================================================
# GET 路由（頁面、靜態證件照與個人履歷資料查詢）
# ==============================================================================


@profile_bp.route("/profile/<user_id>", methods=["GET"])
def candidate_profile_page(user_id):
    """
    跳轉並渲染指定考生的唯讀個人履歷與歷次應考紀錄頁面（最新狀態）

    Args:
        user_id: 考生識別代碼（使用者 ID）。
    """
    # 此頁面含報名次數、未繳費次數與歷次紀錄，僅限管理員瀏覽；考生導回個人履歷編輯頁
    if session.get("role") == "candidate":
        return redirect(f"/profile/{session.get('user_id', user_id)}/edit")
    if session.get("role") != "admin":
        return _login_redirect()

    return render_template("candidate_profile.html", user_id=user_id, event_code="", is_locked=False)


@profile_bp.route("/<event_code>/locked_profile/<user_id>", methods=["GET"])
def candidate_locked_profile_page(event_code, user_id):
    """
    跳轉並渲染指定考生於特定甄選場次送出報名當下的鎖定履歷快照頁面

    Args:
        event_code: 甄選場次代碼。
        user_id: 考生識別代碼（使用者 ID）。
    """
    # 此頁面含報名次數、未繳費次數與歷次紀錄，僅限管理員瀏覽；考生導回個人履歷編輯頁
    if session.get("role") == "candidate":
        return redirect(f"/profile/{session.get('user_id', user_id)}/edit")
    if session.get("role") != "admin":
        return _login_redirect()

    return render_template("candidate_profile.html", user_id=user_id, event_code=event_code, is_locked=True)


@profile_bp.route("/profile/<user_id>/edit", methods=["GET"])
def candidate_profile_edit_page(user_id):
    """
    跳轉並渲染指定考生的個人履歷編輯頁面

    Args:
        user_id: 考生識別代碼（使用者 ID）。
    """
    # 確認身份（僅限管理員或本人編輯）
    if not _can_access_profile(user_id):
        return _login_redirect()

    return render_template("candidate_resume_edit.html", user_id=user_id)


def get_candidate_photo_filename_from_db(user_id: str, event_code: str | None = None) -> str:
    """
    從資料庫取得指定考生最新證件照的檔名（已串接資料庫，見 backend_bridge.py）

    Args:
        user_id: 考生識別代碼（使用者 ID）。
        event_code: 指定場次時，回傳該場次報名當下鎖定版本的照片。

    Returns:
        str: 該考生最新（或報名當下）證件照相對於 data/ 的路徑（例如 "photos/A123456789.jpg"）；若查無照片則回傳空字串 ""。
    """
    return bridge.get_photo_path(user_id, event_code)


@profile_bp.route("/api/profile/<user_id>/photo", methods=["GET"])
def serve_candidate_photo(user_id):
    """
    提供指定考生的證件照圖檔（僅限管理員或該考生本人存取，防止 IDOR 越權讀取）

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        通過權限檢查且查有檔案時回傳圖片（附帶 Cache-Control: private, no-store）；
        未登入回傳 401、無權限回傳 403、查無檔案回傳 404。
    """
    # 確認身份：未登入回傳 401，非管理員且非本人回傳 403
    if not session.get("role"):
        return jsonify({"ok": False, "error": "尚未登入"}), 401
    if not _can_access_profile(user_id):
        return jsonify({"ok": False, "error": "無權限存取他人證件照"}), 403

    # 由後端依 user_id 查詢實際檔名，不允許由前端直接指定檔名
    filename = get_candidate_photo_filename_from_db(user_id, request.args.get("event"))
    if not filename:
        return jsonify({"ok": False, "error": "查無證件照"}), 404

    response = send_from_directory(IMAGE_DIR, filename)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def get_locked_candidate_profile_from_db(event_code: str, user_id: str) -> dict:
    """
    從資料庫取得指定考生於特定甄選場次送出報名當下的鎖定履歷快照（已串接資料庫，見 backend_bridge.py）
    後端應依 Exam_Application 鎖定之 profile_version 與 applied_at 撈取對應歷史版本資料。

    Args:
        event_code: 甄選場次代碼。
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        dict: 強制必須回傳固定格式的鎖定履歷字典（與 get_candidate_profile 結構一致，另含 locked_event_code）；
            若查無該場次報名資料則回傳空字典 {}。
    """
    return bridge.get_locked_profile(event_code, user_id, session.get("role") == "candidate")


@profile_bp.route("/api/<event_code>/locked_profile/<user_id>", methods=["GET"])
def get_locked_candidate_profile(event_code, user_id):
    """
    取得指定考生於特定甄選場次送出報名當下的鎖定履歷快照

    Args:
        event_code: 甄選場次代碼。
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        JSON 回應，包含 ok、error 與 profile（查無資料時回傳空字典）。
    """
    # check user
    if not _can_access_profile(user_id):
        return_json = {"ok": False, "error": "未授權存取", "profile": None}
        return jsonify(return_json), 401

    # get locked profile
    profile = get_locked_candidate_profile_from_db(event_code, user_id)

    # return
    return_json = {"ok": True, "error": "", "profile": profile}
    return jsonify(return_json), 200


def get_candidate_profile_from_db(user_id: str) -> dict:
    """
    從資料庫取得指定考生的最新個人履歷與歷次應考紀錄（已串接資料庫，見 backend_bridge.py）

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        dict: 強制必須回傳固定格式的個人履歷字典；若查無資料則回傳空字典 {}。
    """
    return bridge.get_profile(user_id, session.get("role") == "candidate")


@profile_bp.route("/api/profile/<user_id>", methods=["GET"])
def get_candidate_profile(user_id):
    """
    取得指定考生的完整個人履歷與歷次甄選應考紀錄

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        JSON 回應，包含 ok、error 與 profile（非範例考生時回傳空字典，前端呈現空白模板）。
    """
    # 確認身份（僅限管理員或本人查詢）
    if not _can_access_profile(user_id):
        return_json = {"ok": False, "error": "未授權存取", "profile": {}}
        return jsonify(return_json), 401

    # 查詢資料庫
    profile = get_candidate_profile_from_db(user_id)

    # return
    return_json = {"ok": True, "error": "", "profile": profile}
    return jsonify(return_json), 200


# ==============================================================================
# POST 路由（個人履歷資料修改與更新）
# ==============================================================================


def update_candidate_profile_to_db(user_id: str, profile_data: dict) -> dict:
    """
    將指定考生的個人履歷修改內容寫入資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        user_id: 考生識別代碼（使用者 ID）。
        profile_data: 包含 basic、pre_service_education、educations、certificates、experiences 之字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - updated (dict): 資料庫目前最新的個人履歷資料（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_profile(user_id, profile_data, session.get("role") == "candidate")


@profile_bp.route("/api/profile/<user_id>/update", methods=["POST"])
def update_candidate_profile(user_id):
    """
    更新指定考生的個人履歷資料（含基本資料、職前教育、學歷、教師證書與服務經歷；不含歷次應考紀錄）

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Request JSON:
        包含 basic、pre_service_education、educations、certificates、experiences 之字典。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 updated（最新的個人履歷資料字典）。
    """
    # 確認身份（僅限管理員或本人修改）
    if not _can_access_profile(user_id):
        return_json = {"ok": False, "error": "未授權存取", "updated": {}}
        return jsonify(return_json), 401

    # 獲取修改的個人履歷資料
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {"ok": False, "error": "缺少個人履歷修改資料", "updated": {}}
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_candidate_profile_to_db(user_id, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "updated": result["updated"],
    }
    return jsonify(return_json), (200 if result["success"] else 500)
