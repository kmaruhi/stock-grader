"""Page « Les analyses de Lani » : réservée aux élèves connectés (même liste que le journal).

Les analyses viennent de la base Notion de Lani (clé d'intégration dans les Secrets
Streamlit, section [notion]). Le site ajoute le cours actuel, la note ORA SCORE du jour,
la distance de chaque niveau et un graphique du cours avec les niveaux.
"""

from __future__ import annotations

import html
from typing import Callable

import streamlit as st

import journal_page
from parallel import prefetch
from stock_grader.analyses import (
    Analysis,
    NotionClient,
    database_id_from_link,
    distance,
    tradingview_image,
    zone_position,
)
from stock_grader.charts import analysis_chart
from stock_grader.journal import format_money
from stock_grader.sources import DataSourceError
from stock_grader.sources.yahoo import YFinanceDataSource

DISCLAIMER = (
    "Analyses personnelles partagées à des fins éducatives : ce n'est pas un conseil financier. "
    "Fais toujours tes propres recherches et n'investis que ce que tu peux te permettre de perdre."
)

CSS = """
<style>
.an-head {display:flex; justify-content:space-between; align-items:flex-start; gap:.75rem;}
.an-tick {font-family:'Cormorant Garamond',serif; font-size:1.7rem; font-weight:500; line-height:1.05; letter-spacing:.04em;}
.an-name {font-size:.9rem; opacity:.75;}
.an-meta {font-size:.8rem; opacity:.6; margin-top:.15rem;}
.an-status {white-space:nowrap; font-size:.78rem; font-weight:500; border-radius:999px; padding:.2rem .7rem;
            border:1px solid currentColor;}
.an-status.neutral {color:inherit; opacity:.7;}
.an-status.open {color:var(--sg-accent);}
.an-status.good {color:var(--sg-warn);}
.an-status.bad {color:var(--sg-no);}
.an-status.muted {opacity:.5;}
.an-facts {display:flex; flex-wrap:wrap; gap:.4rem 1.25rem; margin:.75rem 0 .25rem; font-size:.9rem;}
.an-facts b {font-weight:500;}
.an-grade {display:inline-flex; width:1.5rem; height:1.5rem; border-radius:50%; border:1.5px solid currentColor;
           align-items:center; justify-content:center; font-family:'Cormorant Garamond',serif; font-size:1rem;
           font-weight:600; margin-left:.3rem;}
.an-levels {display:grid; grid-template-columns:repeat(auto-fit, minmax(7.5rem, 1fr)); gap:.5rem; margin:.75rem 0;}
.an-level {border:1px solid var(--sg-line); border-radius:.75rem; padding:.5rem .7rem; background:var(--sg-card);}
.an-level .lbl {font-size:.72rem; letter-spacing:.08em; text-transform:uppercase; opacity:.6;}
.an-level .val {font-size:1rem; font-variant-numeric:tabular-nums; white-space:nowrap;}
.an-level.wide {grid-column:span 2;}
.an-level .dst {font-size:.78rem; opacity:.7; font-variant-numeric:tabular-nums;}
.an-summary {font-size:.9rem; opacity:.75; margin:.25rem 0 1rem;}
</style>
"""


def notion_client() -> NotionClient | None:
    config = journal_page._secret_section("notion")
    if not config or not config.get("token") or not config.get("database"):
        return None
    return NotionClient(config["token"], database_id_from_link(config["database"]))


@st.cache_data(ttl=15 * 60, show_spinner=False)
def _fetch(token: str, database_id: str) -> list[Analysis]:
    return NotionClient(token, database_id).analyses()


def load_analyses() -> list[Analysis] | None:
    """Analyses Notion (relues toutes les 15 min), ou None si Notion n'est pas configuré."""
    client = notion_client()
    if client is None:
        return None
    return _fetch(client.token, client.database_id)


@st.cache_data(ttl=60 * 60, show_spinner=False)
def history(ticker: str) -> list:
    try:
        return YFinanceDataSource().price_history(ticker, "1y")
    except DataSourceError:
        return []


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f} %".replace(".", ",")


def _level(label: str, value_text: str, detail: str = "", wide: bool = False) -> str:
    return (
        f"<div class='an-level{' wide' if wide else ''}'><div class='lbl'>{html.escape(label)}</div>"
        f"<div class='val'>{value_text}</div><div class='dst'>{detail}</div></div>"
    )


def _money(value: float | None, currency: str) -> str:
    return html.escape(format_money(value, currency)).replace("$", "&#36;")


def render_card(
    a: Analysis, grade_of: Callable[[str], tuple[str | None, str | None]], grade_colors: dict, theme: str
) -> None:
    price, currency = journal_page.quote(a.ticker)
    currency = currency or "USD"
    live_grade, _ = grade_of(a.ticker)
    meta = " · ".join(x for x in (a.sector, a.horizon) if x)
    published = f"Publiée le {a.published:%d/%m/%Y}" if a.published else ""

    def grade_chip(letter: str | None) -> str:
        if not letter:
            return "<b>—</b>"
        return f"<span class='an-grade' style='color:{grade_colors.get(letter, 'inherit')}'>{letter}</span>"

    head = (
        f"<div class='an-head'><div><div class='an-tick'>{html.escape(a.ticker)}</div>"
        f"<div class='an-name'>{html.escape(a.company)}{' · ' + html.escape(meta) if meta else ''}</div>"
        f"<div class='an-meta'>{published}</div></div>"
        f"<span class='an-status {a.status_kind}'>{html.escape(a.status or 'Sans statut')}</span></div>"
    )
    where = zone_position(price, a.entry_zone)
    facts = (
        "<div class='an-facts'>"
        f"<span>Cours actuel : <b>{_money(price, currency)}</b>{' · ' + where if where else ''}</span>"
        f"<span>Note de Lani {grade_chip(a.grade)}</span>"
        f"<span>ORA SCORE aujourd'hui {grade_chip(live_grade)}</span>"
        "</div>"
    )
    levels = []
    if a.entry_zone:
        low, high = a.entry_zone
        zone = _money(low, currency) if low == high else f"{_money(low, currency)} – {_money(high, currency)}"
        levels.append(_level("Zone d'entrée", zone, f"{_pct(distance(price, high))} (haut de zone)", wide=True))
    for name, value in a.targets:
        levels.append(_level(name, _money(value, currency), _pct(distance(price, value))))
    levels.append(
        _level("Stop", _money(a.stop, currency), _pct(distance(price, a.stop)) if a.stop else "non renseigné")
    )

    with st.container(border=True):
        st.markdown(head + facts + f"<div class='an-levels'>{''.join(levels)}</div>", unsafe_allow_html=True)
        chart = analysis_chart(history(a.ticker), a.entry_zone, a.targets, a.stop, "$" if currency == "USD" else currency, theme)
        if chart is not None:
            st.altair_chart(chart, theme=None, width="stretch")
            st.caption("Cours sur un an (Yahoo Finance) · bande verte : zone d'entrée · pointillés : objectifs et stop.")
        images = [(link, tradingview_image(link)) for link in a.charts]
        if images:
            with st.expander("Graphique de Lani (TradingView)"):
                for link, image in images:
                    if image:
                        st.image(image, width="stretch")
                    st.markdown(f"[Ouvrir sur TradingView]({link})")
        if a.body:
            with st.expander("Le raisonnement de Lani", expanded=True):
                st.markdown(a.body)
        else:
            st.caption("Raisonnement détaillé à venir.")


def render_analyses_page(
    grade_of: Callable[[str], tuple[str | None, str | None]], grade_colors: dict, theme: str = "light"
) -> None:
    st.subheader("Les analyses de Lani")
    store = journal_page.class_access(
        "Les analyses partagées dans le groupe Telegram, au même endroit et toujours à jour : "
        "zones d'entrée, objectifs, graphiques et raisonnement. Espace réservé aux élèves : "
        "entre le code de la classe."
    )
    if store is None:
        return
    st.markdown(CSS + f"<div class='sg-disclaimer'>{html.escape(DISCLAIMER)}</div>", unsafe_allow_html=True)

    try:
        analyses = load_analyses()
    except Exception:
        st.error("Impossible de lire les analyses pour le moment. Réessaie dans quelques minutes.")
        return
    if analyses is None:
        st.info("Les analyses arrivent bientôt sur le site.")
        return
    if not analyses:
        st.info("Aucune analyse publiée pour l'instant.")
        return

    statuses = [s for s in dict.fromkeys(a.status for a in analyses) if s]
    sectors = sorted({a.sector for a in analyses if a.sector})
    left, right = st.columns(2)
    status = left.selectbox("Statut", ["Tous"] + statuses, key="an_status")
    sector = right.selectbox("Secteur", ["Tous"] + sectors, key="an_sector")
    shown = [
        a for a in analyses
        if (status == "Tous" or a.status == status) and (sector == "Tous" or a.sector == sector)
    ]
    open_count = sum(a.status == "Position ouverte" for a in analyses)
    tp_count = sum((a.status or "").startswith("TP") for a in analyses)
    st.markdown(
        f"<div class='an-summary'>{len(analyses)} analyses · {open_count} position(s) ouverte(s) · "
        f"{tp_count} objectif(s) atteint(s)</div>",
        unsafe_allow_html=True,
    )
    if not shown:
        st.caption("Aucune analyse ne correspond à ces filtres.")
    # Toutes les actions affichées sont chargées en même temps (sinon 2 à 4 s chacune, l'une après l'autre).
    with st.spinner("Chargement des cours et des notes ORA SCORE…"):
        prefetch(grade_of, journal_page.quote, history, tickers=[a.ticker for a in shown])
    for analysis in shown:
        render_card(analysis, grade_of, grade_colors, theme)
