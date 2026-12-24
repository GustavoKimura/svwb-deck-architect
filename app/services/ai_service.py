import json
from typing import Any

from app.config import CONFIG
from app.domain.deck_parser import extract_json_candidate
from app.domain.validator import validate_deck
from app.repositories.settings_repo import get_setting
from app.services.ai_prompts import build_prompt_pack
from app.services.ai_providers import call_provider

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-pro",
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-20250514",
    "ollama": "qwen2.5:14b",
}


def resolve_ai_config() -> dict[str, str]:
    provider = (
        (get_setting("ai_provider", CONFIG.default_ai_provider) or "prompt")
        .strip()
        .lower()
    )
    stored_model = (get_setting("ai_model", CONFIG.default_ai_model) or "").strip()
    if stored_model == "prompt-export":
        stored_model = ""
    base_url = (
        (get_setting("ai_base_url", CONFIG.default_ai_base_url) or "")
        .strip()
        .rstrip("/")
    )
    effective_model = (
        ""
        if provider == "prompt"
        else (stored_model or DEFAULT_MODELS.get(provider, ""))
    )
    return {
        "provider": provider,
        "model": effective_model,
        "stored_model": stored_model,
        "base_url": base_url,
    }


def _parse_ai_json(text: str) -> dict[str, Any]:
    candidate = extract_json_candidate(text.strip()) or text.strip()
    data = json.loads(candidate)
    if not isinstance(data, dict):
        raise ValueError("AI output did not return a JSON object")
    return data


async def generate_deck_with_ai(
    goal: str,
    archetype: str,
    pool_cards: list[dict[str, Any]],
    all_cards_by_id: dict[str, dict[str, Any]],
    related_cards: list[dict[str, Any]] | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    current_deck_summary: str = "",
) -> dict[str, Any]:
    cfg = resolve_ai_config()
    provider = (provider_override or cfg["provider"]).strip().lower()
    clean_override = (model_override or "").strip()
    if clean_override == "prompt-export":
        clean_override = ""
    model = (
        ""
        if provider == "prompt"
        else (clean_override or cfg["stored_model"] or DEFAULT_MODELS.get(provider, ""))
    )
    base_url = cfg["base_url"]

    pack = build_prompt_pack(
        goal,
        archetype,
        pool_cards,
        related_cards,
        current_deck_summary=current_deck_summary,
    )
    if provider == "prompt":
        return {
            "mode": "prompt",
            "provider": "prompt",
            "model": "",
            "pool_size": len(pool_cards),
            "related_size": len(related_cards or []),
            "prompt_pack": pack,
        }

    raw_text = await call_provider(
        provider, model, base_url, pack["system_prompt"], pack["user_prompt"]
    )
    proposal = _parse_ai_json(raw_text)
    validation = validate_deck(proposal.get("cards", []), all_cards_by_id)
    gameplan = proposal.get("gameplan") or proposal.get("otk_line") or []

    return {
        "mode": "generated",
        "provider": provider,
        "model": model,
        "proposal": {
            "deck_name": proposal.get("deck_name", f"Runecraft {archetype}"),
            "archetype": proposal.get("archetype", archetype),
            "summary": proposal.get("summary", ""),
            "gameplan": gameplan,
            "mulligan_guide": proposal.get("mulligan_guide", ""),
            "cards": proposal.get("cards", []),
        },
        "validation": validation,
        "prompt_pack": pack,
    }
