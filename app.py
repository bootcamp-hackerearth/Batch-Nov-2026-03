from flask import Flask, jsonify
from config import DATABASE_URL
from extensions import db
import coding.models

def create_app():
    app = Flask(__name__)

    app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    @app.get("/")
    def home():
        return jsonify({"message": "Medical Coding API is running"})

    return app


if __name__ == "__main__":
    app = create_app()
    app.run()