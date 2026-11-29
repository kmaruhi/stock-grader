"""Graphiques « Évolution » (données préparées et structure, sans affichage)."""

from stock_grader.charts import SERIES_COLORS, chart_rows, metric_chart, unit_for

from helpers import metric


def test_unit_follows_the_largest_amount():
    assert unit_for([56.5e9, 31.9e9]) == (1e9, "Md")
    assert unit_for([-352e6, 1.13e9]) == (1e9, "Md")
    assert unit_for([390e6, -20e6]) == (1e6, "M")
    assert unit_for([]) == (1.0, "")


def test_rows_skip_blank_years_and_end_with_ttm():
    rows = chart_rows(metric(6.91e9, {2021: None, 2022: 4.10e9, 2025: 6.32e9}), "$")
    assert list(rows["periode"]) == ["2022", "2025", "TTM"]
    assert list(rows["type"]) == ["exercice", "exercice", "ttm"]
    assert round(rows["valeur"].iloc[-1], 2) == 6.91
    assert rows["montant"].iloc[-1] == "6,91 Md $"
    assert rows["unite"].iloc[0] == "Md $"


def test_negative_values_get_a_zero_line_and_labels_stay_above_it():
    fcf = metric(-0.2e9, {2022: -0.35e9, 2025: 1.12e9})
    rows = chart_rows(fcf, "$")
    assert rows["position_texte"].iloc[-1] == 0  # TTM négatif : texte posé sur l'axe zéro
    spec = metric_chart(fcf, "fcf", "Free Cash Flow", "$", "dark").to_dict()
    assert any(layer["mark"]["type"] == "rule" for layer in spec["layer"])
    bars = next(layer for layer in spec["layer"] if layer["mark"]["type"] == "bar")
    assert bars["mark"]["color"] == SERIES_COLORS["dark"]["fcf"]


def test_no_data_gives_no_chart():
    assert metric_chart(metric(None, {2024: None}), "revenue", "Chiffre d'affaires", "$") is None
