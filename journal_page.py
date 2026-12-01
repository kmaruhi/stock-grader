"""Page « Mon journal » : espace élèves avec connexion Google (st.login).

Chaque élève ne voit que son propre journal ; il est stocké chiffré dans une feuille
Google (voir stock_grader/journal_store.py). Sans configuration (« Secrets » Streamlit),
la page indique simplement que l'espace est en cours de mise en place.
"""

from __future__ import annotations

import io
import json
from dataclasses import replace
from datetime import date
from typing import Any, Callable

import pandas as pd
import streamlit as st

from parallel import prefetch
from stock_grader.journal import (
    BUY,
    SELL,
    JournalCipher,
    JournalError,
    Trade,
    check_trade,
    format_money,
    format_quantity,
    positions,
    sort_trades,
)
from stock_grader.journal_store import JournalStore, SheetStore, email_allowed
from stock_grader.sources import DataSourceError
from stock_grader.sources.yahoo import YFinanceDataSource

PRIVACY_NOTE = (
    "Ton journal est personnel : il est chiffré et seul(e) toi peux le lire sur ce site. "
    "C'est un outil de suivi, pas un conseil en investissement. "
    "N'indique jamais de numéro de compte bancaire ou de courtier."
)


# --- Configuration (Secrets Streamlit) et connexion --------------------------------

def _secret_section(name: str) -> dict[str, Any] | None:
    try:
        section = st.secrets.get(name)
    except Exception:  # pas de fichier de secrets
        return None
    return dict(section) if section else None


def login_configured() -> bool:
    auth = _secret_section("auth")
    return bool(auth and auth.get("client_id") and auth.get("client_secret"))


def current_email() -> str | None:
    try:
        if st.user.is_logged_in:
            return str(st.user.email or "").strip().lower() or None
    except Exception:
        pass
    return None


def login() -> None:
    st.login()


def logout() -> None:
    st.session_state.pop("journal", None)
    st.logout()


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
def _allowed(_store: JournalStore, store_id: int) -> set[str]:
    # Relu toutes les minutes : une adresse ajoutée dans la feuille est prise en compte vite.
    return _store.allowed()


@st.cache_data(ttl=15 * 60, show_spinner=False)
def quote(ticker: str) -> tuple[float | None, str | None]:
    try:
        return YFinanceDataSource().quote(ticker)
    except DataSourceError:
        return None, None


# --- Données du journal (session) -------------------------------------------------

def _load(store: JournalStore, email: str) -> list[Trade]:
    cached = st.session_state.get("journal")
    if cached and cached[0] == email:
        return cached[1]
    trades = store.load(email)
    st.session_state["journal"] = (email, trades)
    return trades


def _save(store: JournalStore, email: str, trades: list[Trade]) -> None:
    trades = sort_trades(trades)
    store.save(email, trades)
    st.session_state["journal"] = (email, trades)


# --- Affichage -------------------------------------------------------------------

def student_access(intro: str) -> tuple[JournalStore, str] | None:
    """Contrôle d'accès commun aux espaces élèves : (stockage, e-mail) ou None.

    Affiche le bon message : espace pas encore configuré, bouton de connexion Google,
    ou adresse absente de la liste « Eleves_autorises ».
    """
    store = journal_store()
    if store is None or not login_configured():
        st.info(
            "L'espace élèves est en cours de mise en place. Il sera bientôt accessible "
            "avec ton compte Google."
        )
        return None
    email = current_email()
    if not email:
        st.markdown(intro)
        st.button("Se connecter avec Google", type="primary", on_click=login, key=f"login_{abs(hash(intro))}")
        return None
    if not email_allowed(email, _allowed(store, id(store))):
        st.warning(
            f"Accès réservé aux élèves inscrits : l'adresse {email} n'est pas sur la liste. "
            "Demande à ton enseignante de l'ajouter, puis reconnecte-toi."
        )
        st.button("Se déconnecter", on_click=logout, key=f"logout_{abs(hash(intro))}")
        return None
    return store, email


def render_journal_page(
    resolve: Callable[[str], tuple[str | None, list]],
    grade_of: Callable[[str], tuple[str | None, str | None]],
    render_choices: Callable[..., None],
) -> None:
    """resolve(texte) -> (symbole, choix) ; grade_of(symbole) -> (note, nom de la société)."""
    st.subheader("Mon journal d'investissement")
    access = student_access(
        "Note tes achats et tes ventes, suis tes gains et l'évolution de la note "
        "ORA SCORE de tes actions. Espace réservé aux élèves."
    )
    if access is None:
        return
    store, email = access

    try:
        trades = _load(store, email)
    except JournalError as exc:
        st.error(str(exc))
        return

    who, out = st.columns([3, 1.4], vertical_alignment="center")
    who.caption(f"Connecté(e) : {email}")
    out.button("Se déconnecter", on_click=logout, width="stretch")
    st.markdown(f"<div class='sg-disclaimer'>{PRIVACY_NOTE}</div>", unsafe_allow_html=True)

    follow, add, history = st.tabs(["Mon suivi", "Ajouter une opération", "Historique"])
    with follow:
        render_follow_up(trades, grade_of)
    with add:
        render_add_form(store, email, trades, resolve, grade_of, render_choices)
    with history:
        render_history(store, email, trades)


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
    email: str,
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
        st.warning(f"Aucune société trouvée pour « {st.session_state['journal_not_found']} ».")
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
            placeholder="ex. CA et Free Cash Flow en hausse depuis 3 ans, note A ; je vise le long terme.",
        )
        submitted = st.form_submit_button("Enregistrer l'opération", type="primary")
    if not submitted:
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
    )
    try:
        check_trade(trades, trade)
        _save(store, email, [*trades, trade])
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
            }
            for t in sort_trades(trades)
        ]
    )


def excel_export(trades: list[Trade]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        history_frame(trades).to_excel(writer, sheet_name="Opérations", index=False)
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


def render_history(store: JournalStore, email: str, trades: list[Trade]) -> None:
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
        },
    )
    left, right = st.columns(2)
    if left.button("Enregistrer les modifications", type="primary", width="stretch"):
        updated = []
        for trade, (_, row) in zip(ordered, edited.iterrows()):
            if row["Supprimer"]:
                continue
            updated.append(
                replace(
                    trade,
                    date=pd.Timestamp(row["Date"]).date(),
                    quantity=float(row["Quantité"]),
                    price=float(row["Prix unitaire"]),
                    fees=float(row["Frais"] or 0.0),
                    reason=str(row["Pourquoi"] or "").strip(),
                )
            )
        try:
            if any(t.quantity <= 0 or t.price <= 0 for t in updated):
                raise JournalError("Quantités et prix doivent être supérieurs à 0.")
            positions(updated)
            _save(store, email, updated)
        except JournalError as exc:
            st.error(f"Modifications non enregistrées : {exc}")
        else:
            st.session_state.pop("journal_editor", None)
            st.success("Historique mis à jour.")
            st.rerun()
    right.download_button(
        "Télécharger en Excel",
        data=excel_export(ordered),
        file_name=f"journal-ora-score-{date.today():%Y-%m-%d}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    st.caption("Coche « Supprimer » ou modifie une cellule, puis clique sur « Enregistrer les modifications ».")
