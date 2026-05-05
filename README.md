# Brand Carousel Builder Agent

Autonomous content agent that generates branded Instagram/LinkedIn carousels from daily news.

Every run:

1. Reads your Product Bible and Brand Book from local files.
2. Uses Claude's built-in `web_search` to find today's news on business
   operations, CRM, SaaS pricing, AI automation, and tool consolidation.
3. Walks each promising story through a news→brand translation ladder
   (Brand Book §6.2). Skips stories that don't map.
4. Drafts 3 creative high-value carousels using configurable hook formulas
   and middle-slide structures.
5. Self-scores each draft against a creativity rubric (minimum 42/60, no
   dimension below 5). Rewrites anything that doesn't pass.
6. Saves the final carousels as a dated Markdown file for review before posting.

## Setup

```bash
cd brand-carousel-builder-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file with:

```env
ANTHROPIC_API_KEY=your_key_here
PRODUCT_BIBLE_PATH=/path/to/your/product-bible.md
BRAND_BOOK_PATH=/path/to/your/brand-book.md
CAROUSEL_OUTPUT_DIR=/path/to/output/directory
BRAND_NAME=YourBrand
CAROUSELS_PER_RUN=3
```

## Run

```bash
source .venv/bin/activate
python run.py
```

Output lands at `CAROUSEL_OUTPUT_DIR/YYYY-MM-DD-carousels.md`.

## Files

- `run.py` — the agent (one-file entry point).
- `run-cc.sh` — alternative launcher using Claude Code headless mode (no API credits needed with Claude Max).
- `render_carousel.py` — renders carousel markdown to 1080x1350 PNGs via headless Chromium.
- `.env` — API keys and paths (gitignored).

## Stack

- **Model:** Claude Opus 4.6 with adaptive thinking, max effort
- **Tools:** `web_search_20260209` (server-side) + `save_carousels` (custom)
- **Prompt cache:** Product Bible + Brand Book in a cached system block
- **Streaming:** 64K max output tokens
