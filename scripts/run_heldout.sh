#!/usr/bin/env bash
# Held-out check: the 20 tasks in evals/heldout.jsonl, without and with the guards.
set -u
MODELS_DIR=${MODELS_DIR:-models}
python -m llama_cpp.server --model "$MODELS_DIR/Qwen3-1.7B-Q4_K_M.gguf" --model_alias qwen3-1.7b --n_ctx 8192 \
  --n_threads "${THREADS:-4}" --port 8080 > .server-heldout.log 2>&1 &
SERVER=$!
until curl -s localhost:8080/v1/models > /dev/null; do sleep 1; done
for cfg in "heldout_qwen3-1.7b_constrained+repair|" "heldout_qwen3-1.7b_constrained+repair+guards|--loop-guard --last-step-nudge"; do
  label=${cfg%%|*}; flags=${cfg#*|}
  [ -f "results_heldout/$label/summary.json" ] && continue
  # shellcheck disable=SC2086
  python -m stepwise eval --label "$label" --tasks evals/heldout.jsonl --out results_heldout --model qwen3-1.7b --no-think $flags > /dev/null
done
kill $SERVER
