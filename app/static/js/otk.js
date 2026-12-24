import { api } from "./api.js";
import { state } from "./state.js";
import { esc, toast, withButtonLoading } from "./ui.js";

export function renderOtkGroups() {
    const container = document.getElementById("otk-groups-container");
    container.innerHTML = state.otkGroups
        .map(
            (g, i) => `
        <div class="otk-group-row">
          <input id="otk-label-${i}" name="otk_label_${i}" class="input" data-otk-label="${i}" value="${esc(g.label)}" placeholder="Piece name" />
          <input id="otk-copies-${i}" name="otk_copies_${i}" class="input mono" type="number" min="1" max="40" data-otk-copies="${i}" value="${g.copies}" />
          <input id="otk-need-${i}" name="otk_need_${i}" class="input mono" type="number" min="1" max="10" data-otk-need="${i}" value="${g.min_needed}" />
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

    document.getElementById("otk-groups-container").addEventListener("click", (e) => {
        const rm = e.target.closest("[data-otk-rm]");
        if (rm) {
            state.otkGroups.splice(Number(rm.dataset.otkRm), 1);
            renderOtkGroups();
        }
    });

    document.getElementById("btn-add-otk-group").addEventListener("click", () => {
        if (state.otkGroups.length >= 6) {
            toast("Maximum 6 combo piece groups supported.", "error");
            return;
        }
        state.otkGroups.push({
            label: `Piece ${state.otkGroups.length + 1}`,
            copies: 3,
            min_needed: 1,
        });
        renderOtkGroups();
    });

    document.getElementById("btn-otk-from-deck").addEventListener("click", () => {
        const entries = state.activeValidation?.entries || [];
        if (!entries.length) {
            toast("Active deck is empty.", "error");
            return;
        }
        const highestCostFirst = [...entries]
            .sort((a, b) => b.card.cost - a.card.cost)
            .slice(0, 3);
        state.otkGroups = highestCostFirst.map((e) => ({
            label: e.card.name,
            copies: e.count,
            min_needed: 1,
        }));
        renderOtkGroups();
        toast("Loaded top pieces from active deck.", "success");
    });

    document.getElementById("btn-run-otk").addEventListener("click", async (e) => {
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
              <div class="prob-row">
                <span>T${p.turn}</span>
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