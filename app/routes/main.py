import logging
from flask import Blueprint, current_app, jsonify, render_template

logger = logging.getLogger(__name__)
main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("partials/session_setup.html")


@main_bp.get("/api/health")
def health():
    api_provider = current_app.config.get("API_PROVIDER", "")
    api_providers = current_app.config.get("API_PROVIDERS", [])
    api_key = current_app.config.get("API_KEY")

    valid_provider = api_provider in api_providers
    if not valid_provider:
        logger.error("Unrecognized API provider.")

    return jsonify({"ok": True, "configured": bool(api_key and valid_provider)}), 200
