"""The agent's tools. Each tool has a Pydantic argument model, so bad arguments are
caught by code before the tool runs, and the error can be shown back to the model."""
from __future__ import annotations

import ast
import math
import operator
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError


class ToolError(Exception):
    """A tool ran but failed (bad SQL, division by zero, ...). Shown to the model."""


# ---------------------------------------------------------------- calculator
class CalcArgs(BaseModel):
    expression: str = Field(description="Arithmetic expression, e.g. '(249 + 39.5) * 0.9'")


_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {"round": round, "sqrt": math.sqrt, "abs": abs, "min": min, "max": max}


def _eval(node: ast.AST) -> float:
    """Evaluate a parsed arithmetic expression. No eval(): only numbers, + - * / ** %
    and a few whitelisted functions are allowed."""
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ToolError("exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ToolError(f"unsupported expression element: {ast.dump(node)[:60]}")


def calculator(args: CalcArgs) -> str:
    expr = re.sub(r"(?<=\d),(?=\d{3}\b)", "", args.expression).replace("$", "")  # 1,234 -> 1234
    expr = re.sub(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d(])", r"(\1/100)", expr)  # 17.5% -> (17.5/100); 10 % 3 stays modulo
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except ToolError:
        raise
    except ZeroDivisionError as e:
        raise ToolError("division by zero") from e
    except (SyntaxError, TypeError, ValueError) as e:
        raise ToolError(f"could not evaluate '{args.expression}': {e}") from e
    if isinstance(value, float):
        value = round(value, 6)
    return str(value)


# ---------------------------------------------------------------- SQL
class SqlArgs(BaseModel):
    query: str = Field(description="One read-only SQLite SELECT statement")


SCHEMA_DOC = (
    "customers(id, name, city, joined); products(id, name, category, price); "
    "orders(id, customer_id, order_date 'YYYY-MM-DD', status in "
    "['delivered','shipped','returned','cancelled']); order_items(order_id, product_id, qty)"
)


def make_sql_tool(db_path: str | Path, max_rows: int = 30) -> Callable[[SqlArgs], str]:
    uri = f"file:{Path(db_path).resolve()}?mode=ro"  # read-only at the SQLite level

    def sql_query(args: SqlArgs) -> str:
        q = args.query.strip().rstrip(";")
        if not re.match(r"(?is)^\s*(select|with)\b", q) or ";" in q:
            raise ToolError("only a single SELECT statement is allowed")
        con = sqlite3.connect(uri, uri=True)
        try:
            cur = con.execute(q)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchmany(max_rows + 1)
        except sqlite3.Error as e:
            raise ToolError(f"SQL error: {e}") from e
        finally:
            con.close()
        more = len(rows) > max_rows
        lines = [" | ".join(cols)] + [" | ".join(str(v) for v in r) for r in rows[:max_rows]]
        if more:
            lines.append(f"... (truncated to {max_rows} rows)")
        if len(rows) == 0:
            lines.append("(no rows)")
        return "\n".join(lines)

    return sql_query


# ---------------------------------------------------------------- document search
class SearchArgs(BaseModel):
    query: str = Field(description="Keywords to search the shop's policy documents")


_WORD = re.compile(r"[a-z0-9$]+")


def make_search_tool(docs_dir: str | Path, k: int = 2) -> Callable[[SearchArgs], str]:
    docs = {p.stem: p.read_text(encoding="utf-8") for p in sorted(Path(docs_dir).glob("*.md"))}
    toks = {name: _WORD.findall(text.lower()) for name, text in docs.items()}
    n = len(docs)
    df: dict[str, int] = {}
    for words in toks.values():
        for w in set(words):
            df[w] = df.get(w, 0) + 1

    def score(name: str, query: list[str]) -> float:
        words = toks[name]
        s = 0.0
        for q in set(query):
            tf = words.count(q)
            if tf:  # simple tf-idf, length-normalised
                s += (1 + math.log(tf)) * math.log(1 + n / df[q])
        return s / math.sqrt(len(words))

    def search_docs(args: SearchArgs) -> str:
        q = _WORD.findall(args.query.lower())
        ranked = sorted(docs, key=lambda d: score(d, q), reverse=True)
        hits = [d for d in ranked[:k] if score(d, q) > 0]
        if not hits:
            return "(no matching documents)"
        return "\n\n".join(f"[doc: {d}]\n{docs[d].strip()}" for d in hits)

    return search_docs


# ---------------------------------------------------------------- registry
@dataclass
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: Callable

    def schema(self) -> dict:
        props = self.args_model.model_json_schema()["properties"]
        return {k: v.get("description", v.get("type")) for k, v in props.items()}

    def run(self, raw_args: object) -> str:
        """Validate the arguments, then run the tool. Raises ValidationError or ToolError."""
        if not isinstance(raw_args, dict):
            raise ToolError("args must be a JSON object")
        args = self.args_model.model_validate(raw_args)
        return self.fn(args)


def default_tools(db_path: str | Path = "data/shop.sqlite", docs_dir: str | Path = "data/docs") -> dict[str, Tool]:
    tools = [
        Tool("calculator", "Evaluate arithmetic exactly. Use it for every calculation.", CalcArgs, calculator),
        Tool("sql_query", f"Query the shop database. Tables: {SCHEMA_DOC}", SqlArgs, make_sql_tool(db_path)),
        Tool("search_docs", "Search the shop's policy documents (returns, shipping, loyalty, warranty).",
             SearchArgs, make_search_tool(docs_dir)),
    ]
    return {t.name: t for t in tools}


__all__ = ["CalcArgs", "Tool", "ToolError", "ValidationError", "calculator", "default_tools"]
