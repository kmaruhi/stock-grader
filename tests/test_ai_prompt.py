"""Consigne à copier dans un assistant IA (aucun appel réseau, aucune IA appelée)."""

from dataclasses import replace
from datetime import date

from stock_grader.ai_prompt import comparison_prompt, fcf_margin, format_percent, revenue_growth, single_prompt
from stock_grader.grading import grade

from helpers import data, metric

TODAY = date(2026, 11, 26)

UBER = replace(
    data(
        metric(56.53e9, {2021: None, 2022: 31.88e9, 2025: 52.02e9}),
        metric(10.42e9, {2022: 0.39e9, 2025: 9.76e9}),
        ticker="UBER",
    ),
    company_name="Uber Technologies, Inc.",
)
LYFT = replace(
    data(metric(6.91e9, {2022: 4.10e9, 2025: 6.32e9}), metric(1.13e9, {2022: -0.35e9, 2025: 1.12e9}), ticker="LYFT"),
    company_name="Lyft, Inc.",
)


def test_derived_figures():
    assert round(revenue_growth(UBER), 3) == 0.773
    assert round(fcf_margin(LYFT), 3) == 0.164
    assert format_percent(0.773, signed=True) == "+77,3 %"
    assert format_percent(-0.05, signed=True) == "-5,0 %"
    assert format_percent(None) == "—"


def test_growth_undefined_without_positive_oldest_revenue():
    no_history = data(metric(10.0, {}), metric(1.0, {}))
    assert revenue_growth(no_history) is None
    assert fcf_margin(data(metric(None, {}), metric(1.0, {}))) is None


def test_single_prompt_contains_grade_figures_and_rules():
    text = single_prompt(grade(UBER), UBER, TODAY)
    assert text.startswith("Tu es un professeur de finance bienveillant.")
    assert "le 26/11/2026" in text
    assert "Uber Technologies, Inc. (UBER)" in text
    assert "Note ORA SCORE : A — 5 critères validés sur 5" in text
    assert "Devise des montants : USD" in text
    assert "2022 : 31,88 Md ; 2025 : 52,02 Md" in text  # années vides omises
    assert "1. Chiffre d'affaires en hausse (global) : Oui (56,53 Md vs 31,88 Md ;" in text
    assert "3. Free Cash Flow positif : Oui (10,42 Md ; FCF TTM au 30/06/2025)" in text
    assert "Ne donne aucun conseil d'achat ou de vente." in text


def test_comparison_prompt_has_both_companies():
    text = comparison_prompt((grade(UBER), UBER), (grade(LYFT), LYFT), TODAY)
    assert "Entreprise 1 : Uber Technologies, Inc. (UBER)" in text
    assert "Entreprise 2 : Lyft, Inc. (LYFT)" in text
    assert "pas leurs comptes dans la même devise" not in text


def test_comparison_prompt_warns_about_different_currencies():
    on = replace(LYFT, ticker="ONON", currency="CHF")
    text = comparison_prompt((grade(UBER), UBER), (grade(on), on), TODAY)
    assert "ne publient pas leurs comptes dans la même devise" in text
