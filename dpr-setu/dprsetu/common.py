"""Shared parsing helpers: chainages, numbers, money formatting, tolerances.

Highway DPRs write chainages as ``116+670`` (km + m). All chainage arithmetic in
DPR-Setu is done in metres (float) after parsing with :func:`parse_chainage`.
"""

from __future__ import annotations

import re
from typing import Optional

_CHAINAGE_RE = re.compile(r"^(\d{1,3})\+(\d{1,3}(?:\.\d+)?)$")
_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def parse_chainage(text) -> Optional[float]:
    """Parse '116+670' / '116+670.00m' / 116670 into metres, else None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip().replace("m", "").replace("M", "").strip()
    m = _CHAINAGE_RE.match(s)
    if m:
        return int(m.group(1)) * 1000 + float(m.group(2))
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def fmt_chainage(metres: float) -> str:
    """Format metres back to '116+670' style."""
    km = int(metres // 1000)
    m = metres - km * 1000
    if abs(m - round(m)) < 0.01:
        return f"{km}+{int(round(m)):03d}"
    return f"{km}+{m:06.2f}"


def parse_number(text) -> Optional[float]:
    """Extract the first plain number from a cell / string like '8,403.53' or '300.000m'."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    m = _NUMBER_RE.search(str(text))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


# Alias used by the check modules (cell-value -> number coercion).
to_number = parse_number


def fmt_money(value: float) -> str:
    """Format a rupee amount with Indian digit grouping, 2 decimals."""
    sign = "-" if value < 0 else ""
    value = abs(value)
    rupees = f"{value:,.2f}"
    # Convert western grouping to Indian grouping (last 3, then pairs).
    intpart, _, frac = rupees.partition(".")
    intpart = intpart.replace(",", "")
    if len(intpart) > 3:
        head, tail = intpart[:-3], intpart[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        intpart = ",".join(parts + [tail])
    return f"{sign}Rs. {intpart}.{frac}"


def money_close(a: float, b: float, abs_tol: float = 2.0, rel_tol: float = 0.0005) -> bool:
    """True when two rupee amounts agree within rounding tolerance.

    LEGACY loose band — kept only for backward compatibility. Its 0.05%
    relative term is ≈₹1.58 lakh on a ₹31.6 crore line, which swallows
    every last-two-digit swap at DPR scale (review-pass seeded test: 0/10 on
    money digit swaps). New and audited call sites use the tiered helpers
    below instead; do not add new call sites with these defaults.
    """
    return abs(a - b) <= max(abs_tol, abs(b) * rel_tol)


# ---------------------------------------------------------------------------
# Tiered money comparison (tiered tolerance)
#
# Tier 1 — EXACT-EXPECTATION: the two sides are supposed to be the SAME
# number recomputed (quantity x rate, sum of lines vs stated total, RECAP
# line vs the abstract total it books, printed column sum vs Grand Total).
# Only paise / small-rupee rounding is legitimate, so there is NO relative
# term: a percentage of a crore-scale value is exactly the hole digit swaps
# fell through in the review pass.
#
# Tier 2 — ROUNDING-CHAIN: one side is derived from the other through a
# percentage or a printed/rounded restatement (Labour Cess = 1% of civil,
# GST = 18% of (A), Main-Report printed whole-rupee tables). A documented
# absolute allowance (₹100–₹1,000 at the call site) covers the chain, but
# the relative term is still zero — previously the default rel_tol
# silently widened e.g. the ₹1,000 GST allowance to ≈₹75,000.
# ---------------------------------------------------------------------------

EXACT_ABS_TOL = 2.0


def money_close_exact(a: float, b: float, abs_tol: float = EXACT_ABS_TOL) -> bool:
    """Tier 1: True when two amounts agree to paise/small-rupee rounding."""
    return abs(a - b) <= abs_tol


def money_close_chain(a: float, b: float, abs_tol: float) -> bool:
    """Tier 2: True within a documented absolute rounding-chain allowance."""
    return abs(a - b) <= abs_tol


def _paise_digits(value: float) -> str:
    """Digit string of a rupee amount in paise (sign dropped).

    Comparing in paise keeps a transposition inside the rupee part
    adjacent in the string even when paise digits follow it.
    """
    return str(int(round(abs(value) * 100)))


def digit_relation(a: float, b: float) -> Optional[str]:
    """Digit-level relation between two differing amounts, else None.

    Returns:
      * ``"transposition"`` — exactly two adjacent digits are swapped
        (the classic last-two-digits swap: …902 → …920);
      * ``"digit-permutation"`` — same multiset of digits, rearranged,
        but not a single adjacent transposition;
      * ``"substitution"`` — exactly one digit differs, at a high place
        (₹100 place or above, so paise/tens noise cannot trigger it).

    Both amounts are compared as paise digit strings of equal length;
    amounts of different digit lengths cannot stand in any of these
    relations and return None, as do equal amounts.
    """
    if a is None or b is None:
        return None
    sa, sb = _paise_digits(a), _paise_digits(b)
    if sa == sb or len(sa) != len(sb):
        return None
    diffs = [i for i, (x, y) in enumerate(zip(sa, sb)) if x != y]
    if len(diffs) == 2 and diffs[1] == diffs[0] + 1:
        i, j = diffs
        if sa[i] == sb[j] and sa[j] == sb[i]:
            return "transposition"
    if len(diffs) == 1:
        # Place of the differing digit, counted in paise digits from the
        # right: >= 4 means the ₹100 place or higher.
        if len(sa) - 1 - diffs[0] >= 4:
            return "substitution"
        return None
    if sorted(sa) == sorted(sb):
        return "digit-permutation"
    return None


def money_mismatch_kind(a: float, b: float,
                        chain_abs_tol: Optional[float] = None) -> Optional[str]:
    """Classify a money disagreement for the report layer.

    None when the amounts agree within the Tier-1 exact band; otherwise
    ``"transposition"`` / ``"digit-swap"`` when :func:`digit_relation`
    holds exactly, ``"rounding"`` when the difference fits the call
    site's documented rounding-chain allowance (``chain_abs_tol``), and
    ``"other"`` for any remaining genuine disagreement.
    """
    if a is None or b is None:
        return None
    if money_close_exact(a, b):
        return None
    relation = digit_relation(a, b)
    if relation == "transposition":
        return "transposition"
    if relation in ("digit-permutation", "substitution"):
        return "digit-swap"
    if chain_abs_tol is not None and abs(a - b) <= chain_abs_tol:
        return "rounding"
    return "other"


def mismatch_note(a: float, b: float,
                  chain_abs_tol: Optional[float] = None) -> str:
    """One-sentence annotation for a finding, or '' when not applicable."""
    kind = money_mismatch_kind(a, b, chain_abs_tol=chain_abs_tol)
    if kind == "transposition":
        return (" The two amounts differ only by a transposition of two "
                "adjacent digits — a digit-swap error pattern, not rounding.")
    if kind == "digit-swap":
        return (" The two amounts use the same digits rearranged (or one "
                "high-place digit substituted) — a digit-swap error "
                "pattern, not rounding.")
    return ""


def is_error_value(value) -> bool:
    """True for spreadsheet error literals such as #REF!, #N/A, #VALUE!."""
    return isinstance(value, str) and value.strip() in {
        "#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!",
    }
