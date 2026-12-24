export function createEmptyDeck() {
    return {
        id: null,
        name: "",
        archetype: "",
        notes: "",
        gameplan: "",
        cards: [],
    };
}

export function createDefaultFilters() {
    return {
        q: "",
        scope: "all",
        setId: "",
        cardType: "",
        keyword: "",
        cost: null,
    };
}

export const state = {
    activeTab: "ai",
    activeUtility: "picker",
    aiMode: "new",
    meta: null,
    health: null,
    savedDecks: [],
    activeDeck: createEmptyDeck(),
    activeValidation: null,
    isDirty: false,
    deleteConfirmArmed: false,
    pickerFilters: createDefaultFilters(),
    pickerCards: [],
    pickerTotal: 0,
    pickerPage: 1,
    pickerLimit: 24,
    otkGroups: [
        { label: "Tetra & Ladica, Forest BFFs", copies: 3, min_needed: 1, keep_in_mulligan: true },
        { label: "Gabriel, Charitable Angel", copies: 2, min_needed: 1, keep_in_mulligan: false },
    ],
    lastAiProposal: null,
    lastPromptText: "",
};

export function resetActiveDeck() {
    state.activeDeck = createEmptyDeck();
    state.activeValidation = null;
    state.isDirty = false;
    state.deleteConfirmArmed = false;
}

export function setActiveDeck(deck, dirty = false) {
    state.activeDeck = {
        id: deck.id ?? null,
        name: deck.name ?? "",
        archetype: deck.archetype ?? "",
        notes: deck.notes ?? "",
        gameplan: deck.gameplan ?? "",
        cards: Array.isArray(deck.cards)
            ? deck.cards
                .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
                .filter((c) => c.card_id && c.count > 0)
            : [],
    };
    state.isDirty = dirty;
    state.deleteConfirmArmed = false;
}

export function adjustActiveDeckCard(cardId, delta) {
    const list = state.activeDeck.cards;
    const idx = list.findIndex((c) => c.card_id === cardId);
    if (idx === -1 && delta > 0) {
        list.push({ card_id: cardId, count: Math.min(3, delta) });
    } else if (idx !== -1) {
        const next = list[idx].count + delta;
        if (next <= 0) list.splice(idx, 1);
        else list[idx].count = Math.min(3, next);
    }
    state.isDirty = true;
}

export function getDeckCardCount(cardId) {
    const found = state.activeDeck.cards.find((c) => c.card_id === cardId);
    return found ? found.count : 0;
}

export function resetPickerFilters() {
    state.pickerFilters = createDefaultFilters();
    state.pickerPage = 1;
}

export function countActivePickerFilters() {
    const f = state.pickerFilters;
    let n = 0;
    if (f.q.trim()) n += 1;
    if (f.scope !== "all") n += 1;
    if (f.setId) n += 1;
    if (f.cardType) n += 1;
    if (f.keyword) n += 1;
    if (f.cost !== null) n += 1;
    return n;
}