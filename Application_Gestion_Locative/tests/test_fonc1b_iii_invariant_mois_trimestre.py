"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.loyers import (calculer_prorata_loyer, get_document_paiement_flux, get_flux_document_du_mois,
                       get_quittance_trimestrielle)

def _locataire(db_path, id_loc, *, date_entree='2024-01-01', loyer=60000, charges=18000, mois_reprise=None,
               solde_ouverture=0):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_inv', 'SCI Invariant')")
    conn.execute(
        """INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base)
           VALUES (?, 'soc_inv', '1 rue Invariant', 42.0, ?, ?)""", (f"bien_{id_loc}", loyer, charges))
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact, consentement_email,
                periodicite_quittance, statut_locataire, date_entree_bail, date_expiration_bail,
                loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, mois_reprise, solde_ouverture)
           VALUES (?, ?, ?, 'inv@example.test', 1, 'Mensuelle', 'Actif', ?, '2026-12-31', ?, ?, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", date_entree, loyer, charges, loyer, loyer,
         mois_reprise, solde_ouverture))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, loyer, charges, encaisse):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable, statut_paiement, type_document,
                numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'Soldé', 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, loyer, charges, loyer + charges, encaisse, f"{mois}-05",
         f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

def _document_mensuel(id_loc, mois):
    """Documentation retirée de la version publique."""
    id_transaction = get_flux_document_du_mois(id_loc, mois)
    assert id_transaction, f"aucun flux documenté pour {mois}"
    return get_document_paiement_flux({'id_transaction': id_transaction, 'id_locataire': id_loc})

def _compare_mois_trimestre(id_loc, annee, trimestre, attendu):
    """Documentation retirée de la version publique."""
    loc, data = get_quittance_trimestrielle(id_loc, annee, trimestre)
    assert data, "pas de document trimestriel"
    lignes = {m.mois: m for m in data['lignes']}
    assert sorted(lignes) == sorted(attendu), "mois du trimestre inattendus"
    somme = {'appele': 0, 'paye': 0, 'reste': 0, 'recu': 0}
    for mois, (appele, paye, reste) in attendu.items():
        mensuel = _document_mensuel(id_loc, mois)
        ligne = lignes[mois]

        assert (mensuel['appele'], mensuel['paye'], mensuel['reste_loyer']) == (appele, paye, reste), mois

        assert (ligne.appele_propre, ligne.impute, ligne.reste_loyer) == (appele, paye, reste), mois
        assert (ligne.appele_propre, ligne.impute, ligne.reste_loyer) == (
            mensuel['appele'], mensuel['paye'], mensuel['reste_loyer']), mois
        assert ligne.loyer_hc + ligne.charges == ligne.appele_propre, mois
        somme['appele'] += mensuel['appele']
        somme['paye'] += mensuel['paye']
        somme['reste'] += mensuel['reste_loyer']
        somme['recu'] += mensuel['recu']
    total = data['total']
    assert total['appele'] == somme['appele']
    assert total['paye'] == somme['paye']
    assert total['reste_loyer'] == somme['reste']
    assert total['recu'] == somme['recu']
    assert total['nb_mois'] == len(attendu)
    return loc, data

def test_p_paiement_partiel_fevrier(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_p')
    _flux(db_test, 'inv_p', '2025-01', 60000, 18000, 78000)
    _flux(db_test, 'inv_p', '2025-02', 61000, 19000, 50000)
    _flux(db_test, 'inv_p', '2025-03', 62000, 20000, 82000)

    _, data = _compare_mois_trimestre('inv_p', 2025, 1, {
        '2025-01': (78000, 78000, 0), '2025-02': (80000, 80000, 0), '2025-03': (82000, 52000, 30000)})
    assert data['total']['appele'] == 240000 and data['total']['paye'] == 210000
    assert data['total']['reste_loyer'] == 30000
    assert data['document']['code'] == 'recu_partiel'
    assert _document_mensuel('inv_p', '2025-01')['code'] == 'quittance'
    assert _document_mensuel('inv_p', '2025-02')['code'] == 'quittance'
    assert _document_mensuel('inv_p', '2025-03')['code'] == 'recu_partiel'

def test_q_trois_mois_soldes_donnent_une_quittance(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_q')
    _flux(db_test, 'inv_q', '2025-04', 60000, 18000, 78000)
    _flux(db_test, 'inv_q', '2025-05', 61000, 19000, 80000)
    _flux(db_test, 'inv_q', '2025-06', 62000, 20000, 82000)
    _, data = _compare_mois_trimestre('inv_q', 2025, 2, {
        '2025-04': (78000, 78000, 0), '2025-05': (80000, 80000, 0), '2025-06': (82000, 82000, 0)})
    assert data['total']['appele'] == 240000 and data['total']['paye'] == 240000
    assert data['document']['code'] == 'quittance'

def test_e_prorata_d_entree_le_15_fevrier(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_e', date_entree='2025-02-15', loyer=63500, charges=18700)
    _flux(db_test, 'inv_e', '2025-02', 31750, 9350, 41100)
    _flux(db_test, 'inv_e', '2025-03', 63500, 18700, 82200)
    loc, data = _compare_mois_trimestre('inv_e', 2025, 1, {
        '2025-02': (41100, 41100, 0), '2025-03': (82200, 82200, 0)})
    prorata = calculer_prorata_loyer(dict(loc), '2025-02')
    assert prorata['appliquer'] and (prorata['jours_occupes'], prorata['jours_total']) == (14, 28)
    assert prorata['total_prorata'] == 41100
    assert data['total']['appele'] == 123300 and data['total']['nb_mois'] == 2
    assert data['mois_sans_loyer'] == []

def test_m_loyer_appele_modifie_a_la_main(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_m')
    _flux(db_test, 'inv_m', '2025-01', 60000, 18000, 78000)
    _flux(db_test, 'inv_m', '2025-02', 40000, 15555, 55555)
    _flux(db_test, 'inv_m', '2025-03', 62000, 20000, 82000)
    _, data = _compare_mois_trimestre('inv_m', 2025, 1, {
        '2025-01': (78000, 78000, 0), '2025-02': (55555, 55555, 0), '2025-03': (82000, 82000, 0)})
    assert data['total']['appele'] == 215555 and data['document']['code'] == 'quittance'

def test_m_modifie_et_partiel_ensemble(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_mp')
    _flux(db_test, 'inv_mp', '2025-01', 60000, 18000, 78000)
    _flux(db_test, 'inv_mp', '2025-02', 40000, 15555, 40500)
    _flux(db_test, 'inv_mp', '2025-03', 62000, 20000, 82000)
    _, data = _compare_mois_trimestre('inv_mp', 2025, 1, {
        '2025-01': (78000, 78000, 0), '2025-02': (55555, 55555, 0), '2025-03': (82000, 66945, 15055)})
    assert data['document']['code'] == 'recu_partiel' and data['total']['reste_loyer'] == 15055

def test_s_solde_identique_dans_les_deux_formes(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_s', solde_ouverture=10000)
    _flux(db_test, 'inv_s', '2025-01', 60000, 18000, 78000)
    _flux(db_test, 'inv_s', '2025-02', 61000, 19000, 50000)
    _flux(db_test, 'inv_s', '2025-03', 62000, 20000, 82000)
    loc, data = get_quittance_trimestrielle('inv_s', 2025, 1)
    assert data['document']['solde_compte'] == 40000
    for mois in ('2025-01', '2025-02', '2025-03'):
        assert _document_mensuel('inv_s', mois)['solde_compte'] == 40000, mois

    for ligne in data['lignes']:
        mensuel = _document_mensuel('inv_s', ligne.mois)
        assert (ligne.appele_propre, ligne.impute, ligne.reste_loyer) == (
            mensuel['appele'], mensuel['paye'], mensuel['reste_loyer'])

def test_r_reprise_meme_refus_dans_les_deux_formes(db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, 'inv_r')
    _flux(db_test, 'inv_r', '2025-01', 60000, 18000, 78000)
    _flux(db_test, 'inv_r', '2025-02', 61000, 19000, 80000)
    _flux(db_test, 'inv_r', '2025-03', 62000, 20000, 82000)
    _flux(db_test, 'inv_r', '2025-04', 63000, 21000, 84000)
    _flux(db_test, 'inv_r', '2025-05', 64000, 22000, 86000)
    _flux(db_test, 'inv_r', '2025-06', 65000, 23000, 88000)

    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET mois_reprise = '2025-02' WHERE id_locataire = 'inv_r'")
    conn.commit()
    conn.close()
    _, data = get_quittance_trimestrielle('inv_r', 2025, 1)
    assert data['document']['avant_reprise'] == '2025-02'
    assert data['lignes'] == [] and data['total']['nb_mois'] == 0 and data['document']['code'] == 'aucun'

    flux_janvier = {'id_transaction': 'flx_inv_r_2025-01', 'id_locataire': 'inv_r', 'mois_facturation': '2025-01',
                    'archive': 0}
    assert get_document_paiement_flux(flux_janvier)['avant_reprise'] == '2025-02'
    assert get_flux_document_du_mois('inv_r', '2025-01') is None

    _compare_mois_trimestre('inv_r', 2025, 2, {
        '2025-04': (84000, 84000, 0), '2025-05': (86000, 86000, 0), '2025-06': (88000, 88000, 0)})

@pytest.mark.parametrize('mois_entrant', ['2025-01', '2025-02', '2025-03'])
def test_p_partiel_chaque_mois_du_trimestre(db_test, mois_entrant):
    """Documentation retirée de la version publique."""
    id_loc = f"inv_pp_{mois_entrant[-2:]}"
    _locataire(db_test, id_loc)
    for mois, loyer, charges in (('2025-01', 60000, 18000), ('2025-02', 61000, 19000), ('2025-03', 62000, 20000)):
        total = loyer + charges
        _flux(db_test, id_loc, mois, loyer, charges, total - 7777 if mois == mois_entrant else total)

    _, data = _compare_mois_trimestre(id_loc, 2025, 1, {
        '2025-01': (78000, 78000, 0), '2025-02': (80000, 80000, 0), '2025-03': (82000, 74223, 7777)})
    assert data['document']['code'] == 'recu_partiel' and data['total']['reste_loyer'] == 7777
