from flask import Flask
from routes.candidate_portal import candidate_portal_bp
from routes.profile import profile_bp
from routes.subjects import subjects_bp
from school_config import SCHOOL_NAME

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-in-production"
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.context_processor
def inject_school_info():
    return {"school_name": SCHOOL_NAME}


app.register_blueprint(candidate_portal_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(subjects_bp)


if __name__ == "__main__":
    # app.run(debug=True, port=5001)
    app.run(host="0.0.0.0", debug=True, port=41252)
