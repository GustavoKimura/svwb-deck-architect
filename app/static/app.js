const state = {
    meta: null,
    cards: [],
    totalCards: 0,
    page: 1,
    limit: 48,
    selectedClasses: new Set(["Runecraft", "Neutral"]),
    selectedCost: null,
    selectedKeyword: "",
    activeDeck: {
        id: null,
        name: "Winterfest Runecraft OTK",
        leader_class: "Runecraft",
        format: "rotation",
        archetype: "Spellboost OTK",
        notes: "",
        otk_line: "",
        cards: [],
    },
    activeValidation: null,
    savedDecks: [],
    otkGroups: [
        { label: "Combo Finisher", copies: 3, min_needed: 1 },
        { label: "Enabler Spell", copies: 3, min_needed: 1 },
    ],
    lastAiProposal: null,
};

const QUICK_KEYWORDS = [
    "Spellboost",
    "Earth Rite",
    "Earth Sigil",
    "Storm",
    "Rush",
    "Ward",
    "Evolve",
    "Super-Evolve",
    "Engage",
    "Enhance",
    "Accelerate",
    "Fuse",
    "Skybound Art",
    "Clue",
    "Faith",
    "Crest",
];

function esc(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

function toast(message, kind = "info") {
    const stack = document.getElementById("toast-stack");
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 3600);
}

async function api(url, options = {}) {
    const init = {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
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
    if (ct.includes("application/json")) return resp.json();
    return resp.text();
}

function switchTab(tab) {
    document.querySelectorAll(".nav-tab").forEach((b) => {
        b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
        p.classList.toggle("active", p.id === `panel-${tab}`);
    });
    if (tab === "builder") {
        refreshValidation();
        loadDecks();
    }
    if (tab === "settings") {
        loadSettings();
    }
}

async function loadHealth() {
    const h = await api("/api/health");
    document.getElementById("stat-cards").textContent = `${h.cards_rotation} rot / ${h.cards_playable} total`;
    document.getElementById("stat-owned").textContent = `${h.owned_copies} copies`;
    document.getElementById("ai-active-badge").textContent = `${h.ai_provider} · ${h.ai_model || "auto"}`;
}

async function loadMeta() {
    state.meta = await api("/api/meta");
    const setSel = document.getElementById("filter-set");
    setSel.innerHTML = `<option value="">All Expansions</option>`;
    for (const s of state.meta.sets) {
        const tag = s.is_rotation ? " [ROT]" : "";
        setSel.insertAdjacentHTML("beforeend", `<option value="${s.set_id}">${esc(s.name)}${tag}</option>`);
    }

    for (const id of ["dock-class", "deck-class-input", "ai-class"]) {
        const sel = document.getElementById(id);
        sel.innerHTML = state.meta.classes.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
        sel.value = state.activeDeck.leader_class;
    }

    renderClassChips();
    renderCostChips();
    renderKeywordChips();
}

function renderClassChips() {
    const box = document.getElementById("class-chips");
    const all = [...(state.meta?.classes || []), "Neutral"];
    box.innerHTML = all
        .map((cls) => {
            const active = state.selectedClasses.has(cls) ? "active" : "";
            return `<button class="chip ${active}" data-cls="${esc(cls)}">${esc(cls)}</button>`;
        })
        .join("");
}

function renderCostChips() {
    const box = document.getElementById("cost-chips");
    const costs = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
    box.innerHTML = costs
        .map((cost) => {
            const label = cost === 10 ? "10+" : String(cost);
            const active = state.selectedCost === cost ? "active" : "";
            return `<button class="chip cost-chip ${active}" data-cost="${cost}">${label}</button>`;
        })
        .join("");
}

function renderKeywordChips() {
    const box = document.getElementById("keyword-chips");
    box.innerHTML = QUICK_KEYWORDS.map((kw) => {
        const active = state.selectedKeyword === kw ? "active" : "";
        return `<button class="chip ${active}" data-kw="${esc(kw)}">${esc(kw)}</button>`;
    }).join("");
}

async function loadCards(page = 1) {
    state.page = page;
    const params = new URLSearchParams();
    const q = document.getElementById("filter-q").value.trim();
    if (q) params.set("q", q);
    params.set("format", document.getElementById("filter-format").value);
    const classes = Array.from(state.selectedClasses);
    params.set("classes", classes.length ? classes.join(",") : "all");
    const setId = document.getElementById("filter-set").value;
    if (setId) params.set("set_id", setId);
    const ctype = document.getElementById("filter-type").value;
    if (ctype) params.set("card_type", ctype);
    const rarity = document.getElementById("filter-rarity").value;
    if (rarity) params.set("rarity", rarity);
    if (state.selectedCost !== null) {
        params.set("cost_min", String(state.selectedCost));
        if (state.selectedCost < 10) params.set("cost_max", String(state.selectedCost));
    }
    if (state.selectedKeyword) params.set("keyword", state.selectedKeyword);
    params.set("owned", document.getElementById("filter-owned").value);
    params.set("include_tokens", document.getElementById("filter-tokens").checked ? "true" : "false");
    params.set("page", String(state.page));
    params.set("limit", String(state.limit));

    const res = await api(`/api/cards?${params.toString()}`);
    state.cards = res.items;
    state.totalCards = res.total;
    renderCatalog();
}

function getDeckCount(cardId) {
    const found = state.activeDeck.cards.find((c) => c.card_id === cardId);
    return found ? found.count : 0;
}

function renderCatalog() {
    const grid = document.getElementById("catalog-grid");
    const maxPage = Math.max(1, Math.ceil(state.totalCards / state.limit));
    document.getElementById("catalog-count").textContent = `${state.totalCards} cards matching filters`;
    document.getElementById("page-indicator").textContent = `${state.page} / ${maxPage}`;
    document.getElementById("btn-prev-page").disabled = state.page <= 1;
    document.getElementById("btn-next-page").disabled = state.page >= maxPage;

    if (!state.cards.length) {
        grid.innerHTML = `<div class="glass-card panel-block empty-state">No cards found. Click <strong>Sync Official</strong> in the top bar or import a Card Pool JSON inside Data &amp; Settings.</div>`;
        return;
    }

    grid.innerHTML = state.cards
        .map((c) => {
            const inDeck = getDeckCount(c.card_id);
            const artUrl = c.banner_url || c.image_url;
            const art = artUrl
                ? `<img src="${esc(artUrl)}" alt="${esc(c.name)}" loading="lazy" data-fallback-name="${esc(c.name)}" />`
                : `<div class="card-art-fallback"><strong>${esc(c.name)}</strong><span>${esc(c.card_type)} &middot; ${esc(c.card_set_name)}</span></div>`;
            const stats =
                c.card_type === "Follower"
                    ? `<div class="card-stats-badge"><span class="stat-chip stat-atk">${c.atk ?? 0}</span><span class="stat-chip stat-life">${c.life ?? 0}</span></div>`
                    : "";
            const ownButtons = [0, 1, 2, 3]
                .map((n) => `<button class="own-btn ${c.owned === n ? "active" : ""}" data-own-id="${esc(c.card_id)}" data-own-val="${n}">${n}</button>`)
                .join("");

            return `
        <article class="game-card rarity-${esc(c.rarity)}">
          <div class="card-art" data-detail-id="${esc(c.card_id)}">
            ${art}
            <div class="cost-orb">${c.cost}</div>
            <span class="rarity-dot ${esc(c.rarity)}">${esc(c.rarity)}</span>
            ${stats}
          </div>
          <div class="card-body">
            <div class="card-name" data-detail-id="${esc(c.card_id)}">${esc(c.name)}</div>
            <div class="card-sub">${esc(c.card_class)} &middot; ${esc(c.card_type)} &middot; ${esc(c.card_set_name)}</div>
            <div class="card-text">${esc(c.skill_text || "No ability text.")}</div>
          </div>
          <div class="card-footer">
            <div class="owned-stepper" title="Owned copies">${ownButtons}</div>
            <button class="btn btn-primary btn-xs" data-add-id="${esc(c.card_id)}" ${c.is_token ? "disabled" : ""}>
              ${inDeck > 0 ? `+1 (${inDeck})` : "+ Deck"}
            </button>
          </div>
        </article>
      `;
        })
        .join("");

    grid.querySelectorAll("img[data-fallback-name]").forEach((img) => {
        img.addEventListener("error", () => {
            const name = img.dataset.fallbackName;
            img.replaceWith(Object.assign(document.createElement("div"), { className: "card-art-fallback", textContent: name }));
        });
    });
}

async function setOwned(cardId, count) {
    await api(`/api/collection/${encodeURIComponent(cardId)}`, {
        method: "PUT",
        body: JSON.stringify({ count }),
    });
    const card = state.cards.find((c) => c.card_id === cardId);
    if (card) card.owned = count;
    renderCatalog();
    await loadHealth();
    await refreshValidation();
}

function adjustDeckCard(cardId, delta) {
    const list = state.activeDeck.cards;
    const idx = list.findIndex((c) => c.card_id === cardId);
    if (idx === -1 && delta > 0) {
        list.push({ card_id: cardId, count: Math.min(3, delta) });
    } else if (idx !== -1) {
        const next = list[idx].count + delta;
        if (next <= 0) list.splice(idx, 1);
        else list[idx].count = Math.min(3, next);
    }
    renderCatalog();
    refreshValidation();
}

function renderCurveInto(el, curveObj) {
    const keys = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10+"];
    const maxVal = Math.max(1, ...keys.map((k) => curveObj?.[k] || 0));
    el.innerHTML = keys
        .map((k) => {
            const v = curveObj?.[k] || 0;
            const h = Math.round((v / maxVal) * 100);
            return `<div class="curve-bar-wrap" title="${k} PP: ${v}"><div class="curve-bar" style="height:${v > 0 ? Math.max(12, h) : 2}%"></div><div class="curve-lbl">${k === "10+" ? "10" : k}</div></div>`;
        })
        .join("");
}

async function refreshValidation() {
    document.getElementById("dock-deck-name").textContent = state.activeDeck.name || "Untitled Deck";
    document.getElementById("dock-class").value = state.activeDeck.leader_class;
    document.getElementById("dock-format").value = state.activeDeck.format;
    document.getElementById("deck-name-input").value = state.activeDeck.name;
    document.getElementById("deck-archetype-input").value = state.activeDeck.archetype || "";
    document.getElementById("deck-class-input").value = state.activeDeck.leader_class;
    document.getElementById("deck-format-input").value = state.activeDeck.format;
    document.getElementById("deck-otk-notes").value = state.activeDeck.otk_line || state.activeDeck.notes || "";

    const val = await api("/api/decks/validate", {
        method: "POST",
        body: JSON.stringify({
            leader_class: state.activeDeck.leader_class,
            format: state.activeDeck.format,
            cards: state.activeDeck.cards,
        }),
    });
    state.activeValidation = val;

    document.getElementById("dock-total").textContent = `${val.total_cards}/40`;
    document.getElementById("dock-vials").textContent = `${val.missing_vials.toLocaleString()} vials`;
    const badge = document.getElementById("dock-valid-badge");
    badge.textContent = val.valid ? "Valid" : "Invalid";
    badge.className = `badge ${val.valid ? "ok" : "err"}`;

    renderCurveInto(document.getElementById("dock-curve"), val.curve);
    renderCurveInto(document.getElementById("builder-curve"), val.curve);

    const dockList = document.getElementById("dock-list");
    if (!val.entries.length) {
        dockList.innerHTML = `<div class="muted" style="font-size:12px;padding:12px 4px;">Add cards from the catalog or load an AI blueprint.</div>`;
    } else {
        dockList.innerHTML = val.entries
            .map(
                (e) => `
          <div class="dock-row ${e.missing > 0 ? "missing" : ""}">
            <span class="dock-cost">${e.card.cost}</span>
            <span class="dock-row-name" title="${esc(e.card.name)} (${e.owned} owned)">${esc(e.card.name)}</span>
            <div class="dock-qty-controls">
              <button class="btn btn-xs" data-deck-dec="${esc(e.card_id)}">-</button>
              <span class="mono">${e.count}</span>
              <button class="btn btn-xs" data-deck-inc="${esc(e.card_id)}">+</button>
            </div>
          </div>
        `
            )
            .join("");
    }

    const vBox = document.getElementById("validation-banner");
    vBox.className = `validation-box ${val.valid ? "" : "invalid"}`;
    if (val.valid) {
        vBox.innerHTML = `<strong>Legal ${esc(val.format.toUpperCase())} deck (40/40)</strong> &middot; Missing crafts: ${val.missing_cards} cards (${val.missing_vials.toLocaleString()} vials).`;
    } else {
        vBox.innerHTML = `<strong>Validation Issues:</strong><ul>${val.errors.map((err) => `<li>${esc(err)}</li>`).join("")}</ul>`;
    }

    const statsEl = document.getElementById("builder-stats");
    const typeBadges = Object.entries(val.type_counts)
        .map(([t, n]) => `<span class="badge">${esc(t)}: ${n}</span>`)
        .join("");
    statsEl.innerHTML = `${typeBadges}<span class="badge">Total Craft: ${val.total_craft_vials.toLocaleString()}</span><span class="badge">Missing: ${val.missing_vials.toLocaleString()}</span>`;

    const table = document.getElementById("builder-cards-table");
    table.innerHTML = val.entries
        .map(
            (e) => `
        <div class="dock-row ${e.missing > 0 ? "missing" : ""}">
          <span class="dock-cost">${e.card.cost}</span>
          <span class="dock-row-name">${esc(e.card.name)} <span class="muted">(${esc(e.card.rarity)} &middot; own ${e.owned})</span></span>
          <div class="dock-qty-controls">
            <button class="btn btn-xs" data-deck-dec="${esc(e.card_id)}">-</button>
            <span class="mono">${e.count}</span>
            <button class="btn btn-xs" data-deck-inc="${esc(e.card_id)}">+</button>
          </div>
        </div>
      `
        )
        .join("");
}

async function saveActiveDeck() {
    state.activeDeck.name = document.getElementById("deck-name-input").value.trim() || state.activeDeck.name || "Untitled Deck";
    state.activeDeck.archetype = document.getElementById("deck-archetype-input").value.trim();
    state.activeDeck.leader_class = document.getElementById("deck-class-input").value;
    state.activeDeck.format = document.getElementById("deck-format-input").value;
    state.activeDeck.otk_line = document.getElementById("deck-otk-notes").value;

    const payload = {
        name: state.activeDeck.name,
        leader_class: state.activeDeck.leader_class,
        format: state.activeDeck.format,
        archetype: state.activeDeck.archetype,
        notes: state.activeDeck.notes || "",
        otk_line: state.activeDeck.otk_line,
        cards: state.activeDeck.cards,
    };

    let saved;
    if (state.activeDeck.id) {
        saved = await api(`/api/decks/${state.activeDeck.id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
        saved = await api("/api/decks", { method: "POST", body: JSON.stringify(payload) });
    }
    state.activeDeck.id = saved.id;
    toast(`Saved deck: ${saved.name}`, "success");
    await loadDecks();
    await loadHealth();
}

async function loadDecks() {
    const res = await api("/api/decks");
    state.savedDecks = res.items;
    const list = document.getElementById("saved-decks-list");
    if (!res.items.length) {
        list.innerHTML = `<div class="muted" style="font-size:12px;">No saved decks yet.</div>`;
        return;
    }
    list.innerHTML = res.items
        .map(
            (d) => `
        <div class="saved-deck-item ${state.activeDeck.id === d.id ? "active" : ""}" data-load-deck="${d.id}">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${esc(d.name)}</strong>
            <span class="badge ${d.valid ? "ok" : "err"}">${d.total_cards}/40</span>
          </div>
          <div class="muted" style="font-size:11px;margin-top:4px;">
            ${esc(d.leader_class)} &middot; ${esc(d.format)} &middot; ${d.missing_vials.toLocaleString()} vials missing
          </div>
        </div>
      `
        )
        .join("");
}

function renderOtkGroups() {
    const container = document.getElementById("otk-groups-container");
    container.innerHTML = state.otkGroups
        .map(
            (g, i) => `
        <div class="otk-group-row">
          <input id="otk-label-${i}" name="otk_label_${i}" class="input" data-otk-label="${i}" value="${esc(g.label)}" placeholder="Piece name" />
          <input id="otk-copies-${i}" name="otk_copies_${i}" class="input mono" type="number" min="1" max="40" data-otk-copies="${i}" value="${g.copies}" title="Copies in deck" />
          <input id="otk-need-${i}" name="otk_need_${i}" class="input mono" type="number" min="1" max="10" data-otk-need="${i}" value="${g.min_needed}" title="Copies needed" />
          <button class="btn btn-xs btn-danger" data-otk-rm="${i}">&times;</button>
        </div>
      `
        )
        .join("");
}

async function runOtkProbability() {
    const res = await api("/api/otk/probability", {
        method: "POST",
        body: JSON.stringify({
            deck_size: Number(document.getElementById("otk-deck-size").value || 40),
            max_turn: Number(document.getElementById("otk-max-turn").value || 10),
            extra_draws_per_turn: Number(document.getElementById("otk-extra-per-turn").value || 0),
            flat_extra_draws: Number(document.getElementById("otk-flat-extra").value || 0),
            mulligan_enabled: document.getElementById("otk-mulligan").checked,
            groups: state.otkGroups,
        }),
    });
    document.getElementById("otk-method-badge").textContent =
        res.method === "exact_hypergeometric" ? "Exact Hypergeometric" : "SV:WB Mulligan MC";
    document.getElementById("otk-results").innerHTML = res.curve
        .map(
            (p) => `
        <div class="prob-row">
          <span>T${p.turn}</span>
          <div class="prob-track"><div class="prob-fill" style="width:${Math.min(100, p.probability)}%"></div></div>
          <span>${p.probability.toFixed(1)}%</span>
        </div>
      `
        )
        .join("");
}

async function openCardModal(cardId) {
    const res = await api(`/api/cards/${encodeURIComponent(cardId)}`);
    const c = res.card;
    const img = c.image_url
        ? `<img src="${esc(c.image_url)}" alt="${esc(c.name)}" />`
        : `<div class="card-art-fallback" style="height:260px;"><strong>${esc(c.name)}</strong></div>`;
    const evoBlock = c.evo_skill_text
        ? `<div><strong>Evolve / Super-Evolve Text</strong><p class="muted" style="white-space:pre-line">${esc(c.evo_skill_text)}</p></div>`
        : "";
    const relBlock = res.related.length
        ? `<div><strong>Related Tokens, Crests &amp; Faiths</strong><div style="display:flex;flex-direction:column;gap:8px;margin-top:8px;">${res.related
            .map((r) => {
                const stats = r.card_type === "Follower" ? ` &middot; ${r.atk ?? 0}/${r.life ?? 0}` : "";
                return `<div class="validation-box" style="margin:0;background:rgba(255,255,255,0.04);border-color:var(--border);"><strong>${esc(r.name)}</strong> <span class="muted">(${esc(r.card_type)} &middot; ${r.cost} PP${stats})</span><div style="white-space:pre-line;margin-top:4px;font-size:12px;">${esc(r.skill_text || "No ability text.")}</div></div>`;
            })
            .join("")}</div></div>`
        : "";

    document.getElementById("modal-body").innerHTML = `
    <div class="modal-grid">
      <div>${img}</div>
      <div style="display:flex;flex-direction:column;gap:10px;">
        <div>
          <h2 style="margin:0;font-family:'Space Grotesk',sans-serif;">${esc(c.name)}</h2>
          <div class="muted" style="font-size:12px;margin-top:4px;">
            ${esc(c.card_class)} &middot; ${esc(c.card_type)} &middot; ${esc(c.rarity)} &middot; ${esc(c.card_set_name)} &middot; ID ${esc(c.card_id)}
          </div>
        </div>
        <div class="chip-group">
          <span class="badge">PP: ${c.cost}</span>
          ${c.card_type === "Follower" ? `<span class="badge">ATK: ${c.atk ?? 0}</span><span class="badge">DEF: ${c.life ?? 0}</span>` : ""}
          <span class="badge ${c.is_rotation ? "ok" : ""}">${c.is_rotation ? "Rotation Legal" : "Unlimited Only"}</span>
          <span class="badge">Owned: ${c.owned}</span>
        </div>
        ${c.traits.length ? `<div class="muted" style="font-size:12px;">Traits: ${esc(c.traits.join(", "))}</div>` : ""}
        <div>
          <strong>Ability Text</strong>
          <p style="white-space:pre-line;margin:6px 0 0;">${esc(c.skill_text || "None")}</p>
        </div>
        ${evoBlock}
        ${relBlock}
      </div>
    </div>
  `;
    document.getElementById("card-modal").hidden = false;
}

async function runSync() {
    const log = document.getElementById("sync-log");
    const badge = document.getElementById("sync-status-badge");
    badge.textContent = "Syncing...";
    toast("Syncing official SV:WB card database...");
    try {
        const res = await api("/api/cards/sync", { method: "POST", body: JSON.stringify({ include_tokens: true, max_pages: 150 }) });
        badge.textContent = "Synced";
        badge.className = "badge ok";
        log.textContent = JSON.stringify(res, null, 2);
        toast(`Synced ${res.saved_total} cards (${res.playable} playable).`, "success");
        await loadHealth();
        await loadMeta();
        await loadCards(1);
        await refreshValidation();
    } catch (err) {
        badge.textContent = "Error";
        badge.className = "badge err";
        log.textContent = err.message;
        toast(err.message, "error");
    }
}

function hideBootOverlay() {
    const overlay = document.getElementById("boot-overlay");
    overlay.setAttribute("aria-busy", "false");
    overlay.classList.add("fade-out");
    document.body.classList.remove("is-syncing");
    setTimeout(() => {
        overlay.hidden = true;
        overlay.classList.remove("fade-out");
    }, 260);
}

async function loadWorkspaceData() {
    await loadHealth();
    await loadMeta();
    await loadCards(1);
    await refreshValidation();
    await loadSettings();
}

async function runInitialBlockingSync() {
    const overlay = document.getElementById("boot-overlay");
    const statusEl = document.getElementById("boot-status");
    const subEl = document.getElementById("boot-sub");
    const timerEl = document.getElementById("boot-timer");
    const spinnerWrap = document.getElementById("boot-spinner-wrap");
    const progressEl = document.getElementById("boot-progress");
    const errorActions = document.getElementById("boot-error-actions");
    const syncLog = document.getElementById("sync-log");
    const syncBadge = document.getElementById("sync-status-badge");

    document.body.classList.add("is-syncing");
    overlay.hidden = false;
    overlay.classList.remove("fade-out");
    overlay.setAttribute("aria-busy", "true");
    spinnerWrap.hidden = false;
    progressEl.hidden = false;
    errorActions.hidden = true;
    statusEl.textContent = "Syncing latest official card data...";
    subEl.textContent = "Fetching cards, Rotation flags, tokens, Crests, Faiths, and banners from shadowverse-wb.com";
    timerEl.textContent = "Elapsed: 0s";

    const startedAt = Date.now();
    const intervalId = setInterval(() => {
        const secs = Math.floor((Date.now() - startedAt) / 1000);
        timerEl.textContent = `Elapsed: ${secs}s`;
    }, 1000);

    try {
        const res = await api("/api/cards/sync", {
            method: "POST",
            body: JSON.stringify({ include_tokens: true, max_pages: 150 }),
        });
        syncBadge.textContent = "Synced";
        syncBadge.className = "badge ok";
        syncLog.textContent = JSON.stringify(res, null, 2);
        statusEl.textContent = "Loading workspace...";
        subEl.textContent = `Synced ${res.saved_total} entries (${res.playable} playable, ${res.crests_and_faiths} Crests/Faiths).`;
        await loadWorkspaceData();
        hideBootOverlay();
    } catch (err) {
        syncBadge.textContent = "Error";
        syncBadge.className = "badge err";
        syncLog.textContent = err.message;
        spinnerWrap.hidden = true;
        progressEl.hidden = true;
        statusEl.textContent = "Automatic sync failed";
        subEl.textContent = err.message;
        errorActions.hidden = false;
    } finally {
        clearInterval(intervalId);
    }
}

function renderBlueprintPreview(out, sourceLabel, proposal, validation) {
    const lineHtml = Array.isArray(proposal.otk_line)
        ? `<ol>${proposal.otk_line.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`
        : `<p style="white-space:pre-line">${esc(proposal.otk_line || "")}</p>`;
    const subsHtml =
        Array.isArray(proposal.substitutions) && proposal.substitutions.length
            ? `<div><strong>Substitutions</strong><ul>${proposal.substitutions
                .map((s) => `<li><span class="mono">${esc(s.missing_card_id)}</span> &rarr; <span class="mono">${esc(s.replace_with_card_id)}</span>: ${esc(s.reason)}</li>`)
                .join("")}</ul></div>`
            : "";
    const errorsHtml = validation.valid
        ? `<span class="badge ok">40/40 Validated &middot; ${validation.missing_vials.toLocaleString()} vials missing (${validation.total_craft_vials.toLocaleString()} total)</span>`
        : `<div class="validation-box invalid"><ul>${validation.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>`;

    out.innerHTML = `
    <div>
      <h3 style="margin:0;">${esc(proposal.deck_name)}</h3>
      <div class="muted" style="font-size:12px;">${esc(sourceLabel)}</div>
    </div>
    ${errorsHtml}
    ${proposal.summary ? `<p>${esc(proposal.summary)}</p>` : ""}
    <div><strong>OTK Lethal Line</strong>${lineHtml}</div>
    ${proposal.mulligan_guide ? `<div><strong>Mulligan Guide</strong><p class="muted">${esc(proposal.mulligan_guide)}</p></div>` : ""}
    ${subsHtml}
    <div><strong>Decklist (${validation.total_cards})</strong>
      <pre class="code-box mono">${esc(validation.entries.map((e) => `${e.count}x ${e.card.name} [${e.card.cost} PP] (own ${e.owned})`).join("\n"))}</pre>
    </div>
  `;
}

async function importExternalAiJson() {
    const out = document.getElementById("ai-output");
    const loadBtn = document.getElementById("btn-load-ai-deck");
    const raw = document.getElementById("ai-import-json").value.trim();
    const leaderClass = document.getElementById("ai-class").value;
    const fmt = document.getElementById("ai-format").value;
    if (!raw) {
        toast("Paste the chatbot JSON response first.", "error");
        return;
    }

    out.classList.remove("empty-state");
    try {
        const res = await api("/api/decks/import-text", {
            method: "POST",
            body: JSON.stringify({ text: raw, leader_class: leaderClass, format: fmt }),
        });
        const proposal = {
            deck_name: res.deck_name || `${leaderClass} Imported Deck`,
            archetype: res.archetype || "",
            summary: res.summary || "",
            mulligan_guide: res.mulligan_guide || "",
            notes: res.notes || "",
            otk_line: res.otk_line || [],
            substitutions: res.substitutions || [],
            cards: res.cards || [],
            leader_class: leaderClass,
            format: fmt,
        };
        state.lastAiProposal = proposal;
        loadBtn.disabled = false;
        renderBlueprintPreview(out, "External AI JSON Import", proposal, res.validation);
        if (res.validation.valid) toast("JSON validated! Click Load into Builder.", "success");
        else toast("JSON loaded with validation errors.", "error");
    } catch (err) {
        out.innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
        toast(err.message, "error");
    }
}

async function runAiArchitect(forcePromptOnly = false) {
    const out = document.getElementById("ai-output");
    const loadBtn = document.getElementById("btn-load-ai-deck");
    const payload = {
        goal: document.getElementById("ai-goal").value.trim(),
        leader_class: document.getElementById("ai-class").value,
        format: document.getElementById("ai-format").value,
        archetype: document.getElementById("ai-archetype").value.trim(),
        prioritize_owned: document.getElementById("ai-prioritize-owned").checked,
        provider: forcePromptOnly ? "prompt" : document.getElementById("ai-provider").value,
        model: document.getElementById("ai-model").value.trim() || null,
    };

    out.classList.remove("empty-state");
    out.innerHTML = `<div class="muted">Running architect...</div>`;
    try {
        if (forcePromptOnly) {
            const res = await api("/api/ai/prompt-pack", { method: "POST", body: JSON.stringify(payload) });
            await navigator.clipboard.writeText(res.prompt_pack.combined).catch(() => { });
            out.innerHTML = `
        <div class="badge ok">Prompt Pack ready (${res.pool_size} legal cards + ${res.related_size} related tokens/crests)</div>
        <pre class="code-box mono">${esc(res.prompt_pack.combined)}</pre>
      `;
            loadBtn.disabled = true;
            toast("Prompt pack generated.", "success");
            return;
        }

        const res = await api("/api/ai/generate", { method: "POST", body: JSON.stringify(payload) });
        if (res.mode === "prompt") {
            await navigator.clipboard.writeText(res.prompt_pack.combined).catch(() => { });
            out.innerHTML = `
        <div class="badge ok">Prompt Pack Mode</div>
        <pre class="code-box mono">${esc(res.prompt_pack.combined)}</pre>
      `;
            loadBtn.disabled = true;
            return;
        }

        state.lastAiProposal = { ...res.proposal, leader_class: payload.leader_class, format: payload.format };
        loadBtn.disabled = false;
        renderBlueprintPreview(out, `${res.provider} / ${res.model}`, res.proposal, res.validation);
        toast("AI blueprint generated and validated.", "success");
    } catch (err) {
        out.innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
        toast(err.message, "error");
    }
}

async function loadSettings() {
    const s = await api("/api/settings");
    document.getElementById("cfg-provider").value = s.ai_provider;
    document.getElementById("cfg-model").value = s.ai_model;
    document.getElementById("cfg-base-url").value = s.ai_base_url;
    document.getElementById("cfg-rotation-override").value = s.rotation_set_ids_override;
    document.getElementById("ai-provider").value = s.ai_provider;
    document.getElementById("ai-model").value = s.ai_model;

    const keys = s.keys_configured;
    document.getElementById("env-keys-status").innerHTML = [
        `<span class="badge ${keys.gemini ? "ok" : ""}">GEMINI_API_KEY: ${keys.gemini ? "Set" : "Missing"}</span>`,
        `<span class="badge ${keys.openai ? "ok" : ""}">OPENAI_API_KEY: ${keys.openai ? "Set" : "Missing"}</span>`,
        `<span class="badge ${keys.anthropic ? "ok" : ""}">ANTHROPIC_API_KEY: ${keys.anthropic ? "Set" : "Missing"}</span>`,
        `<span class="badge">Ollama: ${esc(s.ollama_base_url)}</span>`,
    ].join("");
}

function bindEvents() {
    document.getElementById("btn-boot-retry").addEventListener("click", () => {
        runInitialBlockingSync();
    });

    document.getElementById("btn-boot-continue").addEventListener("click", async () => {
        try {
            await loadWorkspaceData();
            hideBootOverlay();
            toast("Loaded cached local database.", "info");
        } catch (err) {
            toast(`Failed to load cached data: ${err.message}`, "error");
        }
    });

    document.getElementById("nav-tabs").addEventListener("click", (e) => {
        const btn = e.target.closest(".nav-tab");
        if (btn) switchTab(btn.dataset.tab);
    });

    document.addEventListener("keydown", (e) => {
        if (document.body.classList.contains("is-syncing")) return;
        if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
            e.preventDefault();
            document.getElementById("filter-q").focus();
        }
        if (e.key === "Escape") document.getElementById("card-modal").hidden = true;
    });

    let searchTimer = null;
    document.getElementById("filter-q").addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => loadCards(1), 220);
    });

    for (const id of ["filter-format", "filter-set", "filter-type", "filter-rarity", "filter-owned", "filter-tokens"]) {
        document.getElementById(id).addEventListener("change", () => loadCards(1));
    }

    document.getElementById("class-chips").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-cls]");
        if (!btn) return;
        const cls = btn.dataset.cls;
        if (state.selectedClasses.has(cls)) state.selectedClasses.delete(cls);
        else state.selectedClasses.add(cls);
        renderClassChips();
        loadCards(1);
    });

    document.getElementById("cost-chips").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-cost]");
        if (!btn) return;
        const cost = Number(btn.dataset.cost);
        state.selectedCost = state.selectedCost === cost ? null : cost;
        renderCostChips();
        loadCards(1);
    });

    document.getElementById("keyword-chips").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-kw]");
        if (!btn) return;
        const kw = btn.dataset.kw;
        state.selectedKeyword = state.selectedKeyword === kw ? "" : kw;
        renderKeywordChips();
        loadCards(1);
    });

    document.getElementById("btn-prev-page").addEventListener("click", () => loadCards(Math.max(1, state.page - 1)));
    document.getElementById("btn-next-page").addEventListener("click", () => loadCards(state.page + 1));

    document.getElementById("catalog-grid").addEventListener("click", (e) => {
        const ownBtn = e.target.closest("[data-own-id]");
        if (ownBtn) {
            setOwned(ownBtn.dataset.ownId, Number(ownBtn.dataset.ownVal)).catch((err) => toast(err.message, "error"));
            return;
        }
        const addBtn = e.target.closest("[data-add-id]");
        if (addBtn) {
            adjustDeckCard(addBtn.dataset.addId, 1);
            return;
        }
        const detailEl = e.target.closest("[data-detail-id]");
        if (detailEl) {
            openCardModal(detailEl.dataset.detailId).catch((err) => toast(err.message, "error"));
        }
    });

    document.addEventListener("click", (e) => {
        const dec = e.target.closest("[data-deck-dec]");
        if (dec) adjustDeckCard(dec.dataset.deckDec, -1);
        const inc = e.target.closest("[data-deck-inc]");
        if (inc) adjustDeckCard(inc.dataset.deckInc, 1);
        const loadDeckBtn = e.target.closest("[data-load-deck]");
        if (loadDeckBtn) {
            api(`/api/decks/${loadDeckBtn.dataset.loadDeck}`)
                .then((d) => {
                    state.activeDeck = {
                        id: d.id,
                        name: d.name,
                        leader_class: d.leader_class,
                        format: d.format,
                        archetype: d.archetype,
                        notes: d.notes,
                        otk_line: d.otk_line,
                        cards: d.cards,
                    };
                    renderCatalog();
                    refreshValidation();
                    loadDecks();
                })
                .catch((err) => toast(err.message, "error"));
        }
    });

    document.getElementById("dock-class").addEventListener("change", (e) => {
        state.activeDeck.leader_class = e.target.value;
        refreshValidation();
    });
    document.getElementById("dock-format").addEventListener("change", (e) => {
        state.activeDeck.format = e.target.value;
        refreshValidation();
    });
    document.getElementById("deck-class-input").addEventListener("change", (e) => {
        state.activeDeck.leader_class = e.target.value;
        refreshValidation();
    });
    document.getElementById("deck-format-input").addEventListener("change", (e) => {
        state.activeDeck.format = e.target.value;
        refreshValidation();
    });

    document.getElementById("btn-dock-clear").addEventListener("click", () => {
        state.activeDeck.cards = [];
        renderCatalog();
        refreshValidation();
    });
    document.getElementById("btn-dock-save").addEventListener("click", () => saveActiveDeck().catch((e) => toast(e.message, "error")));
    document.getElementById("btn-builder-save").addEventListener("click", () => saveActiveDeck().catch((e) => toast(e.message, "error")));

    document.getElementById("btn-new-deck").addEventListener("click", () => {
        state.activeDeck = {
            id: null,
            name: "New Runecraft Deck",
            leader_class: "Runecraft",
            format: "rotation",
            archetype: "OTK Combo",
            notes: "",
            otk_line: "",
            cards: [],
        };
        renderCatalog();
        refreshValidation();
    });

    document.getElementById("btn-builder-delete").addEventListener("click", async () => {
        if (!state.activeDeck.id) return;
        await api(`/api/decks/${state.activeDeck.id}`, { method: "DELETE" });
        toast("Deck deleted.", "success");
        state.activeDeck.id = null;
        state.activeDeck.cards = [];
        await loadDecks();
        await refreshValidation();
    });

    document.getElementById("btn-import-text").addEventListener("click", async () => {
        try {
            const res = await api("/api/decks/import-text", {
                method: "POST",
                body: JSON.stringify({
                    text: document.getElementById("deck-import-text").value,
                    leader_class: state.activeDeck.leader_class,
                    format: state.activeDeck.format,
                }),
            });
            if (res.mode === "json") {
                state.activeDeck = {
                    id: null,
                    name: res.deck_name || state.activeDeck.name,
                    leader_class: state.activeDeck.leader_class,
                    format: state.activeDeck.format,
                    archetype: res.archetype || "",
                    notes: res.notes || "",
                    otk_line: Array.isArray(res.otk_line) ? res.otk_line.join("\n\n") : String(res.otk_line || ""),
                    cards: res.cards || [],
                };
            } else {
                state.activeDeck.cards = res.cards;
            }
            renderCatalog();
            await refreshValidation();
            if (res.unresolved?.length) toast(`Imported with unresolved: ${res.unresolved.join(", ")}`, "error");
            else if (res.validation?.valid) toast("Deck imported and validated.", "success");
            else toast("Imported with validation issues.", "error");
        } catch (err) {
            toast(err.message, "error");
        }
    });

    document.getElementById("btn-export-text").addEventListener("click", async () => {
        const lines = (state.activeValidation?.entries || []).map(
            (e) => `${e.count}x ${e.card.name} [${e.card.cost} PP | ${e.card.card_set_name}]`
        );
        await navigator.clipboard.writeText(lines.join("\n")).catch(() => { });
        document.getElementById("deck-import-text").value = lines.join("\n");
        toast("Active deck copied to clipboard and text box.", "success");
    });

    document.getElementById("otk-groups-container").addEventListener("input", (e) => {
        if (e.target.dataset.otkLabel !== undefined) state.otkGroups[Number(e.target.dataset.otkLabel)].label = e.target.value;
        if (e.target.dataset.otkCopies !== undefined) state.otkGroups[Number(e.target.dataset.otkCopies)].copies = Number(e.target.value || 0);
        if (e.target.dataset.otkNeed !== undefined) state.otkGroups[Number(e.target.dataset.otkNeed)].min_needed = Number(e.target.value || 1);
    });

    document.getElementById("otk-groups-container").addEventListener("click", (e) => {
        const rm = e.target.closest("[data-otk-rm]");
        if (rm) {
            state.otkGroups.splice(Number(rm.dataset.otkRm), 1);
            renderOtkGroups();
        }
    });

    document.getElementById("btn-add-otk-group").addEventListener("click", () => {
        if (state.otkGroups.length >= 6) return;
        state.otkGroups.push({ label: `Piece ${state.otkGroups.length + 1}`, copies: 3, min_needed: 1 });
        renderOtkGroups();
    });

    document.getElementById("btn-run-otk").addEventListener("click", () => runOtkProbability().catch((e) => toast(e.message, "error")));

    document.querySelectorAll(".preset-chips .chip").forEach((chip) => {
        chip.addEventListener("click", () => {
            document.getElementById("ai-goal").value = chip.dataset.preset;
        });
    });

    document.getElementById("btn-ai-generate").addEventListener("click", () => runAiArchitect(false));
    document.getElementById("btn-ai-prompt-pack").addEventListener("click", () => runAiArchitect(true));
    document.getElementById("btn-ai-import-json").addEventListener("click", () => importExternalAiJson());

    document.getElementById("btn-load-ai-deck").addEventListener("click", async () => {
        if (!state.lastAiProposal) return;
        const p = state.lastAiProposal;
        state.activeDeck = {
            id: null,
            name: p.deck_name,
            leader_class: p.leader_class,
            format: p.format,
            archetype: p.archetype || "",
            notes: p.notes || p.summary || "",
            otk_line: Array.isArray(p.otk_line) ? p.otk_line.join("\n\n") : String(p.otk_line || ""),
            cards: p.cards || [],
        };
        switchTab("builder");
        toast("AI deck loaded into builder.", "success");
    });

    document.getElementById("btn-quick-sync").addEventListener("click", runSync);
    document.getElementById("btn-sync-full").addEventListener("click", runSync);

    document.getElementById("btn-view-diagnostics").addEventListener("click", async () => {
        const diag = await api("/api/cards/diagnostics");
        document.getElementById("sync-log").textContent = JSON.stringify(diag, null, 2);
    });

    document.getElementById("btn-import-cards-json").addEventListener("click", async () => {
        try {
            const raw = JSON.parse(document.getElementById("import-cards-json").value);
            const res = await api("/api/cards/import", { method: "POST", body: JSON.stringify(raw) });
            document.getElementById("sync-log").textContent = JSON.stringify(res, null, 2);
            toast(`Imported ${res.saved_total} cards.`, "success");
            await loadHealth();
            await loadMeta();
            await loadCards(1);
        } catch (err) {
            toast(err.message, "error");
        }
    });

    document.getElementById("btn-export-collection").addEventListener("click", async () => {
        const data = await api("/api/collection/export");
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "svwb-collection-backup.json";
        a.click();
        URL.revokeObjectURL(a.href);
    });

    document.getElementById("file-import-collection").addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        try {
            const json = JSON.parse(await file.text());
            const res = await api("/api/collection/import", { method: "POST", body: JSON.stringify(json) });
            toast(`Restored ${res.updated} collection entries.`, "success");
            await loadHealth();
            await loadCards(state.page);
        } catch (err) {
            toast(err.message, "error");
        }
    });

    document.getElementById("btn-save-settings").addEventListener("click", async () => {
        try {
            await api("/api/settings", {
                method: "PUT",
                body: JSON.stringify({
                    ai_provider: document.getElementById("cfg-provider").value,
                    ai_model: document.getElementById("cfg-model").value,
                    ai_base_url: document.getElementById("cfg-base-url").value,
                    rotation_set_ids_override: document.getElementById("cfg-rotation-override").value,
                }),
            });
            await loadSettings();
            await loadHealth();
            await loadMeta();
            await loadCards(1);
            toast("Settings saved and Rotation recalculated.", "success");
        } catch (err) {
            toast(err.message, "error");
        }
    });

    document.getElementById("modal-close").addEventListener("click", () => {
        document.getElementById("card-modal").hidden = true;
    });
    document.getElementById("card-modal").addEventListener("click", (e) => {
        if (e.target.id === "card-modal") e.target.hidden = true;
    });
}

async function init() {
    bindEvents();
    renderOtkGroups();
    await runInitialBlockingSync();
}

init().catch((err) => toast(`Init error: ${err.message}`, "error"));