# MINIMAL Daily Carousel Agent

Autonomous content agent for MINIMAL by BlackWolf.

Every run:

1. Reads the Product Bible and Brand Book from the Obsidian vault.
2. Uses Claude's built-in `web_search` to find today's news on business
   operations, CRM, SaaS pricing, AI automation, and tool consolidation.
3. Walks each promising story through the news→MINIMAL translation ladder
   (Brand Book §6.2). Skips stories that don't map.
4. Drafts 3 creative high-value carousels using the hook formulas in §4.3
   and middle-slide structures in §4.5.
5. Self-scores each draft against the §4.2 rubric (minimum 42/60, no
   dimension below 5). Rewrites anything that doesn't pass.
6. Saves the final carousels to the Obsidian vault as a dated Markdown
   file you review before posting.

## Setup

```bash
cd ~/Scripts/minimal-carousel-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Fill in `.env` (already created — just drop your `ANTHROPIC_API_KEY` in).

## Run

```bash
source .venv/bin/activate
python run.py
```

Output lands at `~/Desktop/my-second-brain/wiki/minimal/carousels/YYYY-MM-DD-carousels.md`.

## Files

- `run.py` — the agent (one-file entry point).
- `.env` — API keys and paths (gitignored).
- `.gitignore` — keeps secrets and venv out of git.

## Stack

- **Model:** Claude Opus 4.6 with adaptive thinking, max effort
- **Tools:** `web_search_20260209` (server-side) + `save_carousels` (custom)
- **Prompt cache:** Product Bible + Brand Book in a cached system block
- **Streaming:** 64K max output tokens
