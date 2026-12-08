"""Stockage des journaux : feuille Google (en ligne) ou mémoire (tests, essais locaux).

Feuille Google, deux onglets (créés automatiquement s'ils n'existent pas) :
- « Acces » : cellule A2 = code de la classe (un seul pour tous les élèves). Créé par le site
  au premier usage ; l'enseignante peut le remplacer par le code de son choix.
- « Journaux » : une ligne par élève = identifiant anonyme, date de mise à jour,
  puis le journal chiffré, découpé en morceaux (une cellule Google accepte 50 000 caractères).
- « Bootcamp » : une ligne par élève = identifiant anonyme, date, vidéos vues (identifiants
  des lignes Notion, séparés par des virgules).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

import secrets

from .journal import JournalCipher, Trade

JOURNAL_TAB = "Journaux"
JOURNAL_HEADER = ["identifiant", "mis_a_jour", "donnees"]
CHUNK = 45_000


BOOTCAMP_TAB = "Bootcamp"
BOOTCAMP_HEADER = ["identifiant", "mis_a_jour", "videos_vues"]

ACCESS_TAB = "Acces"
ACCESS_HEADER = ["code_de_la_classe"]
# Sans 0/O ni 1/I/L : un code recopié à la main reste sans ambiguïté.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MIN_PERSONAL_CODE = 8  # caractères (hors tirets et espaces) pour un code personnel choisi


def new_code(prefix: str = "ORA") -> str:
    """Code aléatoire, ex. ORA-7K3P-Q9XD (31^8 ≈ 850 milliards de possibilités)."""
    part = lambda: "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))  # noqa: E731
    return f"{prefix}-{part()}-{part()}"


def normalize_code(text: str) -> str:
    """Code comparé sans tirets, espaces ni majuscules : « ora 7k3p-q9xd » = « ORA-7K3P-Q9XD »."""
    return "".join(c for c in (text or "").upper() if c.isalnum())


def split_token(token: str) -> list[str]:
    return [token[i : i + CHUNK] for i in range(0, len(token), CHUNK)] or [""]


class JournalStore(Protocol):
    def class_code(self) -> str: ...  # code de la classe, tel qu'écrit dans la feuille
    def has_journal(self, owner: str) -> bool: ...
    def load(self, owner: str) -> list[Trade]: ...
    def save(self, owner: str, trades: list[Trade]) -> None: ...
    def has_progress(self, owner: str) -> bool: ...  # vidéos du Bootcamp déjà cochées
    def load_watched(self, owner: str) -> set[str]: ...
    def save_watched(self, owner: str, watched: set[str]) -> None: ...


def _join(watched: set[str]) -> str:
    return ",".join(sorted(watched))


def _split(text: str) -> set[str]:
    return {part for part in (text or "").split(",") if part}


class MemoryStore:
    """Même comportement que la feuille Google (chiffrement compris), en mémoire."""

    def __init__(self, cipher: JournalCipher, class_code: str = ""):
        self.cipher = cipher
        self.code = class_code
        self.rows: dict[str, list[str]] = {}  # identifiant -> morceaux chiffrés
        self.watched: dict[str, str] = {}  # identifiant -> vidéos vues

    def class_code(self) -> str:
        if not self.code:
            self.code = new_code("CLASSE")
        return self.code

    def has_journal(self, owner: str) -> bool:
        return self.cipher.owner_id(owner) in self.rows

    def load(self, owner: str) -> list[Trade]:
        return self.cipher.decrypt("".join(self.rows.get(self.cipher.owner_id(owner), [])))

    def save(self, owner: str, trades: list[Trade]) -> None:
        self.rows[self.cipher.owner_id(owner)] = split_token(self.cipher.encrypt(trades))

    def has_progress(self, owner: str) -> bool:
        return self.cipher.owner_id(owner) in self.watched

    def load_watched(self, owner: str) -> set[str]:
        return _split(self.watched.get(self.cipher.owner_id(owner), ""))

    def save_watched(self, owner: str, watched: set[str]) -> None:
        self.watched[self.cipher.owner_id(owner)] = _join(watched)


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

    def class_code(self) -> str:
        ws = self._tab(ACCESS_TAB, ACCESS_HEADER)
        values = ws.col_values(1)
        code = values[1].strip() if len(values) > 1 else ""
        if not code:
            code = new_code("CLASSE")
            ws.update(range_name="A2", values=[[code]])
        return code

    def has_journal(self, owner: str) -> bool:
        return self._row_of(self._journal_sheet(), self.cipher.owner_id(owner)) is not None

    def _row_of(self, ws, owner: str) -> int | None:
        for index, value in enumerate(ws.col_values(1), start=1):
            if value == owner:
                return index
        return None

    def load(self, owner: str) -> list[Trade]:
        ws = self._journal_sheet()
        row = self._row_of(ws, self.cipher.owner_id(owner))
        if row is None:
            return []
        return self.cipher.decrypt("".join(ws.row_values(row)[2:]))

    def save(self, owner: str, trades: list[Trade]) -> None:
        import gspread.utils

        ws = self._journal_sheet()
        owner = self.cipher.owner_id(owner)  # empreinte anonyme du code personnel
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

    def has_progress(self, owner: str) -> bool:
        ws = self._tab(BOOTCAMP_TAB, BOOTCAMP_HEADER)
        return self._row_of(ws, self.cipher.owner_id(owner)) is not None

    def load_watched(self, owner: str) -> set[str]:
        ws = self._tab(BOOTCAMP_TAB, BOOTCAMP_HEADER)
        row = self._row_of(ws, self.cipher.owner_id(owner))
        if row is None:
            return set()
        values = ws.row_values(row)
        return _split(values[2] if len(values) > 2 else "")

    def save_watched(self, owner: str, watched: set[str]) -> None:
        ws = self._tab(BOOTCAMP_TAB, BOOTCAMP_HEADER)
        owner = self.cipher.owner_id(owner)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        values = [owner, stamp, _join(watched)]
        row = self._row_of(ws, owner)
        if row is None:
            ws.append_row(values, value_input_option="RAW")
        else:
            ws.update(range_name=f"A{row}:C{row}", values=[values], value_input_option="RAW")
