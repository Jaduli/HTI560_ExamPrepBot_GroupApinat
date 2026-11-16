import os
import json

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.deepseek.llm import DeepSeekLLMService
from pipecat.services.groq.llm import GroqLLMService

API_PROVIDER = os.getenv("API_PROVIDER", "").lower()
API_KEY = os.getenv("API_KEY")
AI_MODEL = os.getenv("AI_MODEL")

SYSTEM_PROMPT = "You are a helpful, concise assistant. Respond in plain text with a maximum on 30 words."
MAX_RETURN_TOKENS = 1200
MAX_CONTENT_LENGTH = 40000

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

async def generate_reply(content, message_history=None, pdf_text=None):
    messages = []

    if pdf_text:
        messages.append({
            "role": "user",
            "content": f"Reference PDF context (use as material):\n{pdf_text}",
        })

    messages.extend(validate_message_history(list(message_history or [])))
    messages.append({"role": "user", "content": content})

    if sum(len(message["content"]) for message in messages) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 400)

    context = LLMContext(messages=messages)

    llm = None

    match API_PROVIDER:
        case "openai":            
            llm = OpenAILLMService(
                api_key=os.environ["API_KEY"],
                settings=OpenAILLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )
        case "deepseek":
            llm = DeepSeekLLMService(
                api_key=os.environ["API_KEY"],
                settings=DeepSeekLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )
        case "groq":
            llm = GroqLLMService(
                api_key=os.environ["API_KEY"],
                settings=GroqLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )

    if not llm:
        return None, ("Error: Invalid provider. Check .env for available providers.", 500)
    if not API_KEY:
        return None, ("Error: API_KEY is missing.", 500)

    result = await llm.run_inference(context, max_tokens=MAX_RETURN_TOKENS)

    if not result:
        return None, ("Error: The AI returned an empty response.", 500)

    # Debug
    print("System instruction:\n", SYSTEM_PROMPT)
    print(json.dumps(context.messages, ensure_ascii=False, indent=2))

    return result, None