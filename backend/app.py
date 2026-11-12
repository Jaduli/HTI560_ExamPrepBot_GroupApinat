import logging
import os
from typing import Any
from dotenv import load_dotenv

from flask import Flask, jsonify, request
from flask_cors import CORS

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.deepseek.llm import DeepSeekLLMService
from pipecat.services.groq.llm import GroqLLMService

load_dotenv()

API_PROVIDER = os.getenv("API_PROVIDER")
API_KEY = os.getenv("API_KEY")
AI_MODEL = os.getenv("AI_MODEL")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")}})

SYSTEM_PROMPT = "You are a helpful, concise assistant. Respond in plain text with a maximum on 30 words."
MAX_MESSAGE_LENGTH = 4000
RESPONSE_TIMEOUT_SECONDS = 60

@app.get("/api/health")
def health():
    valid_provider = API_PROVIDER in ["Deepseek", "OpenAI"]

    if not valid_provider:
        logger.error("Unrecognized API provider.")

    return jsonify({"ok": True, "configured": bool(os.getenv("API_KEY") and valid_provider)}), 200

async def generate_reply(message):
    llm = None

    match API_PROVIDER:
        case "OpenAI":            
            llm = OpenAILLMService(
                api_key=os.environ["API_KEY"],
                settings=OpenAILLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )
        case "Deepseek":
            llm = DeepSeekLLMService(
                api_key=os.environ["API_KEY"],
                settings=DeepSeekLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )
        case "Groq":
            llm = GroqLLMService(
                api_key=os.environ["API_KEY"],
                settings=GroqLLMService.Settings(
                    model=AI_MODEL,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )

    if not llm:
        return "Error: Invalid provider. Check .env for available providers."

    context = LLMContext(
        messages=[
            {"role": "user", "content": message}
        ]
    )

    return await llm.run_inference(context)

@app.post("/api/chat")
async def chat():
    if not API_KEY:
        return jsonify({"error": "API_KEY is missing."}), 503

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "JSON request body missing."}), 400

    message = data.get("message")

    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "Message must not be empty."}), 400

    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({"error": "Message too long."}), 400

    try:
        reply = await generate_reply(message.strip())

        if not reply:
            return jsonify({
                "error": "The assistant returned an empty reply."
            }), 502

        return jsonify({"reply": reply}), 200

    except Exception:
        logger.exception("Failed to generate reply")
        return jsonify({"error": "Failed to generate response."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
