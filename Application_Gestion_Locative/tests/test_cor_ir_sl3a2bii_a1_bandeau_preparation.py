"""Documentation retirée de la version publique."""
import html as html_lib
from datetime import date

import pytest

from db.fiscal_preparation import get_preparation_fiscale
from tests.test_cor_ir_sl3a2a_point0_agence_sans_versement import _associe, _bien, _plancher, _societe
from tests.test_cor_ir_sl3a2aii_c3_regularisation_copro_n1 import ANNEE, BIEN, SOC, _depense, _regularisation

LIEN_DEPENSES = f'/depenses?id_societe={SOC}&annee=2025'

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2027, 1, 1))

def _plat(texte):
    return ' '.join(html_lib.unescape(texte).replace('\xa0', ' ').split())

def _semer_prete(app, db, forme='SCI'):
    """Documentation retirée de la version publique."""
    _plancher(db)
    _societe(app, SOC, forme=forme)
    _associe(app, SOC)
    _bien(app, SOC, BIEN, delegue=False)
    _depense(app, 'Taxe foncière', '700,00', '2024-10-15')
    _depense(app, 'Taxe foncière', '800,00', '2025-10-15')
    _regularisation(app, '0')

def _details(codes_seulement=None):
    prep = get_preparation_fiscale(SOC, ANNEE)
    details = [dict(d, message=_plat(d['message'])) for d in prep['details_manques']]
    return prep, [d for d in details if codes_seulement is None or d['code'] in codes_seulement]

def _page_provisoire(app):
    page = app.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    return 'data-testid="fiscal-2072-provisoire"' in page

def test_temoin_le_dossier_de_reference_est_prete_et_la_page_n_est_pas_provisoire(app_test, db_test):
    _semer_prete(app_test, db_test)
    prep, details = _details()
    assert details == []
    assert prep['statut'] == 'prete'
    assert _page_provisoire(app_test) is False

def test_une_depense_a_classer_rend_la_preparation_a_verifier_avec_son_point(app_test, db_test):
    _semer_prete(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10')
    prep, details = _details({'depenses_a_classer'})
    assert prep['statut'] == 'a_verifier'
    assert len(details) == 1
    point = details[0]
    assert (point['nombre'], point['montant'], point['gravite']) == (1, 25000, 'a_verifier')
    assert point['message'] == ("1 dépense à classer (250,00 €) ne figure sur aucune ligne : "
                                "ouvrez Dépenses et choisissez sa catégorie.")
    assert (point['lien'], point['libelle_lien']) == (LIEN_DEPENSES, 'Classer les dépenses')
    assert _page_provisoire(app_test) is True

def test_plusieurs_depenses_a_classer_prennent_le_pluriel_et_le_total(app_test, db_test):
    _semer_prete(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10')
    _depense(app_test, 'Autre', '150,00', '2025-04-10')
    _depense(app_test, 'Autre', '100,00', '2025-05-10')
    prep, details = _details({'depenses_a_classer'})
    assert prep['statut'] == 'a_verifier'
    assert len(details) == 1
    assert (details[0]['nombre'], details[0]['montant']) == (3, 50000)
    assert details[0]['message'] == ("3 dépenses à classer (500,00 €) ne figurent sur aucune ligne : "
                                     "ouvrez Dépenses et choisissez leur catégorie.")
    assert (details[0]['lien'], details[0]['libelle_lien']) == (LIEN_DEPENSES, 'Classer les dépenses')

def test_une_alerte_d_emprunt_rend_la_preparation_a_verifier_avec_le_message_de_sa_source(app_test, db_test):
    _semer_prete(app_test, db_test)
    _depense(app_test, "Intérêts d'emprunt", '300,00', '2025-02-05')
    _depense(app_test, "Intérêts d'emprunt", '300,00', '2025-03-05')
    prep, details = _details({'A1'})
    assert prep['statut'] == 'a_verifier'
    assert len(details) == 1
    point = details[0]
    assert (point['nombre'], point['montant']) == (2, 30000)
    assert point['message'] == ("Bien 12 rue Fictive : 2 prélèvements identiques de 300,00 € classés en intérêts — "
                                "probablement l'échéance entière (capital compris). Saisissez le tableau d'amortissement ; "
                                "si ce sont des frais de dossier ou de garantie, choisissez la catégorie "
                                "« Frais d'emprunt (dossier, garantie) ».")
    assert (point['lien'], point['libelle_lien']) == (f'/emprunts?societe={SOC}&bien={BIEN}', 'Ouvrir les emprunts')
    assert _page_provisoire(app_test) is True

def test_une_forme_a_confirmer_rend_la_preparation_a_verifier_avec_le_message_de_sa_source(app_test, db_test):
    _semer_prete(app_test, db_test, forme='Autre')
    prep, details = _details({'forme_juridique_a_confirmer'})
    assert prep['statut'] == 'a_verifier'
    assert len(details) == 1
    point = details[0]
    assert (point['nombre'], point['montant'], point['gravite']) == (1, 0, 'a_verifier')
    assert point['message'] == 'Forme juridique à renseigner : la 2072 ne concerne que les sociétés.'
    assert (point['lien'], point['libelle_lien']) == (f'/societes/{SOC}/modifier', 'Renseigner la forme')
    assert _page_provisoire(app_test) is True

def test_la_page_2072_et_la_preparation_disent_la_meme_chose(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_prete(app_test, db_test)
    assert (get_preparation_fiscale(SOC, ANNEE)['statut'] == 'prete') is (not _page_provisoire(app_test))
    _depense(app_test, 'Autre', '250,00', '2025-03-10')
    assert (get_preparation_fiscale(SOC, ANNEE)['statut'] == 'prete') is (not _page_provisoire(app_test))
    assert get_preparation_fiscale(SOC, ANNEE)['statut'] != 'prete'

def test_une_seule_synthese_2072_par_preparation(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _semer_prete(app_test, db_test)
    _depense(app_test, 'Autre', '250,00', '2025-03-10')
    from db import fiscal_preparation
    from db.fiscal import refs_2072
    appels = []
    original = refs_2072.get_synthese_2072

    def compte(*args, **kwargs):
        appels.append(args)
        return original(*args, **kwargs)
    monkeypatch.setattr(fiscal_preparation, 'get_synthese_2072', compte)
    monkeypatch.setattr(refs_2072, 'get_synthese_2072', compte)
    get_preparation_fiscale(SOC, ANNEE)
    assert len(appels) == 1
