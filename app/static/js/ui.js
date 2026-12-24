import { api } from "./api.js";

export function esc(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

export function toast(message, kind = "info") {
    const stack = document.getElementById("toast-stack");
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = message;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 3600);
}

export async function withButtonLoading(button, loadingLabel, task) {
    if (!button || button.disabled) return;
    const originalText = button.textContent;
    button.disabled = true;
    button.classList.add("is-loading");
    if (loadingLabel) button.textContent = loadingLabel;
    try {
        return await task();
    } finally {
        button.classList.remove("is-loading");
        button.textContent = originalText;
        button.disabled = false;
    }
}

export function renderCurve(el, curveObj) {
    if (!el) return;
    const keys = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10+"];
    const maxVal = Math.max(1, ...keys.map((k) => curveObj?.[k] || 0));
    el.innerHTML = keys
        .map((k) => {
            const v = curveObj?.[k] || 0;
            const h = Math.round((v / maxVal) * 100);
            const valEl = v > 0 ? `<div class="curve-val">${v}</div>` : `<div class="curve-val">&nbsp;</div>`;
            return `<div class="curve-bar-wrap" title="${k} PP: ${v}">${valEl}<div class="curve-bar-track"><div class="curve-bar" style="height:${v > 0 ? Math.max(12, h) : 2}%"></div></div><div class="curve-lbl">${k === "10+" ? "10" : k}</div></div>`;
        })
        .join("");
}

export function renderCardThumb(card) {
    const url = card.banner_url || card.image_url;
    return url
        ? `<img class="card-thumb" src="${esc(url)}" alt="${esc(card.name)}" loading="lazy" />`
        : `<div class="card-thumb-fallback"></div>`;
}

export function closeCardModal() {
    document.getElementById("card-modal").hidden = true;
}

export async function openCardModal(cardId) {
    const modal = document.getElementById("card-modal");
    const body = document.getElementById("modal-body");
    body.innerHTML = `<div class="loading-box"><div class="inline-spinner"></div><div>Loading card details...</div></div>`;
    modal.hidden = false;

    try {
        const res = await api.getCard(cardId);
        const c = res.card;
        const img = c.image_url
            ? `<img src="${esc(c.image_url)}" alt="${esc(c.name)}" />`
            : `<div class="card-art-fallback"><strong>${esc(c.name)}</strong></div>`;
        const evoBlock = c.evo_skill_text
            ? `<div><strong>Evolve / Super-Evolve Text</strong><p class="muted" style="white-space:pre-line;margin:6px 0 0;">${esc(c.evo_skill_text)}</p></div>`
            : "";
        const relBlock = res.related.length
            ? `<div><strong>Linked Tokens, Crests &amp; Faiths</strong><div style="display:flex;flex-direction:column;gap:8px;margin-top:8px;">${res.related
                .map((r) => {
                    const stats = r.card_type === "Follower" ? ` &middot; ${r.atk ?? 0}/${r.life ?? 0}` : "";
                    return `<div class="validation-box neutral" style="margin:0;color:var(--text);"><strong>${esc(r.name)}</strong> <span class="muted">(${esc(r.card_type)} &middot; ${r.cost} PP${stats})</span><div style="white-space:pre-line;margin-top:4px;font-size:12px;">${esc(r.skill_text || "No ability text.")}</div></div>`;
                })
                .join("")}</div></div>`
            : "";

        body.innerHTML = `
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
            <span class="badge ${c.is_rotation ? "ok" : ""}">${c.is_rotation ? "Rotation Legal" : "Reference Entry"}</span>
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
    } catch (err) {
        body.innerHTML = `<div class="validation-box invalid">${esc(err.message)}</div>`;
    }
}