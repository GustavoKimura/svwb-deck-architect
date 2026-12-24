import { api } from "./api.js";
import { syncProviderControls } from "./architect.js";
import { state } from "./state.js";
import { esc, toast, withButtonLoading } from "./ui.js";

const SETTINGS_MODEL_PLACEHOLDERS = {
    prompt: "Not used for Prompt Pack",
    gemini: "Default: gemini-2.5-pro",
    openai: "Default: gpt-4.1",
    anthropic: "Default: claude-sonnet-4-20250514",
    ollama: "Default: qwen2.5:14b",
};

function syncSettingsModelInput() {
    const provider = document.getElementById("cfg-provider").value;
    const modelInput = document.getElementById("cfg-model");
    const isPrompt = provider === "prompt";
    modelInput.disabled = isPrompt;
    modelInput.placeholder = SETTINGS_MODEL_PLACEHOLDERS[provider] || "Default model";
    if (isPrompt || modelInput.value.trim() === "prompt-export") {
        modelInput.value = "";
    }
}

export async function loadHealth() {
    const h = await api.getHealth();
    state.health = h;
    document.getElementById("stat-rotation").textContent =
        `${h.cards_runecraft} Rune + ${h.cards_neutral} Neutral`;
    document.getElementById("ai-active-badge").textContent =
        h.ai_provider === "prompt"
            ? "Prompt Pack"
            : `${h.ai_provider} · ${h.ai_model || "auto"}`;
    document.getElementById("nav-decks-count").textContent = String(h.decks_count);

    const setHtml = (h.rotation_sets || [])
        .map((s) => `<span class="set-pill">${esc(s.name)}</span>`)
        .join("");
    document.getElementById("ai-rotation-sets").innerHTML =
        setHtml || `<span class="muted">No sets loaded</span>`;
    document.getElementById("settings-rotation-sets").innerHTML =
        setHtml || `<span class="muted">No sets loaded</span>`;
    const deckLabel = h.decks_count === 1 ? "Saved Deck" : "Saved Decks";
    document.getElementById("settings-rotation-summary").innerHTML = [
        `<span class="badge ok">${h.cards_runecraft} Runecraft Cards</span>`,
        `<span class="badge">${h.cards_neutral} Neutral Cards</span>`,
        `<span class="badge">${h.cards_tokens} Linked Tokens / Crests / Faiths</span>`,
        `<span class="badge">${h.decks_count} ${deckLabel}</span>`,
    ].join("");
}

export async function loadSettings() {
    const s = await api.getSettings();
    document.getElementById("cfg-provider").value = s.ai_provider;
    document.getElementById("cfg-model").value = s.ai_provider === "prompt" ? "" : s.ai_model;
    document.getElementById("cfg-base-url").value = s.ai_base_url;
    document.getElementById("ai-provider").value = s.ai_provider;
    document.getElementById("ai-model").value = s.ai_provider === "prompt" ? "" : s.ai_model;
    syncSettingsModelInput();
    syncProviderControls();

    const keys = s.keys_configured;
    document.getElementById("env-keys-status").innerHTML = [
        `<span class="badge ${keys.gemini ? "ok" : ""}">GEMINI_API_KEY: ${keys.gemini ? "Set" : "Missing"}</span>`,
        `<span class="badge ${keys.openai ? "ok" : ""}">OPENAI_API_KEY: ${keys.openai ? "Set" : "Missing"}</span>`,
        `<span class="badge ${keys.anthropic ? "ok" : ""}">ANTHROPIC_API_KEY: ${keys.anthropic ? "Set" : "Missing"}</span>`,
        `<span class="badge">Ollama: ${esc(s.ollama_base_url)}</span>`,
    ].join("");
}

export function bindSettingsEvents() {
    document.getElementById("cfg-provider").addEventListener("change", syncSettingsModelInput);

    document.getElementById("btn-save-settings").addEventListener("click", async (e) => {
        await withButtonLoading(e.currentTarget, "Saving...", async () => {
            try {
                const provider = document.getElementById("cfg-provider").value;
                await api.saveSettings({
                    ai_provider: provider,
                    ai_model: provider === "prompt" ? "" : document.getElementById("cfg-model").value,
                    ai_base_url: document.getElementById("cfg-base-url").value,
                });
                await loadSettings();
                await loadHealth();
                toast("AI settings saved.", "success");
            } catch (err) {
                toast(err.message, "error");
            }
        });
    });
}