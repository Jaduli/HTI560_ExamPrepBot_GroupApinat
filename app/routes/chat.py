import json
import logging
from flask import Blueprint, jsonify, request

from app.services.ai_service import generate_chat_reply
from app.utils.file_handling import extract_study_material_text
from app.utils.get import get_str

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)


@chat_bp.post("/api/chat")
async def chat():
    """
    Handles chat requests by processing user messages, message history,
    and uploaded study material. Validates the input, generates an AI response,
    and returns the reply along with any extracted study text.

    Returns 400 if user data is invalid,
    413 (Content Too Large) in case context exceeds limit,
    500 in case of invalid configuration,
    502 in case of invalid response from API
    """
    data = request.form.to_dict()

    if not data or not isinstance(data, dict):
        return jsonify({"error": "Missing or invalid request body."}), 400

    # Get and validate user data
    try:
        user_message = get_str(data, "message")
        assistant_action = get_str(data, "assistant_action")
        raw_history = get_str(data, "message_history")
        message_history = json.loads(raw_history) if raw_history else None
        raw_question = get_str(data, "current_question")
        current_question = json.loads(raw_question) if raw_question else None
        raw_session_summary = get_str(data, "session_summary")
        session_summary = json.loads(raw_session_summary) if raw_session_summary else None
    except json.JSONDecodeError:
        return jsonify(
            {"error": "Message history, current question, and session summary must be valid JSON."}
        ), 400
    except TypeError as error:
        return jsonify({"error": str(error)}), 400

    if not user_message:
        return jsonify({"error": "User message must not be empty."}), 400

    # User file can be used as context
    file_text = None

    file = request.files.get("file")
    if file and file.filename:
        # New file, extract text
        try:
            file_text = extract_study_material_text(file)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
    else:
        # Existing file, use as context
        file_text = get_str(data, "file_text")

    try:
        result, error = await generate_chat_reply(
            user_message,
            message_history,
            file_text,
            assistant_action,
            current_question=current_question,
            session_summary=session_summary,
        )

        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status

        response_payload = {"reply": result, "extracted_file_text": file_text}

        return jsonify(response_payload), 200

    except Exception:
        logger.exception("Failed to generate reply")
        return jsonify({"error": "Failed to generate response."}), 500
