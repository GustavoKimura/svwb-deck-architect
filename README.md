# Runecraft Architect

Local-first AI Rotation deckbuilder and combo/OTK math workbench dedicated exclusively to **Runecraft (+ Neutral)** in **Shadowverse: Worlds Beyond**.

## Features

- Automatically syncs the official **Runecraft + Neutral Rotation** card pool and linked Tokens, Crests, and Faiths from `shadowverse-wb.com` on page load.
- AI Deck Composer grounded in complete Shadowverse: Worlds Beyond rules, supporting copy-ready Prompt Packs (zero API cost), Google Gemini, OpenAI / OpenAI-compatible endpoints, Anthropic Claude, local Ollama, and external AI JSON validation.
- Deterministic 40-card Runecraft Rotation validator enforcing max 3 copies by card name, Runecraft + Neutral legality, Rotation legality, and zero token entries.
- Deck Studio with saved Runecraft decks, live dirty-state tracking, two-step delete protection, Rotation card picker with instant filter reset, PP curve analysis, and text/JSON import & export.
- OTK Odds Lab featuring exact hypergeometric inclusion-exclusion math, seeded SV:WB 4-card single-redraw mulligan simulation, and one-click piece loading from the active deck.

## Quick Start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install fastapi uvicorn httpx pydantic python-dotenv
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser. The Runecraft + Neutral Rotation card pool syncs automatically on load.

## License

MIT