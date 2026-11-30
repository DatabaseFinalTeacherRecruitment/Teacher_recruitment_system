import os
import secrets

from flask import Flask
from routes.candidate_portal import candidate_portal_bp
from routes.profile import profile_bp
from routes.subjects import subjects_bp
from school_config import SCHOOL_NAME

app = Flask(__name__)
# 簽署登入 Cookie 的金鑰：有設定環境變數 FLASK_SECRET_KEY 就用它，否則每次啟動隨機產生（重啟後需重新登入）
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
# 兩個網站都在 localhost，Cookie 不分埠號；各用不同名稱，避免登入其中一個就登出另一個
app.config["SESSION_COOKIE_NAME"] = "candidate_session"

app.config["SCHOOL_NAME"] = SCHOOL_NAME  # 匯出 PDF 的表頭使用

@app.context_processor
def inject_school_info():
    return {"school_name": SCHOOL_NAME}


app.register_blueprint(candidate_portal_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(subjects_bp)


if __name__ == "__main__":
    # 預設只給本機連線、不開 debug。debug 錯誤頁可直接執行程式，對外開放（0.0.0.0）時務必關閉。
    # 要讓其他電腦連線：設定環境變數 FLASK_HOST=0.0.0.0；本機開發要 debug：FLASK_DEBUG=1
    app.run(host=os.getenv("FLASK_HOST", "127.0.0.1"), debug=os.getenv("FLASK_DEBUG") == "1", port=41252)
