from flask import Blueprint, jsonify, session

candidates_bp = Blueprint("candidates", __name__)


### 測試
def get_candidates_from_db() -> list:
    """
    從資料庫取得全體註冊考生的摘要資料列表（待後端實作，目前為測試用假資料）

    Returns:
        list[dict]: 強制必須回傳固定格式的考生摘要列表，每筆包含 user_id、name、id_number、
            phone、highest_education、cert_subjects、latest_experience、prelim_count、
            prelim_avg、secondary_count、secondary_avg；查無資料時回傳空列表 []。
    """
    print("查詢全體註冊考生摘要列表")
    return [
        {
            "user_id": "1",
            "name": "林雅婷",
            "id_number": "A223456789",
            "phone": "0912-345-678",
            "highest_education": "國立臺灣師範大學 國文研究所 (碩士)",
            "cert_subjects": ["國文科"],
            "latest_experience": "新北市立板橋高級中學 (代理教師)",
            "prelim_count": 3,
            "prelim_avg": 85.83,
            "secondary_count": 3,
            "secondary_avg": 89.83,
        },
        {
            "user_id": "2",
            "name": "林雅婷",
            "id_number": "A223456789",
            "phone": "0912-345-678",
            "highest_education": "國立臺灣師範大學 國文研究所 (碩士)",
            "cert_subjects": ["國文科", "數學科"],
            "latest_experience": "新北市立板橋高級中學 (代理教師)",
            "prelim_count": 0,
            "prelim_avg": None,
            "secondary_count": 0,
            "secondary_avg": None,
        },
    ]


@candidates_bp.route("/api/admin/get-candidates", methods=["GET"])
def get_candidates():
    """
    取得全體註冊考生的摘要資料列表，供管理主頁「全體註冊考生資料」頁籤渲染使用

    Returns:
        JSON 回應，包含 ok、error 與 candidates 列表。
    """
    # 確認身份
    if session.get("role") != "admin":
        return_json = {"ok": False, "error": "未授權存取", "candidates": []}
        return jsonify(return_json), 401

    # 查詢資料庫
    candidates = get_candidates_from_db()

    # return
    return_json = {"ok": True, "error": "", "candidates": candidates}
    return jsonify(return_json), 200
