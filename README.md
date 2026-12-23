# SVWB Deck Architect

Local-first AI deckbuilder, Rotation card explorer, collection tracker, and hypergeometric OTK calculator for **Shadowverse: Worlds Beyond**.

## Features

- Syncs public card metadata directly from `shadowverse-wb.com` (`Lang: eng`) without touching game memory, local client files, or live match traffic.
- Supports offline JSON card pool imports and full SQLite persistence.
- Automatic Rotation window tracking (Basic + latest 6 expansions) with manual set-ID override support.
- Visual card catalog filtered by Class, Expansion, Cost, Type, Rarity, Keyword, Ownership, and full-text search.
- Collection Vault with `0–3` ownership tracking plus JSON backup export/import.
- Deterministic deck validator enforcing SV:WB rules (40 cards, max 3 copies by name, class + Neutral legality, Rotation legality, official vial crafting costs: 50 / 90 / 750 / 3500).
- OTK Probability Lab supporting exact hypergeometric inclusion-exclusion math and seeded SV:WB 4-card single-redraw mulligan simulation.
- Multi-provider AI Deck Architect supporting Prompt Pack export (zero API cost), Google Gemini, OpenAI / OpenAI-compatible endpoints, Anthropic Claude, and local Ollama.

## Quick Start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install fastapi uvicorn httpx pydantic python-dotenv
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser and click **Sync Official**.

## License

MIT