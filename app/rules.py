import math
import random
import re
from typing import Any

PLAYABLE_CLASSES = [
    "Forestcraft",
    "Swordcraft",
    "Runecraft",
    "Dragoncraft",
    "Abysscraft",
    "Havencraft",
    "Portalcraft",
]

ALL_CLASSES = [*PLAYABLE_CLASSES, "Neutral"]

CARD_TYPES = ["Follower", "Spell", "Amulet", "Crest", "Faith"]

RARITIES = ["Bronze", "Silver", "Gold", "Legendary"]

VIAL_CRAFT_COST = {
    "Bronze": 50,
    "Silver": 90,
    "Gold": 750,
    "Legendary": 3500,
}

VIAL_LIQUEFY_VALUE = {
    "Bronze": 10,
    "Silver": 20,
    "Gold": 200,
    "Legendary": 1200,
}

KNOWN_KEYWORDS = [
    "Fanfare",
    "Last Words",
    "Evolve",
    "Super-Evolve",
    "Follower Strike",
    "Leader Strike",
    "Strike",
    "Clash",
    "Ward",
    "Rush",
    "Storm",
    "Ambush",
    "Intimidate",
    "Aura",
    "Barrier",
    "Bane",
    "Drain",
    "Engage",
    "Enhance",
    "Accelerate",
    "Crystallize",
    "Mode",
    "Fuse",
    "Invoke",
    "Countdown",
    "Crest",
    "Faith",
    "Combo",
    "Rally",
    "Spellboost",
    "Earth Sigil",
    "Earth Rite",
    "Overflow",
    "Necromancy",
    "Reanimate",
    "Skybound Art",
    "Super Skybound Art",
    "Clue",
    "Apocalypse Deck",
    "Mjerrabaine Deck",
]

KNOWN_SET_NAMES = {
    10000: "Basic",
    10001: "Legends Rise",
    10002: "Infinity Evolved",
    10003: "Heirs of the Omen",
    10004: "Skybound Dragons",
    10005: "Blossoming Fate",
    10006: "Apocalypse Pact",
    10007: "Anathema's Gambit",
    10008: "Chronicle of Destiny",
    10009: "Revenants of Azvaldt",
    10010: "Deicide in Nacreheim",
    10011: "Winterfest Wonders",
    90000: "Token",
}

ROTATION_WINDOW_SIZE = 6

SVWB_RULES_PROMPT = "\n".join(
    [
        "GAME: Shadowverse: Worlds Beyond (Global).",
        "DECK RULES: Exactly 40 cards. Max 3 copies per card name. Class cards + Neutral only. Tokens cannot be included in decklists.",
        "LEADER & ZONES: Starting Defense 20. Hand max 9 (overdraw destroys cards). Field max 5 (Followers + Amulets). Leader Area max 5 combined Crests + Faiths.",
        "RESOURCES: Both players draw 1 card on Turn 1 (after 4-card opening hand and single redraw mulligan). Max PP rises +1 per turn up to 10.",
        "BONUS PLAY POINT: Player 2 gets a +1 temporary PP button usable up to twice (once before Turn 6; refreshes at start of Turn 6). It does NOT increase max PP.",
        "EVOLUTION: Each player has 2 EP and 2 SEP. Cannot spend EP and SEP on the same turn via manual points.",
        "EVOLVE (EP): Unlocks Turn 5 (P1) / Turn 4 (P2). Grants +2/+2, Rush, triggers Evolve.",
        "SUPER-EVOLVE (SEP): Unlocks Turn 7 (P1) / Turn 6 (P2). Grants +3/+3, Rush, Invincible during own turn (0 damage taken and immune to destroy effects), deals 1 damage to enemy leader when attacking and destroying an enemy follower (even by ability during attack), counts as Evolved and triggers Evolve + Super-Evolve.",
        "COMBAT NOTES: Ward is overridden if the same follower has Ambush or Intimidate. Bane triggers even at 0 damage. Aura blocks manual enemy targeting, not random/AoE effects. Banish removes without Shadows or Last Words. Transform neither leaves the field nor triggers Last Words.",
        "TURN CAP & SIMULTANEOUS LETHAL: Simultaneous 0 Defense results in active turn player loss. 40th turn of Player 2 ending results in both players losing.",
        "KEY MECHANICS: Spellboost triggers on Spell cast. Earth Sigil and Clue stack by banishing older copies and summing counts; reducing Clue to 0 via Engage destroys it. Skybound Art >= 10, Super Skybound Art >= 15 (turn number + allied evolves while in hand). Reanimate(X) summons highest base-cost <= X destroyed follower with Departed trait.",
        "CRAFTING COSTS (VIALS): Bronze 50, Silver 90, Gold 750, Legendary 3500. Only 4th+ copies can be liquefied.",
    ]
)


def extract_keywords(text: str) -> list[str]:
    found: list[str] = []
    haystack = text or ""
    for kw in KNOWN_KEYWORDS:
        pattern = r"\b" + re.escape(kw) + r"\b"
        if re.search(pattern, haystack, flags=re.IGNORECASE):
            if kw == "Strike" and (
                "Follower Strike" in found or "Leader Strike" in found
            ):
                stripped = re.sub(
                    r"\b(?:Follower|Leader)\s+Strike\b",
                    "",
                    haystack,
                    flags=re.IGNORECASE,
                )
                if not re.search(r"\bStrike\b", stripped, flags=re.IGNORECASE):
                    continue
            found.append(kw)
    return found


def compute_rotation_set_ids(
    set_ids: list[int], override_ids: list[int] | None = None
) -> set[int]:
    if override_ids:
        result = set(override_ids)
        result.add(10000)
        return result
    non_basic = sorted({sid for sid in set_ids if sid != 10000 and sid < 90000})
    active = set(non_basic[-ROTATION_WINDOW_SIZE:])
    active.add(10000)
    return active


def validate_deck(
    entries: list[dict[str, Any]],
    cards_by_id: dict[str, dict[str, Any]],
    leader_class: str,
    fmt: str = "rotation",
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    total_cards = 0
    missing_vials = 0
    missing_count = 0
    total_craft_vials = 0
    name_counts: dict[str, int] = {}
    curve: dict[str, int] = {str(i): 0 for i in range(0, 10)}
    curve["10+"] = 0
    type_counts: dict[str, int] = {}
    rarity_counts: dict[str, int] = {}
    enriched_entries: list[dict[str, Any]] = []

    if leader_class not in PLAYABLE_CLASSES:
        errors.append(f"Invalid leader class: {leader_class}")

    for raw in entries:
        card_id = str(raw.get("card_id", "")).strip()
        try:
            count = int(raw.get("count", 0))
        except (TypeError, ValueError):
            errors.append(f"Invalid count for card_id {card_id}")
            continue

        if count <= 0:
            continue

        card = cards_by_id.get(card_id)
        if not card:
            errors.append(f"Unknown card_id: {card_id}")
            continue

        if card.get("is_token"):
            errors.append(f"Token card not allowed in deck: {card['name']}")

        if card["card_class"] not in (leader_class, "Neutral"):
            errors.append(
                f"Class mismatch: {card['name']} ({card['card_class']}) cannot enter {leader_class}"
            )

        if fmt.lower() == "rotation" and not card.get("is_rotation"):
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

        craft_each = (
            VIAL_CRAFT_COST.get(rarity, 0) if card["card_set_id"] != 10000 else 0
        )
        total_craft_vials += craft_each * count

        owned = int(card.get("owned", 0))
        deficit = 0 if card["card_set_id"] == 10000 else max(0, count - owned)
        if deficit > 0:
            missing_count += deficit
            missing_vials += deficit * craft_each

        enriched_entries.append(
            {
                "card_id": card_id,
                "count": count,
                "owned": owned,
                "missing": deficit,
                "craft_cost_missing": deficit * craft_each,
                "card": card,
            }
        )

    if total_cards != 40:
        errors.append(f"Deck must contain exactly 40 cards (currently {total_cards})")

    if fmt.lower() == "rotation" and type_counts.get("Follower", 0) < 6:
        warnings.append(
            "Low follower count may weaken board control before combo turns"
        )

    enriched_entries.sort(key=lambda x: (x["card"]["cost"], x["card"]["name"]))

    deduped_errors = list(dict.fromkeys(errors))
    deduped_warnings = list(dict.fromkeys(warnings))

    return {
        "valid": len(deduped_errors) == 0,
        "total_cards": total_cards,
        "leader_class": leader_class,
        "format": fmt.lower(),
        "errors": deduped_errors,
        "warnings": deduped_warnings,
        "curve": curve,
        "type_counts": type_counts,
        "rarity_counts": rarity_counts,
        "missing_cards": missing_count,
        "missing_vials": missing_vials,
        "total_craft_vials": total_craft_vials,
        "entries": enriched_entries,
    }


def _comb(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    return math.comb(n, k)


def _exact_at_least_one_each(
    deck_size: int, draws: int, group_sizes: list[int]
) -> float:
    draws = min(deck_size, max(0, draws))
    total_ways = _comb(deck_size, draws)
    if total_ways == 0:
        return 0.0
    k = len(group_sizes)
    if k == 0:
        return 1.0
    valid_ways = 0
    for mask in range(1 << k):
        excluded = 0
        bits = 0
        for i in range(k):
            if mask & (1 << i):
                excluded += group_sizes[i]
                bits += 1
        ways = _comb(deck_size - excluded, draws)
        if bits % 2 == 1:
            valid_ways -= ways
        else:
            valid_ways += ways
    return max(0.0, min(1.0, valid_ways / total_ways))


def _exact_single_group(
    deck_size: int, draws: int, copies: int, min_needed: int
) -> float:
    draws = min(deck_size, max(0, draws))
    total_ways = _comb(deck_size, draws)
    if total_ways == 0:
        return 0.0
    ways = 0
    upper = min(copies, draws)
    for x in range(min_needed, upper + 1):
        ways += _comb(copies, x) * _comb(deck_size - copies, draws - x)
    return max(0.0, min(1.0, ways / total_ways))


def _simulate_svwb_mulligan(
    deck_size: int,
    draws_after_mulligan: int,
    groups: list[dict[str, Any]],
    mulligan_enabled: bool,
    trials: int = 25000,
) -> float:
    rng = random.Random(42)
    deck: list[int] = []
    requirements: list[int] = []
    for idx, grp in enumerate(groups):
        copies = int(grp["copies"])
        need = int(grp.get("min_needed", 1))
        requirements.append(need)
        deck.extend([idx] * copies)
    if len(deck) < deck_size:
        deck.extend([-1] * (deck_size - len(deck)))
    deck = deck[:deck_size]

    hits = 0
    k = len(groups)
    for _ in range(trials):
        shuffled = deck[:]
        rng.shuffle(shuffled)
        hand = shuffled[:4]
        remaining = shuffled[4:]

        if mulligan_enabled:
            kept: list[int] = []
            returned: list[int] = []
            seen_counts = [0] * k
            for card in hand:
                if card >= 0 and seen_counts[card] < requirements[card]:
                    kept.append(card)
                    seen_counts[card] += 1
                else:
                    returned.append(card)
            redraw_n = len(returned)
            if redraw_n > 0:
                new_cards = remaining[:redraw_n]
                remaining = remaining[redraw_n:]
                kept.extend(new_cards)
                remaining.extend(returned)
                rng.shuffle(remaining)
            hand = kept

        take_n = min(len(remaining), max(0, draws_after_mulligan))
        drawn = hand + remaining[:take_n]
        counts = [0] * k
        for c in drawn:
            if c >= 0:
                counts[c] += 1
        if all(counts[i] >= requirements[i] for i in range(k)):
            hits += 1

    return hits / trials


def compute_otk_probabilities(
    deck_size: int,
    max_turn: int,
    extra_draws_per_turn: float,
    flat_extra_draws: int,
    mulligan_enabled: bool,
    groups: list[dict[str, Any]],
) -> dict[str, Any]:
    clean_groups = [
        {
            "label": str(g.get("label", f"Piece {i + 1}")).strip() or f"Piece {i + 1}",
            "copies": max(0, int(g.get("copies", 0))),
            "min_needed": max(1, int(g.get("min_needed", 1))),
        }
        for i, g in enumerate(groups)
        if int(g.get("copies", 0)) > 0
    ]

    total_copies = sum(g["copies"] for g in clean_groups)
    if total_copies > deck_size:
        raise ValueError("Combined combo piece copies exceed deck size")
    if len(clean_groups) > 6:
        raise ValueError("Maximum 6 combo groups supported")

    all_need_one = all(g["min_needed"] == 1 for g in clean_groups)
    use_exact = (not mulligan_enabled) and (all_need_one or len(clean_groups) <= 1)
    method = "exact_hypergeometric" if use_exact else "svwb_mulligan_monte_carlo"

    curve: list[dict[str, Any]] = []
    for turn in range(1, max_turn + 1):
        extra = int(round(flat_extra_draws + max(0, turn - 1) * extra_draws_per_turn))
        draws_after_opening = min(max(0, deck_size - 4), turn + extra)
        cards_seen = min(deck_size, 4 + draws_after_opening)
        if not clean_groups:
            prob = 1.0
        elif use_exact:
            if len(clean_groups) == 1:
                prob = _exact_single_group(
                    deck_size,
                    cards_seen,
                    clean_groups[0]["copies"],
                    clean_groups[0]["min_needed"],
                )
            else:
                prob = _exact_at_least_one_each(
                    deck_size,
                    cards_seen,
                    [g["copies"] for g in clean_groups],
                )
        else:
            prob = _simulate_svwb_mulligan(
                deck_size,
                draws_after_opening,
                clean_groups,
                mulligan_enabled,
            )

        curve.append(
            {
                "turn": turn,
                "cards_seen": cards_seen,
                "probability": round(prob * 100.0, 2),
            }
        )

    return {
        "deck_size": deck_size,
        "method": method,
        "mulligan_enabled": mulligan_enabled,
        "groups": clean_groups,
        "curve": curve,
    }
