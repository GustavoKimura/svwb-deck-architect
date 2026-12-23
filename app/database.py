import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from app.config import CONFIG


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    CONFIG.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(CONFIG.db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            "\n".join(
                [
                    "CREATE TABLE IF NOT EXISTS sets (",
                    "  set_id INTEGER PRIMARY KEY,",
                    "  name TEXT NOT NULL,",
                    "  is_basic INTEGER NOT NULL DEFAULT 0,",
                    "  is_rotation INTEGER NOT NULL DEFAULT 0",
                    ");",
                    "CREATE TABLE IF NOT EXISTS cards (",
                    "  card_id TEXT PRIMARY KEY,",
                    "  name TEXT NOT NULL,",
                    "  card_class TEXT NOT NULL,",
                    "  card_set_id INTEGER NOT NULL,",
                    "  card_set_name TEXT NOT NULL,",
                    "  card_type TEXT NOT NULL,",
                    "  rarity TEXT NOT NULL,",
                    "  cost INTEGER NOT NULL,",
                    "  atk INTEGER,",
                    "  life INTEGER,",
                    "  traits_json TEXT NOT NULL DEFAULT '[]',",
                    "  keywords_json TEXT NOT NULL DEFAULT '[]',",
                    "  skill_text TEXT NOT NULL DEFAULT '',",
                    "  evo_skill_text TEXT NOT NULL DEFAULT '',",
                    "  flavor_text TEXT NOT NULL DEFAULT '',",
                    "  image_hash TEXT NOT NULL DEFAULT '',",
                    "  evo_image_hash TEXT NOT NULL DEFAULT '',",
                    "  image_url TEXT NOT NULL DEFAULT '',",
                    "  evo_image_url TEXT NOT NULL DEFAULT '',",
                    "  banner_hash TEXT NOT NULL DEFAULT '',",
                    "  banner_url TEXT NOT NULL DEFAULT '',",
                    "  is_token INTEGER NOT NULL DEFAULT 0,",
                    "  is_rotation INTEGER NOT NULL DEFAULT 0,",
                    "  related_ids_json TEXT NOT NULL DEFAULT '[]',",
                    "  updated_at TEXT NOT NULL",
                    ");",
                    "CREATE INDEX IF NOT EXISTS idx_cards_class ON cards(card_class);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_set ON cards(card_set_id);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_cost ON cards(cost);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_rotation ON cards(is_rotation);",
                    "CREATE TABLE IF NOT EXISTS collection (",
                    "  card_id TEXT PRIMARY KEY,",
                    "  count INTEGER NOT NULL CHECK(count >= 0 AND count <= 3),",
                    "  updated_at TEXT NOT NULL",
                    ");",
                    "CREATE TABLE IF NOT EXISTS decks (",
                    "  id INTEGER PRIMARY KEY AUTOINCREMENT,",
                    "  name TEXT NOT NULL,",
                    "  leader_class TEXT NOT NULL,",
                    "  format TEXT NOT NULL DEFAULT 'rotation',",
                    "  archetype TEXT NOT NULL DEFAULT '',",
                    "  notes TEXT NOT NULL DEFAULT '',",
                    "  otk_line TEXT NOT NULL DEFAULT '',",
                    "  cards_json TEXT NOT NULL DEFAULT '[]',",
                    "  created_at TEXT NOT NULL,",
                    "  updated_at TEXT NOT NULL",
                    ");",
                    "CREATE TABLE IF NOT EXISTS settings (",
                    "  key TEXT PRIMARY KEY,",
                    "  value TEXT NOT NULL",
                    ");",
                ]
            )
        )
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(cards)").fetchall()
        }
        if "banner_hash" not in existing_cols:
            conn.execute(
                "ALTER TABLE cards ADD COLUMN banner_hash TEXT NOT NULL DEFAULT ''"
            )
        if "banner_url" not in existing_cols:
            conn.execute(
                "ALTER TABLE cards ADD COLUMN banner_url TEXT NOT NULL DEFAULT ''"
            )


def deserialize_card(row: sqlite3.Row, owned_count: int = 0) -> dict[str, Any]:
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
        "owned": owned_count,
        "updated_at": row["updated_at"],
    }


def get_setting(key: str, default: str = "") -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_all_settings() -> dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: row["value"] for row in rows}
