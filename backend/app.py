import json
import logging
import os
from typing import Any
from dotenv import load_dotenv

from flask import Flask, jsonify, request
from flask_cors import CORS

from services.ai_service import generate_reply
from utils.file_handling import extract_pdf_text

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

MAX_HISTORY_MESSAGES = 20
MAX_HISTORY_LENGTH = 20000


@app.get("/api/health")
def health():
    valid_provider = API_PROVIDER in ["groq", "deepseek", "openai"]

    if not valid_provider:
        logger.error("Unrecognized API provider.")

    return jsonify({"ok": True, "configured": bool(os.getenv("API_KEY") and valid_provider)}), 200


@app.post("/api/chat")
async def chat():
    pdf_text = None
    user_message = get_str(request.form.get("message", ""))

    try:
        message_history = get_list(json.loads(request.form.get("message_history")))
    except json.JSONDecodeError:
        return jsonify({"error": "Message history must be valid JSON."}), 400

    if len(message_history) > MAX_HISTORY_MESSAGES:
        return jsonify({"error": "Message history must contain at most 20 messages."}), 400

    pdf_file = request.files.get("pdf_file")
    if pdf_file and pdf_file.filename:
        try:
            # Extract new file text
            pdf_text = extract_pdf_text(pdf_file)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
    else:
        # Get existing file as context
        pdf_text = request.form.get("pdf_text", "").strip()

    if not user_message and not pdf_text:
        return jsonify({"error": "Content must not be empty."}), 400

    if not user_message:
        user_message = "Summarize the attached PDF."

    try:
        result, error = await generate_reply(user_message, message_history, pdf_text)

        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status

        return jsonify({"reply": result, "extracted_pdf_text": pdf_text}), 200

    except Exception:
        logger.exception("Failed to generate reply")
        return jsonify({"error": "Failed to generate response."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
