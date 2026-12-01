"""Page « Mon journal » : code de la classe puis code personnel (feuille Google simulée)."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import journal_page
from stock_grader.journal import BUY, JournalCipher, Trade
from stock_grader.journal_store import MemoryStore

APP = str(Path(__file__).parent.parent / "app.py")
CLASS_CODE = "LVLUP-2026"
MY_CODE = "ORA-7K3P-Q9XD"


@pytest.fixture
def store(monkeypatch):
    memory = MemoryStore(JournalCipher(JournalCipher.new_key()), CLASS_CODE)
    monkeypatch.setattr(journal_page, "journal_store", lambda: memory)
    monkeypatch.setattr(journal_page, "quote", lambda ticker: (200.0, "USD"))
    import streamlit as st

    st.cache_data.clear()
    return memory


def open_journal():
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["page"] = "journal"
    return at.run()


def enter_class_code(at, code=CLASS_CODE):
    next(t for t in at.text_input if t.label == "Code de la classe").input(code)
    next(b for b in at.button if b.label == "Entrer").click().run()
    return at


def open_my_journal(at, code=MY_CODE):
    next(t for t in at.text_input if t.label == "Mon code personnel").input(code)
    next(b for b in at.button if b.label == "Ouvrir mon journal").click().run()
    return at


def text(at):
    return "\n".join(m.value for m in at.markdown)


def test_not_configured_shows_setup_message(monkeypatch):
    monkeypatch.setattr(journal_page, "journal_store", lambda: None)
    at = open_journal()
    assert not at.exception
    assert "en cours de mise en place" in at.info[0].value


def test_wrong_class_code_is_refused_and_blocked_after_five_tries(store):
    at = open_journal()
    for _ in range(5):
        enter_class_code(at, "mauvais")
        assert "Code incorrect" in at.error[0].value
    enter_class_code(at, CLASS_CODE)  # même le bon code attend une minute après 5 erreurs
    assert "Trop d'essais" in at.error[0].value
    assert not any(t.label == "Mon code personnel" for t in at.text_input)


def test_class_code_ignores_case_and_dashes(store):
    at = enter_class_code(open_journal(), "lvlup 2026")
    assert not at.exception
    assert any(t.label == "Mon code personnel" for t in at.text_input)


def test_new_student_creates_a_journal_with_a_generated_code(store):
    at = enter_class_code(open_journal())
    code = at.code[0].value
    assert code.startswith("ORA-")
    create = next(b for b in at.button if b.label == "Créer mon journal")
    assert create.disabled  # il faut d'abord confirmer avoir noté le code
    at.checkbox(key="journal_code_noted").check().run()
    next(b for b in at.button if b.label == "Créer mon journal").click().run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Mon suivi", "Ajouter une opération", "Historique"]
    from stock_grader.journal_store import normalize_code

    assert store.has_journal(normalize_code(code))


def test_unknown_personal_code_is_refused(store):
    at = open_my_journal(enter_class_code(open_journal()), "ORA-AAAA-BBBB")
    assert "Aucun journal ne correspond" in at.error[0].value
    assert not any(t.label == "Mon suivi" for t in at.tabs)


def test_student_reopens_journal_adds_a_purchase_and_sees_follow_up(store):
    store.save("ORA7K3PQ9XD", [])
    at = open_my_journal(enter_class_code(open_journal()), "ora 7k3p q9xd")
    assert [t.label for t in at.tabs] == ["Mon suivi", "Ajouter une opération", "Historique"]
    assert "Aucune opération" in at.info[0].value
    assert "chiffré" in text(at)

    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    assert not at.exception
    at.number_input[0].set_value(4.0)
    at.text_area[0].input("Note C mais CA en hausse")
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert "Achat de 4 AAPL enregistré(e)." in at.success[0].value
    saved = store.load("ORA7K3PQ9XD")
    assert len(saved) == 1 and saved[0].quantity == 4 and saved[0].reason == "Note C mais CA en hausse"
    assert "AAPL" not in "".join(next(iter(store.rows.values())))  # stocké chiffré

    next(b for b in at.button if b.label == "Fermer mon journal").click().run()
    assert any(t.label == "Mon code personnel" for t in at.text_input)  # le code est redemandé


def test_follow_up_and_history_for_existing_journal(store):
    store.save("ORA7K3PQ9XD", [Trade(date(2026, 1, 5), "AAPL", "Apple Inc.", BUY, 10, 150.0, 5.0, "USD", "test", "B")])
    at = open_my_journal(enter_class_code(open_journal()))
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Valeur actuelle (USD)"] == "2 000,00 $"
    assert metrics["Plus/moins-value latente"] == "+495,00 $"
    assert at.dataframe[0].value.iloc[0]["Note à l'achat → aujourd'hui"] == "B → C"
    assert at.download_button[0].label == "Télécharger en Excel"


def test_selling_more_than_held_is_refused(store):
    store.save("ORA7K3PQ9XD", [])
    at = open_my_journal(enter_class_code(open_journal()))
    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    at.radio[0].set_value("Vente")
    at.number_input[0].set_value(1.0)
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert "seulement 0 détenue" in at.error[0].value


def test_nav_switches_between_grading_and_journal(store):
    at = open_journal()
    assert at.segmented_control[0].value == "Mon journal"
    at.segmented_control[0].set_value("Noter").run()
    assert not at.exception and "page" not in at.query_params
    assert at.text_input[0].label == "Société ou symbole"
    at.segmented_control[0].set_value("Mon journal").run()
    assert at.subheader[0].value == "Mon journal d'investissement"


def test_class_code_chosen_in_the_secrets_wins_and_keeps_its_leading_zero(store, monkeypatch):
    monkeypatch.setattr(journal_page, "_secret_section", lambda name: {"class_code": "012345"})
    at = enter_class_code(open_journal(), CLASS_CODE)  # le code de la feuille ne marche plus
    assert "Code incorrect" in at.error[0].value
    at = enter_class_code(open_journal(), "012345")
    assert any(t.label == "Mon code personnel" for t in at.text_input)
    at = enter_class_code(open_journal(), "12345")  # sans le 0 : refusé
    assert "Code incorrect" in at.error[0].value

