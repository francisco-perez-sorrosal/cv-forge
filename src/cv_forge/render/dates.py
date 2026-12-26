"""How the data writes dates: 'YYYY' or 'YYYY-MM', split for the formatters."""

from __future__ import annotations

MONTH_NAMES = {
    "01": "Jan",
    "02": "Feb",
    "03": "Mar",
    "04": "Apr",
    "05": "May",
    "06": "Jun",
    "07": "Jul",
    "08": "Aug",
    "09": "Sep",
    "10": "Oct",
    "11": "Nov",
    "12": "Dec",
}


def parse_date(date_str: str) -> tuple[str, str]:
    """Parse 'YYYY' or 'YYYY-MM' into (year, month) tuple."""
    parts = date_str.split("-")
    year = parts[0]
    month = parts[1] if len(parts) > 1 else ""
    return year, month
