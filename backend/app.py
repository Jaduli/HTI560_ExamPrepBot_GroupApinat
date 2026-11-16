import json
import logging
import os
from typing import Any
from dotenv import load_dotenv

from flask import Flask, jsonify, request
from flask_cors import CORS

from services.ai_service import generate_reply
from utils.file_handling import extract_pdf_text

from utils.get import (
  get_str, 
  get_list, 
  get_int, 
  get_bool
)

load_dotenv()

API_PROVIDER = os.getenv("API_PROVIDER", "").lower()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

API_PROVIDERS = ["groq", "deepseek", "openai"]

@app.get("/api/health")
def health():
    valid_provider = API_PROVIDER in API_PROVIDERS

    if not valid_provider:
        logger.error("Unrecognized API provider.")

    return jsonify({"ok": True, "configured": bool(os.getenv("API_KEY") and valid_provider)}), 200


"""
/chat

Handles chat requests by processing user messages, message history,
and uploaded PDF files. Validates the input, generates an AI response,
and returns the reply along with any extracted PDF text.

User actions can be used to generate a certain type of response, e.g.
a multiple choice question.

Returns 400 if user data is invalid,
413 (Content Too Large) in case context exceeds limit,
500 in case of invalid configuration,
502 in case of invalid response from API
"""
@app.post("/api/chat")
async def chat():
    data = request.form.to_dict()

    if not data or not isinstance(data, dict):
        return jsonify({"error": "Missing or invalid request body."}), 400

    # Get and validate user data
    try:
        user_message = get_str(data, "message")
        user_action = get_str(data, "user_action")
        message_history = json.loads(get_str(data, "message_history"))
    except json.JSONDecodeError:
        return jsonify({"error": "Message history must be valid JSON."}), 400
    except TypeError as error:
        return jsonify({"error": str(error)}), 400

    if not user_message:
        return jsonify({"error": "User message must not be empty."}), 400

    # User PDF can be used as context
    pdf_file = request.files.get("pdf_file")
    pdf_text = None

    if pdf_file and pdf_file.filename:
        # New file, extract text
        try:
            pdf_text = extract_pdf_text(pdf_file)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
    else:
        # Existing file, use as context
        pdf_text = get_str(data, "pdf_text")

    try:
        result, error = await generate_reply(user_message, message_history,
                                             pdf_text, user_action)

        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status

        return jsonify({"reply": result, "extracted_pdf_text": pdf_text}), 200
    except Exception:
        logger.exception("Failed to generate reply")
        return jsonify({"error": "Failed to generate response."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
