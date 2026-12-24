import { api } from "./api.js";
import {
    clearStaleAiAuditOnDeckDelete,
    syncArchitectActiveDeckBanner,
} from "./architect.js";
import { clearOtkResults, syncOtkDeckDropdown } from "./otk.js";
import {
    adjustActiveDeckCard,
    countActivePickerFilters,
    getDeckCardCount,
    resetActiveDeck,
    resetPickerFilters,
    setActiveDeck,
    state,
} from "./state.js";
import { esc, renderCardThumb, renderCurve, toast, withButtonLoading } from "./ui.js";

let pickerAbort = null;
let deleteConfirmTimer = null;

function disarmDeleteConfirm() {
    clearTimeout(deleteConfirmTimer);
    state.deleteConfirmArmed = false;
    const btn = document.getElementById("btn-builder-delete");
    btn.classList.remove("confirming");
    btn.textContent = "Delete";
}

function syncDeckHeaderControls() {
    const badge = document.getElementById("deck-state-badge");
    const saveBtn = document.getElementById("btn-builder-save");
    const delBtn = document.getElementById("btn-builder-delete");
    const hasId = state.activeDeck.id !== null;
    const hasContent = Boolean(state.activeDeck.name.trim() || state.activeDeck.cards.length);

    if (hasId && !state.isDirty) {
        badge.textContent = "Saved";
        badge.className = "badge ok";
    } else if (hasId && state.isDirty) {
        badge.textContent = "Unsaved Changes";
        badge.className = "badge warn";
    } else if (hasContent) {
        badge.textContent = "Unsaved Draft";
        badge.className = "badge warn";
    } else {
        badge.textContent = "New Draft";
        badge.className = "badge";
    }

    saveBtn.textContent = hasId ? "Update Deck" : "Save Deck";
    saveBtn.disabled = !hasContent;
    delBtn.disabled = !hasId;
    if (!hasId) disarmDeleteConfirm();
}

export function renderDeckFormInputs() {
    document.getElementById("deck-name-input").value = state.activeDeck.name;
    document.getElementById("deck-archetype-input").value = state.activeDeck.archetype;
    document.getElementById("deck-gameplan-input").value = state.activeDeck.gameplan;
    syncDeckHeaderControls();
}

export async function refreshValidation() {
    renderDeckFormInputs();

    const cleanCards = state.activeDeck.cards
        .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
        .filter((c) => c.card_id && c.count > 0);

    const val = await api.validateDeck(cleanCards);
    state.activeValidation = val;
    syncOtkDeckDropdown();
    syncArchitectActiveDeckBanner();

    renderCurve(document.getElementById("builder-curve"), val.curve);

    const vBox = document.getElementById("validation-banner");
    if (cleanCards.length === 0) {
        vBox.className = "validation-box neutral";
        vBox.innerHTML = `Empty draft (0/40). Generate a blueprint in <strong>AI Architect</strong>, select a saved deck, or add Runecraft &amp; Neutral Rotation cards on the right.`;
    } else if (val.valid) {
        vBox.className = "validation-box";
        const warnHtml = val.warnings?.length
            ? `<div class="muted" style="margin-top:4px;">${val.warnings.map((w) => esc(w)).join(" · ")}</div>`
            : "";
        vBox.innerHTML = `<strong>Legal Runecraft Rotation Deck (${val.total_cards}/40)</strong>${warnHtml}`;
    } else {
        vBox.className = "validation-box invalid";
        vBox.innerHTML = `<strong>Validation Issues (${val.total_cards}/40):</strong><ul>${val.errors.map((err) => `<li>${esc(err)}</li>`).join("")}</ul>`;
    }

    const statsEl = document.getElementById("builder-stats");
    const classBadges = [
        `<span class="badge">Runecraft: ${val.class_counts?.Runecraft || 0}</span>`,
        `<span class="badge">Neutral: ${val.class_counts?.Neutral || 0}</span>`,
    ];
    const typeBadges = Object.entries(val.type_counts).map(
        ([t, n]) => `<span class="badge">${esc(t)}: ${n}</span>`
    );
    statsEl.innerHTML = [...classBadges, ...typeBadges].join("");

    const analyticsEl = document.getElementById("builder-analytics");
    if (val.total_cards === 0) {
        analyticsEl.innerHTML = "";
    } else {
        const r = val.roles || {};
        const metrics = [
            `Avg PP: ${val.avg_cost.toFixed(2)}`,
            `<=2 PP: ${val.early_curve_count}`,
            `Draw: ${r.draw || 0}`,
            `Removal: ${r.removal || 0}`,
            `Heal: ${r.healing || 0}`,
            `Ward: ${r.ward || 0}`,
            `SB Triggers: ${r.spellboost_sources || 0}`,
            `SB Payoffs: ${r.spellboost_payoffs || 0}`,
        ];
        if ((r.earth_sigil || 0) > 0 || (r.earth_rite || 0) > 0) {
            metrics.push(`Sigil: ${r.earth_sigil || 0}`, `Earth Rite: ${r.earth_rite || 0}`);
        }
        analyticsEl.innerHTML = metrics
            .map((m) => `<span class="metric-pill">${esc(m)}</span>`)
            .join("");
    }

    const table = document.getElementById("builder-cards-table");
    if (!val.entries.length) {
        table.innerHTML = `<div class="muted" style="font-size:12px;padding:10px 4px;">No cards in active draft.</div>`;
        return;
    }

    table.innerHTML = val.entries
        .map(
            (e) => `
        <div class="dock-row rarity-${esc(e.card.rarity)}">
          <span class="dock-cost">${e.card.cost}</span>
          ${renderCardThumb(e.card)}
          <span class="dock-row-name" data-detail-id="${esc(e.card_id)}" title="${esc(e.card.name)}">${esc(e.card.name)} <span class="muted">(${esc(e.card.card_set_name)})</span></span>
          <div class="dock-qty-controls">
            <button class="btn btn-xs" data-deck-dec="${esc(e.card_id)}">-</button>
            <span class="mono">${e.count}</span>
            <button class="btn btn-xs" data-deck-inc="${esc(e.card_id)}" ${e.count >= 3 ? "disabled" : ""}>+</button>
          </div>
        </div>
      `
        )
        .join("");
}

export async function loadDecks() {
    const res = await api.listDecks();
    state.savedDecks = res.items;
    document.getElementById("nav-decks-count").textContent = String(res.items.length);

    const list = document.getElementById("saved-decks-list");
    if (!res.items.length) {
        list.innerHTML = `<div class="picker-empty">No saved Runecraft decks yet.<br/>Build one in AI Architect or save a draft here.</div>`;
        return;
    }
    list.innerHTML = res.items
        .map(
            (d) => `
        <div class="saved-deck-item ${state.activeDeck.id === d.id ? "active" : ""}" data-load-deck="${d.id}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <strong>${esc(d.name)}</strong>
            <span class="badge ${d.valid ? "ok" : "err"}">${d.total_cards}/40</span>
          </div>
          <div class="muted" style="font-size:11px;margin-top:4px;">
            ${esc(d.archetype || "Runecraft Rotation")}
          </div>
        </div>
      `
        )
        .join("");
}

export function renderPickerCostChips() {
    const box = document.getElementById("picker-cost-chips");
    const costs = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
    box.innerHTML = costs
        .map((cost) => {
            const label = cost === 10 ? "10+" : String(cost);
            const active = state.pickerFilters.cost === cost ? "active" : "";
            return `<button class="chip cost-chip ${active}" data-picker-cost="${cost}">${label}</button>`;
        })
        .join("");
}

export function syncPickerControlsUI() {
    const f = state.pickerFilters;
    document.getElementById("picker-q").value = f.q;
    document.getElementById("picker-set").value = f.setId;
    document.getElementById("picker-type").value = f.cardType;
    document.getElementById("picker-keyword").value = f.keyword;
    document.querySelectorAll("#picker-scope-pills .scope-pill").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.scope === f.scope);
    });
    renderPickerCostChips();

    const activeCount = countActivePickerFilters();
    const resetBtn = document.getElementById("btn-picker-reset");
    resetBtn.disabled = activeCount === 0;
    resetBtn.textContent = activeCount > 0 ? `Reset (${activeCount})` : "Reset";
}

export function renderPickerCards() {
    const grid = document.getElementById("picker-grid");
    const maxPage = Math.max(1, Math.ceil(state.pickerTotal / state.pickerLimit));
    document.getElementById("picker-count").textContent =
        state.pickerTotal === 1 ? "1 card" : `${state.pickerTotal} cards`;
    document.getElementById("picker-page-indicator").textContent = `${state.pickerPage} / ${maxPage}`;
    document.getElementById("btn-picker-prev").disabled = state.pickerPage <= 1;
    document.getElementById("btn-picker-next").disabled = state.pickerPage >= maxPage;

    if (!state.pickerCards.length) {
        const hasFilters = countActivePickerFilters() > 0;
        grid.innerHTML = `
      <div class="picker-empty">
        <div>No Rotation cards match the active filters.</div>
        ${hasFilters ? `<button class="btn btn-ghost btn-xs" data-reset-picker="1">Clear Filters</button>` : ""}
      </div>
    `;
        return;
    }

    grid.innerHTML = state.pickerCards
        .map((c) => {
            const inDeck = getDeckCardCount(c.card_id);
            const artUrl = c.banner_url || c.image_url;
            const art = artUrl ? `<img src="${esc(artUrl)}" alt="${esc(c.name)}" loading="lazy" />` : "";
            const stats = c.card_type === "Follower" ? ` · ${c.atk ?? 0}/${c.life ?? 0}` : "";
            return `
        <article class="picker-card rarity-${esc(c.rarity)}">
          <div class="picker-art" data-detail-id="${esc(c.card_id)}">
            ${art}
            <span class="picker-cost">${c.cost}</span>
          </div>
          <div class="picker-meta" data-detail-id="${esc(c.card_id)}">
            <div class="picker-name">${esc(c.name)}</div>
            <div class="picker-sub">${esc(c.card_class)} &middot; ${esc(c.card_type)}${stats} &middot; ${esc(c.card_set_name)}</div>
            <div class="picker-text">${esc(c.skill_text || "No ability text.")}</div>
          </div>
          <button class="btn btn-primary btn-xs" data-add-id="${esc(c.card_id)}" ${inDeck >= 3 ? "disabled" : ""}>
            ${inDeck > 0 ? `+1 (${inDeck})` : "+ Add"}
          </button>
        </article>
      `;
        })
        .join("");
}

export async function loadPickerCards(page = 1) {
    if (pickerAbort) pickerAbort.abort();
    pickerAbort = new AbortController();

    state.pickerPage = page;
    syncPickerControlsUI();

    const f = state.pickerFilters;
    const params = new URLSearchParams();
    if (f.q.trim()) params.set("q", f.q.trim());
    params.set("scope", f.scope);
    if (f.setId) params.set("set_id", f.setId);
    if (f.cardType) params.set("card_type", f.cardType);
    if (f.keyword) params.set("keyword", f.keyword);
    if (f.cost !== null) {
        params.set("cost_min", String(f.cost));
        if (f.cost < 10) params.set("cost_max", String(f.cost));
    }
    params.set("page", String(state.pickerPage));
    params.set("limit", String(state.pickerLimit));

    const grid = document.getElementById("picker-grid");
    grid.classList.add("is-loading");
    try {
        const res = await api.listCards(params, pickerAbort.signal);
        state.pickerCards = res.items;
        state.pickerTotal = res.total;
        renderPickerCards();
    } catch (err) {
        if (err.name !== "AbortError") toast(err.message, "error");
    } finally {
        grid.classList.remove("is-loading");
    }
}

export function applyDeckAdjustment(cardId, delta) {
    adjustActiveDeckCard(cardId, delta);
    renderPickerCards();
    refreshValidation();
}

export function bindStudioEvents({ onDecksChanged }) {
    for (const [id, key] of [
        ["deck-name-input", "name"],
        ["deck-archetype-input", "archetype"],
        ["deck-gameplan-input", "gameplan"],
    ]) {
        document.getElementById(id).addEventListener("input", (e) => {
            state.activeDeck[key] = e.target.value;
            state.isDirty = true;
            syncDeckHeaderControls();
            syncArchitectActiveDeckBanner();
        });
    }

    document.getElementById("btn-new-deck").addEventListener("click", async () => {
        resetActiveDeck();
        clearOtkResults();
        document.getElementById("deck-import-text").value = "";
        await refreshValidation();
        await loadDecks();
        renderPickerCards();
        document.getElementById("deck-name-input").focus();
    });

    document.getElementById("btn-builder-clear").addEventListener("click", async () => {
        resetActiveDeck();
        clearOtkResults();
        document.getElementById("deck-import-text").value = "";
        await refreshValidation();
        await loadDecks();
        renderPickerCards();
        toast("Draft cleared.", "info");
    });

    document.getElementById("btn-builder-save").addEventListener("click", async (e) => {
        const name = state.activeDeck.name.trim() || "Untitled Runecraft Deck";
        state.activeDeck.name = name;
        const payload = {
            name,
            archetype: state.activeDeck.archetype.trim(),
            notes: state.activeDeck.notes || "",
            gameplan: state.activeDeck.gameplan,
            cards: state.activeDeck.cards
                .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
                .filter((c) => c.card_id && c.count > 0),
        };
        await withButtonLoading(e.currentTarget, "Saving...", async () => {
            const saved = state.activeDeck.id
                ? await api.updateDeck(state.activeDeck.id, payload)
                : await api.createDeck(payload);
            setActiveDeck(saved, false);
            toast(`Saved deck: ${saved.name}`, "success");
            await onDecksChanged();
            await refreshValidation();
            renderPickerCards();
        });
    });

    document.getElementById("btn-builder-delete").addEventListener("click", async (e) => {
        if (!state.activeDeck.id) return;
        const btn = e.currentTarget;
        if (!state.deleteConfirmArmed) {
            state.deleteConfirmArmed = true;
            btn.classList.add("confirming");
            btn.textContent = "Confirm Delete?";
            clearTimeout(deleteConfirmTimer);
            deleteConfirmTimer = setTimeout(disarmDeleteConfirm, 3500);
            return;
        }

        const deletedId = state.activeDeck.id;
        disarmDeleteConfirm();
        await withButtonLoading(btn, "Deleting...", async () => {
            await api.deleteDeck(deletedId);
            clearStaleAiAuditOnDeckDelete(deletedId);
            clearOtkResults();
            resetActiveDeck();
            document.getElementById("deck-import-text").value = "";
            await onDecksChanged();
            await refreshValidation();
            renderPickerCards();
            toast("Deck deleted.", "success");
        });
    });

    document.getElementById("saved-decks-list").addEventListener("click", async (e) => {
        const item = e.target.closest("[data-load-deck]");
        if (!item) return;
        try {
            const d = await api.getDeck(item.dataset.loadDeck);
            setActiveDeck(d, false);
            clearOtkResults();
            await refreshValidation();
            await loadDecks();
            renderPickerCards();
        } catch (err) {
            toast(err.message, "error");
        }
    });

    document.getElementById("btn-clear-import").addEventListener("click", () => {
        document.getElementById("deck-import-text").value = "";
    });

    document.getElementById("btn-import-text").addEventListener("click", async (e) => {
        const raw = document.getElementById("deck-import-text").value.trim();
        if (!raw) {
            toast("Paste deck text or AI JSON first.", "error");
            return;
        }
        await withButtonLoading(e.currentTarget, "Importing...", async () => {
            try {
                const res = await api.importDeck(raw);
                if (res.mode === "json") {
                    setActiveDeck(
                        {
                            id: null,
                            name: res.deck_name || "Runecraft Rotation Deck",
                            archetype: res.archetype || "",
                            notes: res.notes || "",
                            gameplan: Array.isArray(res.gameplan)
                                ? res.gameplan.join("\n\n")
                                : String(res.gameplan || ""),
                            cards: res.cards || [],
                        },
                        true
                    );
                } else {
                    state.activeDeck.cards = res.cards || [];
                    state.isDirty = true;
                }
                clearOtkResults();
                await refreshValidation();
                await loadDecks();
                renderPickerCards();
                if (res.unresolved?.length) toast(`Unresolved cards: ${res.unresolved.join(", ")}`, "error");
                else if (res.validation?.valid) toast("40/40 Rotation deck imported.", "success");
                else toast("Deck imported with validation issues.", "error");
            } catch (err) {
                toast(err.message, "error");
            }
        });
    });

    document.getElementById("btn-export-text").addEventListener("click", async () => {
        const entries = state.activeValidation?.entries || [];
        if (!entries.length) {
            toast("Active draft has no cards to export.", "error");
            return;
        }
        const lines = entries.map(
            (e) => `${e.count}x ${e.card.name} [${e.card.cost} PP | ${e.card.card_set_name}]`
        );
        const text = lines.join("\n");
        await navigator.clipboard.writeText(text).catch(() => { });
        document.getElementById("deck-import-text").value = text;
        toast("Decklist copied to clipboard.", "success");
    });

    let searchTimer = null;
    document.getElementById("picker-q").addEventListener("input", (e) => {
        state.pickerFilters.q = e.target.value;
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => loadPickerCards(1), 200);
    });

    document.getElementById("picker-scope-pills").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-scope]");
        if (!btn) return;
        state.pickerFilters.scope = btn.dataset.scope;
        loadPickerCards(1);
    });

    document.getElementById("picker-set").addEventListener("change", (e) => {
        state.pickerFilters.setId = e.target.value;
        loadPickerCards(1);
    });

    document.getElementById("picker-type").addEventListener("change", (e) => {
        state.pickerFilters.cardType = e.target.value;
        loadPickerCards(1);
    });

    document.getElementById("picker-keyword").addEventListener("change", (e) => {
        state.pickerFilters.keyword = e.target.value;
        loadPickerCards(1);
    });

    document.getElementById("picker-cost-chips").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-picker-cost]");
        if (!btn) return;
        const cost = Number(btn.dataset.pickerCost);
        state.pickerFilters.cost = state.pickerFilters.cost === cost ? null : cost;
        loadPickerCards(1);
    });

    document.getElementById("btn-picker-reset").addEventListener("click", () => {
        resetPickerFilters();
        loadPickerCards(1);
    });

    document.getElementById("btn-picker-prev").addEventListener("click", () => {
        loadPickerCards(Math.max(1, state.pickerPage - 1));
    });

    document.getElementById("btn-picker-next").addEventListener("click", () => {
        loadPickerCards(state.pickerPage + 1);
    });

    document.getElementById("picker-grid").addEventListener("click", (e) => {
        const resetBtn = e.target.closest("[data-reset-picker]");
        if (resetBtn) {
            resetPickerFilters();
            loadPickerCards(1);
            return;
        }
        const addBtn = e.target.closest("[data-add-id]");
        if (addBtn) applyDeckAdjustment(addBtn.dataset.addId, 1);
    });
}