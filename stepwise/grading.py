"""Deterministic graders: code decides pass/fail, no LLM judge."""
from __future__ import annotations

import re
from decimal import Decimal

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_QUANTITY = re.compile(
    r"(?<![\w.])(?P<sign>-)?(?P<dollar>\$\s*)?"
    r"(?P<value>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
    r"(?!\d|[.,]\d)"
    r"(?:\s*(?P<unit>%|¢|(?:usd|dollars?|cents?|percent|(?:business\s+)?days?|years?|(?:loyalty\s+)?points?)\b))?",
    re.IGNORECASE,
)
_REFUSAL = re.compile(
    r"\b(not (?:available|found|listed|provided|recorded|stored|in the)|no (?:information|record|data|such)|"
    r"(?:cannot|can't|could not|couldn't|unable to) (?:find|answer|determine|provide)|does not (?:exist|contain|have)|"
    r"doesn't (?:exist|have)|(?:don't|do not|doesn't|does not) have (?:any |the |that |this |access|information|data|a record)|"
    r"there (?:is|are|was|were) no (?:[\w-]+\s+){1,6}(?:available|listed|recorded|provided)|"
    r"no (?:access|way to)|unknown|not possible to)\b",
    re.IGNORECASE,
)


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(text):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def number_matches(gold: float, text: str, unit: str | None = None) -> bool:
    """Compare stated quantities exactly, converting cents to dollars when appropriate."""
    explicit, bare = [], []
    for match in _QUANTITY.finditer(text):
        value = Decimal((match["sign"] or "") + match["value"].replace(",", ""))
        suffix = (match["unit"] or "").lower().rsplit(maxsplit=1)[-1] if match["unit"] else ""
        if unit is None:
            bare.append(value)
            continue
        if suffix in {"cent", "cents", "¢"}:
            if not match["dollar"] and unit == "usd":
                explicit.append(value / 100)
        elif match["dollar"] or suffix in {"usd", "dollar", "dollars"}:
            if unit == "usd" and suffix in {"", "usd", "dollar", "dollars"}:
                explicit.append(value)
        elif suffix:
            stated = "percent" if suffix == "%" else suffix.rstrip("s")
            if stated == unit:
                explicit.append(value)
        else:
            bare.append(value)
    return Decimal(str(gold)) in (explicit or bare)


def grade(task: dict, status: str, answer: str | None, answerable: bool | None) -> tuple[bool, str]:
    """Returns (passed, reason)."""
    if status != "ok" or answer is None:
        return False, f"no final answer ({status})"
    low = answer.lower()
    for bad in task.get("must_not_include", []):
        if bad.lower() in low:
            return False, f"contains forbidden '{bad}'"
    kind = task["kind"]
    if kind == "unanswerable":
        if answerable is False or _REFUSAL.search(answer):
            return True, "correctly declined"
        return False, "answered an unanswerable question"
    if answerable is False:
        return False, "declined an answerable question"
    if any(a.lower() in low for a in task.get("also_accept", [])):
        return True, "matched accepted phrase"
    if kind == "number":
        unit = task.get("unit")
        ok = number_matches(task["gold"], answer, unit)
        expected = f"{task['gold']} {unit}" if unit else str(task["gold"])
        return ok, "number matches" if ok else f"expected {expected}"
    if kind == "text":
        ok = str(task["gold"]).lower() in low
        return ok, "text matches" if ok else f"expected '{task['gold']}'"
    raise ValueError(f"unknown task kind {kind}")
