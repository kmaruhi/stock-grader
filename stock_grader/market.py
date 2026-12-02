"""Horaires de la Bourse de New York (NYSE / Nasdaq) : séances, jours fériés, demi-journées.

Les heures sont celles de New York (9 h 30 → 16 h, du lundi au vendredi) ; le passage à
l'heure d'été/hiver est géré par zoneinfo. Les jours fériés sont publiés par le NYSE :
la liste doit être complétée chaque année (voir MARKET_HOLIDAYS).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
OPEN = time(9, 30)
CLOSE = time(16, 0)
EARLY_CLOSE = time(13, 0)

# Jours fériés du NYSE (bourse fermée toute la journée). Source : nyse.com/markets/hours-calendars
MARKET_HOLIDAYS = {
    # 2026
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    # 2027
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}

# Demi-journées : fermeture à 13 h (New York).
EARLY_CLOSES = {date(2026, 11, 27), date(2026, 12, 24), date(2027, 11, 26)}


def is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day not in MARKET_HOLIDAYS


def sessions(now: datetime, days: int = 30) -> list[tuple[datetime, datetime]]:
    """Séances (ouverture, fermeture) en UTC, de la séance du jour aux `days` jours suivants.

    Les séances déjà terminées sont omises : la première est la séance en cours ou la prochaine.
    """
    now_utc = now.astimezone(timezone.utc)
    start = now_utc.astimezone(NEW_YORK).date()
    result = []
    for offset in range(days + 1):
        day = start + timedelta(days=offset)
        if not is_trading_day(day):
            continue
        close_time = EARLY_CLOSE if day in EARLY_CLOSES else CLOSE
        opening = datetime.combine(day, OPEN, NEW_YORK).astimezone(timezone.utc)
        closing = datetime.combine(day, close_time, NEW_YORK).astimezone(timezone.utc)
        if closing > now_utc:
            result.append((opening, closing))
    return result


def is_open(now: datetime) -> bool:
    upcoming = sessions(now, days=0)
    return bool(upcoming) and upcoming[0][0] <= now.astimezone(timezone.utc) < upcoming[0][1]
