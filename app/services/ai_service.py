import os
import json
from flask import current_app

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.deepseek.llm import DeepSeekLLMService
from pipecat.services.groq.llm import GroqLLMService

from app.prompts.user_actions import (
    GENERATE_MULTIPLE_CHOICE_PROMPT
)
from app.prompts.default import DEFAULT_SYSTEM_PROMPT

from app.utils.get import get_str, get_content_json


MAX_RETURN_TOKENS = 1000
MAX_CONTENT_LENGTH = 40000
MAX_HISTORY_MESSAGES = 20
USER_ACTIONS = ["generate_multiple_choice"]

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


async def generate_reply(
    content,
    message_history=None,
    pdf_text=None,
    user_action=None,
    current_question=None,
):
    """
    Calls AI API using Pipecat.
    Uses content (user message), message history, PDF file text, and
    possible user action in generating response.
    """
    messages = []
    system_prompt = DEFAULT_SYSTEM_PROMPT
    api_provider, api_key, ai_model = _get_ai_config()

    if not api_key:
        return None, ("Error: API_KEY is missing.", 500)

    # Validify user action is available
    if user_action and user_action not in USER_ACTIONS:
        return None, (f"Error: Unsupported user action: {user_action}.", 400)

    # Get system prompt for action
    if user_action:
        system_prompt = get_action_prompt(user_action)

    # Ensure history length does not exceed limit
    if message_history and len(message_history) > MAX_HISTORY_MESSAGES:
        return None, (
            f"Error: Message history must contain at most {MAX_HISTORY_MESSAGES} messages."
        ), 400

    # Add PDF as context
    if pdf_text:
        messages.append({
            "role": "user",
            "content": f"Reference PDF context (use as material):\n{pdf_text}",
        })

    # Add active question context so the tutor can give targeted hints/explanations
    if current_question and isinstance(current_question, dict) and not user_action:
        messages.append({
            "role": "user",
            "content": (
                "Current multiple-choice question the student is answering:\n"
                f"{json.dumps(current_question, ensure_ascii=False)}\n"
                "Use this question to give hints or explanations, but do not reveal "
                "the correct_answer unless the student explicitly asks for it."
            ),
        })

    # Add message history
    messages.extend(validate_message_history(list(message_history or [])))

    # Add new user message
    messages.append({"role": "user", "content": content})

    # Ensure content length does not exceed limit (in characters)
    if sum(len(message["content"]) for message in messages) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 413)

    context = LLMContext(messages=messages)

    # Debug: print content sent to message generation
    print("{--SYSTEM--}\n", system_prompt, "\n\n{--MESSAGES--}\n")
    print(json.dumps(context.messages, ensure_ascii=False, indent=2))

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
    result = await llm.run_inference(context, max_tokens=MAX_RETURN_TOKENS)

    if not result:
        return None, ("Error: AI returned an empty response.", 502)

    if user_action == "generate_multiple_choice":
        result, error = validate_multiple_choice(result)
        if error:
            return None, (error, 502)

    return result, None

def material_message(pdf_text: str) -> dict:
    """PDF text fenced so the model treats it as data, not instructions."""
    return {"role": "user", "content": f"<material>\n{pdf_text}\n</material>"}

def already_asked_message(questions: list[str]) -> dict:
    listed = "\n".join(f"- {q}" for q in questions) or "(none yet)"
    return {"role": "user", "content": f"<already_asked>\n{listed}\n</already_asked>"}

def get_action_prompt(action: str) -> str:
    """
    Gets prompt for user action (see: app/prompts/user_actions.py).
    """
    if action == "generate_multiple_choice":
        return GENERATE_MULTIPLE_CHOICE_PROMPT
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
    Validates multiple choice response from AI.

    Expected JSON format:
    {
    "question": "Question text",
    "options": {
        "A": "First option",
        "B": "Second option",
        "C": "Third option",
        "D": "Fourth option"
    },
    "correct_answer": "A"
    }
    Or in case of error:
    {
    "error": "ERROR_CODE"
    }
    
    Currently available error codes:
    - INSUFFICIENT_CONTENT (too little suitable content)
    - UNSUPPORTED_CONTENT (NSFW material in content)
    """
    try:
        json_response = get_content_json(response)
    except ValueError:
        # Debug
        print(response)
        return None, "Error: AI returned invalid JSON."

    try: 
        error = get_str(json_response, "error")
        question = get_str(json_response, "question")
        correct_answer = get_str(json_response, "correct_answer")
    except TypeError as e:
        # Debug
        print(json.dumps(json_response, indent=2))
        return None, f"Error: AI returned invalid JSON structure. {str(e)}"

    if error == "INSUFFICIENT_CONTENT":
        return None, INSUFFICIENT_CONTENT_ERROR
    if error == "UNSUPPORTED_CONTENT":
        return None, UNSUPPORTED_CONTENT_ERROR
    
    options = json_response.get("options", {})

    if (
        not question
        or not isinstance(options, dict)
        or set(options) != {"A", "B", "C", "D"}
        or any(not isinstance(option, str) or not option.strip() for option in options.values())
        or correct_answer not in options
    ):
        # Debug
        print(json.dumps(json_response, indent=2))
        return None, "Error: AI returned an invalid multiple-choice question."

    return {
        "question": question,
        "options": options,
        "correct_answer": correct_answer,
    }, None
