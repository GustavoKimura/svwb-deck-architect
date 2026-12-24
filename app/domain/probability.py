import math
import random
from typing import Any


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
    keep_flags: list[bool] = []
    for idx, grp in enumerate(groups):
        copies = int(grp["copies"])
        need = int(grp.get("min_needed", 1))
        keep = bool(grp.get("keep_in_mulligan", True))
        requirements.append(need)
        keep_flags.append(keep)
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
                if (
                    card >= 0
                    and keep_flags[card]
                    and seen_counts[card] < requirements[card]
                ):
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
            "keep_in_mulligan": bool(g.get("keep_in_mulligan", True)),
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
        extra = int(
            math.floor(
                flat_extra_draws + max(0, turn - 1) * extra_draws_per_turn + 1e-9
            )
        )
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
