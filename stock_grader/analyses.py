"""« Les analyses de Lani » : lecture de la base Notion « Analyses » et calcul des niveaux.

La base Notion reste l'outil d'écriture de Lani ; le site la lit (API Notion, clé
d'intégration dans les Secrets Streamlit) et ajoute le cours actuel, la note ORA SCORE
du jour et la distance de chaque niveau au cours.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

# Ordre d'affichage et couleur (texte) des statuts de la base Notion.
STATUSES = {
    "En attente d'entrée": "neutral",
    "Position ouverte": "open",
    "TP1 atteint": "good",
    "TP2 atteint": "good",
    "TP3 atteint": "good",
    "Stop touché": "bad",
    "Invalidée": "muted",
}


@dataclass(frozen=True)
class Analysis:
    ticker: str
    company: str = ""
    status: str | None = None
    sector: str | None = None
    horizon: str | None = None
    grade: str | None = None  # note donnée par Lani au moment de l'analyse
    published: date | None = None
    entry_a: float | None = None  # « Entrée min » / « Entrée max » (ordre quelconque)
    entry_b: float | None = None
    tp1: float | None = None
    tp2: float | None = None
    tp3: float | None = None
    stop: float | None = None
    charts: tuple[str, ...] = ()  # liens TradingView (ou images)
    page_id: str = ""
    url: str = ""
    body: str = ""  # raisonnement (contenu de la page Notion, en Markdown)

    @property
    def entry_zone(self) -> tuple[float, float] | None:
        values = [v for v in (self.entry_a, self.entry_b) if v is not None]
        if not values:
            return None
        return min(values), max(values)

    @property
    def targets(self) -> list[tuple[str, float]]:
        return [(name, v) for name, v in (("TP1", self.tp1), ("TP2", self.tp2), ("TP3", self.tp3)) if v is not None]

    @property
    def status_kind(self) -> str:
        return STATUSES.get(self.status or "", "neutral")


# Groupes de statuts pour les filtres, et nom CSS de chaque statut (couleurs comme dans Notion).
STATUS_GROUPS = {
    "En attente": ("En attente d'entrée",),
    "Position ouverte": ("Position ouverte",),
    "TP atteint": ("TP1 atteint", "TP2 atteint", "TP3 atteint"),
    "Stop / invalidée": ("Stop touché", "Invalidée"),
}
STATUS_SLUGS = {
    "En attente d'entrée": "wait",
    "Position ouverte": "open",
    "TP1 atteint": "tp1",
    "TP2 atteint": "tp2",
    "TP3 atteint": "tp3",
    "Stop touché": "stop",
    "Invalidée": "void",
}
NEW_DAYS = 7


def status_slug(status: str | None) -> str:
    return STATUS_SLUGS.get(status or "", "wait")


def in_group(analysis: Analysis, group: str | None) -> bool:
    return not group or group == "Tous" or (analysis.status or "") in STATUS_GROUPS.get(group, ())


def reached_targets(analysis: Analysis) -> set[str]:
    """Objectifs atteints d'après le statut : « TP2 atteint » → {TP1, TP2}."""
    status = analysis.status or ""
    if status.startswith("TP") and status[2:3].isdigit():
        return {f"TP{i}" for i in range(1, int(status[2]) + 1)}
    return set()


def is_new(analysis: Analysis, today: date) -> bool:
    return analysis.published is not None and 0 <= (today - analysis.published).days < NEW_DAYS


def progress(analysis: Analysis, price: float | None) -> tuple[float, list[tuple[str, float]]] | None:
    """Chemin parcouru par le cours, de l'entrée (haut de zone) au dernier objectif.

    Renvoie (part parcourue entre 0 et 1, [(objectif, position entre 0 et 1)]), ou None si
    la zone d'entrée ou les objectifs manquent.
    """
    zone, targets = analysis.entry_zone, analysis.targets
    if zone is None or not targets:
        return None
    start, end = zone[1], max(v for _, v in targets)
    if end <= start:
        return None
    span = end - start
    done = 0.0 if price is None else min(max((price - start) / span, 0.0), 1.0)
    return done, [(name, min(max((v - start) / span, 0.0), 1.0)) for name, v in targets]


def sort_recent_first(analyses: list[Analysis]) -> list[Analysis]:
    return sorted(analyses, key=lambda a: a.published or date.min, reverse=True)


def distance(price: float | None, level: float | None) -> float | None:
    """Écart relatif du niveau par rapport au cours (ex. +0,12 = 12 % au-dessus)."""
    if price is None or level is None or price <= 0:
        return None
    return level / price - 1


def zone_position(price: float | None, zone: tuple[float, float] | None) -> str | None:
    """Où se trouve le cours par rapport à la zone d'entrée."""
    if price is None or zone is None:
        return None
    low, high = zone
    if price < low:
        return "sous la zone d'entrée"
    if price > high:
        return "au-dessus de la zone d'entrée"
    return "dans la zone d'entrée"


def tradingview_image(link: str) -> str | None:
    """Lien d'instantané TradingView (tradingview.com/x/ID/) → image PNG ; autre image : inchangée."""
    match = re.search(r"tradingview\.com/x/([A-Za-z0-9]+)", link or "")
    if match:
        snapshot = match.group(1)
        return f"https://s3.tradingview.com/snapshots/{snapshot[0].lower()}/{snapshot}.png"
    if re.search(r"\.(png|jpe?g|gif|webp)(\?|$)", link or "", re.IGNORECASE):
        return link
    return None


# --- Conversion des réponses de l'API Notion -----------------------------------------

def _plain(rich: list[dict] | None) -> str:
    return "".join(part.get("plain_text", "") for part in rich or [])


def _value(prop: dict | None) -> Any:
    """Valeur simple d'une propriété Notion (texte, nombre, sélection, date, fichiers…)."""
    if not prop:
        return None
    kind = prop.get("type")
    data = prop.get(kind)
    if kind in ("title", "rich_text"):
        return _plain(data).strip() or None
    if kind == "number":
        return data
    if kind in ("select", "status"):
        return data.get("name") if data else None
    if kind == "date":
        return date.fromisoformat(data["start"][:10]) if data and data.get("start") else None
    if kind == "files":
        links = []
        for item in data or []:
            source = item.get("external") or item.get("file") or {}
            if source.get("url"):
                links.append(source["url"])
        return tuple(links)
    if kind == "url":
        return data
    if kind == "formula" and data:
        return data.get(data.get("type"))
    return None


def _find(props: dict[str, dict], *names: str, startswith: str | None = None) -> dict | None:
    for name in names:
        if name in props:
            return props[name]
    if startswith:
        for name, prop in props.items():
            if name.startswith(startswith):
                return prop
    return None


def analysis_from_page(page: dict, body: str = "") -> Analysis:
    props = page.get("properties", {})

    def number(*names: str) -> float | None:
        value = _value(_find(props, *names))
        return float(value) if isinstance(value, (int, float)) else None

    return Analysis(
        ticker=(_value(_find(props, "Ticker")) or "").upper(),
        company=_value(_find(props, "Entreprise")) or "",
        status=_value(_find(props, "Statut")),
        sector=_value(_find(props, "Secteur")),
        horizon=_value(_find(props, "Horizon")),
        grade=_value(_find(props, "Note (A–F)", "Note (A-F)", startswith="Note")),
        published=_value(_find(props, "Date de publication")),
        entry_a=number("Entrée min"),
        entry_b=number("Entrée max"),
        tp1=number("TP1"),
        tp2=number("TP2"),
        tp3=number("TP3"),
        stop=number("Stop / Invalidation"),
        charts=_value(_find(props, "Graphique")) or (),
        page_id=page.get("id", ""),
        url=page.get("url", ""),
        body=body,
    )


def blocks_to_markdown(blocks: list[dict]) -> str:
    """Contenu d'une page Notion → Markdown simple (titres, paragraphes, listes, citations, images)."""
    lines: list[str] = []
    number = 0
    for block in blocks:
        kind = block.get("type")
        data = block.get(kind, {}) or {}
        text = _plain(data.get("rich_text"))
        number = number + 1 if kind == "numbered_list_item" else 0
        if kind == "paragraph":
            lines.append(text)
        elif kind in ("heading_1", "heading_2", "heading_3"):
            lines.append(f"{'#' * (int(kind[-1]) + 2)} {text}")  # niveaux 3 à 5 sous le titre de carte
        elif kind == "bulleted_list_item":
            lines.append(f"- {text}")
        elif kind == "numbered_list_item":
            lines.append(f"{number}. {text}")
        elif kind in ("quote", "callout"):
            lines.append(f"> {text}")
        elif kind == "to_do":
            lines.append(f"- {'☑' if data.get('checked') else '☐'} {text}")
        elif kind == "divider":
            lines.append("---")
        elif kind == "image":
            source = data.get("external") or data.get("file") or {}
            if source.get("url"):
                lines.append(f"![]({source['url']})")
        elif kind == "bookmark" and data.get("url"):
            lines.append(data["url"])
        elif text:
            lines.append(text)
    return "\n\n".join(line for line in lines if line is not None).strip()


@dataclass
class NotionClient:
    """Lecture seule de la base « Analyses » (clé d'intégration Notion)."""

    token: str
    database_id: str
    post: Callable[..., Any] | None = field(default=None, repr=False)
    get: Callable[..., Any] | None = field(default=None, repr=False)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Notion-Version": NOTION_VERSION}

    def _post(self, url: str, payload: dict) -> dict:
        import requests

        response = (self.post or requests.post)(url, json=payload, headers=self._headers(), timeout=20)
        response.raise_for_status()
        return response.json()

    def _get(self, url: str) -> dict:
        import requests

        response = (self.get or requests.get)(url, headers=self._headers(), timeout=20)
        response.raise_for_status()
        return response.json()

    def pages(self) -> list[dict]:
        results, cursor = [], None
        while True:
            payload: dict[str, Any] = {
                "page_size": 100,
                "sorts": [{"property": "Date de publication", "direction": "descending"}],
            }
            if cursor:
                payload["start_cursor"] = cursor
            data = self._post(f"{NOTION_API}/databases/{self.database_id}/query", payload)
            results += data.get("results", [])
            if not data.get("has_more"):
                return results
            cursor = data.get("next_cursor")

    def page_markdown(self, page_id: str) -> str:
        blocks, cursor = [], None
        while True:
            url = f"{NOTION_API}/blocks/{page_id}/children?page_size=100"
            data = self._get(url + (f"&start_cursor={cursor}" if cursor else ""))
            blocks += data.get("results", [])
            if not data.get("has_more"):
                return blocks_to_markdown(blocks)
            cursor = data.get("next_cursor")

    def analyses(self) -> list[Analysis]:
        return [analysis_from_page(p, self.page_markdown(p["id"])) for p in self.pages() if not p.get("archived")]


def database_id_from_link(link: str) -> str:
    """Accepte le lien Notion complet ou l'identifiant seul."""
    match = re.search(r"([0-9a-f]{32})", (link or "").replace("-", ""))
    return match.group(1) if match else (link or "").strip()
