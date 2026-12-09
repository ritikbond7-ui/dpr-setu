"""A small, safe evaluator for the arithmetic subset of spreadsheet
formulas that DPR estimate workbooks actually use.

Supported: ``+ - * /`` with parentheses, unary ``+``/``-``, postfix
``%``, cell references (optionally sheet-qualified, ``$`` allowed),
ranges inside aggregate functions, and the functions SUM, ROUND,
ROUNDUP, ROUNDDOWN, ABS, MIN, MAX — with Excel semantics (percent
literals, ROUND half away from zero, SUM ignoring text/empty cells in
references but propagating error values). Anything else (lookups, text
functions, defined names, array formulas) evaluates to None — "not
verifiable" — never to a guess.

Values come from a resolver callback ``resolve(sheet, coord)`` supplied
by the caller, so the same evaluator serves the pipeline (cached values
with recursive formula evaluation for broken precedents) and the
seeded-test harness (post-restore value maps). A resolver returns a
number, a string, or None (empty / unknown). Error literals returned by
a resolver propagate as evaluation failure, as they would in Excel.
"""

from __future__ import annotations

import math
import re

ERROR_STRINGS = {"#VALUE!", "#NAME?", "#REF!", "#DIV/0!", "#N/A",
                 "#NUM!", "#NULL!"}

_TOKEN_RE = re.compile(r"""
    \s*(?:
    (?P<num>\d+(?:\.\d+)?|\.\d+)
  | (?P<qs>'[^']+')
  | (?P<ident>[A-Za-z_][A-Za-z0-9_.]*)
  | (?P<op>[+\-*/(),:!%])
    )""", re.X)

_REF_RE = re.compile(r"^[A-Za-z]{1,3}\d+$")
_FUNCTIONS = {"SUM", "ROUND", "ROUNDUP", "ROUNDDOWN", "ABS", "MIN", "MAX"}


class _Fail(Exception):
    pass


def _tokenise(body: str):
    tokens = []
    pos = 0
    while pos < len(body):
        m = _TOKEN_RE.match(body, pos)
        if not m:
            if body[pos:].strip() == "":
                break
            raise _Fail(f"untokenisable at {body[pos:pos + 12]!r}")
        pos = m.end()
        if m.group("num") is not None:
            tokens.append(("num", float(m.group("num"))))
        elif m.group("qs") is not None:
            tokens.append(("sheet", m.group("qs")[1:-1].replace("''", "'")))
        elif m.group("ident") is not None:
            tokens.append(("ident", m.group("ident")))
        else:
            tokens.append(("op", m.group("op")))
    return tokens


class _Parser:
    def __init__(self, tokens, own_sheet, resolve):
        self.toks = tokens
        self.i = 0
        self.own = own_sheet
        self.resolve = resolve

    # -- token helpers -------------------------------------------------
    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def next(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect_op(self, op):
        kind, val = self.next()
        if kind != "op" or val != op:
            raise _Fail(f"expected {op!r}")

    # -- values ----------------------------------------------------------
    def num(self, v) -> float:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise _Fail("not a number")
        return float(v)

    def deref(self, ref) -> float:
        """Resolve a ('ref', sheet, coord) to a number (SUM semantics are
        handled separately); error values and text fail."""
        _tag, sheet, coord = ref
        v = self.resolve(sheet, coord)
        if isinstance(v, str) and v in ERROR_STRINGS:
            raise _Fail("error precedent")
        return self.num(v)

    def as_num(self, v) -> float:
        """Coerce an operand to a number, dereferencing a bare ref."""
        if isinstance(v, tuple):
            if v[0] == "ref":
                return self.deref(v)
            raise _Fail("range used as a value")
        return self.num(v)

    # -- grammar ---------------------------------------------------------
    def parse(self):
        v = self.expr()
        if self.i != len(self.toks):
            raise _Fail("trailing tokens")
        return v

    def expr(self):
        v = self.term()
        while True:
            kind, val = self.peek()
            if kind == "op" and val in ("+", "-"):
                self.next()
                rhs = self.as_num(self.term())
                lhs = self.as_num(v)
                v = lhs + rhs if val == "+" else lhs - rhs
            else:
                return v

    def term(self):
        v = self.factor()
        while True:
            kind, val = self.peek()
            if kind == "op" and val in ("*", "/"):
                self.next()
                rhs = self.as_num(self.factor())
                lhs = self.as_num(v)
                if val == "*":
                    v = lhs * rhs
                else:
                    if rhs == 0:
                        raise _Fail("division by zero")
                    v = lhs / rhs
            else:
                return v

    def factor(self):
        kind, val = self.peek()
        if kind == "op" and val in ("+", "-"):
            self.next()
            v = self.as_num(self.factor())
            return v if val == "+" else -v
        v = self.primary()
        while True:
            kind, val = self.peek()
            if kind == "op" and val == "%":
                self.next()
                v = self.as_num(v) / 100.0
            else:
                return v

    def primary(self):
        kind, val = self.next()
        if kind == "num":
            return val
        if kind == "op" and val == "(":
            v = self.expr()
            self.expect_op(")")
            return v
        if kind in ("ident", "sheet"):
            sheet = self.own
            name = val
            if kind == "sheet" or self.peek() == ("op", "!"):
                if kind == "ident":
                    self.expect_op("!")
                else:
                    self.expect_op("!")
                sheet = name
                k2, v2 = self.next()
                if k2 != "ident" or not _REF_RE.match(v2):
                    raise _Fail("expected cell ref after sheet prefix")
                return self._maybe_range(sheet, v2.upper())
            if self.peek() == ("op", "("):
                return self.function(name.upper())
            if _REF_RE.match(name):
                return self._maybe_range(sheet, name.upper())
            raise _Fail(f"unsupported name {name!r}")
        raise _Fail("unexpected token")

    def _maybe_range(self, sheet, coord):
        if self.peek() == ("op", ":"):
            self.next()
            k2, v2 = self.next()
            sheet2 = sheet
            if k2 == "sheet" or (k2 == "ident" and self.peek() == ("op", "!")):
                sheet2 = v2
                self.expect_op("!")
                k2, v2 = self.next()
            if k2 != "ident" or not _REF_RE.match(v2):
                raise _Fail("bad range end")
            return ("range", sheet2, coord, v2.upper())
        return ("ref", sheet, coord)

    # -- functions ---------------------------------------------------------
    def _aggregate(self, args, fn):
        vals = []
        for a in args:
            if isinstance(a, tuple) and a[0] == "ref":
                v = self.resolve(a[1], a[2])
                if v is None:
                    continue
                if isinstance(v, str):
                    if v in ERROR_STRINGS:
                        raise _Fail("error precedent")
                    continue  # SUM ignores text in referenced cells
                vals.append(self.num(v))
            elif isinstance(a, tuple) and a[0] == "range":
                _tag, sheet, c1, c2 = a
                for coord in _range_coords(c1, c2):
                    v = self.resolve(sheet, coord)
                    if v is None:
                        continue
                    if isinstance(v, str):
                        if v in ERROR_STRINGS:
                            raise _Fail("error precedent")
                        continue
                    vals.append(self.num(v))
            else:
                vals.append(self.as_num(a))
        return fn(vals)

    def function(self, name):
        if name not in _FUNCTIONS:
            raise _Fail(f"unsupported function {name}")
        self.expect_op("(")
        args = []
        if self.peek() != ("op", ")"):
            while True:
                args.append(self.expr())
                if self.peek() == ("op", ","):
                    self.next()
                    continue
                break
        self.expect_op(")")
        if name == "SUM":
            return self._aggregate(args, sum)
        if name == "MIN":
            return self._aggregate(args, lambda vs: min(vs) if vs else 0.0)
        if name == "MAX":
            return self._aggregate(args, lambda vs: max(vs) if vs else 0.0)
        if name == "ABS":
            if len(args) != 1:
                raise _Fail("ABS arity")
            return abs(self.as_num(args[0]))
        # ROUND family: (x, digits)
        if len(args) not in (1, 2):
            raise _Fail("ROUND arity")
        x = self.as_num(args[0])
        digits = int(self.as_num(args[1])) if len(args) == 2 else 0
        return _round_excel(x, digits, name)


def _round_excel(x: float, digits: int, mode: str) -> float:
    factor = 10.0 ** digits
    scaled = abs(x) * factor
    if mode == "ROUND":
        out = math.floor(scaled + 0.5 + 1e-9) / factor
    elif mode == "ROUNDUP":
        out = math.ceil(scaled - 1e-9) / factor
    else:  # ROUNDDOWN
        out = math.floor(scaled + 1e-9) / factor
    return math.copysign(out, x)


def _split_coord(coord: str):
    m = re.fullmatch(r"([A-Z]+)(\d+)", coord)
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - 64)
    return col, int(m.group(2))


def _col_letter(col: int) -> str:
    out = ""
    while col > 0:
        col, rem = divmod(col - 1, 26)
        out = chr(65 + rem) + out
    return out


def _range_coords(c1: str, c2: str):
    col1, row1 = _split_coord(c1)
    col2, row2 = _split_coord(c2)
    if (col2 - col1 + 1) * (row2 - row1 + 1) > 200000:
        raise _Fail("range too large")
    for col in range(min(col1, col2), max(col1, col2) + 1):
        for row in range(min(row1, row2), max(row1, row2) + 1):
            yield f"{_col_letter(col)}{row}"


def evaluate_formula(formula, own_sheet, resolve):
    """Evaluate ``formula`` (with or without the leading '=') over the
    resolver's values. Returns a float for arithmetic results, the
    resolved value itself for a bare single-reference formula (which may
    be a string), or None when the formula is outside the supported
    subset or a precedent is unusable."""
    if not isinstance(formula, str):
        return None
    body = formula.strip()
    if body.startswith("="):
        body = body[1:].strip()
    if body.startswith("+"):
        body = body[1:].strip()
    if not body or body in ERROR_STRINGS:
        return None
    try:
        parser = _Parser(_tokenise(body), own_sheet, resolve)
        v = parser.parse()
    except _Fail:
        return None
    except Exception:
        return None
    if isinstance(v, tuple) and v and v[0] == "ref":
        return resolve(v[1], v[2])
    if isinstance(v, tuple):
        return None  # a bare range is not a value
    return v
