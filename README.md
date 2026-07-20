# The Split Report — Cross-Engine AI Visibility

Built solo in ~8 hours for Profound's first Marketing Engineering Hackathon (NYC, 2026).

![Split map — absence rate by engine × topic](Screenshot/1.png)

## The idea

The industry treats AI visibility as one aggregated score. That's a blind spot.

Each AI engine (Perplexity, Gemini, Copilot, ChatGPT…) crawls differently and trusts
different sources — so the *same brand* shows up as a *completely different brand*
depending on which AI you ask. I call it the brand's "personality split" across engines.

**The finding:** ChatGPT is absent in 79% of Perplexity answers, but only 22% on Gemini —
a 3.5× split. And it's not one brand's problem: Perplexity is a "black hole" for almost
every brand tested (77–86% absence). Nobody manages this split today.

## What it does

A multi-step pipeline with three parts:

1. **Cross-engine split map** — scans 6,299 real AI answers, computes absence rate by
   engine × topic, and renders a heatmap showing exactly where a brand goes invisible.
2. **Diagnosis + engine-shaped remedy** — for the worst gaps, concurrent LLM calls diagnose
   *why* the brand lost and generate ready-to-publish content tailored to that engine's
   preferences.
3. **Quality guardrail** — every generated output passes an automated validation check
   (rejects malformed / too-short / empty results) so it never ships generic slop.

It also connects live to the Profound Reports API.

![Action plan — prioritized, ready-to-publish fixes per engine](Screenshot/2.png)

## Tech stack

Python (async multi-provider LLM pipeline), OpenAI API, React frontend, Profound REST API.

## Run it

```bash
cd code
pip install -r requirements.txt

# Analyze one brand
OPENAI_API_KEY=sk-... python -m engine.aeo_warroom profound_raw_data.json \
    --brand ChatGPT --aliases "chatgpt" --top-gaps 40 --provider openai

# Analyze all brands into one file for the dashboard
OPENAI_API_KEY=sk-... python -m engine.run_all_brands profound_raw_data.json \
    --provider openai --top-gaps 40
```

## View the dashboard

This repo ships with pre-generated results (`code/frontend/all_brands.json`), so you can
skip straight to this step to preview it — no pipeline run or API key needed:

```bash
cd code/frontend
python -m http.server 8080
# open http://localhost:8080
```

If you regenerated `all_brands.json` in the previous step, copy it in first:

```bash
cp code/all_brands.json code/frontend/
```

The dashboard reads local `all_brands.json` — no live API needed. Set `USE_MOCK=false`
in `index.html` to use real data (or leave it `true` to preview with sample data).

## Note

Built as a hackathon prototype. Raw competition data is not included in this repo.
