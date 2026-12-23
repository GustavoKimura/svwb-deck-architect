import json
import re
from typing import Any

import httpx

from app.config import CONFIG
from app.database import get_setting
from app.rules import SVWB_RULES_PROMPT, validate_deck


def resolve_ai_config() -> dict[str, str]:
    provider = (
        (get_setting("ai_provider", CONFIG.default_ai_provider) or "prompt")
        .strip()
        .lower()
    )
    model = (get_setting("ai_model", CONFIG.default_ai_model) or "").strip()
    base_url = (
        (get_setting("ai_base_url", CONFIG.default_ai_base_url) or "")
        .strip()
        .rstrip("/")
    )
    if not model:
        defaults = {
            "gemini": "gemini-2.5-pro",
            "openai": "gpt-4.1",
            "anthropic": "claude-sonnet-4-20250514",
            "ollama": "qwen2.5:14b",
            "prompt": "prompt-export",
        }
        model = defaults.get(provider, "")
    return {
        "provider": provider,
        "model": model,
        "base_url": base_url,
    }


def _format_card_line(
    c: dict[str, Any], include_owned: bool, prioritize_owned: bool
) -> str:
    stats = (
        f"{c['atk']}/{c['life']}" if c["card_type"] == "Follower" else c["card_type"]
    )
    traits = ",".join(c["traits"]) if c["traits"] else "-"
    skill = " | ".join(line for line in c["skill_text"].splitlines() if line)
    evo = " | ".join(line for line in c["evo_skill_text"].splitlines() if line)
    evo_part = f" || EVO: {evo}" if evo else ""
    rel_part = f" || Refs:{','.join(c['related_ids'])}" if c.get("related_ids") else ""
    if include_owned:
        owned_tag = f"owned:{c.get('owned', 0)}"
        if prioritize_owned and c.get("owned", 0) == 0:
            owned_tag = "owned:0(craft)"
        set_tag = (
            f"S{c['card_set_id'] - 10000}" if c["card_set_id"] != 10000 else "BASIC"
        )
        return (
            f"[{c['card_id']}] {c['name']} | {c['card_class']} | {set_tag} | {c['rarity']} | "
            f"PP:{c['cost']} | {stats} | {owned_tag} | Traits:{traits} | {skill}{evo_part}{rel_part}"
        )
    return (
        f"[{c['card_id']}] {c['name']} | {c['card_class']} | {c['card_type']} | "
        f"PP:{c['cost']} | {stats} | Traits:{traits} | {skill}{evo_part}"
    )


def compact_pool_for_prompt(cards: list[dict[str, Any]], prioritize_owned: bool) -> str:
    sorted_cards = sorted(
        cards,
        key=lambda c: (
            c["card_class"] != "Neutral",
            -c["card_set_id"],
            c["cost"],
            c["name"],
        ),
    )
    return "\n".join(_format_card_line(c, True, prioritize_owned) for c in sorted_cards)


def compact_related_for_prompt(related_cards: list[dict[str, Any]]) -> str:
    sorted_rel = sorted(
        related_cards, key=lambda c: (c["card_type"], c["cost"], c["name"])
    )
    return "\n".join(_format_card_line(c, False, False) for c in sorted_rel)


def build_prompt_pack(
    goal: str,
    leader_class: str,
    fmt: str,
    archetype: str,
    prioritize_owned: bool,
    cards: list[dict[str, Any]],
    related_cards: list[dict[str, Any]] | None = None,
) -> dict[str, str]:
    system_prompt = "\n".join(
        [
            "You are a Grand Master Shadowverse: Worlds Beyond deck architect specializing in combo math and Rotation deckbuilding.",
            SVWB_RULES_PROMPT,
            "STRICT OUTPUT RULES:",
            "1. Return ONLY a single valid JSON object matching the schema below. No markdown fences.",
            "2. Use ONLY card_id values from CARD POOL. NEVER put tokens, Crests, or Faiths from REFERENCED TOKENS/CRESTS/FAITHS into the decklist.",
            "3. Total count MUST equal EXACTLY 40. Max 3 copies per card name (reprints share the limit).",
            "4. Verify OTK lethal math step by step with exact PP, EP/SEP turns, Bonus PP distinction (never grants max PP), follower board space (max 5), and exact token/Crest/Faith effects.",
            "5. Output all text in English.",
            'SCHEMA: {"deck_name":"string","archetype":"string","summary":"string","otk_line":["step 1","step 2"],"mulligan_guide":"string","substitutions":[{"missing_card_id":"string","replace_with_card_id":"string","reason":"string"}],"cards":[{"card_id":"string","count":3}]}',
        ]
    )

    pool_text = compact_pool_for_prompt(cards, prioritize_owned)
    sections = [
        f"CLASS: {leader_class}",
        f"FORMAT: {fmt}",
        f"ARCHETYPE: {archetype}",
        f"PRIORITIZE OWNED COPIES: {'YES' if prioritize_owned else 'NO'}",
        f"USER GOAL: {goal}",
        "",
        f"CARD POOL ({len(cards)} legal non-token cards):",
        pool_text,
    ]

    if related_cards:
        sections.extend(
            [
                "",
                f"REFERENCED TOKENS, CRESTS & FAITHS ({len(related_cards)} non-deckable reference entries):",
                compact_related_for_prompt(related_cards),
            ]
        )

    user_prompt = "\n".join(sections)

    return {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "combined": f"SYSTEM:\n{system_prompt}\n\nUSER:\n{user_prompt}",
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(
        r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE
    )
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start : end + 1]
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("AI output did not return a JSON object")
    return data


async def _call_gemini(system_prompt: str, user_prompt: str, model: str) -> str:
    if not CONFIG.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.35,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            url, params={"key": CONFIG.gemini_api_key}, json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def _call_openai(
    system_prompt: str, user_prompt: str, model: str, base_url: str
) -> str:
    if not CONFIG.openai_api_key and not base_url:
        raise ValueError("OPENAI_API_KEY is missing in .env")
    endpoint = f"{base_url or 'https://api.openai.com/v1'}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if CONFIG.openai_api_key:
        headers["Authorization"] = f"Bearer {CONFIG.openai_api_key}"
    payload = {
        "model": model,
        "temperature": 0.35,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def _call_anthropic(system_prompt: str, user_prompt: str, model: str) -> str:
    if not CONFIG.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is missing in .env")
    headers = {
        "x-api-key": CONFIG.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": 4096,
        "temperature": 0.35,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages", headers=headers, json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]


async def _call_ollama(
    system_prompt: str, user_prompt: str, model: str, base_url: str
) -> str:
    endpoint = f"{base_url or CONFIG.ollama_base_url}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(endpoint, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"]


async def generate_deck_with_ai(
    goal: str,
    leader_class: str,
    fmt: str,
    archetype: str,
    prioritize_owned: bool,
    pool_cards: list[dict[str, Any]],
    all_cards_by_id: dict[str, dict[str, Any]],
    related_cards: list[dict[str, Any]] | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
) -> dict[str, Any]:
    cfg = resolve_ai_config()
    provider = (provider_override or cfg["provider"]).strip().lower()
    model = (model_override or cfg["model"]).strip()
    base_url = cfg["base_url"]

    pack = build_prompt_pack(
        goal, leader_class, fmt, archetype, prioritize_owned, pool_cards, related_cards
    )
    if provider == "prompt":
        return {
            "mode": "prompt",
            "provider": "prompt",
            "model": "prompt-export",
            "prompt_pack": pack,
        }

    if provider == "gemini":
        raw_text = await _call_gemini(pack["system_prompt"], pack["user_prompt"], model)
    elif provider == "openai":
        raw_text = await _call_openai(
            pack["system_prompt"], pack["user_prompt"], model, base_url
        )
    elif provider == "anthropic":
        raw_text = await _call_anthropic(
            pack["system_prompt"], pack["user_prompt"], model
        )
    elif provider == "ollama":
        raw_text = await _call_ollama(
            pack["system_prompt"], pack["user_prompt"], model, base_url
        )
    else:
        raise ValueError(f"Unsupported AI provider: {provider}")

    proposal = _extract_json_object(raw_text)
    validation = validate_deck(
        proposal.get("cards", []),
        all_cards_by_id,
        leader_class,
        fmt,
    )

    return {
        "mode": "generated",
        "provider": provider,
        "model": model,
        "proposal": {
            "deck_name": proposal.get("deck_name", f"{leader_class} {archetype}"),
            "archetype": proposal.get("archetype", archetype),
            "summary": proposal.get("summary", ""),
            "otk_line": proposal.get("otk_line", []),
            "mulligan_guide": proposal.get("mulligan_guide", ""),
            "substitutions": proposal.get("substitutions", []),
            "cards": proposal.get("cards", []),
        },
        "validation": validation,
        "prompt_pack": pack,
    }
