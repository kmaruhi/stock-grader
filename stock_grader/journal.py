"""Journal d'investissement des élèves : opérations, positions et chiffrement.

Chaque élève a UNE ligne dans la feuille Google « Journaux » :
- identifiant = empreinte (HMAC-SHA256) de son adresse e-mail : l'adresse n'apparaît pas ;
- données = tout son journal, compressé puis chiffré (Fernet / AES) : illisible dans la feuille.
La clé de chiffrement ne se trouve que dans les « Secrets » Streamlit.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
import zlib
from dataclasses import asdict, dataclass, field
from datetime import date

from cryptography.fernet import Fernet, InvalidToken

BUY = "Achat"
SELL = "Vente"


@dataclass(frozen=True)
class Trade:
    """Une opération saisie par l'élève (prix et frais dans la devise de cotation)."""

    date: date
    ticker: str
    name: str
    side: str  # BUY ou SELL
    quantity: float
    price: float
    fees: float = 0.0
    currency: str = "USD"
    reason: str = ""
    grade: str | None = None  # note ORA SCORE le jour de la saisie
    chart: str = ""  # lien facultatif vers le graphique de l'élève (TradingView ou image)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def to_dict(self) -> dict:
        data = asdict(self)
        data["date"] = self.date.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Trade:
        return cls(
            date=date.fromisoformat(data["date"]),
            ticker=str(data["ticker"]).upper(),
            name=str(data.get("name") or data["ticker"]),
            side=SELL if data.get("side") == SELL else BUY,
            quantity=float(data["quantity"]),
            price=float(data["price"]),
            fees=float(data.get("fees") or 0.0),
            currency=str(data.get("currency") or "USD"),
            reason=str(data.get("reason") or ""),
            grade=data.get("grade") or None,
            chart=str(data.get("chart") or ""),
            id=str(data.get("id") or uuid.uuid4().hex[:12]),
        )


@dataclass
class Position:
    """Ligne détenue, méthode du prix moyen pondéré (frais inclus)."""

    ticker: str
    name: str
    currency: str
    quantity: float = 0.0
    cost: float = 0.0  # coût total des titres encore détenus
    realized: float = 0.0  # plus ou moins-values réalisées par les ventes
    first_grade: str | None = None  # note au premier achat
    first_date: date | None = None

    @property
    def average_price(self) -> float | None:
        return self.cost / self.quantity if self.quantity > 0 else None

    @property
    def is_open(self) -> bool:
        return self.quantity > 1e-9


class JournalError(ValueError):
    """Opération impossible (ex. vendre plus que ce que l'on détient)."""


def sort_trades(trades: list[Trade]) -> list[Trade]:
    return sorted(trades, key=lambda t: (t.date, 0 if t.side == BUY else 1))


def positions(trades: list[Trade]) -> dict[str, Position]:
    """Positions par action, dans l'ordre chronologique des opérations."""
    result: dict[str, Position] = {}
    for t in sort_trades(trades):
        pos = result.setdefault(t.ticker, Position(t.ticker, t.name, t.currency))
        if t.side == BUY:
            pos.quantity += t.quantity
            pos.cost += t.quantity * t.price + t.fees
            if pos.first_date is None:
                pos.first_date, pos.first_grade = t.date, t.grade
        else:
            if t.quantity > pos.quantity + 1e-9:
                raise JournalError(
                    f"Vente de {format_quantity(t.quantity)} {t.ticker} le {t.date:%d/%m/%Y} : "
                    f"seulement {format_quantity(pos.quantity)} détenue(s) à cette date."
                )
            average = pos.cost / pos.quantity
            pos.realized += t.quantity * t.price - t.fees - average * t.quantity
            pos.cost -= average * t.quantity
            pos.quantity -= t.quantity
            if not pos.is_open:
                pos.quantity, pos.cost = 0.0, 0.0
    return result


MAX_TRADES = 2000  # opérations par journal (largement assez pour un élève)
MAX_REASON = 1500  # caractères pour « Pourquoi cette opération ? »


def check_journal_size(trades: list[Trade]) -> None:
    """Limites de taille : empêchent de remplir la feuille Google à l'excès."""
    if len(trades) > MAX_TRADES:
        raise JournalError(f"Ton journal a atteint la limite de {MAX_TRADES} opérations.")
    if any(len(t.reason) > MAX_REASON for t in trades):
        raise JournalError(f"Le texte « Pourquoi » est limité à {MAX_REASON} caractères.")


def check_trade(trades: list[Trade], new: Trade) -> None:
    """Lève JournalError si l'opération est invalide ou rend le journal incohérent."""
    check_journal_size([*trades, new])
    if new.quantity <= 0:
        raise JournalError("La quantité doit être supérieure à 0.")
    if new.price <= 0:
        raise JournalError("Le prix unitaire doit être supérieur à 0.")
    if new.fees < 0:
        raise JournalError("Les frais ne peuvent pas être négatifs.")
    positions([*trades, new])


def clean_chart_link(text: str | None) -> str:
    """Lien de graphique facultatif : vide, ou une adresse web complète (https://…)."""
    link = (text or "").strip()
    if not link:
        return ""
    if " " in link or not link.lower().startswith(("https://", "http://")) or len(link) > 500:
        raise JournalError(
            "Le lien du graphique doit être une adresse web complète, par exemple "
            "https://www.tradingview.com/x/AbC123/ (TradingView : icône appareil photo → « Copier le lien »)."
        )
    return link


def format_quantity(value: float) -> str:
    text = f"{value:,.4f}".rstrip("0").rstrip(".")
    return text.replace(",", " ").replace(".", ",")


def format_money(value: float | None, currency: str | None = None, signed: bool = False) -> str:
    """Ex. 1 234,56 $ ; « — » si indisponible."""
    if value is None:
        return "—"
    symbols = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CAD": "$ CA", "CHF": "CHF"}
    text = f"{abs(value):,.2f}".replace(",", " ").replace(".", ",")
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
    unit = symbols.get(currency or "", currency or "")
    return f"{sign}{text}" + (f" {unit}" if unit else "")


class JournalCipher:
    """Chiffre le journal d'un élève et anonymise son identifiant."""

    def __init__(self, key: str):
        self._fernet = Fernet(key.encode() if isinstance(key, str) else key)
        self._hmac_key = hashlib.sha256(b"ora-score-owner:" + key.encode()).digest()

    @staticmethod
    def new_key() -> str:
        return Fernet.generate_key().decode()

    def owner_id(self, email: str) -> str:
        return hmac.new(self._hmac_key, email.strip().lower().encode(), hashlib.sha256).hexdigest()

    def encrypt(self, trades: list[Trade]) -> str:
        payload = json.dumps([t.to_dict() for t in trades], ensure_ascii=False, separators=(",", ":"))
        return self._fernet.encrypt(zlib.compress(payload.encode("utf-8"), 9)).decode()

    def decrypt(self, token: str) -> list[Trade]:
        if not token:
            return []
        try:
            raw = zlib.decompress(self._fernet.decrypt(token.encode()))
        except (InvalidToken, zlib.error, ValueError) as exc:
            raise JournalError("Journal illisible : la clé de chiffrement a-t-elle changé ?") from exc
        return [Trade.from_dict(d) for d in json.loads(raw.decode("utf-8"))]


def is_valid_key(key: str) -> bool:
    try:
        return len(base64.urlsafe_b64decode(key.encode())) == 32
    except Exception:
        return False
