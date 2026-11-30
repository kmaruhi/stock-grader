"""Graphiques « Évolution » : chiffre d'affaires et Free Cash Flow par exercice + TTM.

Un graphique par indicateur (jamais deux échelles sur un même graphique). Couleurs
validées pour le daltonisme et le contraste, en thème clair et sombre.
Utilisé uniquement par le site (altair est fourni avec Streamlit).
"""

from __future__ import annotations

import altair as alt
import pandas as pd

from .models import MetricHistory
from .report import format_amount

# Couleur de chaque indicateur, par thème (vert forêt / bronze de la marque, plus saturés
# pour des barres lisibles ; paires vérifiées : contraste, daltonisme, distinction).
SERIES_COLORS = {
    "light": {"revenue": "#1c7346", "fcf": "#d29a45"},
    "dark": {"revenue": "#4cb37d", "fcf": "#b5652a"},
}
TEXT_COLORS = {"light": "#3a2e2a", "dark": "#ece6dc"}
GRID_COLORS = {"light": "rgba(58,46,42,.10)", "dark": "rgba(236,230,220,.10)"}

TTM_LABEL = "TTM"


def unit_for(values: list[float]) -> tuple[float, str]:
    """Unité commune de l'axe : milliards (Md), millions (M) ou milliers (k)."""
    biggest = max((abs(v) for v in values), default=0.0)
    for divisor, suffix in ((1e9, "Md"), (1e6, "M"), (1e3, "k")):
        if biggest >= divisor:
            return divisor, suffix
    return 1.0, ""


def chart_rows(metric: MetricHistory, currency_symbol: str | None) -> pd.DataFrame:
    """Une ligne par exercice renseigné (du plus ancien au plus récent), puis le TTM."""
    points = [(str(p.fiscal_year), p.value, "exercice") for p in metric.annual_with_data()]
    if metric.ttm is not None and metric.ttm.has_value:
        points.append((TTM_LABEL, metric.ttm.value, "ttm"))
    divisor, suffix = unit_for([v for _, v, _ in points])  # type: ignore[misc]
    return pd.DataFrame(
        {
            "periode": [label for label, _, _ in points],
            "valeur": [v / divisor for _, v, _ in points],  # type: ignore[operator]
            "montant": [format_amount(v, currency_symbol) for _, v, _ in points],  # type: ignore[arg-type]
            "type": [kind for _, _, kind in points],
            # Position du texte : au-dessus de la barre, ou de l'axe zéro pour une valeur négative.
            "position_texte": [max(v, 0) / divisor for _, v, _ in points],  # type: ignore[operator]
            "unite": [f"{suffix} {currency_symbol or ''}".strip()] * len(points),
        }
    )


def metric_chart(
    metric: MetricHistory, series: str, title: str, currency_symbol: str | None, theme: str = "light"
) -> alt.Chart | alt.LayerChart | None:
    """Barres par exercice + TTM (teinte atténuée, valeur affichée), ou None sans données."""
    rows = chart_rows(metric, currency_symbol)
    if rows.empty:
        return None
    color = SERIES_COLORS[theme][series]
    text = TEXT_COLORS[theme]
    order = list(rows["periode"])
    base = alt.Chart(rows).encode(
        x=alt.X("periode:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("valeur:Q", title=rows["unite"].iloc[0], axis=alt.Axis(tickCount=4, labelExpr="replace(format(datum.value, '~r'), '.', ',')")),
    )
    bars = base.mark_bar(color=color, cornerRadiusEnd=4, size=26).encode(
        opacity=alt.condition(alt.datum.type == "ttm", alt.value(0.6), alt.value(1.0)),
        tooltip=[alt.Tooltip("periode:N", title="Période"), alt.Tooltip("montant:N", title=title)],
    )
    # Seule valeur écrite sur le graphique : celle des 12 derniers mois (TTM).
    label = (
        base.transform_filter(alt.datum.type == "ttm")
        .mark_text(dy=-8, color=text, fontSize=11, baseline="bottom")
        .encode(text="montant:N", y=alt.Y("position_texte:Q"))
    )
    layers = [bars, label]
    if (rows["valeur"] < 0).any():
        layers.insert(0, alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=text, opacity=0.4).encode(y="y:Q"))
    return (
        alt.layer(*layers)
        .properties(height=190)
        .configure(background="transparent", font="Jost")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=text,
            titleColor=text,
            labelOpacity=0.75,
            titleOpacity=0.6,
            titleFontWeight="normal",
            labelFontSize=11,
            titleFontSize=11,
            gridColor=GRID_COLORS[theme],
            domain=False,
            ticks=False,
        )
        .configure_axisX(grid=False)
    )


# Niveaux d'une analyse : zone d'entrée (vert), objectifs (bronze), stop (rouge).
LEVEL_COLORS = {
    "light": {"price": "#3a2e2a", "entry": "#1c7346", "tp": "#a8823a", "stop": "#9b3f3f"},
    "dark": {"price": "#ece6dc", "entry": "#4cb37d", "tp": "#e0bd73", "stop": "#e08a8a"},
}


def analysis_chart(
    history: list, entry_zone: tuple[float, float] | None, targets: list, stop: float | None,
    currency_symbol: str = "$", theme: str = "light",
) -> alt.LayerChart | None:
    """Cours sur un an avec la zone d'entrée, les objectifs TP et le stop de l'analyse."""
    if not history:
        return None
    colors = LEVEL_COLORS[theme]
    text = TEXT_COLORS[theme]
    prices = pd.DataFrame(
        {
            "date": [pd.Timestamp(d) for d, _ in history],
            "cours": [p for _, p in history],
            "montant": [f"{p:,.2f}".replace(",", " ").replace(".", ",") + f" {currency_symbol}" for _, p in history],
        }
    )
    levels = [(name, value, "tp") for name, value in targets] + ([("Stop", stop, "stop")] if stop else [])
    values = list(prices["cours"]) + [v for _, v, _ in levels] + (list(entry_zone) if entry_zone else [])
    low, high = min(values), max(values)
    pad = (high - low) * 0.06 or high * 0.05
    y_scale = alt.Scale(domain=[max(0, low - pad), high + pad], nice=False)
    y_axis = alt.Axis(tickCount=5, labelExpr="replace(format(datum.value, '~r'), '.', ',')", title=currency_symbol)

    layers = []
    if entry_zone:
        zone = pd.DataFrame({"bas": [entry_zone[0]], "haut": [entry_zone[1]]})
        layers.append(
            alt.Chart(zone).mark_rect(color=colors["entry"], opacity=0.16).encode(
                y=alt.Y("bas:Q", scale=y_scale, axis=y_axis), y2="haut:Q"
            )
        )
    line = alt.Chart(prices).mark_line(color=colors["price"], strokeWidth=2).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %y", labelAngle=0, tickCount=6)),
        y=alt.Y("cours:Q", scale=y_scale, axis=y_axis),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%d/%m/%Y"), alt.Tooltip("montant:N", title="Cours")],
    )
    layers.append(line)
    if levels:
        frame = pd.DataFrame(
            {
                "niveau": [n for n, _, _ in levels],
                "valeur": [v for _, v, _ in levels],
                "type": [k for _, _, k in levels],
                "texte": [f"{n} {v:,.2f}".replace(",", " ").replace(".", ",") for n, v, _ in levels],
            }
        )
        color = alt.Color("type:N", scale=alt.Scale(domain=["tp", "stop"], range=[colors["tp"], colors["stop"]]), legend=None)
        layers.append(
            alt.Chart(frame).mark_rule(strokeDash=[4, 3], strokeWidth=1.5).encode(
                y=alt.Y("valeur:Q", scale=y_scale), color=color,
                tooltip=[alt.Tooltip("niveau:N", title="Niveau"), alt.Tooltip("texte:N", title="Valeur")],
            )
        )
        layers.append(
            alt.Chart(frame).mark_text(align="left", dx=4, dy=-6, fontSize=11).encode(
                x=alt.value(0), y=alt.Y("valeur:Q", scale=y_scale), text="texte:N", color=color
            )
        )
    return (
        alt.layer(*layers)
        .properties(height=240)
        .configure(background="transparent", font="Jost")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=text, titleColor=text, labelOpacity=0.75, titleOpacity=0.6, titleFontWeight="normal",
            labelFontSize=11, titleFontSize=11, gridColor=GRID_COLORS[theme], domain=False, ticks=False,
        )
        .configure_axisX(grid=False)
    )
