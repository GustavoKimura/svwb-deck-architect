import { api } from "./api.js";
import {
    bindArchitectEvents,
    syncArchitectActiveDeckBanner,
    syncProviderControls,
} from "./architect.js";
import { bindOtkEvents, renderOtkGroups } from "./otk.js";
import { bindSettingsEvents, loadHealth, loadSettings } from "./settings.js";
import { state } from "./state.js";
import {
    applyDeckAdjustment,
    bindStudioEvents,
    loadDecks,
    loadPickerCards,
    refreshValidation,
} from "./studio.js";
import { closeCardModal, esc, openCardModal, toast } from "./ui.js";

function switchTab(tab) {
    state.activeTab = tab;
    document.querySelectorAll(".nav-tab").forEach((b) => {
        const active = b.dataset.tab === tab;
        b.classList.toggle("active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
        p.classList.toggle("active", p.id === `panel-${tab}`);
    });
    window.scrollTo({ top: 0, behavior: "instant" });

    if (tab === "ai") {
        syncArchitectActiveDeckBanner();
        syncProviderControls();
    } else if (tab === "studio") {
        refreshValidation();
        loadDecks();
        loadPickerCards(state.pickerPage);
    } else if (tab === "settings") {
        loadSettings();
        loadHealth();
    }
}

function switchUtility(mode) {
    state.activeUtility = mode;
    document.querySelectorAll(".utility-tab").forEach((b) => {
        b.classList.toggle("active", b.dataset.utility === mode);
    });
    document.querySelectorAll(".utility-pane").forEach((p) => {
        p.classList.toggle("active", p.id === `utility-${mode}`);
    });
}

async function loadMeta() {
    state.meta = await api.getMeta();

    const pickerSet = document.getElementById("picker-set");
    pickerSet.innerHTML = `<option value="">All Rotation Sets</option>`;
    for (const s of state.meta.sets) {
        pickerSet.insertAdjacentHTML(
            "beforeend",
            `<option value="${s.set_id}">${esc(s.name)}</option>`
        );
    }

    const pickerKw = document.getElementById("picker-keyword");
    pickerKw.innerHTML = `<option value="">All Keywords</option>`;
    for (const kw of state.meta.keywords) {
        pickerKw.insertAdjacentHTML(
            "beforeend",
            `<option value="${esc(kw)}">${esc(kw)}</option>`
        );
    }
}

async function loadWorkspaceData() {
    await loadHealth();
    await loadMeta();
    await loadSettings();
    await loadDecks();
    await refreshValidation();
    await loadPickerCards(1);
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
    statusEl.textContent = "Syncing Runecraft & Neutral Rotation pool...";
    subEl.textContent =
        "Fetching active Rotation expansions, linked Tokens, Crests, and Faiths from shadowverse-wb.com";
    timerEl.textContent = "Elapsed: 0s";

    const startedAt = Date.now();
    const intervalId = setInterval(() => {
        timerEl.textContent = `Elapsed: ${Math.floor((Date.now() - startedAt) / 1000)}s`;
    }, 1000);

    try {
        const res = await api.syncCards();
        statusEl.textContent = "Preparing Runecraft Architect...";
        subEl.textContent = `Synced ${res.runecraft} Runecraft + ${res.neutral} Neutral Rotation cards and ${res.tokens} linked reference entries.`;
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

function bindGlobalEvents() {
    document.getElementById("btn-boot-reload").addEventListener("click", () => {
        window.location.reload();
    });

    document.getElementById("btn-boot-continue").addEventListener("click", async () => {
        try {
            await loadWorkspaceData();
            hideBootOverlay();
            toast("Loaded cached Runecraft Rotation pool.", "info");
        } catch (err) {
            toast(`Failed to load cached pool: ${err.message}`, "error");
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
        if (e.key === "Escape") closeCardModal();
    });

    document.getElementById("modal-close").addEventListener("click", closeCardModal);
    document.getElementById("card-modal").addEventListener("click", (e) => {
        if (e.target.id === "card-modal") closeCardModal();
    });

    document.addEventListener("click", (e) => {
        const copyPromptBtn = e.target.closest("[data-copy-prompt]");
        if (copyPromptBtn) {
            navigator.clipboard
                .writeText(state.lastPromptText)
                .then(() => toast("Prompt Pack copied to clipboard.", "success"))
                .catch(() => toast("Clipboard copy failed.", "error"));
            return;
        }
        const detailEl = e.target.closest("[data-detail-id]");
        if (detailEl) {
            openCardModal(detailEl.dataset.detailId);
            return;
        }
        const dec = e.target.closest("[data-deck-dec]");
        if (dec) {
            applyDeckAdjustment(dec.dataset.deckDec, -1);
            return;
        }
        const inc = e.target.closest("[data-deck-inc]");
        if (inc) {
            applyDeckAdjustment(inc.dataset.deckInc, 1);
        }
    });
}

async function init() {
    bindGlobalEvents();
    bindArchitectEvents({
        onDeckSaved: async () => {
            await loadDecks();
            await loadHealth();
        },
        onOpenInStudio: () => switchTab("studio"),
    });
    bindStudioEvents({
        onDecksChanged: async () => {
            await loadDecks();
            await loadHealth();
        },
    });
    bindOtkEvents();
    bindSettingsEvents();
    syncProviderControls();
    renderOtkGroups();
    await runInitialBlockingSync();
}

init().catch((err) => toast(`Init error: ${err.message}`, "error"));