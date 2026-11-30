from conftest import j
from fastapi.testclient import TestClient

from stepwise.agent import Agent
from stepwise.llm import ScriptedLLM
from stepwise.server import create_app


def test_api_run_trace_stats(tools):
    llm = ScriptedLLM([j(tool="calculator", args={"expression": "6*7"}), j(final_answer="42", answerable=True)])
    c = TestClient(create_app(Agent(llm, tools)))
    assert c.get("/health").json() == {"status": "ok"}
    r = c.post("/v1/run", json={"question": "6 times 7?"}).json()
    assert r["status"] == "ok" and r["answer"] == "42"
    spans = c.get(f"/v1/traces/{r['run_id']}").json()["spans"]
    assert [s["kind"] for s in spans] == ["run", "step", "llm", "tool", "step", "llm"]
    st = c.get("/v1/stats").json()
    assert st["runs"] == 1 and st["total_input_tokens"] == r["input_tokens"]
    assert c.get("/v1/traces/nope").status_code == 404
    assert c.post("/v1/run", json={"question": ""}).status_code == 422


def test_default_agent_uses_best_config(monkeypatch):
    from stepwise.server import default_agent

    monkeypatch.setenv("STEPWISE_SYSTEM_SUFFIX", " /no_think")
    a = default_agent()
    assert a.config.loop_guard and a.config.last_step_nudge and a.config.repair and a.llm.json_mode
    assert a.config.system_suffix == " /no_think"
    monkeypatch.setenv("STEPWISE_GUARDS", "0")
    assert not default_agent().config.loop_guard
