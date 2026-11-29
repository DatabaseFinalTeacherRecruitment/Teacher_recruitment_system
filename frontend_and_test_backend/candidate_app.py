import os
import secrets

from flask import Flask
from routes.candidate_portal import candidate_portal_bp
from routes.profile import profile_bp
from routes.subjects import subjects_bp

app = Flask(__name__)
# 簽署登入 Cookie 的金鑰：有設定環境變數 FLASK_SECRET_KEY 就用它，否則每次啟動隨機產生（重啟後需重新登入）
app.secret_key = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
# 兩個網站都在 localhost，Cookie 不分埠號；各用不同名稱，避免登入其中一個就登出另一個
app.config["SESSION_COOKIE_NAME"] = "candidate_session"

SCHOOL_NAME = "臺大高級中學"
app.config["SCHOOL_NAME"] = SCHOOL_NAME


@app.context_processor
def inject_school_info():
    return {"school_name": SCHOOL_NAME}


app.register_blueprint(candidate_portal_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(subjects_bp)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
