import json
import re
from typing import Any

from app.domain.constants import ALLOWED_CLASSES
from app.domain.validator import validate_deck


def extract_json_candidate(raw: str) -> str | None:
    fence = re.search(
        r"```(?:json)?\s*(\{.*\})\s*```", raw, flags=re.DOTALL | re.IGNORECASE
    )
    if fence:
        return fence.group(1)
    if raw.startswith("{") or ('"cards"' in raw and "{" in raw and "}" in raw):
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            return raw[start : end + 1]
    return None


def parse_deck_input(
    raw_text: str,
    cards_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    raw = raw_text.strip()
    json_candidate = extract_json_candidate(raw)

    if json_candidate is not None:
        try:
            data = json.loads(json_candidate)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            raise ValueError("JSON must be an object containing a 'cards' list")

        matched_json: list[dict[str, Any]] = []
        for entry in data["cards"]:
            if not isinstance(entry, dict):
                continue
            cid = str(entry.get("card_id", "")).strip()
            if not cid:
                continue
            try:
                count = int(entry.get("count", 0))
            except (TypeError, ValueError):
                count = 0
            if count > 0:
                matched_json.append({"card_id": cid, "count": count})

        val = validate_deck(matched_json, cards_by_id)
        gameplan = data.get("gameplan") or data.get("otk_line") or []
        summary = str(data.get("summary", "")).strip()
        mulligan = str(data.get("mulligan_guide", "")).strip()
        notes = f"{summary}\n\nMULLIGAN: {mulligan}".strip() if mulligan else summary
        return {
            "mode": "json",
            "deck_name": str(
                data.get("deck_name") or "Runecraft Rotation Deck"
            ).strip(),
            "archetype": str(data.get("archetype", "")).strip(),
            "summary": summary,
            "mulligan_guide": mulligan,
            "notes": notes,
            "gameplan": gameplan,
            "cards": matched_json,
            "unresolved": [],
            "validation": val,
        }

    by_name: dict[str, dict[str, Any]] = {}
    for card in cards_by_id.values():
        if card["is_token"] or not card["is_rotation"]:
            continue
        if card["card_class"] not in ALLOWED_CLASSES:
            continue
        key = card["name"].strip().lower()
        existing = by_name.get(key)
        if not existing or card["card_set_id"] > existing["card_set_id"]:
            by_name[key] = card

    matched: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = re.match(r"^(\d+)\s*[xX]?\s+(.+?)(?:\s*\[.*\])?$", line)
        if not m:
            continue
        count = max(1, min(3, int(m.group(1))))
        name = m.group(2).strip().lower()
        card = by_name.get(name)
        if not card:
            unresolved.append(raw_line.strip())
            continue
        matched.append({"card_id": card["card_id"], "count": count})

    val = validate_deck(matched, cards_by_id)
    return {
        "mode": "text",
        "cards": matched,
        "unresolved": unresolved,
        "validation": val,
    }
