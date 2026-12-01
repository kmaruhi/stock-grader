"""Analyses de Lani : lecture de la base Notion (API simulée), niveaux et page réservée."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import analyses_page
import journal_page
from stock_grader.analyses import (
    NotionClient,
    analysis_from_page,
    blocks_to_markdown,
    database_id_from_link,
    distance,
    tradingview_image,
    zone_position,
)
from stock_grader.journal import JournalCipher
from stock_grader.journal_store import MemoryStore

from notion_fixture import api_pages

APP = str(Path(__file__).parent.parent / "app.py")


def test_page_properties_are_read_like_in_notion():
    crcl = analysis_from_page(api_pages()[2], body="Mon raisonnement")
    assert crcl.ticker == "CRCL" and crcl.company == "Circle Internet Group"
    assert crcl.status == "Position ouverte" and crcl.status_kind == "open"
    assert crcl.grade == "A" and crcl.published == date(2026, 7, 2)
    assert crcl.entry_zone == (65, 73)  # « min » et « max » inversés dans Notion : zone remise dans l'ordre
    assert crcl.targets == [("TP1", 105), ("TP2", 158), ("TP3", 212)]
    assert crcl.stop is None
    assert crcl.charts == ("https://www.tradingview.com/x/467cpQMQ/",)


def test_levels_relative_to_price():
    assert distance(50, 105) == pytest.approx(1.1)
    assert distance(None, 105) is None
    assert zone_position(49.3, (65, 73)) == "sous la zone d'entrée"
    assert zone_position(70, (65, 73)) == "dans la zone d'entrée"
    assert zone_position(80, (65, 73)) == "au-dessus de la zone d'entrée"


def test_tradingview_links_become_images():
    assert tradingview_image("https://www.tradingview.com/x/467cpQMQ/") == (
        "https://s3.tradingview.com/snapshots/4/467cpQMQ.png"
    )
    assert tradingview_image("https://www.tradingview.com/x/BO02LEap/").endswith("/b/BO02LEap.png")
    assert tradingview_image("https://exemple.fr/graph.png") == "https://exemple.fr/graph.png"
    assert tradingview_image("https://exemple.fr/page") is None


def test_database_id_from_the_shared_link():
    link = "https://app.notion.com/p/cd3794526a324795b7f8936e4b520d6f?v=381e55f3acb343a3a97a54745112bbe4&source=copy_link"
    assert database_id_from_link(link) == "cd3794526a324795b7f8936e4b520d6f"


def test_page_body_becomes_markdown():
    blocks = [
        {"type": "heading_2", "heading_2": {"rich_text": [{"plain_text": "Pourquoi"}]}},
        {"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "CA en forte hausse."}]}},
        {"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"plain_text": "FCF positif"}]}},
        {"type": "numbered_list_item", "numbered_list_item": {"rich_text": [{"plain_text": "Entrer"}]}},
        {"type": "numbered_list_item", "numbered_list_item": {"rich_text": [{"plain_text": "Attendre"}]}},
        {"type": "image", "image": {"type": "external", "external": {"url": "https://x.fr/a.png"}}},
    ]
    assert blocks_to_markdown(blocks) == (
        "#### Pourquoi\n\nCA en forte hausse.\n\n- FCF positif\n\n1. Entrer\n\n2. Attendre\n\n![](https://x.fr/a.png)"
    )


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def test_notion_client_pages_through_results_and_reads_bodies():
    pages = api_pages()
    calls = []

    def post(url, json, headers, timeout):
        calls.append((url, json.get("start_cursor"), headers["Notion-Version"]))
        if json.get("start_cursor") is None:
            return FakeResponse({"results": pages[:4], "has_more": True, "next_cursor": "c2"})
        return FakeResponse({"results": pages[4:], "has_more": False})

    def get(url, headers, timeout):
        text = "Analyse CRCL" if "page-2" in url else None
        blocks = [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": text}]}}] if text else []
        return FakeResponse({"results": blocks, "has_more": False})

    client = NotionClient("secret", "db123", post=post, get=get)
    analyses = client.analyses()
    assert [a.ticker for a in analyses] == ["TEM", "GRAB", "CRCL", "HOOD", "GFI", "PGNY"]
    assert calls[0][0].endswith("/databases/db123/query") and calls[1][1] == "c2"
    assert analyses[2].body == "Analyse CRCL" and analyses[0].body == ""


# --- Page réservée aux élèves (code de la classe) ------------------------------------

CLASS_CODE = "LVLUP-2026"


@pytest.fixture
def student(monkeypatch):
    memory = MemoryStore(JournalCipher(JournalCipher.new_key()), CLASS_CODE)
    monkeypatch.setattr(journal_page, "journal_store", lambda: memory)
    monkeypatch.setattr(journal_page, "quote", lambda ticker: (50.0, "USD"))
    original_loader = analyses_page.load_analyses
    yield
    analyses_page.load_analyses = original_loader


def open_analyses(code, analyses):
    analyses_page.load_analyses = lambda: analyses
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["page"] = "analyses"
    at.run()
    if code is not None:
        next(t for t in at.text_input if t.label == "Code de la classe").input(code)
        next(b for b in at.button if b.label == "Entrer").click().run()
    return at


def test_analyses_require_the_class_code(student):
    at = open_analyses(None, [analysis_from_page(p) for p in api_pages()])
    assert at.subheader[0].value == "Les analyses de Lani"
    assert any(t.label == "Code de la classe" for t in at.text_input)
    assert "an-tick" not in "\n".join(m.value for m in at.markdown)


def test_wrong_class_code_is_refused(student):
    at = open_analyses("pas-le-bon", [analysis_from_page(p) for p in api_pages()])
    assert "Code incorrect" in at.error[0].value
    assert "an-tick" not in "\n".join(m.value for m in at.markdown)


def test_student_sees_every_analysis_with_levels_and_filters(student):
    at = open_analyses(CLASS_CODE, [analysis_from_page(p) for p in api_pages()])
    assert not at.exception
    md = "\n".join(m.value for m in at.markdown)
    for ticker in ("TEM", "GRAB", "CRCL", "HOOD", "GFI", "PGNY"):
        assert f"<div class='an-tick'>{ticker}</div>" in md
    assert "6 analyses · 3 position(s) ouverte(s) · 2 objectif(s) atteint(s)" in md
    assert "pas un conseil financier" in md
    # CRCL : zone 65–73 $, TP1 105 $ à +110 % du cours simulé (50 $), stop non renseigné.
    assert "65,00 &#36; – 73,00 &#36;" in md and "+110,0 %" in md and "non renseigné" in md
    assert "sous la zone d&#x27;entrée" in md or "sous la zone d'entrée" in md
    assert len(at.get("vega_lite_chart")) == 0  # plus de graphique généré : ceux de TradingView
    assert md.count("Ouvrir le graphique sur TradingView") == 6
    assert "https://www.tradingview.com/x/467cpQMQ/" in md
    assert len(at.get("image")) == 6
    at.selectbox(key="an_status").set_value("En attente d'entrée").run()
    md = "\n".join(m.value for m in at.markdown)
    assert "<div class='an-tick'>PGNY</div>" in md and "<div class='an-tick'>CRCL</div>" not in md


def test_notion_not_configured_yet(student):
    at = open_analyses(CLASS_CODE, None)
    assert "Les analyses arrivent bientôt" in at.info[0].value
