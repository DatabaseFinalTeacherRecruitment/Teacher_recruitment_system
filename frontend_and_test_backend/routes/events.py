import io
from datetime import datetime

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, send_file, session, url_for

import backend_bridge as bridge

events_bp = Blueprint("events", __name__)


# ==============================================================================
# GET 路由（頁面與資料查詢）
# ==============================================================================

def get_events_from_db() -> dict:
    """
    從資料庫取得所有甄選場次的摘要列表（已串接資料庫，見 backend_bridge.py）

    Returns:
        dict: 以場次代碼（str）為鍵、場次摘要資訊字典為值的字典。
            每筆場次包含 title、type、subjects、reg_start、reg_end、
            prelim_date、retest_date 與 status 等欄位。
    """
    return bridge.get_events()


@events_bp.route("/api/admin/get-events", methods=["GET"])
def get_events():
    """
    取得所有甄選場次的摘要列表，供管理主頁渲染場次表格使用

    Returns:
        JSON 回應，包含 ok、error 與以場次代碼為鍵的 events 字典。
    """
    # check role
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "events": None,
        }
        return jsonify(return_json), 401

    # get events
    events = get_events_from_db()

    # return
    return_json = {
        "ok": True,
        "error": "",
        "events": events,
    }
    return jsonify(return_json), 200


@events_bp.route("/admin/event/<event_code>", methods=["GET"])
def event_detail(event_code):
    """
    跳轉並渲染指定甄選場次的詳情頁面

    Args:
        event_code: 場次代碼。
    """
    if session.get("role") != "admin":
        return redirect(url_for("auth.admin_login"))
    return render_template("event.html", event_code=event_code)


def get_event_detail_from_db(event_code: str) -> dict:
    """
    從資料庫取得指定甄選場次的完整詳細資訊（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。

    Returns:
        dict: 強制必須回傳固定格式的場次詳細資料字典，包含以下所有鍵值：
            title、code、type、eligibility、fee、status、subjects、dates、announcements。
            即使查無資料也不可回傳 None，必須回傳相同結構但內容皆為空白／預設值的字典
            （其中 code 為 "" 代表查無此場次）。
    """
    return bridge.get_event_detail(event_code)


@events_bp.route("/api/admin/get-event-detail/<event_code>", methods=["GET"])
def get_event_detail(event_code):
    """
    取得指定甄選場次的完整詳細資訊（含招考科別、關鍵期程與公告狀態）

    Args:
        event_code: 場次代碼。

    Returns:
        JSON 回應，包含 ok、error 與 event 詳細資料字典。
    """
    # check user
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "event": None,
        }
        return jsonify(return_json), 401

    # get event detail
    event = get_event_detail_from_db(event_code)

    # return
    if not event.get("code"):
        return_json = {
            "ok": False,
            "error": f"查無場次代碼 {event_code} 的詳細資料",
            "event": None,
        }
        return jsonify(return_json), 404
    else:
        return_json = {
            "ok": True,
            "error": "",
            "event": event,
        }
        return jsonify(return_json), 200


def get_event_applicants_from_db(event_code: str) -> dict:
    """
    從資料庫取得指定甄選場次的報名考生名單（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。

    Returns:
        dict: 強制必須回傳固定格式的字典，包含以下所有鍵值：
            - issued (list[dict]): 已配發准考證考生列表，每筆含 user_id、ticket_no、
              name、id_number、subject_code、subject_name、eligibility_status、
              conflict_declaration、prelim_score、prelim_result、secondary_score、
              secondary_result、note。
            - unissued (list[dict]): 尚未配發准考證考生列表，每筆含 user_id、
              application_id、name、id_number、subject_code、subject_name、
              eligibility_status、conflict_declaration、note。
            即使查無資料也不可回傳 None，必須回傳 {"issued": [], "unissued": []}。
    """
    return bridge.get_event_applicants(event_code)


@events_bp.route("/api/admin/get-event-applicants/<event_code>", methods=["GET"])
def get_event_applicants(event_code):
    """
    取得指定甄選場次的報名考生名單

    Args:
        event_code: 場次代碼。

    Returns:
        JSON 回應，包含 ok、error，以及 issued（已配發准考證考生列表）與 unissued（尚未配發准考證考生列表）。
    """
    # check user
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "issued": None,
            "unissued": None,
        }
        return jsonify(return_json), 401

    # get event applicants
    applicants = get_event_applicants_from_db(event_code)

    # return
    return_json = {
        "ok": True,
        "error": "",
        "issued": applicants["issued"],
        "unissued": applicants["unissued"],
    }
    return jsonify(return_json), 200


# ==============================================================================
# POST 路由（資料新增、修改與更新）
# ==============================================================================

EXAM_TYPE_RULES = {
    "regular": {
        "label": "正式教師甄選",
        "require_teaching_cert": True,
        "require_cte": False,
        "require_bachelor": True,
    },
    "parttime": {
        "label": "兼任教師甄選",
        "require_teaching_cert": True,
        "require_cte": False,
        "require_bachelor": True,
    },
    "sub_1": {
        "label": "代理代課一招",
        "require_teaching_cert": True,
        "require_cte": False,
        "require_bachelor": True,
    },
    "sub_2": {
        "label": "代理代課二招",
        "require_teaching_cert": False,
        "require_cte": True,
        "require_bachelor": True,
    },
    "sub_3": {
        "label": "代理代課三招",
        "require_teaching_cert": False,
        "require_cte": False,
        "require_bachelor": True,
    },
}


def create_event_to_db(event_data: dict) -> dict:
    """
    將新建立的甄選場次（含 Exam_Session 與 Session_Subject_Quota）寫入資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_data: 包含以下欄位的字典：
            - session_id (str): 場次代碼。
            - session_name (str): 甄選場次名稱。
            - exam_type_label (str): 甄選類型顯示名稱。
            - fee (int): 報名費用。
            - require_teaching_cert (bool): 需具備該科教師證。
            - require_cte (bool): 需具備修畢師資職前教育證明書。
            - require_bachelor (bool): 需具備大學學位。
            - subjects (list[dict]): 招考科別與名額列表，每筆含 code、name、quota。
            - dates (dict): 關鍵期程（inquiry_start、reg_start、reg_end、prelim_date、secondary_date、inquiry_end）。
            - announcements (dict): 公告開放設定（ticket_is_ready、prelim_score_is_ready、secondary_score_is_ready）。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 新增是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - events (dict): 資料庫目前最新的全體甄選場次摘要字典（即使新增失敗，仍須回傳資料庫現值供前端重繪）。
    """
    return bridge.create_event(event_data)


@events_bp.route("/api/admin/create-event", methods=["POST"])
def create_event():
    """
    建立新的甄選試務場次，並依甄選類型自動換算三個應考資格布林門檻後寫入資料庫

    Request JSON:
        session_id: 場次代碼。
        session_name: 甄選場次全稱。
        exam_type: 甄選類型代碼（regular / parttime / sub_1 / sub_2 / sub_3）。
        fee: 報名費用（>= 0 整數）。
        subjects: 招考科別與名額列表（[{"code": "CH", "name": "國文科", "quota": 1}, ...]）。
        dates: 關鍵期程字典（inquiry_start、reg_start、reg_end、prelim_date、secondary_date、inquiry_end）。
        announcements: 線上查詢公告開關設定字典。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 events（最新的場次摘要列表）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "events": {}}
        return jsonify(return_json), 401

    # 獲取並檢查建立場次資料
    data = request.get_json(silent=True) or {}
    session_id = (data.get("session_id") or "").strip()
    session_name = (data.get("session_name") or "").strip()
    exam_type = (data.get("exam_type") or "").strip()
    fee = data.get("fee")
    subjects = data.get("subjects") or []
    dates = data.get("dates") or {}
    announcements = data.get("announcements") or {}

    if not session_id or not session_name or exam_type not in EXAM_TYPE_RULES:
        return_json = {
            "ok": False,
            "error": "請填寫完整的場次代碼、名稱與有效的甄選類型。",
            "events": get_events_from_db(),
        }
        return jsonify(return_json), 400

    try:
        fee_int = int(fee)
        if fee_int < 0:
            raise ValueError
    except (TypeError, ValueError):
        return_json = {
            "ok": False,
            "error": "報名費用須為大於或等於 0 的整數。",
            "events": get_events_from_db(),
        }
        return jsonify(return_json), 400

    if not isinstance(subjects, list) or not subjects:
        return_json = {
            "ok": False,
            "error": "請至少設定一個招考科別與缺額。",
            "events": get_events_from_db(),
        }
        return jsonify(return_json), 400

    required_dates = ("inquiry_start", "reg_start", "reg_end", "prelim_date", "secondary_date", "inquiry_end")
    if any(not (dates.get(k) or "").strip() for k in required_dates):
        return_json = {
            "ok": False,
            "error": "請完整填寫所有關鍵期程日期。",
            "events": get_events_from_db(),
        }
        return jsonify(return_json), 400

    # 檢查法定日期先後順序（對應資料庫 CHECK Constraints）
    if not (
        dates["inquiry_start"] <= dates["reg_start"] < dates["reg_end"] <= dates["prelim_date"] <= dates["secondary_date"] <= dates["inquiry_end"]
    ):
        return_json = {
            "ok": False,
            "error": "關鍵期程日期先後順序不符規定（查詢開放 <= 報名開放 < 報名截止 <= 初試日 <= 複試日 <= 查詢截止）。",
            "events": get_events_from_db(),
        }
        return jsonify(return_json), 400

    # 依甄選類型自動換算三個法定資格布林欄位（符合 3NF，不重複儲存冗餘欄位）
    rule = EXAM_TYPE_RULES[exam_type]
    event_data = {
        "session_id": session_id,
        "session_name": session_name,
        "exam_type_label": rule["label"],
        "fee": fee_int,
        "require_teaching_cert": rule["require_teaching_cert"],
        "require_cte": rule["require_cte"],
        "require_bachelor": rule["require_bachelor"],
        "subjects": subjects,
        "dates": dates,
        "announcements": announcements,
    }

    # 對伺服器進行修改
    result = create_event_to_db(event_data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "events": result["events"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_event_schedule_to_db(event_code: str, key: str, time_value: str) -> dict:
    """
    將指定甄選場次的單一試務期程日期時間更新至資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        key: 期程項目名稱。
        time_value: 新的日期時間字串（ISO 格式）。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - key (str): 期程項目名稱。
            - time_value (str): 資料庫目前最新的日期時間字串（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_event_schedule(event_code, key, time_value)


@events_bp.route("/api/admin/update-event-schedule/<event_code>", methods=["POST"])
def update_event_schedule(event_code):
    """
    更新指定甄選場次的單一試務期程日期時間

    Args:
        event_code: 場次代碼。

    Request JSON:
        key: 期程項目名稱（如 inquiry_start、reg_start、reg_end、ticket_is_ready、prelim_date、prelim_score_is_ready、secondary_date、secondary_score_is_ready、inquiry_end）。
        time: 新的日期時間字串（ISO 格式，例如 2026-11-25T09:00）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error、key 與 time_value 四個欄位。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "key": "",
            "time_value": "",
        }
        return jsonify(return_json), 401

    # 獲取修改的項目與時間
    data = request.get_json(silent=True) or {}
    key = (data.get("key") or "").strip()
    time_value = (data.get("time") or "").strip()
    if not key or not time_value:
        return_json = {
            "ok": False,
            "error": "缺少期程項目或日期時間",
            "key": key,
            "time_value": time_value,
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_event_schedule_to_db(event_code, key, time_value)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "key": result["key"],
        "time_value": result["time_value"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_event_ready_to_db(event_code: str, key: str, is_open: bool) -> dict:
    """
    將指定甄選場次查詢項目的「資料已就緒」勾選狀態更新至資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        key: 查詢項目名稱（ticket_is_ready、prelim_score_is_ready 或 secondary_score_is_ready）。
        is_open: 是否已就緒（布林值 True / False）。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - key (str): 查詢項目名稱。
            - is_open (bool): 資料庫目前最新的就緒狀態（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_event_ready(event_code, key, is_open)


@events_bp.route("/api/admin/update-event-ready/<event_code>", methods=["POST"])
def update_event_ready(event_code):
    """
    更新指定甄選場次查詢項目的「資料已就緒」勾選狀態

    Args:
        event_code: 場次代碼。

    Request JSON:
        key: 查詢項目名稱（ticket_is_ready、prelim_score_is_ready 或 secondary_score_is_ready）。
        is_open: 是否已就緒（布林值 True / False）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error、key 與 is_open 四個欄位。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "key": "",
            "is_open": False,
        }
        return jsonify(return_json), 401

    # 獲取修改的項目與資料就緒狀態
    data = request.get_json(silent=True) or {}
    key = (data.get("key") or "").strip()
    is_open = data.get("is_open")
    if not key or not isinstance(is_open, bool):
        return_json = {
            "ok": False,
            "error": "缺少查詢項目或資料就緒狀態",
            "key": key,
            "is_open": bool(is_open) if isinstance(is_open, bool) else False,
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_event_ready_to_db(event_code, key, is_open)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "key": result["key"],
        "is_open": result["is_open"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_prelim_scores_to_db(event_code: str, prelim_scores: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的初試分數更新至資料庫，並連動清空初試與複試結果（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        prelim_scores: 以准考證號為鍵、初試分數為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 5 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - prelim_scores (dict): 資料庫目前最新的「准考證號: 初試分數」字典。
            - prelim_results (dict): 資料庫目前最新的「准考證號: 初試結果」字典（連動清空後的值）。
            - secondary_results (dict): 資料庫目前最新的「准考證號: 複試結果」字典（連動清空後的值）。
            即使更新失敗，仍須回傳上述所有欄位的資料庫現值供前端覆蓋還原。
    """
    return bridge.update_prelim_scores(event_code, prelim_scores)


@events_bp.route("/api/admin/update-prelim-scores/<event_code>", methods=["POST"])
def update_prelim_scores(event_code):
    """
    更新指定甄選場次全體已配發准考證考生的初試分數

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號為鍵、初試分數為值的字典（例如 {"11402CH001": 88.5, "11402CH002": 82.0}）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error、prelim_scores、prelim_results 與 secondary_results。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "prelim_scores": {},
            "prelim_results": {},
            "secondary_results": {},
        }
        return jsonify(return_json), 401

    # 獲取修改的准考證號與初試分數
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {
            "ok": False,
            "error": "缺少准考證號與初試分數資料",
            "prelim_scores": {},
            "prelim_results": {},
            "secondary_results": {},
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_prelim_scores_to_db(event_code, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "prelim_scores": result["prelim_scores"],
        "prelim_results": result["prelim_results"],
        "secondary_results": result["secondary_results"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_prelim_results_to_db(event_code: str, prelim_results: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的初試結果更新至資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        prelim_results: 以准考證號為鍵、初試結果為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - prelim_results (dict): 資料庫目前最新的「准考證號: 初試結果」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_prelim_results(event_code, prelim_results)


@events_bp.route("/api/admin/update-prelim-results/<event_code>", methods=["POST"])
def update_prelim_results(event_code):
    """
    更新指定甄選場次全體已配發准考證考生的初試結果

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號為鍵、初試結果為值的字典（例如 {"11402CH001": "錄取複試", "11402MA001": "未錄取"}）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 prelim_results。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "prelim_results": {},
        }
        return jsonify(return_json), 401

    # 獲取修改的准考證號與初試結果
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {
            "ok": False,
            "error": "缺少准考證號與初試結果資料",
            "prelim_results": {},
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_prelim_results_to_db(event_code, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "prelim_results": result["prelim_results"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_secondary_scores_to_db(event_code: str, secondary_scores: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的複試分數更新至資料庫，並連動清空複試結果（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        secondary_scores: 以准考證號為鍵、複試分數為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - secondary_scores (dict): 資料庫目前最新的「准考證號: 複試分數」字典。
            - secondary_results (dict): 資料庫目前最新的「准考證號: 複試結果」字典（連動清空後的值）。
            即使更新失敗，仍須回傳上述所有欄位的資料庫現值供前端覆蓋還原。
    """
    return bridge.update_secondary_scores(event_code, secondary_scores)


@events_bp.route("/api/admin/update-secondary-scores/<event_code>", methods=["POST"])
def update_secondary_scores(event_code):
    """
    更新指定甄選場次全體已配發准考證考生的複試分數

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號為鍵、複試分數為值的字典（例如 {"11402CH001": 91.0, "11402CH002": 84.5}）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error、secondary_scores 與 secondary_results。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "secondary_scores": {},
            "secondary_results": {},
        }
        return jsonify(return_json), 401

    # 獲取修改的准考證號與複試分數
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {
            "ok": False,
            "error": "缺少准考證號與複試分數資料",
            "secondary_scores": {},
            "secondary_results": {},
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_secondary_scores_to_db(event_code, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "secondary_scores": result["secondary_scores"],
        "secondary_results": result["secondary_results"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_secondary_results_to_db(event_code: str, secondary_results: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的複試結果更新至資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        secondary_results: 以准考證號為鍵、複試結果為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - secondary_results (dict): 資料庫目前最新的「准考證號: 複試結果」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_secondary_results(event_code, secondary_results)


@events_bp.route("/api/admin/update-secondary-results/<event_code>", methods=["POST"])
def update_secondary_results(event_code):
    """
    更新指定甄選場次全體已配發准考證考生的複試結果

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號為鍵、複試結果為值的字典（例如 {"11402CH001": "正取1", "11402CH002": "備取1"}）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 secondary_results。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "secondary_results": {},
        }
        return jsonify(return_json), 401

    # 獲取修改的准考證號與複試結果
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {
            "ok": False,
            "error": "缺少准考證號與複試結果資料",
            "secondary_results": {},
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_secondary_results_to_db(event_code, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "secondary_results": result["secondary_results"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def update_event_notes_to_db(event_code: str, notes: dict) -> dict:
    """
    將指定甄選場次考生的備註內容更新至資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        notes: 以准考證號（或報名編號 application_id）為鍵、備註內容為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - notes (dict): 資料庫目前最新的「識別代碼: 備註內容」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    return bridge.update_event_notes(event_code, notes)


@events_bp.route("/api/admin/update-event-notes/<event_code>", methods=["POST"])
def update_event_notes(event_code):
    """
    更新指定甄選場次考生的備註內容

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號（或報名編號 application_id）為鍵、備註內容為值的字典（例如 {"11402CH001": "試教台風穩健", "11402CM001": ""}）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 notes。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "notes": {},
        }
        return jsonify(return_json), 401

    # 獲取修改的考生備註
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return_json = {
            "ok": False,
            "error": "缺少考生備註資料",
            "notes": {},
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_event_notes_to_db(event_code, data)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "notes": result["notes"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def issue_tickets_to_db(event_code: str, applicants: list) -> dict:
    """
    為指定甄選場次中已勾選的尚未配發准考證考生配發准考證並寫入資料庫，
    完成後重新查詢資料庫取得最新的「已配發」與「尚未配發」考生名單（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。
        applicants: 欲配發准考證的考生報名編號（application_id）列表。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典，包含以下所有鍵值：
            - success (bool): 配發是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - issued (list[dict]): 資料庫目前最新的已配發准考證考生列表。
            - unissued (list[dict]): 資料庫目前最新的尚未配發准考證考生列表。
            即使配發失敗，仍須回傳資料庫現有的 issued 與 unissued 名單供前端同步重繪。
    """
    return bridge.issue_tickets(event_code, applicants)


@events_bp.route("/api/admin/issue-tickets/<event_code>", methods=["POST"])
def issue_tickets(event_code):
    """
    為指定甄選場次中已勾選的考生配發准考證，並回傳最新的已配發與尚未配發考生名單

    Args:
        event_code: 場次代碼。

    Request JSON:
        applicants: 欲配發准考證的考生報名編號（application_id）列表。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error、issued 與 unissued。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "issued": [],
            "unissued": [],
        }
        return jsonify(return_json), 401

    # 獲取欲配發准考證的考生清單
    data = request.get_json(silent=True) or {}
    applicants = data.get("applicants")
    if not isinstance(applicants, list) or not applicants:
        current = get_event_applicants_from_db(event_code)
        return_json = {
            "ok": False,
            "error": "未勾選任何考生",
            "issued": current["issued"],
            "unissued": current["unissued"],
        }
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = issue_tickets_to_db(event_code, applicants)

    # return
    return_json = {
        "ok": result["success"],
        "error": result["error"],
        "issued": result["issued"],
        "unissued": result["unissued"],
    }
    if result["success"]:
        return jsonify(return_json), 200
    else:
        return jsonify(return_json), 500


def export_resumes_from_db(targets: list[dict]):
    """
    依指定目標清單從資料庫撈取考生履歷並匯出書面履歷表（已串接資料庫，見 backend_bridge.py）

    Args:
        targets: 字典列表，每筆強制包含以下兩個鍵：
            - id (str): 考生 user_id。
            - event (str | None): 場次代碼；若為 None 代表匯出該考生「最新個人履歷」，
              若指定場次代碼則代表匯出該考生於該場次送出報名當下的「鎖定履歷快照」。

    Returns:
        bytes: 書面履歷表 PDF（每位考生一頁起）。查無資料時拋出 bridge.BridgeError。
    """
    return bridge.export_resumes_pdf(targets, current_app.config.get("SCHOOL_NAME", ""))


@events_bp.route("/api/admin/export-resumes", methods=["POST"])
def export_resumes():
    """
    統一匯出書面履歷表（同時支援全體考生頁單筆下載最新履歷，與場次詳情頁批次匯出鎖定履歷快照）

    Request JSON:
        targets: [{"id": "1", "event": None}, ...] 或 [{"id": "1", "event": "11402"}, ...]。

    Returns:
        成功回傳 PDF 檔案（application/pdf）；失敗回傳 JSON（包含 ok、error 與 exported）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "exported": []}
        return jsonify(return_json), 401

    # 獲取並驗證欲匯出履歷表的目標清單
    data = request.get_json(silent=True) or {}
    targets = data.get("targets")
    if (
        not isinstance(targets, list)
        or not targets
        or not all(isinstance(item, dict) and item.get("id") is not None and "event" in item for item in targets)
    ):
        return_json = {"ok": False, "error": "缺少有效的匯出目標清單（需包含 id 與 event）", "exported": []}
        return jsonify(return_json), 400

    # 對伺服器進行查詢匯出
    try:
        pdf_bytes = export_resumes_from_db(targets)
    except bridge.BridgeError as e:
        return jsonify({"ok": False, "error": str(e), "exported": []}), 404

    # return
    if len(targets) == 1:
        t = targets[0]
        filename = f"履歷表_{t['id']}{'_' + str(t['event']) if t.get('event') else ''}.pdf"
    else:
        filename = f"履歷表_{targets[0].get('event') or '最新'}_{len(targets)}人.pdf"
    return send_file(io.BytesIO(pdf_bytes), mimetype="application/pdf", as_attachment=True,
                     download_name=filename)


def export_roster_from_db(event_code: str) -> tuple[bytes, str]:
    """
    從資料庫撈取指定場次全體報名考生名冊（供對帳與試務使用）（已串接資料庫，見 backend_bridge.py）

    Args:
        event_code: 場次代碼。

    Returns:
        (CSV 檔案內容 bytes（UTF-8 BOM，Excel 可直接開啟）, 檔名)。場次不存在時拋出 bridge.BridgeError。
    """
    return bridge.export_roster(event_code)


@events_bp.route("/api/admin/export-roster/<event_code>", methods=["GET"])
def export_roster(event_code):
    """
    匯出指定場次的全體考生名冊（供對帳與試務使用）

    欄位：報名編號（繳費代碼）、准考證號碼、身分證字號、姓名、科別代碼、科別、報名時間、繳費狀態、
    資格狀態、利益衝突、初試成績、初試結果、複試成績、複試結果、備註。

    Args:
        event_code: 場次代碼。

    Returns:
        成功：CSV 檔案下載（Content-Type: text/csv）。
        失敗：JSON（包含 ok、error 與 event_code）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "event_code": event_code}
        return jsonify(return_json), 401

    # 對伺服器進行查詢匯出
    try:
        csv_bytes, filename = export_roster_from_db(event_code)
    except bridge.BridgeError as e:
        return jsonify({"ok": False, "error": str(e), "event_code": event_code}), 404

    # return
    return send_file(io.BytesIO(csv_bytes), mimetype="text/csv; charset=utf-8", as_attachment=True,
                     download_name=filename)
