import json
import sqlite3
from typing import Any

from app.database import get_conn, utc_now
from app.domain.constants import KNOWN_KEYWORDS


def deserialize_card(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "card_id": row["card_id"],
        "name": row["name"],
        "card_class": row["card_class"],
        "card_set_id": row["card_set_id"],
        "card_set_name": row["card_set_name"],
        "card_type": row["card_type"],
        "rarity": row["rarity"],
        "cost": row["cost"],
        "atk": row["atk"],
        "life": row["life"],
        "traits": json.loads(row["traits_json"]),
        "keywords": json.loads(row["keywords_json"]),
        "skill_text": row["skill_text"],
        "evo_skill_text": row["evo_skill_text"],
        "flavor_text": row["flavor_text"],
        "image_hash": row["image_hash"],
        "evo_image_hash": row["evo_image_hash"],
        "image_url": row["image_url"],
        "evo_image_url": row["evo_image_url"],
        "banner_hash": row["banner_hash"],
        "banner_url": row["banner_url"],
        "is_token": bool(row["is_token"]),
        "is_rotation": bool(row["is_rotation"]),
        "related_ids": json.loads(row["related_ids_json"]),
        "updated_at": row["updated_at"],
    }


def get_all_cards_map() -> dict[str, dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM cards").fetchall()
        return {r["card_id"]: deserialize_card(r) for r in rows}


def get_card_with_related(card_id: str) -> dict[str, Any] | None:
    cards_map = get_all_cards_map()
    card = cards_map.get(card_id)
    if not card:
        return None
    related = [cards_map[rid] for rid in card["related_ids"] if rid in cards_map]
    return {"card": card, "related": related}


def get_rotation_sets() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT set_id, name, is_basic FROM sets ORDER BY set_id ASC"
        ).fetchall()
    return [
        {
            "set_id": r["set_id"],
            "name": r["name"],
            "is_basic": bool(r["is_basic"]),
        }
        for r in rows
    ]


def get_active_keywords() -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT keywords_json FROM cards WHERE is_token = 0 AND is_rotation = 1"
        ).fetchall()
    present: set[str] = set()
    for row in rows:
        for kw in json.loads(row["keywords_json"]):
            present.add(kw)
    return [kw for kw in KNOWN_KEYWORDS if kw in present]


def get_card_counts() -> dict[str, int]:
    with get_conn() as conn:
        runecraft = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 0 AND is_rotation = 1 AND card_class = 'Runecraft'"
        ).fetchone()["n"]
        neutral = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 0 AND is_rotation = 1 AND card_class = 'Neutral'"
        ).fetchone()["n"]
        tokens = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 1"
        ).fetchone()["n"]
    return {
        "cards_runecraft": runecraft,
        "cards_neutral": neutral,
        "cards_rotation": runecraft + neutral,
        "cards_tokens": tokens,
    }


def query_rotation_cards(
    q: str = "",
    scope: str = "all",
    set_id: int | None = None,
    card_type: str = "",
    rarity: str = "",
    cost_min: int | None = None,
    cost_max: int | None = None,
    keyword: str = "",
    page: int = 1,
    limit: int = 24,
) -> dict[str, Any]:
    where: list[str] = ["c.is_token = 0", "c.is_rotation = 1"]
    params: list[Any] = []

    scope_key = scope.strip().lower()
    if scope_key == "runecraft":
        where.append("c.card_class = 'Runecraft'")
    elif scope_key == "neutral":
        where.append("c.card_class = 'Neutral'")
    else:
        where.append("c.card_class IN ('Runecraft', 'Neutral')")

    if set_id is not None:
        where.append("c.card_set_id = ?")
        params.append(set_id)

    if card_type.strip():
        where.append("c.card_type = ?")
        params.append(card_type.strip())

    if rarity.strip():
        where.append("c.rarity = ?")
        params.append(rarity.strip())

    if cost_min is not None:
        where.append("c.cost >= ?")
        params.append(cost_min)

    if cost_max is not None:
        where.append("c.cost <= ?")
        params.append(cost_max)

    if q.strip():
        like = f"%{q.strip()}%"
        where.append(
            "(c.name LIKE ? OR c.skill_text LIKE ? OR c.evo_skill_text LIKE ? OR c.traits_json LIKE ?)"
        )
        params.extend([like, like, like, like])

    if keyword.strip():
        kw_like = f"%{keyword.strip()}%"
        where.append(
            "(c.keywords_json LIKE ? OR c.skill_text LIKE ? OR c.evo_skill_text LIKE ?)"
        )
        params.extend([kw_like, kw_like, kw_like])

    where_sql = f"WHERE {' AND '.join(where)}"
    order_sql = "\n".join(
        [
            "ORDER BY",
            "  c.cost ASC,",
            "  CASE c.card_class WHEN 'Runecraft' THEN 0 ELSE 1 END ASC,",
            "  CASE c.card_type WHEN 'Follower' THEN 1 WHEN 'Spell' THEN 2 WHEN 'Amulet' THEN 3 ELSE 99 END ASC,",
            "  c.card_set_id DESC,",
            "  CAST(c.card_id AS INTEGER) ASC",
        ]
    )
    offset = (page - 1) * limit

    with get_conn() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM cards c {where_sql}",
            params,
        ).fetchone()["n"]

        rows = conn.execute(
            f"SELECT c.* FROM cards c {where_sql} {order_sql} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "items": [deserialize_card(r) for r in rows],
    }


def replace_rotation_pool(
    kept_cards: list[dict[str, Any]],
    rotation_playable_ids: set[str],
    active_sets: list[dict[str, Any]],
) -> dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        conn.execute("DELETE FROM cards")
        conn.execute("DELETE FROM sets")

        for s in active_sets:
            conn.execute(
                "INSERT INTO sets (set_id, name, is_basic) VALUES (?, ?, ?)",
                (s["set_id"], s["name"], 1 if s["set_id"] == 10000 else 0),
            )

        for card in kept_cards:
            is_playable = card["card_id"] in rotation_playable_ids
            conn.execute(
                "\n".join(
                    [
                        "INSERT INTO cards (",
                        "  card_id, name, card_class, card_set_id, card_set_name,",
                        "  card_type, rarity, cost, atk, life,",
                        "  traits_json, keywords_json, skill_text, evo_skill_text, flavor_text,",
                        "  image_hash, evo_image_hash, image_url, evo_image_url,",
                        "  banner_hash, banner_url,",
                        "  is_token, is_rotation, related_ids_json, updated_at",
                        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ]
                ),
                (
                    card["card_id"],
                    card["name"],
                    card["card_class"],
                    card["card_set_id"],
                    card["card_set_name"],
                    card["card_type"],
                    card["rarity"],
                    card["cost"],
                    card["atk"],
                    card["life"],
                    json.dumps(card["traits"], ensure_ascii=False),
                    json.dumps(card["keywords"], ensure_ascii=False),
                    card["skill_text"],
                    card["evo_skill_text"],
                    card["flavor_text"],
                    card["image_hash"],
                    card["evo_image_hash"],
                    card["image_url"],
                    card["evo_image_url"],
                    card["banner_hash"],
                    card["banner_url"],
                    0 if is_playable else 1,
                    1 if is_playable else 0,
                    json.dumps(card["related_ids"], ensure_ascii=False),
                    now,
                ),
            )

    runecraft_n = sum(
        1
        for c in kept_cards
        if c["card_id"] in rotation_playable_ids and c["card_class"] == "Runecraft"
    )
    neutral_n = len(rotation_playable_ids) - runecraft_n
    return {
        "saved_total": len(kept_cards),
        "playable": len(rotation_playable_ids),
        "runecraft": runecraft_n,
        "neutral": neutral_n,
        "tokens": len(kept_cards) - len(rotation_playable_ids),
        "rotation_sets": active_sets,
        "updated_at": now,
    }
