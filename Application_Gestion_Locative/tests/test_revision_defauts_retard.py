"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db.alertes import calculer_score_sante
from db.loyers import get_alertes_irl, get_revision_locataires
from tests.test_revision_irl_serie import contrat  # noqa: F401

VUE_LE = date(2027, 1, 15)

@pytest.fixture(autouse=True)
def horloge(monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: VUE_LE)

def _semer(base, **contrat_champs):
    """Documentation retirée de la version publique."""
    champs = {'premiere_echeance': '2025-03-01', 'premiere_annee_indice': 2024, 'date_demande': '2027-01-15',
              **contrat_champs}
    with sqlite3.connect(base) as c:
        c.execute("UPDATE locataires SET loyer_hc_bail=80000, loyer_hc_indexe=80000, date_derniere_revision='' "
                  "WHERE id_locataire='LA'")
        c.execute("UPDATE series_irl_verifiees SET valeur='146.68' WHERE territoire='continental' AND trimestre='T2' "
                  "AND annee=2025")
        c.execute("UPDATE contrats_revision_irl SET " + ", ".join(f"{k}=?" for k in champs) + " WHERE id_locataire='LA'",
                  list(champs.values()))
        c.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='LB'")

def _ligne():
    return next(x for x in get_revision_locataires() if x['id_locataire'] == 'LA')

def test_une_annee_perdue_n_empeche_pas_l_annee_en_cours(contrat, app_test):
    _semer(contrat)
    ligne = _ligne()
    assert ligne['nouveau_loyer'] == 80832 and ligne['annees_perdues'] == 1
    page = app_test.get('/revision').get_data(as_text=True)
    assert '1 année(s) sans révision enregistrée, perdue(s) si rien n’a été demandé dans l’année' in page
    assert 'Périmée' not in page and 'Jamais révisé' not in page
    assert 'Aucune révision enregistrée' in page

def test_l_application_en_masse_prend_le_locataire_a_l_annee_perdue(contrat, app_test):
    _semer(contrat)
    page = app_test.get('/revision/appliquer-tous').get_data(as_text=True)
    assert 'value="LA"' in page and '808,32' in page.replace('\xa0', ' ')

def test_apres_une_revision_notee_la_page_demande_celle_de_l_annee(contrat, app_test, monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2027, 1, 20))
    _semer(contrat, premiere_echeance='2025-01-15', date_demande='2027-01-20')
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE locataires SET date_derniere_revision='2026-01-15' WHERE id_locataire='LA'")
    ligne = _ligne()
    assert ligne['revision_en_retard'] is True and ligne['revision_forclose'] is False
    page = app_test.get('/revision').get_data(as_text=True)
    assert 'Révision de l’année à faire' in page and 'Jamais révisé' not in page

@pytest.mark.parametrize('dpe,clause,regime,sans_revision', [
    ('D', 0, '2024-09-01', True),
    ('F', 1, '2024-09-01', True),
    ('G', 1, '2024-09-01', True),
    ('F', 1, '2020-01-01', False),
    ('D', 1, '2024-09-01', False),
], ids=['clause_absente', 'gel_f', 'gel_g', 'f_contrat_ancien', 'temoin'])
def test_clause_absente_ou_gel_ni_retard_ni_perte(contrat, dpe, clause, regime, sans_revision):
    _semer(contrat, clause=clause, date_contrat_regime=regime)
    with sqlite3.connect(contrat) as c:
        c.execute("UPDATE biens SET dpe_classe=? WHERE id_bien='BA'", (dpe,))
    ligne = _ligne()
    assert ligne['irl_sans_revision'] is sans_revision
    assert ligne['revision_en_retard'] is not sans_revision
    assert ligne['revision_forclose'] is not sans_revision
    assert (ligne['annees_perdues'] == 0) is sans_revision
    assert any(a['id_locataire'] == 'LA' for a in get_alertes_irl(jours_horizon=60)) is not sans_revision

def test_le_score_parle_d_annees_sans_revision_enregistree(contrat):
    _semer(contrat)
    details = [a['detail'] for a in calculer_score_sante()['anomalies']]
    assert '1 locataire(s) avec au moins une année sans révision enregistrée' in details
    assert not any('définitivement perdue' in d for d in details)
