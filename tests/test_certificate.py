"""Certificat de fin de Bootcamp : débloqué quand toutes les vidéos sont vues, nom jamais enregistré."""

from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

import bootcamp_page
from stock_grader import certificate
from stock_grader.bootcamp import certificate_ready
from test_bootcamp import APP, CLASS_CODE, M1, M2, open_bootcamp, student, video  # noqa: F401

VIDEOS = [video(1, M1), video(2, M2)]


def test_certificate_unlocks_only_when_every_video_is_watched():
    assert not certificate_ready(VIDEOS, {"v1"})
    assert not certificate_ready([], set())
    assert certificate_ready(VIDEOS, {"v1", "v2"})
    # Une vidéo pas encore en ligne garde le certificat verrouillé.
    assert not certificate_ready(VIDEOS + [video(3, M2, link=None)], {"v1", "v2"})


def test_names_are_cleaned_and_checked():
    assert certificate.clean_name("  hinano   TERIITEHAU \n") == "hinano TERIITEHAU"
    for bad in ("", "   ", "x" * 41):
        with pytest.raises(certificate.CertificateError):
            certificate.clean_name(bad)
    assert certificate.file_name("Marie-Hélène Teriʻi", "png") == "certificat-bootcamp-marie-helene-terii.png"
    assert certificate.french_date(date(2027, 1, 1)) == "1er janvier 2027"
    assert certificate.french_date(date(2026, 12, 9)) == "9 décembre 2026"


def test_certificate_files_are_a4_landscape_png_and_pdf():
    image = certificate.render("Hinano Teriitehau", date(2026, 12, 9), 11, 4)
    assert image.size == (certificate.WIDTH, certificate.HEIGHT) and image.width > image.height
    assert certificate.png_bytes(image)[:8] == b"\x89PNG\r\n\x1a\n"
    assert certificate.pdf_bytes(image)[:5] == b"%PDF-"
    # Un nom très long reste dans le cadre (la taille de police s'adapte).
    certificate.render("Marie-Christine Tehei-Vaiarii Pouvanaa", date(2026, 12, 9), 11, 4)


def test_locked_then_unlocked_certificate_on_the_bootcamp_page(student):  # noqa: F811
    at = open_bootcamp(VIDEOS)
    md = "\n".join(m.value for m in at.markdown)
    assert "se débloque quand tu as vu toutes les vidéos (encore 2 vidéos)" in md
    assert not any(t.label == "Ton prénom et ton nom" for t in at.text_input)

    owner = at.session_state["journal_owner"]
    at.session_state["bootcamp_watched"] = (owner, {"v1", "v2"})
    at.run()
    assert "Ton certificat est prêt" in "\n".join(m.value for m in at.markdown)
    next(t for t in at.text_input if t.label == "Ton prénom et ton nom").input("  ")
    next(b for b in at.button if b.label == "Créer mon certificat").click().run()
    assert "Écris ton prénom et ton nom." in [e.value for e in at.error]

    next(t for t in at.text_input if t.label == "Ton prénom et ton nom").input("Hinano Teriitehau")
    next(b for b in at.button if b.label == "Créer mon certificat").click().run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    assert len(at.get("download_button")) == 2
    # Le nom n'est jamais enregistré avec la progression de l'élève.
    assert "Hinano" not in str(student.watched)
