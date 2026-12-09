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


COOKIES = {}  # cookies simulés du navigateur


@pytest.fixture
def store(monkeypatch):
    memory = MemoryStore(JournalCipher(JournalCipher.new_key()), CLASS_CODE)
    COOKIES.clear()
    monkeypatch.setattr(journal_page, "_cookie", lambda name: COOKIES.get(name))
    monkeypatch.setattr(journal_page, "journal_store", lambda: memory)
    monkeypatch.setattr(journal_page, "quote", lambda ticker: (200.0, "USD"))
    import streamlit as st

    st.cache_data.clear()
    import security

    security._shared_throttle.clear()  # le compteur d'essais est partagé : remis à zéro entre les tests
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
    """Ouvre un journal existant avec le code de secours (cas d'un autre appareil)."""
    at.text_input(key="backup_code_input").input(code)
    next(b for b in at.button if b.label == "Ouvrir ce journal").click().run()
    return at



def text(at):
    return "\n".join(m.value for m in at.markdown)


def test_not_configured_shows_setup_message(monkeypatch):
    monkeypatch.setattr(journal_page, "journal_store", lambda: None)
    at = open_journal()
    assert not at.exception
    assert "en cours de mise en place" in at.info[0].value


def test_wrong_class_code_is_refused_and_blocked_after_eight_tries(store):
    at = open_journal()
    for _ in range(8):
        enter_class_code(at, "mauvais")
        assert "Code incorrect" in at.error[0].value
    enter_class_code(at, CLASS_CODE)  # même le bon code attend après 8 erreurs
    assert "Trop d'essais incorrects" in at.error[0].value
    assert not at.tabs


def test_class_code_ignores_case_and_dashes_and_opens_the_journal_directly(store):
    at = enter_class_code(open_journal(), "lvlup 2026")
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Mon suivi", "Ajouter une opération", "Historique"]
    assert "Aucune opération" in at.info[0].value
    assert store.rows == {}  # rien n'est écrit dans la feuille avant la première opération
    assert at.code[0].value.startswith("ORA-")  # code de secours affiché


def test_returning_student_goes_straight_in_thanks_to_the_browser(store):
    store.save("ORA7K3PQ9XD", [Trade(date(2026, 1, 5), "AAPL", "Apple Inc.", BUY, 1, 100.0)])
    COOKIES.update({"ora_classe": journal_page.class_fingerprint(CLASS_CODE), "ora_journal": "ORA7K3PQ9XD"})
    at = open_journal()  # aucun code à taper
    assert not at.exception
    assert not any(t.label == "Code de la classe" for t in at.text_input)
    assert at.code[0].value == "ORA-7K3P-Q9XD"
    assert at.dataframe[0].value.iloc[0]["Action"] == "Apple Inc. (AAPL)"


def test_old_class_code_in_the_browser_no_longer_works_after_a_change(store):
    COOKIES.update({"ora_classe": "ANCIENCODE"})
    at = open_journal()
    assert any(t.label == "Code de la classe" for t in at.text_input)


def test_backup_code_opens_the_journal_on_another_device(store):
    store.save("ORA7K3PQ9XD", [Trade(date(2026, 1, 5), "AAPL", "Apple Inc.", BUY, 1, 100.0)])
    at = enter_class_code(open_journal())  # nouvel appareil : journal vide créé automatiquement
    assert at.code[0].value != "ORA-7K3P-Q9XD"
    at = open_my_journal(at, "ora 7k3p q9xd")
    assert "Ton journal est ouvert sur cet appareil." in at.success[0].value
    assert at.code[0].value == "ORA-7K3P-Q9XD"
    assert at.dataframe[0].value.iloc[0]["Action"] == "Apple Inc. (AAPL)"


def test_unknown_backup_code_is_refused(store):
    at = open_my_journal(enter_class_code(open_journal()), "ORA-AAAA-BBBB")
    assert "Aucun journal ne correspond" in at.error[0].value


def test_student_adds_a_purchase(store):
    at = enter_class_code(open_journal())
    owner = journal_page.normalize_code(at.code[0].value)
    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    assert not at.exception
    at.number_input[0].set_value(4.0)
    at.text_area[0].input("Note C mais CA en hausse")
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert "Achat de 4 AAPL enregistré(e)." in at.success[0].value
    saved = store.load(owner)
    assert len(saved) == 1 and saved[0].quantity == 4 and saved[0].reason == "Note C mais CA en hausse"
    assert "AAPL" not in "".join(next(iter(store.rows.values())))  # stocké chiffré


def test_follow_up_and_history_for_existing_journal(store):
    store.save("ORA7K3PQ9XD", [Trade(date(2026, 1, 5), "AAPL", "Apple Inc.", BUY, 10, 150.0, 5.0, "USD", "test", "B")])
    COOKIES.update({"ora_journal": "ORA7K3PQ9XD"})
    at = enter_class_code(open_journal())
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Valeur actuelle (USD)"] == "2 000,00 $"
    assert metrics["Plus/moins-value latente"] == "+495,00 $"
    assert at.dataframe[0].value.iloc[0]["Note à l'achat → aujourd'hui"] == "B → C"
    assert at.download_button[0].label == "Télécharger en Excel"


def test_selling_more_than_held_is_refused(store):
    at = enter_class_code(open_journal())
    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    at.radio[0].set_value("Vente")
    at.number_input[0].set_value(1.0)
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    assert "seulement 0 détenue" in at.error[0].value


def test_nav_switches_between_grading_and_journal(store):
    at = open_journal()
    enter_class_code(at)
    # En haut : ORA SCORE / Espace élèves ; dans l'espace : Accueil, Bootcamp, Analyses, Journal.
    assert at.segmented_control[0].value == "Espace élèves" and at.segmented_control[1].value == "Journal"
    at.segmented_control[0].set_value("ORA SCORE").run()
    assert not at.exception and at.query_params["page"] in ("ora", ["ora"])
    assert at.text_input[0].label == "Société ou symbole"
    at.segmented_control[0].set_value("Espace élèves").run()
    assert at.query_params["page"] in ("eleves", ["eleves"])
    assert "Bienvenue dans ton espace" in text(at)  # accueil de l'espace élèves (code déjà donné)
    at.segmented_control[1].set_value("Journal").run()
    assert at.subheader[0].value == "Mon journal d'investissement"


def test_class_code_chosen_in_the_secrets_wins_and_keeps_its_leading_zero(store, monkeypatch):
    monkeypatch.setattr(journal_page, "_secret_section", lambda name: {"class_code": "012345"})
    at = enter_class_code(open_journal(), CLASS_CODE)  # le code de la feuille ne marche plus
    assert "Code incorrect" in at.error[0].value
    at = enter_class_code(open_journal(), "012345")
    assert [t.label for t in at.tabs] == ["Mon suivi", "Ajouter une opération", "Historique"]
    at = enter_class_code(open_journal(), "12345")  # sans le 0 : refusé
    assert "Code incorrect" in at.error[0].value



def add_purchase(at, chart=""):
    at.text_input(key="journal_query").input("AAPL")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    at.number_input[0].set_value(2.0)
    next(t for t in at.text_input if t.label.startswith("Lien de mon graphique")).input(chart)
    next(b for b in at.button if b.label == "Enregistrer l'opération").click().run()
    return at


def test_purchase_with_a_tradingview_link_shows_the_chart_in_follow_up(store):
    at = enter_class_code(open_journal())
    owner = journal_page.normalize_code(at.code[0].value)
    at = add_purchase(at, "https://www.tradingview.com/x/AbC123/")
    assert not at.exception and "enregistré" in at.success[0].value
    assert store.load(owner)[0].chart == "https://www.tradingview.com/x/AbC123/"
    at = open_journal()  # nouvelle visite, même appareil
    COOKIES.update({"ora_journal": owner})
    at = enter_class_code(at)
    assert any(e.label == "Voir mon graphique · Apple Inc. (AAPL)" for e in at.expander)
    assert len(at.get("image")) == 1
    assert at.data_editor[0].value.iloc[0]["Graphique"] == "https://www.tradingview.com/x/AbC123/"


def test_invalid_chart_link_is_refused(store):
    at = add_purchase(enter_class_code(open_journal()), "pas un lien")
    assert "adresse web complète" in at.error[0].value
    assert store.rows == {}


def test_follow_up_without_charts_shows_a_tip(store):
    at = add_purchase(enter_class_code(open_journal())).run()  # « Mon suivi » se met à jour au rechargement
    assert "Astuce : ajoute le lien de ton graphique" in "\n".join(c.value for c in at.caption)


def test_the_browser_keeps_a_fingerprint_of_the_class_code_not_the_code(store):
    fingerprint = journal_page.class_fingerprint("LVLUP-2026")
    assert fingerprint == journal_page.class_fingerprint("lvlup 2026") and "LVLUP" not in fingerprint
    COOKIES.update({"ora_classe": "LVLUP2026"})  # ancien format (code en clair) : redemandé
    assert any(t.label == "Code de la classe" for t in open_journal().text_input)


def test_backup_code_guessing_is_limited(store):
    at = enter_class_code(open_journal())
    for _ in range(8):
        at = open_my_journal(at, "ORA-AAAA-BBBB")
    at = open_my_journal(at, "ORA-CCCC-DDDD")
    assert "Trop d'essais incorrects" in at.error[0].value


def test_typed_text_is_shown_as_plain_text(store):
    at = enter_class_code(open_journal())
    at.text_input(key="journal_query").input("[clic](https://exemple.fr)")
    next(b for b in at.button if b.label == "Rechercher").click().run()
    assert "\\[clic\\]\\(https://exemple.fr\\)" in at.warning[0].value

