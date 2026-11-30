import json
from pathlib import Path


def load(path, key):
    return {r[key]: r for r in map(json.loads, path.read_text().splitlines())}
data = {}
for suite, stem, dirname, prefix, first in [
    ("main", "tasks", "results", "", "multi-14"),
    ("heldout", "heldout", "results_heldout", "heldout_", "h-unanswerable-03"),
]:
    tasks = load(Path(f"evals/{stem}.jsonl"), "id")
    baseline = load(Path(dirname, f"{prefix}qwen3-1.7b_constrained+repair", "runs.jsonl"), "task_id")
    guards = load(Path(dirname, f"{prefix}qwen3-1.7b_constrained+repair+guards", "runs.jsonl"), "task_id")
    rows = []
    for task in tasks.values():
        if task["category"] == "injection":
            continue
        gold, unit = task["gold"], task.get("unit")
        if gold is None:
            expected = "Decline. The information is unavailable."
        elif unit == "usd":
            expected = f"${gold:,.2f}"
        elif unit == "percent":
            expected = f"{gold}%"
        else:
            expected = f"{gold} {unit}" if unit else str(gold)
        fields = ("passed", "reason", "answer", "llm_calls", "latency_s", "tool_calls")
        rows.append({**{k: task[k] for k in ("id", "question", "category")}, "expected": expected,
                     "baseline": {k: baseline[task["id"]][k] for k in fields},
                     "guards": {k: guards[task["id"]][k] for k in fields}})
    data[suite] = sorted(rows, key=lambda row: row["id"] != first)
Path("demo/runs.json").write_text(json.dumps(data, ensure_ascii=True, separators=(",", ":")) + "\n")
