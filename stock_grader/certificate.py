"""Certificat de fin de Bootcamp (image PNG et PDF) aux couleurs de LVLUP with Lani.

Le nom de l'élève est seulement dessiné sur l'image : il n'est enregistré nulle part.
Polices : Cormorant Garamond et Jost (licence SIL Open Font License, dans assets/fonts/).
"""

from __future__ import annotations

import io
import unicodedata
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SERIF = ASSETS / "fonts" / "CormorantGaramond.ttf"
SANS = ASSETS / "fonts" / "Jost.ttf"
LOGO = ASSETS / "logo_clair.png"

WIDTH, HEIGHT = 2480, 1754  # A4 paysage, 210 dpi
IVORY, PAPER = "#f7f4ef", "#fbf9f5"
FOREST, BRONZE, INK, MUTED = "#2f5d46", "#a8823a", "#3a2e2a", "#7a6d64"

MAX_NAME = 40
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre")


class CertificateError(ValueError):
    """Nom refusé (vide ou trop long) : le message s'affiche tel quel à l'élève."""


def clean_name(name: str) -> str:
    """Nom tel qu'il sera imprimé : espaces superflus et caractères de contrôle retirés."""
    text = "".join(c for c in unicodedata.normalize("NFC", name or "") if unicodedata.category(c)[0] != "C")
    text = " ".join(text.split())
    if not text:
        raise CertificateError("Écris ton prénom et ton nom.")
    if len(text) > MAX_NAME:
        raise CertificateError(f"Ton nom est trop long ({MAX_NAME} caractères maximum).")
    return text


def french_date(day: date) -> str:
    return f"{'1er' if day.day == 1 else day.day} {MONTHS[day.month - 1]} {day.year}"


def _font(path: Path, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(path), size)
    font.set_variation_by_axes([weight])
    return font


def _center(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill: str, tracking: int = 0) -> int:
    """Écrit `text` centré (avec un espacement de `tracking` px entre les lettres) ; renvoie la hauteur."""
    if not tracking:
        draw.text((WIDTH / 2, y), text, font=font, fill=fill, anchor="ma")
        top, bottom = font.getbbox("ÉgÀ")[1], font.getbbox("ÉgÀ")[3]
        return bottom - top
    widths = [draw.textlength(c, font=font) for c in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = (WIDTH - total) / 2
    for char, width in zip(text, widths):
        draw.text((x, y), char, font=font, fill=fill)
        x += width + tracking
    top, bottom = font.getbbox("ÉgÀ")[1], font.getbbox("ÉgÀ")[3]
    return bottom - top


def _fit(draw: ImageDraw.ImageDraw, text: str, path: Path, size: int, weight: int, max_width: int):
    while size > 40:
        font = _font(path, size, weight)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 4
    return _font(path, size, weight)


def render(name: str, day: date, videos: int, modules: int) -> Image.Image:
    """Dessine le certificat (image RVB)."""
    name = clean_name(name)
    image = Image.new("RGB", (WIDTH, HEIGHT), IVORY)
    draw = ImageDraw.Draw(image)

    # Cadre : feuille claire, double filet bronze, coins ornés
    margin = 90
    draw.rectangle((margin, margin, WIDTH - margin, HEIGHT - margin), fill=PAPER)
    draw.rectangle((margin, margin, WIDTH - margin, HEIGHT - margin), outline=BRONZE, width=6)
    inner = margin + 28
    draw.rectangle((inner, inner, WIDTH - inner, HEIGHT - inner), outline=BRONZE, width=2)
    for cx, cy in ((inner, inner), (WIDTH - inner, inner), (inner, HEIGHT - inner), (WIDTH - inner, HEIGHT - inner)):
        draw.regular_polygon((cx, cy, 16), 4, rotation=45, fill=BRONZE)

    # Logo
    logo = Image.open(LOGO).convert("RGBA")
    logo_h = 215
    logo = logo.resize((round(logo.width * logo_h / logo.height), logo_h), Image.LANCZOS)
    image.paste(logo, ((WIDTH - logo.width) // 2, 175), logo)

    y = 175 + logo_h + 40
    y += _center(draw, y, "LVLUP INVEST", _font(SANS, 40, 500), FOREST, tracking=18) + 55
    y += _center(draw, y, "Certificat de réussite", _font(SERIF, 130, 500), INK) + 50

    # Filet bronze avec losange
    mid = WIDTH // 2
    draw.line((mid - 260, y, mid - 30, y), fill=BRONZE, width=3)
    draw.line((mid + 30, y, mid + 260, y), fill=BRONZE, width=3)
    draw.regular_polygon((mid, y, 11), 4, rotation=45, fill=BRONZE)
    y += 50

    y += _center(draw, y, "Ce certificat est décerné à", _font(SANS, 42, 300), MUTED) + 45
    name_font = _fit(draw, name, SERIF, 160, 600, WIDTH - 2 * inner - 260)
    y += _center(draw, y, name, name_font, FOREST) + 30
    draw.line((mid - 520, y + 20, mid + 520, y + 20), fill=BRONZE, width=2)
    y += 70
    y += _center(draw, y, "pour avoir terminé avec succès le Bootcamp LVLUP INVEST", _font(SANS, 46, 400), INK) + 28
    details = f"{videos} vidéo{'s' if videos > 1 else ''} · {modules} module{'s' if modules > 1 else ''}"
    _center(draw, y, details, _font(SANS, 38, 300), MUTED, tracking=2)

    # Pied : date à gauche, signature à droite
    foot = HEIGHT - inner - 215
    small, label = _font(SANS, 38, 400), _font(SANS, 30, 400)
    for cx, value, caption in (
        (560, french_date(day), "DATE"),
        (WIDTH - 560, "Kehaulani « Lani » Maruhi", "FONDATRICE · LVLUP WITH LANI"),
    ):
        font = _font(SERIF, 62, 500) if caption != "DATE" else small
        width = draw.textlength(value, font=font)
        draw.text((cx - width / 2, foot + (0 if caption != "DATE" else 14)), value, font=font, fill=INK)
        draw.line((cx - 330, foot + 95, cx + 330, foot + 95), fill=BRONZE, width=2)
        caption_width = sum(draw.textlength(c, font=label) for c in caption) + 6 * (len(caption) - 1)
        x = cx - caption_width / 2
        for char in caption:
            draw.text((x, foot + 120), char, font=label, fill=MUTED)
            x += draw.textlength(char, font=label) + 6
    return image


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def pdf_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PDF", resolution=210.0, title="Certificat Bootcamp LVLUP INVEST")
    return buffer.getvalue()


def file_name(name: str, extension: str) -> str:
    """Nom de fichier sans accents ni espaces, ex. « certificat-bootcamp-lani-maruhi.png »."""
    plain = unicodedata.normalize("NFKD", clean_name(name)).encode("ascii", "ignore").decode().lower()
    slug = "-".join("".join(c if c.isalnum() else " " for c in plain).split()) or "eleve"
    return f"certificat-bootcamp-{slug}.{extension}"
