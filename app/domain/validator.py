from typing import Any

from app.domain.constants import ALLOWED_CLASSES, LEADER_CLASS


def validate_deck(
    entries: list[dict[str, Any]],
    cards_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    total_cards = 0
    name_counts: dict[str, int] = {}
    curve: dict[str, int] = {str(i): 0 for i in range(0, 10)}
    curve["10+"] = 0
    type_counts: dict[str, int] = {}
    rarity_counts: dict[str, int] = {}
    class_counts: dict[str, int] = {"Runecraft": 0, "Neutral": 0}
    enriched_entries: list[dict[str, Any]] = []

    merged_counts: dict[str, int] = {}
    for raw in entries:
        card_id = str(raw.get("card_id", "")).strip()
        try:
            count = int(raw.get("count", 0))
        except (TypeError, ValueError):
            errors.append(f"Invalid copy count for card_id {card_id}")
            continue
        if count <= 0:
            continue
        merged_counts[card_id] = merged_counts.get(card_id, 0) + count

    for card_id, count in merged_counts.items():
        card = cards_by_id.get(card_id)
        if not card:
            errors.append(f"Card not found in Runecraft Rotation pool: {card_id}")
            continue

        if card.get("is_token"):
            errors.append(f"Token/Crest/Faith not allowed in deck: {card['name']}")

        if card["card_class"] not in ALLOWED_CLASSES:
            errors.append(
                f"Illegal class for {LEADER_CLASS} deck: {card['name']} ({card['card_class']})"
            )

        if not card.get("is_rotation"):
            errors.append(f"Out of Rotation: {card['name']} ({card['card_set_name']})")

        total_cards += count
        name_key = card["name"].strip().lower()
        name_counts[name_key] = name_counts.get(name_key, 0) + count

        if name_counts[name_key] > 3:
            errors.append(
                f"Max 3 copies exceeded for {card['name']} ({name_counts[name_key]})"
            )

        bucket = "10+" if card["cost"] >= 10 else str(max(0, card["cost"]))
        curve[bucket] = curve.get(bucket, 0) + count

        ctype = card["card_type"]
        type_counts[ctype] = type_counts.get(ctype, 0) + count

        rarity = card["rarity"]
        rarity_counts[rarity] = rarity_counts.get(rarity, 0) + count

        if card["card_class"] in class_counts:
            class_counts[card["card_class"]] += count

        enriched_entries.append(
            {
                "card_id": card_id,
                "count": count,
                "card": card,
            }
        )

    if total_cards != 40:
        errors.append(f"Deck must contain exactly 40 cards (currently {total_cards})")

    if total_cards == 40 and type_counts.get("Follower", 0) < 6:
        warnings.append(
            "Low follower count may weaken board control before lethal turns"
        )

    enriched_entries.sort(key=lambda x: (x["card"]["cost"], x["card"]["name"]))

    deduped_errors = list(dict.fromkeys(errors))
    deduped_warnings = list(dict.fromkeys(warnings))

    return {
        "valid": len(deduped_errors) == 0,
        "total_cards": total_cards,
        "leader_class": LEADER_CLASS,
        "format": "rotation",
        "errors": deduped_errors,
        "warnings": deduped_warnings,
        "curve": curve,
        "type_counts": type_counts,
        "rarity_counts": rarity_counts,
        "class_counts": class_counts,
        "entries": enriched_entries,
    }
