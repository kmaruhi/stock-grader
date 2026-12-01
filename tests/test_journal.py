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
from stock_grader.journal_store import MemoryStore, email_allowed, parse_allowed, split_token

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


def test_allow_list_accepts_addresses_and_whole_domains():
    allowed = parse_allowed(["E-mail", "Ana@Lycee.fr", "", "@ecole.fr"])
    assert allowed == {"ana@lycee.fr", "@ecole.fr"}
    assert email_allowed("ANA@lycee.fr", allowed)
    assert email_allowed("tom@ecole.fr", allowed)
    assert not email_allowed("tom@gmail.com", allowed)


def test_memory_store_keeps_each_student_separate():
    store = MemoryStore(JournalCipher(KEY), {"a@x.fr", "b@x.fr"})
    store.save("a@x.fr", [trade(BUY, 1, 10)])
    assert store.load("a@x.fr")[0].quantity == 1
    assert store.load("b@x.fr") == []
    assert all("a@x.fr" not in owner for owner in store.rows)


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


def sheet_store(allowed_rows):
    from stock_grader.journal_store import ALLOWED_TAB, JOURNAL_TAB, SheetStore

    store = SheetStore.__new__(SheetStore)  # sans connexion Google
    store.cipher = JournalCipher(KEY)
    store.book = FakeBook({ALLOWED_TAB: FakeWorksheet(allowed_rows), JOURNAL_TAB: FakeWorksheet()})
    return store


def test_sheet_store_saves_updates_and_shrinks_rows():
    store = sheet_store([["email"], ["ana@lycee.fr"], ["@ecole.fr"]])
    assert store.allowed() == {"ana@lycee.fr", "@ecole.fr"}
    many = [trade(BUY, 1, 10 + i, reason_day) for i, reason_day in enumerate([1] * 400)]
    import secrets

    many = [replace(t, reason=secrets.token_hex(150)) for t in many]  # texte peu compressible
    store.save("ana@lycee.fr", many)
    sheet = store.book.worksheet("Journaux")
    assert sheet.rows[0] == ["identifiant", "mis_a_jour", "donnees"]
    assert len(sheet.rows[1]) > 3  # long journal découpé sur plusieurs cellules
    assert store.load("ana@lycee.fr") == many
    store.save("ana@lycee.fr", many[:1])  # journal raccourci : anciens morceaux effacés
    assert len(sheet.rows) == 2 and sheet.rows[1][3:] == [""] * (len(sheet.rows[1]) - 3)
    assert store.load("ana@lycee.fr") == many[:1]
    store.save("tom@ecole.fr", [])
    assert len(sheet.rows) == 3 and store.load("tom@ecole.fr") == []


def test_service_account_json_survives_the_secrets_file_format():
    import json
    import tomllib

    account = {"type": "service_account", "private_key": "-----BEGIN KEY-----\nabc\n-----END KEY-----\n"}
    secrets_text = "[journal]\nservice_account_json = '''\n" + json.dumps(account, indent=2) + "\n'''\n"
    parsed = json.loads(tomllib.loads(secrets_text)["journal"]["service_account_json"])
    assert parsed["private_key"].count("\n") == 3


def test_blank_sheet_gets_its_two_tabs_created_automatically():
    from stock_grader.journal_store import SheetStore

    store = SheetStore.__new__(SheetStore)
    store.cipher = JournalCipher(KEY)
    store.book = FakeBook({"Sheet1": FakeWorksheet()})  # feuille vide, telle que créée par l'enseignante
    assert store.allowed() == set()  # personne n'est autorisé tant que la liste est vide
    assert store.book.tabs["Eleves_autorises"].rows == [["email"]]
    store.save("ana@lycee.fr", [trade(BUY, 1, 10)])
    assert store.book.tabs["Journaux"].rows[0] == ["identifiant", "mis_a_jour", "donnees"]
    assert store.load("ana@lycee.fr")[0].quantity == 1

