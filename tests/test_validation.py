"""Tests for the checking rules on their own, without the web app."""
from decimal import Decimal

import pytest

from app.services.validation import parse_date, rupees_to_paise


@pytest.mark.parametrize(
    "value, paise",
    [
        (250, 25000),
        ("250", 25000),
        ("250.5", 25050),
        (Decimal("250.50"), 25050),
        (Decimal("0.29"), 29),  # as a float, 0.29 * 100 gives 28.999...
        ("0.01", 1),
        (Decimal("2.5E2"), 25000),
        ("100000000", 10_000_000_000),
    ],
)
def test_rupees_become_paise_exactly(value, paise):
    assert rupees_to_paise(value) == paise


@pytest.mark.parametrize(
    "value",
    [
        0, -1, "0", "-5", "", "abc", "1,000", " 10", "1e3", "10.555",
        True, None, [], 250.5, 100000001,
        Decimal("10.555"), Decimal("100.00000000000000000000000000001"),
        Decimal("1E+999999999"), Decimal("1E-999999999"), Decimal("NaN"),
    ],
)
def test_bad_amounts_are_refused(value):
    with pytest.raises(ValueError):
        rupees_to_paise(value)


def test_leap_day_is_accepted():
    assert parse_date("2028-02-29") == "2028-02-29"


@pytest.mark.parametrize(
    "value",
    ["2026-02-29", "2026-13-01", "31-12-2026", "2026-1-1", "20261231", "", 2026],
)
def test_bad_dates_are_refused(value):
    with pytest.raises(ValueError):
        parse_date(value)
