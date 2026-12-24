import { api } from "./api.js";
import { state } from "./state.js";
import { esc, toast, withButtonLoading } from "./ui.js";

export function clearOtkResults() {
    const resEl = document.getElementById("otk-results");
    const badge = document.getElementById("otk-method-badge");
    if (resEl) resEl.innerHTML = "";
    if (badge) badge.textContent = "Ready";
}

export function syncOtkDeckDropdown() {
    const sel = document.getElementById("otk-deck-card-select");
    if (!sel) return;
    const entries = state.activeValidation?.entries || [];
    if (!entries.length) {
        sel.innerHTML = `<option value="">Load or build a deck to pick cards...</option>`;
        sel.disabled = true;
        return;
    }
    sel.disabled = false;
    sel.innerHTML = [
        `<option value="">+ Add card from active deck...</option>`,
        ...entries.map(
            (e) =>
                `<option value="${esc(e.card_id)}" data-name="${esc(e.card.name)}" data-count="${e.count}">${esc(e.card.name)} (${e.count}x · ${e.card.cost} PP)</option>`
        ),
    ].join("");
}

export function renderOtkGroups() {
    const container = document.getElementById("otk-groups-container");
    if (!state.otkGroups.length) {
        container.innerHTML = `<div class="muted" style="font-size:12px;padding:6px 2px;">Select a card from your active deck above or click + Custom Group.</div>`;
        return;
    }
    container.innerHTML = state.otkGroups
        .map(
            (g, i) => `
        <div class="otk-group-row">
          <input id="otk-label-${i}" name="otk_label_${i}" class="input" data-otk-label="${i}" value="${esc(g.label)}" placeholder="Piece or group name" />
          <input id="otk-copies-${i}" name="otk_copies_${i}" class="input mono" type="number" min="1" max="40" data-otk-copies="${i}" value="${g.copies}" />
          <input id="otk-need-${i}" name="otk_need_${i}" class="input mono" type="number" min="1" max="10" data-otk-need="${i}" value="${g.min_needed}" />
          <div class="otk-keep-cell">
            <input type="checkbox" data-otk-keep="${i}" ${g.keep_in_mulligan !== false ? "checked" : ""} title="Keep this piece in opening mulligan" />
          </div>
          <button class="btn btn-xs btn-danger" data-otk-rm="${i}" aria-label="Remove">&times;</button>
        </div>
      `
        )
        .join("");
}

export function bindOtkEvents() {
    document.getElementById("otk-groups-container").addEventListener("input", (e) => {
        if (e.target.dataset.otkLabel !== undefined) {
            state.otkGroups[Number(e.target.dataset.otkLabel)].label = e.target.value;
        }
        if (e.target.dataset.otkCopies !== undefined) {
            state.otkGroups[Number(e.target.dataset.otkCopies)].copies = Number(e.target.value || 0);
        }
        if (e.target.dataset.otkNeed !== undefined) {
            state.otkGroups[Number(e.target.dataset.otkNeed)].min_needed = Number(e.target.value || 1);
        }
    });

    document.getElementById("otk-groups-container").addEventListener("change", (e) => {
        if (e.target.dataset.otkKeep !== undefined) {
            state.otkGroups[Number(e.target.dataset.otkKeep)].keep_in_mulligan = e.target.checked;
        }
    });

    document.getElementById("otk-groups-container").addEventListener("click", (e) => {
        const rm = e.target.closest("[data-otk-rm]");
        if (rm) {
            state.otkGroups.splice(Number(rm.dataset.otkRm), 1);
            renderOtkGroups();
        }
    });

    document.getElementById("otk-deck-card-select").addEventListener("change", (e) => {
        const sel = e.currentTarget;
        const opt = sel.selectedOptions?.[0];
        if (!opt || !opt.value) return;

        const name = opt.dataset.name;
        const count = Number(opt.dataset.count || 3);
        const existing = state.otkGroups.find(
            (g) => g.label.trim().toLowerCase() === name.trim().toLowerCase()
        );
        if (existing) {
            existing.copies = count;
        } else {
            if (state.otkGroups.length >= 6) {
                toast("Maximum 6 combo piece groups supported.", "error");
                sel.value = "";
                return;
            }
            state.otkGroups.push({
                label: name,
                copies: count,
                min_needed: 1,
                keep_in_mulligan: true,
            });
        }
        sel.value = "";
        renderOtkGroups();
    });

    document.getElementById("btn-add-otk-group").addEventListener("click", () => {
        if (state.otkGroups.length >= 6) {
            toast("Maximum 6 combo piece groups supported.", "error");
            return;
        }
        state.otkGroups.push({
            label: `Combo Role ${state.otkGroups.length + 1}`,
            copies: 3,
            min_needed: 1,
            keep_in_mulligan: false,
        });
        renderOtkGroups();
    });

    document.getElementById("btn-run-otk").addEventListener("click", async (e) => {
        if (!state.otkGroups.length) {
            toast("Add at least one combo piece first.", "error");
            return;
        }
        await withButtonLoading(e.currentTarget, "Calculating...", async () => {
            try {
                const res = await api.calcOtk({
                    deck_size: Number(document.getElementById("otk-deck-size").value || 40),
                    max_turn: Number(document.getElementById("otk-max-turn").value || 10),
                    extra_draws_per_turn: Number(document.getElementById("otk-extra-per-turn").value || 0),
                    flat_extra_draws: Number(document.getElementById("otk-flat-extra").value || 0),
                    mulligan_enabled: document.getElementById("otk-mulligan").checked,
                    groups: state.otkGroups,
                });
                document.getElementById("otk-method-badge").textContent =
                    res.method === "exact_hypergeometric" ? "Exact Hypergeometric" : "SV:WB Mulligan MC";
                document.getElementById("otk-results").innerHTML = res.curve
                    .map(
                        (p) => `
              <div class="prob-row" title="Turn ${p.turn} (${p.cards_seen} cards seen): ${p.probability.toFixed(2)}%">
                <span>T${p.turn} <span class="muted">(${p.cards_seen})</span></span>
                <div class="prob-track"><div class="prob-fill" style="width:${Math.min(100, p.probability)}%"></div></div>
                <span>${p.probability.toFixed(1)}%</span>
              </div>
            `
                    )
                    .join("");
            } catch (err) {
                toast(err.message, "error");
            }
        });
    });
}