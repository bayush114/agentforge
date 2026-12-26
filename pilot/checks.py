"""Bounded checks on a single user-supplied example. Never run a generated program."""

import ast
import json
import operator as op
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter


class Unsupported(ValueError):
    pass


@dataclass(frozen=True)
class Evidence:
    method: str
    value: object
    detail: str

    def render(self):
        result = json.dumps(self.value, ensure_ascii=False, allow_nan=False)
        if len(result) > 2400:
            raise Unsupported()
        return f"Result: {result}\n\nChecked locally · {self.method}\n{self.detail}"


def require(test):
    if not test:
        raise Unsupported()


def query(sql):
    """Read a single bounded SELECT over inline data in an empty, disposable database."""
    require(re.match(r"(?i)^(select|with|values)\b", sql))
    require(
        not re.search(
            r"(?i)\b(recursive|sqlite_\w+|pragma_\w+|attach|detach|load_extension)\b",
            sql,
        )
    )
    allowed = {
        "sum",
        "avg",
        "abs",
        "round",
        "count",
        "coalesce",
        "nullif",
        "ifnull",
        "min",
        "max",
        "length",
        "lower",
        "upper",
        "substr",
        "total",
        "row_number",
        "rank",
        "dense_rank",
        "lag",
        "lead",
    }

    def authorize(action, a, b, db, origin):
        if action == sqlite3.SQLITE_SELECT or (
            action == sqlite3.SQLITE_FUNCTION and (b or "").lower() in allowed
        ):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        db.execute("pragma temp_store=memory")
        db.execute("pragma trusted_schema=off")
        db.execute("pragma query_only=on")
        for name, limit in [
            ("LENGTH", 8192),
            ("SQL_LENGTH", 4096),
            ("EXPR_DEPTH", 32),
            ("COMPOUND_SELECT", 16),
            ("COLUMN", 32),
            ("ATTACHED", 0),
            ("VDBE_OP", 6000),
            ("VARIABLE_NUMBER", 0),
        ]:
            db.setlimit(getattr(sqlite3, "SQLITE_LIMIT_" + name), limit)
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda: 1, 40000)
        cur = db.execute(sql)
        rows = cur.fetchmany(33)
        require(len(rows) <= 32 and cur.description)
        fields = ", ".join(d[0][:80] for d in cur.description)
        return Evidence(
            "SQLite " + sqlite3.sqlite_version,
            [list(r) for r in rows],
            f"{len(rows)} row(s) · {fields}. Empty in-memory database, supplied query only. Row order needs ORDER BY.",
        )


OPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Mod: op.mod,
    ast.FloorDiv: op.floordiv,
    ast.Pow: op.pow,
}
CMP = {
    ast.Eq: op.eq,
    ast.NotEq: op.ne,
    ast.Lt: op.lt,
    ast.LtE: op.le,
    ast.Gt: op.gt,
    ast.GtE: op.ge,
    ast.In: lambda x, y: x in y,
    ast.NotIn: lambda x, y: x not in y,
}


class Trace:
    """Interpret a small, side-effect-free subset. Values cannot reference host objects."""

    def __init__(self, text, math_mode):
        self.text = text
        self.math = math_mode
        self.env = {}
        self.left = 3000
        self.steps = 0

    def tick(self):
        self.left -= 1
        require(self.left >= 0)

    def bounded(self, v):
        if type(v) in (int, bool):
            require(v.bit_length() <= 256)
        elif type(v) is Fraction:
            require(max(v.numerator.bit_length(), v.denominator.bit_length()) <= 256)
        elif type(v) is str:
            require(len(v) <= 256)
        elif type(v) in (list, tuple, dict):
            require(len(v) <= 160 and len(repr(v)) <= 2500)
        else:
            require(v is None)
        return v

    def bind(self, target, v):
        if isinstance(target, ast.Name):
            self.env[target.id] = self.bounded(v)
        elif isinstance(target, ast.Tuple):
            require(len(target.elts) == len(v))
            for name, item in zip(target.elts, v, strict=True):
                self.bind(name, item)
        else:
            raise Unsupported()

    def binary(self, kind, x, y):
        require(type(x) in (int, Fraction) and type(y) in (int, Fraction))
        if kind == ast.Div and self.math:
            return self.bounded(Fraction(x, y))
        if kind == ast.Pow:
            require(type(y) is int and 0 <= y <= 32)
        require(kind in OPS)
        return self.bounded(OPS[kind](x, y))

    def expr(self, n):
        self.tick()
        if isinstance(n, ast.Constant):
            if self.math:
                require(type(n.value) in (int, float))
                if type(n.value) is float:
                    raw = ast.get_source_segment(self.text, n)
                    require(re.fullmatch(r"[0-9]*\.[0-9]+", raw))
                    return self.bounded(Fraction(raw))
            return self.bounded(n.value)
        if isinstance(n, ast.Name):
            return self.env[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            x = self.expr(n.operand)
            require(type(x) in (int, Fraction))
            return -x if isinstance(n.op, ast.USub) else x
        if isinstance(n, ast.BinOp):
            return self.binary(type(n.op), self.expr(n.left), self.expr(n.right))
        if self.math:
            raise Unsupported()
        if isinstance(n, (ast.Tuple, ast.List)):
            values = [self.expr(e) for e in n.elts]
            return self.bounded(tuple(values) if isinstance(n, ast.Tuple) else values)
        if isinstance(n, ast.Dict):
            return self.bounded(
                {
                    self.expr(k): self.expr(v)
                    for k, v in zip(n.keys, n.values, strict=True)
                }
            )
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            return CMP[type(n.ops[0])](self.expr(n.left), self.expr(n.comparators[0]))
        if isinstance(n, ast.IfExp):
            return self.expr(n.body if self.expr(n.test) else n.orelse)
        if isinstance(n, ast.Subscript):
            return self.expr(n.value)[self.expr(n.slice)]
        if isinstance(n, ast.ListComp):
            return self.comprehension(n)
        if isinstance(n, ast.Call) and not n.keywords and isinstance(n.func, ast.Name):
            name = n.func.id
            require(
                name not in self.env
                and name in ("abs", "sum", "min", "max", "sorted", "len", "range")
            )
            args = []
            for a in n.args:
                if isinstance(a, ast.GeneratorExp):
                    require(name in ("sum", "min", "max", "sorted"))
                    args.append(self.comprehension(a))
                else:
                    args.append(self.expr(a))
            if name == "range":
                seq = range(*args)
                require(len(seq) <= 160)
                # A range is allowed as an iterator only.
                return seq
            require(len(args) == 1)
            return self.bounded(
                {
                    "abs": abs,
                    "sum": sum,
                    "min": min,
                    "max": max,
                    "sorted": sorted,
                    "len": len,
                }[name](args[0])
            )
        raise Unsupported()

    def comprehension(self, n):
        require(len(n.generators) == 1)
        loop = n.generators[0]
        require(not loop.is_async)
        saved = self.env.copy()
        out = []
        for item in self.expr(loop.iter):
            self.tick()
            self.bind(loop.target, item)
            if all(self.expr(i) for i in loop.ifs):
                out.append(self.expr(n.elt))
                self.bounded(out)
        self.env = saved
        return self.bounded(out)

    def statements(self, body):
        for n in body:
            self.tick()
            if isinstance(n, ast.Assign) and len(n.targets) == 1:
                self.bind(n.targets[0], self.expr(n.value))
            elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                self.bind(
                    n.target,
                    self.binary(type(n.op), self.expr(n.target), self.expr(n.value)),
                )
            elif isinstance(n, ast.For) and not n.orelse:
                for value in self.expr(n.iter):
                    self.steps += 1
                    self.bind(n.target, value)
                    self.statements(n.body)
            elif isinstance(n, ast.If):
                self.statements(n.body if self.expr(n.test) else n.orelse)
            else:
                raise Unsupported()

    def run(self):
        # ast.parse builds syntax only. No eval, exec, bytecode or user-defined calls.
        require(self.text.count("(") < 80 and self.text.count("[") < 80)
        nodes = ast.parse(self.text)
        require(
            len(list(ast.walk(nodes))) <= 250
            and nodes.body
            and isinstance(nodes.body[-1], ast.Expr)
        )
        last = nodes.body[-1].value
        if self.math:
            require(len(nodes.body) == 1)
            value = self.expr(last)
            if isinstance(value, Fraction):
                if value.denominator == 1:
                    value = value.numerator
                else:
                    return Evidence(
                        "Exact rational arithmetic",
                        str(value),
                        f"{self.text} ≈ {float(value):.12g}",
                    )
            return Evidence("Exact arithmetic", value, f"{self.text} = {value}")
        self.statements(nodes.body[:-1])
        if (
            isinstance(last, ast.Call)
            and isinstance(last.func, ast.Name)
            and last.func.id == "print"
        ):
            require(
                len(last.args) == 1 and not last.keywords and "print" not in self.env
            )
            last = last.args[0]
        value = self.expr(last)
        require(type(value) in (list, str, int, bool, type(None)))
        return Evidence(
            "Python subset · value",
            value,
            f"Final expression: {ast.unparse(last)[:220]}. For-loop iterations: {self.steps}. Evaluated only this example, not arbitrary Python.",
        )


def serial(schedule):
    text = schedule.strip()
    pattern = r"([rw])([a-z0-9_]+)\(([a-zA-Z0-9_]+)\)"
    require(re.fullmatch(r"(?i)" + pattern + "(?:[ ,\t\n;]+" + pattern + ")*", text))
    events = re.findall(pattern, text, flags=re.IGNORECASE)
    require(2 <= len(events) <= 100)
    graph = TopologicalSorter()
    edges = set()
    for i, (action, txn, obj) in enumerate(events):
        graph.add(txn)
        for prev, other, item in events[:i]:
            if txn != other and obj == item and "w" in (action + prev).lower():
                graph.add(txn, other)
                edges.add((other, txn))
    try:
        order = list(graph.static_order())
        return Evidence(
            "Conflict serializability",
            True,
            "One serial order: "
            + " → ".join(order)
            + f". {len(edges)} precedence edges. This excludes locks and aborts.",
        )
    except CycleError as exc:
        return Evidence(
            "Conflict serializability",
            False,
            "Cycle in the precedence graph: "
            + " → ".join(exc.args[1])
            + ". Each edge comes from ordered operations on the same item with at least one write.",
        )


def inspect_request(req):
    """Only a single explicit, fresh user request can supply a check. No history, document or model input."""
    if req.get("document") or req.get("history"):
        return None
    q = req["question"].strip()
    if len(q) > 6000:
        return None
    match = re.fullmatch(r"([^`]*)```(\w*)[ \t]*\n(.*?)\n```([^`]*)", q, re.DOTALL)
    if not match:
        match = re.fullmatch(r"([^`]*)`()([^`]+)`([^`]*)", q, re.DOTALL)
    if match:
        pre, kind, text, post = match.groups()
        cue = (pre + " " + post).lower()
        kind = kind.lower()
        text = text.strip()
    else:
        cue = q.lower()
        text = re.sub(r"(?i)^(?:calculate|evaluate|what is|compute)\s+", "", q).rstrip(
            " ?"
        )
        kind = ""
        if not re.fullmatch(r"[0-9+*/%(). \t-]+", text):
            return None
    if len(text) > 4096 or not text:
        return None
    if re.search(
        r"\b(why|fix|improve|refactor|rewrite|design|explain|review|instead|change|without|don't|avoid)\b",
        cue,
    ):
        return None
    try:
        if kind in ("", "sql", "sqlite") and re.match(
            r"(?i)^(select|with|values)\b", text
        ):
            if not re.search(r"\b(sqlite|rows?|result|returns?|query|output)\b", cue):
                return None
            receipt = query(text)
        elif (
            kind in ("", "schedule", "text") and "conflict" in cue and "serializ" in cue
        ):
            receipt = serial(text)
        elif (
            kind in ("py", "python", "")
            and re.search(r"\b(python|prints?|output|return|evaluate|value)\b", cue)
            and (kind or "python" in cue)
        ):
            receipt = Trace(text, False).run()
        elif kind in ("", "math", "text") and re.fullmatch(r"[0-9+*/%(). \t-]+", text):
            receipt = Trace(text, True).run()
        else:
            return None
        receipt.render()
        return receipt
    except (
        ValueError,
        OverflowError,
        OSError,
        TypeError,
        LookupError,
        ArithmeticError,
        SyntaxError,
        RecursionError,
        sqlite3.Error,
        MemoryError,
    ):
        return None
