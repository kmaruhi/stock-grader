"""Page « Bootcamp » : les vidéos du programme, réservées aux élèves (code de la classe).

Les vidéos viennent de la base Notion « Bootcamp » de Lani (liens YouTube « Non répertoriés »).
Chaque élève peut cocher « Vue » : la liste est gardée avec son code personnel (le même que
celui du journal), dans l'onglet « Bootcamp » de la feuille Google, sous un identifiant anonyme.
"""

from __future__ import annotations

import html
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

import journal_page
from stock_grader.analyses import database_id_from_link
from stock_grader import certificate
from stock_grader.bootcamp import (
    MAX_MISTAKES,
    BootcampClient,
    QuizClient,
    QuizQuestion,
    Video,
    by_module,
    certificate_ready,
    mistakes,
    module_title,
    next_video,
    quiz_passed,
    quiz_token,
    quizzes_by_video,
    quizzes_left,
    watch_link,
)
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

.bc-chip.todo {border-color:var(--sg-accent); color:var(--sg-accent); opacity:.9;}
.bc-chips {display:flex; flex-wrap:wrap; gap:.3rem;}
.bc-chips .bc-chip {margin-top:.5rem;}
.bc-count + .bc-count {font-size:.82rem; margin-top:.35rem;}
.bc-qscore {text-align:center; margin:.2rem 0 .8rem;}
.bc-qscore b {font-family:'Cormorant Garamond',serif; font-size:2.2rem; font-weight:500; font-variant-numeric:lining-nums;}
.bc-qscore div {font-size:.9rem; margin-top:.15rem;}
.bc-qscore.ok div {color:var(--sg-yes);} .bc-qscore.ko div {color:var(--sg-no);}
.bc-qrow {padding:.7rem 0; border-top:1px solid var(--sg-glass-edge);}
.bc-qq {font-weight:500; font-size:.92rem; line-height:1.4;}
.bc-qa {font-size:.85rem; margin-top:.3rem; line-height:1.45;}
.bc-qa.ok {color:var(--sg-yes);} .bc-qa.ko {color:var(--sg-no);}
.bc-qx {font-size:.82rem; font-weight:300; opacity:.8; margin-top:.3rem; line-height:1.5;}
[data-testid="stDialog"] [data-testid="stRadio"] label p {font-size:.9rem;}
[data-testid="stDialog"] [data-testid="stRadio"] > label p {font-weight:500;}
[data-testid="stDialog"] [data-testid="stRadio"] {margin-bottom:.6rem;}
[data-testid="stDialog"] [data-testid="stForm"] {background:transparent !important; border:none !important; padding:0 !important;
  box-shadow:none; backdrop-filter:none; -webkit-backdrop-filter:none;}

.bc-cert-lock {text-align:center; font-size:.82rem; font-weight:300; opacity:.75; margin:.4rem 0 0;}
.bc-cert {text-align:center;}
.bc-cert-eyebrow {font-size:.7rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sg-accent); font-weight:500;}
.bc-cert-title {font-family:'Cormorant Garamond',serif; font-size:1.6rem; font-weight:500; margin:.1rem 0 .3rem;}
.bc-cert-text {font-size:.85rem; font-weight:300; opacity:.8; line-height:1.5; margin:0 auto .4rem !important;
  max-width:30rem;}
.st-key-glass_bc_cert [data-testid="stForm"] {background:transparent !important; border:none !important; padding:0 !important;
  box-shadow:none; backdrop-filter:none; -webkit-backdrop-filter:none;}
.st-key-glass_bc_cert [data-testid="stImage"] img {border-radius:.4rem; box-shadow:0 6px 24px rgba(0,0,0,.12);}

.bc-dialog-module {font-size:.7rem; letter-spacing:.16em; text-transform:uppercase; color:var(--sg-accent);}
.bc-dialog-title {font-family:'Cormorant Garamond',serif; font-size:1.6rem; font-weight:500; margin:.1rem 0 .6rem;}
</style>
"""


@st.cache_data(ttl=15 * 60, show_spinner=False)
def _fetch(token: str, database_id: str) -> list[Video] | None:
    return BootcampClient(token, database_id).videos()


@st.cache_data(ttl=15 * 60, show_spinner=False)
def _fetch_quiz(token: str, database_id: str) -> dict[str, list[QuizQuestion]] | None:
    questions = QuizClient(token, database_id).questions()
    return None if questions is None else quizzes_by_video(questions)


def load_quiz() -> dict[str, list[QuizQuestion]]:
    """Questions des quiz par vidéo (relues toutes les 15 min) ; {} si la base n'est pas partagée.

    Une erreur de lecture remonte : le certificat reste alors verrouillé (on ne sait pas quels
    quiz sont à réussir).
    """
    config = journal_page._secret_section("notion")
    if not config or not config.get("token"):
        return {}
    return _fetch_quiz(config["token"], database_id_from_link(config.get("quiz") or "")) or {}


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
    _mark(store, owner, video.id, seen)


def _mark(store: JournalStore, owner: str, token: str, on: bool) -> None:
    """Ajoute ou retire un repère (vidéo vue, quiz réussi) dans la progression de l'élève."""
    watched = set(_watched(store, owner))
    (watched.add if on else watched.discard)(token)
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


def _close_quiz() -> None:
    video_id = st.session_state.pop("bc_quiz_open", None)
    st.session_state.pop(f"bc_quiz_{video_id}_result", None)


@st.dialog("Quiz", width="large", on_dismiss=_close_quiz)
def show_quiz(video: Video, number: int, questions: list[QuizQuestion], store: JournalStore, owner: str) -> None:
    key = f"bc_quiz_{video.id}"
    attempt = st.session_state.get(f"{key}_attempt", 0)
    st.markdown(
        f"<div class='bc-dialog-module'>{len(questions)} question{'s' if len(questions) > 1 else ''}</div>"
        f"<div class='bc-dialog-title'>{number}. {html.escape(video.title)}</div>",
        unsafe_allow_html=True,
    )
    result = st.session_state.get(f"{key}_result")
    if result is None:
        allowed = "aucune erreur" if MAX_MISTAKES == 0 else f"au plus {MAX_MISTAKES} erreur"
        st.caption(f"Choisis une réponse par question. Pour réussir le quiz : {allowed}.")
        with st.form(f"{key}_form_{attempt}", border=False):
            choices = [
                st.radio(
                    f"{index}. {question.question}",
                    list(range(len(question.answers))),
                    format_func=lambda i, q=question: q.answers[i],
                    index=None,
                    key=f"{key}_{attempt}_{question.id}",
                )
                for index, question in enumerate(questions, start=1)
            ]
            sent = st.form_submit_button("Valider mes réponses", type="primary", width="stretch")
        if not sent:
            return
        if any(choice is None for choice in choices):
            st.warning("Réponds à toutes les questions avant de valider.")
            return
        if quiz_passed(questions, choices):
            try:
                _mark(store, owner, quiz_token(video.id), True)
            except Exception:
                st.error("Impossible d'enregistrer ta réussite pour le moment. Réessaie dans quelques minutes.")
                return
        st.session_state[f"{key}_result"] = choices
        st.rerun()

    errors = mistakes(questions, result)
    passed = quiz_passed(questions, result)
    message = "Quiz réussi, bravo ! 🎉" if passed else "Pas encore : revois la vidéo et réessaie."
    st.markdown(
        f"<div class='bc-qscore {'ok' if passed else 'ko'}'><b>{len(questions) - errors}</b> / {len(questions)}"
        f"<div>{message}</div></div>",
        unsafe_allow_html=True,
    )
    rows = []
    for index, (question, choice) in enumerate(zip(questions, result), start=1):
        good = choice == question.correct
        answer = f"<div class='bc-qa {'ok' if good else 'ko'}'>{'✓' if good else '✗'} Ta réponse : {html.escape(question.answers[choice])}</div>"
        if not good:
            answer += f"<div class='bc-qa ok'>✓ Bonne réponse : {html.escape(question.answers[question.correct])}</div>"
        explanation = f"<div class='bc-qx'>{html.escape(question.explanation)}</div>" if question.explanation else ""
        rows.append(f"<div class='bc-qrow'><div class='bc-qq'>{index}. {html.escape(question.question)}</div>{answer}{explanation}</div>")
    st.markdown("".join(rows), unsafe_allow_html=True)
    left, right = st.columns(2, gap="small")
    if left.button("Recommencer le quiz", key=f"{key}_retry", width="stretch"):
        st.session_state.pop(f"{key}_result", None)
        st.session_state[f"{key}_attempt"] = attempt + 1
        st.rerun()
    if right.button("Fermer", key=f"{key}_close", type="primary", width="stretch"):
        _close_quiz()
        st.rerun()


CERT_ZONE = ZoneInfo("Pacific/Tahiti")


@st.cache_data(max_entries=20, show_spinner=False)
def _certificate_files(name: str, day: str, videos: int, modules: int) -> tuple[bytes, bytes]:
    image = certificate.render(name, datetime.fromisoformat(day).date(), videos, modules)
    return certificate.png_bytes(image), certificate.pdf_bytes(image)


def render_certificate(videos: list[Video]) -> None:
    """Certificat débloqué : l'élève écrit son nom (jamais enregistré) et télécharge l'image ou le PDF."""
    with st.container(border=True, key="glass_bc_cert"):
        st.markdown(
            "<div class='bc-cert'><div class='bc-cert-eyebrow'>🎓 Bootcamp terminé</div>"
            "<div class='bc-cert-title'>Ton certificat est prêt</div>"
            "<p class='bc-cert-text'>Bravo, tu as vu toutes les vidéos ! Écris ton nom tel qu'il doit "
            "apparaître sur ton certificat. Il n'est enregistré nulle part : il sert seulement à créer "
            "ton certificat.</p></div>",
            unsafe_allow_html=True,
        )
        with st.form("bc_cert_form", border=False):
            name = st.text_input(
                "Ton prénom et ton nom", max_chars=certificate.MAX_NAME, placeholder="Ex. : Hinano Teriitehau"
            )
            made = st.form_submit_button("Créer mon certificat", type="primary", width="stretch")
        if made:
            try:
                st.session_state["bc_cert_name"] = certificate.clean_name(name)
            except certificate.CertificateError as error:
                st.session_state.pop("bc_cert_name", None)
                st.error(str(error))
        name = st.session_state.get("bc_cert_name")
        if not name:
            return
        day = datetime.now(CERT_ZONE).date().isoformat()
        png, pdf = _certificate_files(name, day, len(videos), len(by_module(videos)))
        st.image(png, width="stretch")
        left, right = st.columns(2, gap="small")
        left.download_button(
            "⬇ Image (PNG)", png, file_name=certificate.file_name(name, "png"), mime="image/png",
            key="bc_cert_png", width="stretch",
        )
        right.download_button(
            "⬇ PDF à imprimer", pdf, file_name=certificate.file_name(name, "pdf"), mime="application/pdf",
            key="bc_cert_pdf", width="stretch",
        )


def card_html(video: Video, number: int, seen: bool, quiz: str | None = None) -> str:
    """Carte d'une vidéo. `quiz` : None (pas de quiz), "later", "todo" ou "passed"."""
    chips = [
        "<span class='bc-chip done'>✓ Vue</span>" if seen
        else "" if video.available
        else "<span class='bc-chip'>Bientôt disponible</span>",
        {
            "later": "<span class='bc-chip'>Quiz après la vidéo</span>",
            "todo": "<span class='bc-chip todo'>Quiz à faire</span>",
            "passed": "<span class='bc-chip done'>✓ Quiz réussi</span>",
        }.get(quiz or "", ""),
    ]
    chip = f"<div class='bc-chips'>{''.join(chips)}</div>" if any(chips) else ""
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
    try:
        quizzes: dict[str, list[QuizQuestion]] | None = load_quiz()
    except Exception:
        quizzes = None
        st.warning("Les quiz ne peuvent pas être chargés pour le moment. Réessaie dans quelques minutes.")

    numbers = {video.id: index for index, video in enumerate(sum((v for _, v in by_module(videos)), []), start=1)}
    seen_count = sum(v.id in watched for v in videos)
    percent = round(100 * seen_count / len(videos))
    quiz_total = sum(1 for v in videos if (quizzes or {}).get(v.id))
    quiz_done = quiz_total - quizzes_left(videos, quizzes or {}, watched)
    quiz_line = (
        f"<div class='bc-count'>{quiz_done} / {quiz_total} quiz réussi{'s' if quiz_done > 1 else ''}</div>"
        if quiz_total else ""
    )
    st.markdown(
        f"<div class='bc-progress'><div class='bc-count'><b>{seen_count}</b> / {len(videos)} vidéos vues</div>"
        f"<div class='bc-bar'><div style='width:{percent}%'></div></div>{quiz_line}</div>",
        unsafe_allow_html=True,
    )
    upcoming = next_video(videos, watched)
    if upcoming:
        verb = "Commencer" if seen_count == 0 else "Continuer"
        if st.button(f"▶ {verb} : {upcoming.title}", key="bc_next", type="primary", width="stretch"):
            show_video(upcoming, numbers[upcoming.id], store, owner)
    if quizzes is not None and certificate_ready(videos, watched, quizzes):
        render_certificate(videos)
    else:
        missing = []
        if len(videos) - seen_count:
            left = len(videos) - seen_count
            missing.append(f"{left} vidéo{'s' if left > 1 else ''}")
        if quiz_total - quiz_done:
            missing.append(f"{quiz_total - quiz_done} quiz")
        rule = "vu toutes les vidéos et réussi tous les quiz" if quiz_total else "vu toutes les vidéos"
        still = f" (encore {' et '.join(missing)})" if missing else ""
        st.markdown(
            f"<p class='bc-cert-lock'>🎓 Ton certificat se débloque quand tu as {rule}{still}.</p>",
            unsafe_allow_html=True,
        )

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
                questions = (quizzes or {}).get(video.id)
                state = None
                if questions:
                    state = "passed" if quiz_token(video.id) in watched else "todo" if seen else "later"
                with column, st.container(border=True, key=f"glass_bc_{video.id}"):
                    st.markdown(card_html(video, numbers[video.id], seen, state), unsafe_allow_html=True)
                    place = st.columns(2, gap="small") if questions else [st.container()]
                    if not video.available:
                        place[0].button("Bientôt disponible", key=f"bc_open_{video.id}", disabled=True, width="stretch")
                    elif place[0].button("Revoir" if seen else "▶ Regarder", key=f"bc_open_{video.id}", width="stretch"):
                        show_video(video, numbers[video.id], store, owner)
                    if questions and place[1].button(
                        "Refaire le quiz" if state == "passed" else "📝 Quiz",
                        key=f"bc_quiz_open_{video.id}",
                        disabled=not seen,
                        type="primary" if state == "todo" else "secondary",
                        width="stretch",
                    ):
                        st.session_state.pop(f"bc_quiz_{video.id}_result", None)
                        st.session_state["bc_quiz_open"] = video.id

    # Quiz ouvert : réaffiché à chaque passage jusqu'à « Fermer » ou la croix.
    opened = next((v for v in videos if v.id == st.session_state.get("bc_quiz_open")), None)
    if opened and (quizzes or {}).get(opened.id):
        show_quiz(opened, numbers[opened.id], quizzes[opened.id], store, owner)

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
    journal_page.render_backup(store, owner)
