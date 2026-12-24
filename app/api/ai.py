from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.schemas import AiRequest
from app.repositories.card_repo import get_all_cards_map
from app.services.ai_prompts import (
    build_prompt_pack,
    format_active_deck_for_prompt,
    get_runecraft_ai_pool,
)
from app.services.ai_service import generate_deck_with_ai

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/prompt-pack")
def ai_prompt_pack(body: AiRequest) -> dict[str, Any]:
    cards_map = get_all_cards_map()
    pool, related = get_runecraft_ai_pool(cards_map)
    if not pool:
        raise HTTPException(
            status_code=400,
            detail="Runecraft Rotation pool is empty. Reload to sync official data.",
        )
    deck_summary = (
        format_active_deck_for_prompt(
            [c.model_dump() for c in body.current_deck],
            cards_map,
            body.current_deck_name,
        )
        if body.current_deck
        else ""
    )
    pack = build_prompt_pack(
        body.goal,
        body.archetype,
        pool,
        related,
        current_deck_summary=deck_summary,
    )
    return {
        "pool_size": len(pool),
        "related_size": len(related),
        "included_deck": bool(deck_summary),
        "prompt_pack": pack,
    }


@router.post("/generate")
async def ai_generate(body: AiRequest) -> dict[str, Any]:
    cards_map = get_all_cards_map()
    pool, related = get_runecraft_ai_pool(cards_map)
    if not pool:
        raise HTTPException(
            status_code=400,
            detail="Runecraft Rotation pool is empty. Reload to sync official data.",
        )
    deck_summary = (
        format_active_deck_for_prompt(
            [c.model_dump() for c in body.current_deck],
            cards_map,
            body.current_deck_name,
        )
        if body.current_deck
        else ""
    )
    try:
        return await generate_deck_with_ai(
            goal=body.goal,
            archetype=body.archetype,
            pool_cards=pool,
            all_cards_by_id=cards_map,
            related_cards=related,
            provider_override=body.provider,
            model_override=body.model,
            current_deck_summary=deck_summary,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"AI generation failed: {exc}"
        ) from exc
