# The Persona Gap — Cross-Engine Visibility Split

Profound Hackathon 2026 submission.

## TL;DR

Same brand, different persona in every AI engine. Real data from this run:

> **ChatGPT is absent from 79% of Perplexity answers, but only 22% of Google Gemini answers — a 3.5x gap.**

Profound gives you one visibility score. This tool breaks that score apart into a **platform × topic heatmap**, diagnoses *why* the brand is missing in each cell, and drafts a fix tailored to that engine's citation habits.

## What it does

1. **Split map** — absence rate per platform × topic, so you can see exactly where a brand disappears instead of one blended score.
2. **Diagnosis + engine-specific remedy** — an LLM explains why the brand was skipped in a given cell (engine trait, who won instead) and drafts content aimed at that engine's preferences.
3. **Quality guardrail** — filters out diagnoses that are too short or low-confidence before they reach the dashboard.
4. **Multi-brand dashboard** — one static frontend, switch between 8 brands' heatmaps with a button.

## Quick start

The dashboard already ships with real results (`code/v3/aeo-warroom/frontend/all_brands.json`), so you can preview it immediately:

```bash
cd code/v3/aeo-warroom/frontend
python -m http.server 8080
# open http://localhost:8080
```

### Regenerate results from your own Profound export

```bash
cd code/v3/aeo-warroom
pip install -r requirements.txt

export OPENAI_API_KEY=sk-...        # or ANTHROPIC_API_KEY / GEMINI_API_KEY
python -m engine.aeo_warroom your_profound_export.json \
    --brand ChatGPT --aliases "chatgpt,gpt,openai" --top-gaps 60 --provider openai
```

This writes `warroom_results.json`. To run all 8 brands at once into a single file the dashboard can switch between:

```bash
python -m engine.run_all_brands your_profound_export.json --provider openai --top-gaps 50
cp all_brands.json frontend/
```

Brand aliases live in `engine/run_all_brands.py` (`BRANDS`) — adjust them to match how your export names each brand.

### Live Profound API pull (optional)

`test_api.py` / `live_demo.py` call the Profound API directly to confirm the connection during a demo. Both read the key from an env var only:

```bash
export PROFOUND_API_KEY=your_own_key
python test_api.py
```

## Project structure

```
code/v3/aeo-warroom/
├── engine/
│   ├── profound.py        # Profound API client
│   ├── llm.py              # Claude / OpenAI / Gemini diagnosis backend
│   ├── aeo_warroom.py       # single-brand analysis pipeline
│   ├── run_all_brands.py    # multi-brand batch pipeline
│   └── scrape.py
├── frontend/
│   ├── index.html           # dashboard (no build step, static)
│   └── all_brands.json      # pre-generated results (8 brands)
├── test_api.py / live_demo.py
└── requirements.txt
```

## Submission

Full writeup: [`Submission/Final_Submission/Nichole_Jin_The Persona Gap_Profound Hackathon Submission.pdf`](Submission/Final_Submission/Nichole_Jin_The%20Persona%20Gap_Profound%20Hackathon%20Submission.pdf)
