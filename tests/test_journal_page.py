"""Page « Mon journal » avec connexion et feuille Google simulées (aucun accès réseau)."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import journal_page
from stock_grader.journal import BUY, JournalCipher, Trade
from stock_grader.journal_store import MemoryStore

APP = str(Path(__file__).parent.parent / "app.py")
STUDENT = "eleve@lycee.fr"


@pytest.fixture
def store(monkeypatch):
    memory = MemoryStore(JournalCipher(JournalCipher.new_key()), {STUDENT})
    monkeypatch.setattr(journal_page, "journal_store", lambda: memory)
    monkeypatch.setattr(journal_page, "login_configured", lambda: True)
    monkeypatch.setattr(journal_page, "quote", lambda ticker: (200.0, "USD"))
    import streamlit as st

    st.cache_data.clear()
    return memory


def open_journal(email):
    journal_page.current_email = lambda: email
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["page"] = "journal"
    return at.run()


@pytest.fixture(autouse=True)
def restore_email():
    original = journal_page.current_email
    yield
    journal_page.current_email = original


def text(at):
    return "\n".join(m.value for m in at.markdown)


def test_not_configured_shows_setup_message(monkeypatch):
    monkeypatch.setattr(journal_page, "journal_store", lambda: None)
    at = open_journal(None)
    assert not at.exception
    assert "en cours de mise en place" in at.info[0].value


def test_logged_out_student_sees_google_login(store):
    at = open_journal(None)
    assert any(b.label == "Se connecter avec Google" for b in at.button)
    assert not at.tabs


def test_unknown_address_is_refused(store):
    at = open_journal("intrus@gmail.com")
    assert "Accès réservé aux élèves inscrits" in at.warning[0].value
    assert not at.tabs


def test_student_adds_a_purchase_and_sees_follow_up(store):
    at = open_journal(STUDENT)
    assert [t.label for t in at.tabs] == ["Mon suivi", "Ajouter une opération", "Historique"]
    assert "Aucune opération" in at.info[0].value
    assert "chiffré" in text(at)

    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    assert not at.exception
    assert "Apple Inc." in text(at)  # nom et note ORA SCORE (source factice des tests)
    at.number_input[0].set_value(4.0)
    at.text_area[0].input("Note C mais CA en hausse")
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert not at.exception
    assert "Achat de 4 AAPL enregistré(e)." in at.success[0].value

    saved = store.load(STUDENT)
    assert len(saved) == 1 and saved[0].quantity == 4 and saved[0].price == 200.0
    assert saved[0].grade == "C" and saved[0].reason == "Note C mais CA en hausse"
    assert "AAPL" not in "".join(next(iter(store.rows.values())))  # stocké chiffré


def test_follow_up_and_history_for_existing_journal(store):
    store.save(STUDENT, [Trade(date(2026, 1, 5), "AAPL", "Apple Inc.", BUY, 10, 150.0, 5.0, "USD", "test", "B")])
    at = open_journal(STUDENT)
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Valeur actuelle (USD)"] == "2 000,00 $"
    assert metrics["Plus/moins-value latente"] == "+495,00 $"
    df = at.dataframe[0].value
    assert df.iloc[0]["Note à l'achat → aujourd'hui"] == "B → C"
    assert at.download_button[0].label == "Télécharger en Excel"
    assert at.data_editor[0].value.iloc[0]["Pourquoi"] == "test"


def test_selling_more_than_held_is_refused(store):
    at = open_journal(STUDENT)
    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    at.radio[0].set_value("Vente")
    at.number_input[0].set_value(1.0)
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert "seulement 0 détenue" in at.error[0].value
    assert store.load(STUDENT) == []


def test_nav_switches_between_grading_and_journal(store):
    at = open_journal(None)
    assert at.segmented_control[0].value == "Mon journal"
    at.segmented_control[0].set_value("Noter une action").run()
    assert not at.exception
    assert "page" not in at.query_params
    assert at.text_input[0].label == "Société ou symbole"
    at.segmented_control[0].set_value("Mon journal").run()
    assert at.query_params["page"] in ("journal", ["journal"])
    assert at.subheader[0].value == "Mon journal d'investissement"
