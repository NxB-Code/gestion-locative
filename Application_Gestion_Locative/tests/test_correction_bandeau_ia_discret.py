"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

_CHEMIN_JS = os.path.join(_RACINE, 'static', 'js', 'bandeau_ia_statut.js')
_CHEMIN_FRAGMENT = os.path.join(_RACINE, 'templates', '_bandeau_ia_statut.html')

def _lire_js():
    with open(_CHEMIN_JS, encoding='utf-8') as f:
        return f.read()

def _lire_fragment():
    with open(_CHEMIN_FRAGMENT, encoding='utf-8') as f:
        return f.read()

def test_bd1_poll_interval_30000():
    """Documentation retirée de la version publique."""
    js = _lire_js()
    assert 'POLL_INTERVAL_MS = 30000' in js, (
        "POLL_INTERVAL_MS doit valoir 30000 (correction Bloc A)"
    )
    assert 'POLL_INTERVAL_MS = 5000' not in js, (
        "L'ancienne valeur 5000 ne doit plus etre presente"
    )

def test_bd2_arret_polling_inconnu_2min():
    """Documentation retirée de la version publique."""
    js = _lire_js()

    assert 'INCONNU_STOP_DELAY_MS' in js, (
        "La constante INCONNU_STOP_DELAY_MS doit etre definie dans le JS"
    )

    assert '2 * 60 * 1000' in js or '120000' in js, (
        "INCONNU_STOP_DELAY_MS doit valoir 2 min (2 * 60 * 1000 ou 120000)"
    )

def test_bd3_localstorage_bandeau_ferme():
    """Documentation retirée de la version publique."""
    js = _lire_js()
    assert 'bandeau_ia_ferme' in js, (
        "La cle localStorage 'bandeau_ia_ferme' doit etre presente dans le JS"
    )
    assert 'localStorage.setItem' in js, (
        "Le JS doit ecrire dans localStorage (setItem)"
    )
    assert 'localStorage.getItem' in js, (
        "Le JS doit lire depuis localStorage (getItem)"
    )

def test_bd4_bouton_fermer_js():
    """Documentation retirée de la version publique."""
    js = _lire_js()
    assert 'data-bandeau-close' in js, (
        "Le JS doit creer un element avec data-bandeau-close (bouton fermer)"
    )

    assert 'assurerBoutonFermer' in js, (
        "La fonction assurerBoutonFermer doit etre presente dans le JS"
    )

def test_bd5_inconnu_message_discret():
    """Documentation retirée de la version publique."""
    js = _lire_js()

    assert 'Ollama' in js, (
        "Le message statut='inconnu' doit mentionner 'Ollama'"
    )

    assert 'estBandeauFerme' in js, (
        "La fonction estBandeauFerme doit etre presente"
    )
    assert 'estSurPageIA' in js, (
        "La fonction estSurPageIA doit etre presente"
    )

def test_bd6_etats_actifs_effacent_flag():
    """Documentation retirée de la version publique."""
    js = _lire_js()
    assert 'effacerBandeauFerme' in js, (
        "La fonction effacerBandeauFerme doit etre presente"
    )

    assert 'localStorage.removeItem' in js, (
        "Le JS doit supprimer la cle localStorage (removeItem) pour les etats actifs"
    )

def test_bd7_fragment_html_ids_intacts():
    """Documentation retirée de la version publique."""
    html = _lire_fragment()
    for ident in (
        'bandeau-ia-statut',
        'bandeau-ia-contenu',
        'bandeau-ia-icon',
        'bandeau-ia-message',
        'bandeau-ia-progress',
    ):
        assert ident in html, (
            f"L'id '{ident}' doit etre present dans _bandeau_ia_statut.html"
        )
    assert 'bandeau_ia_statut.js' in html, (
        "Le fragment doit referencer bandeau_ia_statut.js"
    )
