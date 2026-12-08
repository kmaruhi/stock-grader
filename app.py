"""Interface web Streamlit : streamlit run app.py"""

from __future__ import annotations

import base64
import html
import re
from functools import cache
from pathlib import Path
from urllib.parse import quote
from datetime import date, datetime, timezone

import streamlit as st

import analyses_page
import bootcamp_page
import journal_page
import market_clock
import privacy_page
from stock_grader.charts import metric_chart
from stock_grader.ai_prompt import fcf_margin, format_percent, revenue_growth
from stock_grader.grading import Answer, GradeResult, QuestionResult, grade
from stock_grader.models import CompanyMatch, FinancialData
from stock_grader.report import (
    SHORT_TITLES,
    compared_periods,
    WHY,
    criteria_text,
    currency_note,
    describe_earnings,
    format_amount,
    grade_title,
)
from stock_grader.sources import DataSourceError
from stock_grader.sources.yahoo import YFinanceDataSource

CACHE_TTL_SECONDS = 24 * 60 * 60

# Lien « Signaler un problème » : adresse d'un formulaire (ex. Google Forms) ou
# « mailto:adresse@exemple.com ». Vide = lien masqué. Le dépôt étant public, ce lien
# est visible de tous.
LIEN_SIGNALEMENT = "mailto:wealthwithlani@gmail.com"
TICKER_PATTERN = re.compile(r"[A-Z0-9.\-^=]{1,20}")
MAX_CHOICES = 6  # sociétés proposées quand une recherche par nom est ambiguë

# Couleur de la note, du vert forêt (A) au rouge brique (F), par thème (clair / sombre).
GRADE_COLORS = {
    "light": {"A": "#2f5d46", "B": "#5f8a63", "C": "#a8823a", "D": "#b0643d", "F": "#9b3f3f", None: "#8a8178"},
    "dark": {"A": "#8fc4a1", "B": "#b5cf9c", "C": "#e0bd73", "D": "#e3976b", "F": "#e08a8a", None: "#9a948c"},
}

ASSETS = Path(__file__).parent / "assets"
BRAND = "LVLUP with Lani"
APP_NAME = "LVLUP INVEST"  # programme de mentorat de LVLUP with Lani
GRADER_NAME = "ORA SCORE"  # le noteur d'actions (onglet « ORA SCORE »)

# Textes affichés ligne par ligne (un retour à la ligne entre chaque élément).
DISCLAIMER = (
    "Outil pédagogique : cette note ne constitue pas un conseil en investissement.",
    "Les données proviennent de Yahoo Finance et peuvent contenir des erreurs ou des retards.",
)

# Rappel d'une ligne sous les questions (remplace l'ancien mode d'emploi).
HINT = (
    "<b>TTM</b> = les 12 derniers mois publiés · <b>Exercice</b> = une année comptable complète · "
    "<b>N/A</b> = donnée manquante chez Yahoo, non comptée comme Non."
)

ANSWER_ICONS = {Answer.YES: "✓", Answer.NO: "✕", Answer.NA: "–"}
ANSWER_CLASSES = {Answer.YES: "yes", Answer.NO: "no", Answer.NA: "na"}
ANSWER_LABELS = {Answer.YES: "Oui", Answer.NO: "Non", Answer.NA: "N/A"}

CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CAD": "$ CA", "CHF": "CHF"}

# Feuille de style. Les couleurs dépendent du thème (clair / sombre) : voir theme_css().
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Marcellus&display=swap');
.block-container, [data-testid="stMainBlockContainer"] {padding-top:3.5rem; max-width:46rem;}
@media (max-width:640px) {
  .block-container, [data-testid="stMainBlockContainer"] {padding-top:3.25rem;}
}
/* 5 couches : lueur du haut, 3 halos colorés (--sg-orbs), feuillage. Une valeur par couche. */
.stApp {background-image: var(--sg-glow), var(--sg-orbs), var(--sg-leaves);
        background-attachment: fixed, fixed, fixed, fixed, fixed;
        background-repeat: no-repeat, no-repeat, no-repeat, no-repeat, no-repeat;
        background-position: center top, center, center, center, center 3rem;
        background-size: auto, 100% 100%, 100% 100%, 100% 100%, min(1100px, 150vw) auto;}
h1, h2, h3 {letter-spacing:.01em;}
h3 code {font-family:'Jost',sans-serif !important; font-size:.5em !important; font-weight:500; letter-spacing:.14em;
         background:transparent !important; border:1px solid var(--sg-line-strong); border-radius:999px;
         padding:.25em .85em !important; color:inherit !important; vertical-align:middle;}
.stMarkdown a {color:var(--sg-accent); text-decoration-thickness:1px; text-underline-offset:3px;}

/* En-tête de marque */
.sg-brand {width:100%; display:flex; flex-direction:column; align-items:center; text-align:center;
           gap:clamp(.5rem, 1.8vw, .85rem); margin:0 0 1.75rem;}
.sg-brand img {width:22%; max-width:7rem; height:auto;}
.sg-wordmark {font-family:'Marcellus',serif; text-transform:uppercase; opacity:.85;
              font-size:clamp(.72rem, 2.4vw, .9rem); letter-spacing:.32em; padding-left:.32em;}
.sg-h1 {font-family:'Cormorant Garamond',serif; font-weight:500; line-height:1.05;
        font-size:clamp(2.2rem, 9vw, 3.4rem); letter-spacing:.18em; padding-left:.18em;}
.sg-brand .sg-lead, .sg-lead {width:100%; max-width:90%; margin:0; opacity:.7; font-weight:300; line-height:1.55;
          font-size:clamp(1rem, 3.4vw, 1.15rem);}
@media (min-width:768px) {
  .sg-brand .sg-lead, .sg-lead {max-width:80%;}
  .sg-line {display:block;}
  .sg-brand .sg-line {white-space:nowrap;}
}
/* Au-dessus d'un résultat : même centrage, logo et titre réduits d'environ 40 %. */
.sg-brand.compact {gap:clamp(.35rem, 1.2vw, .55rem); margin:0 0 1rem;}
.sg-brand.compact img {width:13%; max-width:4.2rem;}
.sg-brand.compact .sg-h1 {font-size:clamp(1.3rem, 5.4vw, 2.05rem);}
.sg-source {display:block; white-space:nowrap; font-size:.78em; opacity:.75; margin-top:.15rem;}
.sg-tip {display:flex; gap:.6rem; align-items:flex-start; opacity:.95 !important;}
.sg-bulb {font-size:1.1rem; line-height:1.4; flex:0 0 auto;}
.sg-disclaimer {border-left:2px solid var(--sg-accent); padding:.35rem 0 .35rem .9rem;
                font-size:.85rem; font-weight:300; opacity:.8; margin:1.25rem 0;}

/* Note : anneau fin et sobre */
.sg-grade {display:flex; align-items:center; gap:1.4rem; margin:.75rem 0 1.5rem;}
.sg-ring {flex:0 0 auto; position:relative; width:5.5rem; height:5.5rem; color:var(--sg-grade);
          display:flex; align-items:center; justify-content:center;}
.sg-ring svg {position:absolute; inset:0; width:100%; height:100%; transform:rotate(-90deg);}
.sg-ring circle {fill:none; stroke-width:3;}
.sg-ring .track {stroke:var(--sg-line);}
.sg-ring .arc {stroke:var(--sg-grade); stroke-linecap:round; stroke-dasharray:289.03;
               stroke-dashoffset:var(--sg-offset); animation:sgRing 1.1s cubic-bezier(.22,.8,.3,1) both .15s;}
.sg-ring span {font-family:'Cormorant Garamond',serif; font-weight:500; font-size:3.4rem; line-height:1;
               animation:sgFade .6s ease both;}
@keyframes sgRing {from {stroke-dashoffset:289.03;}}
.sg-eyebrow {font-size:.72rem; letter-spacing:.22em; text-transform:uppercase; opacity:.6;}
.sg-grade-main {font-family:'Cormorant Garamond',serif; font-size:1.55rem; font-weight:500; line-height:1.25;}
.sg-grade-extra {font-size:.85rem; opacity:.75;}
.sg-dots {display:flex; gap:.4rem; margin-top:.5rem;}
.sg-dots span {width:.55rem; height:.55rem; border-radius:50%; border:1.5px solid var(--sg-grade);}
.sg-dots span.yes {background:var(--sg-grade);}
.sg-dots span.na {border-style:dashed; opacity:.6;}

/* Questions */
.sg-list {border:1px solid var(--sg-line); border-radius:1rem; overflow:hidden; background:var(--sg-card);}
.sg-row {display:flex; align-items:center; gap:.9rem; padding:.95rem 1.1rem;}
.sg-row + .sg-row, .sg-item + .sg-item {border-top:1px solid var(--sg-line);}
.sg-icon {flex:0 0 2.2rem; text-align:center;}
.sg-mark {display:inline-flex; width:1.6rem; height:1.6rem; border-radius:50%; align-items:center;
          justify-content:center; font-size:.85rem; font-weight:600;}
.sg-mark.yes {background:var(--sg-yes-bg); color:var(--sg-yes);}
.sg-mark.no {background:var(--sg-no-bg); color:var(--sg-no);}
.sg-mark.na {border:1px dashed var(--sg-line-strong); opacity:.7;}
.sg-icon small {display:block; font-size:.68rem; letter-spacing:.06em; opacity:.6; margin-top:.15rem;}
.sg-main {flex:1 1 auto; min-width:0;}
.sg-title {font-weight:500;}
.sg-sub {font-size:.82rem; font-weight:300; opacity:.7;}
.sg-sub .sg-warn {opacity:1; color:var(--sg-warn);}
.sg-values {flex:0 1 45%; text-align:right; font-variant-numeric:tabular-nums; font-size:.95rem;}
.sg-values .nw {white-space:nowrap;}
.sg-values .vs {opacity:.5; font-size:.8rem; padding:0 .15rem;}
.sg-notes {padding:0 1.1rem .9rem 4.25rem; font-size:.78rem; font-weight:300; opacity:.75;}
.sg-notes div + div {margin-top:.25rem;}
.sg-why {padding:0 1.1rem .75rem 4.25rem; margin-top:-.45rem; font-size:.8rem; font-weight:300;}
.sg-why summary {cursor:pointer; opacity:.65; font-size:.78rem; width:max-content;}
.sg-why[open] summary {margin-bottom:.2rem;}
.sg-hint {font-size:.78rem; font-weight:300; opacity:.65; margin:.6rem .25rem 0;}
.sg-hint b {font-weight:500;}
/* Comparaison de deux actions */
.sg-cmp-head {display:grid; grid-template-columns:1fr 1fr; gap:.75rem; margin:.5rem 0 1rem;}
.sg-cmp-card {border:1px solid var(--sg-line); border-radius:1rem; background:var(--sg-card);
              padding:1rem .75rem; text-align:center; display:flex; flex-direction:column; align-items:center; gap:.35rem;}
.sg-ring.small {width:3.6rem; height:3.6rem;}
.sg-ring.small span {font-size:2.2rem;}
.sg-cmp-name {font-family:'Cormorant Garamond',serif; font-size:1.2rem; font-weight:500; line-height:1.15;}
.sg-cmp-tick {font-size:.72rem; letter-spacing:.14em; border:1px solid var(--sg-line-strong);
              border-radius:999px; padding:.1rem .6rem;}
.sg-cmp-crit {font-size:.8rem; opacity:.7;}
.sg-cmp-row {padding:.8rem 1rem;}
.sg-cmp-row + .sg-cmp-row {border-top:1px solid var(--sg-line);}
.sg-cmp-cells {display:grid; grid-template-columns:1fr 1fr; gap:.75rem; margin-top:.35rem;}
.sg-cmp-cell {display:flex; align-items:center; gap:.5rem; font-size:.85rem; font-variant-numeric:tabular-nums;}
.sg-cmp-cell .sg-mark {flex:0 0 auto; width:1.4rem; height:1.4rem; font-size:.75rem;}
.sg-cmp-cell .nw {white-space:nowrap;}
.sg-cmp-value {font-size:1rem; font-variant-numeric:tabular-nums;}
.sg-section {font-size:.72rem; letter-spacing:.22em; text-transform:uppercase; opacity:.6; margin:1.25rem .25rem .5rem;}
.sg-chart-title {font-weight:500; font-size:.9rem; margin:.25rem 0 -.25rem;}
.sg-chart-title span {display:inline-block; width:.6rem; height:.6rem; border-radius:2px; margin-right:.45rem;
                      background:var(--sg-swatch); vertical-align:middle;}
/* Bascule « Noter une action / Mon journal » centrée sous le titre. */
[data-testid="stElementContainer"]:has(> [data-testid="stButtonGroup"]),
[data-testid="stElementContainer"]:has([data-testid="stButtonGroup"]) {display:flex; justify-content:center; width:100%;}
[data-testid="stButtonGroup"] {width:auto !important;}

/* Apparition douce des résultats et cartes */
@keyframes sgFade {from {opacity:0; transform:translateY(6px);} to {opacity:1; transform:none;}}
.sg-grade, .sg-list, .sg-card, .sg-cmp-card, .sg-hint, .sg-chart-title, .an-level,
[data-testid="stVegaLiteChart"], [class*="st-key-glass_"] {animation:sgFade .5s ease both;}
.sg-item {animation:sgFade .45s ease both;}
.sg-item:nth-child(2) {animation-delay:.05s;} .sg-item:nth-child(3) {animation-delay:.1s;}
.sg-item:nth-child(4) {animation-delay:.15s;} .sg-item:nth-child(5) {animation-delay:.2s;}
/* Survol : léger relief */
.sg-item, .sg-cmp-card, .an-level, .sg-card {transition:background-color .2s ease, transform .2s ease, box-shadow .2s ease;}
.sg-item:hover {background:var(--sg-card);}
.sg-cmp-card:hover, .an-level:hover, .sg-card:hover {transform:translateY(-2px); box-shadow:0 6px 18px rgba(0,0,0,.06);}
.stButton button, .stFormSubmitButton button, .stDownloadButton button, .stLinkButton a
  {transition:transform .15s ease, box-shadow .2s ease, background-color .2s ease;}
.stButton button:hover, .stFormSubmitButton button:hover, .stLinkButton a:hover {transform:translateY(-1px);}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {animation:none !important; transition:none !important;}
}

/* Barre de recherche : un seul ensemble arrondi, bouton à l'intérieur */
.st-key-search_bar {background:var(--sg-card); border:1px solid var(--sg-line-strong); border-radius:999px;
                    padding:.3rem .3rem .3rem 1rem; margin:.25rem 0 .75rem;
                    transition:box-shadow .2s ease, border-color .2s ease;}
.st-key-search_bar:focus-within {border-color:var(--sg-accent); box-shadow:0 0 0 4px rgba(47,93,70,.12);}
.st-key-search_bar [data-testid="stForm"] {border:none; padding:0;}
.st-key-search_bar [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:.4rem;}
.st-key-search_bar [data-testid="stColumn"] {min-width:0 !important;}
.st-key-search_bar [data-testid="stColumn"]:last-child {flex:0 0 auto !important; width:auto !important;}
.st-key-search_bar [data-testid="stTextInputRootElement"],
.st-key-search_bar [data-testid="stTextInputRootElement"] *
  {background:transparent !important; border-color:transparent !important; box-shadow:none !important;}
.st-key-search_bar input {font-size:1rem; padding-left:.2rem;}
.st-key-search_bar button {border-radius:999px; padding:.45rem 1.4rem;}
[data-testid="stPills"] {margin-top:-.25rem;}

/* Rubriques : quatre cases de même largeur, même style (petites capitales), soulignement sous l'active */
.st-key-nav [data-testid="stButtonGroup"] {width:100% !important;}
.st-key-nav [data-testid="stButtonGroup"] div:has(> button) {display:grid !important;
  grid-template-columns:repeat(4, 1fr); gap:0 !important; width:100% !important; max-width:none !important;}
.st-key-nav [data-testid="stButtonGroup"] button {background:transparent !important; border:none !important;
  border-radius:0 !important; box-shadow:none !important; width:100%; min-width:0 !important;
  padding:.45rem .3rem !important; opacity:.6; position:relative; transition:opacity .2s ease;
  white-space:normal !important; line-height:1.25;}
.st-key-nav [data-testid="stButtonGroup"] button p {font-size:.74rem !important; letter-spacing:.12em;
  text-transform:uppercase; font-weight:500;}
.st-key-nav [data-testid="stButtonGroup"] button:hover {opacity:.9; transform:none;}
.st-key-nav [data-testid="stButtonGroup"] button[aria-checked="true"] {opacity:1; color:var(--sg-accent) !important;}
.st-key-nav [data-testid="stButtonGroup"] button::after {content:""; position:absolute; left:25%; right:25%; bottom:0;
  height:1.5px; border-radius:2px; background:var(--sg-accent); transform:scaleX(0); transition:transform .25s ease;}
.st-key-nav [data-testid="stButtonGroup"] button[aria-checked="true"]::after {transform:scaleX(1);}
.st-key-nav {border-bottom:1px solid var(--sg-glass-edge); margin-bottom:.75rem;}
.st-key-nav [data-testid="stButtonGroup"] button p {overflow-wrap:normal; word-break:keep-all; hyphens:none;}
/* Petits téléphones : lettres un peu plus serrées pour que chaque mot tienne en entier */
@media (max-width:400px) {.st-key-nav [data-testid="stButtonGroup"] button p {letter-spacing:.05em; font-size:.68rem !important;}
  .st-key-nav [data-testid="stButtonGroup"] button {padding:.45rem .1rem !important;}}

/* Tableau de bord : quatre cartes identiques (2 × 2) */
.sg-dash {display:flex; flex-direction:column; align-items:center; text-align:center; gap:.55rem; min-height:12.5rem;}
.sg-dash-icon {width:2.4rem; height:2.4rem; fill:none; stroke:var(--sg-accent); stroke-width:1.4;
  stroke-linecap:round; stroke-linejoin:round; margin-top:.4rem;}
.sg-dash-title {font-size:.82rem; letter-spacing:.16em; text-transform:uppercase; font-weight:500;}
.sg-dash-text {font-size:.88rem; font-weight:300; opacity:.8; line-height:1.55; margin:0; flex:1;}
.sg-dash-tag {font-size:.68rem; letter-spacing:.08em; text-transform:uppercase; border:1px solid var(--sg-line-strong);
  border-radius:999px; padding:.15rem .6rem; opacity:.75;}
.sg-dash-tag.open {border-color:var(--sg-accent); color:var(--sg-accent);}
[class*="st-key-glass_dash_"] {padding:1rem .9rem !important;}
/* Les cartes ont toujours la même hauteur ; « Ouvrir » reste aligné en bas. */
.st-key-dash_grid [data-testid="stHorizontalBlock"] {align-items:stretch !important;}
.st-key-dash_grid [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {height:100%;}
.st-key-dash_grid [data-testid="stColumn"] [data-testid="stLayoutWrapper"] {flex:1 1 auto;}
[class*="st-key-glass_dash_"] {height:100%;}
[class*="st-key-glass_dash_"] > div:last-child {margin-top:auto;}
@media (min-width:641px) {.sg-dash-title {min-height:2.9em; display:flex; align-items:center; justify-content:center;}}
.sg-dash-tag {margin-bottom:.35rem;}
@media (max-width:640px) {.sg-dash {min-height:0;} [class*="st-key-glass_dash_"] {min-height:19rem;}}
.sg-home {color:inherit !important; text-decoration:none !important; display:contents;}

/* Menu et barre de Streamlit masqués pour les visiteurs */
[data-testid="stHeader"] {background:transparent; height:0; min-height:0;}
[data-testid="stToolbar"], [data-testid="stMainMenu"], [data-testid="stDecoration"],
[data-testid="stAppDeployButton"], #MainMenu {display:none !important;}

/* Formes grises pendant le chargement (au lieu du sablier) */
@keyframes sgShimmer {0% {background-position:-400px 0;} 100% {background-position:400px 0;}}
.sg-skel {border-radius:.75rem; margin:.6rem 0;
  background:linear-gradient(90deg, var(--sg-line) 25%, var(--sg-card) 50%, var(--sg-line) 75%);
  background-size:800px 100%; animation:sgShimmer 1.3s linear infinite;}
.sg-skel-row {display:flex; align-items:center; gap:1.2rem; margin:1rem 0 1.25rem;}
.sg-skel.ring {width:5.5rem; height:5.5rem; border-radius:50%; margin:0; flex:0 0 auto;}

/* Verre dépoli : panneaux translucides, flou d'arrière-plan, liseré lumineux */
.sg-list, .sg-card, .sg-cmp-card, .an-stat, .an-ladder, .an-level, .st-key-search_bar,
[class*="st-key-glass_"], [data-testid="stExpander"] details,
[data-testid="stForm"], [data-testid="stMetric"] {
  background:var(--sg-glass) !important; border:1px solid var(--sg-glass-border) !important;
  box-shadow:var(--sg-glass-shadow); -webkit-backdrop-filter:blur(16px) saturate(140%);
  backdrop-filter:blur(16px) saturate(140%);}
.sg-list, .sg-card, .sg-cmp-card, .an-ladder, [class*="st-key-glass_"],
[data-testid="stExpander"] details, [data-testid="stForm"] {border-radius:1.25rem !important;}
.st-key-search_bar [data-testid="stForm"] {background:transparent !important; border:none !important;
  box-shadow:none; backdrop-filter:none; -webkit-backdrop-filter:none;}
[data-testid="stMetric"] {border-radius:1rem; padding:.8rem 1rem;}
.sg-row + .sg-row, .sg-item + .sg-item, .an-step + .an-step, .sg-cmp-row + .sg-cmp-row {border-color:var(--sg-glass-edge) !important;}
.sg-item:hover {background:var(--sg-glass-strong);}
.sg-cmp-card:hover, .an-level:hover, .sg-card:hover, [class*="st-key-glass_"]:hover
  {box-shadow:0 14px 40px rgba(0,0,0,.12), inset 0 1px 0 var(--sg-glass-border);}
/* Fiche détaillée (fenêtre) en verre plus opaque, fond flouté */
[data-testid="stDialog"] [role="dialog"] {background:var(--sg-glass-strong) !important;
  border:1px solid var(--sg-glass-border); box-shadow:var(--sg-glass-shadow);
  -webkit-backdrop-filter:blur(22px) saturate(150%); backdrop-filter:blur(22px) saturate(150%);}
[data-testid="stDialog"] > div:first-child {-webkit-backdrop-filter:blur(6px); backdrop-filter:blur(6px);}
.an-thumb {box-shadow:inset 0 0 0 1px var(--sg-glass-edge);}

/* Petits iPhone (SE, 320–360 px) : rubriques plus compactes pour tenir sur une ligne */

@media (max-width:400px) {
  .sg-cmp-name {font-size:1rem;} .sg-cmp-crit {font-size:.72rem;}
  .sg-cmp-card {padding:.8rem .5rem;} .sg-ring.small {width:3rem; height:3rem;} .sg-ring.small span {font-size:1.8rem;}
}
/* Écrans tactiles (iPhone, iPad) : zones à toucher d'au moins 44 px, comme le recommande Apple */
@media (pointer: coarse) {
  .st-key-nav [data-testid="stButtonGroup"] button, .stButton button, .stFormSubmitButton button,
  .stDownloadButton button, .stLinkButton a, [data-testid="stPills"] button {min-height:44px;}
  .st-key-nav [data-testid="stButtonGroup"] button::after {bottom:.45rem;}
  .sg-why summary {padding:.45rem 0; width:auto;}
  [data-testid="stExpander"] summary {min-height:44px;}
}
/* Barres d'outils de Streamlit sur les graphiques et tableaux (en anglais, inutiles aux élèves) */
[data-testid="stElementToolbar"], .vega-embed details, .vega-embed .vega-actions {display:none !important;}
/* Champs de saisie : 16 px minimum, sinon l'iPhone zoome automatiquement sur la page */
input, textarea, select {font-size:16px !important;}

/* Pied de page */
.sg-footer {text-align:center; font-size:.78rem; opacity:.6; margin:2.5rem 0 .5rem; letter-spacing:.02em;}
.sg-footer a {color:inherit !important; text-decoration:none;}
.sg-footer a:hover {text-decoration:underline;}

/* Cadre invisible qui écrit la mémoire du navigateur (cookies) : sans espace à l'écran. */
[data-testid="stElementContainer"]:has(iframe[height="0"]) {display:none;}
.sg-card {display:flex; align-items:center; justify-content:space-between; gap:1rem; background:var(--sg-card);
          border:1px solid var(--sg-line); border-radius:1rem; padding:.95rem 1.1rem; margin:1rem 0 .75rem;}
.sg-muted {font-size:.85rem; opacity:.65; margin:1rem 0 .75rem;}
.sg-days {font-family:'Cormorant Garamond',serif; font-size:1.8rem; font-weight:500; white-space:nowrap;}

/* Boutons en forme de pilule */
.stButton button, .stFormSubmitButton button {border-radius:999px; padding-left:1.4rem; padding-right:1.4rem;}
</style>
"""

THEME_VARIABLES = {
    "light": {
        "accent": "#2f5d46",
        "line": "rgba(58,46,42,.12)",
        "line-strong": "rgba(58,46,42,.3)",
        "card": "rgba(255,255,255,.65)",
        "yes": "#2f5d46",
        "yes-bg": "rgba(47,93,70,.1)",
        "no": "#9b3f3f",
        "no-bg": "rgba(155,63,63,.08)",
        "warn": "#a8823a",
        "glow": "radial-gradient(ellipse 80% 45% at 50% -5%, rgba(47,93,70,.10), transparent 70%)",
        "orbs": "radial-gradient(circle at 12% 30%, rgba(47,93,70,.16), transparent 32%), "
        "radial-gradient(circle at 88% 62%, rgba(176,138,46,.16), transparent 30%), "
        "radial-gradient(circle at 30% 92%, rgba(63,127,191,.08), transparent 28%)",
        "glass": "rgba(255,255,255,.55)",
        "glass-strong": "rgba(255,255,255,.78)",
        "glass-border": "rgba(255,255,255,.75)",
        "glass-edge": "rgba(58,46,42,.10)",
        "glass-shadow": "0 8px 32px rgba(58,46,42,.08), inset 0 1px 0 rgba(255,255,255,.9)",
        "leaves": "url('app/static/leaves_light.png')",
    },
    "dark": {
        "accent": "#8fc4a1",
        "line": "rgba(236,230,220,.09)",
        "line-strong": "rgba(236,230,220,.3)",
        "card": "rgba(255,255,255,.025)",
        "yes": "#8fc4a1",
        "yes-bg": "rgba(143,196,161,.12)",
        "no": "#e08a8a",
        "no-bg": "rgba(224,138,138,.1)",
        "warn": "#e0bd73",
        "glow": "radial-gradient(ellipse 80% 50% at 50% -10%, rgba(77,138,104,.22), transparent 70%)",
        "orbs": "radial-gradient(circle at 12% 30%, rgba(77,138,104,.22), transparent 34%), "
        "radial-gradient(circle at 88% 62%, rgba(224,189,115,.12), transparent 30%), "
        "radial-gradient(circle at 30% 92%, rgba(63,127,191,.10), transparent 28%)",
        "glass": "rgba(255,255,255,.045)",
        "glass-strong": "rgba(30,38,34,.72)",
        "glass-border": "rgba(255,255,255,.10)",
        "glass-edge": "rgba(255,255,255,.06)",
        "glass-shadow": "0 8px 32px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.08)",
        "leaves": "url('app/static/leaves_dark.png')",
    },
}


def theme_type() -> str:
    """« light » ou « dark » selon le thème affiché chez l'élève (clair par défaut)."""
    try:
        kind = st.context.theme.type
    except Exception:
        kind = None
    return "dark" if kind == "dark" else "light"


def theme_css(theme: str) -> str:
    variables = "".join(f"--sg-{name}:{value};" for name, value in THEME_VARIABLES[theme].items())
    return f"<style>:root {{{variables}}}</style>"


@cache
def logo_data_uri(theme: str) -> str | None:
    """Logo intégré à la page (version claire ou sombre) ; None si le fichier manque."""
    path = ASSETS / ("logo_sombre.png" if theme == "dark" else "logo_clair.png")
    if not path.exists():
        return None
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def fetch_data(ticker: str) -> tuple[FinancialData, datetime]:
    # Les exceptions (DataSourceError) ne sont pas mises en cache par Streamlit.
    return YFinanceDataSource().fetch(ticker), datetime.now(timezone.utc)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def search_companies(query: str) -> list[CompanyMatch]:
    return YFinanceDataSource().search(query)


def resolve_search(query: str, matches: list[CompanyMatch]) -> tuple[str | None, list[CompanyMatch]]:
    """Symbole à noter directement, sinon la liste des sociétés à proposer.

    - symbole exact (ex. « aapl ») ou une seule action trouvée : noté directement ;
    - plusieurs actions (ex. « netflix » : Nasdaq, Francfort, Mexico…) : liste de choix ;
    - rien trouvé (ou recherche indisponible) : le texte est essayé comme symbole.
    """
    symbol = query.strip().upper()
    if any(m.symbol == symbol for m in matches):
        return symbol, []
    stocks = [m for m in matches if m.kind == "EQUITY"][:MAX_CHOICES]
    if len(stocks) == 1:
        return stocks[0].symbol, []
    if stocks:
        return None, stocks
    if TICKER_PATTERN.fullmatch(symbol):
        return symbol, []
    return None, []


def choice_label(match: CompanyMatch) -> str:
    exchange = f" ({match.exchange})" if match.exchange else ""
    return _escape_md(f"{match.name} — {match.symbol}{exchange}")


def _escape_md(text: str) -> str:
    """Échappe les caractères Markdown d'un nom de société (ex. « * » ou « _ »)."""
    return re.sub(r"([\\`*_{}\[\]<>()#+!|$~])", r"\\\1", text)


RING_CIRCUMFERENCE = 289.03  # 2π × 46 (rayon du cercle dans un carré de 100)


def ring_html(letter: str, fraction: float, small: bool = False) -> str:
    """Anneau de note : la lettre au centre, l'arc se remplit selon la part de critères validés."""
    fraction = min(max(fraction, 0.0), 1.0)
    offset = RING_CIRCUMFERENCE * (1 - fraction)
    return (
        f"<div class='sg-ring{' small' if small else ''}' aria-label='Note {letter}'>"
        "<svg viewBox='0 0 100 100' aria-hidden='true'>"
        "<circle class='track' cx='50' cy='50' r='46'/>"
        f"<circle class='arc' cx='50' cy='50' r='46' style='--sg-offset:{offset:.2f}'/>"
        f"</svg><span>{letter}</span></div>"
    )


def _fraction(result: GradeResult) -> float:
    return result.yes_count / result.answered_count if result.answered_count else 0.0


def render_grade(result: GradeResult, theme: str = "light") -> None:
    color = GRADE_COLORS[theme].get(result.letter, GRADE_COLORS[theme][None])
    letter = result.letter or "?"
    main = criteria_text(result.yes_count, result.answered_count)
    # Précisions éventuelles de la note (« sous-performance », « INCOMPLÈTE »), sans répéter la lettre.
    extra = grade_title(result).removeprefix(letter).strip(" ()—")
    extra_html = f"<div class='sg-grade-extra'>{html.escape(extra)}</div>" if extra else ""
    dots = "".join(f"<span class='{ANSWER_CLASSES[q.answer]}'></span>" for q in result.questions)
    st.markdown(
        f"<div class='sg-grade' style='--sg-grade:{color}'>"
        f"{ring_html(letter, _fraction(result))}"
        f"<div><div class='sg-eyebrow'>Note {GRADER_NAME}</div><div class='sg-grade-main'>{main}</div>"
        f"{extra_html}<div class='sg-dots' title='Oui = point plein'>{dots}</div></div></div>",
        unsafe_allow_html=True,
    )
    if result.incomplete:
        st.warning(
            f"Note incomplète : {result.na_count} question(s) N/A. Elles ne sont pas comptées "
            "comme Non ; la note porte uniquement sur les questions évaluées."
        )


def _amount(value: float | None, currency: str | None) -> str:
    if value is None:
        return "—"
    symbol = CURRENCY_SYMBOLS.get(currency or "", currency)
    # « $ » est échappé : Streamlit interprète « $…$ » comme une formule mathématique.
    text = html.escape(format_amount(value, symbol)).replace("$", "&#36;")
    return f"<span class='nw'>{text}</span>"


def question_html(q: QuestionResult, data: FinancialData) -> str:
    if q.right.kind == "constant":
        values = _amount(q.left.value, data.currency)
    else:
        values = (
            f"{_amount(q.left.value, data.currency)} <span class='vs'>vs</span> "
            f"{_amount(q.right.value, data.currency)}"
        )
    periods = html.escape(compared_periods(q, data))
    # Mise en évidence quand l'exercice comparé n'est pas celui attendu (année sans données).
    if " · " in periods:
        main, warn = periods.split(" · ", 1)
        periods = f"{main} · <span class='sg-warn'>{warn}</span>"
    icon_html = (
        f"<span class='sg-mark {ANSWER_CLASSES[q.answer]}'>{ANSWER_ICONS[q.answer]}</span>"
        f"<small>{ANSWER_LABELS[q.answer]}</small>"
    )
    row = (
        f"<div class='sg-row' title='Q{q.number}. {html.escape(q.label, quote=True)}'>"
        f"<div class='sg-icon'>{icon_html}</div>"
        f"<div class='sg-main'><div class='sg-title'>{html.escape(SHORT_TITLES[q.number])}</div>"
        f"<div class='sg-sub'>{periods}</div></div>"
        f"<div class='sg-values'>{values}</div></div>"
    )
    row += (
        f"<details class='sg-why'><summary>Pourquoi ?</summary>{html.escape(WHY[q.number])}</details>"
    )
    notes = "".join(f"<div>ℹ️ {html.escape(n)}</div>" for n in q.notes)
    if notes:
        row += f"<div class='sg-notes'>{notes}</div>"
    return f"<div class='sg-item'>{row}</div>"


def render_questions(result: GradeResult, data: FinancialData) -> None:
    items = "".join(question_html(q, data) for q in result.questions)
    st.markdown(f"<div class='sg-list'>{items}</div><div class='sg-hint'>{HINT}</div>", unsafe_allow_html=True)


def _currency_symbol(data: FinancialData) -> str | None:
    return CURRENCY_SYMBOLS.get(data.currency or "", data.currency)


def render_metric_chart(data: FinancialData, series: str, title: str, theme: str, heading: str | None = None) -> None:
    from stock_grader.charts import SERIES_COLORS

    metric = data.revenue if series == "revenue" else data.free_cash_flow
    chart = metric_chart(metric, series, title, _currency_symbol(data), theme)
    st.markdown(
        f"<div class='sg-chart-title' style='--sg-swatch:{SERIES_COLORS[theme][series]}'>"
        f"<span></span>{html.escape(heading or title)}</div>",
        unsafe_allow_html=True,
    )
    if chart is None:
        st.caption("Aucune donnée annuelle disponible.")
    else:
        st.altair_chart(chart, theme=None, width="stretch")


def render_evolution(data: FinancialData, theme: str) -> None:
    """Chiffre d'affaires et Free Cash Flow par exercice, puis TTM (barre en teinte atténuée)."""
    st.markdown("<div class='sg-section'>Évolution</div>", unsafe_allow_html=True)
    revenue_col, fcf_col = st.columns(2)
    with revenue_col:
        render_metric_chart(data, "revenue", "Chiffre d'affaires", theme)
    with fcf_col:
        render_metric_chart(data, "fcf", "Free Cash Flow", theme)
    st.markdown(
        "<div class='sg-hint'>Une barre par exercice annuel ; la dernière barre, plus claire, "
        "correspond aux 12 derniers mois (TTM), qui recouvrent en partie le dernier exercice.</div>",
        unsafe_allow_html=True,
    )


def render_earnings(data: FinancialData, today: date) -> None:
    earnings = describe_earnings(data.next_earnings, today)
    if earnings is None:
        st.markdown(
            "<div class='sg-muted'>Date des prochains résultats non communiquée par Yahoo Finance.</div>",
            unsafe_allow_html=True,
        )
        return
    text, days = earnings
    countdown = "aujourd'hui" if days == 0 else f"{days} j"
    st.markdown(
        "<div class='sg-card'><div><div class='sg-title'>Prochains résultats</div>"
        f"<div class='sg-sub'>{html.escape(text)}</div></div>"
        f"<div class='sg-days' title='Nombre de jours restants'>{countdown}</div></div>",
        unsafe_allow_html=True,
    )


def report_link(ticker: str | None = None) -> str | None:
    """Lien de signalement ; pour un e-mail, l'objet mentionne le ticker consulté."""
    if not LIEN_SIGNALEMENT:
        return None
    if LIEN_SIGNALEMENT.startswith("mailto:") and ticker:
        return f"{LIEN_SIGNALEMENT}?subject={quote(f'{APP_NAME} : problème avec {ticker}')}"
    return LIEN_SIGNALEMENT


def _show_ticker(ticker: str) -> None:
    st.session_state["ticker_input"] = ticker
    st.query_params["ticker"] = ticker


def _submit_search() -> None:
    """Appelé au clic sur « Noter », avant la réexécution de la page."""
    query = st.session_state["ticker_input"].strip()
    st.session_state.pop("choices", None)
    st.session_state.pop("not_found", None)
    _clear_comparison()
    if not query:
        st.query_params.pop("ticker", None)
        return
    try:
        matches = search_companies(query)
    except DataSourceError:
        matches = []  # recherche indisponible : le texte sera essayé comme symbole
    ticker, choices = resolve_search(query, matches)
    if ticker:
        _show_ticker(ticker)
        return
    st.query_params.pop("ticker", None)
    if choices:
        st.session_state["choices"] = (query, choices)
    else:
        st.session_state["not_found"] = query


def _choose(symbol: str) -> None:
    st.session_state.pop("choices", None)
    _clear_comparison()
    _show_ticker(symbol)


# --- Comparaison avec une deuxième action (?ticker=UBER&compare=LYFT) ---

def _clear_comparison() -> None:
    st.query_params.pop("compare", None)
    st.session_state["compare_input"] = ""
    for key in ("compare_choices", "compare_message"):
        st.session_state.pop(key, None)


def _show_comparison(ticker: str) -> None:
    st.session_state.pop("compare_choices", None)
    st.session_state.pop("compare_message", None)
    if ticker == st.query_params.get("ticker", ""):
        st.session_state["compare_message"] = "Choisissez une autre action que celle déjà affichée."
        return
    st.session_state["compare_input"] = ticker
    st.query_params["compare"] = ticker


def _submit_compare() -> None:
    query = st.session_state.get("compare_input", "").strip()
    st.session_state.pop("compare_choices", None)
    st.session_state.pop("compare_message", None)
    if not query:
        st.query_params.pop("compare", None)
        return
    try:
        matches = search_companies(query)
    except DataSourceError:
        matches = []
    ticker, choices = resolve_search(query, matches)
    if ticker:
        _show_comparison(ticker)
    elif choices:
        st.session_state["compare_choices"] = (query, choices)
    else:
        st.session_state["compare_message"] = f"Aucune société trouvée pour « {_escape_md(query[:120])} »."


def _view_alone(ticker: str) -> None:
    _clear_comparison()
    _show_ticker(ticker)


def render_compare_form() -> None:
    st.markdown("<div class='sg-section'>Comparer</div>", unsafe_allow_html=True)
    with st.form("comparer"):
        st.text_input(
            "Comparer avec une autre action du même secteur",
            key="compare_input",
            placeholder="ex. Lyft pour Uber, AMD pour Nvidia",
        )
        st.form_submit_button("Comparer", on_click=_submit_compare)
    if st.session_state.get("compare_choices"):
        render_choices(*st.session_state["compare_choices"], on_choose=_show_comparison, key_prefix="comparer")
    elif st.session_state.get("compare_message"):
        st.warning(st.session_state["compare_message"])


# Phrase sous le titre LVLUP INVEST (accueil de l'onglet ORA SCORE).
PROGRAM_LEAD = ("L'espace des élèves du programme LVLUP\u00a0INVEST.",)

# Présentation d'ORA SCORE, sous les onglets.
LEAD = (
    "La santé financière d’une entreprise notée de A à F,",
    "à partir de 5 questions sur son chiffre d’affaires et son Free Cash Flow.",
)
LEAD_SOURCE = "(Données Yahoo Finance)"  # affiché plus petit, sous la présentation


def lines_html(lines: tuple[str, ...]) -> str:
    """Une ligne par élément sur ordinateur ; sur téléphone, le texte s'enchaîne
    naturellement (sinon des mots se retrouvent isolés, ex. « A à F, »)."""
    return " ".join(f"<span class='sg-line'>{html.escape(line)}</span>" for line in lines)


def render_header(theme: str, compact: bool) -> None:
    """Logo, marque, titre et phrase d'introduction, centrés les uns sous les autres
    (réduits au-dessus d'un résultat pour que la note reste visible sur téléphone)."""
    logo = logo_data_uri(theme)
    logo_html = f"<img src='{logo}' alt='Logo {BRAND}'>" if logo else ""
    lead = "" if compact else f"<p class='sg-lead'>{lines_html(PROGRAM_LEAD)}</p>"
    brand = f"{logo_html}<div class='sg-wordmark'>{BRAND}</div><div class='sg-h1'>{APP_NAME}</div>"
    if compact:  # sur les outils, le logo ramène au tableau de bord
        brand = f"<a class='sg-home' href='./' target='_self' title='Accueil'>{brand}</a>"
    st.markdown(
        f"<div class='sg-brand{' compact' if compact else ''}'>{brand}{lead}</div>",
        unsafe_allow_html=True,
    )


def render_intro(compact: bool) -> None:
    """Présentation d'ORA SCORE et avertissement (sous les onglets, ou sous un résultat)."""
    style = "margin:0" if compact else "margin:.25rem auto .5rem; text-align:center"
    st.markdown(
        f"<p class='sg-lead' style='{style}'>{lines_html(LEAD)} "
        f"<span class='sg-line sg-source'>{html.escape(LEAD_SOURCE)}</span></p>"
        f"<div class='sg-disclaimer sg-tip'><span class='sg-bulb' aria-hidden='true'>💡</span>"
        f"<div>{lines_html(DISCLAIMER)}</div></div>",
        unsafe_allow_html=True,
    )


def render_choices(query: str, choices: list[CompanyMatch], on_choose=None, key_prefix: str = "choix") -> None:
    st.markdown(f"**Plusieurs sociétés correspondent à « {_escape_md(query)} »** : choisissez-en une.")
    for match in choices:
        st.button(
            choice_label(match),
            key=f"{key_prefix}_{match.symbol}",
            on_click=on_choose or _choose,
            args=(match.symbol,),
            width="stretch",
        )
    st.caption("La même société peut être cotée sur plusieurs bourses : la bourse est indiquée entre parenthèses.")


NAV_GRADE = GRADER_NAME
NAV_JOURNAL = "Mon journal"
NAV_ANALYSES = "Les analyses de Lani"
NAV_BOOTCAMP = "Bootcamp"
# Rubrique → valeur de ?page= dans l'adresse. Sans ?page= (ni action notée) : tableau de bord.
NAV_PAGES = {NAV_GRADE: "ora", NAV_JOURNAL: "journal", NAV_ANALYSES: "analyses", NAV_BOOTCAMP: "bootcamp"}
# Noms courts dans la barre des rubriques (4 cases de même largeur, même sur petit téléphone).
NAV_SHORT = {NAV_GRADE: "ORA SCORE", NAV_JOURNAL: "Journal", NAV_ANALYSES: "Analyses", NAV_BOOTCAMP: "Bootcamp"}

# Cartes du tableau de bord : (rubrique, icône, description, réservé aux élèves ?)
DASHBOARD_CARDS = [
    (NAV_GRADE, "ora", "Note une action de A à F avec la méthode LVLUP\u00a0: 5 questions sur son chiffre "
     "d'affaires et son Free Cash Flow.", False),
    (NAV_JOURNAL, "journal", "Ton journal d'investissement personnel et chiffré\u00a0: achats, ventes, gains "
     "et évolution de la note de tes actions.", True),
    (NAV_ANALYSES, "analyses", "Les analyses partagées dans le groupe\u00a0: zones d'entrée, objectifs, "
     "graphiques et raisonnement.", True),
    (NAV_BOOTCAMP, "bootcamp", "Les vidéos du programme, module par module\u00a0: regarde à ton rythme et "
     "suis ta progression vidéo après vidéo.", True),
]

ICONS_SVG = {
    "ora": "<circle cx='12' cy='12' r='8.5'/><path d='M12 3.5a8.5 8.5 0 0 1 8.2 6.3'/><path d='M9 15l3-7 3 7M10.2 12.5h3.6'/>",
    "journal": "<path d='M6 3.5h10.5A1.5 1.5 0 0 1 18 5v14a1.5 1.5 0 0 1-1.5 1.5H6z'/><path d='M6 3.5v17M9.5 8h5M9.5 11.5h5'/>",
    "analyses": "<path d='M3.5 19.5h17'/><path d='M5 15l4.5-4.5 3.5 3 6-6.5'/><path d='M15 7h4v4'/>",
    "bootcamp": "<rect x='3' y='5' width='18' height='12.5' rx='2'/><path d='M10.2 8.6v5.3l4.4-2.65z'/><path d='M8 20.5h8'/>",
}


def _go(page: str) -> None:
    st.query_params.clear()
    st.query_params["page"] = page
    st.session_state["nav"] = next(n for n, p in NAV_PAGES.items() if p == page)


def render_dashboard(theme: str) -> None:
    """Accueil : titre du programme et une carte identique par outil."""
    render_header(theme, compact=False)
    market_clock.render()
    grid = st.container(key="dash_grid")
    # Quatre cartes identiques : 2 × 2 sur ordinateur et iPad, les unes sous les autres sur téléphone.
    cells = [cell for _ in range(0, len(DASHBOARD_CARDS), 2) for cell in grid.columns(2, gap="medium")]
    for column, (name, icon, text, students_only) in zip(cells, DASHBOARD_CARDS):
        with column, st.container(border=True, key=f"glass_dash_{icon}"):
            tag = "<span class='sg-dash-tag'>Réservé aux élèves</span>" if students_only else (
                "<span class='sg-dash-tag open'>Accès libre</span>")
            st.markdown(
                f"<div class='sg-dash'><svg class='sg-dash-icon' viewBox='0 0 24 24' aria-hidden='true'>"
                f"{ICONS_SVG[icon]}</svg><div class='sg-dash-title'>{html.escape(name)}</div>"
                f"<p class='sg-dash-text'>{html.escape(text)}</p>{tag}</div>",
                unsafe_allow_html=True,
            )
            st.button("Ouvrir", key=f"open_{icon}", on_click=_go, args=(NAV_PAGES[name],), width="stretch")
    st.markdown(
        f"<div class='sg-disclaimer sg-tip' style='margin-top:1.5rem'><span class='sg-bulb' aria-hidden='true'>💡</span>"
        f"<div>{lines_html(DISCLAIMER)}</div></div>",
        unsafe_allow_html=True,
    )


def _on_nav() -> None:
    page = NAV_PAGES.get(st.session_state.get("nav") or "")
    if page:
        if page != "ora":
            st.query_params.pop("ticker", None)
            st.query_params.pop("compare", None)
        st.query_params["page"] = page
    else:  # pas de désélection : on reste sur la rubrique en cours
        current = st.query_params.get("page", "ora")
        st.session_state["nav"] = next((n for n, p in NAV_PAGES.items() if p == current), NAV_GRADE)


def render_nav() -> str:
    """Rubriques de même largeur, dans le même style, en haut de chaque outil."""
    if "nav" not in st.session_state or st.session_state.get("nav") is None:
        current = st.query_params.get("page", "ora")
        st.session_state["nav"] = next((n for n, p in NAV_PAGES.items() if p == current), NAV_GRADE)
    st.segmented_control(
        "Rubrique", list(NAV_PAGES), key="nav", on_change=_on_nav, format_func=NAV_SHORT.get,
        label_visibility="collapsed",
    )
    return st.session_state.get("nav") or NAV_GRADE


def _resolve_query(query: str) -> tuple[str | None, list[CompanyMatch]]:
    try:
        matches = search_companies(query)
    except DataSourceError:
        matches = []
    return resolve_search(query, matches)


def _grade_of(symbol: str) -> tuple[str | None, str | None]:
    try:
        data, _ = fetch_data(symbol)
    except DataSourceError:
        return None, None
    return grade(data).letter, data.company_name


def main() -> None:
    st.set_page_config(page_title=f"{APP_NAME} · {BRAND}", page_icon=_page_icon(), layout="centered")
    theme = theme_type()
    st.markdown(CSS + theme_css(theme), unsafe_allow_html=True)
    render_page(theme)
    render_footer()


def render_search() -> None:
    """Barre de recherche arrondie, bouton « Noter » à l'intérieur (même sur téléphone)."""
    with st.container(key="search_bar"):
        with st.form("recherche", border=False):
            field, button = st.columns([5, 1.25], vertical_alignment="bottom", gap="small")
            field.text_input(
                "Société ou symbole", key="ticker_input", placeholder="Netflix, LVMH, AAPL…",
                label_visibility="collapsed",
            )
            button.form_submit_button("Noter", type="primary", on_click=_submit_search, width="stretch")


def render_page(theme: str) -> None:
    if st.query_params.get("page") == "journal":
        render_header(theme, compact=True)
        render_nav()
        journal_page.render_journal_page(_resolve_query, _grade_of, render_choices)
        return
    if st.query_params.get("page") == "confidentialite":
        render_header(theme, compact=True)
        render_nav()
        privacy_page.render_privacy_page()
        return
    if st.query_params.get("page") == "bootcamp":
        render_header(theme, compact=True)
        render_nav()
        bootcamp_page.render_bootcamp_page()
        return
    if st.query_params.get("page") == "analyses":
        render_header(theme, compact=True)
        render_nav()
        analyses_page.render_analyses_page(_grade_of, GRADE_COLORS[theme], theme)
        return

    # Le ticker courant vit dans l'URL (?ticker=AAPL) : lien partageable, et le
    # résultat reste affiché lors des réexécutions (ex. bouton « Actualiser »).
    current = st.query_params.get("ticker", "")
    choices = st.session_state.get("choices")
    not_found = st.session_state.get("not_found")
    # Page d'accueil : présentation en haut. Dès qu'un résultat est affiché, elle passe
    # sous le résultat pour que la note soit visible sans défiler (téléphone).
    showing = bool(current or choices or not_found)
    if not showing and st.query_params.get("page") != "ora":
        render_dashboard(theme)
        return
    render_header(theme, compact=True)
    render_nav()
    if not showing:
        render_intro(compact=False)

    # Le champ a une clé fixe : s'il était recréé avec une nouvelle valeur par défaut à
    # chaque recherche, Streamlit le traiterait comme un nouveau champ et perdrait la
    # saisie (il fallait alors chercher deux fois).
    if "ticker_input" not in st.session_state:
        st.session_state["ticker_input"] = current
    if "compare_input" not in st.session_state:
        st.session_state["compare_input"] = st.query_params.get("compare", "")
    render_search()

    if choices:
        render_choices(*choices)
    elif not_found:
        st.warning(
            f"Aucune société trouvée pour « {_escape_md(not_found[:120])} ». Vérifiez l'orthographe ou saisissez "
            "le symbole Yahoo Finance (ex. MC.PA pour LVMH)."
        )
    elif not current:
        st.caption(
            "Nom de la société ou symbole Yahoo Finance (suffixe .PA pour Paris, .DE pour Francfort…)."
        )
    elif st.query_params.get("compare", ""):
        render_comparison(current, st.query_params["compare"], theme)
    else:
        render_result(current, theme)
    if showing:
        st.divider()
        render_intro(compact=True)


def render_footer() -> None:
    """Pied de page de toutes les pages : marque, confidentialité, signalement."""
    current = st.query_params.get("ticker", "")
    compare = st.query_params.get("compare", "")
    link = report_link(f"{current} / {compare}" if compare else current or None)
    parts = [
        f"© {date.today():%Y} {BRAND}",
        "<a href='?page=confidentialite' target='_self'>Confidentialité</a>",
    ]
    if link:
        parts.append(f"<a href='{html.escape(link, quote=True)}'>Signaler un problème</a>")
    st.markdown(f"<footer class='sg-footer'>{' · '.join(parts)}</footer>", unsafe_allow_html=True)


def _page_icon() -> str:
    path = ASSETS / "logo_clair.png"
    return str(path) if path.exists() else "📈"


SKELETON = (
    "<div class='sg-skel' style='height:1.9rem;width:55%'></div>"
    "<div class='sg-skel-row'><div class='sg-skel ring'></div><div style='flex:1'>"
    "<div class='sg-skel' style='height:.8rem;width:30%'></div>"
    "<div class='sg-skel' style='height:1.4rem;width:75%'></div></div></div>"
    + "".join("<div class='sg-skel' style='height:4.2rem'></div>" for _ in range(5))
)


def load(ticker: str) -> tuple[FinancialData, datetime] | None:
    """Données d'une action, ou None (le message d'erreur est alors affiché)."""
    if not TICKER_PATTERN.fullmatch(ticker):
        st.error(f"« {_escape_md(ticker[:40])} » n'est pas un ticker valide (lettres, chiffres et . - ^ = uniquement).")
        return None
    placeholder = st.empty()
    placeholder.markdown(SKELETON, unsafe_allow_html=True)  # visible pendant le chargement
    try:
        return fetch_data(ticker)
    except DataSourceError as exc:
        st.error(f"Erreur : {exc}")
        return None
    finally:
        placeholder.empty()


def render_result(current: str, theme: str = "light") -> None:
    loaded = load(current)
    if loaded is None:
        return
    data, fetched_at = loaded
    result = grade(data)
    if data.company_name:
        st.subheader(f"{_escape_md(data.company_name)} `{data.ticker}`")
    else:
        st.subheader(f"`{data.ticker}`")
        st.caption("Nom de la société non communiqué par Yahoo Finance.")
    render_grade(result, theme)
    render_questions(result, data)
    note = currency_note(data.currency, journal_page.quote(data.ticker)[1])
    if note:
        st.markdown(f"<div class='sg-hint'>{html.escape(note)}</div>", unsafe_allow_html=True)
    render_evolution(data, theme)
    render_earnings(data, date.today())
    render_compare_form()

    if result.incomplete:
        # Un résultat incomplet peut venir d'une erreur passagère de Yahoo (masquée par
        # yfinance) : on ne le garde pas 24 h en cache.
        fetch_data.clear(current)
        cache_info = "Résultat incomplet : non conservé en cache, il sera redemandé à Yahoo à la prochaine recherche."
    else:
        cache_info = "Données conservées en cache 24 h."
    info_col, button_col = st.columns([4, 1], vertical_alignment="center")
    info_col.caption(
        f"Données Yahoo Finance récupérées le {fetched_at:%d/%m/%Y à %H:%M} UTC. {cache_info}"
    )
    if button_col.button("Actualiser", help="Ignorer le cache et interroger de nouveau Yahoo Finance"):
        fetch_data.clear(current)
        st.rerun()


def _cmp_card(result: GradeResult, data: FinancialData, theme: str) -> str:
    color = GRADE_COLORS[theme].get(result.letter, GRADE_COLORS[theme][None])
    letter = result.letter or "?"
    name = html.escape(data.company_name or data.ticker)
    return (
        f"<div class='sg-cmp-card' style='--sg-grade:{color}'>"
        f"{ring_html(letter, _fraction(result), small=True)}"
        f"<div class='sg-cmp-name'>{name}</div><div class='sg-cmp-tick'>{html.escape(data.ticker)}</div>"
        f"<div class='sg-cmp-crit'>{criteria_text(result.yes_count, result.answered_count)}</div></div>"
    )


def _cmp_question_cell(q: QuestionResult, data: FinancialData) -> str:
    if q.right.kind == "constant":
        values = _amount(q.left.value, data.currency)
    else:
        values = f"{_amount(q.left.value, data.currency)} <span class='vs'>vs</span> {_amount(q.right.value, data.currency)}"
    mark = f"<span class='sg-mark {ANSWER_CLASSES[q.answer]}' title='{ANSWER_LABELS[q.answer]}'>{ANSWER_ICONS[q.answer]}</span>"
    return f"<div class='sg-cmp-cell'>{mark}<span>{values}</span></div>"


def _cmp_row(title: str, cells: list[str]) -> str:
    return (
        f"<div class='sg-cmp-row'><div class='sg-title'>{html.escape(title)}</div>"
        f"<div class='sg-cmp-cells'>{''.join(cells)}</div></div>"
    )


def render_comparison(first: str, second: str, theme: str = "light") -> None:
    loaded = [load(first), load(second)]
    if any(item is None for item in loaded):
        render_compare_form()
        return
    pairs = [(grade(data), data) for data, _ in loaded]  # type: ignore[misc]
    st.subheader("Comparaison")
    st.markdown(
        f"<div class='sg-cmp-head'>{''.join(_cmp_card(r, d, theme) for r, d in pairs)}</div>",
        unsafe_allow_html=True,
    )

    rows = [
        _cmp_row(SHORT_TITLES[n], [_cmp_question_cell(r.questions[n - 1], d) for r, d in pairs])
        for n in range(1, 6)
    ]
    st.markdown(f"<div class='sg-list'>{''.join(rows)}</div>", unsafe_allow_html=True)

    def value(text: str) -> str:
        return f"<div class='sg-cmp-cell sg-cmp-value'>{text}</div>"

    def ttm_amount(metric, d: FinancialData) -> str:
        return _amount(metric.ttm.value if metric.ttm is not None else None, d.currency)

    figures = [
        _cmp_row("Chiffre d'affaires (12 derniers mois)", [value(ttm_amount(d.revenue, d)) for _, d in pairs]),
        _cmp_row(
            "Croissance du chiffre d'affaires depuis le plus ancien exercice",
            [value(format_percent(revenue_growth(d), signed=True)) for _, d in pairs],
        ),
        _cmp_row("Free Cash Flow (12 derniers mois)", [value(ttm_amount(d.free_cash_flow, d)) for _, d in pairs]),
        _cmp_row(
            "Marge de Free Cash Flow (part du chiffre d'affaires transformée en trésorerie)",
            [value(format_percent(fcf_margin(d))) for _, d in pairs],
        ),
    ]
    st.markdown("<div class='sg-section'>Chiffres clés</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='sg-list'>{''.join(figures)}</div><div class='sg-hint'>{HINT}</div>", unsafe_allow_html=True)
    if len({d.currency for _, d in pairs}) > 1:
        st.caption(
            "Les deux sociétés ne publient pas leurs comptes dans la même devise : "
            "comparez surtout les évolutions et les pourcentages."
        )

    st.markdown("<div class='sg-section'>Évolution</div>", unsafe_allow_html=True)
    for series, title in (("revenue", "Chiffre d'affaires"), ("fcf", "Free Cash Flow")):
        cols = st.columns(2)
        for col, (_, d) in zip(cols, pairs):
            with col:
                render_metric_chart(d, series, title, theme, heading=f"{d.ticker} · {title}")
    st.markdown(
        "<div class='sg-hint'>Chaque graphique a sa propre échelle : comparez les tendances "
        "(hausse, baisse, passage au positif), pas la hauteur des barres d'une société à l'autre. "
        "La dernière barre, en teinte atténuée, correspond aux 12 derniers mois (TTM).</div>",
        unsafe_allow_html=True,
    )

    detail_cols = st.columns(2)
    for col, (_, d) in zip(detail_cols, pairs):
        col.button(
            f"Voir le détail de {d.ticker}",
            key=f"detail_{d.ticker}",
            on_click=_view_alone,
            args=(d.ticker,),
            width="stretch",
        )

    render_compare_form()

    fetched = min(fetched_at for _, fetched_at in loaded)  # type: ignore[misc]
    st.caption(f"Données Yahoo Finance récupérées le {fetched:%d/%m/%Y à %H:%M} UTC.")


main()
