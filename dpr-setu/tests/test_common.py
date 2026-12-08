"""Unit tests for dprsetu.common — chainage / number / money helpers."""

import pytest

from dprsetu.common import (fmt_chainage, fmt_money, is_error_value,
                            money_close, parse_chainage, parse_number)


@pytest.mark.parametrize("text,expected", [
    ("116+670", 116670.0),
    ("116+670.00m", 116670.0),
    ("000+050", 50.0),
    (116670, 116670.0),
    (116670.5, 116670.5),
    (None, None),
    ("not a chainage", None),
])
def test_parse_chainage(text, expected):
    assert parse_chainage(text) == expected


@pytest.mark.parametrize("metres,expected", [
    (116670.0, "116+670"),
    (50.0, "0+050"),
    (116670.5, "116+670.50"),
])
def test_fmt_chainage(metres, expected):
    assert fmt_chainage(metres) == expected


def test_chainage_round_trip():
    assert parse_chainage(fmt_chainage(172900.0)) == 172900.0


@pytest.mark.parametrize("text,expected", [
    ("8,403.53", 8403.53),
    ("300.000m", 300.0),
    ("100 km/h", 100.0),
    (42, 42.0),
    (None, None),
    ("no digits", None),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_fmt_money_indian_grouping():
    assert fmt_money(12345678.5) == "Rs. 1,23,45,678.50"
    assert fmt_money(1000.0) == "Rs. 1,000.00"
    assert fmt_money(-2500.0) == "-Rs. 2,500.00"


def test_money_close_tolerances():
    assert money_close(100.0, 101.0)                      # within Rs. 2 abs tol
    assert money_close(1_000_000.0, 1_000_400.0)          # within 0.05% rel tol
    assert not money_close(100.0, 200.0)
    assert not money_close(1_000_000.0, 1_001_000.0)


@pytest.mark.parametrize("value,expected", [
    ("#REF!", True), (" #VALUE! ", True), ("#DIV/0!", True),
    ("#REF", False), ("normal text", False), (123, False), (None, False),
])
def test_is_error_value(value, expected):
    assert is_error_value(value) is expected
