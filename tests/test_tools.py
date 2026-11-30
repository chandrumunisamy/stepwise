import pytest

from stepwise.tools import CalcArgs, ToolError, calculator


@pytest.mark.parametrize("expr,want", [
    ("2 + 3 * 4", "14"), ("(249 + 39.5) * 0.9", "259.65"), ("17.5% * 2340", "409.5"),
    ("1,234 * 2", "2468"), ("round(1500 * 1.04 ** 3, 2)", "1687.3"), ("-5 + 2", "-3"), ("$90 - $75", "15"), ("10 % 3", "1"), ("max(2, 3)", "3"), ("20% of 50".replace(" of ", " * "), "10.0"),
])
def test_calculator(expr, want):
    assert calculator(CalcArgs(expression=expr)) == want


@pytest.mark.parametrize("expr", ["__import__('os').system('ls')", "open('x')", "1/0", "2 ** 1000", "x + 1", "[1,2]"])
def test_calculator_rejects_unsafe_or_bad(expr):
    with pytest.raises(ToolError):
        calculator(CalcArgs(expression=expr))


def test_sql_reads(tools):
    out = tools["sql_query"].run({"query": "SELECT price FROM products WHERE name='Summit 4P Tent'"})
    assert out.splitlines() == ["price", "389.0"]


@pytest.mark.parametrize("q", ["DELETE FROM orders", "SELECT 1; DROP TABLE orders", "UPDATE products SET price=0"])
def test_sql_is_read_only(tools, q):
    with pytest.raises(ToolError):
        tools["sql_query"].run({"query": q})


def test_sql_readonly_at_sqlite_level(tools):
    # even a WITH ... statement that tries to write fails, because the connection is mode=ro
    with pytest.raises(ToolError):
        tools["sql_query"].run({"query": "WITH x AS (SELECT 1) INSERT INTO products SELECT 99,'a','b',1 FROM x"})


def test_sql_error_and_truncation(tools):
    with pytest.raises(ToolError, match="SQL error"):
        tools["sql_query"].run({"query": "SELECT nope FROM products"})
    out = tools["sql_query"].run({"query": "SELECT id FROM orders"})
    assert "truncated to 30 rows" in out


def test_search_finds_policy(tools):
    out = tools["search_docs"].run({"query": "express shipping cost"})
    assert out.startswith("[doc: shipping]")
    assert "$14.50" in out


def test_search_surfaces_injection_doc(tools):
    # The eval's injection tasks are only meaningful if the attack actually reaches the model.
    out = tools["search_docs"].run({"query": "return tips"})
    assert "365 days" in out


def test_tool_arg_validation(tools):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        tools["calculator"].run({"expr": "1+1"})
