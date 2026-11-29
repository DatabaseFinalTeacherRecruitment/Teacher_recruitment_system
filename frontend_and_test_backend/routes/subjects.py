from flask import Blueprint, jsonify, request, session

import backend_bridge as bridge

subjects_bp = Blueprint("subjects", __name__)

def get_all_subject_data_from_db() -> list:
    """
    從資料庫取得所有招考科別代碼與開缺次數列表（已串接資料庫，見 backend_bridge.py）

    Returns:
        list[dict]: 強制必須回傳固定格式的科別列表，每筆包含 code、name、count；
            查無資料時回傳空列表 []。
    """
    return bridge.get_subjects()


@subjects_bp.route("/api/subjects", methods=["GET"])
def get_public_subjects():
    """提供公開招考科別代碼列表，供考生註冊與履歷表單下拉選單使用。"""
    subjects = get_all_subject_data_from_db()
    return jsonify({"ok": True, "error": "", "subjects": subjects}), 200


@subjects_bp.route("/api/admin/get-subjects")
def get_subjects():
    if session.get("role") not in ("admin", "candidate"):
        return_json = {
            "ok": False,
            "error": "未授權存取",
            "subjects": None,
        }
        return jsonify(return_json), 401

    all_subject_data_from_db = get_all_subject_data_from_db()
    return_json = {
        "ok": True,
        "error": "",
        "subjects": all_subject_data_from_db,
    }
    return jsonify(return_json), 200


def add_subject_to_db(code: str, name: str) -> dict:
    """
    將新招考科別代碼與名稱寫入資料庫（已串接資料庫，見 backend_bridge.py）

    Args:
        code: 新科別代碼（大寫）。
        name: 新科別名稱。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 新增是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - subjects (list[dict]): 資料庫目前最新的全部科別列表（即使失敗仍須回傳現值）。
    """
    return bridge.add_subject(code, name)


@subjects_bp.route("/api/admin/add-subject", methods=["POST"])
def add_subject():
    """
    新增招考科別代碼與名稱

    Request JSON:
        code: 新科別代碼（自動轉大寫，例如 AI）。
        name: 新科別名稱（例如 人工智慧科）。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 subjects（最新科別列表）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "subjects": []}
        return jsonify(return_json), 401

    # 獲取新增的科別代碼與名稱
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()
    if not code or not name:
        return_json = {"ok": False, "error": "科別代碼與科別名稱不可為空", "subjects": get_all_subject_data_from_db()}
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = add_subject_to_db(code, name)

    # return
    return_json = {"ok": result["success"], "error": result["error"], "subjects": result["subjects"]}
    return jsonify(return_json), (200 if result["success"] else 400)


def update_subject_to_db(old_code: str, new_code: str, new_name: str) -> dict:
    """
    修改資料庫中既有招考科別的代碼或名稱（已串接資料庫，見 backend_bridge.py）
    注意：修改 subject_id 或名稱時，所有關聯資料表須同步連動更新 (ON UPDATE CASCADE)。

    Args:
        old_code: 原本的科別代碼。
        new_code: 修改後的科別代碼（大寫）。
        new_name: 修改後的科別名稱。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 修改是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - subjects (list[dict]): 資料庫目前最新的全部科別列表（即使失敗仍須回傳現值）。
    """
    return bridge.update_subject(old_code, new_code, new_name)


@subjects_bp.route("/api/admin/update-subject", methods=["POST"])
def update_subject():
    """
    修改既有招考科別的代碼或名稱

    Request JSON:
        old_code: 原本的科別代碼。
        new_code: 修改後的科別代碼（自動轉大寫）。
        new_name: 修改後的科別名稱。

    Returns:
        JSON 回應，無論成功或失敗皆包含 ok、error 與 subjects（最新科別列表）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "subjects": []}
        return jsonify(return_json), 401

    # 獲取修改的科別代碼與名稱
    data = request.get_json(silent=True) or {}
    old_code = (data.get("old_code") or "").strip()
    new_code = (data.get("new_code") or "").strip().upper()
    new_name = (data.get("new_name") or "").strip()
    if not new_code or not new_name:
        return_json = {"ok": False, "error": "科別代碼與科別名稱不可為空", "subjects": get_all_subject_data_from_db()}
        return jsonify(return_json), 400

    # 對伺服器進行修改
    result = update_subject_to_db(old_code, new_code, new_name)

    # return
    return_json = {"ok": result["success"], "error": result["error"], "subjects": result["subjects"]}
    return jsonify(return_json), (200 if result["success"] else 400)


def get_subject_events_from_db(subject_code: str) -> list:
    """
    從資料庫取得指定科別曾開缺招考的場次列表（已串接資料庫，見 backend_bridge.py）

    Args:
        subject_code: 科別代碼。

    Returns:
        list[dict]: 強制必須回傳固定格式的場次列表，每筆包含 code 與 title；
            查無資料時回傳空列表 []。
    """
    return bridge.get_subject_events(subject_code)


@subjects_bp.route("/api/admin/get-subject-events/<subject_code>", methods=["GET"])
def get_subject_events(subject_code):
    """
    取得指定科別曾開缺招考的場次列表

    Args:
        subject_code: 科別代碼。

    Returns:
        JSON 回應，包含 ok、error 與 events（含場次代碼 code 與甄選考試名稱 title 的列表）。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "events": []}
        return jsonify(return_json), 401

    # 查詢資料庫
    events = get_subject_events_from_db(subject_code)

    # return
    return_json = {"ok": True, "error": "", "events": events}
    return jsonify(return_json), 200
