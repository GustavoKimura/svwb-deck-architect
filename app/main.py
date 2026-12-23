import json
import re
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.ai_service import build_prompt_pack, generate_deck_with_ai, resolve_ai_config
from app.config import CONFIG, STATIC_DIR
from app.database import (
    deserialize_card,
    get_all_settings,
    get_conn,
    init_db,
    set_setting,
    utc_now,
)
from app.rules import (
    CARD_TYPES,
    KNOWN_KEYWORDS,
    PLAYABLE_CLASSES,
    RARITIES,
    SVWB_RULES_PROMPT,
    VIAL_CRAFT_COST,
    VIAL_LIQUEFY_VALUE,
    compute_otk_probabilities,
    validate_deck,
)
from app.sync_service import (
    import_cards_payload,
    recompute_rotation_flags,
    sync_from_official,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="SVWB Deck Architect", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SyncRequest(BaseModel):
    include_tokens: bool = True
    max_pages: int = Field(default=150, ge=1, le=250)


class CollectionUpdate(BaseModel):
    count: int = Field(ge=0, le=3)


class CollectionBulkUpdate(BaseModel):
    items: dict[str, int]


class DeckCardItem(BaseModel):
    card_id: str
    count: int = Field(ge=1, le=3)


class DeckPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    leader_class: str = "Runecraft"
    format: str = "rotation"
    archetype: str = ""
    notes: str = ""
    otk_line: str = ""
    cards: list[DeckCardItem] = Field(default_factory=list)


class DeckValidateRequest(BaseModel):
    leader_class: str = "Runecraft"
    format: str = "rotation"
    cards: list[DeckCardItem] = Field(default_factory=list)


class DeckImportTextRequest(BaseModel):
    text: str
    leader_class: str = "Runecraft"
    format: str = "rotation"


class OtkGroup(BaseModel):
    label: str
    copies: int = Field(ge=0, le=40)
    min_needed: int = Field(default=1, ge=1, le=10)


class OtkRequest(BaseModel):
    deck_size: int = Field(default=40, ge=10, le=60)
    max_turn: int = Field(default=10, ge=1, le=15)
    extra_draws_per_turn: float = Field(default=0.0, ge=0.0, le=5.0)
    flat_extra_draws: int = Field(default=0, ge=0, le=15)
    mulligan_enabled: bool = True
    groups: list[OtkGroup] = Field(default_factory=list)


class AiRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)
    leader_class: str = "Runecraft"
    format: str = "rotation"
    archetype: str = "OTK Combo"
    prioritize_owned: bool = True
    provider: str | None = None
    model: str | None = None


class SettingsUpdate(BaseModel):
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_base_url: str | None = None
    rotation_set_ids_override: str | None = None


def _load_cards_map() -> dict[str, dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "\n".join(
                [
                    "SELECT c.*, COALESCE(col.count, 0) AS owned_count",
                    "FROM cards c",
                    "LEFT JOIN collection col ON col.card_id = c.card_id",
                ]
            )
        ).fetchall()
        return {r["card_id"]: deserialize_card(r, int(r["owned_count"])) for r in rows}


def _get_pool_and_related_for_ai(
    leader_class: str,
    fmt: str,
    cards_map: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pool: list[dict[str, Any]] = []
    pool_ids: set[str] = set()
    for c in cards_map.values():
        if c["is_token"]:
            continue
        if c["card_class"] not in (leader_class, "Neutral"):
            continue
        if fmt.lower() == "rotation" and not c["is_rotation"]:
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


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 0"
        ).fetchone()["n"]
        tokens = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 1"
        ).fetchone()["n"]
        rotation = conn.execute(
            "SELECT COUNT(*) AS n FROM cards WHERE is_token = 0 AND is_rotation = 1"
        ).fetchone()["n"]
        owned_unique = conn.execute(
            "SELECT COUNT(*) AS n FROM collection WHERE count > 0"
        ).fetchone()["n"]
        owned_copies = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM collection"
        ).fetchone()["n"]
        decks_count = conn.execute("SELECT COUNT(*) AS n FROM decks").fetchone()["n"]
        rot_sets = conn.execute(
            "SELECT set_id, name FROM sets WHERE is_rotation = 1 ORDER BY set_id ASC"
        ).fetchall()
    ai_cfg = resolve_ai_config()
    return {
        "status": "ok",
        "cards_playable": total,
        "cards_tokens": tokens,
        "cards_rotation": rotation,
        "owned_unique": owned_unique,
        "owned_copies": owned_copies,
        "decks_count": decks_count,
        "rotation_sets": [{"set_id": r["set_id"], "name": r["name"]} for r in rot_sets],
        "ai_provider": ai_cfg["provider"],
        "ai_model": ai_cfg["model"],
    }


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    with get_conn() as conn:
        sets_rows = conn.execute(
            "SELECT set_id, name, is_basic, is_rotation FROM sets ORDER BY set_id DESC"
        ).fetchall()
    return {
        "classes": PLAYABLE_CLASSES,
        "types": CARD_TYPES,
        "rarities": RARITIES,
        "keywords": KNOWN_KEYWORDS,
        "vial_craft_cost": VIAL_CRAFT_COST,
        "vial_liquefy_value": VIAL_LIQUEFY_VALUE,
        "rules_prompt": SVWB_RULES_PROMPT,
        "sets": [
            {
                "set_id": r["set_id"],
                "name": r["name"],
                "is_basic": bool(r["is_basic"]),
                "is_rotation": bool(r["is_rotation"]),
            }
            for r in sets_rows
        ],
    }


@app.get("/api/cards")
def list_cards(
    q: str = "",
    format: str = "rotation",
    classes: str = "Runecraft,Neutral",
    set_id: int | None = None,
    card_type: str = "",
    rarity: str = "",
    cost_min: int | None = None,
    cost_max: int | None = None,
    keyword: str = "",
    owned: str = "all",
    include_tokens: bool = False,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=60, ge=1, le=200),
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []

    if not include_tokens:
        where.append("c.is_token = 0")

    if format.lower() == "rotation":
        where.append("c.is_rotation = 1")

    if classes.strip() and classes.strip().lower() != "all":
        cls_list = [x.strip() for x in classes.split(",") if x.strip()]
        if cls_list:
            placeholders = ",".join("?" for _ in cls_list)
            where.append(f"c.card_class IN ({placeholders})")
            params.extend(cls_list)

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

    if owned == "owned":
        where.append("COALESCE(col.count, 0) > 0")
    elif owned == "missing":
        where.append("COALESCE(col.count, 0) = 0")

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    order_sql = "\n".join(
        [
            "ORDER BY",
            "  c.cost ASC,",
            "  CASE c.card_class",
            "    WHEN 'Neutral' THEN 0",
            "    WHEN 'Forestcraft' THEN 1",
            "    WHEN 'Swordcraft' THEN 2",
            "    WHEN 'Runecraft' THEN 3",
            "    WHEN 'Dragoncraft' THEN 4",
            "    WHEN 'Abysscraft' THEN 5",
            "    WHEN 'Havencraft' THEN 6",
            "    WHEN 'Portalcraft' THEN 7",
            "    ELSE 99",
            "  END ASC,",
            "  CASE c.card_type",
            "    WHEN 'Follower' THEN 1",
            "    WHEN 'Spell' THEN 2",
            "    WHEN 'Amulet' THEN 3",
            "    WHEN 'Crest' THEN 4",
            "    WHEN 'Faith' THEN 5",
            "    ELSE 99",
            "  END ASC,",
            "  c.card_set_id ASC,",
            "  CAST(c.card_id AS INTEGER) ASC",
        ]
    )
    offset = (page - 1) * limit

    with get_conn() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM cards c LEFT JOIN collection col ON col.card_id = c.card_id {where_sql}",
            params,
        ).fetchone()["n"]

        rows = conn.execute(
            f"SELECT c.*, COALESCE(col.count, 0) AS owned_count "
            f"FROM cards c LEFT JOIN collection col ON col.card_id = c.card_id "
            f"{where_sql} "
            f"{order_sql} "
            f"LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "items": [deserialize_card(r, int(r["owned_count"])) for r in rows],
    }


@app.get("/api/cards/diagnostics")
def card_diagnostics() -> dict[str, Any]:
    if not CONFIG.raw_cards_path.exists():
        return {"exists": False, "message": "No sync snapshot saved yet."}
    return {
        "exists": True,
        "snapshot": json.loads(CONFIG.raw_cards_path.read_text(encoding="utf-8")),
    }


@app.get("/api/cards/{card_id}")
def get_card(card_id: str) -> dict[str, Any]:
    cards_map = _load_cards_map()
    card = cards_map.get(card_id)
    if not card:
        raise HTTPException(status_code=404, detail="Card not found")
    related = [cards_map[rid] for rid in card["related_ids"] if rid in cards_map]
    return {"card": card, "related": related}


@app.post("/api/cards/sync")
async def sync_cards(req: SyncRequest) -> dict[str, Any]:
    try:
        return await sync_from_official(
            include_tokens=req.include_tokens, max_pages=req.max_pages
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sync failed: {exc}") from exc


@app.post("/api/cards/import")
def import_cards(payload: Any) -> dict[str, Any]:
    try:
        return import_cards_payload(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/collection/{card_id}")
def update_collection(card_id: str, body: CollectionUpdate) -> dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT 1 FROM cards WHERE card_id = ?", (card_id,)
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Card not found")
        if body.count == 0:
            conn.execute("DELETE FROM collection WHERE card_id = ?", (card_id,))
        else:
            conn.execute(
                "INSERT INTO collection (card_id, count, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(card_id) DO UPDATE SET count = excluded.count, updated_at = excluded.updated_at",
                (card_id, body.count, now),
            )
    return {"card_id": card_id, "owned": body.count}


@app.post("/api/collection/bulk")
def bulk_update_collection(body: CollectionBulkUpdate) -> dict[str, Any]:
    now = utc_now()
    updated = 0
    with get_conn() as conn:
        for cid, count in body.items.items():
            clamped = max(0, min(3, int(count)))
            exists = conn.execute(
                "SELECT 1 FROM cards WHERE card_id = ?", (str(cid),)
            ).fetchone()
            if not exists:
                continue
            if clamped == 0:
                conn.execute("DELETE FROM collection WHERE card_id = ?", (str(cid),))
            else:
                conn.execute(
                    "INSERT INTO collection (card_id, count, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(card_id) DO UPDATE SET count = excluded.count, updated_at = excluded.updated_at",
                    (str(cid), clamped, now),
                )
            updated += 1
    return {"updated": updated}


@app.get("/api/collection/export")
def export_collection() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT card_id, count FROM collection WHERE count > 0 ORDER BY card_id"
        ).fetchall()
    return {
        "exported_at": utc_now(),
        "items": {r["card_id"]: int(r["count"]) for r in rows},
    }


@app.post("/api/collection/import")
def import_collection(payload: dict[str, Any]) -> dict[str, Any]:
    items = payload.get("items", payload)
    if not isinstance(items, dict):
        raise HTTPException(
            status_code=400, detail="Expected JSON object mapping card_id to count"
        )
    return bulk_update_collection(
        CollectionBulkUpdate(items={str(k): int(v) for k, v in items.items()})
    )


@app.get("/api/decks")
def list_decks() -> dict[str, Any]:
    cards_map = _load_cards_map()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM decks ORDER BY updated_at DESC").fetchall()
    items = []
    for r in rows:
        raw_cards = json.loads(r["cards_json"])
        val = validate_deck(raw_cards, cards_map, r["leader_class"], r["format"])
        items.append(
            {
                "id": r["id"],
                "name": r["name"],
                "leader_class": r["leader_class"],
                "format": r["format"],
                "archetype": r["archetype"],
                "notes": r["notes"],
                "otk_line": r["otk_line"],
                "cards": raw_cards,
                "total_cards": val["total_cards"],
                "valid": val["valid"],
                "missing_vials": val["missing_vials"],
                "updated_at": r["updated_at"],
            }
        )
    return {"items": items}


@app.post("/api/decks")
def create_deck(body: DeckPayload) -> dict[str, Any]:
    now = utc_now()
    cards_json = json.dumps([c.model_dump() for c in body.cards])
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO decks (name, leader_class, format, archetype, notes, otk_line, cards_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                body.name.strip(),
                body.leader_class,
                body.format.lower(),
                body.archetype.strip(),
                body.notes,
                body.otk_line,
                cards_json,
                now,
                now,
            ),
        )
        deck_id = cur.lastrowid
    return get_deck(int(deck_id))


@app.get("/api/decks/{deck_id}")
def get_deck(deck_id: int) -> dict[str, Any]:
    cards_map = _load_cards_map()
    with get_conn() as conn:
        r = conn.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Deck not found")
    raw_cards = json.loads(r["cards_json"])
    val = validate_deck(raw_cards, cards_map, r["leader_class"], r["format"])
    return {
        "id": r["id"],
        "name": r["name"],
        "leader_class": r["leader_class"],
        "format": r["format"],
        "archetype": r["archetype"],
        "notes": r["notes"],
        "otk_line": r["otk_line"],
        "cards": raw_cards,
        "validation": val,
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


@app.put("/api/decks/{deck_id}")
def update_deck(deck_id: int, body: DeckPayload) -> dict[str, Any]:
    now = utc_now()
    cards_json = json.dumps([c.model_dump() for c in body.cards])
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM decks WHERE id = ?", (deck_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Deck not found")
        conn.execute(
            "UPDATE decks SET name = ?, leader_class = ?, format = ?, archetype = ?, notes = ?, otk_line = ?, cards_json = ?, updated_at = ? "
            "WHERE id = ?",
            (
                body.name.strip(),
                body.leader_class,
                body.format.lower(),
                body.archetype.strip(),
                body.notes,
                body.otk_line,
                cards_json,
                now,
                deck_id,
            ),
        )
    return get_deck(deck_id)


@app.delete("/api/decks/{deck_id}")
def delete_deck(deck_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
    return {"deleted": deck_id}


@app.get("/api/decks/{deck_id}/export-text", response_class=PlainTextResponse)
def export_deck_text(deck_id: int) -> str:
    deck = get_deck(deck_id)
    lines = [
        f"{deck['name']} ({deck['leader_class']} - {deck['format'].title()})",
        "",
    ]
    for entry in deck["validation"]["entries"]:
        c = entry["card"]
        lines.append(
            f"{entry['count']}x {c['name']} [{c['cost']} PP | {c['card_set_name']}]"
        )
    return "\n".join(lines)


@app.post("/api/decks/validate")
def validate_deck_endpoint(body: DeckValidateRequest) -> dict[str, Any]:
    cards_map = _load_cards_map()
    return validate_deck(
        [c.model_dump() for c in body.cards], cards_map, body.leader_class, body.format
    )


def _extract_json_deck_text(raw: str) -> str | None:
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


@app.post("/api/decks/import-text")
def import_deck_text(body: DeckImportTextRequest) -> dict[str, Any]:
    cards_map = _load_cards_map()
    raw = body.text.strip()
    json_candidate = _extract_json_deck_text(raw)

    if json_candidate is not None:
        try:
            data = json.loads(json_candidate)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            raise HTTPException(
                status_code=400,
                detail="JSON must be an object containing a 'cards' list",
            )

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
            matched_json.append({"card_id": cid, "count": count})

        val = validate_deck(matched_json, cards_map, body.leader_class, body.format)
        otk_raw = data.get("otk_line", [])
        summary = str(data.get("summary", "")).strip()
        mulligan = str(data.get("mulligan_guide", "")).strip()
        notes = f"{summary}\n\nMULLIGAN: {mulligan}".strip() if mulligan else summary
        return {
            "mode": "json",
            "deck_name": str(
                data.get("deck_name") or f"{body.leader_class} AI Deck"
            ).strip(),
            "archetype": str(data.get("archetype", "")).strip(),
            "summary": summary,
            "mulligan_guide": mulligan,
            "notes": notes,
            "otk_line": otk_raw,
            "substitutions": (
                data.get("substitutions", [])
                if isinstance(data.get("substitutions"), list)
                else []
            ),
            "cards": matched_json,
            "unresolved": [],
            "validation": val,
        }

    by_name: dict[str, dict[str, Any]] = {}
    for card in cards_map.values():
        if card["is_token"]:
            continue
        if card["card_class"] not in (body.leader_class, "Neutral"):
            continue
        key = card["name"].strip().lower()
        existing = by_name.get(key)
        if (
            not existing
            or (card["is_rotation"] and not existing["is_rotation"])
            or card["card_set_id"] > existing["card_set_id"]
        ):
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

    val = validate_deck(matched, cards_map, body.leader_class, body.format)
    return {
        "mode": "text",
        "cards": matched,
        "unresolved": unresolved,
        "validation": val,
    }


@app.post("/api/otk/probability")
def otk_probability(body: OtkRequest) -> dict[str, Any]:
    try:
        return compute_otk_probabilities(
            deck_size=body.deck_size,
            max_turn=body.max_turn,
            extra_draws_per_turn=body.extra_draws_per_turn,
            flat_extra_draws=body.flat_extra_draws,
            mulligan_enabled=body.mulligan_enabled,
            groups=[g.model_dump() for g in body.groups],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/ai/prompt-pack")
def ai_prompt_pack(body: AiRequest) -> dict[str, Any]:
    cards_map = _load_cards_map()
    pool, related = _get_pool_and_related_for_ai(
        body.leader_class, body.format, cards_map
    )
    if not pool:
        raise HTTPException(
            status_code=400,
            detail="Card database is empty for the selected class/format. Sync cards first.",
        )
    pack = build_prompt_pack(
        body.goal,
        body.leader_class,
        body.format,
        body.archetype,
        body.prioritize_owned,
        pool,
        related,
    )
    return {"pool_size": len(pool), "related_size": len(related), "prompt_pack": pack}


@app.post("/api/ai/generate")
async def ai_generate(body: AiRequest) -> dict[str, Any]:
    cards_map = _load_cards_map()
    pool, related = _get_pool_and_related_for_ai(
        body.leader_class, body.format, cards_map
    )
    if not pool:
        raise HTTPException(
            status_code=400,
            detail="Card database is empty for the selected class/format. Sync cards first.",
        )
    try:
        return await generate_deck_with_ai(
            goal=body.goal,
            leader_class=body.leader_class,
            fmt=body.format,
            archetype=body.archetype,
            prioritize_owned=body.prioritize_owned,
            pool_cards=pool,
            all_cards_by_id=cards_map,
            related_cards=related,
            provider_override=body.provider,
            model_override=body.model,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"AI generation failed: {exc}"
        ) from exc


@app.get("/api/settings")
def read_settings() -> dict[str, Any]:
    stored = get_all_settings()
    ai_cfg = resolve_ai_config()
    return {
        "ai_provider": ai_cfg["provider"],
        "ai_model": ai_cfg["model"],
        "ai_base_url": ai_cfg["base_url"],
        "rotation_set_ids_override": stored.get("rotation_set_ids_override", ""),
        "ollama_base_url": CONFIG.ollama_base_url,
        "keys_configured": {
            "gemini": bool(CONFIG.gemini_api_key),
            "openai": bool(CONFIG.openai_api_key),
            "anthropic": bool(CONFIG.anthropic_api_key),
        },
    }


@app.put("/api/settings")
def write_settings(body: SettingsUpdate) -> dict[str, Any]:
    if body.ai_provider is not None:
        set_setting("ai_provider", body.ai_provider.strip().lower())
    if body.ai_model is not None:
        set_setting("ai_model", body.ai_model.strip())
    if body.ai_base_url is not None:
        set_setting("ai_base_url", body.ai_base_url.strip())
    if body.rotation_set_ids_override is not None:
        set_setting("rotation_set_ids_override", body.rotation_set_ids_override.strip())
        recompute_rotation_flags()
    return read_settings()
