import os
from datetime import timedelta
from flask import Flask, render_template
from dotenv import load_dotenv
from routes.scores_api import scores_bp
from routes.challenges_api import challenges_bp
from routes.auth_api import auth_bp

load_dotenv()

def create_app():
    app = Flask(__name__)
    app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=4)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    app.register_blueprint(auth_bp)
    app.register_blueprint(challenges_bp)
    app.register_blueprint(scores_bp)

    @app.get("/leaderboard")
    def leaderboard_page():
        return render_template("leaderboard.html")
    @app.get("/")
    def index_page():
        return render_template("index.html")
    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000)