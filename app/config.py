import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = Path(__file__).resolve().parent / "static"

load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Config:
    host: str = os.getenv("APP_HOST", "127.0.0.1")
    port: int = int(os.getenv("APP_PORT", "8000"))
    db_path: Path = DATA_DIR / "svwb.db"
    raw_cards_path: Path = DATA_DIR / "raw_cards.json"
    svwb_lang: str = os.getenv("SVWB_LANG", "en")
    svwb_delay: float = float(os.getenv("SVWB_REQUEST_DELAY", "0.35"))
    default_ai_provider: str = os.getenv("AI_PROVIDER", "prompt").strip().lower()
    default_ai_model: str = os.getenv("AI_MODEL", "").strip()
    default_ai_base_url: str = os.getenv("AI_BASE_URL", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    ollama_base_url: str = (
        os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    )


CONFIG = Config()
DATA_DIR.mkdir(parents=True, exist_ok=True)
