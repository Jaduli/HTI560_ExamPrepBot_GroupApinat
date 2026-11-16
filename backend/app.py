import logging
import os
from typing import Any
from dotenv import load_dotenv

from flask import Flask, jsonify, request
from flask_cors import CORS

from services.ai_service import generate_reply

from utils.json import (
  get_str, 
  get_list, 
  get_int, 
  get_bool, 
  get_content_json
)

load_dotenv()

API_PROVIDER = os.getenv("API_PROVIDER", "").lower()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

MAX_MESSAGE_LENGTH = 4000

@app.get("/api/health")
def health():
    valid_provider = API_PROVIDER in ["groq", "deepseek", "openai"]

    if not valid_provider:
        logger.error("Unrecognized API provider.")

    return jsonify({"ok": True, "configured": bool(os.getenv("API_KEY") and valid_provider)}), 200


@app.post("/api/chat")
async def chat():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "JSON request body missing."}), 400

    message = get_str(data, "message")

    if not message:
        return jsonify({"error": "Message must not be empty."}), 400

    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({"error": "Message too long."}), 400

    try:
        result, error = await generate_reply(message)

        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status

        return jsonify({"reply": result}), 200

    except Exception:
        logger.exception("Failed to generate reply")
        return jsonify({"error": "Failed to generate response."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
