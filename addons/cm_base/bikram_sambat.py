"""Bikram Sambat (BS) <-> Gregorian (AD) conversion from a verified lookup table.

BS month lengths follow no formula, so they come from data: static/bs_calendar.json holds the majority
vote of three independent open-source tables (each year agreed by at least two), BS 2000-2086 =
14 Apr 1943 - 13 Apr 2030. Outside that range we return None and show "n/a" instead of guessing.
The phone app reads the same JSON (site-app/src/bs.ts), so office and site always agree.
"""
import bisect
import json
import os
from datetime import date, datetime, timedelta
from functools import lru_cache

from odoo import fields

MONTHS = ("Baishakh", "Jestha", "Asar", "Shrawan", "Bhadra", "Asoj",
          "Kartik", "Mangsir", "Poush", "Magh", "Falgun", "Chaitra")


@lru_cache(maxsize=1)
def _calendar():
    with open(os.path.join(os.path.dirname(__file__), "static", "bs_calendar.json"), encoding="utf-8") as f:
        data = json.load(f)
    year_starts, offset = [], 0  # day offset of 1 Baishakh of each year
    for months in data["months"]:
        year_starts.append(offset)
        offset += sum(months)
    return data["first_year"], date.fromisoformat(data["first_day_ad"]), data["months"], year_starts, offset


def to_bs(value):
    """AD date (or datetime) -> (year, month, day) in BS, or None outside the verified range."""
    if not value:
        return None
    if isinstance(value, datetime):
        value = value.date()
    first_year, start, months, year_starts, total = _calendar()
    days = (value - start).days
    if not 0 <= days < total:
        return None
    i = bisect.bisect_right(year_starts, days) - 1
    rest = days - year_starts[i]
    for month, length in enumerate(months[i], 1):
        if rest < length:
            return first_year + i, month, rest + 1
        rest -= length
    raise AssertionError("calendar table is inconsistent")  # unreachable with a valid table


def to_ad(year, month, day):
    """BS (year, month, day) -> AD date. Raises ValueError for impossible or unsupported dates."""
    first_year, start, months, year_starts, _total = _calendar()
    i = year - first_year
    if not (0 <= i < len(months) and 1 <= month <= 12 and 1 <= day <= months[i][month - 1]):
        raise ValueError(f"{year}-{month:02d}-{day:02d} is not a valid Bikram Sambat date in the supported range.")
    return start + timedelta(days=year_starts[i] + sum(months[i][:month - 1]) + day - 1)


def format_bs(value):
    """'1 Mangsir 2083'; '' for no date; 'n/a' outside the verified range."""
    if not value:
        return ""
    bs = to_bs(value)
    if not bs:
        return "n/a"
    year, month, day = bs
    return f"{day} {MONTHS[month - 1]} {year}"


def fiscal_year(value):
    """Nepali fiscal year (1 Shrawan - last day of Ashadh) holding an AD date: (label, first AD day, last AD day).

    None outside the verified calendar range.
    """
    bs = to_bs(value)
    if not bs:
        return None
    start = bs[0] if bs[1] >= 4 else bs[0] - 1
    try:
        first, after = to_ad(start, 4, 1), to_ad(start + 1, 4, 1)
    except ValueError:
        return None
    return f"{start}/{(start + 1) % 100:02d}", first, after - timedelta(days=1)


def bs_date_field(source, target, string="Date (BS)"):
    """Read-only Char field showing the AD date field `source` in BS. Usage: date_bs = bs_date_field("date", "date_bs")."""
    def _compute(records):
        for record in records:
            record[target] = format_bs(record[source])
    return fields.Char(string, compute=_compute, depends=[source])
