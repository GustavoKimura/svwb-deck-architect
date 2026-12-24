from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.schemas import SettingsUpdate, SyncRequest
from app.config import CONFIG
from app.domain.constants import (
    ALLOWED_CLASSES,
    LEADER_CLASS,
    PLAYABLE_CARD_TYPES,
    RARITIES,
    SVWB_RULES_PROMPT,
)
from app.repositories.card_repo import (
    get_active_keywords,
    get_card_counts,
    get_rotation_sets,
)
from app.repositories.deck_repo import count_decks
from app.repositories.settings_repo import set_setting
from app.services.ai_service import resolve_ai_config
from app.services.sync_service import sync_from_official

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health() -> dict[str, Any]:
    counts = get_card_counts()
    ai_cfg = resolve_ai_config()
    return {
        "status": "ok",
        "leader_class": LEADER_CLASS,
        "format": "rotation",
        **counts,
        "decks_count": count_decks(),
        "rotation_sets": get_rotation_sets(),
        "ai_provider": ai_cfg["provider"],
        "ai_model": ai_cfg["model"],
    }


@router.get("/meta")
def meta() -> dict[str, Any]:
    return {
        "leader_class": LEADER_CLASS,
        "allowed_classes": list(ALLOWED_CLASSES),
        "types": list(PLAYABLE_CARD_TYPES),
        "rarities": list(RARITIES),
        "keywords": get_active_keywords(),
        "rules_prompt": SVWB_RULES_PROMPT,
        "sets": list(reversed(get_rotation_sets())),
    }


@router.get("/settings")
def read_settings() -> dict[str, Any]:
    ai_cfg = resolve_ai_config()
    return {
        "ai_provider": ai_cfg["provider"],
        "ai_model": ai_cfg["model"],
        "ai_base_url": ai_cfg["base_url"],
        "ollama_base_url": CONFIG.ollama_base_url,
        "keys_configured": {
            "gemini": bool(CONFIG.gemini_api_key),
            "openai": bool(CONFIG.openai_api_key),
            "anthropic": bool(CONFIG.anthropic_api_key),
        },
    }


@router.put("/settings")
def write_settings(body: SettingsUpdate) -> dict[str, Any]:
    if body.ai_provider is not None:
        set_setting("ai_provider", body.ai_provider.strip().lower())
    if body.ai_model is not None:
        set_setting("ai_model", body.ai_model.strip())
    if body.ai_base_url is not None:
        set_setting("ai_base_url", body.ai_base_url.strip())
    return read_settings()


@router.post("/cards/sync")
async def sync_cards(req: SyncRequest) -> dict[str, Any]:
    try:
        return await sync_from_official(
            include_tokens=req.include_tokens,
            max_pages=req.max_pages,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sync failed: {exc}") from exc
