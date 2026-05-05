#!/usr/bin/env python3
"""Render one carousel (English slides only) to 1080x1350 PNGs.

Reads the daily carousels Markdown file, extracts the requested carousel's
English slides, renders each to a brand-perfect PNG using a local HTML
template + headless Chromium, and writes them to a folder in the vault.

No Canva, no Placid, no third-party API. Free.

Usage:
    python render_carousel.py                # default: today's file, carousel 2
    python render_carousel.py --carousel 1   # carousel 1 instead
    python render_carousel.py --date 2026-04-16 --carousel 3
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

CAROUSELS_ROOT = Path(
    "/Users/Zlatismac/Desktop/my-second-brain/wiki/minimal/carousels"
)

NUMBER_RE = re.compile(
    r"\b([\$€]?\d+(?:[.,]\d+)?(?:\s*[%KMBkmb])?(?:[-–]\d+(?:[.,]\d+)?(?:\s*[%KMBkmb])?)?)"
)


HTML_TEMPLATE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=Montserrat:wght@500;700;800;900&display=swap" rel="stylesheet">
<style>
  :root {
    --bg: #0A0A0A;
    --bg-deep: #050510;
    --surface: #16161F;
    --border: #262626;
    --orange: #FF6B00;
    --orange-glow: rgba(255, 107, 0, 0.12);
    --white: #FFFFFF;
    --gray: #A3A3A3;
    --muted: #737373;
  }
  html, body { margin: 0; padding: 0; background: var(--bg); }
  * { box-sizing: border-box; -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }

  .slide {
    width: 1080px;
    height: 1350px;
    position: relative;
    padding: 96px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    background: var(--bg);
    font-family: 'Inter', sans-serif;
    color: var(--white);
    overflow: hidden;
  }

  /* Subtle top-left orange accent glow for visual depth */
  .slide::before {
    content: "";
    position: absolute;
    top: -200px;
    left: -200px;
    width: 600px;
    height: 600px;
    background: radial-gradient(circle, var(--orange-glow) 0%, transparent 60%);
    pointer-events: none;
  }

  .top-bar {
    position: absolute;
    top: 96px;
    left: 96px;
    right: 96px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    z-index: 2;
  }

  .slide-number {
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    font-size: 22px;
    color: var(--muted);
    letter-spacing: 0.08em;
  }

  .role-label {
    font-family: 'Inter', sans-serif;
    font-weight: 800;
    font-size: 22px;
    color: var(--orange);
    text-transform: uppercase;
    letter-spacing: 0.14em;
  }

  .text-wrap {
    position: relative;
    z-index: 2;
    width: 100%;
    max-width: 888px;
    margin-top: auto;
    margin-bottom: auto;
    padding: 48px 0;
  }

  .brand-mark {
    position: absolute;
    bottom: 96px;
    left: 96px;
    font-family: 'Inter', sans-serif;
    font-weight: 900;
    font-size: 28px;
    color: var(--orange);
    letter-spacing: 0.12em;
    z-index: 2;
  }

  .link-hint {
    position: absolute;
    bottom: 96px;
    right: 96px;
    font-family: 'Inter', sans-serif;
    font-weight: 500;
    font-size: 20px;
    color: var(--muted);
    letter-spacing: 0.04em;
    z-index: 2;
  }

  /* Variant: HOOK */
  .slide--hook .text {
    font-family: 'Montserrat', sans-serif;
    font-weight: 900;
    font-size: 84px;
    line-height: 0.98;
    letter-spacing: -0.035em;
    color: var(--white);
  }

  /* Variant: CONTENT */
  .slide--content .text {
    font-family: 'Inter', sans-serif;
    font-weight: 500;
    font-size: 44px;
    line-height: 1.32;
    letter-spacing: -0.005em;
    color: var(--white);
  }

  /* Variant: CTA */
  .slide--cta .text {
    font-family: 'Montserrat', sans-serif;
    font-weight: 900;
    font-size: 72px;
    line-height: 1.04;
    letter-spacing: -0.025em;
    color: var(--white);
  }

  .accent { color: var(--orange); }
</style>
</head>
<body>
  <div class="slide slide--__ROLE__">
    <div class="top-bar">
      <div class="slide-number">__NUM__</div>
      <div class="role-label">__ROLE_LABEL__</div>
    </div>
    <div class="text-wrap">
      <div class="text">__TEXT__</div>
    </div>
    <div class="brand-mark">MINIMAL</div>
    <div class="link-hint">blackwolfsec.io</div>
  </div>
</body>
</html>
"""


def parse_carousel(md_text: str, carousel_num: int, language: str = "English") -> list[tuple[str, str]]:
    """Extract (role, text) tuples for the given carousel + language.

    Returns a list like [("HOOK", "..."), ("CONTENT", "..."), ..., ("CTA", "...")].
    """
    pattern = rf"## Carousel {carousel_num} — .*?(?=\n## Carousel|\Z)"
    m = re.search(pattern, md_text, re.DOTALL)
    if not m:
        raise ValueError(f"Carousel {carousel_num} not found in markdown")
    section = m.group(0)

    lang_pattern = rf"### Slides — {language}\s*\n(.*?)(?=\n### |\n---|\Z)"
    m = re.search(lang_pattern, section, re.DOTALL)
    if not m:
        raise ValueError(f"'{language}' slides not found in Carousel {carousel_num}")
    slides_block = m.group(1)

    slides: list[tuple[str, str]] = []
    raw_items = re.split(r"\n(?=-\s+\*\*)", slides_block.strip())
    for raw in raw_items:
        bm = re.match(r"-\s+\*\*([A-Z]+)\*\*\s+—\s+(.+)", raw.strip(), re.DOTALL)
        if not bm:
            continue
        role = bm.group(1).strip()
        text = bm.group(2).strip()
        text = re.sub(r"\s+", " ", text)  # collapse newlines
        slides.append((role, text))
    return slides


def render_text(raw: str) -> str:
    """HTML-escape and wrap numeric tokens in accent spans."""
    escaped = html.escape(raw, quote=False)
    return NUMBER_RE.sub(r'<span class="accent">\1</span>', escaped)


def build_html(role: str, text: str, index: int, total: int) -> str:
    return (
        HTML_TEMPLATE
        .replace("__ROLE__", role.lower())
        .replace("__ROLE_LABEL__", role)
        .replace("__NUM__", f"{index:02d} / {total:02d}")
        .replace("__TEXT__", render_text(text))
    )


def render_one_carousel(page, slides: list[tuple[str, str]], out_dir: Path) -> None:
    """Render every slide in one carousel to PNG using the given Playwright page."""
    total = len(slides)
    for i, (role, text) in enumerate(slides, start=1):
        html_content = build_html(role, text, i, total)
        page.set_content(html_content, wait_until="networkidle")
        page.wait_for_timeout(600)  # beat for font rendering
        out_path = out_dir / f"slide-{i:02d}-{role.lower()}.png"
        page.screenshot(
            path=str(out_path),
            full_page=False,
            omit_background=False,
            clip={"x": 0, "y": 0, "width": 1080, "height": 1350},
        )
        size_kb = out_path.stat().st_size // 1024
        print(f"    ✓ slide {i:02d}/{total:02d}  [{role}]  →  {out_path.name}  ({size_kb} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date",
        default=dt.date.today().isoformat(),
        help="YYYY-MM-DD of the carousel file (default: today)",
    )
    parser.add_argument(
        "--carousel",
        default="2",
        help="Which carousel: '1', '2', '3', or 'all'. Default: 2",
    )
    parser.add_argument(
        "--language",
        default="English",
        help="Language sub-section to render. Default: English",
    )
    args = parser.parse_args()

    md_file = CAROUSELS_ROOT / f"{args.date}-carousels.md"
    if not md_file.exists():
        sys.exit(f"Markdown file not found: {md_file}")

    md_text = md_file.read_text(encoding="utf-8")

    if args.carousel.lower() == "all":
        carousel_nums = [1, 2, 3]
    else:
        try:
            carousel_nums = [int(args.carousel)]
        except ValueError:
            sys.exit(f"Invalid --carousel value: {args.carousel!r}. Use 1, 2, 3, or 'all'.")

    print(f"Source:    {md_file}")
    print(f"Language:  {args.language}")
    print(f"Carousels: {carousel_nums}")
    print()

    any_rendered = False
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1080, "height": 1350},
            device_scale_factor=1,
        )
        page = context.new_page()
        for n in carousel_nums:
            try:
                slides = parse_carousel(md_text, n, args.language)
            except ValueError as exc:
                print(f"[!] Skipping carousel {n}: {exc}")
                continue
            if not slides:
                print(f"[!] Carousel {n}: zero slides parsed, skipping")
                continue
            out_dir = CAROUSELS_ROOT / f"{args.date}-carousel-{n}"
            out_dir.mkdir(parents=True, exist_ok=True)
            print(f"Carousel {n} → {out_dir}  ({len(slides)} slides)")
            render_one_carousel(page, slides, out_dir)
            any_rendered = True
            print()
        browser.close()

    if not any_rendered:
        sys.exit("No carousels rendered — check the markdown source.")
    print("✓ Done.")


if __name__ == "__main__":
    main()
