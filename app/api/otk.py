from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.schemas import OtkRequest
from app.domain.probability import compute_otk_probabilities

router = APIRouter(prefix="/api/otk", tags=["otk"])


@router.post("/probability")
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
