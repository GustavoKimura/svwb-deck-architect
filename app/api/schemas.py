from pydantic import BaseModel, Field


class SyncRequest(BaseModel):
    include_tokens: bool = True
    max_pages: int = Field(default=150, ge=1, le=250)


class DeckCardItem(BaseModel):
    card_id: str
    count: int = Field(ge=1, le=40)


class DeckPayload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    archetype: str = ""
    notes: str = ""
    gameplan: str = ""
    cards: list[DeckCardItem] = Field(default_factory=list)


class DeckValidateRequest(BaseModel):
    cards: list[DeckCardItem] = Field(default_factory=list)


class DeckImportRequest(BaseModel):
    text: str


class OtkGroup(BaseModel):
    label: str
    copies: int = Field(ge=0, le=40)
    min_needed: int = Field(default=1, ge=1, le=10)
    keep_in_mulligan: bool = True


class OtkRequest(BaseModel):
    deck_size: int = Field(default=40, ge=10, le=60)
    max_turn: int = Field(default=10, ge=1, le=15)
    extra_draws_per_turn: float = Field(default=0.0, ge=0.0, le=5.0)
    flat_extra_draws: int = Field(default=0, ge=0, le=15)
    mulligan_enabled: bool = True
    groups: list[OtkGroup] = Field(default_factory=list)


class AiRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)
    archetype: str = "Spellboost OTK"
    provider: str | None = None
    model: str | None = None
    current_deck: list[DeckCardItem] | None = None
    current_deck_name: str = ""


class SettingsUpdate(BaseModel):
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_base_url: str | None = None
