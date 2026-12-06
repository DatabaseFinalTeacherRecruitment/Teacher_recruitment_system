from flask import Flask
from routes.auth import auth_bp
from routes.candidates import candidates_bp
from routes.events import events_bp
from routes.profile import profile_bp
from routes.subjects import subjects_bp
from school_config import SCHOOL_NAME

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-in-production"
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.context_processor
def inject_school_info():
    return {"school_name": SCHOOL_NAME}


app.register_blueprint(auth_bp)
app.register_blueprint(events_bp)
app.register_blueprint(candidates_bp)
app.register_blueprint(subjects_bp)
app.register_blueprint(profile_bp)


if __name__ == "__main__":
    # app.run(debug=True, port=5000)
    app.run(host="0.0.0.0", debug=True, port=41251)
