from typing import Any

from app.domain.constants import ALLOWED_CLASSES, LEADER_CLASS, SVWB_RULES_PROMPT
from app.domain.validator import validate_deck


def get_runecraft_ai_pool(
    cards_map: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pool: list[dict[str, Any]] = []
    pool_ids: set[str] = set()
    for c in cards_map.values():
        if c["is_token"] or not c["is_rotation"]:
            continue
        if c["card_class"] not in ALLOWED_CLASSES:
            continue
        pool.append(c)
        pool_ids.add(c["card_id"])

    related_map: dict[str, dict[str, Any]] = {}
    queue = [rid for c in pool for rid in c.get("related_ids", [])]
    visited: set[str] = set()
    while queue:
        rid = queue.pop(0)
        if rid in visited:
            continue
        visited.add(rid)
        target = cards_map.get(rid)
        if not target:
            continue
        if rid not in pool_ids:
            related_map[rid] = target
            for nested in target.get("related_ids", []):
                if nested not in visited:
                    queue.append(nested)

    return pool, list(related_map.values())


def format_active_deck_for_prompt(
    entries: list[dict[str, Any]],
    cards_map: dict[str, dict[str, Any]],
    deck_name: str = "",
) -> str:
    if not entries:
        return ""
    val = validate_deck(entries, cards_map)
    if not val["entries"]:
        return ""
    r = val["roles"]
    header = deck_name.strip() or "Active Runecraft Deck"
    lines = [
        f"CURRENT DECK TO AUDIT & OPTIMIZE ({header} | {val['total_cards']}/40 | Avg PP: {val['avg_cost']} | Early <=2 PP: {val['early_curve_count']}):",
        f"METRICS: Runecraft={val['class_counts']['Runecraft']}, Neutral={val['class_counts']['Neutral']}, Draw={r['draw']}, Removal={r['removal']}, Healing={r['healing']}, Ward={r['ward']}, SpellboostSources={r['spellboost_sources']}, SpellboostPayoffs={r['spellboost_payoffs']}, EarthSigil={r['earth_sigil']}, EarthRite={r['earth_rite']}",
    ]
    if val["errors"]:
        lines.append(f"CURRENT VALIDATION ISSUES: {'; '.join(val['errors'])}")
    for e in val["entries"]:
        c = e["card"]
        lines.append(f"  {e['count']}x [{e['card_id']}] {c['name']} (PP:{c['cost']})")
    lines.append(
        "OPTIMIZATION DIRECTIVE: Critically audit this list for mulligan bricks, draw velocity, curve balance, anti-Ward reach, and exact 20+ damage math. Keep what works, replace weak slots with superior legal cards from ROTATION CARD POOL, and return the complete upgraded 40-card JSON."
    )
    return "\n".join(lines)


def _format_card_line(c: dict[str, Any], is_playable: bool) -> str:
    stats = (
        f"{c['atk']}/{c['life']}" if c["card_type"] == "Follower" else c["card_type"]
    )
    traits = ",".join(c["traits"]) if c["traits"] else "-"
    skill = " | ".join(line for line in c["skill_text"].splitlines() if line)
    evo = " | ".join(line for line in c["evo_skill_text"].splitlines() if line)
    evo_part = f" || EVO: {evo}" if evo else ""
    rel_part = f" || Refs:{','.join(c['related_ids'])}" if c.get("related_ids") else ""
    if is_playable:
        set_tag = (
            f"S{c['card_set_id'] - 10000}" if c["card_set_id"] != 10000 else "BASIC"
        )
        return (
            f"[{c['card_id']}] {c['name']} | {c['card_class']} | {set_tag} | {c['rarity']} | "
            f"PP:{c['cost']} | {stats} | Traits:{traits} | {skill}{evo_part}{rel_part}"
        )
    return (
        f"[{c['card_id']}] {c['name']} | {c['card_class']} | {c['card_type']} | "
        f"PP:{c['cost']} | {stats} | Traits:{traits} | {skill}{evo_part}"
    )


def build_prompt_pack(
    goal: str,
    archetype: str,
    cards: list[dict[str, Any]],
    related_cards: list[dict[str, Any]] | None = None,
    current_deck_summary: str = "",
) -> dict[str, str]:
    system_prompt = "\n".join(
        [
            "You are a Grand Master Shadowverse: Worlds Beyond Runecraft specialist and Rotation deck architect.",
            SVWB_RULES_PROMPT,
            "STRICT OUTPUT RULES:",
            "1. Return ONLY a single valid JSON object matching the schema below. No markdown fences.",
            "2. Use ONLY card_id values from ROTATION CARD POOL (Runecraft + Neutral). NEVER put tokens, Crests, or Faiths from REFERENCED TOKENS, CRESTS & FAITHS into the decklist.",
            "3. Total count MUST equal EXACTLY 40 Rotation-legal cards. Max 3 copies per card name (reprints share the limit).",
            "4. Verify win condition, Spellboost/Earth Rite counts, OTK lethal math, and key turn sequences step by step with exact PP, EP/SEP turns, Bonus PP distinction (never grants max PP), follower board space (max 5), hand size limit (max 9), and exact token/Crest/Faith effects.",
            "5. Output all text in English.",
            'SCHEMA: {"deck_name":"string","archetype":"string","summary":"string","gameplan":["step 1","step 2"],"mulligan_guide":"string","cards":[{"card_id":"string","count":3}]}',
        ]
    )

    sorted_pool = sorted(
        cards,
        key=lambda c: (
            c["card_class"] != LEADER_CLASS,
            -c["card_set_id"],
            c["cost"],
            c["name"],
        ),
    )
    pool_text = "\n".join(_format_card_line(c, True) for c in sorted_pool)

    sections = [
        f"CLASS: {LEADER_CLASS} (+ Neutral)",
        "FORMAT: Rotation",
        f"ARCHETYPE: {archetype}",
        f"USER GOAL: {goal}",
    ]

    if current_deck_summary:
        sections.extend(["", current_deck_summary])

    sections.extend(
        [
            "",
            f"ROTATION CARD POOL ({len(cards)} legal non-token Runecraft & Neutral cards):",
            pool_text,
        ]
    )

    if related_cards:
        sorted_rel = sorted(
            related_cards, key=lambda c: (c["card_type"], c["cost"], c["name"])
        )
        rel_text = "\n".join(_format_card_line(c, False) for c in sorted_rel)
        sections.extend(
            [
                "",
                f"REFERENCED TOKENS, CRESTS & FAITHS ({len(related_cards)} non-deckable reference entries):",
                rel_text,
            ]
        )

    user_prompt = "\n".join(sections)
    return {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "combined": f"SYSTEM:\n{system_prompt}\n\nUSER:\n{user_prompt}",
    }
