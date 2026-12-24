import re

LEADER_CLASS = "Runecraft"
ALLOWED_CLASSES = ("Runecraft", "Neutral")
CARD_TYPES = ("Follower", "Spell", "Amulet", "Crest", "Faith")
PLAYABLE_CARD_TYPES = ("Follower", "Spell", "Amulet")
RARITIES = ("Bronze", "Silver", "Gold", "Legendary")
ROTATION_WINDOW_SIZE = 6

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

SVWB_RULES_PROMPT = "\n".join(
    [
        "GAME: Shadowverse: Worlds Beyond (Global) — Rotation Format Only.",
        "DECK RULES: Exactly 40 Rotation-legal Runecraft and Neutral cards. Max 3 copies per card name (reprints share the limit). Tokens, Crests, and Faiths cannot be included in decklists.",
        "LEADER & ZONES: Starting Defense 20. Hand max 9 (overdraw destroys cards). Field max 5 (Followers + Amulets). Leader Area max 5 combined Crests + Faiths.",
        "RESOURCES: Both players draw 1 card on Turn 1 (after 4-card opening hand and single redraw mulligan). Max PP rises +1 per turn up to 10.",
        "BONUS PLAY POINT: Player 2 gets a +1 temporary PP button usable up to twice (once before Turn 6; refreshes at start of Turn 6). It does NOT increase max PP.",
        "EVOLUTION: Each player has 2 EP and 2 SEP. Cannot spend EP and SEP on the same turn via manual points.",
        "EVOLVE (EP): Unlocks Turn 5 (P1) / Turn 4 (P2). Grants +2/+2, Rush, triggers Evolve.",
        "SUPER-EVOLVE (SEP): Unlocks Turn 7 (P1) / Turn 6 (P2). Grants +3/+3, Rush, Invincible during own turn (0 damage taken and immune to destroy effects), deals 1 damage to enemy leader when attacking and destroying an enemy follower (even by ability during attack), counts as Evolved and triggers Evolve + Super-Evolve.",
        "COMBAT NOTES: Ward is overridden if the same follower has Ambush or Intimidate. Bane triggers even at 0 damage. Aura blocks manual enemy targeting, not random/AoE effects. Banish removes without Shadows or Last Words. Transform neither leaves the field nor triggers Last Words.",
        "TURN CAP & SIMULTANEOUS LETHAL: Simultaneous 0 Defense results in active turn player loss. 40th turn of Player 2 ending results in both players losing.",
        "KEY MECHANICS: Spellboost triggers on Spell cast. Earth Sigil and Clue stack by banishing older copies and summing counts; reducing Clue to 0 via Engage destroys it. Skybound Art >= 10, Super Skybound Art >= 15 (turn number + allied evolves while in hand). Reanimate(X) summons highest base-cost <= X destroyed follower with Departed trait.",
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


def compute_rotation_set_ids(set_ids: list[int]) -> set[int]:
    non_basic = sorted({sid for sid in set_ids if sid != 10000 and sid < 90000})
    active = set(non_basic[-ROTATION_WINDOW_SIZE:])
    active.add(10000)
    return active
