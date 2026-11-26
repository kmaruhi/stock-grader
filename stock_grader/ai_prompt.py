"""Texte à copier dans un assistant IA gratuit (Claude.ai, ChatGPT…).

Le site n'appelle aucune IA : il prépare une consigne en français contenant la note
et les chiffres Yahoo Finance, que l'élève colle lui-même dans l'assistant de son choix.
"""

from __future__ import annotations

from datetime import date

from .grading import Answer, GradeResult
from .models import FinancialData, MetricHistory
from .report import SHORT_TITLES, compared_periods, criteria_text, format_amount, grade_title

APP_NAME = "ORA SCORE"

_ANSWERS = {Answer.YES: "Oui", Answer.NO: "Non", Answer.NA: "N/A (donnée manquante)"}

_RULES = """Règles :
- Explique simplement chaque terme technique (TTM, chiffre d'affaires, Free Cash Flow…).
- Appuie-toi d'abord sur les chiffres fournis. Si tu ajoutes des informations extérieures \
(actualité, secteur, concurrence), signale-le clairement et précise qu'elles sont à vérifier.
- Ne donne aucun conseil d'achat ou de vente."""


def _amount(value: float | None) -> str:
    return "indisponible" if value is None else format_amount(value)


def _history(label: str, metric: MetricHistory) -> str:
    years = " ; ".join(f"{p.fiscal_year} : {_amount(p.value)}" for p in metric.annual_with_data())
    ttm = (
        f"TTM au {metric.ttm.period_end:%d/%m/%Y} : {_amount(metric.ttm.value)}"
        if metric.ttm is not None and metric.ttm.has_value
        else "TTM indisponible"
    )
    return f"- {label} : {ttm} ; exercices annuels : {years or 'aucun'}"


def revenue_growth(data: FinancialData) -> float | None:
    """Croissance du CA entre le plus ancien exercice et le TTM (ex. 0,63 = +63 %)."""
    oldest, ttm = data.revenue.oldest_annual(), data.revenue.ttm
    if oldest is None or ttm is None or not ttm.has_value or not oldest.value or oldest.value <= 0:
        return None
    return ttm.value / oldest.value - 1  # type: ignore[operator]


def fcf_margin(data: FinancialData) -> float | None:
    """Part du chiffre d'affaires transformée en Free Cash Flow sur les 12 derniers mois."""
    rev, fcf = data.revenue.ttm, data.free_cash_flow.ttm
    if rev is None or fcf is None or not rev.has_value or not fcf.has_value or not rev.value:
        return None
    return fcf.value / rev.value  # type: ignore[operator]


def format_percent(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{value * 100:.1f}".replace(".", ",") + " %"
    return f"+{text}" if signed and value > 0 else text


def stock_block(result: GradeResult, data: FinancialData) -> str:
    """Résumé chiffré d'une action, repris tel quel dans la consigne."""
    name = f"{data.company_name} ({data.ticker})" if data.company_name else data.ticker
    lines = [
        f"{name}",
        f"- Note {APP_NAME} : {grade_title(result)} — {criteria_text(result.yes_count, result.answered_count)}",
        f"- Devise des montants : {data.currency or 'non précisée'} (Md = milliard, M = million)",
        _history("Chiffre d'affaires", data.revenue),
        _history("Free Cash Flow", data.free_cash_flow),
        f"- Croissance du chiffre d'affaires depuis le plus ancien exercice : "
        f"{format_percent(revenue_growth(data), signed=True)}",
        f"- Marge de Free Cash Flow (FCF / chiffre d'affaires, 12 derniers mois) : "
        f"{format_percent(fcf_margin(data))}",
        "- Les 5 questions de la note :",
    ]
    for q in result.questions:
        values = _amount(q.left.value) + ("" if q.right.kind == "constant" else f" vs {_amount(q.right.value)}")
        lines.append(
            f"  {q.number}. {SHORT_TITLES[q.number]} : {_ANSWERS[q.answer]} "
            f"({values} ; {compared_periods(q, data)})"
        )
    return "\n".join(lines)


def single_prompt(result: GradeResult, data: FinancialData, today: date) -> str:
    return f"""Tu es un professeur de finance bienveillant. Tes élèves débutent en analyse financière.

Analyse la santé financière de l'entreprise ci-dessous à partir des données fournies \
(source : Yahoo Finance, via l'outil pédagogique {APP_NAME}, le {today:%d/%m/%Y}). \
La note va de A (5 critères validés sur 5) à F (0 ou 1 critère) ; TTM = les 12 derniers mois publiés.

{stock_block(result, data)}

Réponds en français, en 5 parties courtes :
1. Résumé en 3 phrases.
2. Points forts, chiffres à l'appui.
3. Points de vigilance.
4. Ce que cette note ne mesure pas (par exemple la rentabilité, la dette, la valorisation, \
la concurrence) et pourquoi c'est important.
5. Trois questions à se poser avant d'aller plus loin.

{_RULES}"""


def comparison_prompt(
    first: tuple[GradeResult, FinancialData], second: tuple[GradeResult, FinancialData], today: date
) -> str:
    currencies = {first[1].currency, second[1].currency}
    currency_note = (
        "\nAttention : les deux entreprises ne publient pas leurs comptes dans la même devise ; "
        "compare surtout les évolutions et les pourcentages.\n"
        if len(currencies) > 1
        else ""
    )
    return f"""Tu es un professeur de finance bienveillant. Tes élèves débutent en analyse financière.

Compare la santé financière des deux entreprises ci-dessous à partir des données fournies \
(source : Yahoo Finance, via l'outil pédagogique {APP_NAME}, le {today:%d/%m/%Y}). \
La note va de A (5 critères validés sur 5) à F (0 ou 1 critère) ; TTM = les 12 derniers mois publiés.
{currency_note}
Entreprise 1 : {stock_block(*first)}

Entreprise 2 : {stock_block(*second)}

Réponds en français, en 5 parties courtes :
1. Résumé comparatif en 3 phrases.
2. Un tableau comparant les chiffres clés (taille, croissance du chiffre d'affaires, \
Free Cash Flow, marge de Free Cash Flow, note).
3. Les forces et les faiblesses de chacune, chiffres à l'appui.
4. Ce que ces notes ne mesurent pas (par exemple la rentabilité, la dette, la valorisation, \
la position concurrentielle) et pourquoi c'est important pour comparer.
5. Trois questions à se poser avant d'aller plus loin.

{_RULES}"""
