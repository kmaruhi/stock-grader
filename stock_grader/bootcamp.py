"""Bootcamp : vidéos du programme LVLUP INVEST, lues dans la base Notion « Bootcamp » de Lani.

Une ligne Notion = une vidéo : Titre, Module (« Module 1 · Les fondations »…), Ordre,
Lien YouTube (vidéo « Non répertoriée ») et Description. Sans lien : « Bientôt disponible ».
La base est retrouvée par son nom (« Bootcamp ») parmi les pages partagées avec
l'intégration Notion du site, ou par son lien dans les Secrets ([notion] bootcamp).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .analyses import NOTION_API, NotionClient, _find, _value

DATABASE_TITLE = "Bootcamp"
OTHER_MODULE = "Autres vidéos"


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    module: str
    order: float
    youtube: str | None
    description: str = ""

    @property
    def available(self) -> bool:
        return youtube_id(self.youtube) is not None


def youtube_id(link: str | None) -> str | None:
    """Identifiant d'une vidéo YouTube (watch?v=, youtu.be/, embed/, shorts/, live/), sinon None."""
    match = re.search(
        r"(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/|v/)|youtu\.be/)([\w-]{11})",
        link or "",
    )
    return match.group(1) if match else None


def watch_link(link: str | None) -> str | None:
    """Lien YouTube standard (lu par le lecteur vidéo du site), ou None si le lien n'est pas valide."""
    video = youtube_id(link)
    return f"https://www.youtube.com/watch?v={video}" if video else None


def module_number(name: str) -> int:
    match = re.search(r"(\d+)", name or "")
    return int(match.group(1)) if match else 999


def video_from_page(page: dict) -> Video:
    props = page.get("properties", {})
    order = _value(_find(props, "Ordre"))
    return Video(
        id=(page.get("id") or "").replace("-", ""),
        title=_value(_find(props, "Titre", "Name", "Nom")) or "Vidéo",
        module=_value(_find(props, "Module")) or OTHER_MODULE,
        order=float(order) if isinstance(order, (int, float)) else 999.0,
        youtube=_value(_find(props, "Lien YouTube", "YouTube", "Lien")),
        description=_value(_find(props, "Description")) or "",
    )


def sort_videos(videos: list[Video]) -> list[Video]:
    return sorted(videos, key=lambda v: (module_number(v.module), v.order, v.title))


def by_module(videos: list[Video]) -> list[tuple[str, list[Video]]]:
    """Modules dans l'ordre de leur numéro, vidéos dans l'ordre de la colonne « Ordre »."""
    groups: dict[str, list[Video]] = {}
    for video in sort_videos(videos):
        groups.setdefault(video.module, []).append(video)
    return list(groups.items())


def next_video(videos: list[Video], watched: set[str]) -> Video | None:
    """Prochaine vidéo disponible pas encore vue (pour le bouton « Continuer »)."""
    return next((v for v in sort_videos(videos) if v.available and v.id not in watched), None)


def certificate_ready(videos: list[Video], watched: set[str]) -> bool:
    """Certificat débloqué quand toutes les vidéos du Bootcamp sont cochées « Vue »."""
    return bool(videos) and all(v.id in watched for v in videos)


def module_title(name: str) -> tuple[str, str]:
    """« Module 2 · Évaluer… » → (« Module 2 », « Évaluer… »)."""
    head, sep, tail = (name or "").partition("·")
    return (head.strip(), tail.strip()) if sep else ("", (name or "").strip())


class BootcampClient(NotionClient):
    """Lecture seule de la base « Bootcamp » (même intégration Notion que les analyses)."""

    def find_database(self) -> str | None:
        if self.database_id:
            return self.database_id
        payload = {"query": DATABASE_TITLE, "filter": {"property": "object", "value": "database"}, "page_size": 20}
        for result in self._post(f"{NOTION_API}/search", payload).get("results", []):
            title = "".join(part.get("plain_text", "") for part in result.get("title") or []).strip()
            if title.lower() == DATABASE_TITLE.lower() and not result.get("archived"):
                return result["id"].replace("-", "")
        return None

    def videos(self) -> list[Video] | None:
        """Vidéos de la base, ou None si la base n'est pas (encore) partagée avec l'intégration."""
        database = self.find_database()
        if not database:
            return None
        results: list[dict[str, Any]] = []
        cursor = None
        while True:
            payload: dict[str, Any] = {"page_size": 100}
            if cursor:
                payload["start_cursor"] = cursor
            data = self._post(f"{NOTION_API}/databases/{database}/query", payload)
            results += data.get("results", [])
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return sort_videos([video_from_page(p) for p in results if not p.get("archived")])
