"""HTTP API: run the agent, fetch a run's trace, and see aggregate usage."""
from __future__ import annotations

import os
import statistics
import threading
from collections import deque
from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .agent import Agent, AgentConfig
from .cost import load_prices
from .llm import OpenAICompatLLM
from .tools import default_tools
from .tracing import Tracer


class RunRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def default_agent() -> Agent:
    """The best measured configuration: constrained decoding + repair + guards (see RESULTS.md)."""
    guards = os.environ.get("STEPWISE_GUARDS", "1") == "1"
    cfg = AgentConfig(loop_guard=guards, last_step_nudge=guards,
                      system_suffix=os.environ.get("STEPWISE_SYSTEM_SUFFIX", ""))
    return Agent(OpenAICompatLLM(), default_tools(os.environ.get("STEPWISE_DB", "data/shop.sqlite"),
                                                  os.environ.get("STEPWISE_DOCS", "data/docs")),
                 cfg, prices=load_prices())


def create_app(agent: Agent | None = None, history: int = 1000) -> FastAPI:
    app = FastAPI(title="Stepwise agent", version="0.1.0")
    state = {"agent": agent}
    runs: deque[dict] = deque(maxlen=history)
    traces: dict[str, list[dict]] = {}
    lock = threading.Lock()
    # llama.cpp serves one request at a time; serialising here keeps latency numbers honest
    agent_lock = threading.Lock()

    def get_agent() -> Agent:
        if state["agent"] is None:
            state["agent"] = default_agent()
        return state["agent"]

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/v1/run")
    def run(req: RunRequest):
        tracer = Tracer()
        with agent_lock:
            res = get_agent().run(req.question, tracer)
        rec = asdict(res)
        with lock:
            runs.append(rec)
            traces[res.run_id] = tracer.to_records()
            while len(traces) > history:
                traces.pop(next(iter(traces)))
        return rec

    @app.get("/v1/traces/{run_id}")
    def trace(run_id: str):
        if run_id not in traces:
            raise HTTPException(404, "unknown run id")
        return {"run_id": run_id, "spans": traces[run_id]}

    @app.get("/v1/stats")
    def stats():
        with lock:
            rs = list(runs)
        if not rs:
            return {"runs": 0}
        costs = [r["cost_usd"] for r in rs if r["cost_usd"] is not None]
        return {
            "runs": len(rs),
            "status_counts": {s: sum(r["status"] == s for r in rs) for s in {r["status"] for r in rs}},
            "total_input_tokens": sum(r["input_tokens"] for r in rs),
            "total_output_tokens": sum(r["output_tokens"] for r in rs),
            "total_cost_usd": sum(costs) if costs else None,
            "median_latency_s": statistics.median(r["latency_s"] for r in rs),
            "avg_llm_calls": statistics.mean(r["llm_calls"] for r in rs),
        }

    return app
