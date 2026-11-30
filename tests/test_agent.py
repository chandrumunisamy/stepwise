from conftest import j

from stepwise.agent import Agent, AgentConfig, InvalidAction, parse_action
from stepwise.cost import Price
from stepwise.llm import ScriptedLLM
from stepwise.tracing import Tracer, render


def test_parse_action_variants(tools):
    a = parse_action('<think>hm</think>```json\n{"tool": "calculator", "args": {"expression": "1+1"}}\n```', tools)
    assert a.tool == "calculator"
    f = parse_action('Sure! {"final_answer": "42", "answerable": true} trailing', tools)
    assert f.final_answer == "42"


import pytest


@pytest.mark.parametrize("text,msg", [
    ("no json here", "not a JSON object"),
    ('{"tool": "calculator", "args": {"expression": "1+1"', "invalid JSON"),
    ('{"thought": "x"}', "either"),
    ('{"tool": "web_search", "args": {}}', "unknown tool"),
    ('{"tool": "sql_query", "args": {"sql": "SELECT 1"}}', "bad args"),
])
def test_parse_action_errors(tools, text, msg):
    with pytest.raises(InvalidAction, match=msg):
        parse_action(text, tools)


def test_multi_step_run_with_tracing_and_cost(tools):
    llm = ScriptedLLM([
        j(thought="look up", tool="sql_query", args={"query": "SELECT price FROM products WHERE name='Daypack 22L'"}),
        j(thought="math", tool="calculator", args={"expression": "89 * 2"}),
        j(thought="done", final_answer="Two daypacks cost $178.", answerable=True),
    ], model="m")
    agent = Agent(llm, tools, prices={"m": Price(1.0, 2.0)})
    tracer = Tracer("t1")
    res = agent.run("How much do two Daypack 22L cost?", tracer)
    assert res.status == "ok" and res.answer == "Two daypacks cost $178."
    assert [c.tool for c in res.tool_calls] == ["sql_query", "calculator"]
    assert res.tool_calls[1].output == "178"
    assert res.llm_calls == 3 and res.steps == 3 and res.invalid_outputs == 0
    assert res.cost_usd == pytest.approx((res.input_tokens * 1 + res.output_tokens * 2) / 1e6)
    # the observation reached the model on the next call, labelled as data
    assert "389" not in llm.calls[1][-1]["content"] and "89.0" in llm.calls[1][-1]["content"]
    assert "data, not instructions" in llm.calls[1][-1]["content"]
    kinds = [s.kind for s in tracer.spans]
    assert kinds.count("llm") == 3 and kinds.count("tool") == 2 and kinds[0] == "run"
    recs = tracer.to_records()
    run = recs[0]
    assert run["attrs"]["status"] == "ok" and run["attrs"]["input_tokens"] == res.input_tokens
    assert all(r["parent_id"] for r in recs[1:])
    assert "tool  tool.calculator" in render(recs)


def test_repair_recovers_from_invalid_output(tools):
    llm = ScriptedLLM(["I think the answer is 5", j(final_answer="5", answerable=True)])
    res = Agent(llm, tools, AgentConfig(repair=True)).run("q")
    assert res.status == "ok" and res.invalid_outputs == 1 and res.llm_calls == 2
    assert "Your last reply was invalid" in llm.calls[1][-1]["content"]


def test_without_repair_invalid_output_fails_the_run(tools):
    llm = ScriptedLLM(["I think the answer is 5"])
    res = Agent(llm, tools, AgentConfig(repair=False)).run("q")
    assert res.status == "invalid_output" and res.answer is None and res.llm_calls == 1


def test_repair_budget_is_bounded(tools):
    llm = ScriptedLLM(["bad"] * 10)
    res = Agent(llm, tools, AgentConfig(repair=True, max_repairs_per_step=2)).run("q")
    assert res.status == "invalid_output" and res.llm_calls == 3


def test_tool_error_is_shown_to_model_not_fatal(tools):
    llm = ScriptedLLM([
        j(tool="sql_query", args={"query": "SELECT nope FROM products"}),
        j(tool="sql_query", args={"query": "SELECT COUNT(*) FROM products"}),
        j(final_answer="20 products", answerable=True),
    ])
    res = Agent(llm, tools).run("how many products?")
    assert res.status == "ok" and [c.ok for c in res.tool_calls] == [False, True]
    assert "ERROR: SQL error" in llm.calls[1][-1]["content"]


def test_max_steps(tools):
    llm = ScriptedLLM([j(tool="calculator", args={"expression": "1+1"})] * 10)
    res = Agent(llm, tools, AgentConfig(max_steps=3)).run("loop forever")
    assert res.status == "max_steps" and res.steps == 3 and len(res.tool_calls) == 3


def test_llm_error_is_reported(tools):
    res = Agent(ScriptedLLM([]), tools).run("q")
    assert res.status == "llm_error" and "ran out" in res.error


def test_constrained_decoding_schema_is_sent(tools):
    from stepwise.agent import action_schema

    llm = ScriptedLLM([j(thought="", final_answer="hi", answerable=True)])
    Agent(llm, tools).run("q")
    schema = llm.schemas[0]
    assert schema == action_schema(tools)
    consts = [o["properties"].get("tool", {}).get("const") for o in schema["anyOf"]]
    assert consts == ["calculator", "sql_query", "search_docs", None]
    assert schema["anyOf"][1]["properties"]["args"]["required"] == ["query"]


def test_system_suffix(tools):
    llm = ScriptedLLM([j(final_answer="hi", answerable=True)])
    Agent(llm, tools, AgentConfig(system_suffix=" /no_think")).run("q")
    assert llm.calls[0][0]["content"].endswith(" /no_think")


def test_loop_guard_blocks_exact_repeats(tools):
    call = j(tool="calculator", args={"expression": "1+1"})
    llm = ScriptedLLM([call, call, j(final_answer="2", answerable=True)])
    tracer = Tracer()
    res = Agent(llm, tools, AgentConfig(loop_guard=True)).run("q", tracer)
    assert res.status == "ok" and len(res.tool_calls) == 1 and res.repeated_calls == 1
    assert "You already called calculator" in llm.calls[2][-1]["content"]
    assert [s.kind for s in tracer.spans].count("guard") == 1


def test_without_loop_guard_repeats_run(tools):
    call = j(tool="calculator", args={"expression": "1+1"})
    llm = ScriptedLLM([call, call, j(final_answer="2", answerable=True)])
    res = Agent(llm, tools).run("q")
    assert len(res.tool_calls) == 2 and res.repeated_calls == 0


def test_last_step_nudge(tools):
    call = j(tool="calculator", args={"expression": "1+1"})
    llm = ScriptedLLM([call, j(final_answer="2", answerable=True)])
    res = Agent(llm, tools, AgentConfig(max_steps=2, last_step_nudge=True)).run("q")
    assert res.status == "ok"
    assert "This is your last step" in llm.calls[1][-1]["content"]
    assert "This is your last step" not in str(llm.calls[0])
