"""Les 6 analyses de la base Notion de Lani (30/11/2026), au format de l'API Notion."""

ROWS = [
    # ticker, entreprise, statut, secteur, horizon, note, date, entrée min, entrée max, TP1, TP2, TP3, graphique
    ("TEM", "Tempus AI", "TP2 atteint", "Tech", "Moyen terme (quelques mois)", "B", "2026-06-25", 50, 40, 67, 85, 105, "BO02LEap"),
    ("GRAB", "Grab", "Position ouverte", "Consommation", "Moyen terme (quelques mois)", "D", "2026-05-29", 3.4, 2.5, 5, 6.5, 10, "cnKpHS6X"),
    ("CRCL", "Circle Internet Group", "Position ouverte", "Finance", "Long terme", "A", "2026-07-02", 73, 65, 105, 158, 212, "467cpQMQ"),
    ("HOOD", "Roinhood Markets", "TP2 atteint", "Finance", "Moyen terme (quelques mois)", "B", "2026-03-18", 79, 70, 96, 115, 155, "TDqGfipv"),
    ("GFI", "Gold Fields Limited", "Position ouverte", "Matières premières", "Moyen terme (quelques mois)", "A", "2026-10-15", 43, 25, 44, 50, 55, "s0bfkmta"),
    ("PGNY", "Progyny", "En attente d'entrée", "Santé", "Moyen terme (quelques mois)", "B", "2026-10-15", 27, 20, 36, 45, 54, "CKarldIq"),
]


def _text(kind, value):
    return {"type": kind, kind: [{"type": "text", "plain_text": value, "text": {"content": value}}]}


def _select(value):
    return {"type": "select", "select": {"name": value} if value else None}


def _number(value):
    return {"type": "number", "number": value}


def api_pages():
    pages = []
    for i, (tick, name, status, sector, horizon, grade, day, e_min, e_max, tp1, tp2, tp3, snap) in enumerate(ROWS):
        pages.append(
            {
                "object": "page",
                "id": f"page-{i}",
                "url": f"https://www.notion.so/{tick}",
                "archived": False,
                "properties": {
                    "Ticker": _text("title", tick),
                    "Entreprise": _text("rich_text", name),
                    "Statut": _select(status),
                    "Secteur": _select(sector),
                    "Horizon": _select(horizon),
                    "Note (A–F)": _select(grade),
                    "Date de publication": {"type": "date", "date": {"start": day, "end": None}},
                    "Entrée min": _number(e_min),
                    "Entrée max": _number(e_max),
                    "TP1": _number(tp1),
                    "TP2": _number(tp2),
                    "TP3": _number(tp3),
                    "Stop / Invalidation": _number(None),
                    "Graphique": {
                        "type": "files",
                        "files": [{"name": "chart", "type": "external", "external": {"url": f"https://www.tradingview.com/x/{snap}/"}}],
                    },
                    "Zone d'entrée": {"type": "formula", "formula": {"type": "string", "string": f"{e_max}–{e_min}"}},
                },
            }
        )
    return pages
