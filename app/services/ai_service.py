import os
import json
import logging
from flask import current_app

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.deepseek.llm import DeepSeekLLMService
from pipecat.services.groq.llm import GroqLLMService

from app.prompts.user_actions import (
    SETUP_ASSISTANT_PROMPT,
)
from app.prompts.question_types import (
    GENERATE_MULTIPLE_CHOICE_PROMPT,
    GENERATE_TRUE_FALSE_PROMPT,
)
from app.prompts.default import DEFAULT_SYSTEM_PROMPT

from app.utils.get import get_str, get_content_json

logger = logging.getLogger(__name__)

MAX_RETURN_TOKENS = 1000
# Reasoning models (such as gpt-oss) spend part of this budget on hidden
# reasoning, so a lower limit can truncate the returned JSON.
MAX_QUESTION_RETURN_TOKENS = 4000
MAX_CONTENT_LENGTH = 40000
MAX_HISTORY_MESSAGES = 20
USER_ACTIONS = ["setup_assistant"]
QUESTION_TYPES = ["multiple_choice", "true_false"]
CHALLENGE_LEVELS = {"easy", "medium", "hard"}
CHALLENGE_LEVEL_GUIDANCE = {
    "easy": (
        "Test recall of one clearly stated fact, requiring one reasoning step. "
        "Use clear, concise options."
    ),
    "medium": (
        "Test explanation or comparison of related ideas explicitly covered in the material. "
        "Require a connection or a small number of reasoning steps."
    ),
    "hard": (
        "Connect multiple supported ideas or apply a principle explicitly taught in the material "
        "to a new scenario, requiring multiple reasoning steps. Use plausible distractors based "
        "on likely confusions in the material."
    ),
}

INSUFFICIENT_CONTENT_ERROR = "Error: User material does not contain sufficient content for question creation."
UNSUPPORTED_CONTENT_ERROR = "Error: User material contains unsupported or harmful material and cannot be used for question creation."


def _get_ai_config():
    """Reads provider settings from Flask config with os.getenv fallback."""
    if current_app:
        return (
            current_app.config.get("API_PROVIDER", "").lower(),
            current_app.config.get("API_KEY"),
            current_app.config.get("AI_MODEL"),
        )
    return (
        os.getenv("API_PROVIDER", "").lower(),
        os.getenv("API_KEY"),
        os.getenv("AI_MODEL"),
    )


async def _run_inference(system_prompt, messages, max_tokens=MAX_RETURN_TOKENS):
    context = LLMContext(messages=messages)
    api_provider, api_key, ai_model = _get_ai_config()

    if not api_key:
        return None, ("Error: API_KEY is missing.", 500)

    llm = None
    # Fetch Pipecat LLM service based on API provider
    match api_provider:
        case "openai":
            llm = OpenAILLMService(
                api_key=api_key,
                settings=OpenAILLMService.Settings(
                    model=ai_model,
                    system_instruction=system_prompt,
                ),
            )
        case "deepseek":
            llm = DeepSeekLLMService(
                api_key=api_key,
                settings=DeepSeekLLMService.Settings(
                    model=ai_model,
                    system_instruction=system_prompt,
                ),
            )
        case "groq":
            llm = GroqLLMService(
                api_key=api_key,
                settings=GroqLLMService.Settings(
                    model=ai_model,
                    system_instruction=system_prompt,
                ),
            )

    if not llm:
        return None, ("Error: Invalid API provider. Check .env for available providers.", 500)

    # Call AI with context
    try:
        result = await llm.run_inference(context, max_tokens=max_tokens)
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        if status_code == 429 or "429" in str(exc) or "rate_limit" in str(exc).lower():
            logger.warning("AI provider rate limit reached: %s", exc)
            return None, ("Error: AI rate limit reached. Please wait a moment and try again.", 429)
        raise

    if not result:
        return None, ("Error: AI returned an empty response.", 502)
    return result, None


async def generate_chat_reply(
    content,
    message_history=None,
    file_text=None,
    user_action=None,
    current_question=None,
):
    """
    Calls AI API using Pipecat.
    Uses content (user message), message history, file text, and
    possible user action in generating response.
    """
    messages = []
    system_prompt = DEFAULT_SYSTEM_PROMPT

    # Validify user action is available
    if user_action and user_action not in USER_ACTIONS:
        return None, (f"Error: Unsupported user action: {user_action}.", 400)

    # Get system prompt for action
    if user_action:
        system_prompt = get_action_prompt(user_action)

    # Ensure history length does not exceed limit
    if message_history and len(message_history) > MAX_HISTORY_MESSAGES:
        return None, (
            f"Error: Message history must contain at most {MAX_HISTORY_MESSAGES} messages.",
            400,
        )

    # Add study material as context
    if file_text:
        messages.append({
            "role": "user",
            "content": f"Reference study material (use as material):\n{file_text}",
        })

    # Add active question context so the tutor can give targeted hints/explanations
    if current_question and isinstance(current_question, dict) and not user_action:
        question_type = current_question.get("type")
        if question_type == "true_false":
            question_guidance = (
                "Use this question to give targeted hints or explanations. If the student asks why "
                "their true/false answer is wrong, explain the factual error and state the correct "
                "answer using the study material. Do not ask them to try again."
            )
        else:
            question_guidance = (
                "Use this question to give hints or explanations, but do not reveal "
                "the correct_answer unless the student explicitly asks for it."
            )
        messages.append({
            "role": "user",
            "content": (
                "Current practice question the student is answering:\n"
                f"{json.dumps(current_question, ensure_ascii=False)}\n"
                f"{question_guidance}"
            ),
        })

    # Add message history
    messages.extend(validate_message_history(list(message_history or [])))

    # Add new user message
    messages.append({"role": "user", "content": content})

    # Ensure content length does not exceed limit (in characters)
    if sum(len(message["content"]) for message in messages) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 413)

    result, error = await _run_inference(system_prompt, messages)
    if error:
        return None, error

    return result, None


async def generate_questions(
    file_text,
    question_type,
    challenge_level="medium",
    previous_questions=None,
):
    """
    Generates study questions from a chunk of cleaned study material.
    The AI chooses an appropriate number of questions for the chunk while
    avoiding repetition against `previous_questions`.
    """
    if question_type not in QUESTION_TYPES:
        return None, (f"Error: Unsupported question type: {question_type}.", 400)
    if not file_text:
        return None, ("Error: Study material is required.", 400)

    normalized_challenge_level = (challenge_level or "medium").strip().lower()
    if normalized_challenge_level not in CHALLENGE_LEVELS:
        normalized_challenge_level = "medium"

    dedup_instruction = ""
    if previous_questions:
        bullet_list = "\n".join(f"- {q}" for q in previous_questions if isinstance(q, str) and q.strip())
        if bullet_list:
            dedup_instruction = (
                "\n\nAlready generated questions (DO NOT repeat, reword, or test the exact same fact):\n"
                f"{bullet_list}"
            )

    messages = [
        {
            "role": "user",
            "content": f"Reference study material (use as material):\n{file_text}",
        },
        {
            "role": "user",
            "content": (
                f"Challenge level: {normalized_challenge_level}.\n"
                f"{CHALLENGE_LEVEL_GUIDANCE[normalized_challenge_level]}\n"
                "Challenge should come from the reasoning required, not obscure facts, confusing "
                "wording, or trick answers. Keep every question and correct answer grounded in the "
                "study material. If the requested level exceeds what the material supports, create "
                "a simpler supported question rather than inventing complexity.\n"
                "Decide how many distinct, high-value questions this excerpt genuinely supports "
                "(1 to 5 questions; skip filler or redundant facts). "
                "If the given section contains only filler, titles, introduction, or insufficient "
                "material, return the specified error code. Each question must be unique."
                f"{dedup_instruction}"
            ),
        },
    ]

    if sum(len(message["content"]) for message in messages) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 413)

    result, error = await _run_inference(
        get_question_prompt(question_type),
        messages,
        max_tokens=MAX_QUESTION_RETURN_TOKENS,
    )
    if error:
        return None, error

    print(result)

    if question_type == "multiple_choice":
        result, error = validate_multiple_choice(result)
        if error:
            return None, (error, 502)
    elif question_type == "true_false":
        result, error = validate_true_false(result)
        if error:
            return None, (error, 502)

    return result, None


def get_question_prompt(question_type: str) -> str:
    if question_type == "multiple_choice":
        return GENERATE_MULTIPLE_CHOICE_PROMPT
    if question_type == "true_false":
        return GENERATE_TRUE_FALSE_PROMPT
    return DEFAULT_SYSTEM_PROMPT


def get_action_prompt(action: str) -> str:
    """
    Gets prompt for user action (see: app/prompts/user_actions.py).
    """
    if action == "setup_assistant":
        return SETUP_ASSISTANT_PROMPT
    return DEFAULT_SYSTEM_PROMPT


def validate_message_history(message_history):
    """
    Validates message history JSON with user/assistant roles.
    """
    validated_history = []
    expected_role = "user"
    for item in message_history:
        if (
            not isinstance(item, dict)
            or item.get("role") not in ("user", "assistant")
            or not isinstance(item.get("content"), str)
            or item["role"] != expected_role
            or not item["content"].strip()
        ):
            continue  # Skip invalid items

        validated_history.append({"role": item["role"], "content": item["content"]})
        expected_role = "assistant" if expected_role == "user" else "user"

    return validated_history


def validate_multiple_choice(response):
    """
    Validates multiple choice response from AI (see: prompts/question_types.py).

    Currently available error codes:
    - INSUFFICIENT_CONTENT (too little suitable content)
    - UNSUPPORTED_CONTENT (NSFW material in content)
    """
    questions, error = _parse_question_response(response, "multiple-choice")
    if error:
        return None, error

    validated_questions = []
    for index, question_data in enumerate(questions, start=1):
        if not isinstance(question_data, dict):
            return None, "Error: AI returned an invalid JSON structure."

        try:
            question = get_str(question_data, "question")
            correct_answer = get_str(question_data, "correct_answer")
        except TypeError as error:
            return None, f"Error: AI returned invalid JSON structure. {str(error)}"

        options = question_data.get("options")
        question_id = question_data.get("id", index)
        if (
            isinstance(question_id, bool)
            or not isinstance(question_id, int)
            or question_id < 1
            or not question
            or not isinstance(options, dict)
            or set(options) != {"A", "B", "C", "D"}
            or any(not isinstance(option, str) or not option.strip() for option in options.values())
            or correct_answer not in options
        ):
            return None, "Error: AI returned an invalid multiple-choice question."

        validated_questions.append({
            "id": question_id,
            "type": "multiple_choice",
            "question": question,
            "options": options,
            "correct_answer": correct_answer,
        })

    return validated_questions, None


def validate_true_false(response):
    """Validate a true/false response and normalize its question type."""
    questions, error = _parse_question_response(response, "true/false")
    if error:
        return None, error

    validated_questions = []
    for index, question_data in enumerate(questions, start=1):
        if not isinstance(question_data, dict):
            return None, "Error: AI returned an invalid JSON structure."

        try:
            question = get_str(question_data, "question")
        except TypeError as error:
            return None, f"Error: AI returned invalid JSON structure. {str(error)}"

        question_id = question_data.get("id", index)
        correct_answer = question_data.get("correct_answer")
        if (
            isinstance(question_id, bool)
            or not isinstance(question_id, int)
            or question_id < 1
            or not question
            or not isinstance(correct_answer, bool)
        ):
            return None, "Error: AI returned an invalid true/false question."

        validated_questions.append({
            "id": question_id,
            "type": "true_false",
            "question": question,
            "correct_answer": correct_answer,
        })

    return validated_questions, None


def _parse_question_response(response, question_format):
    try:
        try:
            json_response = json.loads(response.strip())
        except json.JSONDecodeError:
            array_start = response.find("[")
            array_end = response.rfind("]")
            if array_start >= 0 and array_end > array_start:
                json_response = json.loads(response[array_start:array_end + 1])
            else:
                json_response = get_content_json(response)
    except (AttributeError, TypeError, ValueError):
        return None, "Error: AI returned invalid JSON."

    if isinstance(json_response, dict):
        try:
            error = get_str(json_response, "error")
        except TypeError as error:
            return None, f"Error: AI returned invalid JSON structure. {str(error)}"

        if error == "INSUFFICIENT_CONTENT":
            return None, INSUFFICIENT_CONTENT_ERROR
        if error == "UNSUPPORTED_CONTENT":
            return None, UNSUPPORTED_CONTENT_ERROR
        questions = [json_response]
    elif isinstance(json_response, list):
        questions = json_response
    else:
        return None, "Error: AI returned an invalid JSON structure."

    if not questions:
        return None, f"Error: AI returned an invalid {question_format} question."

    return questions, None
