import json
from typing import Any

from app.database import get_conn, utc_now


def count_decks() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS n FROM decks").fetchone()["n"])


def list_decks_raw() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM decks ORDER BY updated_at DESC").fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "archetype": r["archetype"],
            "notes": r["notes"],
            "gameplan": r["gameplan"],
            "cards": json.loads(r["cards_json"]),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


def get_deck_raw(deck_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        r = conn.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()
    if not r:
        return None
    return {
        "id": r["id"],
        "name": r["name"],
        "archetype": r["archetype"],
        "notes": r["notes"],
        "gameplan": r["gameplan"],
        "cards": json.loads(r["cards_json"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def create_deck_raw(
    name: str,
    archetype: str,
    notes: str,
    gameplan: str,
    cards: list[dict[str, Any]],
) -> int:
    now = utc_now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO decks (name, archetype, notes, gameplan, cards_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                name.strip(),
                archetype.strip(),
                notes,
                gameplan,
                json.dumps(cards),
                now,
                now,
            ),
        )
        return int(cur.lastrowid)


def update_deck_raw(
    deck_id: int,
    name: str,
    archetype: str,
    notes: str,
    gameplan: str,
    cards: list[dict[str, Any]],
) -> bool:
    now = utc_now()
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE decks SET name = ?, archetype = ?, notes = ?, gameplan = ?, cards_json = ?, updated_at = ? "
            "WHERE id = ?",
            (
                name.strip(),
                archetype.strip(),
                notes,
                gameplan,
                json.dumps(cards),
                now,
                deck_id,
            ),
        )
        return cur.rowcount > 0


def delete_deck_raw(deck_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
        return cur.rowcount > 0
