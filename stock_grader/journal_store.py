"""Stockage des journaux : feuille Google (en ligne) ou mémoire (tests, essais locaux).

Feuille Google, deux onglets :
- « Eleves_autorises » : colonne A = adresses e-mail autorisées (ligne 1 = titre).
  Une ligne « @monlycee.fr » autorise toutes les adresses de ce domaine.
- « Journaux » : une ligne par élève = identifiant anonyme, date de mise à jour,
  puis le journal chiffré, découpé en morceaux (une cellule Google accepte 50 000 caractères).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from .journal import JournalCipher, Trade

ALLOWED_TAB = "Eleves_autorises"
JOURNAL_TAB = "Journaux"
JOURNAL_HEADER = ["identifiant", "mis_a_jour", "donnees"]
CHUNK = 45_000


def email_allowed(email: str, allowed: set[str]) -> bool:
    email = email.strip().lower()
    domain = "@" + email.split("@")[-1] if "@" in email else None
    return email in allowed or (domain is not None and domain in allowed)


def parse_allowed(values: list[str]) -> set[str]:
    """Adresses (ou « @domaine ») de la colonne A, sans le titre ni les lignes vides."""
    return {v.strip().lower() for v in values if "@" in (v or "")}


def split_token(token: str) -> list[str]:
    return [token[i : i + CHUNK] for i in range(0, len(token), CHUNK)] or [""]


class JournalStore(Protocol):
    def allowed(self) -> set[str]: ...
    def load(self, email: str) -> list[Trade]: ...
    def save(self, email: str, trades: list[Trade]) -> None: ...


class MemoryStore:
    """Même comportement que la feuille Google (chiffrement compris), en mémoire."""

    def __init__(self, cipher: JournalCipher, allowed: set[str] | None = None):
        self.cipher = cipher
        self._allowed = {a.lower() for a in (allowed or set())}
        self.rows: dict[str, list[str]] = {}  # identifiant -> morceaux chiffrés

    def allowed(self) -> set[str]:
        return set(self._allowed)

    def load(self, email: str) -> list[Trade]:
        return self.cipher.decrypt("".join(self.rows.get(self.cipher.owner_id(email), [])))

    def save(self, email: str, trades: list[Trade]) -> None:
        self.rows[self.cipher.owner_id(email)] = split_token(self.cipher.encrypt(trades))


class SheetStore:
    """Journaux dans une feuille Google, via un compte de service (« robot »)."""

    def __init__(self, service_account_info: dict[str, Any], sheet_id: str, cipher: JournalCipher):
        import gspread

        self.cipher = cipher
        self.book = gspread.service_account_from_dict(service_account_info).open_by_key(sheet_id)

    def _tab(self, name: str, header: list[str]):
        """Onglet ``name`` ; créé avec sa ligne de titre s'il n'existe pas encore
        (l'enseignante n'a qu'à créer une feuille vide et la partager avec le robot)."""
        import gspread

        try:
            ws = self.book.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = self.book.add_worksheet(title=name, rows=200, cols=max(10, len(header)))
        if not ws.row_values(1):
            ws.update(range_name="A1", values=[header])
        return ws

    def _journal_sheet(self):
        ws = self._tab(JOURNAL_TAB, JOURNAL_HEADER)
        if ws.row_values(1)[:3] != JOURNAL_HEADER:
            ws.update(range_name="A1:C1", values=[JOURNAL_HEADER])
        return ws

    def allowed(self) -> set[str]:
        return parse_allowed(self._tab(ALLOWED_TAB, ["email"]).col_values(1))

    def _row_of(self, ws, owner: str) -> int | None:
        for index, value in enumerate(ws.col_values(1), start=1):
            if value == owner:
                return index
        return None

    def load(self, email: str) -> list[Trade]:
        ws = self._journal_sheet()
        row = self._row_of(ws, self.cipher.owner_id(email))
        if row is None:
            return []
        return self.cipher.decrypt("".join(ws.row_values(row)[2:]))

    def save(self, email: str, trades: list[Trade]) -> None:
        import gspread.utils

        ws = self._journal_sheet()
        owner = self.cipher.owner_id(email)
        chunks = split_token(self.cipher.encrypt(trades))
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        row = self._row_of(ws, owner)
        if row is None:
            ws.append_row([owner, stamp, *chunks], value_input_option="RAW")
            return
        # Efface aussi les anciens morceaux en trop (journal devenu plus court).
        old_width = len(ws.row_values(row))
        values = [owner, stamp, *chunks] + [""] * max(0, old_width - 2 - len(chunks))
        end = gspread.utils.rowcol_to_a1(row, len(values))
        ws.update(range_name=f"A{row}:{end}", values=[values], value_input_option="RAW")
