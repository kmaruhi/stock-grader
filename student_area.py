"""« Espace élèves » : un seul espace réservé (code de la classe) qui réunit le Bootcamp,
les analyses de Lani et le journal, avec une page d'accueil qui résume chacun.

Adresses : ?page=eleves (accueil), ?page=bootcamp, ?page=analyses, ?page=journal
(les anciens liens vers les analyses ou le journal ouvrent donc le bon onglet).
"""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

import analyses_page
import bootcamp_page
import journal_page
from stock_grader.analyses import is_new
from stock_grader.bootcamp import certificate_ready, next_video
from stock_grader.journal import JournalError, positions

TAB_HOME, TAB_BOOTCAMP, TAB_ANALYSES, TAB_JOURNAL = "Accueil", "Bootcamp", "Analyses", "Journal"
TABS = {TAB_HOME: "eleves", TAB_BOOTCAMP: "bootcamp", TAB_ANALYSES: "analyses", TAB_JOURNAL: "journal"}
PAGES = set(TABS.values())

INTRO = (
    "Ton espace élève réunit le **Bootcamp**, **les analyses de Lani** et **ton journal "
    "d'investissement**. Entre le code de la classe pour y accéder."
)

ICONS = {
    "bootcamp": "<rect x='3' y='5' width='18' height='12.5' rx='2'/><path d='M10.2 8.6v5.3l4.4-2.65z'/><path d='M8 20.5h8'/>",
    "analyses": "<path d='M3.5 19.5h17'/><path d='M5 15l4.5-4.5 3.5 3 6-6.5'/><path d='M15 7h4v4'/>",
    "journal": "<path d='M6 3.5h10.5A1.5 1.5 0 0 1 18 5v14a1.5 1.5 0 0 1-1.5 1.5H6z'/><path d='M6 3.5v17M9.5 8h5M9.5 11.5h5'/>",
}

CSS = """
<style>
/* Onglets de l'espace élèves : quatre pastilles de même largeur dans une barre de verre */
.st-key-student_nav [data-testid="stButtonGroup"] {width:100% !important;}
.st-key-student_nav [data-testid="stButtonGroup"] div:has(> button) {display:grid !important;
  grid-template-columns:repeat(4, 1fr); gap:.25rem !important; width:100% !important; max-width:none !important;
  padding:.25rem; border-radius:999px; background:var(--sg-glass); border:1px solid var(--sg-glass-edge);}
.st-key-student_nav [data-testid="stButtonGroup"] button {border:none !important; border-radius:999px !important;
  background:transparent !important; box-shadow:none !important; width:100%; min-width:0 !important;
  padding:.35rem .2rem !important; transition:background .2s ease, color .2s ease;}
.st-key-student_nav [data-testid="stButtonGroup"] button p {font-size:.8rem !important; font-weight:400;
  overflow-wrap:normal; word-break:keep-all;}
.st-key-student_nav [data-testid="stButtonGroup"] button[aria-checked="true"] {background:var(--sg-accent) !important;
  color:#fff !important;}
.st-key-student_nav {margin:.2rem 0 1rem;}

.se-hello {text-align:center; margin:.4rem 0 1.1rem;}
.se-eyebrow {font-size:.7rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sg-accent);}
.se-title {font-family:'Cormorant Garamond',serif; font-size:1.7rem; font-weight:500; margin-top:.15rem;}
.se-card {display:flex; flex-direction:column; align-items:center; text-align:center; gap:.45rem;}
.se-icon {width:2.1rem; height:2.1rem; fill:none; stroke:var(--sg-accent); stroke-width:1.4;
  stroke-linecap:round; stroke-linejoin:round; margin-top:.3rem;}
.se-name {font-size:.8rem; letter-spacing:.16em; text-transform:uppercase; font-weight:500;}
.se-stat {font-family:'Cormorant Garamond',serif; font-size:1.55rem; font-weight:500; line-height:1.1;
  font-variant-numeric:lining-nums;}
.se-sub {font-size:.82rem; font-weight:300; opacity:.75; line-height:1.45; margin:0 0 .6rem;}
.se-bar {width:80%; height:5px; border-radius:999px; background:var(--sg-line); overflow:hidden;}
.se-bar div {height:100%; border-radius:999px; background:var(--sg-accent);}

/* Les trois cartes de l'accueil : même hauteur, bouton aligné en bas */
.st-key-se_grid [data-testid="stHorizontalBlock"] {align-items:stretch !important;}
.st-key-se_grid [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {height:100%;}
.st-key-se_grid [data-testid="stColumn"] [data-testid="stLayoutWrapper"] {flex:1 1 auto;}
[class*="st-key-glass_se_"] {height:100%;}
[class*="st-key-glass_se_"] > div:last-child {margin-top:auto;}
@media (max-width:640px) {[class*="st-key-glass_se_"] {min-height:15.5rem;}}
@media (pointer: coarse) {.st-key-student_nav [data-testid="stButtonGroup"] button {min-height:44px;}}
</style>
"""


def go(page: str) -> None:
    """Ouvre un onglet de l'espace élèves (boutons de l'accueil)."""
    for key in ("ticker", "compare"):
        st.query_params.pop(key, None)
    st.query_params["page"] = page


def _on_tab() -> None:
    page = TABS.get(st.session_state.get("student_nav") or "")
    if page:
        st.query_params["page"] = page


def render_tabs(page: str) -> None:
    # L'onglet affiché suit toujours l'adresse (?page=…), même après un bouton ou un lien partagé.
    st.session_state["student_nav"] = next(t for t, p in TABS.items() if p == page)
    st.segmented_control(
        "Espace élèves", list(TABS), key="student_nav", on_change=_on_tab, label_visibility="collapsed"
    )


def _card(key: str, name: str, stat: str, sub: str, button: str, page: str, bar: int | None = None) -> None:
    with st.container(border=True, key=f"glass_se_{key}"):
        progress = f"<div class='se-bar'><div style='width:{bar}%'></div></div>" if bar is not None else ""
        st.markdown(
            f"<div class='se-card'><svg class='se-icon' viewBox='0 0 24 24' aria-hidden='true'>{ICONS[key]}</svg>"
            f"<div class='se-name'>{html.escape(name)}</div><div class='se-stat'>{html.escape(stat)}</div>"
            f"{progress}<p class='se-sub'>{html.escape(sub)}</p></div>",
            unsafe_allow_html=True,
        )
        st.button(button, key=f"se_open_{key}", on_click=go, args=(page,), width="stretch")


def _bootcamp_summary(store, owner) -> tuple[str, str, int | None]:
    try:
        videos = bootcamp_page.load_videos()
    except Exception:
        videos = None
    if not videos:
        return "Bientôt", "Les vidéos du Bootcamp arrivent bientôt.", None
    try:
        watched = bootcamp_page._watched(store, owner)
    except Exception:
        watched = set()
    seen = sum(v.id in watched for v in videos)
    upcoming = next_video(videos, watched)
    try:
        quizzes = bootcamp_page.load_quiz()
    except Exception:
        quizzes = None
    if quizzes is not None and certificate_ready(videos, watched, quizzes):
        sub = "🎓 Bravo ! Ton certificat t'attend."
    else:
        sub = f"Prochaine vidéo : {upcoming.title}" if upcoming else "De nouvelles vidéos arrivent bientôt."
    return f"{seen} / {len(videos)} vues", sub, round(100 * seen / len(videos))


def _analyses_summary() -> tuple[str, str]:
    try:
        analyses = analyses_page.load_analyses()
    except Exception:
        analyses = None
    if not analyses:
        return "Bientôt", "Les analyses arrivent bientôt sur le site."
    new = sum(is_new(a, date.today()) for a in analyses)
    sub = f"{new} nouvelle{'s' if new > 1 else ''} cette semaine" if new else "Zones d'entrée, objectifs et graphiques"
    return f"{len(analyses)} analyse{'s' if len(analyses) > 1 else ''}", sub


def _journal_summary(store, owner) -> tuple[str, str]:
    try:
        trades = journal_page._load(store, owner)
        open_positions = sum(p.is_open for p in positions(trades).values())
    except (JournalError, Exception):
        return "Mon journal", "Tes achats, ventes et gains, chiffrés."
    if not trades:
        return "Vide", "Ajoute ta première opération pour suivre tes gains."
    return (
        f"{len(trades)} opération{'s' if len(trades) > 1 else ''}",
        f"{open_positions} position{'s' if open_positions > 1 else ''} ouverte{'s' if open_positions > 1 else ''}",
    )


def render_home(store) -> None:
    owner = journal_page.personal_access(store)
    st.markdown(
        "<div class='se-hello'><div class='se-title'>Bienvenue dans ton espace</div></div>",
        unsafe_allow_html=True,
    )
    stat, sub, bar = _bootcamp_summary(store, owner)
    cards = [
        ("bootcamp", "Bootcamp", stat, sub,
         "Ouvrir" if bar is None else "Mon certificat" if bar == 100 and sub.startswith("🎓") else
         "Continuer" if bar else "Commencer",
         "bootcamp", bar),
        ("analyses", "Les analyses de Lani", *_analyses_summary(), "Voir les analyses", "analyses", None),
        ("journal", "Mon journal", *_journal_summary(store, owner), "Ouvrir mon journal", "journal", None),
    ]
    columns = st.container(key="se_grid").columns(3, gap="medium")
    for column, card in zip(columns, cards):
        with column:
            _card(*card)


def render(page: str, render_tool) -> None:
    """Espace élèves : code de la classe (une fois), onglets, puis l'onglet demandé.

    ``render_tool(page)`` affiche Bootcamp, Analyses ou Journal (fonctions de app.py).
    """
    st.markdown(CSS, unsafe_allow_html=True)
    store = journal_page.class_access(INTRO)
    if store is None:
        return
    render_tabs(page)
    if page == "eleves":
        render_home(store)
    else:
        render_tool(page)
