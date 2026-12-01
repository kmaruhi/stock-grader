"""Chargement simultané de plusieurs actions (Yahoo répond en 2 à 4 s par action).

Les fonctions mises en cache par Streamlit (st.cache_data) peuvent être appelées depuis
ces fils d'exécution : on leur transmet le contexte de la page en cours.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable

MAX_WORKERS = 6  # assez pour une page d'analyses, sans surcharger Yahoo


def prefetch(*loaders: Callable[[str], object], tickers: Iterable[str]) -> None:
    """Appelle chaque fonction pour chaque action en parallèle, pour remplir le cache.

    Les erreurs sont ignorées ici : elles réapparaîtront (avec leur message) à l'affichage.
    """
    jobs = [(loader, ticker) for ticker in dict.fromkeys(tickers) for loader in loaders]
    if len(jobs) <= 1:
        return
    try:
        from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

        context = get_script_run_ctx()
    except Exception:  # hors de Streamlit (tests unitaires)
        add_script_run_ctx, context = None, None

    def run(job):
        loader, ticker = job
        try:
            loader(ticker)
        except Exception:
            pass

    def initializer():
        if add_script_run_ctx and context is not None:
            import threading

            add_script_run_ctx(threading.current_thread(), context)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS, initializer=initializer) as pool:
        list(pool.map(run, jobs))
