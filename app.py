from flask import Flask, render_template
from routes.mock_scores_api import scores_bp
# from routes.challenges_api import challenges_bp
# from routes.auth_api import auth_bp

def create_app():
    app = Flask(__name__)
    app.register_blueprint(scores_bp)
    # app.register_blueprint(challenges_bp)
    # app.register_blueprint(auth_bp)

    @app.get("/leaderboard")
    def leaderboard_page():
        return render_template("leaderboard.html")
    return app

if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
