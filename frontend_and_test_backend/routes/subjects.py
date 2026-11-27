from flask import Blueprint, jsonify, request, session

subjects_bp = Blueprint("subjects", __name__)

### 測試
def get_all_subject_data_from_db() -> list:
    """
    從資料庫取得所有招考科別代碼與開缺次數列表（待後端實作，目前為測試用假資料）

    Returns:
        list[dict]: 強制必須回傳固定格式的科別列表，每筆包含 code、name、count；
            查無資料時回傳空列表 []。
    """
    print("查詢所有招考科別資料")
    subject_data = [
        {"code": "CH", "name": "國文科", "count": 2},
        {"code": "EN", "name": "英文科", "count": 2},
        {"code": "MA", "name": "數學科", "count": 2},
        {"code": "HI", "name": "歷史科", "count": 1},
        {"code": "GE", "name": "地理科", "count": 1},
        {"code": "CS", "name": "公民與社會科", "count": 0},
        {"code": "PY", "name": "物理科", "count": 1},
        {"code": "CM", "name": "化學科", "count": 2},
        {"code": "BI", "name": "生物科", "count": 1},
        {"code": "ES", "name": "地球科學科", "count": 0},
        {"code": "LT", "name": "生活科技科", "count": 0},
        {"code": "IT", "name": "資訊科技科", "count": 1},
        {"code": "MU", "name": "音樂科", "count": 0},
        {"code": "AR", "name": "美術科", "count": 0},
        {"code": "PA", "name": "表演藝術科", "count": 0},
        {"code": "AL", "name": "藝術生活科", "count": 0},
        {"code": "PE", "name": "體育科", "count": 0},
        {"code": "HE", "name": "健康教育科", "count": 0},
        {"code": "HN", "name": "健康與護理科", "count": 0},
        {"code": "HO", "name": "家政科", "count": 0},
        {"code": "SC", "name": "童軍科", "count": 0},
        {"code": "GC", "name": "輔導科", "count": 0},
        {"code": "LE", "name": "生命教育科", "count": 0},
        {"code": "CP", "name": "生涯規劃科", "count": 0},
        {"code": "LL", "name": "法律與生活科", "count": 0},
        {"code": "EV", "name": "環境科學概論科", "count": 0},
        {"code": "JA", "name": "第二外語-日語科", "count": 0},
        {"code": "DE", "name": "第二外語-德語科", "count": 0},
        {"code": "FR", "name": "第二外語-法語科", "count": 0},
        {"code": "SP", "name": "第二外語-西班牙語科", "count": 0},
        {"code": "RU", "name": "第二外語-俄語科", "count": 0},
        {"code": "KO", "name": "第二外語-韓語科", "count": 0},
        {"code": "MN", "name": "本土語文-閩南語文科", "count": 0},
        {"code": "HK", "name": "本土語文-客家語文科", "count": 0},
        {"code": "IL", "name": "本土語文-原住民族語文科", "count": 0},
        {"code": "VN", "name": "新住民語文-越南語文科", "count": 0},
        {"code": "ID", "name": "新住民語文-印尼語文科", "count": 0},
        {"code": "TH", "name": "新住民語文-泰國語文科", "count": 0},
        {"code": "MY", "name": "新住民語文-緬甸語文科", "count": 0},
        {"code": "KH", "name": "新住民語文-柬埔寨語文科", "count": 0},
        {"code": "TL", "name": "新住民語文-菲律賓語文科", "count": 0},
        {"code": "MS", "name": "新住民語文-馬來西亞語文科", "count": 0},
        {"code": "SE", "name": "特殊教育科 (身心障礙組)", "count": 0},
        {"code": "GT", "name": "特殊教育科 (資賦優異組)", "count": 0},
        {"code": "EL", "name": "小學教師", "count": 0},
        {"code": "EC", "name": "幼教教師", "count": 0},
    ]
    return subject_data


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


### 測試
def add_subject_to_db(code: str, name: str) -> dict:
    """
    將新招考科別代碼與名稱寫入資料庫（待後端實作，目前為測試用）

    Args:
        code: 新科別代碼（大寫）。
        name: 新科別名稱。

    Returns:
        dict: 強制必須回傳固定格式的 3 鍵字典：
            - success (bool): 新增是否成功（True / False）。
            - error (str): 失敗原因或錯誤訊息；成功時為空字串 ""。
            - subjects (list[dict]): 資料庫目前最新的全部科別列表（即使失敗仍須回傳現值）。
    """
    print(f"新增科別至資料庫：{code}（{name}）")
    subjects = get_all_subject_data_from_db()
    if any(s["code"] == code for s in subjects):
        return {"success": False, "error": f"科別代碼 {code} 已存在", "subjects": subjects}

    subjects.append({"code": code, "name": name, "count": 0})
    return {"success": True, "error": "", "subjects": subjects}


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


### 測試
def update_subject_to_db(old_code: str, new_code: str, new_name: str) -> dict:
    """
    修改資料庫中既有招考科別的代碼或名稱（待後端實作，目前為測試用）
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
    print(f"將科別 {old_code} 修改為：{new_code}（{new_name}）")
    subjects = get_all_subject_data_from_db()
    if new_code != old_code and any(s["code"] == new_code for s in subjects):
        return {"success": False, "error": f"科別代碼 {new_code} 已存在", "subjects": subjects}

    target = next((s for s in subjects if s["code"] == old_code), None)
    if target is None:
        return {"success": False, "error": "找不到要修改的科別代碼", "subjects": subjects}

    target["code"] = new_code
    target["name"] = new_name
    return {"success": True, "error": "", "subjects": subjects}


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


### 測試
def get_subject_events_from_db(subject_code: str) -> list:
    """
    從資料庫取得指定科別曾開缺招考的場次列表（待後端實作，目前為測試用假資料）

    Args:
        subject_code: 科別代碼。

    Returns:
        list[dict]: 強制必須回傳固定格式的場次列表，每筆包含 code 與 title；
            查無資料時回傳空列表 []。
    """
    print(f"查詢科別 {subject_code} 曾開缺招考的場次列表")
    return [
        {
            "code": "11402",
            "title": "114學年度代理教師甄選（一招）",
        },
        {
            "code": "11402",
            "title": "114學年度代理教師甄選（一招）",
        },
    ]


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
