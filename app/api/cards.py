from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.repositories.card_repo import get_card_with_related, query_rotation_cards

router = APIRouter(prefix="/api/cards", tags=["cards"])


@router.get("")
def list_cards(
    q: str = "",
    scope: str = "all",
    set_id: int | None = None,
    card_type: str = "",
    rarity: str = "",
    cost_min: int | None = None,
    cost_max: int | None = None,
    keyword: str = "",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=24, ge=1, le=200),
) -> dict[str, Any]:
    return query_rotation_cards(
        q=q,
        scope=scope,
        set_id=set_id,
        card_type=card_type,
        rarity=rarity,
        cost_min=cost_min,
        cost_max=cost_max,
        keyword=keyword,
        page=page,
        limit=limit,
    )


@router.get("/{card_id}")
def get_card(card_id: str) -> dict[str, Any]:
    result = get_card_with_related(card_id)
    if not result:
        raise HTTPException(status_code=404, detail="Card not found")
    return result
