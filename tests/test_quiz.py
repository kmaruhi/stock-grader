"""Quiz du Bootcamp : questions Notion liées à chaque vidéo, réussite avec au plus 1 erreur."""

import pytest
from streamlit.testing.v1 import AppTest

import bootcamp_page
from stock_grader.bootcamp import (
    QuizClient,
    QuizQuestion,
    certificate_ready,
    quiz_from_page,
    quiz_passed,
    quiz_token,
    quizzes_by_video,
)
from test_bootcamp import APP, CLASS_CODE, M1, M2, open_bootcamp, student, video  # noqa: F401

VIDEOS = [video(1, M1), video(2, M2)]


def text(value):
    return {"type": "rich_text", "rich_text": [{"plain_text": value}]} if value else {"type": "rich_text", "rich_text": []}


def notion_question(qid, video_id, order, question, answers, good, explanation=""):
    props = {
        "Question": {"type": "title", "title": [{"plain_text": question}]},
        "Vidéo": {"type": "relation", "relation": [{"id": video_id}]},
        "Ordre": {"type": "number", "number": order},
        "Bonne réponse": {"type": "select", "select": {"name": good} if good else None},
        "Explication": text(explanation),
    }
    for letter, answer in zip("ABCD", answers + [None] * (4 - len(answers))):
        props[f"Réponse {letter}"] = text(answer)
    return {"id": qid, "properties": props}


def question(i, video_id, correct=0, answers=("Bonne", "Mauvaise", "Autre", "Encore")):
    return QuizQuestion(f"q{i}", video_id, i, f"Question {i} ?", tuple(answers), correct, f"Parce que {i}.")


QUIZ = {"v1": [question(1, "v1"), question(2, "v1", correct=1), question(3, "v1", answers=("Vrai", "Faux"))]}


def test_notion_rows_become_questions_including_true_false():
    multiple = quiz_from_page(notion_question("q-1", "v-1", 2, "Qu'est-ce qu'une action ?",
                                              ["Un prêt", "Un titre de propriété", "Un contrat", "Une dette"], "B", "Car…"))
    assert multiple.video_id == "v1" and multiple.correct == 1 and len(multiple.answers) == 4
    assert multiple.explanation == "Car…"
    true_false = quiz_from_page(notion_question("q-2", "v-1", 1, "Vrai ou faux ?", ["Vrai", "Faux"], "B"))
    assert true_false.answers == ("Vrai", "Faux") and true_false.correct == 1
    # Questions incomplètes ignorées : pas de vidéo, pas de bonne réponse, bonne réponse vide.
    assert quiz_from_page(notion_question("q-3", "v-1", 1, "?", ["Vrai", "Faux"], None)) is None
    assert quiz_from_page(notion_question("q-4", "v-1", 1, "?", ["Vrai", "Faux"], "C")) is None
    orphan = notion_question("q-5", "v-1", 1, "?", ["Vrai", "Faux"], "A")
    orphan["properties"]["Vidéo"]["relation"] = []
    assert quiz_from_page(orphan) is None
    grouped = quizzes_by_video([multiple, true_false])
    assert [q.id for q in grouped["v1"]] == ["q2", "q1"]  # dans l'ordre de la colonne « Ordre »


def test_quiz_client_finds_the_quiz_table_by_name(monkeypatch):
    calls = []

    def post(self, url, payload):
        calls.append(url)
        if url.endswith("/search"):
            return {"results": [
                {"id": "aaa", "title": [{"plain_text": "Bootcamp"}]},
                {"id": "bbb-1", "title": [{"plain_text": "Quiz Bootcamp"}]},
            ]}
        return {"results": [notion_question("q-1", "v-1", 1, "?", ["Vrai", "Faux"], "A"),
                            {**notion_question("q-2", "v-1", 2, "?", ["Vrai", "Faux"], "A"), "in_trash": True}]}

    monkeypatch.setattr(QuizClient, "_post", post)
    questions = QuizClient("token", "").questions()
    assert [q.id for q in questions] == ["q1"] and calls[-1].endswith("/databases/bbb1/query")


def test_passing_allows_at_most_one_mistake():
    questions = QUIZ["v1"]
    assert quiz_passed(questions, [0, 1, 0])
    assert quiz_passed(questions, [0, 0, 0])  # 1 erreur
    assert not quiz_passed(questions, [1, 0, 0])  # 2 erreurs


def test_certificate_also_needs_every_quiz():
    watched = {"v1", "v2"}
    assert not certificate_ready(VIDEOS, watched, QUIZ)
    assert certificate_ready(VIDEOS, watched | {quiz_token("v1")}, QUIZ)


@pytest.fixture
def quiz(student, monkeypatch):  # noqa: F811
    monkeypatch.setattr(bootcamp_page, "load_quiz", lambda: QUIZ)
    return student


def test_quiz_opens_after_the_video_and_records_success(quiz):
    at = open_bootcamp(VIDEOS)
    assert not at.exception
    md = "\n".join(m.value for m in at.markdown)
    assert "0 / 1 quiz réussi" in md and "Quiz après la vidéo" in md
    assert "vu toutes les vidéos et réussi tous les quiz (encore 2 vidéos et 1 quiz)" in md
    button = next(b for b in at.button if b.key == "bc_quiz_open_v1")
    assert button.disabled  # pas avant d'avoir vu la vidéo

    owner = at.session_state["journal_owner"]
    at.session_state["bootcamp_watched"] = (owner, {"v1", "v2"})
    at.run()
    assert "Quiz à faire" in "\n".join(m.value for m in at.markdown)
    assert not any(t.label == "Ton prénom et ton nom" for t in at.text_input)  # quiz pas encore réussi

    next(b for b in at.button if b.key == "bc_quiz_open_v1").click().run()
    radios = [r for r in at.radio if r.label.startswith(("1.", "2.", "3."))]
    assert [r.label for r in radios] == ["1. Question 1 ?", "2. Question 2 ?", "3. Question 3 ?"]
    radios[0].set_value(1)  # erreur
    radios[1].set_value(0)  # erreur
    radios[2].set_value(0)
    next(b for b in at.button if b.label == "Valider mes réponses").click().run()
    md = "\n".join(m.value for m in at.markdown)
    assert "<b>1</b> / 3" in md and "Pas encore" in md and "Bonne réponse : Bonne" in md
    assert quiz_token("v1") not in quiz.load_watched(owner)

    next(b for b in at.button if b.label == "Recommencer le quiz").click().run()
    radios = [r for r in at.radio if r.label.startswith(("1.", "2.", "3."))]
    for radio, value in zip(radios, (0, 1, 1)):  # 1 erreur : réussi
        radio.set_value(value)
    next(b for b in at.button if b.label == "Valider mes réponses").click().run()
    assert "Quiz réussi, bravo" in "\n".join(m.value for m in at.markdown)
    assert quiz_token("v1") in quiz.load_watched(owner)

    next(b for b in at.button if b.label == "Fermer").click().run()
    assert not at.exception
    assert any(t.label == "Ton prénom et ton nom" for t in at.text_input)  # certificat débloqué


def test_unanswered_questions_are_not_graded(quiz):
    at = open_bootcamp(VIDEOS)
    owner = at.session_state["journal_owner"]
    at.session_state["bootcamp_watched"] = (owner, {"v1"})
    at.run()
    next(b for b in at.button if b.key == "bc_quiz_open_v1").click().run()
    next(b for b in at.button if b.label == "Valider mes réponses").click().run()
    assert "Réponds à toutes les questions avant de valider." in [w.value for w in at.warning]
