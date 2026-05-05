#!/usr/bin/env bash
#
# MINIMAL Daily Carousel Agent — Claude Code (headless) launcher.
#
# Runs the `minimal-carousel-agent` skill via Claude Code's non-interactive
# print mode. Because Claude Code is covered by the Claude Max subscription,
# this path does NOT burn Anthropic API credits — unlike the Python version
# at ./run.py which hits the API directly.
#
# Usage:
#   ./run-cc.sh                 # run today's batch and log to /tmp
#   ./run-cc.sh --verbose       # also stream Claude's output to the terminal
#
# For cron:
#   0 8 * * *  /Users/Zlatismac/Scripts/minimal-carousel-agent/run-cc.sh >> /tmp/minimal-carousel-cc-cron.log 2>&1
#
set -euo pipefail

TODAY="$(date +%Y-%m-%d)"
LOG_FILE="/tmp/minimal-carousel-cc-${TODAY}.log"
OUTPUT_FILE="/Users/Zlatismac/Desktop/my-second-brain/wiki/minimal/carousels/${TODAY}-carousels.md"

VERBOSE=0
if [[ "${1:-}" == "--verbose" || "${1:-}" == "-v" ]]; then
  VERBOSE=1
fi

# The prompt tells Claude Code to find and follow the skill. Claude Code
# auto-loads matching skills from ~/.claude/skills/ based on the prompt
# description, so naming the skill explicitly here is the reliable path.
PROMPT="Run the minimal-carousel-agent skill to generate today's 3 MINIMAL carousels. Today is ${TODAY}. Follow the SKILL.md at ~/.claude/skills/minimal-carousel-agent/SKILL.md exactly — every hard rule in §2, the output format in §4. Save the final file to ${OUTPUT_FILE}. When done, report the path and a one-line summary of each carousel, then stop."

echo "=== MINIMAL Carousel Agent (Claude Code) — ${TODAY} ===" | tee -a "${LOG_FILE}"
echo "Output target: ${OUTPUT_FILE}" | tee -a "${LOG_FILE}"
echo "Log file:      ${LOG_FILE}" | tee -a "${LOG_FILE}"
echo "Start:         $(date -Iseconds)" | tee -a "${LOG_FILE}"
echo "" | tee -a "${LOG_FILE}"

# --print / -p : non-interactive, one-shot
# --permission-mode bypassPermissions : auto-approve file writes and tool use
#   (this is a trusted local skill, not user-facing)
# Let Claude Code pick its own allowed tools from the skill context.
CLAUDE_FLAGS=(
  -p
  --permission-mode bypassPermissions
  --effort high
)

if [[ "${VERBOSE}" -eq 1 ]]; then
  claude "${CLAUDE_FLAGS[@]}" "${PROMPT}" 2>&1 | tee -a "${LOG_FILE}"
else
  claude "${CLAUDE_FLAGS[@]}" "${PROMPT}" >> "${LOG_FILE}" 2>&1
fi

echo "" | tee -a "${LOG_FILE}"
echo "End: $(date -Iseconds)" | tee -a "${LOG_FILE}"

if [[ -f "${OUTPUT_FILE}" ]]; then
  echo "" | tee -a "${LOG_FILE}"
  echo "✓ Carousels saved: ${OUTPUT_FILE}" | tee -a "${LOG_FILE}"
  echo "  Size: $(wc -c < "${OUTPUT_FILE}") bytes" | tee -a "${LOG_FILE}"
else
  echo "" | tee -a "${LOG_FILE}"
  echo "✗ Expected output file not found: ${OUTPUT_FILE}" | tee -a "${LOG_FILE}"
  echo "  Check the log above for what Claude Code actually did." | tee -a "${LOG_FILE}"
  exit 1
fi

# --- post-processing: render every carousel to 1080x1350 PNGs ---------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RENDERER="${SCRIPT_DIR}/render_carousel.py"
VENV_PY="${SCRIPT_DIR}/.venv/bin/python"

if [[ -f "${RENDERER}" && -x "${VENV_PY}" ]]; then
  echo "" | tee -a "${LOG_FILE}"
  echo "--- rendering PNGs ---" | tee -a "${LOG_FILE}"
  if "${VENV_PY}" "${RENDERER}" --date "${TODAY}" --carousel all --language English >> "${LOG_FILE}" 2>&1; then
    echo "✓ PNGs rendered under ${SCRIPT_DIR%/minimal-carousel-agent}/../Desktop/my-second-brain/wiki/minimal/carousels/${TODAY}-carousel-{1,2,3}/" | tee -a "${LOG_FILE}"
  else
    echo "[!] PNG render step failed — see log above. Markdown file is still saved." | tee -a "${LOG_FILE}"
  fi
else
  echo "[!] Skipping PNG render: renderer or venv python not found." | tee -a "${LOG_FILE}"
fi
