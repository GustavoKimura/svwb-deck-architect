# SVWB Deck Architect

Local-first AI Rotation deckbuilder and combo/OTK calculator for **Shadowverse: Worlds Beyond**.

## Features

- Automatically syncs the official **Rotation** card pool and linked Tokens, Crests, and Faiths from `shadowverse-wb.com` on page load.
- AI Deck Architect supporting copy-ready Prompt Packs (zero API cost), Google Gemini, OpenAI / OpenAI-compatible endpoints, Anthropic Claude, local Ollama, and external AI JSON validation.
- Strict Rotation deck validator enforcing official SV:WB rules (40 cards, max 3 copies by card name, class + Neutral legality, Rotation legality).
- Deck Studio with saved Rotation decks, interactive card inspection, Rotation card picker, PP curve visualization, and text/JSON import & export.
- OTK Odds Lab with exact hypergeometric inclusion-exclusion math and seeded SV:WB 4-card single-redraw mulligan simulation.

## Quick Start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install fastapi uvicorn httpx pydantic python-dotenv
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser. The Rotation card pool syncs automatically on load.

## License

MIT