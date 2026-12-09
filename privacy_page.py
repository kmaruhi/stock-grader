"""Page « Confidentialité » (?page=confidentialite).

Décrit, en termes simples, ce que le site stocke. Lien affiché en bas de chaque page.
"""

from __future__ import annotations

import streamlit as st

CONTACT = "wealthwithlani@gmail.com"

POLICY = f"""
*Dernière mise à jour : 1er décembre 2026*

**LVLUP INVEST** est l'espace des élèves du programme de mentorat de **LVLUP with Lani** : le noteur d'actions **ORA SCORE**, le journal d'investissement, les analyses de Lani et les vidéos du Bootcamp.
Cette page explique quelles données le site utilise et pourquoi.

#### Partie publique (« Noter »)
- Aucune connexion, aucun compte : le site ne collecte aucune donnée personnelle.
- Les données financières affichées proviennent de **Yahoo Finance**.

#### Espace élèves (« Mon journal », « Analyses », « Bootcamp »)
- **Code de la classe** : il ouvre l'espace élèves. Aucun compte, aucune adresse e-mail,
  aucun nom n'est demandé.
- **Journal d'investissement** : il est créé automatiquement et lié à un **code personnel**
  (code de secours). Les opérations que tu saisis sont **chiffrées** et stockées dans une feuille
  Google appartenant à LVLUP with Lani. Ni ton nom ni ton code n'y apparaissent (seulement une
  empreinte anonyme du code), et personne ne lit ton journal en dehors de toi sur ce site.
- **Bootcamp** : les vidéos sont hébergées sur YouTube (lecteur YouTube intégré au site). Les vidéos
  que tu coches « Vue » et les quiz que tu réussis sont enregistrés avec la même empreinte anonyme
  de ton code personnel, rien d'autre (tes réponses aux quiz ne sont pas gardées).
- **Certificat** : le nom que tu écris pour ton certificat sert uniquement à créer l'image à
  télécharger. Il n'est enregistré nulle part.
- **Mémoire de l'appareil** : deux cookies retiennent, sur ton téléphone ou ordinateur, une empreinte
  du code de la classe (pas le code lui-même) et ton code personnel, pour que tu n'aies rien à retaper. Ils servent uniquement
  à ça. Si tu effaces les données du navigateur, il te faudra ton code de secours.
- Garde ton code de secours pour toi : quiconque le connaît peut ouvrir ton journal.
- **Sécurité** : les essais de codes sont limités (8 essais faux = 15 minutes d'attente), et rien
  de ce que tu écris ne peut contenir de lien caché. Le site ne demande ni ton nom, ni ton
  adresse, ni ton e-mail : n'en écris pas dans ton journal.
- Il n'y a ni publicité ni pistage.

#### Ce que le site ne fait pas
- Il ne vend, ne loue et ne partage tes données avec personne.
- Il ne te demande jamais de numéro de compte bancaire ou de courtier : n'en saisis pas.

#### Tes droits
Tu peux demander la **suppression** de ton journal et de ta progression du Bootcamp à tout moment en écrivant à **{CONTACT}**
avec ton code personnel. Tu peux aussi télécharger ton journal en Excel
depuis l'onglet « Historique ».

#### Avertissement
Les notes, analyses et contenus du site sont fournis à des fins éducatives : ils ne
constituent pas un conseil en investissement.
"""


def render_privacy_page() -> None:
    st.subheader("Confidentialité")
    st.markdown(POLICY)
