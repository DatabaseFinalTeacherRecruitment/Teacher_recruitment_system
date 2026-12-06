from datetime import datetime
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

events_bp = Blueprint("events", __name__)


# ==============================================================================
# GET 路由（頁面與資料查詢）
# ==============================================================================

### 測試
def get_events_from_db() -> dict:
    """
    從資料庫取得所有甄選場次的摘要列表（待後端實作，目前為測試用假資料）

    Returns:
        dict: 以場次代碼（str）為鍵、場次摘要資訊字典為值的字典。
            每筆場次包含 title、type、subjects、reg_start、reg_end、
            prelim_date、retest_date 與 status 等欄位。
    """
    print("查詢所有甄選場次摘要列表")
    events = {
        "11401": {
            "title": "114學年度第1次正式教師甄選",
            "type": "正式教師甄選",
            "subjects": {"化學科": 1, "英文科": 1},
            "reg_start": "2026-11-10 09:00",
            "reg_end": "2026-11-20 17:00",
            "prelim_date": "2026-11-28",
            "retest_date": "2026-12-05",
            "status": "開放查詢中",
        },
        "11402": {
            "title": "114學年度代理教師甄選（一招）",
            "type": "代理代課一招",
            "subjects": {"國文科": 1, "化學科": 1, "數學科": 1},
            "reg_start": "2026-11-25 09:00",
            "reg_end": "2026-12-05 17:00",
            "prelim_date": "2026-12-12",
            "retest_date": "2026-12-19",
            "status": "開放查詢中",
        },
        "11302": {
            "title": "113學年度第2次代理代課教師甄選",
            "type": "代理代課三招",
            "subjects": {"國文科": 1, "地理科": 1},
            "reg_start": "2024-07-10 09:00",
            "reg_end": "2024-07-16 17:00",
            "prelim_date": "2024-07-23",
            "retest_date": "2024-07-29",
            "status": "已結束查詢",
        },
        "11301": {
            "title": "113學年度第1次正式教師甄選",
            "type": "正式教師甄選",
            "subjects": {"數學科": 2, "英文科": 1, "物理科": 1},
            "reg_start": "2024-05-10 09:00",
            "reg_end": "2024-05-20 17:00",
            "prelim_date": "2024-05-28",
            "retest_date": "2024-06-06",
            "status": "已結束查詢",
        },
        "11201": {
            "title": "112學年度第1次正式教師甄選",
            "type": "正式教師甄選",
            "subjects": {"生物科": 1, "歷史科": 1, "資訊科技科": 1},
            "reg_start": "2023-05-12 09:00",
            "reg_end": "2023-05-22 17:00",
            "prelim_date": "2023-05-30",
            "retest_date": "2023-06-08",
            "status": "已結束查詢",
        },
    }

    return events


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


### 測試
def get_event_detail_from_db(event_code: str) -> dict:
    """
    從資料庫取得指定甄選場次的完整詳細資訊（待後端實作，目前為測試用假資料）

    Args:
        event_code: 場次代碼。

    Returns:
        dict: 強制必須回傳固定格式的場次詳細資料字典，包含以下所有鍵值：
            title、code、type、eligibility、fee、status、subjects、dates、announcements。
            即使查無資料也不可回傳 None，必須回傳相同結構但內容皆為空白／預設值的字典
            （其中 code 為 "" 代表查無此場次）。
    """
    print(f"查詢 {event_code} 場次的詳細資料")

    if event_code != "11402":
        return {
            "title": "",
            "code": "",
            "type": "",
            "eligibility": "",
            "fee": 0,
            "status": "",
            "subjects": [],
            "dates": {
                "inquiry_start": "",
                "reg_start": "",
                "reg_end": "",
                "prelim_date": "",
                "secondary_date": "",
                "inquiry_end": "",
            },
            "announcements": {
                "ticket_is_ready": {"open_at": "", "is_open": False},
                "prelim_score_is_ready": {"open_at": "", "is_open": False},
                "secondary_score_is_ready": {"open_at": "", "is_open": False},
            },
        }

    return {
        "title": "114學年度代理教師甄選（一招）",
        "code": "11402",
        "type": "代理代課教師甄選（一招）",
        "eligibility": "持有該科教師證書者",
        "fee": 500,
        "status": "開放查詢中",
        "subjects": [
            {"code": "CH", "name": "國文科", "quota": 1},
            {"code": "CM", "name": "化學科", "quota": 1},
            {"code": "MA", "name": "數學科", "quota": 1},
        ],
        "dates": {
            "inquiry_start": "2026-11-18T09:00",
            "reg_start": "2026-11-25T09:00",
            "reg_end": "2026-12-05T17:00",
            "prelim_date": "2026-12-12T09:00",
            "secondary_date": "2026-12-19T09:00",
            "inquiry_end": "2026-12-31T17:00",
        },
        "announcements": {
            "ticket_is_ready": {"open_at": "2026-12-08T10:00", "is_open": True},
            "prelim_score_is_ready": {"open_at": "2026-12-15T12:00", "is_open": False},
            "secondary_score_is_ready": {"open_at": "2026-12-22T16:00", "is_open": False},
        },
    }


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


### 測試
def get_event_applicants_from_db(event_code: str) -> dict:
    """
    從資料庫取得指定甄選場次的報名考生名單（待後端實作，目前為測試用假資料）

    Args:
        event_code: 場次代碼。

    Returns:
        dict: 強制必須回傳固定格式的字典，包含以下所有鍵值：
            - issued (list[dict]): 已配發准考證考生列表，每筆含 user_id、ticket_no、
              name、id_number、subject_code、subject_name、eligibility_status、
              conflict_declaration、prelim_score、prelim_result、secondary_score、
              secondary_result、note。
            - unissued (list[dict]): 尚未配發准考證考生列表，每筆含 user_id、
              applicant_id、name、id_number、subject_code、subject_name、
              eligibility_status、conflict_declaration、note。
            即使查無資料也不可回傳 None，必須回傳 {"issued": [], "unissued": []}。
    """
    print(f"查詢 {event_code} 場次的報名考生名單")

    if event_code != "11402":
        return {
            "issued": [],
            "unissued": [],
        }

    issued = [
        {
            "user_id": "1",
            "ticket_no": "11402CH001",
            "name": "林雅婷",
            "id_number": "A223456789",
            "subject_code": "CH",
            "subject_name": "國文科",
            "eligibility_status": "符合",
            "conflict_declaration": "無",
            "prelim_score": 88.5,
            "prelim_result": "錄取複試",
            "secondary_score": 91.0,
            "secondary_result": "正取1",
            "note": "試教台風穩健",
        },
        {
            "user_id": "2",
            "ticket_no": "11402CH002",
            "name": "陳志明",
            "id_number": "B123456780",
            "subject_code": "CH",
            "subject_name": "國文科",
            "eligibility_status": "符合",
            "conflict_declaration": "三親等內親屬任教本校（教務處）",
            "prelim_score": 82.0,
            "prelim_result": "錄取複試",
            "secondary_score": 84.5,
            "secondary_result": "備取1",
            "note": "已依規定迴避命題與評審",
        },
        {
            "user_id": "3",
            "ticket_no": "11402CM001",
            "name": "張家豪",
            "id_number": "F128765432",
            "subject_code": "CM",
            "subject_name": "化學科",
            "eligibility_status": "符合",
            "conflict_declaration": "無",
            "prelim_score": 79.5,
            "prelim_result": "錄取複試",
            "secondary_score": 86.0,
            "secondary_result": "正取1",
            "note": "",
        },
        {
            "user_id": "4",
            "ticket_no": "11402MA001",
            "name": "王怡君",
            "id_number": "H224567891",
            "subject_code": "MA",
            "subject_name": "數學科",
            "eligibility_status": "待複核",
            "conflict_declaration": "無",
            "prelim_score": 71.0,
            "prelim_result": "未錄取",
            "secondary_score": None,
            "secondary_result": "",
            "note": "教師證書影本待補件",
        },
    ]

    unissued = [
        {
            "user_id": "5",
            "application_id": "11",
            "name": "黃俊傑",
            "id_number": "E125678901",
            "subject_code": "CM",
            "subject_name": "化學科",
            "eligibility_status": "符合",
            "conflict_declaration": "無",
            "note": "待出納核對轉帳帳號後五碼",
        },
        {
            "user_id": "6",
            "application_id": "16",
            "name": "劉佳穎",
            "id_number": "N226789012",
            "subject_code": "MA",
            "subject_name": "數學科",
            "eligibility_status": "符合",
            "conflict_declaration": "無",
            "note": "",
        },
    ]

    return {
        "issued": issued,
        "unissued": unissued,
    }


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


### 測試
def create_event_to_db(event_data: dict) -> dict:
    """
    將新建立的甄選場次（含 Exam_Session 與 Session_Subject_Quota）寫入資料庫（待後端實作，目前為測試用）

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
    print(f"新增甄選場次至資料庫：{event_data}")
    events = get_events_from_db()
    session_id = event_data["session_id"]

    # if session_id in events:
    if True:
        return {
            "success": False,
            "error": f"場次代碼 {session_id} 已存在，請使用其他代碼。",
            "events": events,
        }

    subjects_summary = {s["name"]: s["quota"] for s in event_data["subjects"]}
    dates = event_data["dates"]
    events[session_id] = {
        "title": event_data["session_name"],
        "type": event_data["exam_type_label"],
        "subjects": subjects_summary,
        "reg_start": f"{dates['reg_start']} 09:00",
        "reg_end": f"{dates['reg_end']} 17:00",
        "prelim_date": dates["prelim_date"],
        "retest_date": dates["secondary_date"],
        "status": "開放查詢中",
    }

    return {
        "success": True,
        "error": "",
        "events": events,
    }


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


### 測試
def update_event_schedule_to_db(event_code: str, key: str, time_value: str) -> dict:
    """
    將指定甄選場次的單一試務期程日期時間更新至資料庫（待後端實作，目前為測試用）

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
    print(f"將場次 {event_code} 的項目：{key} 修改為新時間：{time_value}")

    # 測試用失敗條件：若年份大於 2027 年，則拒絕修改並回傳此時此刻的時間
    try:
        year = int(time_value[:4])
    except (ValueError, IndexError):
        year = 0

    if year >= 2027:
        now_str = datetime.now().strftime("%Y-%m-%dT%H:%M")
        return {
            "success": False,
            "error": "日期年份不可大於等於 2027 年，修改失敗。", # 為了測試錯誤能正常顯示用的
            "key": key,
            "time_value": now_str,
        }

    return {
        "success": True,
        "error": "",
        "key": key,
        "time_value": time_value,
    }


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


### 測試
def update_event_ready_to_db(event_code: str, key: str, is_open: bool) -> dict:
    """
    將指定甄選場次查詢項目的「資料已就緒」勾選狀態更新至資料庫（待後端實作，目前為測試用）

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
    print(f"將場次 {event_code} 的項目：{key} 修改為 {is_open}")
    return {
        "success": True,
        "error": "",
        "key": key,
        "is_open": is_open,
    }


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


### 測試
def update_prelim_scores_to_db(event_code: str, prelim_scores: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的初試分數更新至資料庫，並連動清空初試與複試結果（待後端實作，目前為測試用）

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
    print(f"將場次 {event_code} 的初試分數更新為：{prelim_scores}")
    print(f"將場次 {event_code} 的初試結果清空")
    print(f"將場次 {event_code} 的複試結果清空")
    empty_results = {ticket_no: "" for ticket_no in prelim_scores}
    return {
        "success": True,
        "error": "",
        "prelim_scores": prelim_scores,
        "prelim_results": empty_results,
        "secondary_results": empty_results,
    }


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


### 測試
def update_prelim_results_to_db(event_code: str, prelim_results: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的初試結果更新至資料庫（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。
        prelim_results: 以准考證號為鍵、初試結果為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - prelim_results (dict): 資料庫目前最新的「准考證號: 初試結果」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    print(f"將場次 {event_code} 的初試結果更新為：{prelim_results}")
    return {
        "success": True,
        "error": "",
        "prelim_results": prelim_results,
    }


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


### 測試
def update_secondary_scores_to_db(event_code: str, secondary_scores: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的複試分數更新至資料庫，並連動清空複試結果（待後端實作，目前為測試用）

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
    print(f"將場次 {event_code} 的複試分數更新為：{secondary_scores}")
    print(f"將場次 {event_code} 的複試結果清空")
    empty_results = {ticket_no: "" for ticket_no in secondary_scores}
    return {
        "success": True,
        "error": "",
        "secondary_scores": secondary_scores,
        "secondary_results": empty_results,
    }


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


### 測試
def update_secondary_results_to_db(event_code: str, secondary_results: dict) -> dict:
    """
    將指定甄選場次全體已配發准考證考生的複試結果更新至資料庫（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。
        secondary_results: 以准考證號為鍵、複試結果為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - secondary_results (dict): 資料庫目前最新的「准考證號: 複試結果」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    print(f"將場次 {event_code} 的複試結果更新為：{secondary_results}")
    return {
        "success": True,
        "error": "",
        "secondary_results": secondary_results,
    }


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


### 測試
def update_event_notes_to_db(event_code: str, notes: dict) -> dict:
    """
    將指定甄選場次考生的備註內容更新至資料庫（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。
        notes: 以准考證號（或申請編號 applicant_id）為鍵、備註內容為值的字典。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典，包含以下所有鍵值：
            - success (bool): 更新是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - notes (dict): 資料庫目前最新的「識別代碼: 備註內容」字典（即使更新失敗，仍須回傳資料庫現值供前端覆蓋還原）。
    """
    print(f"將場次 {event_code} 的考生備註更新為：{notes}")
    return {
        "success": True,
        "error": "",
        "notes": notes,
    }


@events_bp.route("/api/admin/update-event-notes/<event_code>", methods=["POST"])
def update_event_notes(event_code):
    """
    更新指定甄選場次考生的備註內容

    Args:
        event_code: 場次代碼。

    Request JSON:
        以准考證號（或申請編號 applicant_id）為鍵、備註內容為值的字典（例如 {"11402CH001": "試教台風穩健", "11402CM001": ""}）。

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


### 測試
def issue_tickets_to_db(event_code: str, applicants: list) -> dict:
    """
    為指定甄選場次中已勾選的尚未配發准考證考生配發准考證並寫入資料庫，
    完成後重新查詢資料庫取得最新的「已配發」與「尚未配發」考生名單（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。
        applicants: 欲配發准考證的考生申請編號（applicant_id）列表。

    Returns:
        dict: 強制必須回傳固定格式的 4 鍵字典，包含以下所有鍵值：
            - success (bool): 配發是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - issued (list[dict]): 資料庫目前最新的已配發准考證考生列表。
            - unissued (list[dict]): 資料庫目前最新的尚未配發准考證考生列表。
            即使配發失敗，仍須回傳資料庫現有的 issued 與 unissued 名單供前端同步重繪。
    """
    print(f"為場次 {event_code} 的考生 {applicants} 配發准考證並寫入資料庫")

    # 模擬寫入資料庫後，重新向資料庫查詢最新的已配發與尚未配發名單
    current = get_event_applicants_from_db(event_code)
    issued = list(current["issued"])
    remaining_unissued = []
    target_set = set(str(x) for x in applicants)

    for cand in current["unissued"]:
        if str(cand.get("application_id") or cand.get("applicant_id") or "") in target_set:
            subj = cand.get("subject_code", "XX")
            existing_same_subj = sum(1 for item in issued if item.get("subject_code") == subj)
            ticket_no = f"{event_code}{subj}{existing_same_subj + 1:03d}"
            issued.append(
                {
                    "user_id": cand["user_id"],
                    "ticket_no": ticket_no,
                    "name": cand["name"],
                    "id_number": cand["id_number"],
                    "subject_code": subj,
                    "subject_name": cand["subject_name"],
                    "eligibility_status": cand["eligibility_status"],
                    "conflict_declaration": cand["conflict_declaration"],
                    "prelim_score": None,
                    "prelim_result": "",
                    "secondary_score": None,
                    "secondary_result": "",
                    "note": cand.get("note", ""),
                }
            )
        else:
            remaining_unissued.append(cand)

    return {
        "success": True,
        "error": "",
        "issued": issued,
        "unissued": remaining_unissued,
    }


@events_bp.route("/api/admin/issue-tickets/<event_code>", methods=["POST"])
def issue_tickets(event_code):
    """
    為指定甄選場次中已勾選的考生配發准考證，並回傳最新的已配發與尚未配發考生名單

    Args:
        event_code: 場次代碼。

    Request JSON:
        applicants: 欲配發准考證的考生申請編號（applicant_id）列表。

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


### 測試
def export_resumes_from_db(targets: list[dict]):
    """
    依指定目標清單從資料庫撈取考生履歷並匯出書面履歷表（待後端實作，目前為測試用）

    Args:
        targets: 字典列表，每筆強制包含以下兩個鍵：
            - id (str): 考生 user_id。
            - event (str | None): 場次代碼；若為 None 代表匯出該考生「最新個人履歷」，
              若指定場次代碼則代表匯出該考生於該場次送出報名當下的「鎖定履歷快照」。

    Returns:
        待後續設計：預計回傳 PDF / Blob 檔案資料流。
    """
    print(f"批次匯出履歷表（共 {len(targets)} 筆）：{targets}")
    for item in targets:
        user_id = item.get("id")
        event_code = item.get("event")
        if event_code is None:
            print(f"  - 考生 ID={user_id}：event=None → 撈取最新個人履歷")
        else:
            print(f"  - 考生 ID={user_id}：event={event_code} → 撈取場次鎖定履歷快照")


### 測試
@events_bp.route("/api/admin/export-resumes", methods=["POST"])
def export_resumes():
    """
    統一匯出書面履歷表（同時支援全體考生頁單筆下載最新履歷，與場次詳情頁批次匯出鎖定履歷快照）
    ### 還沒有實作匯出 PDF / Blob 檔案的功能

    Request JSON:
        targets: [{"id": "1", "event": None}, ...] 或 [{"id": "1", "event": "11402"}, ...]。

    Returns:
        目前暫時回傳 JSON（包含 ok、error 與 exported），待後續改為回傳 PDF / Blob 檔案。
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
    export_resumes_from_db(targets)

    # return
    return_json = {"ok": True, "error": "", "exported": targets}
    return jsonify(return_json), 200


### 測試
def export_roster_from_db(event_code: str):
    """
    從資料庫撈取指定場次全體報名考生名冊（供對帳與試務使用）並匯出（待後端實作，目前為測試用）

    Args:
        event_code: 場次代碼。

    Returns:
        待後續設計：預計回傳 CSV / Excel 檔案資料流。
    """
    print(f"匯出場次 {event_code} 全體考生名冊")


### 測試
@events_bp.route("/api/admin/export-roster/<event_code>", methods=["GET"])
def export_roster(event_code):
    """
    匯出指定場次的全體考生名冊（供對帳與試務使用）
    ### 還沒有實作匯出檔案（CSV / Excel）下載的功能

    Args:
        event_code: 場次代碼。

    Returns:
        目前暫時回傳 JSON（包含 ok、error 與 event_code），待後續改為回傳可下載檔案。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "event_code": event_code}
        return jsonify(return_json), 401

    # 對伺服器進行查詢匯出
    export_roster_from_db(event_code)

    # return
    return_json = {"ok": True, "error": "", "event_code": event_code}
    return jsonify(return_json), 200
