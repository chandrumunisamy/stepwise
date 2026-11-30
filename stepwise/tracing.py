"""Minimal tracing, in the spirit of OpenTelemetry: a run is a tree of spans
(run -> step -> llm call / tool call), each with start/end time and attributes.
Traces are written as JSON Lines, one span per line, so they are easy to grep."""
from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Span:
    span_id: str
    parent_id: str | None
    name: str
    kind: str  # run | step | llm | tool | guard
    start: float
    end: float | None = None
    attrs: dict = field(default_factory=dict)
    error: str | None = None

    @property
    def duration_ms(self) -> float:
        return 1000 * ((self.end or time.perf_counter()) - self.start)


class Tracer:
    def __init__(self, run_id: str | None = None):
        self.run_id = run_id or uuid.uuid4().hex[:12]
        self.spans: list[Span] = []
        self._stack: list[Span] = []

    @contextmanager
    def span(self, name: str, kind: str, **attrs):
        s = Span(uuid.uuid4().hex[:8], self._stack[-1].span_id if self._stack else None,
                 name, kind, time.perf_counter(), attrs=dict(attrs))
        self.spans.append(s)
        self._stack.append(s)
        try:
            yield s
        except Exception as e:
            s.error = f"{type(e).__name__}: {e}"
            raise
        finally:
            s.end = time.perf_counter()
            self._stack.pop()

    def to_records(self) -> list[dict]:
        t0 = self.spans[0].start if self.spans else 0.0
        out = []
        for s in self.spans:
            d = asdict(s)
            d["run_id"] = self.run_id
            d["start_ms"] = round(1000 * (s.start - t0), 1)
            d["duration_ms"] = round(s.duration_ms, 1)
            del d["start"], d["end"]
            out.append(d)
        return out

    def save(self, directory: str | Path = ".traces") -> Path:
        path = Path(directory) / f"{self.run_id}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in self.to_records()), encoding="utf-8")
        return path


def load_trace(path: str | Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def render(records: list[dict]) -> str:
    """Print a trace as an indented tree."""
    children: dict[str | None, list[dict]] = {}
    for r in records:
        children.setdefault(r["parent_id"], []).append(r)
    lines: list[str] = []

    def walk(parent: str | None, depth: int) -> None:
        for r in children.get(parent, []):
            a = r["attrs"]
            extra = []
            if r["kind"] == "llm":
                extra.append(f"in={a.get('input_tokens')} out={a.get('output_tokens')}")
                if a.get("invalid"):
                    extra.append(f"INVALID: {a['invalid'][:60]}")
            if r["kind"] == "tool":
                extra.append(json.dumps(a.get("args"))[:80])
            if r["error"]:
                extra.append(f"ERROR {r['error'][:60]}")
            lines.append(f"{'  ' * depth}{r['kind']:<5} {r['name']:<22} {r['duration_ms']:>9.1f} ms  {' '.join(extra)}")
            walk(r["span_id"], depth + 1)

    walk(None, 0)
    return "\n".join(lines)
