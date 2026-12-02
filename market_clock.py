"""Horloge du tableau de bord : date et heure locales de l'élève + ouverture de la Bourse de New York.

L'heure est calculée dans le navigateur de l'élève (son fuseau horaire, mis à jour chaque
seconde) ; le serveur fournit seulement les prochaines séances de bourse (en UTC).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import streamlit as st
import streamlit.components.v1 as components

from stock_grader.market import sessions

MARKUP = """
<div class='sg-mk'>
  <div class='sg-mk-side'>
    <div class='sg-mk-label'>Chez toi</div>
    <div class='sg-mk-big'><span id='sg-mk-date'>—</span> · <span id='sg-mk-time' class='sg-mk-num'>—</span></div>
    <div class='sg-mk-small' id='sg-mk-zone'>&nbsp;</div>
  </div>
  <div class='sg-mk-sep' aria-hidden='true'></div>
  <div class='sg-mk-side'>
    <div class='sg-mk-label'>Bourse de New York</div>
    <div class='sg-mk-big'><span id='sg-mk-dot' class='sg-mk-dot'></span><span id='sg-mk-status'>—</span>
      <span id='sg-mk-count' class='sg-mk-num'></span></div>
    <div class='sg-mk-small' id='sg-mk-next'>&nbsp;</div>
  </div>
</div>
"""

# Met à jour les éléments ci-dessus (dans la page parente) chaque seconde.
SCRIPT = """
<script>
const SESSIONS = __SESSIONS__;
const doc = window.parent.document;
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const two = n => String(n).padStart(2, '0');
const fmtDate = new Intl.DateTimeFormat('fr-FR', {weekday: 'long', day: 'numeric', month: 'long'});
const fmtTime = new Intl.DateTimeFormat('fr-FR', {hour: '2-digit', minute: '2-digit', second: '2-digit'});
const fmtShort = new Intl.DateTimeFormat('fr-FR', {hour: '2-digit', minute: '2-digit'});
const fmtDay = new Intl.DateTimeFormat('fr-FR', {weekday: 'long'});
let zone = '';
try {
  zone = new Intl.DateTimeFormat('fr-FR', {timeZoneName: 'long'}).formatToParts(new Date())
    .find(p => p.type === 'timeZoneName').value;
} catch (e) {}
function left(ms) {
  let s = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(s / 86400); s -= d * 86400;
  const h = Math.floor(s / 3600); s -= h * 3600;
  const m = Math.floor(s / 60); s -= m * 60;
  if (d > 0) return d + ' j ' + h + ' h ' + two(m) + ' min';
  if (h > 0) return h + ' h ' + two(m) + ' min ' + two(s) + ' s';
  return m + ' min ' + two(s) + ' s';
}
function when(t, now) {
  const day = new Date(t), today = new Date(now), tomorrow = new Date(now + 86400000);
  const same = (a, b) => a.toDateString() === b.toDateString();
  const label = same(day, today) ? "aujourd'hui" : same(day, tomorrow) ? 'demain' : fmtDay.format(day);
  return label + ' à ' + fmtShort.format(day);
}
function set(id, text) { const el = doc.getElementById(id); if (el && el.textContent !== text) el.textContent = text; }
function tick() {
  const now = Date.now();
  set('sg-mk-date', cap(fmtDate.format(now)));
  set('sg-mk-time', fmtTime.format(now));
  set('sg-mk-zone', zone ? cap(zone) : 'Heure de ton appareil');
  const s = SESSIONS.find(x => x[1] > now);
  const dot = doc.getElementById('sg-mk-dot');
  if (!s) { set('sg-mk-status', 'Horaires indisponibles'); set('sg-mk-count', ''); set('sg-mk-next', ' '); return; }
  const open = s[0] <= now;
  if (dot) dot.className = 'sg-mk-dot ' + (open ? 'open' : 'closed');
  set('sg-mk-status', open ? 'Ouverte' : 'Fermée');
  set('sg-mk-count', open ? 'ferme dans ' + left(s[1] - now) : 'ouvre dans ' + left(s[0] - now));
  set('sg-mk-next', open ? 'Fermeture ' + when(s[1], now) + ' (ton heure)'
                         : 'Ouverture ' + when(s[0], now) + ' (ton heure)');
}
tick();
setInterval(tick, 1000);
</script>
"""

CSS = """
<style>
.sg-mk {display:flex; align-items:stretch; justify-content:center; gap:1.2rem; text-align:center;}
.sg-mk-side {flex:1 1 0; min-width:0; display:flex; flex-direction:column; gap:.25rem; justify-content:center;}
.sg-mk-sep {width:1px; background:var(--sg-line-strong); opacity:.6;}
.sg-mk-label {font-size:.68rem; letter-spacing:.16em; text-transform:uppercase; opacity:.65;}
.sg-mk-big {font-size:1rem; font-weight:400;}
.sg-mk-num {font-variant-numeric:tabular-nums;}
#sg-mk-count:not(:empty)::before {content:' · ';}
.sg-mk-small {font-size:.78rem; font-weight:300; opacity:.7;}
.sg-mk-dot {display:inline-block; width:.55rem; height:.55rem; border-radius:50%; margin-right:.45rem;
  vertical-align:.08em; background:var(--sg-line-strong);}
.sg-mk-dot.open {background:var(--sg-yes); box-shadow:0 0 0 .2rem var(--sg-yes-bg); animation:sg-pulse 2s infinite;}
.sg-mk-dot.closed {background:var(--sg-no);}
@keyframes sg-pulse {50% {box-shadow:0 0 0 .4rem transparent;}}
@media (prefers-reduced-motion: reduce) {.sg-mk-dot.open {animation:none;}}
/* 1rem de plus en bas : compense la marge négative que Streamlit met sous le texte. */
.st-key-glass_market {padding:.85rem 1rem 1.85rem !important; margin-bottom:.4rem;}
@media (max-width:640px) {
  .sg-mk {flex-direction:column; gap:.7rem;}
  .sg-mk-sep {width:40%; height:1px; margin:0 auto;}
  #sg-mk-count {display:block;}
  #sg-mk-count:not(:empty)::before {content:none;}
  #sg-mk-count::first-letter {text-transform:uppercase;}
}
</style>
"""


def session_data(now: datetime | None = None) -> list[list[int]]:
    """Prochaines séances en millisecondes depuis 1970 (format de Date.now() en JavaScript)."""
    now = now or datetime.now(timezone.utc)
    return [[int(o.timestamp() * 1000), int(c.timestamp() * 1000)] for o, c in sessions(now)]


def render() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    with st.container(border=True, key="glass_market"):
        st.markdown(MARKUP, unsafe_allow_html=True)
    components.html(SCRIPT.replace("__SESSIONS__", json.dumps(session_data())), height=0)
