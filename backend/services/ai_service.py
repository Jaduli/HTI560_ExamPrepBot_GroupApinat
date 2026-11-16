import os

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

async def generate_reply(content, pdf_text=None):
    if pdf_text:
        content = f"{content}\n\nPDF context:\n{pdf_text}"

    if len(content) > MAX_CONTENT_LENGTH:
        return None, ("Error: Content too long.", 400)

    context = LLMContext(
        messages=[
            {"role": "user", "content": content}
        ]
    )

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

    # Debug
    print("{--Sent context--}\n" + content + "\n\n")

    result = await llm.run_inference(context, max_tokens=MAX_RETURN_TOKENS)

    if not result:
        return None, ("Error: The AI returned an empty response.", 500)

    return result, None