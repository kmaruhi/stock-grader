"""Rubrique « Bootcamp » : vidéos Notion, progression « Vue » gardée avec le code personnel."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import bootcamp_page
import journal_page
from stock_grader.bootcamp import BootcampClient, Video, by_module, module_title, next_video, video_from_page, youtube_id
from stock_grader.journal import JournalCipher
from stock_grader.journal_store import MemoryStore

APP = str(Path(__file__).parent.parent / "app.py")
CLASS_CODE = "LVLUP-2026"
M1, M2 = "Module 1 · Les fondations", "Module 2 · Évaluer et construire son portefeuille"


def video(i, module, link="https://youtu.be/dQw4w9WgXcQ"):
    return Video(id=f"v{i}", title=f"Vidéo {i}", module=module, order=i, youtube=link, description="Résumé.")


VIDEOS = [video(3, M2), video(1, M1), video(2, M1, link=None)]


def test_youtube_links_in_every_format():
    for link in ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s", "https://youtu.be/dQw4w9WgXcQ?si=x",
                 "https://www.youtube.com/embed/dQw4w9WgXcQ", "https://youtube.com/shorts/dQw4w9WgXcQ",
                 "https://m.youtube.com/watch?feature=share&v=dQw4w9WgXcQ"):
        assert youtube_id(link) == "dQw4w9WgXcQ"
    assert youtube_id("https://vimeo.com/123") is None and youtube_id(None) is None


def test_modules_in_order_and_next_unwatched_video():
    groups = by_module(VIDEOS)
    assert [m for m, _ in groups] == [M1, M2]
    assert [v.id for v in groups[0][1]] == ["v1", "v2"]
    assert next_video(VIDEOS, set()).id == "v1"
    assert next_video(VIDEOS, {"v1"}).id == "v3"  # v2 n'a pas encore de lien : sautée
    assert next_video(VIDEOS, {"v1", "v3"}) is None
    assert module_title(M2) == ("Module 2", "Évaluer et construire son portefeuille")


def test_notion_rows_become_videos_and_database_is_found_by_name():
    page = {"id": "430f2c99-c9c6-8179", "properties": {
        "Titre": {"type": "title", "title": [{"plain_text": "Pourquoi investir ?"}]},
        "Module": {"type": "select", "select": {"name": M1}},
        "Ordre": {"type": "number", "number": 1},
        "Lien YouTube": {"type": "url", "url": "https://youtu.be/dQw4w9WgXcQ"},
        "Description": {"type": "rich_text", "rich_text": [{"plain_text": "Pourquoi faire travailler son argent."}]},
    }}
    assert video_from_page(page) == Video("430f2c99c9c68179", "Pourquoi investir ?", M1, 1.0,
                                          "https://youtu.be/dQw4w9WgXcQ", "Pourquoi faire travailler son argent.")
    calls = []

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    def post(url, json, headers, timeout):
        calls.append(url)
        if url.endswith("/search"):
            return Response({"results": [{"id": "aaa", "title": [{"plain_text": "Bootcamp archive"}]},
                                         {"id": "bbb-111", "title": [{"plain_text": "Bootcamp"}]}]})
        return Response({"results": [page], "has_more": False})

    videos = BootcampClient("secret", "", post=post).videos()
    assert [v.title for v in videos] == ["Pourquoi investir ?"]
    assert calls[-1].endswith("/databases/bbb111/query")

    def nothing(url, json, headers, timeout):
        return Response({"results": []})

    assert BootcampClient("secret", "", post=nothing).videos() is None  # base pas encore partagée


def test_watched_videos_are_stored_anonymously():
    store = MemoryStore(JournalCipher(JournalCipher.new_key()), CLASS_CODE)
    assert store.load_watched("ORA7K3PQ9XD") == set() and not store.has_progress("ORA7K3PQ9XD")
    store.save_watched("ORA7K3PQ9XD", {"v1", "v3"})
    assert store.load_watched("ORA7K3PQ9XD") == {"v1", "v3"} and store.has_progress("ORA7K3PQ9XD")
    assert "ORA7K3PQ9XD" not in store.watched  # identifiant anonyme, pas le code


@pytest.fixture
def student(monkeypatch):
    memory = MemoryStore(JournalCipher(JournalCipher.new_key()), CLASS_CODE)
    monkeypatch.setattr(journal_page, "journal_store", lambda: memory)
    monkeypatch.setattr(journal_page, "_cookie", lambda name: None)
    import security

    security._shared_throttle.clear()
    original = bootcamp_page.load_videos
    yield memory
    bootcamp_page.load_videos = original


def open_bootcamp(videos, code=CLASS_CODE):
    bootcamp_page.load_videos = lambda: videos
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["page"] = "bootcamp"
    at.run()
    if code is not None:
        next(t for t in at.text_input if t.label == "Code de la classe").input(code)
        next(b for b in at.button if b.label == "Entrer").click().run()
    return at


def test_bootcamp_requires_the_class_code(student):
    at = open_bootcamp(VIDEOS, code=None)
    assert any(t.label == "Code de la classe" for t in at.text_input)
    assert not any("vidéos vues" in m.value for m in at.markdown)


def test_student_sees_modules_progress_and_watched_videos(student):
    at = open_bootcamp(VIDEOS)
    assert not at.exception
    assert at.subheader[0].value == "Bootcamp" and at.segmented_control[1].value == "Bootcamp"
    md = "\n".join(m.value for m in at.markdown)
    assert "<b>0</b> / 3 vidéos vues" in md
    assert "<span class='bc-eyebrow'>Module 1</span><span class='bc-mname'>Les fondations</span>" in md
    assert "Bientôt disponible" in [b.label for b in at.button]  # vidéo sans lien
    assert any(b.label.startswith("▶ Commencer : Vidéo 1") for b in at.button)
    owner = at.session_state["journal_owner"]
    student.save_watched(owner, {"v1"})
    at.session_state["bootcamp_watched"] = (owner, {"v1"})
    at.run()
    md = "\n".join(m.value for m in at.markdown)
    assert "<b>1</b> / 3 vidéos vues" in md and "✓ Vue" in md
    assert any(b.label.startswith("▶ Continuer : Vidéo 3") for b in at.button)


def test_bootcamp_not_shared_yet(student):
    at = open_bootcamp(None)
    assert "arrivent bientôt" in at.info[0].value


def test_student_area_home_summarises_bootcamp_analyses_and_journal(student, monkeypatch):
    import analyses_page

    monkeypatch.setattr(analyses_page, "load_analyses", lambda: [])
    bootcamp_page.load_videos = lambda: VIDEOS
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["page"] = "eleves"
    at.run()
    next(t for t in at.text_input if t.label == "Code de la classe").input(CLASS_CODE)
    next(b for b in at.button if b.label == "Entrer").click().run()
    assert not at.exception
    assert at.segmented_control[1].options == ["Accueil", "Bootcamp", "Analyses", "Journal"]
    md = "\n".join(m.value for m in at.markdown)
    assert "Bienvenue dans ton espace" in md
    assert "0 / 3 vues" in md and "Prochaine vidéo : Vidéo 1" in md
    assert "Ajoute ta première opération" in md
    # « Voir les analyses » → onglet Analyses de l'espace élèves, sans redemander le code.
    next(b for b in at.button if b.label == "Voir les analyses").click().run()
    assert at.query_params["page"] in ("analyses", ["analyses"])
    assert at.segmented_control[1].value == "Analyses"
    assert not any(t.label == "Code de la classe" for t in at.text_input)
