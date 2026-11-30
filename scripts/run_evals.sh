#!/usr/bin/env bash
# Runs every configuration in RESULTS.md, one llama.cpp server per model, on CPU.
# Usage: MODELS_DIR=models bash scripts/run_evals.sh
set -u
MODELS_DIR=${MODELS_DIR:-models}
THREADS=${THREADS:-4}
PORT=8080

serve() {  # $1 = gguf path, $2 = alias
  python -m llama_cpp.server --model "$1" --model_alias "$2" --n_ctx 8192 --n_threads "$THREADS" --port $PORT \
    > ".server-$2.log" 2>&1 &
  SERVER=$!
  until curl -s "localhost:$PORT/v1/models" > /dev/null; do sleep 1; done
}
stop() { kill $SERVER; wait $SERVER 2>/dev/null; }

run() {  # $1 = label, rest = flags
  local label=$1; shift
  if [ -f "results/$label/summary.json" ]; then echo "skip $label"; return; fi
  echo "== $label"
  python -m stepwise eval --label "$label" --base-url "http://127.0.0.1:$PORT/v1" "$@" | tail -n +1 > "results/$label.log"
}

mkdir -p results
serve "$MODELS_DIR/Qwen3-1.7B-Q4_K_M.gguf" qwen3-1.7b
run qwen3-1.7b_constrained+repair --model qwen3-1.7b --no-think
run qwen3-1.7b_prompt-only        --model qwen3-1.7b --no-think --no-json-mode --no-repair
run qwen3-1.7b_constrained        --model qwen3-1.7b --no-think --no-repair
run qwen3-1.7b_prompt+repair      --model qwen3-1.7b --no-think --no-json-mode
# v2: loop guard + last-step nudge (added after the failure analysis showed looping)
run qwen3-1.7b_constrained+repair+guards --model qwen3-1.7b --no-think --loop-guard --last-step-nudge
stop

serve "$MODELS_DIR/Qwen3-0.6B-Q4_K_M.gguf" qwen3-0.6b
run qwen3-0.6b_constrained+repair --model qwen3-0.6b --no-think
run qwen3-0.6b_constrained+repair+guards --model qwen3-0.6b --no-think --loop-guard --last-step-nudge
stop

serve "$MODELS_DIR/qwen2.5-3b-instruct-q4_k_m.gguf" qwen2.5-3b
run qwen2.5-3b_constrained+repair --model qwen2.5-3b
stop
echo done
