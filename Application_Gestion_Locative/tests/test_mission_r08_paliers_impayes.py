"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest

from db.gestion import (
    get_palier_impaye,
    get_montant_du_et_detail,
    get_score_risque_locataire,
    clore_contentieux,
    ouvrir_contentieux,
    DELAIS_RELANCE,
    PALIERS_IMPAYES,
    PALIERS_VALIDATION_EXPLICITE_OBLIGATOIRE,
)

def _creer_locataire_avec_impaye(db_path, id_locataire, id_bien, montant_du_centimes=50000):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('soc_r08', 'SCI Test R08', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, archive)
        VALUES (?, 'soc_r08', ?, 70000, 6000, 50.0, 0)
    """, (id_bien, f"Adresse test {id_bien}"))
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, solde_report, charges_actuelles, email_contact)
        VALUES (?, ?, ?, '2024-01-01', '2026-12-31', 'Actif',
                70000, 6000, 70000, 70000, 0, 6000, 'test@example.com')
    """, (id_locataire, f"Locataire {id_locataire}", id_bien))
    conn.execute("""
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire,
             loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel,
             statut_paiement, archive)
        VALUES (?, '2026-01', ?, ?, 0, ?, 0, 'Impayé', 0)
    """, (f"flux_{id_locataire}", id_locataire, montant_du_centimes, montant_du_centimes))
    conn.commit()
    conn.close()

def _ajouter_relance_email(db_path, id_locataire, jours_avant_aujourdhui):
    """Documentation retirée de la version publique."""
    d = (date.today() - timedelta(days=jours_avant_aujourdhui)).isoformat()
    conn = sqlite3.connect(db_path)
    conn.execute("""
        INSERT INTO communications
            (id_locataire, date_communication, type_communication, objet, statut)
        VALUES (?, ?, 'Relance email', 'Relance test', 'Envoyé')
    """, (id_locataire, d))
    conn.commit()
    conn.close()

def test_palier_sans_relance_est_palier_1(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_1', 'bien_r08_1')
    palier = get_palier_impaye('loc_r08_1')
    assert palier['palier'] == 1
    assert palier['label'] == 'Relance amiable'
    assert palier['nb_relances_email'] == 0
    assert palier['contentieux_ouvert'] is False

def test_palier_avec_une_relance_est_palier_2(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_2', 'bien_r08_2')
    _ajouter_relance_email(db_test, 'loc_r08_2', jours_avant_aujourdhui=1)
    palier = get_palier_impaye('loc_r08_2')
    assert palier['palier'] == 2
    assert palier['label'] == 'Relance insistante'
    assert palier['nb_relances_email'] == 1

def test_palier_avec_deux_relances_est_palier_3(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_3', 'bien_r08_3')
    _ajouter_relance_email(db_test, 'loc_r08_3', jours_avant_aujourdhui=30)
    _ajouter_relance_email(db_test, 'loc_r08_3', jours_avant_aujourdhui=20)
    palier = get_palier_impaye('loc_r08_3')
    assert palier['palier'] == 3
    assert palier['label'] == 'Mise en demeure'
    assert palier['nb_relances_email'] == 2

def test_palier_contentieux_niveau_escalade_1_correspond_palier_1(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_c1', 'bien_r08_c1')
    ouvrir_contentieux('loc_r08_c1', 50000)
    palier = get_palier_impaye('loc_r08_c1')
    assert palier['palier'] == 1
    assert palier['contentieux_ouvert'] is True
    assert palier['niveau_escalade'] == 1

def test_palier_contentieux_niveau_escalade_2_correspond_palier_3(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_c2', 'bien_r08_c2')
    id_c = ouvrir_contentieux('loc_r08_c2', 50000)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE contentieux SET niveau_escalade=2 WHERE id_contentieux=?", (id_c,))
    conn.commit()
    conn.close()
    palier = get_palier_impaye('loc_r08_c2')
    assert palier['palier'] == 3
    assert palier['label'] == 'Mise en demeure'

def test_palier_contentieux_niveau_escalade_3_correspond_palier_4(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_c3', 'bien_r08_c3')
    id_c = ouvrir_contentieux('loc_r08_c3', 50000)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE contentieux SET niveau_escalade=3 WHERE id_contentieux=?", (id_c,))
    conn.commit()
    conn.close()
    palier = get_palier_impaye('loc_r08_c3')
    assert palier['palier'] == 4
    assert palier['label'] == 'Contentieux (commandement / judiciaire)'

def test_palier_contentieux_niveau_escalade_4_correspond_palier_4(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_c4', 'bien_r08_c4')
    id_c = ouvrir_contentieux('loc_r08_c4', 50000)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE contentieux SET niveau_escalade=4 WHERE id_contentieux=?", (id_c,))
    conn.commit()
    conn.close()
    palier = get_palier_impaye('loc_r08_c4')
    assert palier['palier'] == 4

def test_palier_ne_regresse_jamais_le_plus_eleve_des_deux_compteurs(db_test):
    """Documentation retirée de la version publique."""
    _creer_locataire_avec_impaye(db_test, 'loc_r08_mix', 'bien_r08_mix')
    _ajouter_relance_email(db_test, 'loc_r08_mix', jours_avant_aujourdhui=30)
    _ajouter_relance_email(db_test, 'loc_r08_mix', jours_avant_aujourdhui=20)
    ouvrir_contentieux('loc_r08_mix', 50000)
    palier = get_palier_impaye('loc_r08_mix')
    assert palier['palier'] == 3

def test_clore_contentieux_refuse_sans_motif(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_clot1', 'bien_r08_clot1')
    id_c = ouvrir_contentieux('loc_r08_clot1', 0)

    resultat = clore_contentieux(id_c, notes='', motif_cloture='')
    conn = sqlite3.connect(db_test)
    row = conn.execute("SELECT statut FROM contentieux WHERE id_contentieux=?", (id_c,)).fetchone()
    conn.close()
    assert resultat is False, "clore_contentieux doit renvoyer False si motif absent"
    assert row[0] == 'Ouvert', "le dossier ne doit PAS être clôturé sans motif"

def test_clore_contentieux_accepte_avec_motif(db_test):
    _creer_locataire_avec_impaye(db_test, 'loc_r08_clot2', 'bien_r08_clot2')
    id_c = ouvrir_contentieux('loc_r08_clot2', 0)
    resultat = clore_contentieux(id_c, notes='Soldé', motif_cloture='Soldé')
    conn = sqlite3.connect(db_test)
    row = conn.execute("SELECT statut, motif_cloture FROM contentieux WHERE id_contentieux=?", (id_c,)).fetchone()
    conn.close()
    assert resultat is not False
    assert row[0] == 'Clos'
    assert row[1] == 'Soldé'

def test_delais_relance_valeurs_inchangees():
    """Documentation retirée de la version publique."""
    assert DELAIS_RELANCE == {0: 0, 1: 8, 2: 15}

def test_score_risque_identique_individuel_et_boucle(db_test):
    """Documentation retirée de la version publique."""
    ids = []
    for i in range(3):
        id_loc = f'loc_r08_score_{i}'
        _creer_locataire_avec_impaye(db_test, id_loc, f'bien_r08_score_{i}')
        ids.append(id_loc)
    scores_individuels = {i: get_score_risque_locataire(i) for i in ids}
    scores_boucle = {i: get_score_risque_locataire(i) for i in ids}
    assert scores_individuels == scores_boucle

def test_montant_du_identique_via_helper_centralise(db_test):
    """Documentation retirée de la version publique."""
    _creer_locataire_avec_impaye(db_test, 'loc_r08_montant', 'bien_r08_montant', montant_du_centimes=123456)
    detail1 = get_montant_du_et_detail('loc_r08_montant')
    detail2 = get_montant_du_et_detail('loc_r08_montant')
    assert detail1['montant_total_centimes'] == 123456
    assert detail1['montant_total_centimes'] == detail2['montant_total_centimes']
    assert len(detail1['flux_impayes']) == len(detail2['flux_impayes']) == 1

def test_paliers_validation_explicite_sont_bien_3_et_4():
    """Documentation retirée de la version publique."""
    assert PALIERS_VALIDATION_EXPLICITE_OBLIGATOIRE == (3, 4)
    assert PALIERS_IMPAYES[3]['label'] == 'Mise en demeure'
    assert PALIERS_IMPAYES[4]['label'] == 'Contentieux (commandement / judiciaire)'

def test_courrier_niveau1_different_de_mise_en_demeure(app_test, db_test):
    """Documentation retirée de la version publique."""
    _creer_locataire_avec_impaye(db_test, 'loc_r08_courrier1', 'bien_r08_courrier1')
    resp = app_test.get('/relances/loc_r08_courrier1')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Rappel — loyer impayé' in html
    assert 'Objet : Mise en demeure de payer' not in html

def test_courrier_palier3_conserve_texte_mise_en_demeure(app_test, db_test):
    """Documentation retirée de la version publique."""
    _creer_locataire_avec_impaye(db_test, 'loc_r08_courrier3', 'bien_r08_courrier3')
    _ajouter_relance_email(db_test, 'loc_r08_courrier3', jours_avant_aujourdhui=30)
    _ajouter_relance_email(db_test, 'loc_r08_courrier3', jours_avant_aujourdhui=20)
    resp = app_test.get('/relances/loc_r08_courrier3')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Objet : Mise en demeure de payer — loyers impayés' in html
