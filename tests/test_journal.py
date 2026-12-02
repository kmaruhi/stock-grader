"""Journal des élèves : positions, validations, chiffrement et stockage (hors ligne)."""

from dataclasses import replace
from datetime import date

import pytest

from stock_grader.journal import (
    BUY,
    SELL,
    JournalCipher,
    JournalError,
    Trade,
    check_trade,
    format_money,
    is_valid_key,
    positions,
)
from stock_grader.journal_store import MemoryStore, new_code, normalize_code, split_token

KEY = JournalCipher.new_key()


def trade(side, qty, price, day=1, fees=0.0, ticker="AAPL", grade="B"):
    return Trade(date(2026, 1, day), ticker, "Apple Inc.", side, qty, price, fees, "USD", "", grade)


def test_average_price_includes_fees_and_sales_realize_gains():
    book = positions([trade(BUY, 10, 100, 1, fees=10), trade(BUY, 10, 120, 2), trade(SELL, 5, 150, 3, fees=5)])
    pos = book["AAPL"]
    assert pos.quantity == 15
    # Coût moyen (1010 + 1200) / 20 = 110,5 ; vente de 5 à 150 moins 5 € de frais.
    assert pos.average_price == pytest.approx(110.5)
    assert pos.realized == pytest.approx(5 * 150 - 5 - 5 * 110.5)
    assert pos.first_grade == "B" and pos.first_date == date(2026, 1, 1)


def test_selling_everything_closes_the_position():
    pos = positions([trade(BUY, 3, 10), trade(SELL, 3, 12, 2)])["AAPL"]
    assert not pos.is_open and pos.cost == 0 and pos.realized == pytest.approx(6)


def test_cannot_sell_more_than_held_even_if_bought_later():
    with pytest.raises(JournalError, match="seulement 0 détenue"):
        positions([trade(SELL, 1, 10, 1), trade(BUY, 5, 10, 2)])
    with pytest.raises(JournalError, match="quantité"):
        check_trade([], trade(BUY, 0, 10))
    with pytest.raises(JournalError, match="prix"):
        check_trade([], trade(BUY, 1, 0))


def test_money_format_is_french():
    assert format_money(1234.5, "USD") == "1 234,50 $"
    assert format_money(-12, "EUR") == "-12,00 €"
    assert format_money(3, "EUR", signed=True) == "+3,00 €"
    assert format_money(None) == "—"


def test_encryption_roundtrip_and_anonymous_owner():
    cipher = JournalCipher(KEY)
    trades = [trade(BUY, 2, 100), trade(SELL, 1, 120, 2)]
    token = cipher.encrypt(trades)
    assert "AAPL" not in token and "Apple" not in token  # illisible dans la feuille
    assert cipher.decrypt(token) == trades
    owner = cipher.owner_id(" Eleve@Lycee.fr ")
    assert owner == cipher.owner_id("eleve@lycee.fr") and "eleve" not in owner
    assert JournalCipher(JournalCipher.new_key()).owner_id("eleve@lycee.fr") != owner
    with pytest.raises(JournalError, match="clé de chiffrement"):
        JournalCipher(JournalCipher.new_key()).decrypt(token)
    assert is_valid_key(KEY) and not is_valid_key("pas-une-cle")


def test_codes_are_readable_and_compared_loosely():
    code = new_code()
    assert code.startswith("ORA-") and len(code) == 13
    assert not set(code[4:].replace("-", "")) & set("01OIL")  # pas de caractères ambigus
    assert normalize_code(" ora 7k3p-q9xd ") == normalize_code("ORA-7K3P-Q9XD") == "ORA7K3PQ9XD"
    assert new_code() != new_code()


def test_memory_store_keeps_each_student_separate():
    store = MemoryStore(JournalCipher(KEY), "CLASSE-TEST")
    store.save("ORAAAAABBBB", [trade(BUY, 1, 10)])
    assert store.has_journal("ORAAAAABBBB") and not store.has_journal("ORACCCCDDDD")
    assert store.load("ORAAAAABBBB")[0].quantity == 1
    assert store.load("ORACCCCDDDD") == []
    assert all("ORAAAAABBBB" not in owner for owner in store.rows)  # identifiant anonymisé


def test_long_journals_are_split_across_cells():
    chunks = split_token("x" * 100_000)
    assert [len(c) for c in chunks] == [45_000, 45_000, 10_000]
    assert split_token("") == [""]


class FakeWorksheet:
    """Imitation minimale d'un onglet gspread (lignes de cellules texte)."""

    def __init__(self, rows=None):
        self.rows = [list(r) for r in (rows or [])]

    def row_values(self, n):
        return list(self.rows[n - 1]) if n <= len(self.rows) else []

    def col_values(self, n):
        return [r[n - 1] if len(r) >= n else "" for r in self.rows]

    def append_row(self, values, value_input_option=None):
        self.rows.append(list(values))

    def update(self, range_name, values, value_input_option=None):
        import gspread.utils

        start = range_name.split(":")[0]
        row, col = gspread.utils.a1_to_rowcol(start)
        while len(self.rows) < row:
            self.rows.append([])
        line = self.rows[row - 1]
        for i, v in enumerate(values[0]):
            while len(line) < col + i:
                line.append("")
            line[col - 1 + i] = v


class FakeBook:
    def __init__(self, tabs):
        self.tabs = tabs

    def worksheet(self, name):
        import gspread

        if name not in self.tabs:
            raise gspread.WorksheetNotFound(name)
        return self.tabs[name]

    def add_worksheet(self, title, rows, cols):
        self.tabs[title] = FakeWorksheet()
        return self.tabs[title]


def sheet_store(tabs):
    from stock_grader.journal_store import SheetStore

    store = SheetStore.__new__(SheetStore)  # sans connexion Google
    store.cipher = JournalCipher(KEY)
    store.book = FakeBook(tabs)
    return store


def test_sheet_store_saves_updates_and_shrinks_rows():
    store = sheet_store({"Acces": FakeWorksheet([["code_de_la_classe"], ["LVLUP2026"]])})
    assert store.class_code() == "LVLUP2026"  # code choisi par l'enseignante, conservé
    import secrets

    many = [replace(trade(BUY, 1, 10 + i), reason=secrets.token_hex(150)) for i in range(400)]  # peu compressible
    store.save("ORAAAAABBBB", many)
    sheet = store.book.worksheet("Journaux")
    assert sheet.rows[0] == ["identifiant", "mis_a_jour", "donnees"]
    assert len(sheet.rows[1]) > 3  # long journal découpé sur plusieurs cellules
    assert store.has_journal("ORAAAAABBBB") and store.load("ORAAAAABBBB") == many
    store.save("ORAAAAABBBB", many[:1])  # journal raccourci : anciens morceaux effacés
    assert len(sheet.rows) == 2 and sheet.rows[1][3:] == [""] * (len(sheet.rows[1]) - 3)
    assert store.load("ORAAAAABBBB") == many[:1]
    store.save("ORACCCCDDDD", [])
    assert len(sheet.rows) == 3 and store.load("ORACCCCDDDD") == []


def test_service_account_json_survives_the_secrets_file_format():
    import json
    import tomllib

    account = {"type": "service_account", "private_key": "-----BEGIN KEY-----\nabc\n-----END KEY-----\n"}
    secrets_text = "[journal]\nservice_account_json = '''\n" + json.dumps(account, indent=2) + "\n'''\n"
    parsed = json.loads(tomllib.loads(secrets_text)["journal"]["service_account_json"])
    assert parsed["private_key"].count("\n") == 3


def test_blank_sheet_gets_its_tabs_and_a_class_code_automatically():
    store = sheet_store({"Sheet1": FakeWorksheet()})  # feuille vide, telle que créée par l'enseignante
    code = store.class_code()
    assert code.startswith("CLASSE-")
    assert store.book.tabs["Acces"].rows == [["code_de_la_classe"], [code]]
    assert store.class_code() == code  # écrit une seule fois, puis relu
    assert not store.has_journal("ORAAAAABBBB")
    store.save("ORAAAAABBBB", [trade(BUY, 1, 10)])
    assert store.book.tabs["Journaux"].rows[0] == ["identifiant", "mis_a_jour", "donnees"]
    assert store.load("ORAAAAABBBB")[0].quantity == 1


def test_chart_link_is_optional_checked_and_kept_encrypted():
    from stock_grader.journal import clean_chart_link

    assert clean_chart_link("  ") == ""
    assert clean_chart_link(" https://www.tradingview.com/x/AbC123/ ") == "https://www.tradingview.com/x/AbC123/"
    for bad in ("tradingview.com/x/AbC", "javascript:alert(1)", "https://a b.fr"):
        with pytest.raises(JournalError, match="adresse web complète"):
            clean_chart_link(bad)
    cipher = JournalCipher(KEY)
    t = replace(trade(BUY, 1, 10), chart="https://www.tradingview.com/x/AbC123/")
    token = cipher.encrypt([t])
    assert "tradingview" not in token and cipher.decrypt(token)[0].chart == t.chart
    old = {k: v for k, v in t.to_dict().items() if k != "chart"}  # journal enregistré avant cette option
    assert Trade.from_dict(old).chart == ""


def test_journal_size_limits_protect_the_sheet():
    from stock_grader.journal import MAX_REASON, MAX_TRADES, check_journal_size

    check_journal_size([trade(BUY, 1, 10)])
    with pytest.raises(JournalError, match="limité"):
        check_journal_size([replace(trade(BUY, 1, 10), reason="x" * (MAX_REASON + 1))])
    with pytest.raises(JournalError, match="limite"):
        check_journal_size([trade(BUY, 1, 10)] * (MAX_TRADES + 1))
    with pytest.raises(JournalError, match="limité"):
        check_trade([], replace(trade(BUY, 1, 10), reason="x" * (MAX_REASON + 1)))


def test_excel_export_neutralises_formulas():
    import io

    import openpyxl

    import journal_page

    t = replace(trade(BUY, 1, 10), reason='=HYPERLINK("http://exemple.fr","clic")')
    sheet = openpyxl.load_workbook(io.BytesIO(journal_page.excel_export([t])))["Opérations"]
    header = [c.value for c in sheet[1]]
    cell = sheet.cell(row=2, column=header.index("Pourquoi") + 1)
    assert cell.value.startswith("'=") and cell.data_type == "s"  # texte, pas une formule
