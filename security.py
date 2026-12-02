"""Protection contre les essais de codes en rafale (code de la classe, code de secours).

Les compteurs sont partagés par toutes les visites du serveur (st.cache_resource) :
ouvrir un nouvel onglet ou une nouvelle session ne remet pas le compteur à zéro.
- par adresse IP : 8 essais faux en 15 min → 15 min d'attente ;
- pour tout le site : 200 essais faux en 10 min → tout le monde attend (attaque en cours).
"""

from __future__ import annotations

import threading
import time

import streamlit as st

PER_VISITOR_LIMIT = 8
PER_VISITOR_WINDOW = 15 * 60
GLOBAL_LIMIT = 200
GLOBAL_WINDOW = 10 * 60


class Throttle:
    """Compte les échecs récents ; indépendant de Streamlit pour être testé simplement."""

    def __init__(self, now=time.time):
        self._now = now
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}
        self._global: list[float] = []

    def _prune(self, times: list[float], window: float) -> list[float]:
        limit = self._now() - window
        return [t for t in times if t > limit]

    def wait_seconds(self, visitor: str) -> int:
        """Secondes d'attente avant un nouvel essai (0 = essai autorisé)."""
        with self._lock:
            now = self._now()
            mine = self._failures[visitor] = self._prune(self._failures.get(visitor, []), PER_VISITOR_WINDOW)
            self._global = self._prune(self._global, GLOBAL_WINDOW)
            waits = [0.0]
            if len(mine) >= PER_VISITOR_LIMIT:
                waits.append(mine[0] + PER_VISITOR_WINDOW - now)
            if len(self._global) >= GLOBAL_LIMIT:
                waits.append(self._global[0] + GLOBAL_WINDOW - now)
            return int(max(waits)) + (1 if max(waits) > 0 else 0)

    def failure(self, visitor: str) -> None:
        with self._lock:
            now = self._now()
            self._failures.setdefault(visitor, []).append(now)
            self._global.append(now)

    def success(self, visitor: str) -> None:
        with self._lock:
            self._failures.pop(visitor, None)


@st.cache_resource(show_spinner=False)
def _shared_throttle() -> Throttle:
    return Throttle()


def visitor_id() -> str:
    """Adresse IP du visiteur si Streamlit la fournit, sinon l'identifiant de la session."""
    try:
        ip = st.context.ip_address
    except Exception:
        ip = None
    if isinstance(ip, str) and ip:
        return f"ip:{ip}"
    session = st.session_state.setdefault("_visitor", f"session:{id(st.session_state)}:{time.time()}")
    return session


def wait_seconds() -> int:
    return _shared_throttle().wait_seconds(visitor_id())


def record_failure() -> None:
    _shared_throttle().failure(visitor_id())


def record_success() -> None:
    _shared_throttle().success(visitor_id())


def wait_message(seconds: int) -> str:
    minutes = max(1, round(seconds / 60))
    return f"Trop d'essais incorrects : réessaie dans {minutes} minute{'s' if minutes > 1 else ''}."
