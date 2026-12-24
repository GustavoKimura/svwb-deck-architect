from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.api.schemas import DeckImportRequest, DeckPayload, DeckValidateRequest
from app.domain.deck_parser import parse_deck_input
from app.domain.validator import validate_deck
from app.repositories.card_repo import get_all_cards_map
from app.repositories.deck_repo import (
    create_deck_raw,
    delete_deck_raw,
    get_deck_raw,
    list_decks_raw,
    update_deck_raw,
)

router = APIRouter(prefix="/api/decks", tags=["decks"])


@router.get("")
def list_decks() -> dict[str, Any]:
    cards_map = get_all_cards_map()
    items = []
    for d in list_decks_raw():
        val = validate_deck(d["cards"], cards_map)
        items.append(
            {
                "id": d["id"],
                "name": d["name"],
                "archetype": d["archetype"],
                "notes": d["notes"],
                "gameplan": d["gameplan"],
                "cards": d["cards"],
                "total_cards": val["total_cards"],
                "valid": val["valid"],
                "updated_at": d["updated_at"],
            }
        )
    return {"items": items}


@router.post("")
def create_deck(body: DeckPayload) -> dict[str, Any]:
    deck_id = create_deck_raw(
        name=body.name,
        archetype=body.archetype,
        notes=body.notes,
        gameplan=body.gameplan,
        cards=[c.model_dump() for c in body.cards],
    )
    return get_deck(deck_id)


@router.get("/{deck_id}")
def get_deck(deck_id: int) -> dict[str, Any]:
    raw = get_deck_raw(deck_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Deck not found")
    val = validate_deck(raw["cards"], get_all_cards_map())
    return {**raw, "validation": val}


@router.put("/{deck_id}")
def update_deck(deck_id: int, body: DeckPayload) -> dict[str, Any]:
    updated = update_deck_raw(
        deck_id=deck_id,
        name=body.name,
        archetype=body.archetype,
        notes=body.notes,
        gameplan=body.gameplan,
        cards=[c.model_dump() for c in body.cards],
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Deck not found")
    return get_deck(deck_id)


@router.delete("/{deck_id}")
def delete_deck(deck_id: int) -> dict[str, Any]:
    deleted = delete_deck_raw(deck_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Deck not found")
    return {"deleted": deck_id}


@router.get("/{deck_id}/export-text", response_class=PlainTextResponse)
def export_deck_text(deck_id: int) -> str:
    deck = get_deck(deck_id)
    lines = [f"{deck['name']} (Runecraft — Rotation)", ""]
    for entry in deck["validation"]["entries"]:
        c = entry["card"]
        lines.append(
            f"{entry['count']}x {c['name']} [{c['cost']} PP | {c['card_set_name']}]"
        )
    return "\n".join(lines)


@router.post("/validate")
def validate_deck_endpoint(body: DeckValidateRequest) -> dict[str, Any]:
    return validate_deck(
        [c.model_dump() for c in body.cards],
        get_all_cards_map(),
    )


@router.post("/import-text")
def import_deck_text(body: DeckImportRequest) -> dict[str, Any]:
    try:
        return parse_deck_input(body.text, get_all_cards_map())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
