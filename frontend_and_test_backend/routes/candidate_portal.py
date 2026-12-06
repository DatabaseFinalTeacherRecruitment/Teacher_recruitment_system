from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from routes.profile import get_candidate_profile_from_db
from school_config import PAYMENT_ACCOUNT_NAME, PAYMENT_BANK_ACCOUNT, PAYMENT_BANK_NAME

candidate_portal_bp = Blueprint("candidate_portal", __name__)


def redirect_by_candidate_role():
    """依目前 Session 身分導向考生主頁或考生登入頁。"""
    if session.get("role") == "candidate":
        return redirect(url_for("candidate_portal.candidate_home"))
    return redirect(url_for("candidate_portal.candidate_login"))


# ==============================================================================
# GET 路由（考生頁面導向、登出與主頁／報名頁）
# ==============================================================================


@candidate_portal_bp.route("/", methods=["GET"])
def index():
    """考生端系統首頁：依目前登入身分自動導向。"""
    return redirect_by_candidate_role()


@candidate_portal_bp.route("/candidate_home", methods=["GET"])
def candidate_home():
    """渲染考生服務主頁（進行中之甄選場次、報名入口與成績／准考證查詢）。"""
    # 確認身份
    if session.get("role") != "candidate":
        return redirect(url_for("candidate_portal.candidate_login"))

    return render_template("candidate_home.html")


@candidate_portal_bp.route("/candidate_logout", methods=["GET"])
def candidate_logout():
    """清除目前登入 Session 並導回考生登入頁。"""
    session.clear()
    return redirect(url_for("candidate_portal.candidate_login"))


@candidate_portal_bp.route("/candidate/apply/<event_code>", methods=["GET"])
def candidate_apply_page(event_code):
    """
    渲染指定甄選場次的登記報名頁面

    Args:
        event_code: 場次代碼。
    """
    # 確認身份
    if session.get("role") != "candidate":
        return redirect(url_for("candidate_portal.candidate_login"))

    return render_template("candidate_apply.html", event_code=event_code)


# ==============================================================================
# GET / POST 路由（考生登入與註冊）
# ==============================================================================


### 測試
def candidate_login_check_from_db(id_number: str, password: str) -> dict:
    """
    驗證考生帳號密碼（待後端實作，目前為測試用假資料）

    Args:
        id_number: 考生身分證字號（登入帳號，自動轉大寫）。
        password: 登入密碼。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典：
            - success (bool): 驗證是否成功（True / False）。
            - user_id (str): 驗證成功回傳考生 user_id；失敗為 ""。
            - name (str): 驗證成功回傳考生姓名；失敗為 ""。
            - id_number (str): 驗證成功回傳身分證字號；失敗為 ""。
    """
    print(f"考生嘗試登入：id_number={id_number}")
    if (id_number in ("A223456789", "QWER")) and password == "qwer":
        print(f"考生登入成功：{id_number}")
        return {
            "success": True,
            "user_id": "1",
            "name": "林雅婷",
            "id_number": "A223456789",
        }
    print(f"考生登入失敗：{id_number}")
    return {
        "success": False,
        "user_id": "",
        "name": "",
        "id_number": "",
    }


@candidate_portal_bp.route("/candidate_login", methods=["GET", "POST"])
def candidate_login():
    """
    處理考生登入頁面顯示與帳號密碼驗證

    Request JSON (POST):
        id_number: 身分證字號（登入帳號）。
        password: 密碼。

    Returns:
        GET: 若已登入則導向考生主頁，否則渲染 candidate_login.html。
        POST: JSON 回應，包含 ok、error 與 redirect_url。
    """
    if request.method == "POST":
        # 獲取輸入的登入帳號與密碼
        data = request.get_json(silent=True) or request.form
        id_number = (data.get("id_number") or "").strip().upper()
        password = (data.get("password") or "").strip()
        if not id_number or not password:
            return_json = {
                "ok": False,
                "error": "請輸入身分證字號與密碼。",
                "redirect_url": None,
            }
            return jsonify(return_json), 400

        # 呼叫資料庫驗證函式確認身分
        result = candidate_login_check_from_db(id_number, password)

        # return
        if result["success"]:
            session["role"] = "candidate"
            session["user_id"] = result["user_id"]
            session["candidate_name"] = result["name"]
            session["id_number"] = result["id_number"]
            return_json = {
                "ok": True,
                "error": "",
                "redirect_url": url_for("candidate_portal.candidate_home"),
            }
            return jsonify(return_json), 200
        else:
            return_json = {
                "ok": False,
                "error": "帳號或密碼錯誤，請重新輸入。",
                "redirect_url": None,
            }
            return jsonify(return_json), 401

    if session.get("role") == "candidate":
        return redirect_by_candidate_role()

    return render_template("candidate_login.html")


### 測試
def register_candidate_to_db(payload: dict) -> dict:
    """
    將新註冊考生的帳號與初始履歷寫入資料庫（待後端實作，目前為測試用）

    Args:
        payload: 包含 id_number、password、basic、pre_service_education、
            educations、certificates、experiences 之字典。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典：
            - success (bool): 註冊是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - user_id (str): 新建考生的 user_id；失敗為 ""。
            - name (str): 考生姓名；失敗為 ""。
    """
    id_number = payload.get("id_number", "")
    full_name = f"{payload.get('basic', {}).get('last_name', '')}{payload.get('basic', {}).get('first_name', '')}"
    print(f"註冊新考生至資料庫：id_number={id_number}, name={full_name}")

    if id_number == "A223456789":
        return {
            "success": False,
            "error": "此身分證字號已註冊，請直接登入。",
            "user_id": "",
            "name": "",
        }

    return {
        "success": True,
        "error": "",
        "user_id": "1",
        "name": full_name or "新註冊考生",
    }


@candidate_portal_bp.route("/candidate_register", methods=["GET", "POST"])
def candidate_register():
    """
    處理考生註冊頁面顯示與註冊資料送出

    Returns:
        GET: 渲染 candidate_register.html。
        POST: JSON 回應，包含 ok、error 與 redirect_url。
    """
    if request.method == "POST":
        # 獲取註冊資料並基本檢查
        data = request.get_json(silent=True) or {}
        id_number = (data.get("id_number") or "").strip().upper()
        password = (data.get("password") or "").strip()
        basic = data.get("basic") or {}
        if not id_number or not password or not basic.get("last_name") or not basic.get("first_name"):
            return_json = {
                "ok": False,
                "error": "請完整填寫身分證字號、密碼與姓名。",
                "redirect_url": None,
            }
            return jsonify(return_json), 400

        if len(password) < 8:
            return_json = {
                "ok": False,
                "error": "密碼長度須至少 8 碼。",
                "redirect_url": None,
            }
            return jsonify(return_json), 400

        data["id_number"] = id_number

        # 呼叫資料庫寫入函式
        result = register_candidate_to_db(data)

        # return（完成註冊後導回登入頁，不自動登入）
        if result["success"]:
            return_json = {
                "ok": True,
                "error": "",
                "redirect_url": url_for("candidate_portal.candidate_login"),
            }
            return jsonify(return_json), 200
        else:
            return_json = {
                "ok": False,
                "error": result["error"],
                "redirect_url": None,
            }
            return jsonify(return_json), 400

    if session.get("role") == "candidate":
        return redirect_by_candidate_role()

    return render_template("candidate_register.html")


# ==============================================================================
# GET / POST API 路由（考生查詢開放場次、報名登記與成績／准考證查詢）
# ==============================================================================


### 測試
def get_open_events_for_candidate_from_db(user_id: str) -> list:
    """
    從資料庫取得目前開放報名中之甄選場次與該考生是否已登記（待後端實作，目前為測試用假資料）

    Args:
        user_id: 考生 user_id。

    Returns:
        list[dict]: 強制必須回傳固定格式的開放報名場次列表，每筆包含 code、title、type、
            eligibility、fee、subjects、reg_start、reg_end、prelim_date、retest_date、
            has_applied；查無開放場次時回傳空列表 []。
    """
    print(f"查詢考生 #{user_id} 可見的開放報名中甄選場次")
    return [
        {
            "code": "11402",
            "title": "114學年度代理教師甄選（一招）",
            "type": "代理代課一招",
            "eligibility": "持有該科教師證書者",
            "fee": 500,
            "subjects": {"國文科": 1, "化學科": 1, "數學科": 1},
            "reg_start": "2026-11-25 09:00",
            "reg_end": "2026-12-05 17:00",
            "prelim_date": "2026-12-12",
            "retest_date": "2026-12-19",
            "has_applied": True,
        },
        {
            "code": "11403",
            "title": "114學年度代理教師甄選（二招）",
            "type": "代理代課二招",
            "eligibility": "修畢師資職前教育課程者",
            "fee": 500,
            "subjects": {"化學科": 1, "英文科": 2, "數學科": 1},
            "reg_start": "2026-11-20 09:00",
            "reg_end": "2026-12-20 17:00",
            "prelim_date": "2026-12-26",
            "retest_date": "2027-01-03",
            "has_applied": False,
        },
    ]


@candidate_portal_bp.route("/api/candidate/get-events", methods=["GET"])
def get_candidate_events():
    """取得考生主頁「開放報名的場次」列表與是否已登記狀態。"""
    # 確認身份
    if session.get("role") != "candidate":
        return jsonify({"ok": False, "error": "未授權存取", "events": []}), 401

    # 查詢資料庫
    events = get_open_events_for_candidate_from_db(session.get("user_id", ""))

    # return
    return jsonify({"ok": True, "error": "", "events": events}), 200


### 測試
def get_candidate_applied_events_from_db(user_id: str) -> list:
    """
    從資料庫取得指定考生所有已報名的甄選場次、准考證與成績結果（待後端實作，目前為測試用假資料）
    後端應依各場次的開放查詢開關與時間，決定回傳實際數值或「尚未開放查詢」。

    Args:
        user_id: 考生 user_id。

    Returns:
        list[dict]: 強制必須回傳固定格式的已報名場次列表，每筆包含 event_code、event_title、
            subject_name、ticket_no、prelim_score、prelim_result、secondary_score、
            secondary_result、remarks、is_ongoing（True 為進行中場次，False 為過去場次）；
            查無報名紀錄時回傳空列表 []。
    """
    print(f"查詢考生 #{user_id} 所有已報名的甄選場次與成績結果")
    return [
        {
            "event_code": "11402",
            "event_title": "114學年度代理教師甄選（一招）",
            "subject_name": "國文科",
            "ticket_no": "11402CH001",
            "prelim_score": "88.50",
            "prelim_result": "錄取複試",
            "secondary_score": "尚未開放查詢",
            "secondary_result": "尚未開放查詢",
            "remarks": "試教台風穩健",
            "is_ongoing": True,
        },
        {
            "event_code": "11301",
            "event_title": "113學年度第1次正式教師甄選",
            "subject_name": "國文科",
            "ticket_no": "11301CH0001",
            "prelim_score": "82.50",
            "prelim_result": "通過",
            "secondary_score": "88.00",
            "secondary_result": "備取",
            "remarks": "複試表現優良",
            "is_ongoing": False,
        },
    ]


@candidate_portal_bp.route("/api/candidate/get-applied-events", methods=["GET"])
def get_candidate_applied_events():
    """取得考生所有已報名的甄選場次與開放查詢的成績結果。"""
    # 確認身份
    if session.get("role") != "candidate":
        return jsonify({"ok": False, "error": "未授權存取", "applied_events": []}), 401

    # 查詢資料庫
    applied_events = get_candidate_applied_events_from_db(session.get("user_id", ""))

    # return
    return jsonify({"ok": True, "error": "", "applied_events": applied_events}), 200


### 測試
def get_candidate_payment_info_from_db(event_code: str, user_id: str) -> dict:
    """
    從資料庫取得指定考生於該場次的報名費用與報名代號（待後端實作，目前為測試用假資料）

    Args:
        event_code: 場次代碼。
        user_id: 考生 user_id。

    Returns:
        dict: 強制必須回傳固定格式的字典，包含以下鍵值：
            - event_title (str): 場次名稱。
            - fee (int): 報名費用（來自 Exam_Session.registration_fee）。
            - application_id (str): 報名代號／匯款備註代號（來自 Exam_Application.application_id）。
            查無該考生於此場次的報名紀錄時回傳空字典 {}。
    """
    print(f"查詢考生 #{user_id} 於場次 {event_code} 的繳費資訊")
    mock_map = {
        "11402": {
            "event_title": "114學年度代理教師甄選（一招）",
            "fee": 500,
            "application_id": "1202",
        },
        "11301": {
            "event_title": "113學年度第1次正式教師甄選",
            "fee": 800,
            "application_id": "569",
        },
    }
    return mock_map.get(str(event_code), {})


@candidate_portal_bp.route("/api/candidate/get-payment-info/<event_code>", methods=["GET"])
def get_candidate_payment_info(event_code):
    """取得考生指定已報名場次的繳費資訊（合併 school_config 固定專戶與資料庫報名費用／代號）。"""
    # 確認身份
    if session.get("role") != "candidate":
        return jsonify({"ok": False, "error": "未授權存取", "data": {}}), 401

    # 查詢資料庫
    info = get_candidate_payment_info_from_db(event_code, session.get("user_id", ""))
    if not info:
        return jsonify({"ok": False, "error": f"查無場次代碼 {event_code} 的報名繳費資訊。", "data": {}}), 404

    # 合併全校共用收款專戶設定
    payment_data = {
        "event_title": info.get("event_title", ""),
        "bank_name": PAYMENT_BANK_NAME,
        "bank_account": PAYMENT_BANK_ACCOUNT,
        "account_name": PAYMENT_ACCOUNT_NAME,
        "fee": info.get("fee", 0),
        "application_id": str(info.get("application_id", "")),
    }
    return jsonify({"ok": True, "error": "", "data": payment_data}), 200


### 測試
def get_event_apply_info_from_db(event_code: str, user_id: str) -> dict:
    """
    從資料庫取得指定場次的報名設定資訊與該考生目前履歷預覽（待後端實作，目前為測試用假資料）

    Args:
        event_code: 場次代碼。
        user_id: 考生 user_id。

    Returns:
        dict: 強制必須回傳固定格式的字典，包含 event（場次資訊、門檻布林值、招考科別、匯款資訊）
            與 profile（考生目前最新履歷供送出前預覽）；查無可報名場次時回傳空字典 {}。
    """
    print(f"查詢考生 #{user_id} 欲報名場次 {event_code} 的報名設定與履歷預覽")
    if str(event_code) not in ("11402", "11403"):
        return {}

    is_second = str(event_code) == "11403"
    event = {
        "code": str(event_code),
        "title": "114學年度代理教師甄選（二招）" if is_second else "114學年度代理教師甄選（一招）",
        "type": "代理代課二招" if is_second else "代理代課一招",
        "fee": 500,
        "require_teaching_cert": not is_second,
        "require_cte": is_second,
        "require_bachelor": True,
        "bank_name": "臺灣銀行 (004) 臺大分行",
        "bank_account": "012-345-67890123",
        "account_name": "臺大高級中學試務專戶",
        "subjects": (
            [
                {"code": "CM", "name": "化學科", "quota": 1},
                {"code": "EN", "name": "英文科", "quota": 2},
                {"code": "MA", "name": "數學科", "quota": 1},
            ]
            if is_second
            else [
                {"code": "CH", "name": "國文科", "quota": 1},
                {"code": "CM", "name": "化學科", "quota": 1},
                {"code": "MA", "name": "數學科", "quota": 1},
            ]
        ),
    }

    return {
        "event": event,
        "profile": get_candidate_profile_from_db(user_id),
    }


@candidate_portal_bp.route("/api/candidate/get-event-apply/<event_code>", methods=["GET"])
def get_event_apply_info(event_code):
    """取得指定場次的報名設定與考生目前履歷快照預覽。"""
    # 確認身份
    if session.get("role") != "candidate":
        return jsonify({"ok": False, "error": "未授權存取", "data": {}}), 401

    # 查詢資料庫
    info = get_event_apply_info_from_db(event_code, session.get("user_id", ""))

    # return
    if not info:
        return jsonify({"ok": False, "error": f"查無場次代碼 {event_code} 或目前未開放報名。", "data": {}}), 404
    return jsonify({"ok": True, "error": "", "data": info}), 200


### 測試
def submit_candidate_application_to_db(event_code: str, user_id: str, application_data: dict) -> dict:
    """
    將考生報名申請寫入資料庫（Exam_Application 與 Application_COI_Declaration），
    並鎖定送出當下的個人履歷版本號（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。
        user_id: 考生 user_id。
        application_data: 包含 subject_code、payment_confirmed、eligibility_confirmed、conflicts 的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 報名是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - application_id (str): 新建報名編號；失敗時為 ""。
    """
    print(f"考生 #{user_id} 送出場次 {event_code} 報名申請：{application_data}")
    return {
        "success": True,
        "error": "",
        "application_id": f"APP{event_code}001",
    }


@candidate_portal_bp.route("/api/candidate/submit-application/<event_code>", methods=["POST"])
def submit_candidate_application(event_code):
    """送出考生的場次登記報名申請。"""
    # 確認身份
    if session.get("role") != "candidate":
        return jsonify({"ok": False, "error": "未授權存取", "application_id": ""}), 401

    # 獲取並檢查報名資料
    data = request.get_json(silent=True) or {}
    subject_code = (data.get("subject_code") or "").strip().upper()
    payment_confirmed = bool(data.get("payment_confirmed"))
    eligibility_confirmed = bool(data.get("eligibility_confirmed"))
    conflicts = data.get("conflicts") or []

    if not subject_code:
        return jsonify({"ok": False, "error": "請選擇欲報考的科別。", "application_id": ""}), 400
    if not payment_confirmed:
        return jsonify({"ok": False, "error": "請勾選完成繳費自我聲明。", "application_id": ""}), 400
    if not eligibility_confirmed:
        return jsonify({"ok": False, "error": "請勾選報考資格切結聲明。", "application_id": ""}), 400

    # 對伺服器進行寫入
    result = submit_candidate_application_to_db(
        event_code,
        session.get("user_id", ""),
        {
            "subject_code": subject_code,
            "payment_confirmed": payment_confirmed,
            "eligibility_confirmed": eligibility_confirmed,
            "conflicts": conflicts,
        },
    )

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "application_id": result["application_id"],
    }
    return jsonify(return_json), (200 if result["success"] else 500)
