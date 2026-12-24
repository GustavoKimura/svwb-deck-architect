async function request(url, options = {}) {
    const { signal, ...rest } = options;
    const init = {
        headers: { "Content-Type": "application/json", ...(rest.headers || {}) },
        signal,
        ...rest,
    };
    const resp = await fetch(url, init);
    if (!resp.ok) {
        let detail = `${resp.status} ${resp.statusText}`;
        try {
            const data = await resp.json();
            if (data.detail) detail = data.detail;
        } catch (_) { }
        throw new Error(detail);
    }
    const ct = resp.headers.get("content-type") || "";
    return ct.includes("application/json") ? resp.json() : resp.text();
}

export const api = {
    syncCards: () =>
        request("/api/cards/sync", {
            method: "POST",
            body: JSON.stringify({ include_tokens: true, max_pages: 150 }),
        }),
    getHealth: () => request("/api/health"),
    getMeta: () => request("/api/meta"),
    listCards: (params, signal) =>
        request(`/api/cards?${params.toString()}`, { signal }),
    getCard: (cardId) => request(`/api/cards/${encodeURIComponent(cardId)}`),
    listDecks: () => request("/api/decks"),
    getDeck: (deckId) => request(`/api/decks/${deckId}`),
    createDeck: (payload) =>
        request("/api/decks", { method: "POST", body: JSON.stringify(payload) }),
    updateDeck: (deckId, payload) =>
        request(`/api/decks/${deckId}`, {
            method: "PUT",
            body: JSON.stringify(payload),
        }),
    deleteDeck: (deckId) =>
        request(`/api/decks/${deckId}`, { method: "DELETE" }),
    validateDeck: (cards) =>
        request("/api/decks/validate", {
            method: "POST",
            body: JSON.stringify({ cards }),
        }),
    importDeck: (text) =>
        request("/api/decks/import-text", {
            method: "POST",
            body: JSON.stringify({ text }),
        }),
    calcOtk: (payload) =>
        request("/api/otk/probability", {
            method: "POST",
            body: JSON.stringify(payload),
        }),
    buildPromptPack: (payload) =>
        request("/api/ai/prompt-pack", {
            method: "POST",
            body: JSON.stringify(payload),
        }),
    generateAiDeck: (payload) =>
        request("/api/ai/generate", {
            method: "POST",
            body: JSON.stringify(payload),
        }),
    getSettings: () => request("/api/settings"),
    saveSettings: (payload) =>
        request("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
};