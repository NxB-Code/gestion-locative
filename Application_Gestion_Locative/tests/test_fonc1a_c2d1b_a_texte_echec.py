"""Documentation retirée de la version publique."""
import contextlib
import sqlite3

import routes.flux as routes_flux
from db import core
from tests.test_bic_a_recettes_dues import _sql
from tests.test_fonc1a_c2_derapprocher import (
    FLUX, _alertes, _annuler_par_la_fiche, _etat_loyer, _formulaire, _poster, _rapprocher, _semis)
from tests.test_fonc1a_c2d1b_a_trace import _empreinte

TEXTE_CERTAIN = ("Le rapprochement n'a pas été annulé : l'enregistrement a échoué et rien n'a été modifié. "
                 "Vous pouvez réessayer.")
TEXTE_BD = "Erreur base de données lors de l'annulation du rapprochement."

def _trace_impossible(db):
    _sql(db, "CREATE TRIGGER t_c2d1bt_trace_impossible BEFORE INSERT ON journal_audit "
             "WHEN NEW.type_action = 'derapprochement' BEGIN SELECT RAISE(ABORT, 'trace impossible'); END")

def test_echec_dans_la_transaction_dit_que_rien_n_a_ete_modifie(app_test, db_test):
    _semis(db_test)
    _rapprocher(app_test)
    _trace_impossible(db_test)
    avant = _empreinte(db_test)
    reponse = _annuler_par_la_fiche(app_test)
    textes = [t for t, _ in reponse.alertes]
    assert TEXTE_CERTAIN in textes, textes
    assert TEXTE_BD not in textes and 'Erreur inattendue. Veuillez réessayer.' not in textes, textes
    assert not any('Rapprochement annulé' in t for t in textes), textes
    assert _empreinte(db_test) == avant
    assert _etat_loyer(db_test)[0] == 1

def _annuler_avec_panne(app, monkeypatch, fabrique):
    """Documentation retirée de la version publique."""
    formulaire = _formulaire(app, f'/flux/{FLUX}/modifier', 'form#flux-annuler-rapprochement')
    reel = routes_flux.get_db_context
    monkeypatch.setattr(routes_flux, 'get_db_context', fabrique)
    reponse = _poster(app, formulaire)
    monkeypatch.setattr(routes_flux, 'get_db_context', reel)
    assert reponse.status_code == 302
    return [t for t, _ in _alertes(app, reponse)]

@contextlib.contextmanager
def _validation_en_panne(commit=False):
    """Documentation retirée de la version publique."""
    with core.get_db_context(commit=False) as conn:
        yield conn
        raise sqlite3.OperationalError('validation impossible')

def test_echec_a_la_validation_garde_le_texte_existant(app_test, db_test, monkeypatch):
    _semis(db_test)
    _rapprocher(app_test)
    textes = _annuler_avec_panne(app_test, monkeypatch, _validation_en_panne)
    assert TEXTE_BD in textes, textes
    assert TEXTE_CERTAIN not in textes, textes
    assert not any('Rapprochement annulé' in t for t in textes), textes

class _ConnexionRetourArriereEnPanne:
    """Documentation retirée de la version publique."""
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, nom):
        return getattr(self._conn, nom)

    def rollback(self):
        raise sqlite3.OperationalError('retour arriere impossible')

@contextlib.contextmanager
def _retour_arriere_en_panne(commit=False):
    with core.get_db_context(commit=False) as conn:
        yield _ConnexionRetourArriereEnPanne(conn)

def test_retour_arriere_en_echec_garde_le_texte_existant(app_test, db_test, monkeypatch):
    _semis(db_test)
    _rapprocher(app_test)
    _trace_impossible(db_test)
    textes = _annuler_avec_panne(app_test, monkeypatch, _retour_arriere_en_panne)
    assert TEXTE_BD in textes, textes
    assert TEXTE_CERTAIN not in textes, textes
