import os
import json

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.deepseek.llm import DeepSeekLLMService
from pipecat.services.groq.llm import GroqLLMService

from prompts.user_actions import (
    GENERATE_MULTIPLE_CHOICE_PROMPT
)
from prompts.default import DEFAULT_SYSTEM_PROMPT

from utils.get import get_content_json

API_PROVIDER = os.getenv("API_PROVIDER", "").lower()
API_KEY = os.getenv("API_KEY")
AI_MODEL = os.getenv("AI_MODEL")

MAX_RETURN_TOKENS = 1000
MAX_CONTENT_LENGTH = 40000

async def generate_reply(
    content, message_history=None, pdf_text=None, user_action=None
):
    messages = []
    system_prompt = DEFAULT_SYSTEM_PROMPT

    if user_action:
        system_prompt = get_action_prompt(user_action)

    # Add PDF as context
    if pdf_text:
        messages.append({
            "role": "user",
            "content": f"Reference PDF context (use as material):\n{pdf_text}",
        })

    # Add message history
    messages.extend(validate_message_history(list(message_history or [])))

    # Add new user message
    messages.append({"role": "user", "content": content})

    if sum(len(message["content"]) for message in messages) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 400)

    context = LLMContext(messages=messages)
    llm = None

    # Debug
    print("{--SYSTEM--}\n", system_prompt, "\n\n{--MESSAGES--}\n")
    print(json.dumps(context.messages, ensure_ascii=False, indent=2))

    match API_PROVIDER:
        case "openai":            
            llm = OpenAILLMService(
                api_key=os.environ["API_KEY"],
                settings=OpenAILLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=system_prompt,
                ),
            )
        case "deepseek":
            llm = DeepSeekLLMService(
                api_key=os.environ["API_KEY"],
                settings=DeepSeekLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=system_prompt,
                ),
            )
        case "groq":
            llm = GroqLLMService(
                api_key=os.environ["API_KEY"],
                settings=GroqLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=system_prompt,
                ),
            )

    if not llm:
        return None, ("Error: Invalid provider. Check .env for available providers.", 500)
    if not API_KEY:
        return None, ("Error: API_KEY is missing.", 500)

    result = await llm.run_inference(context, max_tokens=MAX_RETURN_TOKENS)

    if not result:
        return None, ("Error: AI returned an empty response.", 500)

    if (user_action == "generate_multiple_choice"):
        result, error = validate_multiple_choice(result)
        if (error):
            return None, (error, 500)

    return result, None


def get_action_prompt(action):    
    if action == "generate_multiple_choice":
        return GENERATE_MULTIPLE_CHOICE_PROMPT
    return DEFAULT_SYSTEM_PROMPT

def validate_message_history(message_history):
    validated_history = []
    expected_role = "user"
    for item in message_history:
        if (not isinstance(item, dict)
            or item.get("role") not in ("user", "assistant")
            or not isinstance(item.get("content"), str)
            or item["role"] != expected_role
            or not item["content"].strip()
        ):
            continue # Skip invalid items

        validated_history.append({"role": item["role"], "content": item["content"]})
        expected_role = "assistant" if expected_role == "user" else "user"

    return validated_history

def validate_multiple_choice(response):
    try:
        json_response = get_content_json(response)
    except ValueError:
        # Debug
        print(json.dumps(json_response, indent=2))
        return None, "Error: AI returned invalid JSON."

    question = json_response.get("question")
    options = json_response.get("options")
    correct_answer = json_response.get("correct_answer")

    if (not isinstance(question, str)
        or not question.strip()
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
        "correct_answer": correct_answer
    }, None