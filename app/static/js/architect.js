import { api } from "./api.js";
import { setActiveDeck, state } from "./state.js";
import { esc, renderCardThumb, renderCurve, toast, withButtonLoading } from "./ui.js";

const PROVIDER_PLACEHOLDERS = {
    gemini: "Default: gemini-2.5-pro",
    openai: "Default: gpt-4.1",
    anthropic: "Default: claude-sonnet-4-20250514",
    ollama: "Default: qwen2.5:14b",
};

const EMPTY_BLUEPRINT_HTML = `
  <div class="empty-steps">
    <div class="empty-step">
      <span class="step-num">1</span>
      <div>
        <strong>Build or Audit a Runecraft Deck</strong>
        <p class="muted">Create a deck from scratch or switch to Optimize Active Deck to refine an existing 40-card build with full curve &amp; role telemetry.</p>
      </div>
    </div>
    <div class="empty-step">
      <span class="step-num">2</span>
      <div>
        <strong>Generate via API or Copy Prompt Pack</strong>
        <p class="muted">Use Gemini, OpenAI, Claude, or Ollama directly, or copy a rules-grounded Rotation Prompt Pack for any external AI chat.</p>
      </div>
    </div>
    <div class="empty-step">
      <span class="step-num">3</span>
      <div>
        <strong>Validate, Quantify &amp; Iterate</strong>
        <p class="muted">Verify 40/40 Runecraft Rotation legality, inspect role balance and linked Tokens/Crests, and test exact combo draw odds in Deck Studio.</p>
      </div>
    </div>
  </div>
`;

let activeGenTimer = null;
let lastOutputWasDeckAudit = false;

function resetAiOutput() {
    const out = document.getElementById("ai-output");
    out.classList.add("empty-state");
    out.innerHTML = EMPTY_BLUEPRINT_HTML;
    state.lastPromptText = "";
    lastOutputWasDeckAudit = false;
}

export function refreshAiBlueprintSaveButton() {
    const saveBtn = document.getElementById("btn-ai-save-deck");
    const loadBtn = document.getElementById("btn-load-ai-deck");
    const enabled = Boolean(state.lastAiProposal);
    saveBtn.disabled = !enabled;
    loadBtn.disabled = !enabled;
    saveBtn.textContent = enabled && state.lastAiProposal?.savedDeckId ? "Update Saved Deck" : "Save Deck";
}

export function clearStaleAiAuditOnDeckDelete(deletedId) {
    let shouldReset = false;
    if (state.lastAiProposal?.savedDeckId === deletedId) {
        state.lastAiProposal = null;
        shouldReset = true;
    }
    if (lastOutputWasDeckAudit) {
        shouldReset = true;
    }
    if (shouldReset) {
        resetAiOutput();
        refreshAiBlueprintSaveButton();
    }
}

export function syncArchitectActiveDeckBanner() {
    const banner = document.getElementById("ai-active-deck-banner");
    if (!banner) return;
    if (state.aiMode !== "optimize") {
        banner.hidden = true;
        return;
    }
    banner.hidden = false;
    const total = state.activeValidation?.total_cards || 0;
    if (!state.activeDeck.cards.length) {
        banner.className = "ai-deck-banner empty";
        banner.innerHTML = `No active deck loaded in <strong>Deck Studio</strong>. Open or build a deck first to include it in the optimization prompt.`;
        return;
    }
    const name = state.activeDeck.name.trim() || "Untitled Draft";
    const avg = state.activeValidation?.avg_cost ?? 0;
    banner.className = "ai-deck-banner";
    banner.innerHTML = `<strong>Auditing Active Deck:</strong> ${esc(name)} <span class="mono">(${total}/40 &middot; Avg ${avg} PP)</span> — full list and role telemetry will be injected automatically.`;
}

export function syncProviderControls() {
    const provider = document.getElementById("ai-provider").value;
    const primaryBtn = document.getElementById("btn-ai-generate");
    const secondaryBtn = document.getElementById("btn-ai-prompt-pack");
    const modelField = document.getElementById("ai-model-field");
    const modelInput = document.getElementById("ai-model");
    const isOptimize = state.aiMode === "optimize";

    if (provider === "prompt") {
        primaryBtn.textContent = isOptimize
            ? "Generate & Copy Optimization Prompt"
            : "Generate & Copy Prompt Pack";
        secondaryBtn.hidden = true;
        modelField.hidden = true;
    } else {
        primaryBtn.textContent = isOptimize ? "Optimize Deck with AI" : "Generate Deck with AI";
        secondaryBtn.hidden = false;
        modelField.hidden = false;
        if (modelInput.value.trim() === "prompt-export") {
            modelInput.value = "";
        }
        modelInput.placeholder = PROVIDER_PLACEHOLDERS[provider] || "Default provider model";
    }
}

function renderPromptPackPreview(poolSize, relatedSize, includedDeck, combinedText) {
    state.lastPromptText = combinedText;
    lastOutputWasDeckAudit = Boolean(includedDeck);
    const out = document.getElementById("ai-output");
    out.classList.remove("empty-state");
    const deckTag = includedDeck ? " + Active Deck Audit" : "";
    out.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <span class="badge ok">Rotation Prompt Pack (${poolSize} legal + ${relatedSize} refs${deckTag})</span>
      <button class="btn btn-primary btn-xs" data-copy-prompt="1">Copy Prompt Pack</button>
    </div>
    <pre class="code-box mono">${esc(combinedText)}</pre>
  `;
}

function renderBlueprintPreview(sourceLabel, proposal, validation) {
    lastOutputWasDeckAudit = false;
    const out = document.getElementById("ai-output");
    out.classList.remove("empty-state");
    const gameplan = proposal.gameplan || [];
    const lineHtml = Array.isArray(gameplan)
        ? `<ol>${gameplan.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`
        : `<p style="white-space:pre-line">${esc(gameplan || "")}</p>`;
    const statusHtml = validation.valid
        ? `<span class="badge ok">40/40 Rotation Legal</span>`
        : `<div class="validation-box invalid"><strong>Validation Issues (${validation.total_cards}/40)</strong><ul>${validation.errors.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>`;

    const deckGridHtml = validation.entries
        .map(
            (e) => `
        <div class="blueprint-card-row rarity-${esc(e.card.rarity)}" data-detail-id="${esc(e.card_id)}">
          <span class="dock-cost">${e.card.cost}</span>
          ${renderCardThumb(e.card)}
          <span class="dock-row-name">${esc(e.card.name)}</span>
          <span class="badge mono">${e.count}x</span>
        </div>
      `
        )
        .join("");

    out.innerHTML = `
    <div class="blueprint-head">
      <div>
        <h3>${esc(proposal.deck_name)}</h3>
        <div class="muted" style="font-size:12px;">Runecraft &middot; ${esc(proposal.archetype || "Rotation")} &middot; ${esc(sourceLabel)} &middot; Avg ${validation.avg_cost} PP</div>
      </div>
      ${validation.valid ? statusHtml : ""}
    </div>
    ${validation.valid ? "" : statusHtml}
    <div class="mini-curve" id="blueprint-curve"></div>
    ${proposal.summary ? `<div class="blueprint-block"><h4>Overview</h4><p>${esc(proposal.summary)}</p></div>` : ""}
    <div class="blueprint-block"><h4>Gameplan &amp; Lethal Line</h4>${lineHtml}</div>
    ${proposal.mulligan_guide ? `<div class="blueprint-block"><h4>Mulligan Guide</h4><p class="muted">${esc(proposal.mulligan_guide)}</p></div>` : ""}
    <div class="blueprint-block">
      <h4>Decklist (${validation.total_cards} Cards &middot; Click any card to inspect)</h4>
      <div class="blueprint-deck-grid">${deckGridHtml}</div>
    </div>
  `;

    renderCurve(document.getElementById("blueprint-curve"), validation.curve);
}

function showAiLoading(provider, model) {
    clearInterval(activeGenTimer);
    const out = document.getElementById("ai-output");
    out.classList.remove("empty-state");
    out.innerHTML = `
    <div class="loading-box">
      <div class="inline-spinner"></div>
      <div>
        <strong>Architecting Runecraft Rotation deck...</strong>
        <div class="muted" style="font-size:12px;margin-top:3px;">Provider: ${esc(provider)}${model ? ` (${esc(model)})` : ""} &middot; <span class="mono" id="ai-gen-timer">Elapsed: 0s</span></div>
      </div>
    </div>
  `;
    const started = Date.now();
    activeGenTimer = setInterval(() => {
        const el = document.getElementById("ai-gen-timer");
        if (el) el.textContent = `Elapsed: ${Math.floor((Date.now() - started) / 1000)}s`;
    }, 1000);
}

async function runArchitect(forcePromptOnly, triggerBtn) {
    const goal = document.getElementById("ai-goal").value.trim();
    if (!goal) {
        toast("Enter a strategy goal first.", "error");
        return;
    }

    const isOptimize = state.aiMode === "optimize";
    const cleanDeck = state.activeDeck.cards
        .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
        .filter((c) => c.card_id && c.count > 0);
    if (isOptimize && !cleanDeck.length) {
        toast("Open or build an active deck in Deck Studio first.", "error");
        return;
    }

    const provider = forcePromptOnly ? "prompt" : document.getElementById("ai-provider").value;
    const rawModel = document.getElementById("ai-model").value.trim();
    const model = provider === "prompt" || rawModel === "prompt-export" ? null : rawModel || null;
    const payload = {
        goal,
        archetype: document.getElementById("ai-archetype").value.trim() || "Runecraft Rotation",
        provider,
        model,
        current_deck: isOptimize ? cleanDeck : null,
        current_deck_name: isOptimize ? state.activeDeck.name : "",
    };

    const label = provider === "prompt" ? "Building Prompt..." : "Generating...";
    await withButtonLoading(triggerBtn, label, async () => {
        document.getElementById("btn-ai-save-deck").disabled = true;
        document.getElementById("btn-load-ai-deck").disabled = true;
        showAiLoading(provider, model);
        try {
            if (forcePromptOnly || provider === "prompt") {
                const res = await api.buildPromptPack(payload);
                await navigator.clipboard.writeText(res.prompt_pack.combined).catch(() => { });
                renderPromptPackPreview(
                    res.pool_size,
                    res.related_size,
                    res.included_deck,
                    res.prompt_pack.combined
                );
                toast("Runecraft Rotation Prompt Pack copied to clipboard.", "success");
                return;
            }

            const res = await api.generateAiDeck(payload);
            state.lastAiProposal = { ...res.proposal, savedDeckId: null };
            refreshAiBlueprintSaveButton();
            renderBlueprintPreview(`${res.provider} / ${res.model}`, state.lastAiProposal, res.validation);
            if (res.validation.valid) toast("40/40 Runecraft Rotation blueprint generated.", "success");
            else toast("Blueprint generated with validation issues.", "error");
        } catch (err) {
            document.getElementById("ai-output").innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
            toast(err.message, "error");
        } finally {
            clearInterval(activeGenTimer);
        }
    });
}

async function importExternalJson(triggerBtn) {
    const raw = document.getElementById("ai-import-json").value.trim();
    if (!raw) {
        toast("Paste an AI JSON response first.", "error");
        return;
    }

    await withButtonLoading(triggerBtn, "Validating...", async () => {
        try {
            const res = await api.importDeck(raw);
            state.lastAiProposal = {
                deck_name: res.deck_name || "Runecraft Rotation Deck",
                archetype: res.archetype || "",
                summary: res.summary || "",
                mulligan_guide: res.mulligan_guide || "",
                notes: res.notes || "",
                gameplan: res.gameplan || [],
                cards: res.cards || [],
                savedDeckId: null,
            };
            refreshAiBlueprintSaveButton();
            renderBlueprintPreview("External AI JSON", state.lastAiProposal, res.validation);
            if (res.validation.valid) toast("External JSON validated (40/40 Rotation).", "success");
            else toast("External JSON loaded with validation issues.", "error");
        } catch (err) {
            const out = document.getElementById("ai-output");
            out.classList.remove("empty-state");
            out.innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
            toast(err.message, "error");
        }
    });
}

export function bindArchitectEvents({ onDeckSaved, onOpenInStudio }) {
    document.getElementById("ai-provider").addEventListener("change", syncProviderControls);

    document.getElementById("ai-mode-tabs").addEventListener("click", (e) => {
        const btn = e.target.closest("[data-ai-mode]");
        if (!btn) return;
        state.aiMode = btn.dataset.aiMode;
        document.querySelectorAll("#ai-mode-tabs [data-ai-mode]").forEach((b) => {
            b.classList.toggle("active", b === btn);
        });
        if (state.aiMode === "optimize" && state.activeDeck.archetype) {
            document.getElementById("ai-archetype").value = state.activeDeck.archetype;
        }
        syncArchitectActiveDeckBanner();
        syncProviderControls();
    });

    document.getElementById("ai-presets").addEventListener("click", (e) => {
        const chip = e.target.closest(".chip");
        if (!chip) return;
        document.querySelectorAll("#ai-presets .chip").forEach((c) => c.classList.toggle("active", c === chip));
        document.getElementById("ai-archetype").value = chip.dataset.archetype;
        document.getElementById("ai-goal").value = chip.dataset.goal;
    });

    document.getElementById("ai-goal").addEventListener("input", () => {
        document.querySelectorAll("#ai-presets .chip").forEach((c) => c.classList.remove("active"));
    });

    document.getElementById("btn-ai-generate").addEventListener("click", (e) => {
        runArchitect(false, e.currentTarget);
    });

    document.getElementById("btn-ai-prompt-pack").addEventListener("click", (e) => {
        runArchitect(true, e.currentTarget);
    });

    document.getElementById("btn-ai-import-json").addEventListener("click", (e) => {
        importExternalJson(e.currentTarget);
    });

    document.getElementById("btn-ai-clear-json").addEventListener("click", () => {
        document.getElementById("ai-import-json").value = "";
    });

    document.getElementById("btn-ai-save-deck").addEventListener("click", async (e) => {
        if (!state.lastAiProposal) return;
        await withButtonLoading(e.currentTarget, "Saving...", async () => {
            const p = state.lastAiProposal;
            const payload = {
                name: p.deck_name || "Runecraft Rotation Deck",
                archetype: p.archetype || "",
                notes: p.notes || p.summary || "",
                gameplan: Array.isArray(p.gameplan) ? p.gameplan.join("\n\n") : String(p.gameplan || ""),
                cards: (p.cards || [])
                    .map((c) => ({ card_id: String(c.card_id), count: Number(c.count || 0) }))
                    .filter((c) => c.card_id && c.count > 0),
            };
            const wasSaved = Boolean(p.savedDeckId);
            const saved = wasSaved
                ? await api.updateDeck(p.savedDeckId, payload)
                : await api.createDeck(payload);
            state.lastAiProposal.savedDeckId = saved.id;
            setActiveDeck(saved, false);
            toast(wasSaved ? `Updated deck: ${saved.name}` : `Saved deck: ${saved.name}`, "success");
            await onDeckSaved();
        });
        refreshAiBlueprintSaveButton();
        syncArchitectActiveDeckBanner();
    });

    document.getElementById("btn-load-ai-deck").addEventListener("click", () => {
        if (!state.lastAiProposal) return;
        const p = state.lastAiProposal;
        setActiveDeck(
            {
                id: p.savedDeckId || null,
                name: p.deck_name || "Runecraft Rotation Deck",
                archetype: p.archetype || "",
                notes: p.notes || p.summary || "",
                gameplan: Array.isArray(p.gameplan) ? p.gameplan.join("\n\n") : String(p.gameplan || ""),
                cards: p.cards || [],
            },
            !p.savedDeckId
        );
        onOpenInStudio();
        toast("Blueprint opened in Deck Studio.", "success");
    });
}