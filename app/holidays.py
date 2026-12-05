"""Finnish public holidays, worked out for any year (no internet needed)."""
from __future__ import annotations

from datetime import date, timedelta

# key, Finnish, English — in calendar order
NAMES = {
    "new_year": ("Uudenvuodenpäivä", "New Year's Day"),
    "epiphany": ("Loppiainen", "Epiphany"),
    "good_friday": ("Pitkäperjantai", "Good Friday"),
    "easter": ("Pääsiäispäivä", "Easter Sunday"),
    "easter_monday": ("2. pääsiäispäivä", "Easter Monday"),
    "may_day": ("Vappu", "May Day"),
    "ascension": ("Helatorstai", "Ascension Day"),
    "midsummer_eve": ("Juhannusaatto", "Midsummer Eve"),
    "midsummer": ("Juhannuspäivä", "Midsummer Day"),
    "all_saints": ("Pyhäinpäivä", "All Saints' Day"),
    "independence": ("Itsenäisyyspäivä", "Independence Day"),
    "christmas_eve": ("Jouluaatto", "Christmas Eve"),
    "christmas": ("Joulupäivä", "Christmas Day"),
    "boxing_day": ("Tapaninpäivä", "Boxing Day"),
}


def easter(year: int) -> date:
    """Easter Sunday (Gregorian calendar; the anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7   # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _weekday_between(year: int, month: int, first_day: int, weekday: int) -> date:
    """The given weekday (0 = Monday) in the 7 days starting on first_day of the month."""
    d = date(year, month, first_day)
    return d + timedelta(days=(weekday - d.weekday()) % 7)


def public_holidays(year: int) -> list[tuple[date, str]]:
    """(date, key) for every public holiday of the year, in date order."""
    e = easter(year)
    midsummer = _weekday_between(year, 6, 20, 5)            # Saturday 20.–26.6.
    days = [
        (date(year, 1, 1), "new_year"),
        (date(year, 1, 6), "epiphany"),
        (e - timedelta(days=2), "good_friday"),
        (e, "easter"),
        (e + timedelta(days=1), "easter_monday"),
        (date(year, 5, 1), "may_day"),
        (e + timedelta(days=39), "ascension"),
        (midsummer - timedelta(days=1), "midsummer_eve"),
        (midsummer, "midsummer"),
        (_weekday_between(year, 10, 31, 5), "all_saints"),  # Saturday 31.10.–6.11.
        (date(year, 12, 6), "independence"),
        (date(year, 12, 24), "christmas_eve"),
        (date(year, 12, 25), "christmas"),
        (date(year, 12, 26), "boxing_day"),
    ]
    return sorted(days)
