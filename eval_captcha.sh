#!/usr/bin/env bash
set -euo pipefail

# Portable HLL batch-evaluation example.
# Before running, copy config.yaml.example to config.yaml and fill in adb_path
# plus model API credentials, or export OPENAI_API_URL and OPENAI_API_KEY.
#
# Example:
#   HLL_CONFIG=config.yaml bash eval_captcha.sh gpt-4o

MODEL="${1:-gpt-4o}"
CONFIG_PATH="${HLL_CONFIG:-config.yaml}"
OUTPUT_DIR="${OUTPUT_DIR:-eval_outputs/hll_repro_demo}"

python run_captcha_eval.py \
  --config "$CONFIG_PATH" \
  --models "$MODEL" \
  --captcha-types text slider_real puzzle_real image_grid missing_piece pic_puzzle five_line click_icon click_real logic_arithmetic \
  --samples-per-type "${SAMPLES_PER_TYPE:-5}" \
  --max-steps "${MAX_STEPS:-15}" \
  --attempts "${ATTEMPTS:-1}" \
  --sample-timeout-sec "${SAMPLE_TIMEOUT_SEC:-1200}" \
  --difficulty "${DIFFICULTY:-normal}" \
  --distraction-level "${DISTRACTION_LEVEL:-0}" \
  --base-port "${BASE_PORT:-18080}" \
  --output-dir "$OUTPUT_DIR"
