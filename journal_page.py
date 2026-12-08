"""Page « Mon journal » : espace élèves protégé par le code de la classe.

Chaque élève ouvre son propre journal avec son code personnel ; il est stocké chiffré
dans une feuille Google (voir stock_grader/journal_store.py). Sans configuration (« Secrets » Streamlit),
la page indique simplement que l'espace est en cours de mise en place.
"""

from __future__ import annotations

import html
import hashlib
import io
import json
import re
from dataclasses import replace
from datetime import date
from typing import Any, Callable

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import security
from parallel import prefetch
from stock_grader.journal import (
    BUY,
    SELL,
    JournalCipher,
    JournalError,
    Trade,
    MAX_REASON,
    check_journal_size,
    check_trade,
    clean_chart_link,
    format_money,
    format_quantity,
    positions,
    sort_trades,
)
from stock_grader.analyses import tradingview_image
from stock_grader.journal_store import JournalStore, SheetStore, new_code, normalize_code
from stock_grader.sources import DataSourceError
from stock_grader.sources.yahoo import YFinanceDataSource

PRIVACY_NOTE = (
    "Ton journal est personnel et chiffré : cet appareil s'en souvient, et ton code de secours "
    "permet de l'ouvrir ailleurs. "
    "C'est un outil de suivi, pas un conseil en investissement. "
    "N'y écris jamais ton nom, ton adresse, ni un numéro de compte bancaire ou de courtier."
)


# --- Configuration (Secrets Streamlit) et connexion --------------------------------

def _secret_section(name: str) -> dict[str, Any] | None:
    try:
        section = st.secrets.get(name)
    except Exception:  # pas de fichier de secrets
        return None
    return dict(section) if section else None


@st.cache_resource(show_spinner=False)
def _sheet_store(sheet_id: str, key: str, service_account_json: str) -> SheetStore:
    return SheetStore(json.loads(service_account_json), sheet_id, JournalCipher(key))


def journal_store() -> JournalStore | None:
    config = _secret_section("journal")
    if not config or not config.get("sheet_id") or not config.get("encryption_key"):
        return None
    account = config.get("service_account_json")
    if not account:
        return None
    return _sheet_store(config["sheet_id"], config["encryption_key"], account)


@st.cache_data(ttl=60, show_spinner=False)
def _class_code(_store: JournalStore, store_id: int) -> str:
    """Code de la classe : celui des Secrets (class_code) s'il existe, sinon celui de la feuille.

    Dans les Secrets, un code comme « 012345 » reste tel quel ; dans Google Sheets, le 0
    initial disparaîtrait. Relu toutes les minutes : un nouveau code est vite pris en compte.
    """
    chosen = str((_secret_section("journal") or {}).get("class_code") or "").strip()
    return chosen or _store.class_code()


@st.cache_data(ttl=15 * 60, show_spinner=False)
def quote(ticker: str) -> tuple[float | None, str | None]:
    try:
        return YFinanceDataSource().quote(ticker)
    except DataSourceError:
        return None, None


# --- Données du journal (session) -------------------------------------------------

def _load(store: JournalStore, owner: str) -> list[Trade]:
    cached = st.session_state.get("journal")
    if cached and cached[0] == owner:
        return cached[1]
    trades = store.load(owner)
    st.session_state["journal"] = (owner, trades)
    return trades


def _save(store: JournalStore, owner: str, trades: list[Trade]) -> None:
    trades = sort_trades(trades)
    store.save(owner, trades)
    st.session_state["journal"] = (owner, trades)


# --- Affichage -------------------------------------------------------------------

# --- Mémoire du navigateur (cookies) : l'élève n'a rien à retaper à chaque visite ---------

COOKIE_CLASS = "ora_classe"  # code de la classe déjà donné sur cet appareil
COOKIE_JOURNAL = "ora_journal"  # code personnel du journal de cet appareil
COOKIE_MAX_AGE = 400 * 24 * 3600  # le maximum accepté par les navigateurs


def _cookie(name: str) -> str | None:
    try:
        return st.context.cookies.get(name)
    except Exception:
        return None


def _remember(name: str, value: str) -> None:
    """Retient un cookie à écrire dans le navigateur (écrit par write_cookies)."""
    st.session_state.setdefault("cookies_to_write", {})[name] = normalize_code(value)


def write_cookies() -> None:
    pending = st.session_state.pop("cookies_to_write", None)
    if not pending:
        return
    lines = "".join(
        f"window.parent.document.cookie='{name}={value}; max-age={COOKIE_MAX_AGE}; path=/; SameSite=Lax; Secure';"
        for name, value in pending.items()
    )
    components.html(f"<script>{lines}</script>", height=0)


def escape_md(text: str) -> str:
    """Texte tapé par un visiteur, affiché tel quel (pas de lien ni de mise en forme cachés)."""
    return re.sub(r"([\\`*_{}\[\]<>()#+!|$~])", r"\\\1", str(text)[:120])


def class_fingerprint(code: str) -> str:
    """Empreinte du code de la classe gardée dans le navigateur (le code lui-même n'y est pas écrit)."""
    return hashlib.sha256(f"lvlup-classe:{normalize_code(code)}".encode()).hexdigest()[:24].upper()


def display_code(owner: str) -> str:
    """ORA7K3PQ9XD → ORA-7K3P-Q9XD (plus facile à recopier)."""
    if len(owner) == 11 and owner.startswith("ORA"):
        return f"{owner[:3]}-{owner[3:7]}-{owner[7:]}"
    return owner


def class_access(intro: str) -> JournalStore | None:
    """Espaces élèves : demande le code de la classe (une fois par visite).

    Renvoie le stockage si le code a été donné, sinon None (le bon message est affiché).
    """
    store = journal_store()
    if store is None:
        st.info("L'espace élèves est en cours de mise en place. Il sera bientôt accessible.")
        return None
    if not st.session_state.get("class_ok"):
        remembered = _cookie(COOKIE_CLASS)
        if remembered and remembered == class_fingerprint(_class_code(store, id(store))):
            st.session_state["class_ok"] = True  # code déjà donné sur cet appareil
    if st.session_state.get("class_ok"):
        write_cookies()
        return store
    st.markdown(intro)
    with st.form("code_classe"):
        typed = st.text_input("Code de la classe", placeholder="Donné par Lani (groupe Telegram)")
        submitted = st.form_submit_button("Entrer", type="primary")
    if not submitted:
        return None
    wait = security.wait_seconds()
    if wait:
        st.error(security.wait_message(wait))
        return None
    expected = _class_code(store, id(store))
    if normalize_code(typed) != normalize_code(expected):
        _class_code.clear()  # le code a peut-être été changé dans la feuille
        expected = _class_code(store, id(store))
    if typed.strip() and normalize_code(typed) == normalize_code(expected):
        st.session_state["class_ok"] = True
        _remember(COOKIE_CLASS, class_fingerprint(expected))
        security.record_success()
        st.rerun()
    security.record_failure()
    st.error("Code incorrect. Vérifie le code de la classe donné par Lani.")
    return None


def personal_access(store: JournalStore) -> str:
    """Journal de cet appareil : retrouvé grâce au navigateur, sinon créé tout de suite.

    Le code personnel (identifiant anonyme du journal) est retenu par le navigateur ; l'élève
    le retrouve dans « Mon code de secours » pour ouvrir son journal sur un autre appareil.
    Rien n'est écrit dans la feuille avant la première opération.
    """
    owner = st.session_state.get("journal_owner")
    if not owner:
        owner = normalize_code(_cookie(COOKIE_JOURNAL) or "")
        if not owner:
            owner = normalize_code(new_code("ORA"))
            _remember(COOKIE_JOURNAL, owner)
        st.session_state["journal_owner"] = owner
    write_cookies()
    return owner


def _switch_journal(store: JournalStore) -> None:
    wait = security.wait_seconds()
    if wait:
        st.session_state["backup_message"] = ("error", security.wait_message(wait))
        return
    code = normalize_code(st.session_state.get("backup_code_input", ""))
    if code and (store.has_journal(code) or store.has_progress(code)):
        security.record_success()
        st.session_state["journal_owner"] = code
        st.session_state.pop("journal", None)
        st.session_state.pop("bootcamp_watched", None)
        _remember(COOKIE_JOURNAL, code)
        st.session_state["backup_message"] = ("success", "Ton journal est ouvert sur cet appareil.")
    else:
        security.record_failure()
        st.session_state["backup_message"] = (
            "error",
            "Aucun journal ne correspond à ce code. Vérifie-le (tirets et majuscules ne comptent pas).",
        )


def render_backup(store: JournalStore, owner: str) -> None:
    with st.expander("Mon code de secours (pour un autre téléphone ou ordinateur)"):
        st.markdown(
            "Cet appareil se souvient de ton journal et des vidéos du Bootcamp que tu as vues. Pour les retrouver ailleurs (ou après avoir "
            "effacé les données du navigateur), il te faudra ce code. **Note-le et garde-le pour toi.**"
        )
        st.code(display_code(owner), language=None)
        st.markdown("**Ouvrir mon journal sur cet appareil avec un code de secours :**")
        with st.form("code_secours"):
            st.text_input("Code de secours", key="backup_code_input", placeholder="ex. ORA-7K3P-Q9XD")
            st.form_submit_button("Ouvrir ce journal", on_click=_switch_journal, args=(store,))
        message = st.session_state.pop("backup_message", None)
        if message:
            (st.success if message[0] == "success" else st.error)(message[1])


def render_journal_page(
    resolve: Callable[[str], tuple[str | None, list]],
    grade_of: Callable[[str], tuple[str | None, str | None]],
    render_choices: Callable[..., None],
) -> None:
    """resolve(texte) -> (symbole, choix) ; grade_of(symbole) -> (note, nom de la société)."""
    st.subheader("Mon journal d'investissement")
    store = class_access(
        "Note tes achats et tes ventes, suis tes gains et l'évolution de la note "
        "ORA SCORE de tes actions. Espace réservé aux élèves : entre le code de la classe."
    )
    if store is None:
        return
    owner = personal_access(store)

    try:
        trades = _load(store, owner)
    except JournalError as exc:
        st.error(str(exc))
        return

    st.markdown(f"<div class='sg-disclaimer'>{PRIVACY_NOTE}</div>", unsafe_allow_html=True)
    render_backup(store, owner)

    follow, add, history = st.tabs(["Mon suivi", "Ajouter une opération", "Historique"])
    with follow:
        render_follow_up(trades, grade_of)
    with add:
        render_add_form(store, owner, trades, resolve, grade_of, render_choices)
    with history:
        render_history(store, owner, trades)


def render_follow_up(trades: list[Trade], grade_of: Callable[[str], tuple[str | None, str | None]]) -> None:
    if not trades:
        st.info("Aucune opération pour l'instant : ajoute ton premier achat dans « Ajouter une opération ».")
        return
    try:
        book = positions(trades)
    except JournalError as exc:
        st.error(f"Ton historique contient une incohérence : {exc} Corrige-la dans « Historique ».")
        return

    with st.spinner("Chargement des cours…"):
        prefetch(quote, grade_of, tickers=[p.ticker for p in book.values() if p.is_open])
    rows, totals = [], {}
    for pos in book.values():
        total = totals.setdefault(pos.currency, {"cost": 0.0, "value": 0.0, "realized": 0.0, "complete": True})
        total["realized"] += pos.realized
        if not pos.is_open:
            continue
        price, _ = quote(pos.ticker)
        value = price * pos.quantity if price is not None else None
        gain = value - pos.cost if value is not None else None
        grade_now, _ = grade_of(pos.ticker)
        total["cost"] += pos.cost
        if value is None:
            total["complete"] = False
        else:
            total["value"] += value
        rows.append(
            {
                "Action": f"{pos.name} ({pos.ticker})",
                "Quantité": format_quantity(pos.quantity),
                "Prix moyen d'achat": format_money(pos.average_price, pos.currency),
                "Cours actuel": format_money(price, pos.currency),
                "Valeur": format_money(value, pos.currency),
                "Plus/moins-value": format_money(gain, pos.currency, signed=True),
                "En %": f"{gain / pos.cost * 100:+.1f} %".replace(".", ",") if gain is not None and pos.cost else "—",
                "Note à l'achat → aujourd'hui": f"{pos.first_grade or '?'} → {grade_now or '?'}",
            }
        )

    for currency, total in totals.items():
        cols = st.columns(3)
        gain = total["value"] - total["cost"] if total["complete"] else None
        pct = gain / total["cost"] * 100 if gain is not None and total["cost"] else None
        cols[0].metric(f"Valeur actuelle ({currency})", format_money(total["value"], currency) if total["complete"] else "—")
        cols[1].metric(
            "Plus/moins-value latente",
            format_money(gain, currency, signed=True),
            delta=f"{pct:+.1f} %".replace(".", ",") if pct is not None else None,
        )
        cols[2].metric("Gains réalisés (ventes)", format_money(total["realized"], currency, signed=True))
    if len(totals) > 1:
        st.caption("Les totaux sont séparés par devise : ils ne sont pas convertis entre eux.")

    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption(
            "Cours Yahoo Finance (mis à jour toutes les 15 min). Prix moyen d'achat frais inclus. "
            "Une note qui baisse depuis l'achat est un signal à analyser, pas une consigne de vente."
        )
    else:
        st.caption("Toutes tes positions sont vendues.")
    render_my_charts(trades, book)


def latest_charts(trades: list[Trade], book: dict) -> list[tuple[str, str]]:
    """Dernier graphique de chaque position encore détenue : [(nom affiché, lien)]."""
    charts: dict[str, str] = {}
    for t in sort_trades(trades):
        if t.chart:
            charts[t.ticker] = t.chart
    return [
        (f"{book[ticker].name} ({ticker})", link)
        for ticker, link in charts.items()
        if ticker in book and book[ticker].is_open
    ]


def render_my_charts(trades: list[Trade], book: dict) -> None:
    charts = latest_charts(trades, book)
    if not charts:
        st.caption("Astuce : ajoute le lien de ton graphique TradingView à une opération pour le retrouver ici.")
        return
    st.markdown("<div class='sg-section'>Mes graphiques</div>", unsafe_allow_html=True)
    for label, link in charts:
        with st.expander(f"Voir mon graphique · {label}"):
            image = tradingview_image(link)
            if image:
                st.image(image, width="stretch")
            st.markdown(
                f"<div class='sg-hint'><a href='{html.escape(link, quote=True)}' target='_blank'>"
                "Ouvrir le graphique ↗</a></div>",
                unsafe_allow_html=True,
            )


def _pick(symbol: str) -> None:
    st.session_state["journal_symbol"] = symbol
    st.session_state.pop("journal_choices", None)


def _search(resolve: Callable[[str], tuple[str | None, list]]) -> None:
    query = st.session_state.get("journal_query", "").strip()
    st.session_state.pop("journal_choices", None)
    st.session_state.pop("journal_symbol", None)
    st.session_state.pop("journal_not_found", None)
    if not query:
        return
    symbol, choices = resolve(query)
    if symbol:
        st.session_state["journal_symbol"] = symbol
    elif choices:
        st.session_state["journal_choices"] = (query, choices)
    else:
        st.session_state["journal_not_found"] = query


def render_add_form(
    store: JournalStore,
    owner: str,
    trades: list[Trade],
    resolve: Callable[[str], tuple[str | None, list]],
    grade_of: Callable[[str], tuple[str | None, str | None]],
    render_choices: Callable[..., None],
) -> None:
    with st.form("journal_recherche"):
        st.text_input("Action (nom ou symbole)", key="journal_query", placeholder="ex. Netflix, AAPL, MC.PA")
        st.form_submit_button("Rechercher", on_click=_search, args=(resolve,))
    if st.session_state.get("journal_choices"):
        render_choices(*st.session_state["journal_choices"], on_choose=_pick, key_prefix="journal")
        return
    if st.session_state.get("journal_not_found"):
        st.warning(f"Aucune société trouvée pour « {escape_md(st.session_state['journal_not_found'])} ».")
        return
    symbol = st.session_state.get("journal_symbol")
    if not symbol:
        return

    price, currency = quote(symbol)
    grade, name = grade_of(symbol)
    name = name or symbol
    st.markdown(
        f"**{name}** ({symbol}) · note ORA SCORE aujourd'hui : **{grade or 'indisponible'}** · "
        f"cours : {format_money(price, currency)}"
    )
    with st.form("journal_operation", clear_on_submit=True):
        c1, c2 = st.columns(2)
        when = c1.date_input("Date", value=date.today(), max_value=date.today(), format="DD/MM/YYYY")
        side = c2.radio("Opération", [BUY, SELL], horizontal=True)
        c3, c4 = st.columns(2)
        quantity = c3.number_input("Quantité", min_value=0.0, value=0.0, step=1.0, format="%.4f")
        unit_price = c4.number_input(
            f"Prix unitaire ({currency or 'devise'})", min_value=0.0, value=float(price or 0.0), format="%.4f"
        )
        c5, c6 = st.columns(2)
        fees = c5.number_input("Frais (courtage)", min_value=0.0, value=0.0, format="%.2f")
        devise = c6.text_input("Devise", value=currency or "USD", max_chars=3)
        reason = st.text_area(
            "Pourquoi cette opération ?",
            max_chars=MAX_REASON,
            placeholder="ex. CA et Free Cash Flow en hausse depuis 3 ans, note A ; je vise le long terme.",
        )
        chart = st.text_input(
            "Lien de mon graphique TradingView (facultatif)",
            placeholder="https://www.tradingview.com/x/…/",
            help="Sur TradingView : icône appareil photo → « Copier le lien ». Un lien vers une image marche aussi.",
        )
        submitted = st.form_submit_button("Enregistrer l'opération", type="primary")
    if not submitted:
        return
    try:
        chart_link = clean_chart_link(chart)
    except JournalError as exc:
        st.error(str(exc))
        return
    trade = Trade(
        date=when,
        ticker=symbol,
        name=name,
        side=side,
        quantity=float(quantity),
        price=float(unit_price),
        fees=float(fees),
        currency=(devise or currency or "USD").upper(),
        reason=reason.strip(),
        grade=grade,
        chart=chart_link,
    )
    try:
        check_trade(trades, trade)
        _save(store, owner, [*trades, trade])
    except JournalError as exc:
        st.error(str(exc))
        return
    st.success(f"{side} de {format_quantity(trade.quantity)} {symbol} enregistré(e).")


def history_frame(trades: list[Trade]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Date": t.date,
                "Action": f"{t.name} ({t.ticker})",
                "Opération": t.side,
                "Quantité": t.quantity,
                "Prix unitaire": t.price,
                "Frais": t.fees,
                "Devise": t.currency,
                "Note à la saisie": t.grade or "",
                "Pourquoi": t.reason,
                "Graphique": t.chart,
            }
            for t in sort_trades(trades)
        ]
    )


def _safe_cell(value):
    """Texte commençant par = + - @ : préfixé d'une apostrophe pour qu'Excel ne l'exécute pas
    comme une formule (protection contre l'injection de formules)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def excel_export(trades: list[Trade]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        history_frame(trades).map(_safe_cell).to_excel(writer, sheet_name="Opérations", index=False)
        try:
            book = positions(trades)
            pd.DataFrame(
                [
                    {
                        "Action": f"{p.name} ({p.ticker})",
                        "Quantité": p.quantity,
                        "Prix moyen d'achat": p.average_price,
                        "Coût": p.cost,
                        "Gains réalisés": p.realized,
                        "Devise": p.currency,
                    }
                    for p in book.values()
                ]
            ).to_excel(writer, sheet_name="Positions", index=False)
        except JournalError:
            pass
    return buffer.getvalue()


def render_history(store: JournalStore, owner: str, trades: list[Trade]) -> None:
    if not trades:
        st.info("Ton historique est vide.")
        return
    ordered = sort_trades(trades)
    frame = history_frame(ordered)
    frame.insert(0, "Supprimer", False)
    edited = st.data_editor(
        frame,
        hide_index=True,
        width="stretch",
        key="journal_editor",
        disabled=["Action", "Opération", "Devise", "Note à la saisie"],
        column_config={
            "Supprimer": st.column_config.CheckboxColumn("Supprimer", width="small"),
            "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
            "Quantité": st.column_config.NumberColumn("Quantité", min_value=0.0, format="localized"),
            "Prix unitaire": st.column_config.NumberColumn("Prix unitaire", min_value=0.0, format="localized"),
            "Frais": st.column_config.NumberColumn("Frais", min_value=0.0, format="localized"),
            "Pourquoi": st.column_config.TextColumn("Pourquoi", width="large"),
            "Graphique": st.column_config.LinkColumn(
                "Graphique", help="Lien TradingView (facultatif)", display_text="Voir ↗", width="small"
            ),
        },
    )
    left, right = st.columns(2)
    if left.button("Enregistrer les modifications", type="primary", width="stretch"):
        try:
            updated = []
            for trade, (_, row) in zip(ordered, edited.iterrows()):
                if row["Supprimer"]:
                    continue
                link = row["Graphique"]
                updated.append(
                    replace(
                        trade,
                        date=pd.Timestamp(row["Date"]).date(),
                        quantity=float(row["Quantité"]),
                        price=float(row["Prix unitaire"]),
                        fees=float(row["Frais"] or 0.0),
                        reason=str(row["Pourquoi"] or "").strip(),
                        chart=clean_chart_link("" if link is None or pd.isna(link) else str(link)),
                    )
                )
            if any(t.quantity <= 0 or t.price <= 0 for t in updated):
                raise JournalError("Quantités et prix doivent être supérieurs à 0.")
            check_journal_size(updated)
            positions(updated)
            _save(store, owner, updated)
        except JournalError as exc:
            st.error(f"Modifications non enregistrées : {exc}")
        else:
            st.session_state.pop("journal_editor", None)
            st.success("Historique mis à jour.")
            st.rerun()
    right.download_button(
        "Télécharger en Excel",
        data=excel_export(ordered),
        file_name=f"journal-lvlup-invest-{date.today():%Y-%m-%d}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    st.caption("Coche « Supprimer » ou modifie une cellule, puis clique sur « Enregistrer les modifications ».")
