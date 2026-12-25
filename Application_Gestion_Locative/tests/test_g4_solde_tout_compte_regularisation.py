# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

SOC = 'SOC_G4'
BIEN = 'BIEN_G4'
LOC = 'LOC_G4'
DEPENSE = 120000

_TEMPLATES = Path(__file__).resolve().parent.parent / 'templates'

def _semer(db, entree, sortie, depense=DEPENSE, mois_provisions=(), loc=LOC):
    """Documentation retirée de la version publique."""
    annee = int(sortie[:4])
    conn = sqlite3.connect(db)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren, "
                 "regime_fiscal_2026) VALUES (?, 'SCI G4', 'IR', 0, '123456789', '2072-IR')", (SOC,))
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                 "surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue G4', 68400, 8300, 45.0, 'Loué', 0)",
                 (BIEN, SOC))
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, "
                 "charges_actuelles, loyer_hc_indexe, depot_garantie, solde_report) "
                 "VALUES (?, 'G4 Locataire', ?, ?, ?, 'Sorti', 68400, 8300, 8300, 68400, 68400, 0)",
                 (loc, BIEN, entree, sortie))
    if depense:
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, "
                     "id_bien, recuperable, archive) VALUES ('DEP-G4', ?, 'Charges de copropriété', 'Libelle', ?, "
                     "?, ?, 1, 0)", (f'{annee}-06-01', depense, SOC, BIEN))
    for m in mois_provisions:
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
                     "VALUES (?, ?, ?, 0, 8300, 8300, 8300, 'Soldé', 0)",
                     (f'FLX-G4-{annee}-{m:02d}', f'{annee}-{m:02d}', loc))
    conn.commit()
    conn.close()

def _enregistrer_la_chaine(db, annee, loc=LOC):
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_charges_reelles
    res = calculer_charges_reelles(loc, annee)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                 "charges_reelles, ecart, statut, archive) VALUES (?, ?, ?, ?, ?, ?, 'A régulariser', 0)",
                 (f'REG-{annee}-{loc}', annee, loc, res['charges_appelees'], res['total'], res['ecart']))
    conn.commit()
    conn.close()
    return res

def _enregistrer_ecart_direct(db, annee, ecart, loc=LOC):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, "
                 "charges_reelles, ecart, statut, archive) VALUES (?, ?, ?, 0, ?, ?, 'A régulariser', 0)",
                 (f'REG-{annee}-{loc}', annee, loc, ecart, ecart))
    conn.commit()
    conn.close()

def _stc(date_sortie):
    from db.operations import calculer_solde_tout_compte
    return calculer_solde_tout_compte(LOC, date_sortie)

def _nb_regularisations(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM regularisations_charges").fetchone()[0]
    finally:
        conn.close()

def test_v1_r1_entree_avant_2026_sortie_15_07_l_ecart_enregistre_est_repris_tel_quel(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15')
    res = _enregistrer_la_chaine(db_test, 2026)
    assert res['prorata'] == 0.537 and res['ecart'] == 64440
    reg = _stc('2026-07-15')['regularisation']
    assert reg['montant_regul'] == 64440
    assert reg['ecart'] == 64440 and reg['en_attente'] is False
    assert reg['montant_regul'] not in (37590, 34605)

def test_v1_r1_le_solde_final_porte_exactement_la_regularisation_reprise(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15')
    sans = _stc('2026-07-15')
    assert sans['regularisation']['en_attente'] is True
    _enregistrer_la_chaine(db_test, 2026)
    avec = _stc('2026-07-15')
    assert avec['regularisation']['montant_regul'] == 64440
    assert avec['synthese']['solde_final'] == sans['synthese']['solde_final'] - 64440

def test_v2_r2_entree_en_cours_d_annee_pas_de_second_prorata(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2026-03-01', '2026-07-15')
    res = _enregistrer_la_chaine(db_test, 2026)
    assert res['prorata'] == 0.3753 and res['ecart'] == 45036
    reg = _stc('2026-07-15')['regularisation']
    assert reg['montant_regul'] == 45036
    assert reg['montant_regul'] != 26271

def test_v3_r5_trop_percu_le_signe_est_conserve_et_le_solde_final_augmente(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15', depense=60000, mois_provisions=range(1, 8))
    sans = _stc('2026-07-15')
    res = _enregistrer_la_chaine(db_test, 2026)
    assert res['charges_appelees'] == 53816 and res['ecart'] == -21596
    avec = _stc('2026-07-15')
    assert avec['regularisation']['montant_regul'] == -21596
    assert avec['synthese']['solde_final'] == sans['synthese']['solde_final'] + 21596

def test_r4_complement_de_charges_avec_provisions_appelees(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15', mois_provisions=range(1, 8))
    res = _enregistrer_la_chaine(db_test, 2026)
    assert res['charges_appelees'] == 53816 and res['ecart'] == 10624
    reg = _stc('2026-07-15')['regularisation']
    assert reg['charges_appelees'] == 53816
    assert reg['charges_reelles'] == 64440
    assert reg['montant_regul'] == 10624

def test_v4_r7_ecart_enregistre_pose_en_direct_est_repris_sans_coefficient(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15')
    _enregistrer_ecart_direct(db_test, 2026, 10000)
    reg = _stc('2026-07-15')['regularisation']
    assert reg['montant_regul'] == 0 and reg['a_refaire']
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE regularisations_charges SET date_envoi_decompte = '2026-09-01'")
    conn.commit()
    conn.close()
    reg = _stc('2026-07-15')['regularisation']
    assert reg['montant_regul'] == 10000
    assert reg['montant_regul'] not in (5833, 64440)

def test_v5_r3_temoin_sortie_31_12_prorata_1_1200_00(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-12-31')
    res = _enregistrer_la_chaine(db_test, 2026)
    assert res['prorata'] == 1.0 and res['ecart'] == 120000
    assert _stc('2026-12-31')['regularisation']['montant_regul'] == 120000

def test_v5_r6_temoin_aucune_regularisation_en_attente_montant_zero(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15')
    avant = _nb_regularisations(db_test)
    reg = _stc('2026-07-15')['regularisation']
    assert reg['en_attente'] is True and reg['montant_regul'] == 0 and reg['ecart'] == 0
    assert _nb_regularisations(db_test) == avant == 0

def test_la_regularisation_ne_porte_plus_ni_proratise_ni_nb_mois_dans_les_deux_branches(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-07-15')
    en_attente = _stc('2026-07-15')['regularisation']
    _enregistrer_la_chaine(db_test, 2026)
    enregistree = _stc('2026-07-15')['regularisation']
    assert en_attente['en_attente'] is True and enregistree['en_attente'] is False
    for reg in (en_attente, enregistree):
        assert 'proratise' not in reg
        assert 'nb_mois' not in reg

_SECOND_PRORATA_AFFICHE = re.compile(r'Montant régul\s*(\(|<br)|/12 mois')

def _get(client, url):
    resp = client.get(url)
    assert resp.status_code == 200, f"{url} -> {resp.status_code}"
    return resp.get_data(as_text=True)

def test_v6_r1_la_page_de_sortie_montre_644_40_sans_mois(app_test, db_test):
    _semer(db_test, '2024-01-01', '2026-07-15')
    _enregistrer_la_chaine(db_test, 2026)
    html = _get(app_test, f'/locataires/{LOC}/sortie')
    assert 'Montant régul' in html
    assert '644,40' in html
    assert not _SECOND_PRORATA_AFFICHE.search(html)

def test_v6_r1_le_bilan_de_sortie_montre_644_40_sans_mois(app_test, db_test):
    _semer(db_test, '2024-01-01', '2026-07-15')
    _enregistrer_la_chaine(db_test, 2026)
    html = _get(app_test, f'/locataires/{LOC}/sortie/bilan')
    assert 'Montant régul' in html
    assert 'Le locataire doit un complément de charges de 644,40' in html
    assert not _SECOND_PRORATA_AFFICHE.search(html)

def test_v6_r1_le_pdf_du_bilan_recoit_les_donnees_et_montre_644_40(app_test, db_test):
    """Documentation retirée de la version publique."""
    from flask import render_template
    _semer(db_test, '2024-01-01', '2026-07-15')
    _enregistrer_la_chaine(db_test, 2026)
    stc = _stc('2026-07-15')
    with app_test.application.test_request_context('/'):
        html = render_template('locataire_sortie_bilan_pdf.html', loc={'identite_complete': 'G4 Locataire',
                               'id_locataire': LOC, 'adresse_complete': '1 rue G4', 'date_entree_bail': '2024-01-01',
                               'date_expiration_bail': '2026-07-15', 'loyer_hc_bail': 68400, 'charges_bail': 8300,
                               'depot_garantie': 68400, 'id_bien_affecte': BIEN, 'date_sortie': None},
                               solde={'total_appele': 0, 'total_encaisse': 0, 'solde': 0, 'flux': []}, rest=None,
                               today='15/07/2026', stc=stc, qr_data_uri=None, code_verification=None)
    assert '644,40' in html
    assert not _SECOND_PRORATA_AFFICHE.search(html)

def test_v6_temoins_r3_et_r6_les_deux_gabarits_s_affichent_dans_les_deux_branches(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, '2024-01-01', '2026-12-31')

    for url in (f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'):
        html = _get(app_test, url)
        assert 'Régularisation de charges 2026' in html
        assert re.search(r'Aucune régularisation (de charges )?enregistrée pour (l\'année |l&#39;année )?2026', html)
        assert not _SECOND_PRORATA_AFFICHE.search(html)

    _enregistrer_la_chaine(db_test, 2026)
    for url in (f'/locataires/{LOC}/sortie', f'/locataires/{LOC}/sortie/bilan'):
        html = _get(app_test, url)
        assert 'Aucune régularisation' not in html
        assert re.search(r'1\s?200,00', html)
        assert not _SECOND_PRORATA_AFFICHE.search(html)

def test_les_deux_gabarits_n_affichent_plus_le_second_prorata_dans_leur_source():
    """Documentation retirée de la version publique."""
    for nom in ('locataire_sortie.html', 'locataire_sortie_bilan.html'):
        source = (_TEMPLATES / nom).read_bytes().decode('utf-8')
        assert 'proratise' not in source, nom
        assert 'regularisation.nb_mois' not in source, nom
