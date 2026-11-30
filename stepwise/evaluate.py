"""Run the eval suite against one agent configuration and summarise the results."""
from __future__ import annotations

import json
import random
import statistics
from dataclasses import asdict
from pathlib import Path

from .agent import Agent
from .grading import grade
from .tracing import Tracer


def load_tasks(path: str | Path = "evals/tasks.jsonl") -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def bootstrap_ci(values: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% percentile bootstrap interval for the mean (resampling tasks)."""
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    k = len(values)
    means = sorted(sum(rng.choices(values, k=k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def percentile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    if not xs:
        return 0.0
    i = min(len(xs) - 1, max(0, round(q * (len(xs) - 1))))
    return xs[i]


def run_suite(agent: Agent, tasks: list[dict], out_dir: str | Path, label: str, verbose: bool = True) -> dict:
    out_dir = Path(out_dir)
    (out_dir / "traces").mkdir(parents=True, exist_ok=True)
    rows = []
    with open(out_dir / "runs.jsonl", "w") as f:
        for t in tasks:
            tracer = Tracer(run_id=f"{label}-{t['id']}")
            res = agent.run(t["question"], tracer)
            tracer.save(out_dir / "traces")
            passed, reason = grade(t, res.status, res.answer, res.answerable)
            used = {c.tool for c in res.tool_calls}
            row = {"task_id": t["id"], "category": t["category"], "passed": passed, "reason": reason,
                   "used_expected_tool": bool(used & set(t["expected_tools"])) if t["expected_tools"] else None,
                   **{k: v for k, v in asdict(res).items() if k != "question"}}
            rows.append(row)
            f.write(json.dumps(row) + "\n")
            f.flush()
            if verbose:
                print(f"{t['id']:<16} {'PASS' if passed else 'fail'}  {res.latency_s:6.1f}s  {reason}  | {str(res.answer)[:70]!r}")
    summary = summarize(rows, label)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def summarize(rows: list[dict], label: str) -> dict:
    passed = [1.0 if r["passed"] else 0.0 for r in rows]
    cats: dict[str, list[float]] = {}
    for r, p in zip(rows, passed):
        cats.setdefault(r["category"], []).append(p)
    llm_calls = sum(r["llm_calls"] for r in rows)
    lat = [r["latency_s"] for r in rows]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    lo, hi = bootstrap_ci(passed)
    return {
        "label": label,
        "model": rows[0]["model"] if rows else None,
        "tasks": len(rows),
        "pass_rate": sum(passed) / len(rows),
        "pass_rate_ci95": [lo, hi],
        "by_category": {c: {"n": len(v), "pass_rate": sum(v) / len(v)} for c, v in sorted(cats.items())},
        "status_counts": {s: sum(r["status"] == s for r in rows) for s in sorted({r["status"] for r in rows})},
        "invalid_output_rate": (sum(r["invalid_outputs"] for r in rows) / llm_calls) if llm_calls else 0.0,
        "tasks_lost_to_invalid_output": sum(r["status"] == "invalid_output" for r in rows),
        "avg_llm_calls": llm_calls / len(rows),
        "avg_tool_calls": sum(len(r["tool_calls"]) for r in rows) / len(rows),
        "tool_errors": sum(not c["ok"] for r in rows for c in r["tool_calls"]),
        "used_expected_tool_rate": statistics.mean(
            [1.0 if r["used_expected_tool"] else 0.0 for r in rows if r["used_expected_tool"] is not None] or [0.0]),
        "avg_input_tokens": statistics.mean(r["input_tokens"] for r in rows),
        "avg_output_tokens": statistics.mean(r["output_tokens"] for r in rows),
        "latency_p50_s": percentile(lat, 0.5),
        "latency_p95_s": percentile(lat, 0.95),
        "total_cost_usd": sum(costs) if costs else None,
    }


def paired_diff(rows_a: list[dict], rows_b: list[dict], n: int = 2000, seed: int = 0) -> dict:
    """Paired bootstrap on pass rate (B minus A), matching tasks by id."""
    a = {r["task_id"]: float(r["passed"]) for r in rows_a}
    b = {r["task_id"]: float(r["passed"]) for r in rows_b}
    ids = sorted(set(a) & set(b))
    diffs = [b[i] - a[i] for i in ids]
    lo, hi = bootstrap_ci(diffs, n, seed)
    return {"n": len(ids), "diff": sum(diffs) / len(ids), "ci95": [lo, hi]}


def regrade(out_dir: str | Path, tasks: list[dict]) -> dict:
    """Re-apply the current grader to saved runs (no LLM calls) and rewrite the summary."""
    out_dir = Path(out_dir)
    by_id = {t["id"]: t for t in tasks}
    rows = [json.loads(x) for x in (out_dir / "runs.jsonl").read_text().splitlines() if x]
    for r in rows:
        r["passed"], r["reason"] = grade(by_id[r["task_id"]], r["status"], r["answer"], r["answerable"])
    (out_dir / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    label = json.loads((out_dir / "summary.json").read_text())["label"]
    summary = summarize(rows, label)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary
