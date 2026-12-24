import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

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
                    "DROP TABLE IF EXISTS collection;",
                    "CREATE TABLE IF NOT EXISTS sets (",
                    "  set_id INTEGER PRIMARY KEY,",
                    "  name TEXT NOT NULL,",
                    "  is_basic INTEGER NOT NULL DEFAULT 0",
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
                    "  is_rotation INTEGER NOT NULL DEFAULT 1,",
                    "  related_ids_json TEXT NOT NULL DEFAULT '[]',",
                    "  updated_at TEXT NOT NULL",
                    ");",
                    "CREATE INDEX IF NOT EXISTS idx_cards_class ON cards(card_class);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_set ON cards(card_set_id);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_cost ON cards(cost);",
                    "CREATE INDEX IF NOT EXISTS idx_cards_rotation ON cards(is_rotation);",
                    "CREATE TABLE IF NOT EXISTS decks (",
                    "  id INTEGER PRIMARY KEY AUTOINCREMENT,",
                    "  name TEXT NOT NULL,",
                    "  archetype TEXT NOT NULL DEFAULT '',",
                    "  notes TEXT NOT NULL DEFAULT '',",
                    "  gameplan TEXT NOT NULL DEFAULT '',",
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
        conn.execute("DELETE FROM settings WHERE key = 'rotation_set_ids_override'")
