"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from tests.test_v11_regul_guide import ANNEE, _sql

SOC = 'SOC-V11-VITESSE'

def _semer(db, debut, fin):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Fictive Vitesse', 0)",
         (SOC,))
    for i in range(debut, fin):
        loc, bien = f'LOC-VIT-{i:02d}', f'BIEN-VIT-{i:02d}'
        _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, loyer_hc_base, "
                 "charges_base, surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue Fictive', 'Appartement', 'Vide', "
                 "70000, 10000, 40.0, 'Loué', 0)", (bien, SOC))
        _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, charges_actuelles, "
                 "loyer_hc_indexe, depot_garantie, quote_part_charges, type_charges) VALUES (?, ?, ?, '2024-01-01', '', "
                 "'Actif', 70000, 10000, 10000, 70000, 70000, 1.0, 'Provision')", (loc, f'VITESSE{i:02d}', bien))
        for m in range(1, 13):
            _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) VALUES (?, ?, ?, 70000, "
                     "10000, 80000, 80000, 'Soldé')", (f'TX-{loc}-{m:02d}', f'{ANNEE}-{m:02d}', loc))
        if i % 2 == 0:
            _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                     "charges_reelles, ecart, statut, date_reg, date_envoi_decompte, statut_rapprochement, archive) "
                     "VALUES (?, ?, ?, 120000, 135000, 15000, 'Régularisé', ?, ?, 'non_rapproche', 0)",
                 (f'REG-{ANNEE}-{loc}', ANNEE, loc, f'{ANNEE + 1}-03-01', f'{ANNEE + 1}-03-02'))

def _ouvertures(app_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    import db.core
    assert app_test.get(url).status_code == 200
    origine = db.core.get_db
    ouvertes = []

    def compter():
        ouvertes.append(1)
        return origine()

    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, 'get_db', compter)
        reponse = app_test.get(url)
    assert reponse.status_code == 200
    return len(ouvertes), reponse.get_data(as_text=True)

@pytest.mark.parametrize('url', [f'/regularisation?annee={ANNEE}', f'/regularisation/guide?annee={ANNEE}'])
def test_v1_le_nombre_de_connexions_ne_depend_pas_du_nombre_de_locataires(app_test, db_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _semer(db_test, 0, 3)
    avec_trois, page = _ouvertures(app_test, monkeypatch, url)
    assert all(f'VITESSE{i:02d}' in page for i in range(3))
    _semer(db_test, 3, 12)
    avec_douze, page = _ouvertures(app_test, monkeypatch, url)
    assert all(f'VITESSE{i:02d}' in page for i in range(12))
    assert avec_douze == avec_trois

def test_v2_une_erreur_dans_une_page_ne_laisse_pas_de_connexion_morte(app_test):
    from db.core import connexion_de_lecture, fetchone
    with app_test.application.test_request_context('/'):
        with connexion_de_lecture() as premiere:
            premiere.execute('SELECT 1')
        with pytest.raises(sqlite3.OperationalError):
            with connexion_de_lecture() as meme:
                assert meme is premiere
                meme.execute('SELECT * FROM table_absente')
        assert fetchone('SELECT 1 AS n') == {'n': 1}
        with connexion_de_lecture() as apres:
            assert apres is not premiere

def test_v3_une_ecriture_garde_sa_propre_connexion_et_rien_ne_reste_ouvert(app_test):
    """Documentation retirée de la version publique."""
    from db.core import connexion_de_lecture, fetchone, get_db_context
    compter = "SELECT COUNT(*) AS n FROM societes WHERE id_societe LIKE 'SOC-VIT-%'"
    inserer = "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, 'Fictive', 0)"
    with app_test.application.test_request_context('/'):
        with connexion_de_lecture() as lecture:
            lecture.execute(inserer, ('SOC-VIT-OUBLIEE',))
        with get_db_context(commit=True) as ecriture:
            assert ecriture is not lecture
            ecriture.execute(inserer, ('SOC-VIT-ECRITE',))
        assert fetchone(compter)['n'] == 1

def test_v4_hors_d_une_page_chaque_lecture_ouvre_et_ferme_la_sienne(db_test):
    from db.core import connexion_de_lecture
    with connexion_de_lecture() as premiere:
        premiere.execute('SELECT 1')
    with pytest.raises(sqlite3.ProgrammingError):
        premiere.execute('SELECT 1')
    with connexion_de_lecture() as seconde:
        assert seconde is not premiere
