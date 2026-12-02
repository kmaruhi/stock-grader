from datetime import date, datetime, timezone

import market_clock
from stock_grader.market import EARLY_CLOSES, MARKET_HOLIDAYS, is_open, is_trading_day, sessions


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_open_during_new_york_hours_winter_and_summer():
    assert is_open(utc(2026, 12, 2, 15, 0))  # 10 h à New York (heure d'hiver, UTC-5)
    assert not is_open(utc(2026, 12, 2, 14, 0))  # 9 h : pas encore ouvert
    assert not is_open(utc(2026, 12, 2, 21, 30))  # 16 h 30 : fermé
    assert is_open(utc(2026, 6, 10, 13, 45))  # 9 h 45 à New York (heure d'été, UTC-4)


def test_closed_weekends_and_holidays():
    assert not is_trading_day(date(2026, 12, 5))  # samedi
    assert not is_trading_day(date(2026, 12, 25))  # Noël
    assert not is_open(utc(2026, 11, 26, 16, 0))  # Thanksgiving


def test_next_session_after_friday_close_is_monday():
    first = sessions(utc(2026, 12, 4, 22, 0))[0]
    assert first == (utc(2026, 12, 7, 14, 30), utc(2026, 12, 7, 21, 0))


def test_early_close_at_one_pm():
    first = sessions(utc(2026, 11, 27, 15, 0))[0]
    assert first[1] == utc(2026, 11, 27, 18, 0)  # 13 h à New York


def test_holiday_lists_are_weekdays():
    assert all(d.weekday() < 5 for d in MARKET_HOLIDAYS | EARLY_CLOSES)


def test_session_data_in_milliseconds():
    data = market_clock.session_data(utc(2026, 12, 4, 22, 0))
    assert data[0] == [int(utc(2026, 12, 7, 14, 30).timestamp() * 1000), int(utc(2026, 12, 7, 21, 0).timestamp() * 1000)]
