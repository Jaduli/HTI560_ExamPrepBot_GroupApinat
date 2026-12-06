import logging
from flask import Blueprint, jsonify, render_template, request
import json

from app.services.ai_service import (
    INSUFFICIENT_CONTENT_ERROR,
    evaluate_short_essay_answer,
    generate_questions as generate_question_response,
)
from app.utils.file_handling import extract_study_material_text
from app.utils.get import get_str
from app.utils.text_processing import (
    clean_study_text,
    chunk_text,
    select_representative_chunks,
)

logger = logging.getLogger(__name__)
actions_bp = Blueprint("actions", __name__)

MAX_PREVIOUS_STEMS = 25


def _extract_question_stems(questions) -> list[str]:
    """Extract only the question text so deduplication uses minimal tokens."""
    stems: list[str] = []
    if not isinstance(questions, list):
        return stems
    for item in questions:
        if isinstance(item, dict):
            stem = item.get("question") or item.get("prompt") or item.get("statement")
            if isinstance(stem, str) and stem.strip():
                stems.append(stem.strip())
        elif isinstance(item, str) and item.strip():
            stems.append(item.strip())
    return stems


@actions_bp.post("/api/evaluate_essay")
async def evaluate_essay():
    data = request.form.to_dict()
    if not data:
        return jsonify({"error": "Missing or invalid request body."}), 400

    try:
        question = json.loads(get_str(data, "question"))
        student_answer = get_str(data, "student_answer")
        source_material = get_str(data, "source_material")
    except (TypeError, ValueError) as error:
        return jsonify({"error": f"Invalid essay evaluation request: {error}"}), 400

    if (
        not isinstance(question, dict)
        or question.get("type") != "short_essay"
        or not isinstance(question.get("question"), str)
        or not question["question"].strip()
        or not isinstance(question.get("expected_answer"), str)
        or not question["expected_answer"].strip()
        or not isinstance(question.get("key_points"), list)
        or not 2 <= len(question["key_points"]) <= 4
        or any(not isinstance(point, str) or not point.strip() for point in question["key_points"])
        or not student_answer
        or not source_material
    ):
        return jsonify({"error": "A valid short-essay question, answer, and study material are required."}), 400

    try:
        result, error = await evaluate_short_essay_answer(
            question,
            student_answer,
            source_material,
        )
        if error:
            error_message, status = error
            return jsonify({"error": error_message}), status
        return jsonify(result), 200
    except Exception:
        logger.exception("Failed to evaluate short-essay answer")
        return jsonify({"error": "Failed to evaluate short-essay answer."}), 500


@actions_bp.post("/api/generate_questions")
async def generate_questions():
    data = request.form.to_dict()
    if not data:
        return jsonify({"error": "Missing or invalid request body."}), 400

    try:
        question_type = get_str(data, "question_type")
        file_text = get_str(data, "file_text")
        challenge_level = (
            get_str(data, "challenge_level") or get_str(data, "difficulty") or "medium"
        )

        raw_previous = get_str(data, "previous_questions")
        previous_stems: list[str] = []
        if raw_previous:
            try:
                parsed = json.loads(raw_previous)
                if isinstance(parsed, list):
                    previous_stems = [q.strip() for q in parsed if isinstance(q, str) and q.strip()]
            except ValueError:
                pass

        try:
            chunk_offset = max(0, int(get_str(data, "chunk_offset") or 0))
        except ValueError:
            chunk_offset = 0
    except TypeError as error:
        return jsonify({"error": str(error)}), 400

    file = request.files.get("file")
    if file and file.filename:
        try:
            file_text = extract_study_material_text(file)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

    if not question_type:
        return jsonify({"error": "Question type must not be empty."}), 400
    if not file_text:
        return jsonify({"error": "Study material (PDF or PowerPoint) is required."}), 400

    cleaned_text = clean_study_text(file_text)
    if not cleaned_text:
        return jsonify({"error": "No readable study content was found in the file."}), 400

    all_chunks = chunk_text(cleaned_text)
    if all_chunks:
        start = chunk_offset % len(all_chunks)
        rotated_chunks = all_chunks[start:] + all_chunks[:start]
        selected_chunks = select_representative_chunks(rotated_chunks)
    else:
        selected_chunks = []

    try:
        all_questions: list = []
        chunks_processed = 0
        chunks_skipped = 0

        for chunk in selected_chunks:
            result, error = await generate_question_response(
                chunk,
                question_type,
                challenge_level=challenge_level,
                previous_questions=previous_stems[-MAX_PREVIOUS_STEMS:],
            )

            if error:
                error_message, status = error
                if error_message == INSUFFICIENT_CONTENT_ERROR:
                    chunks_processed += 1
                    chunks_skipped += 1
                    logger.info("Skipping chunk with insufficient question content.")
                    continue

                # If we hit a rate limit after already generating some questions,
                # return what we have instead of failing the whole quiz.
                if status == 429 and all_questions:
                    logger.warning(
                        "Hit rate limit after %d/%d chunks; returning partial quiz.",
                        chunks_processed,
                        len(selected_chunks),
                    )
                    break
                return jsonify({"error": error_message}), status

            chunks_processed += 1
            if isinstance(result, list):
                for item in result:
                    if isinstance(item, dict):
                        if question_type != "mixed":
                            item["type"] = question_type
                        item["source_material"] = chunk
                all_questions.extend(result)
                previous_stems.extend(_extract_question_stems(result))
            elif result:
                if isinstance(result, dict):
                    if question_type != "mixed":
                        result["type"] = question_type
                    result["source_material"] = chunk
                all_questions.append(result)

        if not all_questions:
            if selected_chunks and chunks_skipped == len(selected_chunks):
                return jsonify({"error": INSUFFICIENT_CONTENT_ERROR}), 502
            return jsonify({"error": "Could not generate questions from this material."}), 500

        for idx, item in enumerate(all_questions, start=1):
            if isinstance(item, dict):
                item["id"] = idx

        response_payload = {
            "reply": all_questions,
            "extracted_file_text": cleaned_text,
            "chunks_processed": chunks_processed,
            "total_chunks": len(all_chunks),
            "next_chunk_offset": (chunk_offset + 1) % len(all_chunks) if all_chunks else 0,
        }
        if question_type in ("multiple_choice", "true_false", "short_essay", "mixed"):
            response_payload["html"] = render_template(
                "partials/question_batch.html",
                questions=all_questions,
            )
        return jsonify(response_payload), 200
    except Exception:
        logger.exception("Failed to generate question")
        return jsonify({"error": "Failed to generate question."}), 500
