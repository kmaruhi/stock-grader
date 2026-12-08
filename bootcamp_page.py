"""Page « Bootcamp » : les vidéos du programme, réservées aux élèves (code de la classe).

Les vidéos viennent de la base Notion « Bootcamp » de Lani (liens YouTube « Non répertoriés »).
Chaque élève peut cocher « Vue » : la liste est gardée avec son code personnel (le même que
celui du journal), dans l'onglet « Bootcamp » de la feuille Google, sous un identifiant anonyme.
"""

from __future__ import annotations

import html

import streamlit as st

import journal_page
from stock_grader.analyses import database_id_from_link
from stock_grader.bootcamp import BootcampClient, Video, by_module, module_title, next_video, watch_link
from stock_grader.journal_store import JournalStore

INTRO = (
    "Les vidéos du programme LVLUP INVEST, module par module. Regarde-les à ton rythme et "
    "coche chaque vidéo vue pour suivre ta progression. Espace réservé aux élèves : "
    "entre le code de la classe."
)

CSS = """
<style>
.bc-progress {text-align:center; margin:.25rem 0 .9rem;}
.bc-count {font-size:.95rem; opacity:.85;}
.bc-count b {font-family:'Cormorant Garamond',serif; font-size:2.1rem; font-weight:500; margin-right:.15rem;
  font-variant-numeric:lining-nums;}
.bc-bar {height:6px; border-radius:999px; background:var(--sg-line); overflow:hidden; max-width:22rem; margin:.6rem auto 0;}
.bc-bar div {height:100%; border-radius:999px; background:var(--sg-accent); animation:bcFill 1s cubic-bezier(.22,.8,.3,1) both;}
@keyframes bcFill {from {width:0;}}
@media (prefers-reduced-motion: reduce) {.bc-bar div {animation:none;}}

.bc-module {display:flex; align-items:baseline; flex-wrap:wrap; gap:.25rem .7rem; margin:1.6rem 0 .6rem;
  padding-bottom:.45rem; border-bottom:1px solid var(--sg-glass-edge);}
.bc-eyebrow {font-size:.7rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sg-accent); font-weight:500;}
.bc-mname {font-family:'Cormorant Garamond',serif; font-size:1.35rem; font-weight:500; flex:1;}
.bc-mcount {font-size:.75rem; opacity:.65; white-space:nowrap;}

.bc-card {display:flex; gap:.8rem; align-items:flex-start; margin-bottom:.7rem;}
.bc-num {flex:0 0 auto; width:2rem; height:2rem; border-radius:50%; border:1.5px solid var(--sg-line-strong);
  display:flex; align-items:center; justify-content:center; font-family:'Cormorant Garamond',serif;
  font-size:1.05rem; font-weight:600; font-variant-numeric:lining-nums;}
.bc-card.done .bc-num {background:var(--sg-accent); border-color:var(--sg-accent); color:#fff; font-family:inherit;
  font-size:.9rem;}
.bc-body {min-width:0; flex:1;}
.bc-title {font-size:.95rem; font-weight:500; line-height:1.35;}
.bc-desc {font-size:.82rem; font-weight:300; opacity:.75; line-height:1.5; margin:.25rem 0 0;}
.bc-chip {display:inline-block; font-size:.66rem; letter-spacing:.08em; text-transform:uppercase; border-radius:999px;
  padding:.12rem .55rem; margin-top:.5rem; border:1px solid var(--sg-line-strong); opacity:.75;}
.bc-chip.done {border-color:var(--sg-accent); color:var(--sg-accent); opacity:1;}

/* Cartes d'une même rangée : même hauteur, bouton aligné en bas */
[class*="st-key-bc_grid_"] [data-testid="stHorizontalBlock"] {align-items:stretch !important;}
[class*="st-key-bc_grid_"] [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {height:100%;}
[class*="st-key-bc_grid_"] [data-testid="stColumn"] [data-testid="stLayoutWrapper"] {flex:1 1 auto;}
[class*="st-key-glass_bc_"] {height:100%;}
[class*="st-key-glass_bc_"] > div:last-child {margin-top:auto;}

.bc-dialog-module {font-size:.7rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sg-accent);}
.bc-dialog-title {font-family:'Cormorant Garamond',serif; font-size:1.6rem; font-weight:500; margin:.1rem 0 .6rem;}
</style>
"""


@st.cache_data(ttl=15 * 60, show_spinner=False)
def _fetch(token: str, database_id: str) -> list[Video] | None:
    return BootcampClient(token, database_id).videos()


def load_videos() -> list[Video] | None:
    """Vidéos Notion (relues toutes les 15 min), ou None si la base n'est pas encore accessible."""
    config = journal_page._secret_section("notion")
    if not config or not config.get("token"):
        return None
    return _fetch(config["token"], database_id_from_link(config.get("bootcamp") or ""))


def _watched(store: JournalStore, owner: str) -> set[str]:
    cached = st.session_state.get("bootcamp_watched")
    if cached and cached[0] == owner:
        return cached[1]
    watched = store.load_watched(owner)
    st.session_state["bootcamp_watched"] = (owner, watched)
    return watched


def _set_watched(store: JournalStore, owner: str, video: Video, seen: bool) -> None:
    watched = set(_watched(store, owner))
    (watched.add if seen else watched.discard)(video.id)
    store.save_watched(owner, watched)
    st.session_state["bootcamp_watched"] = (owner, watched)


@st.dialog("Bootcamp", width="large")
def show_video(video: Video, number: int, store: JournalStore, owner: str) -> None:
    head, name = module_title(video.module)
    st.markdown(
        f"<div class='bc-dialog-module'>{html.escape(' · '.join(p for p in (head, name) if p))}</div>"
        f"<div class='bc-dialog-title'>{number}. {html.escape(video.title)}</div>",
        unsafe_allow_html=True,
    )
    st.video(watch_link(video.youtube))
    if video.description:
        st.markdown(f"<p class='bc-desc'>{html.escape(video.description)}</p>", unsafe_allow_html=True)
    seen = video.id in _watched(store, owner)
    label = "✓ Vue · retirer la coche" if seen else "Marquer comme vue"
    if st.button(label, key=f"bc_toggle_{video.id}", type="secondary" if seen else "primary", width="stretch"):
        try:
            _set_watched(store, owner, video, not seen)
        except Exception:
            st.error("Impossible d'enregistrer pour le moment. Réessaie dans quelques minutes.")
            return
        st.rerun()


def card_html(video: Video, number: int, seen: bool) -> str:
    chip = (
        "<span class='bc-chip done'>✓ Vue</span>" if seen
        else "" if video.available
        else "<span class='bc-chip'>Bientôt disponible</span>"
    )
    description = f"<p class='bc-desc'>{html.escape(video.description)}</p>" if video.description else ""
    return (
        f"<div class='bc-card{' done' if seen else ''}'><div class='bc-num'>{'✓' if seen else number}</div>"
        f"<div class='bc-body'><div class='bc-title'>{html.escape(video.title)}</div>{description}{chip}</div></div>"
    )


def render_bootcamp_page() -> None:
    st.subheader("Bootcamp")
    store = journal_page.class_access(INTRO)
    if store is None:
        return
    owner = journal_page.personal_access(store)
    st.markdown(CSS, unsafe_allow_html=True)

    try:
        videos = load_videos()
    except Exception:
        st.error("Impossible de lire les vidéos pour le moment. Réessaie dans quelques minutes.")
        return
    if not videos:
        st.info("Les vidéos du Bootcamp arrivent bientôt sur le site.")
        return
    try:
        watched = _watched(store, owner)
    except Exception:
        watched = set()
        st.warning("Ta progression n'a pas pu être chargée : les vidéos restent accessibles.")

    numbers = {video.id: index for index, video in enumerate(sum((v for _, v in by_module(videos)), []), start=1)}
    seen_count = sum(v.id in watched for v in videos)
    percent = round(100 * seen_count / len(videos))
    st.markdown(
        f"<div class='bc-progress'><div class='bc-count'><b>{seen_count}</b> / {len(videos)} vidéos vues</div>"
        f"<div class='bc-bar'><div style='width:{percent}%'></div></div></div>",
        unsafe_allow_html=True,
    )
    upcoming = next_video(videos, watched)
    if upcoming:
        verb = "Commencer" if seen_count == 0 else "Continuer"
        if st.button(f"▶ {verb} : {upcoming.title}", key="bc_next", type="primary", width="stretch"):
            show_video(upcoming, numbers[upcoming.id], store, owner)
    elif seen_count == len(videos):
        st.success("Bravo, tu as vu toutes les vidéos du Bootcamp ! 🎉")

    for index, (module, items) in enumerate(by_module(videos)):
        head, name = module_title(module)
        done = sum(v.id in watched for v in items)
        eyebrow = f"<span class='bc-eyebrow'>{html.escape(head)}</span>" if head else ""
        st.markdown(
            f"<div class='bc-module'>{eyebrow}"
            f"<span class='bc-mname'>{html.escape(name)}</span>"
            f"<span class='bc-mcount'>{done}/{len(items)} vue{'s' if done > 1 else ''}</span></div>",
            unsafe_allow_html=True,
        )
        grid = st.container(key=f"bc_grid_{index}")
        for start in range(0, len(items), 2):
            columns = grid.columns(2, gap="medium")
            for column, video in zip(columns, items[start : start + 2]):
                seen = video.id in watched
                with column, st.container(border=True, key=f"glass_bc_{video.id}"):
                    st.markdown(card_html(video, numbers[video.id], seen), unsafe_allow_html=True)
                    if not video.available:
                        st.button("Bientôt disponible", key=f"bc_open_{video.id}", disabled=True, width="stretch")
                    elif st.button("Revoir" if seen else "▶ Regarder", key=f"bc_open_{video.id}", width="stretch"):
                        show_video(video, numbers[video.id], store, owner)

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
    journal_page.render_backup(store, owner)
