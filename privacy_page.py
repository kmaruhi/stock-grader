"""Page « Confidentialité » (?page=confidentialite) : exigée par Google pour la connexion.

Décrit, en termes simples, ce que le site stocke. Lien affiché en bas de chaque page.
"""

from __future__ import annotations

import streamlit as st

CONTACT = "wealthwithlani@gmail.com"

POLICY = f"""
*Dernière mise à jour : 1er décembre 2026*

ORA SCORE est un outil pédagogique proposé par **LVLUP with Lani** à ses élèves.
Cette page explique quelles données le site utilise et pourquoi.

#### Partie publique (« Noter »)
- Aucune connexion, aucun compte : le site ne collecte aucune donnée personnelle.
- Les données financières affichées proviennent de **Yahoo Finance**.

#### Espace élèves (« Mon journal », « Analyses »)
- **Connexion avec Google** : le site reçoit uniquement ton **nom** et ton **adresse e-mail**,
  pour vérifier que tu fais partie des élèves inscrits. Il n'a accès ni à ton mot de passe,
  ni à tes e-mails, ni à tes fichiers Google.
- **Journal d'investissement** : les opérations que tu saisis sont **chiffrées** et stockées dans
  une feuille Google appartenant à LVLUP with Lani. Ton adresse e-mail n'y apparaît pas
  (seulement une empreinte anonyme), et personne ne lit ton journal en dehors de toi sur ce site.
- **Liste des élèves autorisés** : ton adresse e-mail figure sur cette liste, gérée par
  LVLUP with Lani, uniquement pour t'ouvrir l'accès.
- Un **cookie de connexion** garde ta session ouverte ; il n'y a ni publicité ni pistage.

#### Ce que le site ne fait pas
- Il ne vend, ne loue et ne partage tes données avec personne.
- Il ne te demande jamais de numéro de compte bancaire ou de courtier : n'en saisis pas.

#### Tes droits
Tu peux demander à consulter, corriger ou **supprimer** tes données (y compris ton journal)
à tout moment en écrivant à **{CONTACT}**. Tu peux aussi télécharger ton journal en Excel
depuis l'onglet « Historique ».

#### Avertissement
Les notes, analyses et contenus du site sont fournis à des fins éducatives : ils ne
constituent pas un conseil en investissement.
"""


def render_privacy_page() -> None:
    st.subheader("Confidentialité")
    st.markdown(POLICY)
