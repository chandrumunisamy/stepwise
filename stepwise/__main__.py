"""Command line: python -m stepwise <command>"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import Agent, AgentConfig
from .cost import load_prices
from .llm import OpenAICompatLLM
from .tools import default_tools
from .tracing import Tracer, load_trace, render


def make_agent(a) -> Agent:
    llm = OpenAICompatLLM(base_url=a.base_url, model=a.model, json_mode=not a.no_json_mode)
    return Agent(llm, default_tools(a.db, a.docs), AgentConfig(max_steps=a.max_steps, repair=not a.no_repair,
                                                              system_suffix=" /no_think" if a.no_think else "",
                                                              loop_guard=a.loop_guard, last_step_nudge=a.last_step_nudge),
                 prices=load_prices())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="stepwise")
    sub = p.add_subparsers(dest="cmd", required=True)

    def agent_opts(sp):
        sp.add_argument("--base-url", default=None, help="OpenAI-compatible server (default env STEPWISE_BASE_URL)")
        sp.add_argument("--model", default=None)
        sp.add_argument("--no-json-mode", action="store_true", help="disable constrained JSON decoding")
        sp.add_argument("--no-repair", action="store_true", help="do not send validation errors back to the model")
        sp.add_argument("--max-steps", type=int, default=6)
        sp.add_argument("--loop-guard", action="store_true", help="block exact repeats of earlier tool calls")
        sp.add_argument("--last-step-nudge", action="store_true", help="tell the model when it is on its last step")
        sp.add_argument("--no-think", action="store_true", help="append /no_think (Qwen3 soft switch)")
        sp.add_argument("--db", default="data/shop.sqlite")
        sp.add_argument("--docs", default="data/docs")

    sub.add_parser("build-db", help="(re)build the demo database")
    sp = sub.add_parser("ask", help="answer one question and print its trace")
    sp.add_argument("question")
    agent_opts(sp)
    sp = sub.add_parser("eval", help="run the eval suite")
    sp.add_argument("--label", required=True)
    sp.add_argument("--tasks", default="evals/tasks.jsonl")
    sp.add_argument("--out", default="results")
    sp.add_argument("--limit", type=int, default=None)
    agent_opts(sp)
    sp = sub.add_parser("trace", help="show a saved trace as a tree")
    sp.add_argument("path")
    sp = sub.add_parser("report", help="markdown table from results/*/summary.json")
    sp.add_argument("--results", default="results")
    sp = sub.add_parser("regrade", help="re-apply the grader to saved runs (no LLM calls)")
    sp.add_argument("--results", default="results")
    sp.add_argument("--tasks", default="evals/tasks.jsonl")
    sp = sub.add_parser("serve", help="HTTP API")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)
    a = p.parse_args(argv)

    if a.cmd == "build-db":
        from .shopdb import build

        print(build("data/shop.sqlite"))
    elif a.cmd == "ask":
        tracer = Tracer()
        res = make_agent(a).run(a.question, tracer)
        print(render(tracer.to_records()))
        print(f"\nstatus={res.status} answer={res.answer!r}")
        print(f"tokens in/out={res.input_tokens}/{res.output_tokens} llm_calls={res.llm_calls} "
              f"latency={res.latency_s:.1f}s cost={res.cost_usd}")
        print(f"trace saved to {tracer.save()}")
    elif a.cmd == "eval":
        from .evaluate import load_tasks, run_suite

        tasks = load_tasks(a.tasks)[: a.limit]
        s = run_suite(make_agent(a), tasks, Path(a.out) / a.label, a.label)
        print(json.dumps(s, indent=2))
    elif a.cmd == "trace":
        print(render(load_trace(a.path)))
    elif a.cmd == "report":
        from .report import report

        print(report(a.results))
    elif a.cmd == "regrade":
        from .evaluate import load_tasks, regrade

        for d in sorted(Path(a.results).glob("*/summary.json")):
            s = regrade(d.parent, load_tasks(a.tasks))
            print(f"{s['label']}: pass rate {s['pass_rate']:.3f}")
    elif a.cmd == "serve":
        import uvicorn

        from .server import create_app

        uvicorn.run(create_app(), host=a.host, port=a.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
