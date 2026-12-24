const state = {
    meta: null,
    health: null,
    pickerCards: [],
    pickerTotal: 0,
    pickerPage: 1,
    pickerLimit: 24,
    pickerCost: null,
    activeDeck: {
        id: null,
        name: "Runecraft Rotation OTK",
        leader_class: "Runecraft",
        archetype: "OTK Combo",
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
    lastPromptText: "",
};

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
    if (tab === "studio") {
        refreshValidation();
        loadDecks();
        loadPickerCards(1);
    }
    if (tab === "settings") {
        loadSettings();
        loadHealth();
    }
}

function switchUtility(mode) {
    document.querySelectorAll(".utility-tab").forEach((b) => {
        b.classList.toggle("active", b.dataset.utility === mode);
    });
    document.querySelectorAll(".utility-pane").forEach((p) => {
        p.classList.toggle("active", p.id === `utility-${mode}`);
    });
}

async function loadHealth() {
    const h = await api("/api/health");
    state.health = h;
    document.getElementById("stat-rotation").textContent = `${h.cards_rotation} Rotation cards`;
    document.getElementById("ai-active-badge").textContent = `${h.ai_provider} · ${h.ai_model || "auto"}`;

    const setHtml = (h.rotation_sets || [])
        .map((s) => `<span class="set-pill">${esc(s.name)}</span>`)
        .join("");
    document.getElementById("ai-rotation-sets").innerHTML = setHtml || `<span class="muted">No sets loaded</span>`;
    document.getElementById("settings-rotation-sets").innerHTML = setHtml || `<span class="muted">No sets loaded</span>`;
    document.getElementById("settings-rotation-summary").innerHTML = [
        `<span class="badge ok">${h.cards_rotation} Playable Rotation Cards</span>`,
        `<span class="badge">${h.cards_tokens} Referenced Tokens / Crests / Faiths</span>`,
        `<span class="badge">${h.decks_count} Saved Decks</span>`,
    ].join("");
}

async function loadMeta() {
    state.meta = await api("/api/meta");

    const pickerSet = document.getElementById("picker-set");
    pickerSet.innerHTML = `<option value="">All Rotation Sets</option>`;
    for (const s of state.meta.sets) {
        pickerSet.insertAdjacentHTML("beforeend", `<option value="${s.set_id}">${esc(s.name)}</option>`);
    }

    const pickerKw = document.getElementById("picker-keyword");
    pickerKw.innerHTML = `<option value="">All Keywords</option>`;
    for (const kw of state.meta.keywords) {
        pickerKw.insertAdjacentHTML("beforeend", `<option value="${esc(kw)}">${esc(kw)}</option>`);
    }

    for (const id of ["ai-class", "deck-class-input"]) {
        const sel = document.getElementById(id);
        sel.innerHTML = state.meta.classes.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
        sel.value = state.activeDeck.leader_class;
    }

    renderPickerCostChips();
}

function renderPickerCostChips() {
    const box = document.getElementById("picker-cost-chips");
    const costs = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
    box.innerHTML = costs
        .map((cost) => {
            const label = cost === 10 ? "10+" : String(cost);
            const active = state.pickerCost === cost ? "active" : "";
            return `<button class="chip cost-chip ${active}" data-picker-cost="${cost}">${label}</button>`;
        })
        .join("");
}

function getDeckCount(cardId) {
    const found = state.activeDeck.cards.find((c) => c.card_id === cardId);
    return found ? found.count : 0;
}

async function loadPickerCards(page = 1) {
    state.pickerPage = page;
    const params = new URLSearchParams();
    const q = document.getElementById("picker-q").value.trim();
    if (q) params.set("q", q);

    const scope = document.getElementById("picker-scope").value;
    const cls = state.activeDeck.leader_class;
    if (scope === "class") params.set("classes", cls);
    else if (scope === "neutral") params.set("classes", "Neutral");
    else params.set("classes", `${cls},Neutral`);

    const setId = document.getElementById("picker-set").value;
    if (setId) params.set("set_id", setId);

    const ctype = document.getElementById("picker-type").value;
    if (ctype) params.set("card_type", ctype);

    const kw = document.getElementById("picker-keyword").value;
    if (kw) params.set("keyword", kw);

    if (state.pickerCost !== null) {
        params.set("cost_min", String(state.pickerCost));
        if (state.pickerCost < 10) params.set("cost_max", String(state.pickerCost));
    }

    params.set("page", String(state.pickerPage));
    params.set("limit", String(state.pickerLimit));

    const res = await api(`/api/cards?${params.toString()}`);
    state.pickerCards = res.items;
    state.pickerTotal = res.total;
    renderPickerCards();
}

function renderPickerCards() {
    const grid = document.getElementById("picker-grid");
    const maxPage = Math.max(1, Math.ceil(state.pickerTotal / state.pickerLimit));
    document.getElementById("picker-count").textContent = `${state.pickerTotal} Rotation cards`;
    document.getElementById("picker-page-indicator").textContent = `${state.pickerPage} / ${maxPage}`;
    document.getElementById("btn-picker-prev").disabled = state.pickerPage <= 1;
    document.getElementById("btn-picker-next").disabled = state.pickerPage >= maxPage;

    if (!state.pickerCards.length) {
        grid.innerHTML = `<div class="muted" style="font-size:12px;padding:12px 4px;">No Rotation cards match the current filters.</div>`;
        return;
    }

    grid.innerHTML = state.pickerCards
        .map((c) => {
            const inDeck = getDeckCount(c.card_id);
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
            <div class="picker-sub">${esc(c.card_type)}${stats} &middot; ${esc(c.rarity)} &middot; ${esc(c.card_set_name)}</div>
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
    renderPickerCards();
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
    document.getElementById("deck-name-input").value = state.activeDeck.name;
    document.getElementById("deck-archetype-input").value = state.activeDeck.archetype || "";
    document.getElementById("deck-class-input").value = state.activeDeck.leader_class;
    document.getElementById("deck-otk-notes").value = state.activeDeck.otk_line || state.activeDeck.notes || "";

    const cleanCards = state.activeDeck.cards
        .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
        .filter((c) => c.card_id && c.count > 0);

    const val = await api("/api/decks/validate", {
        method: "POST",
        body: JSON.stringify({
            leader_class: state.activeDeck.leader_class,
            cards: cleanCards,
        }),
    });
    state.activeValidation = val;

    renderCurveInto(document.getElementById("builder-curve"), val.curve);

    const vBox = document.getElementById("validation-banner");
    vBox.className = `validation-box ${val.valid ? "" : "invalid"}`;
    if (val.valid) {
        const warnHtml = val.warnings?.length
            ? `<div class="muted" style="margin-top:4px;">${val.warnings.map((w) => esc(w)).join(" · ")}</div>`
            : "";
        vBox.innerHTML = `<strong>Legal Rotation Deck (${val.total_cards}/40)</strong>${warnHtml}`;
    } else {
        vBox.innerHTML = `<strong>Validation Issues (${val.total_cards}/40):</strong><ul>${val.errors.map((err) => `<li>${esc(err)}</li>`).join("")}</ul>`;
    }

    const statsEl = document.getElementById("builder-stats");
    const typeBadges = Object.entries(val.type_counts)
        .map(([t, n]) => `<span class="badge">${esc(t)}: ${n}</span>`)
        .join("");
    const rarityBadges = Object.entries(val.rarity_counts)
        .map(([r, n]) => `<span class="badge">${esc(r)}: ${n}</span>`)
        .join("");
    statsEl.innerHTML = `${typeBadges}${rarityBadges}`;

    const table = document.getElementById("builder-cards-table");
    if (!val.entries.length) {
        table.innerHTML = `<div class="muted" style="font-size:12px;padding:12px 4px;">Generate a deck with AI Architect or add Rotation cards from the right panel.</div>`;
        return;
    }

    table.innerHTML = val.entries
        .map((e) => {
            const thumb = e.card.banner_url || e.card.image_url;
            const thumbHtml = thumb
                ? `<img class="card-thumb" src="${esc(thumb)}" alt="${esc(e.card.name)}" loading="lazy" />`
                : `<div class="card-thumb-fallback"></div>`;
            return `
        <div class="dock-row">
          <span class="dock-cost">${e.card.cost}</span>
          ${thumbHtml}
          <span class="dock-row-name" data-detail-id="${esc(e.card_id)}" title="${esc(e.card.name)}">${esc(e.card.name)} <span class="muted">(${esc(e.card.card_set_name)})</span></span>
          <div class="dock-qty-controls">
            <button class="btn btn-xs" data-deck-dec="${esc(e.card_id)}">-</button>
            <span class="mono">${e.count}</span>
            <button class="btn btn-xs" data-deck-inc="${esc(e.card_id)}">+</button>
          </div>
        </div>
      `;
        })
        .join("");
}

async function saveActiveDeck() {
    state.activeDeck.name = document.getElementById("deck-name-input").value.trim() || state.activeDeck.name || "Untitled Deck";
    state.activeDeck.archetype = document.getElementById("deck-archetype-input").value.trim();
    state.activeDeck.leader_class = document.getElementById("deck-class-input").value;
    state.activeDeck.otk_line = document.getElementById("deck-otk-notes").value;

    const payload = {
        name: state.activeDeck.name,
        leader_class: state.activeDeck.leader_class,
        archetype: state.activeDeck.archetype,
        notes: state.activeDeck.notes || "",
        otk_line: state.activeDeck.otk_line,
        cards: state.activeDeck.cards
            .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
            .filter((c) => c.card_id && c.count > 0),
    };

    let saved;
    if (state.activeDeck.id) {
        saved = await api(`/api/decks/${state.activeDeck.id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
        saved = await api("/api/decks", { method: "POST", body: JSON.stringify(payload) });
    }
    state.activeDeck.id = saved.id;
    toast(`Saved Rotation deck: ${saved.name}`, "success");
    await loadDecks();
    await loadHealth();
}

async function saveAiProposalDirectly() {
    if (!state.lastAiProposal) return;
    const p = state.lastAiProposal;
    const cleanCards = (p.cards || [])
        .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
        .filter((c) => c.card_id && c.count > 0);
    const saved = await api("/api/decks", {
        method: "POST",
        body: JSON.stringify({
            name: p.deck_name || `${p.leader_class} Rotation Deck`,
            leader_class: p.leader_class,
            archetype: p.archetype || "",
            notes: p.notes || p.summary || "",
            otk_line: Array.isArray(p.gameplan) ? p.gameplan.join("\n\n") : String(p.gameplan || ""),
            cards: cleanCards,
        }),
    });
    state.activeDeck = {
        id: saved.id,
        name: saved.name,
        leader_class: saved.leader_class,
        archetype: saved.archetype,
        notes: saved.notes,
        otk_line: saved.otk_line,
        cards: saved.cards,
    };
    toast(`Saved AI deck: ${saved.name}`, "success");
    await loadDecks();
    await loadHealth();
}

async function loadDecks() {
    const res = await api("/api/decks");
    state.savedDecks = res.items;
    const list = document.getElementById("saved-decks-list");
    if (!res.items.length) {
        list.innerHTML = `<div class="muted" style="font-size:12px;">No saved Rotation decks yet.</div>`;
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
            ${esc(d.leader_class)}${d.archetype ? ` &middot; ${esc(d.archetype)}` : ""} &middot; Rotation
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
        : `<div class="card-art-fallback"><strong>${esc(c.name)}</strong></div>`;
    const evoBlock = c.evo_skill_text
        ? `<div><strong>Evolve / Super-Evolve Text</strong><p class="muted" style="white-space:pre-line;margin:6px 0 0;">${esc(c.evo_skill_text)}</p></div>`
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
          <span class="badge ${c.is_rotation ? "ok" : ""}">${c.is_rotation ? "Rotation Legal" : "Reference Token"}</span>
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
    await loadSettings();
    await loadDecks();
    await refreshValidation();
    await loadPickerCards(1);
}

async function runInitialBlockingSync() {
    const overlay = document.getElementById("boot-overlay");
    const statusEl = document.getElementById("boot-status");
    const subEl = document.getElementById("boot-sub");
    const timerEl = document.getElementById("boot-timer");
    const spinnerWrap = document.getElementById("boot-spinner-wrap");
    const progressEl = document.getElementById("boot-progress");
    const errorActions = document.getElementById("boot-error-actions");

    document.body.classList.add("is-syncing");
    overlay.hidden = false;
    overlay.classList.remove("fade-out");
    overlay.setAttribute("aria-busy", "true");
    spinnerWrap.hidden = false;
    progressEl.hidden = false;
    errorActions.hidden = true;
    statusEl.textContent = "Syncing official Rotation card pool...";
    subEl.textContent = "Fetching active Rotation expansions, tokens, Crests, and Faiths from shadowverse-wb.com";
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
        statusEl.textContent = "Preparing Rotation workspace...";
        subEl.textContent = `Synced ${res.playable} Rotation cards and ${res.tokens} referenced tokens, Crests, and Faiths.`;
        await loadWorkspaceData();
        hideBootOverlay();
    } catch (err) {
        spinnerWrap.hidden = true;
        progressEl.hidden = true;
        statusEl.textContent = "Automatic Rotation sync failed";
        subEl.textContent = err.message;
        errorActions.hidden = false;
    } finally {
        clearInterval(intervalId);
    }
}

function renderPromptPackPreview(out, poolSize, relatedSize, combinedText) {
    state.lastPromptText = combinedText;
    out.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <span class="badge ok">Rotation Prompt Pack (${poolSize} legal cards + ${relatedSize} linked tokens/Crests/Faiths)</span>
      <button class="btn btn-primary btn-xs" data-copy-prompt="1">Copy Prompt Pack</button>
    </div>
    <pre class="code-box mono">${esc(combinedText)}</pre>
  `;
}

function renderBlueprintPreview(out, sourceLabel, proposal, validation) {
    const gameplan = proposal.gameplan || proposal.otk_line || [];
    const lineHtml = Array.isArray(gameplan)
        ? `<ol>${gameplan.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`
        : `<p style="white-space:pre-line">${esc(gameplan || "")}</p>`;
    const statusHtml = validation.valid
        ? `<span class="badge ok">40/40 Rotation Legal</span>`
        : `<div class="validation-box invalid"><strong>Validation Issues (${validation.total_cards}/40)</strong><ul>${validation.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>`;

    const deckGridHtml = validation.entries
        .map((e) => {
            const thumb = e.card.banner_url || e.card.image_url;
            const thumbHtml = thumb
                ? `<img class="card-thumb" src="${esc(thumb)}" alt="${esc(e.card.name)}" loading="lazy" />`
                : `<div class="card-thumb-fallback"></div>`;
            return `
        <div class="blueprint-card-row rarity-${esc(e.card.rarity)}" data-detail-id="${esc(e.card_id)}">
          <span class="dock-cost">${e.card.cost}</span>
          ${thumbHtml}
          <span class="dock-row-name">${esc(e.card.name)}</span>
          <span class="badge mono">${e.count}x</span>
        </div>
      `;
        })
        .join("");

    out.innerHTML = `
    <div class="blueprint-head">
      <div>
        <h3>${esc(proposal.deck_name)}</h3>
        <div class="muted" style="font-size:12px;">${esc(proposal.leader_class)} &middot; ${esc(proposal.archetype || "Rotation")} &middot; ${esc(sourceLabel)}</div>
      </div>
      ${validation.valid ? statusHtml : ""}
    </div>
    ${validation.valid ? "" : statusHtml}
    <div class="mini-curve" id="blueprint-curve"></div>
    ${proposal.summary ? `<div class="blueprint-block"><h4>Overview</h4><p>${esc(proposal.summary)}</p></div>` : ""}
    <div class="blueprint-block"><h4>Gameplan &amp; Lethal Line</h4>${lineHtml}</div>
    ${proposal.mulligan_guide ? `<div class="blueprint-block"><h4>Mulligan Guide</h4><p class="muted">${esc(proposal.mulligan_guide)}</p></div>` : ""}
    <div class="blueprint-block">
      <h4>Rotation Decklist (${validation.total_cards} Cards &middot; Click any card to inspect)</h4>
      <div class="blueprint-deck-grid">${deckGridHtml}</div>
    </div>
  `;

    const curveEl = document.getElementById("blueprint-curve");
    if (curveEl) renderCurveInto(curveEl, validation.curve);
}

async function importExternalAiJson() {
    const out = document.getElementById("ai-output");
    const loadBtn = document.getElementById("btn-load-ai-deck");
    const saveBtn = document.getElementById("btn-ai-save-deck");
    const raw = document.getElementById("ai-import-json").value.trim();
    const leaderClass = document.getElementById("ai-class").value;
    if (!raw) {
        toast("Paste the external AI JSON response first.", "error");
        return;
    }

    out.classList.remove("empty-state");
    try {
        const res = await api("/api/decks/import-text", {
            method: "POST",
            body: JSON.stringify({ text: raw, leader_class: leaderClass }),
        });
        const proposal = {
            deck_name: res.deck_name || `${leaderClass} Rotation Deck`,
            archetype: res.archetype || "",
            summary: res.summary || "",
            mulligan_guide: res.mulligan_guide || "",
            notes: res.notes || "",
            gameplan: res.gameplan || [],
            cards: res.cards || [],
            leader_class: leaderClass,
        };
        state.lastAiProposal = proposal;
        loadBtn.disabled = false;
        saveBtn.disabled = false;
        renderBlueprintPreview(out, "External AI JSON", proposal, res.validation);
        if (res.validation.valid) toast("Rotation deck JSON validated.", "success");
        else toast("JSON loaded with Rotation validation issues.", "error");
    } catch (err) {
        out.innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
        toast(err.message, "error");
    }
}

async function runAiArchitect(forcePromptOnly = false) {
    const out = document.getElementById("ai-output");
    const loadBtn = document.getElementById("btn-load-ai-deck");
    const saveBtn = document.getElementById("btn-ai-save-deck");
    const payload = {
        goal: document.getElementById("ai-goal").value.trim(),
        leader_class: document.getElementById("ai-class").value,
        archetype: document.getElementById("ai-archetype").value.trim(),
        provider: forcePromptOnly ? "prompt" : document.getElementById("ai-provider").value,
        model: document.getElementById("ai-model").value.trim() || null,
    };

    if (!payload.goal) {
        toast("Enter a strategy prompt first.", "error");
        return;
    }

    out.classList.remove("empty-state");
    out.innerHTML = `<div class="muted">Running Rotation AI Architect...</div>`;
    try {
        if (forcePromptOnly) {
            const res = await api("/api/ai/prompt-pack", { method: "POST", body: JSON.stringify(payload) });
            await navigator.clipboard.writeText(res.prompt_pack.combined).catch(() => { });
            renderPromptPackPreview(out, res.pool_size, res.related_size, res.prompt_pack.combined);
            loadBtn.disabled = true;
            saveBtn.disabled = true;
            toast("Rotation Prompt Pack copied to clipboard.", "success");
            return;
        }

        const res = await api("/api/ai/generate", { method: "POST", body: JSON.stringify(payload) });
        if (res.mode === "prompt") {
            await navigator.clipboard.writeText(res.prompt_pack.combined).catch(() => { });
            renderPromptPackPreview(out, res.pool_size, res.related_size, res.prompt_pack.combined);
            loadBtn.disabled = true;
            saveBtn.disabled = true;
            toast("Rotation Prompt Pack copied to clipboard.", "success");
            return;
        }

        state.lastAiProposal = { ...res.proposal, leader_class: payload.leader_class };
        loadBtn.disabled = false;
        saveBtn.disabled = false;
        renderBlueprintPreview(out, `${res.provider} / ${res.model}`, state.lastAiProposal, res.validation);
        toast("AI Rotation deck blueprint ready.", "success");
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
    document.getElementById("btn-boot-reload").addEventListener("click", () => {
        window.location.reload();
    });

    document.getElementById("btn-boot-continue").addEventListener("click", async () => {
        try {
            await loadWorkspaceData();
            hideBootOverlay();
            toast("Loaded cached Rotation pool.", "info");
        } catch (err) {
            toast(`Failed to load cached data: ${err.message}`, "error");
        }
    });

    document.getElementById("nav-tabs").addEventListener("click", (e) => {
        const btn = e.target.closest(".nav-tab");
        if (btn) switchTab(btn.dataset.tab);
    });

    document.getElementById("utility-tabs").addEventListener("click", (e) => {
        const btn = e.target.closest(".utility-tab");
        if (btn) switchUtility(btn.dataset.utility);
    });

    document.addEventListener("keydown", (e) => {
        if (document.body.classList.contains("is-syncing")) return;
        if (e.key === "Escape") document.getElementById("card-modal").hidden = true;
    });

    let pickerTimer = null;
    document.getElementById("picker-q").addEventListener("input", () => {
        clearTimeout(pickerTimer);
        pickerTimer = setTimeout(() => loadPickerCards(1), 220);
    });

    for (const id of ["picker-scope", "picker-set", "picker-type", "picker-keyword"]) {
        document.getElementById(id).addEventListener("change", () => loadPickerCards(1));
    }

    document.getElementById("picker-cost-chips").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-picker-cost]");
        if (!btn) return;
        const cost = Number(btn.dataset.pickerCost);
        state.pickerCost = state.pickerCost === cost ? null : cost;
        renderPickerCostChips();
        loadPickerCards(1);
    });

    document.getElementById("btn-picker-prev").addEventListener("click", () => loadPickerCards(Math.max(1, state.pickerPage - 1)));
    document.getElementById("btn-picker-next").addEventListener("click", () => loadPickerCards(state.pickerPage + 1));

    document.getElementById("picker-grid").addEventListener("click", (e) => {
        const addBtn = e.target.closest("[data-add-id]");
        if (addBtn) adjustDeckCard(addBtn.dataset.addId, 1);
    });

    document.addEventListener("click", (e) => {
        const copyPromptBtn = e.target.closest("[data-copy-prompt]");
        if (copyPromptBtn) {
            navigator.clipboard.writeText(state.lastPromptText)
                .then(() => toast("Prompt Pack copied to clipboard.", "success"))
                .catch(() => toast("Clipboard copy failed.", "error"));
            return;
        }
        const detailEl = e.target.closest("[data-detail-id]");
        if (detailEl) {
            openCardModal(detailEl.dataset.detailId).catch((err) => toast(err.message, "error"));
            return;
        }
        const dec = e.target.closest("[data-deck-dec]");
        if (dec) {
            adjustDeckCard(dec.dataset.deckDec, -1);
            return;
        }
        const inc = e.target.closest("[data-deck-inc]");
        if (inc) {
            adjustDeckCard(inc.dataset.deckInc, 1);
            return;
        }
        const loadDeckBtn = e.target.closest("[data-load-deck]");
        if (loadDeckBtn) {
            api(`/api/decks/${loadDeckBtn.dataset.loadDeck}`)
                .then((d) => {
                    state.activeDeck = {
                        id: d.id,
                        name: d.name,
                        leader_class: d.leader_class,
                        archetype: d.archetype,
                        notes: d.notes,
                        otk_line: d.otk_line,
                        cards: d.cards,
                    };
                    refreshValidation();
                    loadDecks();
                    loadPickerCards(1);
                })
                .catch((err) => toast(err.message, "error"));
        }
    });

    document.getElementById("deck-class-input").addEventListener("change", (e) => {
        state.activeDeck.leader_class = e.target.value;
        refreshValidation();
        loadPickerCards(1);
    });

    document.getElementById("btn-builder-save").addEventListener("click", () => saveActiveDeck().catch((e) => toast(e.message, "error")));
    document.getElementById("btn-builder-clear").addEventListener("click", () => {
        state.activeDeck.cards = [];
        renderPickerCards();
        refreshValidation();
    });

    document.getElementById("btn-new-deck").addEventListener("click", () => {
        const cls = state.activeDeck.leader_class || "Runecraft";
        state.activeDeck = {
            id: null,
            name: `New ${cls} Rotation Deck`,
            leader_class: cls,
            archetype: "OTK Combo",
            notes: "",
            otk_line: "",
            cards: [],
        };
        renderPickerCards();
        refreshValidation();
        loadDecks();
    });

    document.getElementById("btn-builder-delete").addEventListener("click", async () => {
        if (!state.activeDeck.id) return;
        await api(`/api/decks/${state.activeDeck.id}`, { method: "DELETE" });
        toast("Deck deleted.", "success");
        state.activeDeck.id = null;
        state.activeDeck.cards = [];
        await loadDecks();
        await loadHealth();
        await refreshValidation();
        renderPickerCards();
    });

    document.getElementById("btn-import-text").addEventListener("click", async () => {
        try {
            const res = await api("/api/decks/import-text", {
                method: "POST",
                body: JSON.stringify({
                    text: document.getElementById("deck-import-text").value,
                    leader_class: state.activeDeck.leader_class,
                }),
            });
            if (res.mode === "json") {
                state.activeDeck = {
                    id: null,
                    name: res.deck_name || state.activeDeck.name,
                    leader_class: state.activeDeck.leader_class,
                    archetype: res.archetype || "",
                    notes: res.notes || "",
                    otk_line: Array.isArray(res.gameplan) ? res.gameplan.join("\n\n") : String(res.gameplan || ""),
                    cards: res.cards || [],
                };
            } else {
                state.activeDeck.cards = res.cards;
            }
            renderPickerCards();
            await refreshValidation();
            if (res.unresolved?.length) toast(`Imported with unresolved: ${res.unresolved.join(", ")}`, "error");
            else if (res.validation?.valid) toast("Rotation deck imported and validated.", "success");
            else toast("Imported with Rotation validation issues.", "error");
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
        toast("Active Rotation deck copied to clipboard.", "success");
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
            const cls = document.getElementById("ai-class").value || "Runecraft";
            document.getElementById("ai-archetype").value = chip.dataset.archetype;
            document.getElementById("ai-goal").value = chip.dataset.goal.replaceAll("{CLASS}", cls);
        });
    });

    document.getElementById("btn-ai-generate").addEventListener("click", () => runAiArchitect(false));
    document.getElementById("btn-ai-prompt-pack").addEventListener("click", () => runAiArchitect(true));
    document.getElementById("btn-ai-import-json").addEventListener("click", () => importExternalAiJson());
    document.getElementById("btn-ai-save-deck").addEventListener("click", () => saveAiProposalDirectly().catch((e) => toast(e.message, "error")));

    document.getElementById("btn-load-ai-deck").addEventListener("click", () => {
        if (!state.lastAiProposal) return;
        const p = state.lastAiProposal;
        state.activeDeck = {
            id: null,
            name: p.deck_name,
            leader_class: p.leader_class,
            archetype: p.archetype || "",
            notes: p.notes || p.summary || "",
            otk_line: Array.isArray(p.gameplan) ? p.gameplan.join("\n\n") : String(p.gameplan || ""),
            cards: p.cards || [],
        };
        switchTab("studio");
        toast("AI blueprint loaded into Deck Studio.", "success");
    });

    document.getElementById("btn-save-settings").addEventListener("click", async () => {
        try {
            await api("/api/settings", {
                method: "PUT",
                body: JSON.stringify({
                    ai_provider: document.getElementById("cfg-provider").value,
                    ai_model: document.getElementById("cfg-model").value,
                    ai_base_url: document.getElementById("cfg-base-url").value,
                }),
            });
            await loadSettings();
            await loadHealth();
            toast("AI settings saved.", "success");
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