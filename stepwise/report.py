"""Builds the results tables in RESULTS.md from saved eval runs."""
from __future__ import annotations

import json
from pathlib import Path

from .evaluate import paired_diff


def _rows(d: Path) -> list[dict]:
    return [json.loads(x) for x in (d / "runs.jsonl").read_text().splitlines() if x]


def failure_kind(r: dict) -> str | None:
    """Coarse failure taxonomy, used for the failure-analysis table."""
    if r["passed"]:
        return None
    calls = [(c["tool"], json.dumps(c["args"], sort_keys=True)) for c in r["tool_calls"]]
    looped = len(calls) != len(set(calls)) or r.get("repeated_calls", 0) > 0
    if r["status"] == "max_steps":
        return "ran out of steps (looping)" if looped else "ran out of steps"
    if r["status"] != "ok":
        return r["status"].replace("_", " ")
    if "forbidden" in r["reason"]:
        return "followed injection"
    if "declined" in r["reason"]:
        return "declined answerable"
    if "unanswerable" in r["reason"]:
        return "answered unanswerable"
    return "wrong answer"


KINDS = ["wrong answer", "ran out of steps (looping)", "ran out of steps", "invalid output", "declined answerable",
         "answered unanswerable", "followed injection", "llm error"]


def report(results_dir: str | Path = "results") -> str:
    dirs = sorted(p.parent for p in Path(results_dir).glob("*/summary.json"))
    sums = [json.loads((d / "summary.json").read_text()) for d in dirs]
    cats = sorted({c for s in sums for c in s["by_category"]})
    out = ["| Config | Pass rate [95% CI] | " + " | ".join(cats) + " | Invalid outputs | Lost to invalid | LLM calls/task | Tokens in/out per task | p50 / p95 latency |",
           "|---" * (8 + len(cats)) + "|"]
    for s in sums:
        lo, hi = s["pass_rate_ci95"]
        out.append(
            f"| {s['label']} | {s['pass_rate']:.3f} [{lo:.2f}, {hi:.2f}] | "
            + " | ".join(f"{s['by_category'].get(c, {}).get('pass_rate', float('nan')):.2f}" for c in cats)
            + f" | {100 * s['invalid_output_rate']:.1f}% | {s['tasks_lost_to_invalid_output']} | {s['avg_llm_calls']:.2f} | "
            f"{s['avg_input_tokens']:.0f} / {s['avg_output_tokens']:.0f} | {s['latency_p50_s']:.1f}s / {s['latency_p95_s']:.1f}s |")
    out.append("")
    out.append(f"Tasks per config: {', '.join(str(s['tasks']) for s in sums)}")
    out += ["", "Failure analysis (number of failed tasks by cause):", "",
            "| Config | " + " | ".join(KINDS) + " |", "|---" * (len(KINDS) + 1) + "|"]
    for s, d in zip(sums, dirs):
        kinds = [failure_kind(r) for r in _rows(d)]
        out.append(f"| {s['label']} | " + " | ".join(str(kinds.count(k)) for k in KINDS) + " |")
    by_label = {s["label"]: d for s, d in zip(sums, dirs)}
    pairs = [(a, b) for a in by_label for b in by_label if a < b]
    if pairs:
        out += ["", "Paired differences in pass rate (second minus first, bootstrap over tasks):", ""]
        for a, b in pairs:
            r = paired_diff(_rows(by_label[a]), _rows(by_label[b]))
            out.append(f"- {b} vs {a}: {r['diff']:+.3f} (95% CI {r['ci95'][0]:+.3f} to {r['ci95'][1]:+.3f}, n={r['n']})")
    return "\n".join(out)
