"""Source de données Yahoo Finance via la bibliothèque yfinance."""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Callable

import pandas as pd

from ..models import CompanyMatch, DataPoint, FinancialData, MetricHistory
from .base import DataSourceError

REVENUE_ROWS = ("Total Revenue", "Operating Revenue")
FCF_ROWS = ("Free Cash Flow",)
OCF_ROWS = ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
CAPEX_ROWS = ("Capital Expenditure",)


def _default_ticker_factory(symbol: str) -> Any:
    import yfinance as yf

    return yf.Ticker(symbol)


def _default_search(query: str) -> list[dict]:
    import yfinance as yf

    return yf.Search(query, max_results=10, news_count=0, lists_count=0).quotes


def _to_date(label: Any) -> date | None:
    try:
        ts = pd.Timestamp(label)
    except (TypeError, ValueError):
        return None
    if pd.isna(ts):
        return None
    return ts.date()


def _clean(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _find_row(frame: pd.DataFrame | None, candidates: tuple[str, ...]) -> pd.Series | None:
    """Première ligne existante et non entièrement vide parmi ``candidates``."""
    if frame is None or frame.empty:
        return None
    for name in candidates:
        if name in frame.index:
            row = frame.loc[name]
            if isinstance(row, pd.DataFrame):  # libellé dupliqué
                row = row.iloc[0]
            if row.notna().any():
                return row
    return None


def _series_points(row: pd.Series | None, note: str | None = None) -> list[DataPoint]:
    if row is None:
        return []
    points = []
    for label, value in row.items():
        period_end = _to_date(label)
        if period_end is not None:
            v = _clean(value)
            points.append(DataPoint(period_end, v, note if v is not None else None))
    return sorted(points, key=lambda p: p.period_end)


def _fcf_points(frame: pd.DataFrame | None) -> list[DataPoint]:
    """Free Cash Flow ; recalculé (flux opérationnel + capex) si la ligne est absente."""
    direct = _series_points(_find_row(frame, FCF_ROWS))
    ocf = {p.period_end: p.value for p in _series_points(_find_row(frame, OCF_ROWS))}
    capex = {p.period_end: p.value for p in _series_points(_find_row(frame, CAPEX_ROWS))}

    by_date = {p.period_end: p for p in direct}
    for period_end in set(ocf) | set(capex) | set(by_date):
        if by_date.get(period_end) is not None and by_date[period_end].has_value:
            continue
        o, c = ocf.get(period_end), capex.get(period_end)
        if o is not None and c is not None:
            by_date[period_end] = DataPoint(
                period_end, o + c, "FCF recalculé : flux de trésorerie opérationnel + capex"
            )
        elif period_end not in by_date:
            by_date[period_end] = DataPoint(period_end, None)
    return sorted(by_date.values(), key=lambda p: p.period_end)


def _latest(points: list[DataPoint]) -> DataPoint | None:
    with_data = [p for p in points if p.has_value]
    return with_data[-1] if with_data else None


def _ttm_from_quarters(points: list[DataPoint]) -> DataPoint | None:
    """Somme des 4 derniers trimestres, uniquement s'ils sont tous renseignés."""
    last4 = points[-4:]
    if len(last4) < 4 or not all(p.has_value for p in last4):
        return None
    # 4 trimestres consécutifs : environ 9 mois entre la fin du 1er et du 4e.
    if not 240 <= (last4[-1].period_end - last4[0].period_end).days <= 300:
        return None
    return DataPoint(
        last4[-1].period_end,
        sum(p.value for p in last4),  # type: ignore[misc]
        "TTM calculé : somme des 4 derniers trimestres",
    )


class YFinanceDataSource:
    """Récupère CA et FCF (TTM + annuels) depuis Yahoo Finance."""

    def __init__(
        self,
        ticker_factory: Callable[[str], Any] = _default_ticker_factory,
        search_function: Callable[[str], list[dict]] = _default_search,
    ):
        self._ticker_factory = ticker_factory
        self._search_function = search_function

    def search(self, query: str) -> list[CompanyMatch]:
        """Sociétés correspondant à un nom ou à un symbole (recherche Yahoo Finance)."""
        query = query.strip()
        if not query:
            return []
        try:
            quotes = self._search_function(query) or []
        except Exception as exc:  # réseau, API modifiée, limite de requêtes, etc.
            raise DataSourceError(f"Recherche impossible pour « {query} » : {exc}") from exc
        matches = []
        for quote in quotes:
            symbol = quote.get("symbol") if isinstance(quote, dict) else None
            if not symbol:
                continue
            name = (quote.get("longname") or quote.get("shortname") or symbol).strip()
            exchange = quote.get("exchDisp") or quote.get("exchange")
            matches.append(CompanyMatch(symbol.upper(), " ".join(name.split()), exchange, quote.get("quoteType")))
        return matches

    def fetch(self, ticker: str) -> FinancialData:
        symbol = ticker.strip().upper()
        try:
            t = self._ticker_factory(symbol)
            income_annual = self._frame(t, "income_stmt")
            cash_annual = self._frame(t, "cashflow")
            income_ttm = self._frame(t, "ttm_income_stmt", optional=True)
            cash_ttm = self._frame(t, "ttm_cashflow", optional=True)
        except Exception as exc:  # réseau, API modifiée, etc.
            raise DataSourceError(f"Impossible de récupérer les données de {symbol} : {exc}") from exc

        info = self._info(t)

        # yfinance renvoie des tableaux vides (sans lever d'erreur) quand Yahoo est
        # injoignable ou que le ticker n'existe pas : on le signale explicitement.
        if all(f is None or f.empty for f in (income_annual, cash_annual, income_ttm, cash_ttm)):
            raise DataSourceError(
                f"Aucune donnée financière reçue pour {symbol} "
                "(ticker inconnu ou Yahoo Finance injoignable)."
            )

        revenue_ttm = _latest(_series_points(_find_row(income_ttm, REVENUE_ROWS)))
        fcf_ttm = _latest(_fcf_points(cash_ttm))

        # Repli : reconstituer le TTM à partir des trimestres.
        if revenue_ttm is None:
            quarters = self._frame(t, "quarterly_income_stmt", optional=True)
            revenue_ttm = _ttm_from_quarters(_series_points(_find_row(quarters, REVENUE_ROWS)))
        if fcf_ttm is None:
            quarters = self._frame(t, "quarterly_cashflow", optional=True)
            fcf_ttm = _ttm_from_quarters(_fcf_points(quarters))

        return FinancialData(
            ticker=symbol,
            revenue=MetricHistory(
                ttm=revenue_ttm,
                annual=tuple(_series_points(_find_row(income_annual, REVENUE_ROWS))),
            ),
            free_cash_flow=MetricHistory(ttm=fcf_ttm, annual=tuple(_fcf_points(cash_annual))),
            currency=self._currency(t, info),
            company_name=self._company_name(t, info),
            next_earnings=self._next_earnings(t, info),
        )

    def price_history(self, ticker: str, period: str = "1y") -> list[tuple[date, float]]:
        """Cours de clôture quotidiens (date, cours), du plus ancien au plus récent."""
        symbol = ticker.strip().upper()
        try:
            frame = self._ticker_factory(symbol).history(period=period, auto_adjust=False)
        except Exception as exc:
            raise DataSourceError(f"Historique de {symbol} indisponible : {exc}") from exc
        if frame is None or frame.empty or "Close" not in frame:
            return []
        points = []
        for label, value in frame["Close"].items():
            day, price = _to_date(label), _clean(value)
            if day is not None and price is not None:
                points.append((day, price))
        return points

    def quote(self, ticker: str) -> tuple[float | None, str | None]:
        """Dernier cours et devise de cotation (ex. ONON : cours en USD, comptes en CHF)."""
        symbol = ticker.strip().upper()
        try:
            t = self._ticker_factory(symbol)
        except Exception as exc:
            raise DataSourceError(f"Cours de {symbol} indisponible : {exc}") from exc
        price = currency = None
        try:
            info = t.fast_info
            price = _clean(info.get("lastPrice") if hasattr(info, "get") else info.last_price)
            currency = (info.get("currency") if hasattr(info, "get") else info.currency) or None
        except Exception:
            pass
        if price is None or currency is None:
            try:
                meta = t.history_metadata
                price = price if price is not None else _clean(meta.get("regularMarketPrice"))
                currency = currency or meta.get("currency") or None
            except Exception:
                pass
        if price is None:
            raise DataSourceError(f"Cours de {symbol} indisponible pour le moment.")
        return price, currency

    @staticmethod
    def _frame(t: Any, attr: str, optional: bool = False) -> pd.DataFrame | None:
        try:
            frame = getattr(t, attr)
        except AttributeError:
            return None
        except Exception:
            if optional:
                return None
            raise
        return frame if isinstance(frame, pd.DataFrame) else None

    @staticmethod
    def _currency(t: Any, info: dict) -> str | None:
        currency = info.get("financialCurrency") or info.get("currency")
        if currency:
            return currency
        # Repli : métadonnées du graphique de cours, comme pour le nom de la société.
        try:
            return t.history_metadata.get("currency") or None
        except Exception:
            return None

    @staticmethod
    def _company_name(t: Any, info: dict) -> str | None:
        name = info.get("longName") or info.get("shortName")
        if name:
            return name
        # Repli : les métadonnées du graphique de cours (requête plus légère,
        # souvent disponible quand le profil de la société échoue).
        try:
            meta = t.history_metadata
            return meta.get("longName") or meta.get("shortName") or None
        except Exception:
            return None

    @staticmethod
    def _next_earnings(t: Any, info: dict) -> tuple[date, ...]:
        """Date (ou fourchette estimée) de la prochaine publication ; facultative."""
        try:
            dates = (t.calendar or {}).get("Earnings Date") or []
            found = tuple(sorted(d for d in (_to_date(x) for x in dates) if d is not None))
            if found:
                return found[:2]
        except Exception:
            pass
        stamps = [info.get(k) for k in ("earningsTimestampStart", "earningsTimestampEnd")]
        if not any(stamps):
            stamps = [info.get("earningsTimestamp")]
        found_dates: list[date] = []
        for stamp in stamps:
            if isinstance(stamp, (int, float)) and stamp > 0:
                found_dates.append(pd.Timestamp(stamp, unit="s").date())
        return tuple(sorted(set(found_dates)))

    @staticmethod
    def _info(t: Any) -> dict:
        # Les métadonnées sont facultatives : un échec ne doit pas bloquer la notation.
        try:
            info = t.info
        except Exception as exc:
            # yfinance masque les erreurs des états financiers ; la limite de requêtes
            # n'apparaît qu'ici. Mieux vaut un message clair qu'une note dégradée.
            if type(exc).__name__ == "YFRateLimitError":
                raise DataSourceError(
                    "Yahoo Finance limite temporairement le nombre de requêtes ; "
                    "réessayez dans quelques minutes."
                ) from exc
            return {}
        return info if isinstance(info, dict) else {}
