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
