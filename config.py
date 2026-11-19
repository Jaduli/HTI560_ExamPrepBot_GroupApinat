import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    API_PROVIDER = os.getenv("API_PROVIDER", "").lower()
    API_KEY = os.getenv("API_KEY")
    AI_MODEL = os.getenv("AI_MODEL")
    API_PROVIDERS = ["groq", "deepseek", "openai"]
