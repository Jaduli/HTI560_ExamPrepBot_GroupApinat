import logging
from flask import Blueprint, jsonify, render_template, request

from app.services.ai_service import generate_questions as generate_question_response
from app.utils.file_handling import extract_study_material_text
from app.utils.get import get_str

logger = logging.getLogger(__name__)
actions_bp = Blueprint("actions", __name__)


@actions_bp.post("/api/generate_questions")
async def generate_questions():
    data = request.form.to_dict()
    if not data:
        return jsonify({"error": "Missing or invalid request body."}), 400

    try:
        question_type = get_str(data, "question_type")
        pdf_text = get_str(data, "pdf_text")
        raw_number_of_questions = get_str(data, "number_of_questions")
    except TypeError as error:
        return jsonify({"error": str(error)}), 400

    try:
        number_of_questions = int(raw_number_of_questions)
    except ValueError:
        return jsonify({"error": "Number of questions must be an integer."}), 400

    pdf_file = request.files.get("pdf_file")
    if pdf_file and pdf_file.filename:
        try:
            pdf_text = extract_study_material_text(pdf_file)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

    if not question_type:
        return jsonify({"error": "Question type must not be empty."}), 400
    if not pdf_text:
        return jsonify({"error": "Study material (PDF or PowerPoint) is required."}), 400

    try:
        result, error = await generate_question_response(
            pdf_text,
            question_type,
            number_of_questions,
        )
        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status

        response_payload = {
            "reply": result,
            "extracted_pdf_text": pdf_text,
        }
        if question_type == "multiple_choice":
            response_payload["html"] = render_template(
                "partials/question_multiple_choice.html",
                questions=result,
            )
        return jsonify(response_payload), 200
    except Exception:
        logger.exception("Failed to generate question")
        return jsonify({"error": "Failed to generate question."}), 500