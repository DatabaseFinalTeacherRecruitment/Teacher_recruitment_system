import os
from flask import Blueprint, current_app, jsonify, redirect, render_template, request, send_from_directory, session, url_for

profile_bp = Blueprint("profile", __name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE_DIR = os.path.join(BASE_DIR, "image")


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
    # 確認身份（僅限管理員或本人瀏覽）
    if not _can_access_profile(user_id):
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
    # 確認身份（僅限管理員或本人瀏覽）
    if not _can_access_profile(user_id):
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


### 測試
def get_candidate_photo_filename_from_db(user_id: str) -> str:
    """
    從資料庫取得指定考生最新證件照的檔名（待後端實作，目前為測試用假資料）

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        str: 該考生對應的證件照檔名（例如 "image.jpeg"）；若查無照片則回傳空字串 ""。
    """
    print(f"查詢考生 #{user_id} 的證件照檔名")
    if str(user_id) != "1":
        return ""
    return "image.jpeg"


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
    filename = get_candidate_photo_filename_from_db(user_id)
    if not filename:
        return jsonify({"ok": False, "error": "查無證件照"}), 404

    response = send_from_directory(IMAGE_DIR, filename)
    response.headers["Cache-Control"] = "private, no-store"
    return response


### 測試
def get_locked_candidate_profile_from_db(event_code: str, user_id: str) -> dict:
    """
    從資料庫取得指定考生於特定甄選場次送出報名當下的鎖定履歷快照（待後端實作，目前為測試用假資料）
    後端應依 Exam_Application 鎖定之 profile_version 與 applied_at 撈取對應歷史版本資料。

    Args:
        event_code: 甄選場次代碼。
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        dict: 強制必須回傳固定格式的鎖定履歷字典（與 get_candidate_profile 結構一致，另含 locked_event_code）；
            若查無該場次報名資料則回傳空字典 {}。
    """
    print(f"查詢場次 {event_code} 考生 {user_id} 送出報名當下的鎖定履歷快照")
    if str(event_code) != "11402" or str(user_id) != "1":
        return {}

    return {
        "user_id": "1",
        "locked_event_code": str(event_code),
        "locked_event_title": "114學年度代理教師甄選（一招）",
        "locked_at": "2026-11-26 14:30:00",
        "photo_url": "/api/profile/1/photo",
        "basic": {
            "last_name": "林",
            "first_name": "雅婷",
            "full_name": "林雅婷",
            "id_number": "A223456789",
            "gender": "女",
            "birth_date": "1994-05-12",
            "military_status": "免役",
            "phone": "0912-345-678",
            "internship_school": "臺北市立第一女子高級中學",
            "email": "lin.yating@example.com",
            "mailing_address": "新北市板橋區文化路二段100號",
            "residence_address": "新北市板橋區文化路二段100號",
            "highest_education": "國立臺灣師範大學 國文研究所 (碩士)",
            "latest_experience": "新北市立板橋高級中學 (代理教師)",
        },
        "stats": {
            "application_count": 3,
            "unpaid_count": 0,
            "prelim_avg": 85.83,
            "prelim_count": 3,
            "secondary_avg": 89.83,
            "secondary_count": 3,
        },
        "pre_service_education": {
            "registered": True,
            "institution": "國立臺灣師範大學",
            "certificate_no": "(108)師職證字第12345號",
            "subject_code": "CH",
            "subject_name": "國文科",
            "has_special_ed_credits": True,
            "professional_credits": 26,
            "specialized_credits": 32,
        },
        "educations": [
            {
                "school": "國立臺灣師範大學",
                "department": "國文研究所",
                "degree": "碩士",
                "status": "畢業",
                "graduation_ym": "201806",
            },
            {
                "school": "國立臺灣師範大學",
                "department": "國文學系",
                "degree": "學士",
                "status": "畢業",
                "graduation_ym": "201606",
            },
        ],
        "certificates": [
            {
                "certificate_no": "中檢字第108012345號",
                "subject_code": "CH",
                "subject_name": "國文科",
                "issue_date": "2019-07-15",
            },
        ],
        "experiences": [
            {
                "school": "新北市立板橋高級中學",
                "title": "代理教師",
                "start_date": "2021-08-01",
                "end_date": "至今",
            },
            {
                "school": "臺北市立建國高級中學",
                "title": "兼任教師",
                "start_date": "2019-08-01",
                "end_date": "2021-07-31",
            },
        ],
        "exam_records": [
            {
                "event_code": "11402",
                "event_title": "114學年度代理教師甄選（一招）",
                "subject_code": "CH",
                "subject_name": "國文科",
                "ticket_no": "11402CH001",
                "payment_status": "已繳費",
                "prelim_score": 88.5,
                "prelim_result": "錄取複試",
                "secondary_eligible": "具備資格",
                "secondary_score": 91.0,
                "secondary_result": "正取1",
                "note": "試教台風穩健",
            },
        ],
    }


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


### 測試
def get_candidate_profile_from_db(user_id: str) -> dict:
    """
    從資料庫取得指定考生的最新個人履歷與歷次應考紀錄（待後端實作，目前為測試用假資料）

    Args:
        user_id: 考生識別代碼（使用者 ID）。

    Returns:
        dict: 強制必須回傳固定格式的個人履歷字典；若查無資料則回傳空字典 {}。
    """
    print(f"查詢考生 #{user_id} 的最新個人履歷資料")
    if str(user_id) != "1":
        return {}

    return {
        "user_id": "1",
        "photo_url": "/api/profile/1/photo",
        "basic": {
            "last_name": "林",
            "first_name": "雅婷",
            "full_name": "林雅婷",
            "id_number": "A223456789",
            "gender": "女",
            "birth_date": "1994-05-12",
            "military_status": "免役",
            "phone": "0912-345-678",
            "internship_school": "臺北市立第一女子高級中學",
            "email": "lin.yating@example.com",
            "mailing_address": "新北市板橋區文化路二段100號",
            "residence_address": "新北市板橋區文化路二段100號",
            "highest_education": "國立臺灣師範大學 國文研究所 (碩士)",
            "latest_experience": "新北市立板橋高級中學 (代理教師)",
        },
        "stats": {
            "application_count": 3,
            "unpaid_count": 0,
            "prelim_avg": 85.83,
            "prelim_count": 3,
            "secondary_avg": 89.83,
            "secondary_count": 3,
        },
        "pre_service_education": {
            "registered": True,
            "institution": "國立臺灣師範大學",
            "certificate_no": "(108)師職證字第12345號",
            "subject_code": "CH",
            "subject_name": "國文科",
            "has_special_ed_credits": True,
            "professional_credits": 26,
            "specialized_credits": 32,
        },
        "educations": [
            {
                "school": "國立臺灣師範大學",
                "department": "國文研究所",
                "degree": "碩士",
                "status": "畢業",
                "graduation_ym": "202006",
            },
            {
                "school": "國立臺灣大學",
                "department": "中國文學系",
                "degree": "學士",
                "status": "畢業",
                "graduation_ym": "201806",
            },
        ],
        "certificates": [
            {
                "subject_code": "CH",
                "subject_name": "國文科",
                "certificate_no": "中檢字第 10901234 號",
                "issue_date": "2020-08-01",
            },
        ],
        "experiences": [
            {
                "school": "新北市立板橋高級中學",
                "title": "代理教師",
                "start_date": "2021-08-01",
                "end_date": "2023-07-31",
            },
        ],
        "exam_records": [
            {
                "event_code": "11402",
                "event_title": "114學年度代理教師甄選（一招）",
                "subject_code": "CH",
                "subject_name": "國文科",
                "ticket_no": "11402CH001",
                "payment_status": "已繳費",
                "prelim_score": 88.50,
                "prelim_result": "錄取複試",
                "secondary_eligible": "具備資格",
                "secondary_score": 91.00,
                "secondary_result": "正取1",
                "note": "試教台風穩健",
            },
            {
                "event_code": "11302",
                "event_title": "113學年度第2次代理代課教師甄選",
                "subject_code": "CH",
                "subject_name": "國文科",
                "ticket_no": "11302CH0001",
                "payment_status": "已繳費",
                "prelim_score": 86.50,
                "prelim_result": "通過",
                "secondary_eligible": "具備資格",
                "secondary_score": 90.50,
                "secondary_result": "正取",
                "note": "代理教師正取第1名",
            },
            {
                "event_code": "11301",
                "event_title": "113學年度第1次正式教師甄選",
                "subject_code": "CH",
                "subject_name": "國文科",
                "ticket_no": "11301CH0001",
                "payment_status": "已繳費",
                "prelim_score": 82.50,
                "prelim_result": "通過",
                "secondary_eligible": "具備資格",
                "secondary_score": 88.00,
                "secondary_result": "備取",
                "note": "複試表現優良",
            },
        ],
    }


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


### 測試
def update_candidate_profile_to_db(user_id: str, profile_data: dict) -> dict:
    """
    將指定考生的個人履歷修改內容寫入資料庫（待後端實作，目前為測試用）

    Args:
        user_id: 考生識別代碼（使用者 ID）。
        profile_data: 包含 basic、pre_service_education、educations、certificates、experiences 之字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - updated (dict): 資料庫目前最新的個人履歷資料（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    print(f"更新考生 #{user_id} 的個人履歷資料至資料庫：{profile_data}")
    return {
        "success": True,
        "error": "",
        "updated": profile_data,
    }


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
