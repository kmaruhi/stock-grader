"""Page « Les analyses de Lani » : réservée aux élèves (code de la classe).

Les analyses viennent de la base Notion de Lani (clé d'intégration dans les Secrets
Streamlit, section [notion]). Le site ajoute le cours actuel, la note ORA SCORE du jour et
l'avancée du cours vers les objectifs. Graphiques : ceux de Lani (TradingView) uniquement.

Mise en page : chiffres clés, filtres en pastilles, galerie de cartes ; un clic sur
« Voir l'analyse » ouvre le détail (graphique en grand, échelle des niveaux, raisonnement).
"""

from __future__ import annotations

import html
from datetime import date
from typing import Callable

import streamlit as st

import journal_page
from parallel import prefetch
from stock_grader.analyses import (
    STATUS_GROUPS,
    Analysis,
    NotionClient,
    database_id_from_link,
    distance,
    in_group,
    is_new,
    progress,
    reached_targets,
    sort_recent_first,
    status_slug,
    tradingview_image,
    zone_position,
)
from stock_grader.journal import format_money

DISCLAIMER = (
    "Analyses personnelles partagées à des fins éducatives : ce n'est pas un conseil financier. "
    "Fais toujours tes propres recherches et n'investis que ce que tu peux te permettre de perdre."
)

CSS = """
<style>
/* Chiffres clés */
.an-stats {display:grid; grid-template-columns:repeat(3, 1fr); gap:.6rem; margin:.25rem 0 1rem;}
.an-stat {border:1px solid var(--sg-line); border-radius:1rem; background:var(--sg-card); padding:.8rem .6rem;
          text-align:center; animation:sgFade .5s ease both;}
.an-stat .n {font-family:'Cormorant Garamond',serif; font-size:2.1rem; font-weight:500; line-height:1;
            font-variant-numeric:lining-nums;}
.an-stat .l {font-size:.75rem; letter-spacing:.06em; opacity:.65; margin-top:.3rem;}

/* Statuts : mêmes couleurs que dans Notion */
.an-status {white-space:nowrap; font-size:.74rem; font-weight:500; border-radius:999px; padding:.18rem .65rem;
            border:1px solid currentColor;}
.an-status.wait {color:#8a8178;} .an-status.open {color:#3f7fbf;} .an-status.tp1 {color:#b08a2e;}
.an-status.tp2 {color:#c0702f;} .an-status.tp3 {color:#2f8a57;} .an-status.stop {color:#b04545;}
.an-status.void {color:#8a6a4f;}
.an-new {font-size:.68rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; border-radius:999px;
         padding:.15rem .55rem; background:var(--sg-accent); color:#fff; margin-left:.4rem; vertical-align:middle;}

/* Carte de la galerie */
.an-thumb {height:9.5rem; border-radius:.75rem; overflow:hidden; background:var(--sg-line); margin-bottom:.8rem;}
.an-thumb img {width:100%; height:100%; object-fit:cover; object-position:center; display:block;}
.an-thumb.empty {display:flex; align-items:center; justify-content:center; font-size:.8rem; opacity:.6;}
.an-head {display:flex; justify-content:space-between; align-items:flex-start; gap:.5rem;}
.an-tick {font-family:'Cormorant Garamond',serif; font-size:1.7rem; font-weight:500; line-height:1; letter-spacing:.04em;}
.an-name {font-size:.85rem; opacity:.75; margin-top:.15rem;}
.an-meta {font-size:.75rem; opacity:.55; margin-top:.1rem;}
.an-row {display:flex; justify-content:space-between; align-items:center; gap:.5rem; margin:.75rem 0 .2rem; font-size:.88rem;}
.an-row b {font-weight:500; font-variant-numeric:tabular-nums;}
.an-grade {display:inline-flex; width:1.6rem; height:1.6rem; border-radius:50%; border:1.5px solid currentColor;
           align-items:center; justify-content:center; font-family:'Cormorant Garamond',serif; font-size:1.05rem;
           font-weight:600; margin-left:.25rem;}

/* Barre d'avancée : entrée → objectifs */
.an-track {position:relative; height:6px; border-radius:999px; background:var(--sg-line); margin:1.1rem .4rem 2.1rem;}
.an-fill {position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:var(--sg-accent);
          animation:anFill 1s cubic-bezier(.22,.8,.3,1) both .1s;}
@keyframes anFill {from {width:0;}}
.an-mark {position:absolute; top:50%; width:10px; height:10px; border-radius:50%; transform:translate(-50%,-50%);
          background:var(--sg-card); border:1.5px solid var(--sg-line-strong);}
.an-mark.hit {background:var(--sg-accent); border-color:var(--sg-accent);}
.an-mark span {position:absolute; top:12px; left:50%; transform:translateX(-50%); font-size:.62rem; opacity:.65; white-space:nowrap;}
.an-mark.start span {left:0; transform:none;}

/* Détail : échelle des niveaux */
.an-ladder {border:1px solid var(--sg-line); border-radius:1rem; overflow:hidden; margin:.75rem 0 1rem;}
.an-step {display:flex; justify-content:space-between; align-items:center; gap:.75rem; padding:.65rem 1rem;
          font-variant-numeric:tabular-nums;}
.an-step + .an-step {border-top:1px solid var(--sg-line);}
.an-step .k {font-size:.78rem; letter-spacing:.08em; text-transform:uppercase; opacity:.7;}
.an-step .v {font-size:1rem;}
.an-step .d {font-size:.78rem; opacity:.65; min-width:4.5rem; text-align:right;}
.an-step.hit {color:var(--sg-accent);} .an-step.hit .k::after {content:" ✓";}
.an-step.now {background:var(--sg-card); font-weight:500;} .an-step.now .k {opacity:1;}
.an-step.stop .k {color:var(--sg-no); opacity:1;}
.an-step.entry .k {color:var(--sg-accent); opacity:1;}
.an-body {font-size:.95rem; line-height:1.65;}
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


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f} %".replace(".", ",")


def _money(value: float | None, currency: str) -> str:
    return html.escape(format_money(value, currency)).replace("$", "&#36;")


def _grade_chip(letter: str | None, colors: dict) -> str:
    if not letter:
        return "<b>—</b>"
    return f"<span class='an-grade' style='color:{colors.get(letter, 'inherit')}'>{letter}</span>"


def _status(a: Analysis) -> str:
    return f"<span class='an-status {status_slug(a.status)}'>{html.escape(a.status or 'Sans statut')}</span>"


def _first_image(a: Analysis) -> str | None:
    return next((img for img in (tradingview_image(link) for link in a.charts) if img), None)


def progress_html(a: Analysis, price: float | None) -> str:
    result = progress(a, price)
    if result is None:
        return ""
    done, marks = result
    reached = reached_targets(a)
    # Une étiquette n'est écrite que si elle ne chevauche pas la précédente (objectifs très proches).
    dots, last_label = [], 0.0
    for name, pos in marks:
        label = f"<span>{name}</span>" if pos - last_label >= 0.14 else ""
        if label:
            last_label = pos
        hit = " hit" if name in reached or done >= pos else ""
        dots.append(f"<div class='an-mark{hit}' style='left:{pos * 100:.1f}%' title='{name}'>{label}</div>")
    dots = "".join(dots)
    return (
        "<div class='an-track' title='Avancée du cours entre l’entrée et le dernier objectif'>"
        f"<div class='an-fill' style='width:{done * 100:.1f}%'></div>"
        "<div class='an-mark start' style='left:0%'><span>Entrée</span></div>"
        f"{dots}</div>"
    )


def card_html(a: Analysis, price: float | None, currency: str, grade_colors: dict, today: date) -> str:
    image = _first_image(a)
    thumb = (
        f"<div class='an-thumb'><img src='{html.escape(image, quote=True)}' alt='Graphique {html.escape(a.ticker)}' "
        "loading='lazy' onerror=\"this.parentNode.classList.add('empty');this.remove()\"></div>"
        if image
        else "<div class='an-thumb empty'>Graphique à venir</div>"
    )
    meta = " · ".join(x for x in (a.sector, a.horizon) if x)
    new = "<span class='an-new'>Nouveau</span>" if is_new(a, today) else ""
    published = f"Publiée le {a.published:%d/%m/%Y}" if a.published else ""
    where = zone_position(price, a.entry_zone)
    return (
        f"{thumb}<div class='an-head'><div><div class='an-tick'>{html.escape(a.ticker)}{new}</div>"
        f"<div class='an-name'>{html.escape(a.company)}</div>"
        f"<div class='an-meta'>{html.escape(meta)}{' · ' if meta and published else ''}{published}</div></div>"
        f"{_status(a)}</div>"
        f"<div class='an-row'><span>Cours <b>{_money(price, currency)}</b></span>"
        f"<span>Note {_grade_chip(a.grade, grade_colors)}</span></div>"
        f"<div class='an-meta'>{html.escape(where or '')}</div>"
        f"{progress_html(a, price)}"
    )


def ladder_html(a: Analysis, price: float | None, currency: str) -> str:
    """Niveaux du plus haut au plus bas, avec le cours actuel à sa place."""
    reached = reached_targets(a)
    steps: list[tuple[float, str, str, str]] = []  # (valeur pour le tri, classe, libellé, valeur affichée)
    for name, value in a.targets:
        steps.append((value, "hit" if name in reached else "", name, _money(value, currency)))
    if a.entry_zone:
        low, high = a.entry_zone
        zone = _money(low, currency) if low == high else f"{_money(low, currency)} – {_money(high, currency)}"
        steps.append(((low + high) / 2, "entry", "Zone d'entrée", zone))
    if a.stop:
        steps.append((a.stop, "stop", "Stop", _money(a.stop, currency)))
    if price is not None:
        steps.append((price, "now", "Cours actuel", _money(price, currency)))
    rows = []
    for value, cls, label, shown in sorted(steps, key=lambda s: s[0], reverse=True):
        gap = "" if cls == "now" else _pct(distance(price, value))
        rows.append(
            f"<div class='an-step {cls}'><span class='k'>{html.escape(label)}</span>"
            f"<span class='v'>{shown}</span><span class='d'>{gap}</span></div>"
        )
    if not a.stop:
        rows.append("<div class='an-step stop'><span class='k'>Stop</span><span class='v'>—</span>"
                    "<span class='d'>non renseigné</span></div>")
    return f"<div class='an-ladder'>{''.join(rows)}</div>"


@st.dialog("Analyse", width="large")
def show_detail(a: Analysis, grade_colors: dict, live_grade: str | None) -> None:
    price, currency = journal_page.quote(a.ticker)
    currency = currency or "USD"
    meta = " · ".join(x for x in (a.company, a.sector, a.horizon) if x)
    st.markdown(
        CSS
        + f"<div class='an-head'><div><div class='an-tick'>{html.escape(a.ticker)}</div>"
        f"<div class='an-name'>{html.escape(meta)}</div>"
        f"<div class='an-meta'>{f'Publiée le {a.published:%d/%m/%Y}' if a.published else ''}</div></div>"
        f"{_status(a)}</div>"
        f"<div class='an-row'><span>Note de Lani {_grade_chip(a.grade, grade_colors)}</span>"
        f"<span>ORA SCORE aujourd'hui {_grade_chip(live_grade, grade_colors)}</span></div>",
        unsafe_allow_html=True,
    )
    for link in a.charts:
        image = tradingview_image(link)
        if image:
            st.image(image, width="stretch")
        st.markdown(
            f"<div class='sg-hint'><a href='{html.escape(link, quote=True)}' target='_blank'>"
            "Ouvrir le graphique sur TradingView ↗</a></div>",
            unsafe_allow_html=True,
        )
    st.markdown(ladder_html(a, price, currency), unsafe_allow_html=True)
    if a.body:
        st.markdown("<div class='sg-section'>Le raisonnement de Lani</div>", unsafe_allow_html=True)
        st.markdown(a.body)
    else:
        st.caption("Raisonnement détaillé à venir.")
    st.markdown(f"<div class='sg-disclaimer'>{html.escape(DISCLAIMER)}</div>", unsafe_allow_html=True)


def render_card(
    a: Analysis, grade_of: Callable[[str], tuple[str | None, str | None]], grade_colors: dict, today: date
) -> None:
    price, currency = journal_page.quote(a.ticker)
    with st.container(border=True, key=f"glass_{a.page_id or a.ticker}"):
        st.markdown(card_html(a, price, currency or "USD", grade_colors, today), unsafe_allow_html=True)
        if st.button("Voir l'analyse", key=f"voir_{a.page_id or a.ticker}", width="stretch"):
            show_detail(a, grade_colors, grade_of(a.ticker)[0])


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

    open_count = sum(a.status == "Position ouverte" for a in analyses)
    tp_count = sum(bool(reached_targets(a)) for a in analyses)
    tiles = [(len(analyses), "analyses"), (open_count, "positions ouvertes"), (tp_count, "objectifs atteints")]
    st.markdown(
        "<div class='an-stats'>"
        + "".join(f"<div class='an-stat'><div class='n'>{n}</div><div class='l'>{label}</div></div>" for n, label in tiles)
        + "</div>",
        unsafe_allow_html=True,
    )

    groups = ["Tous"] + [g for g in STATUS_GROUPS if any(in_group(a, g) for a in analyses)]
    group = st.pills("Statut", groups, key="an_status", default="Tous", label_visibility="collapsed") or "Tous"
    sectors = sorted({a.sector for a in analyses if a.sector})
    sector = None
    if len(sectors) > 1:
        sector = st.pills("Secteur", sectors, key="an_sector", label_visibility="collapsed")
    shown = sort_recent_first(
        [a for a in analyses if in_group(a, group) and (not sector or a.sector == sector)]
    )
    if not shown:
        st.caption("Aucune analyse ne correspond à ces filtres.")
        return

    # Toutes les actions affichées sont chargées en même temps (sinon 2 à 4 s chacune, l'une après l'autre).
    with st.spinner("Chargement des cours…"):
        prefetch(journal_page.quote, tickers=[a.ticker for a in shown])
    today = date.today()
    for start in range(0, len(shown), 2):
        columns = st.columns(2, gap="medium")
        for column, analysis in zip(columns, shown[start : start + 2]):
            with column:
                render_card(analysis, grade_of, grade_colors, today)
