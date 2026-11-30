# bank_holidays.py
"""England and Wales bank holidays and the Christmas shutdown, worked out by the app so nobody
has to type them in.

Added Dec 2026: the Holiday tab's list was empty on prod, so bank holidays were being counted as
working days. These are added to that list wherever it is read - the delivery date (main.py)
and the SharePoint production dates (sharepoint_production.py). The Holiday tab is still used
for anything else, such as a one-off extra bank holiday (a coronation, a jubilee), which can't
be worked out in advance.

Christmas shutdown: 24 December to 1 January every year, all days off.

The rules (gov.uk):
- New Year's Day, 1 January
- Good Friday and Easter Monday
- Early May bank holiday: first Monday in May
- Spring bank holiday: last Monday in May
- Summer bank holiday: last Monday in August
- Christmas Day and Boxing Day
If New Year's Day, Christmas Day or Boxing Day falls on a weekend, the next weekday(s) off are
used instead.
"""
import datetime
from functools import lru_cache


def easter_sunday(year):
    """Easter Sunday (Gregorian calendar, Anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return datetime.date(year, month, day + 1)


def _first_monday(year, month):
    d = datetime.date(year, month, 1)
    return d + datetime.timedelta(days=(0 - d.weekday()) % 7)


def _last_monday(year, month):
    d = datetime.date(year + (month == 12), month % 12 + 1, 1) - datetime.timedelta(days=1)
    return d - datetime.timedelta(days=d.weekday())


@lru_cache(maxsize=None)
def bank_holidays(year):
    """The bank holidays in England and Wales for one year, as a sorted tuple of dates."""
    easter = easter_sunday(year)
    days = {
        easter - datetime.timedelta(days=2),  # Good Friday
        easter + datetime.timedelta(days=1),  # Easter Monday
        _first_monday(year, 5),               # Early May
        _last_monday(year, 5),                # Spring
        _last_monday(year, 8),                # Summer
    }
    # New Year's Day: a Saturday or Sunday moves to the Monday.
    new_year = datetime.date(year, 1, 1)
    while new_year.weekday() >= 5:
        new_year += datetime.timedelta(days=1)
    days.add(new_year)
    # Christmas and Boxing Day: each moves to the next weekday not already taken.
    for d in (datetime.date(year, 12, 25), datetime.date(year, 12, 26)):
        while d.weekday() >= 5 or d in days:
            d += datetime.timedelta(days=1)
        days.add(d)
    return tuple(sorted(days))


def christmas_shutdown(year):
    """The Christmas shutdown: 24 December to 1 January, every year (decided Nov 2026)."""
    return datetime.date(year, 12, 24), datetime.date(year + 1, 1, 1)


def bank_holiday_ranges(today=None):
    """Bank holidays and the Christmas shutdown, from last year to two years ahead, as
    (start, end) ranges like the Holiday tab's list, so they can simply be added to it."""
    year = (today or datetime.date.today()).year
    years = range(year - 1, year + 3)
    return ([(d, d) for y in years for d in bank_holidays(y)]
            + [christmas_shutdown(y) for y in years])
