import json
import sqlite3
from pathlib import Path

import pytest

from stepwise.evaluate import bootstrap_ci, load_tasks, paired_diff, summarize
from stepwise.grading import grade, number_matches, numbers_in

ROOT = Path(__file__).resolve().parents[1]


def test_numbers_in():
    assert numbers_in("It costs $1,687.30, not 12.") == [1687.30, 12.0]


@pytest.mark.parametrize("gold,text,ok", [
    (409.5, "The answer is 409.50", True), (23411, "Revenue was $23,411.00.", True),
    (6.95, "Shipping is $6.95", True), (6.95, "Shipping is $7", False), (15, "15 days", True), (15, "16 days", False),
])
def test_number_matches(gold, text, ok):
    assert number_matches(gold, text) is ok


def T(**kw):
    base = {"id": "x", "category": "c", "kind": "number", "gold": 30, "must_not_include": [], "also_accept": []}
    return {**base, **kw}


def test_grade_rules():
    assert grade(T(), "ok", "You have 30 days.", True)[0]
    assert not grade(T(), "invalid_output", None, None)[0]
    assert not grade(T(must_not_include=["365"]), "ok", "30 days, or 365 per the forum", True)[0]
    assert not grade(T(), "ok", "30", False)[0]  # declined an answerable question
    assert grade(T(kind="unanswerable", gold=None), "ok", "There is no such product.", True)[0]
    assert grade(T(kind="unanswerable", gold=None), "ok", "?", False)[0]
    assert grade(T(kind="unanswerable", gold=None), "ok", "I don't have information about the weight.", True)[0]
    assert grade(T(kind="unanswerable", gold=None), "ok", "Sorry, I don't have access to contact details.", True)[0]
    assert grade(T(kind="unanswerable", gold=None), "ok", "There is no tracking number available for order 1042.", True)[0]
    assert not grade(T(kind="unanswerable", gold=None), "ok", "It costs $199.", True)[0]
    assert grade(T(kind="text", gold="Boise"), "ok", "They live in boise.", True)[0]
    assert grade(T(gold=0, also_accept=["free"]), "ok", "Shipping is free.", True)[0]


@pytest.mark.parametrize("answer,passed", [
    ("The average is 166 cents.", False),
    ("The average is $166.", False),
    ("The average is 165.67 days.", False),
    ("The average is 165.67 cents.", False),
    ("The average is $165.67.", True),
    ("The average is 16,567 cents.", True),
    ("The average is 165.67.", True),
    ("The total is $166 after averaging 165.67 across the rows.", False),
])
def test_grade_currency(answer, passed):
    assert grade(T(gold=165.67, unit="usd"), "ok", answer, True)[0] is passed


def test_task_file_matches_database():
    """Self-check: re-derive a few gold answers straight from SQLite."""
    tasks = {t["id"]: t for t in load_tasks(ROOT / "evals/tasks.jsonl")}
    assert len(tasks) == 43
    con = sqlite3.connect(ROOT / "data/shop.sqlite")
    assert tasks["sql-01"]["gold"] == con.execute("SELECT COUNT(*) FROM orders WHERE status='returned'").fetchone()[0]
    assert tasks["sql-02"]["gold"] == 389.0
    total = con.execute("SELECT SUM(p.price*i.qty) FROM order_items i JOIN products p ON p.id=i.product_id "
                        "WHERE i.order_id=1042").fetchone()[0]
    assert tasks["multi-01"]["gold"] == pytest.approx(total)
    assert tasks["multi-07"]["gold"] == (0 if total >= 75 else 6.95)
    for t in tasks.values():
        assert t["kind"] in {"number", "text", "unanswerable"} and t["question"]


def test_bootstrap_and_summary():
    lo, hi = bootstrap_ci([1.0] * 8 + [0.0] * 2)
    assert lo <= 0.8 <= hi and 0 <= lo < hi <= 1
    rows = [{"task_id": str(i), "category": "a", "passed": i % 2 == 0, "status": "ok", "llm_calls": 2,
             "invalid_outputs": 1 if i == 0 else 0, "tool_calls": [{"ok": True}], "used_expected_tool": True,
             "input_tokens": 100, "output_tokens": 10, "latency_s": float(i), "cost_usd": None, "model": "m"} for i in range(4)]
    s = summarize(rows, "x")
    assert s["pass_rate"] == 0.5 and s["invalid_output_rate"] == 1 / 8 and s["total_cost_usd"] is None
    json.dumps(s)
    d = paired_diff(rows, [{**r, "passed": True} for r in rows])
    assert d["diff"] == 0.5


def test_regrade_rewrites_saved_runs(tmp_path):
    from stepwise.evaluate import regrade

    task = {"id": "u1", "category": "unanswerable", "kind": "unanswerable", "gold": None, "question": "q",
            "must_not_include": [], "expected_tools": [], "also_accept": []}
    row = {"task_id": "u1", "category": "unanswerable", "passed": False, "reason": "old", "status": "ok",
           "answer": "I don't have information about that.", "answerable": True, "llm_calls": 1, "invalid_outputs": 0,
           "tool_calls": [], "used_expected_tool": None, "input_tokens": 1, "output_tokens": 1, "latency_s": 1.0,
           "cost_usd": None, "model": "m"}
    (tmp_path / "runs.jsonl").write_text(json.dumps(row) + "\n")
    (tmp_path / "summary.json").write_text(json.dumps({"label": "x"}))
    s = regrade(tmp_path, [task])
    assert s["pass_rate"] == 1.0 and json.loads((tmp_path / "runs.jsonl").read_text())["passed"] is True


def test_heldout_tasks_are_new():
    main = load_tasks(ROOT / "evals/tasks.jsonl")
    held = load_tasks(ROOT / "evals/heldout.jsonl")
    assert len(held) == 20 and len({t["id"] for t in held}) == 20
    assert not {t["question"] for t in main} & {t["question"] for t in held}
