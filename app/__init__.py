import logging
from flask import Flask
from flask_cors import CORS

from config import Config


def create_app(config_class=Config) -> Flask:
    logging.basicConfig(level=logging.INFO)

    app = Flask(__name__)
    app.config.from_object(config_class)
    CORS(app)

    from app.routes.main import main_bp
    from app.routes.chat import chat_bp
    from app.routes.actions import actions_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(actions_bp)

    return app
