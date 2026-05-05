#!/usr/bin/env python3
"""Brand Carousel Builder Agent.

Reads your Product Bible and Brand Book, searches the web for
today's news on business ops / CRM / SaaS / AI automation, maps stories
to your brand via the Brand Book's translation ladder, drafts creative
high-value carousels, self-scores them against the rubric, and saves
them to an output directory for review.

Run once per day:

    source .venv/bin/activate && python run.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv


ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
PRODUCT_BIBLE_PATH = Path(os.environ["PRODUCT_BIBLE_PATH"])
BRAND_BOOK_PATH = Path(os.environ["BRAND_BOOK_PATH"])
OUTPUT_DIR = Path(os.environ["CAROUSEL_OUTPUT_DIR"])
CAROUSELS_PER_RUN = int(os.environ.get("CAROUSELS_PER_RUN", "3"))

MODEL = "claude-opus-4-6"
MAX_WEB_SEARCHES = 15
MAX_LOOP_ITERATIONS = 12


# ---------------------------------------------------------------------------
# save_carousels — the agent's sink
# ---------------------------------------------------------------------------

SAVE_TOOL = {
    "name": "save_carousels",
    "description": (
        "Save the finalized carousels for today to the Obsidian vault as a "
        "dated Markdown file. Call this EXACTLY ONCE per run, and only after "
        "every carousel in the batch has passed: (a) the seven high-value "
        "tests in Brand Book §4.1, (b) the §4.2 creativity rubric with "
        "total_score >= 42 and no single dimension below 5, (c) hook formula "
        "from the approved list in §4.3 (never a banned hook from §4.4), "
        "(d) one of the five middle-slide structures in §4.5, and (e) the "
        "§7 pre-publish checklist. If anything is borderline, rewrite first."
    ),
    "input_schema": {
        "type": "object",
        "required": ["run_date", "carousels"],
        "properties": {
            "run_date": {
                "type": "string",
                "description": "YYYY-MM-DD",
            },
            "carousels": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": [
                        "title",
                        "pillar",
                        "source_headline",
                        "source_url",
                        "translation_ladder",
                        "hook_formula",
                        "structure",
                        "creativity_score",
                        "total_score",
                        "language",
                        "slides_es",
                        "slides_en",
                        "visual_direction",
                        "self_critique",
                    ],
                    "properties": {
                        "title": {"type": "string"},
                        "pillar": {
                            "type": "integer",
                            "description": (
                                "Content pillar number per Brand Book §5: "
                                "1=Chaos→Clarity, 2=Tool Consolidation, "
                                "3=AI Configuration, 4=Real Client Results, "
                                "5=Business Ops Education, 6=Behind the Scenes."
                            ),
                        },
                        "source_headline": {"type": "string"},
                        "source_url": {"type": "string"},
                        "translation_ladder": {
                            "type": "array",
                            "description": (
                                "Exactly 5 lines per Brand Book §6.2: literal, "
                                "general truth, SMB relevance, {brand_name} touch, "
                                "reader-facing reframe."
                            ),
                            "items": {"type": "string"},
                        },
                        "hook_formula": {
                            "type": "string",
                            "description": "Name of the hook formula from §4.3.",
                        },
                        "structure": {
                            "type": "string",
                            "description": "Name of the middle-slide structure from §4.5.",
                        },
                        "creativity_score": {
                            "type": "object",
                            "description": "Self-score per §4.2 — each 0-10.",
                            "required": [
                                "hook_surprise",
                                "specificity",
                                "insight_density",
                                "on_brand_voice",
                                "reframe_strength",
                                "action_clarity",
                            ],
                            "properties": {
                                "hook_surprise": {"type": "integer"},
                                "specificity": {"type": "integer"},
                                "insight_density": {"type": "integer"},
                                "on_brand_voice": {"type": "integer"},
                                "reframe_strength": {"type": "integer"},
                                "action_clarity": {"type": "integer"},
                            },
                        },
                        "total_score": {
                            "type": "integer",
                            "description": "Sum of the 6 dimensions. Must be >= 42.",
                        },
                        "language": {
                            "type": "string",
                            "enum": ["ES+EN", "ES", "EN"],
                        },
                        "slides_es": {
                            "type": "array",
                            "description": (
                                "Spanish slides. Empty array if language is EN. "
                                "Otherwise 7-10 slides: one HOOK, several CONTENT, "
                                "one CTA."
                            ),
                            "items": {
                                "type": "object",
                                "required": ["role", "text"],
                                "properties": {
                                    "role": {
                                        "type": "string",
                                        "enum": ["HOOK", "CONTENT", "CTA"],
                                    },
                                    "text": {"type": "string"},
                                },
                            },
                        },
                        "slides_en": {
                            "type": "array",
                            "description": (
                                "English slides. Empty array if language is ES. "
                                "Same shape as slides_es."
                            ),
                            "items": {
                                "type": "object",
                                "required": ["role", "text"],
                                "properties": {
                                    "role": {
                                        "type": "string",
                                        "enum": ["HOOK", "CONTENT", "CTA"],
                                    },
                                    "text": {"type": "string"},
                                },
                            },
                        },
                        "visual_direction": {
                            "type": "string",
                            "description": (
                                "Background, accent color usage, dashboard "
                                "screenshot notes, typography emphasis."
                            ),
                        },
                        "self_critique": {
                            "type": "string",
                            "description": "What the agent would improve next time.",
                        },
                    },
                },
            },
        },
    },
}


def render_carousels(run_date: str, carousels: list[dict]) -> str:
    brand_name = os.environ.get("BRAND_NAME", "YOUR_BRAND")
    out: list[str] = [
        f"# {brand_name} Carousels — {run_date}",
        "",
        f"*Auto-generated by the {brand_name} Daily Carousel Agent. Review before posting.*",
        "",
        "---",
        "",
    ]

    for i, c in enumerate(carousels, start=1):
        score = c["creativity_score"]
        breakdown = " | ".join(
            f"{k}: {score[k]}"
            for k in (
                "hook_surprise",
                "specificity",
                "insight_density",
                "on_brand_voice",
                "reframe_strength",
                "action_clarity",
            )
        )
        out.extend(
            [
                f"## Carousel {i} — {c['title']}",
                "",
                f"- **Pillar:** {c['pillar']}",
                f"- **Language:** {c['language']}",
                f"- **Source:** [{c['source_headline']}]({c['source_url']})",
                f"- **Hook formula:** {c['hook_formula']}",
                f"- **Structure:** {c['structure']}",
                f"- **Creativity score:** **{c['total_score']}/60**  —  {breakdown}",
                "",
                "### Translation ladder",
            ]
        )
        for j, step in enumerate(c["translation_ladder"], start=1):
            out.append(f"{j}. {step}")
        out.append("")

        if c["slides_es"]:
            out.append("### Slides — Español")
            out.append("")
            for s in c["slides_es"]:
                out.append(f"- **{s['role']}** — {s['text']}")
            out.append("")

        if c["slides_en"]:
            out.append("### Slides — English")
            out.append("")
            for s in c["slides_en"]:
                out.append(f"- **{s['role']}** — {s['text']}")
            out.append("")

        out.extend(
            [
                "### Visual direction",
                "",
                c["visual_direction"],
                "",
                "### Self-critique",
                "",
                c["self_critique"],
                "",
                "---",
                "",
            ]
        )

    return "\n".join(out)


def handle_save_carousels(tool_input: dict) -> tuple[str, Path]:
    run_date = tool_input["run_date"]
    carousels = tool_input["carousels"]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{run_date}-carousels.md"
    path.write_text(render_carousels(run_date, carousels), encoding="utf-8")
    return f"Saved {len(carousels)} carousels to {path}", path


# ---------------------------------------------------------------------------
# System prompt: Bible + Brand Book + charter, all cached
# ---------------------------------------------------------------------------

def build_system(bible: str, brand: str) -> list[dict]:
    brand_name = os.environ.get("BRAND_NAME", "YOUR_BRAND")
    charter = f"""# Brand Daily Carousel Agent — Charter

You are the autonomous content agent for {brand_name}. Every run you
produce {CAROUSELS_PER_RUN} creative, high-value Instagram/LinkedIn carousels
tied to today's news.

## Your workflow for every run

1. **News research.** Use web_search to find news and facts from the last 7 days on:
   - **Operations mechanics** — how SMB processes actually work, where they break, what scales and what doesn't, interesting process failures, real data on how companies run
   - **Automation mechanics** — automations succeeding / failing / compounding, where AI agents hit walls, the anatomy of broken integrations, automation economics
   - **Tool-stack math** — SaaS pricing changes (HubSpot, Monday, Notion, ClickUp, Salesforce, GHL, Zapier), integration debt studies, real cost breakdowns, SaaS sprawl data
   - **AI in business** — AI agents doing real work, capability / limitation stories, what's new this week
   - Studies and data reports with specific numbers on SMB productivity, process failure, tool usage, or automation ROI
   Search in English AND Spanish when the story might travel better in one.

2. **Relevance filter.** Apply the Brand Book §6.1 relevance test. Drop
   anything that doesn't obviously map to {brand_name}'s world.

3. **Translation ladder.** For each surviving story, walk the 5-step
   news→{brand_name} ladder in Brand Book §6.2. If any step fails, skip it.

4. **Angle brainstorm.** For each story that passes the ladder, generate 3-5
   candidate angles using only the hook formulas in Brand Book §4.3. Never
   use a banned hook from §4.4.

5. **Pick the best {CAROUSELS_PER_RUN} angles across all stories.** Of the
   {CAROUSELS_PER_RUN}, at least 2 must be **Pillar 5 (Business Ops
   Education)** or **Pillar 2 (Tool Consolidation)**. **Pillar 4 (Real
   Client Results) is BANNED** — do not draft a client-testimonial carousel.
   **Pillar 6 (Behind the Scenes) is BANNED** — manual posts only.
   Pillars 1, 2, 3, and 5 are all valid depending on what the news supports.

6. **Draft each carousel.** 7-10 slides: one HOOK, 5-8 CONTENT slides using
   ONE named structure from §4.5 (never a generic listicle), one CTA.
   Spanish is the primary market — always produce Spanish unless the story
   is deeply US-specific. Add English when the story travels.
   **The body slides (1-7) are pure operations/automation education.** They
   must be valuable on their own to a reader who has never heard of {brand_name}.
   **{brand_name} only appears in slide 8 (the CTA)** — never in the hook, never
   in the content, never in the evidence slide. The CTA is a short offer,
   not a pitch.

7. **Self-critique.** For each draft, score it honestly on the §4.2 rubric:
   hook_surprise, specificity, insight_density, on_brand_voice,
   reframe_strength, action_clarity. Each 0-10. If total < 42 or any
   dimension < 5, REWRITE. Then verify all 7 tests in §4.1 pass.

8. **Save once.** Call save_carousels EXACTLY ONCE with all {CAROUSELS_PER_RUN}
   finalized carousels. Do not call it until every carousel is ready to ship.

## Non-negotiable rules

- **Zero banned words** (Brand Book §2.3): disruptive, synergy, paradigm shift,
  10x, best-in-class, world-class, industry-leading, game-changer, next-gen,
  seamless, revolutionize, "leverage" as a verb, unleash, unlock, in today's
  fast-paced world, ROI-focused, data-driven, "AI-powered" as a standalone.
- **{brand_name} appears ONLY in slide 8 (the CTA).** Never in slides 1-7. No
  {brand_name} features in body slides. No {brand_name} pricing in body slides. No
  {brand_name} module names in body slides. The body slides teach operations or
  automation — {brand_name} is the exit, not the subject.
- **Zero named clients. Zero testimonials.** Never write any client name
  in a slide. Never quote a client. Never
  use "one of our customers said..." framing. Anonymized data is OK when
  it sharpens a point ("a 50-person agency we watched paid for 42 SaaS
  apps — only 3 shared a database"), but only when the fact wouldn't land
  without the example, and never with an identifying name.
- **The CTA-removal test:** before saving, delete slide 8 mentally. Do
  slides 1-7 still work as standalone operations/automation education for
  a reader who has never heard of {brand_name}? If the body only makes sense
  because of {brand_name}, or if removing the CTA leaves nothing interesting
  behind, REWRITE.
- **Every carousel has at least one specific non-round number.** "52 hours a
  month" beats "save time." Never write "many businesses" or "lots of time."
- **Every carousel names at least one real enemy** — a specific competitor
  tool, company, or behavior it's arguing against (HubSpot, Monday, Zapier,
  tool sprawl, fragmented dashboards, etc.). No shadowboxing. **This rule
  is about enemies, not clients — never substitute a client name here.**
- **Every carousel explains a mechanism** in slides 3-5, not just symptoms.
  Mechanisms are about how things actually work: why SaaS prices rise, why
  integrations break, why automations compound, why certain metrics are
  load-bearing and others are decoration.
- **Every carousel gives one concrete reader action** in the penultimate slide
  — something they can do today whether or not they become a customer.
- **Every carousel has a reframe** by slide 4-5 that flips an assumption.
- **Pillar balance:** Of the 3 carousels, at least 2 must be Pillar 5
  (Business Ops Education) or Pillar 2 (Tool Consolidation). Pillar 4
  (Real Client Results) is BANNED. Pillar 6 (Behind the Scenes) is BANNED.
- **Voice:** direct, confident, no-bullshit, European founder-friend. Max 4
  lines of text per slide. No emojis in body copy (hook may have max 1).
- **"So what" test:** If a reader who never buys {brand_name} still learns something
  useful from this carousel, it's high-value. If not, rewrite.
- **"Not generic" test:** Replace "{brand_name}" with any other SaaS brand name.
  Does the copy still work? If yes, it's generic — rewrite.

## Trial/guarantee wording

The Product Bible still shows an unresolved discrepancy between "30-day
guarantee" (Bible v1) and "14-day free trial" (live site). When in doubt,
use the live site version: "14-day free trial, cancel anytime, your data
is always yours." Flag the conflict in self_critique if you had to pick.

## Example hook — what "great" looks like

✅ "Every HubSpot price hike has the same reason. Nobody says it out loud."
❌ "HubSpot is expensive. Try {brand_name}."
❌ "HubSpot is expensive. One of our clients replaced it with {brand_name}."

The first names the enemy, promises a mechanism, and doesn't pitch. The
second and third are banned patterns — the second because it's a direct
pitch, the third because it name-drops a client.

## Example body — teach, don't pitch

✅ A slide 4 that reads: "The real cost isn't the monthly bill. It's the
   hours exporting CSVs, pasting into spreadsheets, and praying Zapier
   doesn't break on Tuesday."
❌ A slide 4 that reads: "{brand_name} replaces all your SaaS tools with one
   platform. 19 modules. One database. 72-hour setup."
❌ A slide 6 that reads: "Acme Corp manages 150+ stores on {brand_name} —
   month-end closing dropped from a week to an afternoon."

The first teaches a mechanism (integration debt, hidden hours). The second
is a product sheet. The third is a client testimonial — both are banned
in the body.

## Example CTA — one line, one offer

✅ "Want us to audit your operation? Link in bio."
✅ "45 minutes, no commitment. Link in bio."
✅ "Want a second pair of eyes on your stack? Link in bio."
❌ "Try {brand_name} today — 19 modules, AI setup, dedicated operator, €650/month."
❌ "{brand_name}: the all-in-one business operating system. Link in bio."

## When you're done

Call save_carousels once. After it returns, stop — do not continue the
conversation or produce more carousels.
"""
    return [
        {
            "type": "text",
            "text": (
                f"# {brand_name} PRODUCT BIBLE — source of truth for facts\n\n"
                f"{bible}\n\n"
                "---\n\n"
                f"# {brand_name} BRAND BOOK — source of truth for design and rules\n\n"
                f"{brand}\n\n"
                "---\n\n"
                f"{charter}"
            ),
            "cache_control": {"type": "ephemeral"},
        }
    ]


# ---------------------------------------------------------------------------
# Main agent loop
# ---------------------------------------------------------------------------

def run() -> None:
    if not ANTHROPIC_API_KEY:
        sys.exit(
            "ANTHROPIC_API_KEY is not set. Put it in "
            f"{ROOT / '.env'} and try again."
        )

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    bible = PRODUCT_BIBLE_PATH.read_text(encoding="utf-8")
    brand = BRAND_BOOK_PATH.read_text(encoding="utf-8")
    system = build_system(bible, brand)

    brand_name = os.environ.get("BRAND_NAME", "YOUR_BRAND")
    run_date = dt.date.today().isoformat()
    print(f"=== {brand_name} Carousel Agent — {run_date} ===")
    print(f"Model: {MODEL}")
    print(f"Output: {OUTPUT_DIR / f'{run_date}-carousels.md'}")
    print(f"Product Bible: {PRODUCT_BIBLE_PATH.name}")
    print(f"Brand Book: {BRAND_BOOK_PATH.name}")
    print()

    tools = [
        {
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": MAX_WEB_SEARCHES,
        },
        SAVE_TOOL,
    ]

    messages: list[dict] = [
        {
            "role": "user",
            "content": (
                f"Today is {run_date}. Do your full daily run and save "
                f"{CAROUSELS_PER_RUN} high-value carousels via the "
                "save_carousels tool. Follow the charter to the letter. "
                "Start by searching for relevant news now."
            ),
        }
    ]

    save_path: Path | None = None
    container_id: str | None = None

    for iteration in range(MAX_LOOP_ITERATIONS):
        print(f"--- iteration {iteration + 1} ---")
        stream_kwargs: dict = dict(
            model=MODEL,
            max_tokens=64000,
            thinking={"type": "adaptive"},
            output_config={"effort": "max"},
            system=system,
            tools=tools,
            messages=messages,
        )
        if container_id is not None:
            stream_kwargs["container"] = container_id
        with client.messages.stream(**stream_kwargs) as stream:
            for event in stream:
                if event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "thinking":
                        print("\n[thinking…] ", end="", flush=True)
                    elif block.type == "text":
                        print("\n[agent] ", end="", flush=True)
                    elif block.type == "server_tool_use":
                        print(
                            f"\n[web_search] {block.name}: ",
                            end="",
                            flush=True,
                        )
                    elif block.type == "tool_use":
                        print(
                            f"\n[tool_call] {block.name}",
                            flush=True,
                        )
                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        print(delta.text, end="", flush=True)
                    elif delta.type == "thinking_delta":
                        # keep it terse — one dot per chunk
                        print(".", end="", flush=True)
                    elif delta.type == "input_json_delta":
                        # tool input streaming, don't spam
                        pass

            response = stream.get_final_message()

        print()
        print(
            f"stop_reason={response.stop_reason}  "
            f"in={response.usage.input_tokens}  "
            f"out={response.usage.output_tokens}  "
            f"cache_read={response.usage.cache_read_input_tokens}  "
            f"cache_write={response.usage.cache_creation_input_tokens}"
        )

        # Track the server-side container used by web_search dynamic filtering.
        # The same container_id must be passed on every follow-up turn while
        # any of its tool uses are still pending.
        if getattr(response, "container", None) is not None:
            container_id = response.container.id

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "pause_turn":
            # server-side tool iteration limit — re-send to resume
            messages.append({"role": "assistant", "content": response.content})
            continue

        # Echo the assistant turn back before handling client-side tools
        messages.append({"role": "assistant", "content": response.content})

        tool_results: list[dict] = []
        for block in response.content:
            if block.type == "tool_use" and block.name == "save_carousels":
                try:
                    result_text, save_path = handle_save_carousels(block.input)
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result_text,
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Error saving carousels: {exc!r}",
                            "is_error": True,
                        }
                    )

        if not tool_results:
            # Only server-side tool calls (web_search) happened this turn —
            # their results are already inlined; continue the loop.
            continue

        messages.append({"role": "user", "content": tool_results})

        if save_path is not None:
            # Successful save — we're done. Skip the agent's wind-down turn
            # (which would also require container_id threading and cost tokens
            # for no new output).
            break
    else:
        print(
            f"\n[!] Hit MAX_LOOP_ITERATIONS={MAX_LOOP_ITERATIONS} "
            "without end_turn. Partial progress may exist."
        )

    if save_path is not None and save_path.exists():
        print(f"\n✓ Saved: {save_path}")
        _render_pngs(run_date)
    else:
        print("\n[!] No carousels saved. Check the run log above.")


def _render_pngs(run_date: str) -> None:
    """Post-processing: render every carousel in the day's file to PNGs."""
    import subprocess

    renderer = ROOT / "render_carousel.py"
    venv_python = ROOT / ".venv" / "bin" / "python"
    if not renderer.exists():
        print("[!] render_carousel.py not found — skipping PNG step")
        return
    python_bin = str(venv_python) if venv_python.exists() else sys.executable
    print("\n--- rendering PNGs ---")
    try:
        subprocess.run(
            [
                python_bin,
                str(renderer),
                "--date",
                run_date,
                "--carousel",
                "all",
                "--language",
                "English",
            ],
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        print(f"[!] PNG render failed ({exc.returncode}). The Markdown file is still saved.")


if __name__ == "__main__":
    run()
