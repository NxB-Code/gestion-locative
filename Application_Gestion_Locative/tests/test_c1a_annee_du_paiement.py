"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import journal_clotures as jc

SOC = 'SOC-C1A'
LOC = 'LOC-C1A'

LOYER = 60000
CHARGES = 4631
TOTAL = LOYER + CHARGES

@pytest.fixture(autouse=True)
def _jour_de_decision(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: '2026-03-15')

def _societe(db, id_soc=SOC, loc=LOC, avec_bien=True):
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
        "VALUES (?, 'SCI C1A Test', 'IR', 0)", (id_soc,))
    id_bien = None
    if avec_bien:
        id_bien = f'BIEN-{loc}'
        conn.execute(
            "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, "
            " loyer_hc_base, charges_base, surface_m2, statut_bien, archive) "
            "VALUES (?, ?, '1 rue du Test', ?, ?, 45.0, 'Loué', 0)",
            (id_bien, id_soc, LOYER, CHARGES))
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, "
        " id_bien_affecte, date_entree_bail, date_expiration_bail, statut_locataire, "
        " loyer_hc_bail, charges_bail, depot_garantie, loyer_hc_indexe, charges_actuelles) "
        "VALUES (?, ?, ?, '2023-01-01', '', 'Actif', ?, ?, 0, ?, ?)",
        (loc, f'Locataire {loc}', id_bien, LOYER, CHARGES, LOYER, CHARGES))
    conn.commit()
    conn.close()

def _flux(db, id_flux, mois, encaisse=TOTAL, loyer=LOYER, charges=CHARGES,
          date_enc='', archive=0, loc=LOC, appele=None, report=0):
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
        " loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
        " date_encaissement, archive, report_mois_precedent) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (id_flux, mois, loc, loyer, charges,
         loyer + charges + report if appele is None else appele, encaisse,
         date_enc, archive, report))
    conn.commit()
    conn.close()

def _ligne(db, id_ligne, date, montant, flux, colonne='les_deux',
           statut='Rapproché'):
    """Documentation retirée de la version publique."""
    lien = flux if colonne in ('les_deux', 'id_transaction') else ''
    matched = flux if colonne in ('les_deux', 'id_transaction_matched') else ''
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, "
        " sens, id_transaction, id_transaction_matched, statut) "
        "VALUES (?, ?, 'VIR', ?, ?, ?, ?, ?)",
        (id_ligne, date, montant, 'credit' if montant >= 0 else 'debit',
         lien, matched, statut))
    conn.commit()
    conn.close()

def _detail(db, flux, date, montant):
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye) "
        "VALUES (?, ?, ?)", (flux, date, montant))
    conn.commit()
    conn.close()

def _depense_recuperable(db, id_dep, date, montant, id_soc=SOC):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, "
        " id_societe, recuperable, archive) "
        "VALUES (?, ?, 'Entretien', 'Charges recuperables', ?, ?, 1, 0)",
        (id_dep, date, montant, id_soc))
    conn.commit()
    conn.close()

def _s2044(annee, id_soc=SOC):
    from db.fiscal import get_synthese_2044
    return get_synthese_2044(id_soc, annee)

def _c211(annee, id_soc=SOC):
    return _s2044(annee, id_soc)['lignes']['211']['montant']

def _c225(annee, id_soc=SOC):
    return _s2044(annee, id_soc)['lignes']['225']['montant']

def _provisions(annee):
    """Documentation retirée de la version publique."""
    from db.core import fetchall
    from db.fiscal.encaissements import repartir_pour_annee
    flux = fetchall("SELECT id_transaction, mois_facturation, date_encaissement, loyer_hc_appele, charges_appelees, "
                    "report_mois_precedent, total_encaisse_reel, taux_tva_pdm, tva_appelee "
                    "FROM flux_financiers")
    return repartir_pour_annee(flux, annee)['provisions']

def _ligne1_2072(annee, id_soc=SOC):
    from db.fiscal import get_synthese_2072
    return get_synthese_2072(id_soc, annee)['lignes']['1']['montant']

def test_s1_facture_2025_12_paye_en_banque_2026_01_compte_en_2026_seulement(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S1', '2025-12', date_enc='2025-12-31')
    _ligne(db_test, 'L-S1', '2026-01-05', TOTAL, 'FX-S1')
    _depense_recuperable(db_test, 'D-S1-25', '2025-06-01', 100000)
    _depense_recuperable(db_test, 'D-S1-26', '2026-06-01', 100000)
    assert _c211(2026) == LOYER
    assert _c211(2025) == 0
    assert _s2044(2026)['lignes']['215']['montant'] == LOYER

    assert _provisions(2026) == CHARGES
    assert _provisions(2025) == 0
    assert _c225(2026) == 0 and _c225(2025) == 0
    assert _s2044(2025)['recuperables_payees']['montant'] == 100000

    assert _ligne1_2072(2026) == LOYER
    assert _ligne1_2072(2025) == 0

def test_s2_frontiere_31_decembre_et_1er_janvier(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S2-A', '2027-01', encaisse=TOTAL)
    _ligne(db_test, 'L-S2-A', '2026-12-31', TOTAL, 'FX-S2-A')
    _flux(db_test, 'FX-S2-B', '2026-12', encaisse=40000, loyer=40000, charges=0)
    _ligne(db_test, 'L-S2-B', '2027-01-01', 40000, 'FX-S2-B')
    assert _c211(2026) == LOYER
    assert _c211(2027) == 40000
    assert _ligne1_2072(2026) == LOYER
    assert _ligne1_2072(2027) == 40000

def test_s3_meme_annee_banque_et_detail_comptes_une_fois(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S3', '2026-03')
    _ligne(db_test, 'L-S3', '2026-03-04', TOTAL, 'FX-S3')
    _detail(db_test, 'FX-S3', '2026-03-04', TOTAL)
    assert _c211(2026) == LOYER

def test_s3_annees_differentes_la_banque_passe_avant_le_detail(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S3B', '2025-12')
    _ligne(db_test, 'L-S3B', '2026-01-03', TOTAL, 'FX-S3B')
    _detail(db_test, 'FX-S3B', '2025-12-30', TOTAL)
    assert _c211(2026) == LOYER
    assert _c211(2025) == 0

def test_detail_passe_avant_la_date_d_encaissement(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-DD', '2025-12', date_enc='2025-12-31')
    _detail(db_test, 'FX-DD', '2026-01-10', TOTAL)
    assert _c211(2026) == LOYER
    assert _c211(2025) == 0

def test_s4_banque_partielle_ecartee_detail_complet_sur_deux_annees(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S4', '2025-12', encaisse=80000, loyer=72000, charges=8000)
    _ligne(db_test, 'L-S4', '2025-12-20', 40000, 'FX-S4')
    _detail(db_test, 'FX-S4', '2025-12-20', 40000)
    _detail(db_test, 'FX-S4', '2026-01-10', 40000)
    assert _c211(2025) == 36000
    assert _c211(2026) == 36000
    assert _c211(2027) == 0

    assert _c211(2025) + _c211(2026) + _c211(2027) == 72000

def test_banque_superieure_a_l_encaisse_ecartee(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-SUP', '2025-12', date_enc='2025-12-20')
    _ligne(db_test, 'L-SUP', '2026-01-15', 90000, 'FX-SUP')
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['motifs'] == {
        'date_non_prouvee': 0, 'montant_different': 1}

@pytest.mark.parametrize('date_enc', ['', None, '05/05/2026', '2026-13-45'],
                         ids=['vide', 'null', 'format_fr', 'iso_invalide'])
def test_s5_sans_date_compte_au_mois_facture_et_signale(db_test, date_enc):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S5', '2026-05', date_enc=date_enc)
    s = _s2044(2026)
    assert s['lignes']['211']['montant'] == LOYER
    assert s['encaissements_sans_date'] == {
        'nb': 1, 'montant': TOTAL, 'mois': ['2026-05']}

    assert _c211(2025) == 0
    assert _s2044(2025)['encaissements_sans_date']['nb'] == 0

def test_s5_flux_date_n_est_pas_signale(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-D1', '2026-01')
    _ligne(db_test, 'L-D1', '2026-01-06', TOTAL, 'FX-D1')
    _flux(db_test, 'FX-D2', '2026-02')
    _detail(db_test, 'FX-D2', '2026-02-04', TOTAL)
    _flux(db_test, 'FX-D3', '2026-03', date_enc='2026-03-05')
    _flux(db_test, 'FX-D4', '2025-03')
    s = _s2044(2026)
    assert s['encaissements_sans_date'] == {'nb': 0, 'montant': 0, 'mois': []}
    assert _s2044(2025)['encaissements_sans_date']['nb'] == 1

def test_s5_flux_zero_encaisse_n_est_jamais_sans_date(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-Z', '2026-05', encaisse=0)
    s = _s2044(2026)
    assert s['encaissements_sans_date']['nb'] == 0
    assert s['lignes']['211']['montant'] == 0

def test_s6_reliquat_de_ventilation_sur_la_derniere_annee(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S6', '2025-12', encaisse=3000, loyer=1000, charges=2000)
    _detail(db_test, 'FX-S6', '2025-12-30', 1000)
    _detail(db_test, 'FX-S6', '2026-01-05', 2000)
    assert _c211(2025) == 333
    assert _c211(2026) == 667
    assert _c211(2027) == 0
    assert _c211(2025) + _c211(2026) + _c211(2027) == 1000

    _depense_recuperable(db_test, 'D-S6-25', '2025-06-01', 5000)
    _depense_recuperable(db_test, 'D-S6-26', '2026-06-01', 5000)
    assert _provisions(2025) == 1000 - 333
    assert _provisions(2026) == 2000 - 667
    assert _c225(2025) == 0 and _c225(2026) == 0

def test_s6_trois_annees_le_reliquat_va_a_la_derniere(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S6T', '2025-12', encaisse=3000, loyer=1000, charges=2000)
    _detail(db_test, 'FX-S6T', '2025-12-30', 1000)
    _detail(db_test, 'FX-S6T', '2026-06-10', 1000)
    _detail(db_test, 'FX-S6T', '2027-01-05', 1000)
    assert [_c211(a) for a in (2025, 2026, 2027)] == [333, 333, 334]

def test_s7_flux_archive_exclu_meme_paye_dans_l_annee(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S7-ARCH', '2026-04', archive=1)
    _ligne(db_test, 'L-S7-ARCH', '2026-04-06', TOTAL, 'FX-S7-ARCH')
    _flux(db_test, 'FX-S7-OK', '2026-05', encaisse=40000, loyer=40000, charges=0)
    _ligne(db_test, 'L-S7-OK', '2026-05-06', 40000, 'FX-S7-OK')
    assert _c211(2026) == 40000

    _flux(db_test, 'FX-S7-ARCH2', '2025-12', archive=1)
    _ligne(db_test, 'L-S7-ARCH2', '2026-01-06', TOTAL, 'FX-S7-ARCH2')
    assert _c211(2026) == 40000

def test_s8_orphelin_facture_2025_paye_2026_compte_dans_flux_sans_bien_2026(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, avec_bien=False)
    _flux(db_test, 'FX-S8', '2025-12')
    _ligne(db_test, 'L-S8', '2026-01-05', TOTAL, 'FX-S8')
    s26 = _s2044(2026)['flux_sans_bien']
    s25 = _s2044(2025)['flux_sans_bien']
    assert s26['loyers_bruts'] == LOYER
    assert s26['provisions'] == CHARGES
    assert s26['nb_locataires'] == 1
    assert s25['loyers_bruts'] == 0
    assert s25['provisions'] == 0

def test_s8_orphelin_archive_exclu(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, avec_bien=False)
    _flux(db_test, 'FX-S8A', '2026-02', archive=1)
    _ligne(db_test, 'L-S8A', '2026-02-05', TOTAL, 'FX-S8A')
    s = _s2044(2026)['flux_sans_bien']
    assert s['loyers_bruts'] == 0 and s['nb_locataires'] == 0

def test_s9_ligne_bancaire_liee_a_une_depense_n_est_pas_un_paiement(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, "
        " montant, id_societe, recuperable, archive) "
        "VALUES ('DEP-S9', '2025-12-15', 'Assurance', 'Prime', ?, ?, 0, 0)",
        (TOTAL, SOC))
    conn.commit()
    conn.close()
    _flux(db_test, 'FX-S9', '2025-12', date_enc='2025-12-20')
    _ligne(db_test, 'L-S9', '2026-01-15', TOTAL, 'DEP-S9')
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['nb'] == 0

def test_s10_remboursement_date_par_date_encaissement_de_la_meme_annee(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S10', '2025-12', encaisse=-10000, date_enc='2025-12-28')
    attendu = (-10000 * LOYER) // TOTAL
    assert attendu == -9284
    assert _c211(2025) == attendu
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['nb'] == 0

def test_s10_remboursement_date_d_une_autre_annee_reste_au_mois_facture(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S10X', '2025-12', encaisse=-10000, date_enc='2026-02-10')
    assert _c211(2025) == (-10000 * LOYER) // TOTAL
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['nb'] == 1

def test_s10_ligne_bancaire_de_signe_oppose_n_est_pas_valide(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S10B', '2025-12', encaisse=-10000, date_enc='2025-12-28')
    _ligne(db_test, 'L-S10B', '2026-01-20', 10000, 'FX-S10B')
    assert _c211(2025) == (-10000 * LOYER) // TOTAL
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['nb'] == 1

def test_s10_ligne_bancaire_negative_valide_l_encaissement_negatif(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-S10C', '2025-12', encaisse=-10000, date_enc='2025-12-31')
    _ligne(db_test, 'L-S10C', '2026-01-20', -10000, 'FX-S10C')
    assert _c211(2026) == (-10000 * LOYER) // TOTAL
    assert _c211(2025) == 0

@pytest.mark.parametrize('statut', ['Rapproché', 'Rapproché (nom)', 'Rapproché (approx)'],
                         ids=['rapproche', 'rapproche_nom', 'rapproche_approx'])
def test_statuts_rapproches_acceptes(db_test, statut):
    _societe(db_test)
    _flux(db_test, 'FX-ST', '2025-12', date_enc='2025-12-31')
    _ligne(db_test, 'L-ST', '2026-01-05', TOTAL, 'FX-ST', statut=statut)
    assert _c211(2026) == LOYER

def test_statut_non_rapproche_ecarte(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-NR', '2025-12', date_enc='2025-12-31')
    _ligne(db_test, 'L-NR', '2026-01-05', TOTAL, 'FX-NR', statut='Non rapproché')
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0

@pytest.mark.parametrize('colonne', ['id_transaction', 'id_transaction_matched'],
                         ids=['colonne_id_transaction', 'colonne_matched'])
def test_deux_colonnes_de_lien(db_test, colonne):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-COL', '2025-12', date_enc='2025-12-31')
    _ligne(db_test, 'L-COL', '2026-01-05', TOTAL, 'FX-COL', colonne=colonne)
    assert _c211(2026) == LOYER
    assert _c211(2025) == 0

def test_ligne_liee_par_les_deux_colonnes_comptee_une_fois(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-2C', '2025-12', date_enc='2025-12-31')
    _ligne(db_test, 'L-2C', '2026-01-05', TOTAL, 'FX-2C', colonne='les_deux')
    assert _c211(2026) == LOYER

def test_ligne_bancaire_a_date_invalide_rend_la_source_invalide(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-DI', '2025-12', date_enc='2026-01-09')
    _ligne(db_test, 'L-DI', '', TOTAL, 'FX-DI')
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    assert _s2044(2025)['encaissements_a_confirmer']['nb'] == 1

def test_temoin_hors_annee_dans_les_deux_sens(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-H1', '2025-12')
    _ligne(db_test, 'L-H1', '2026-01-05', TOTAL, 'FX-H1')
    _flux(db_test, 'FX-H2', '2026-02', encaisse=40000, loyer=40000, charges=0)
    _ligne(db_test, 'L-H2', '2026-02-06', 40000, 'FX-H2')
    h25 = _s2044(2025)['encaissements_hors_annee']
    h26 = _s2044(2026)['encaissements_hors_annee']
    assert h25 == {'factures_payes_ailleurs': {'nb': 1, 'montant': TOTAL},
                   'payes_ici_factures_ailleurs': {'nb': 0, 'montant': 0}}
    assert h26 == {'factures_payes_ailleurs': {'nb': 0, 'montant': 0},
                   'payes_ici_factures_ailleurs': {'nb': 1, 'montant': TOTAL}}

def test_temoin_trop_percus_flux_de_l_annee_seulement(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-T1', '2026-03', encaisse=90000, date_enc='2026-03-05')
    _flux(db_test, 'FX-T2', '2026-04', date_enc='2026-04-05')
    _flux(db_test, 'FX-T3', '2025-03', encaisse=90000, date_enc='2025-03-05')
    t = _s2044(2026)['trop_percus']
    assert t == {'nb': 1, 'excedent': 90000 - TOTAL}
    assert _s2044(2025)['trop_percus'] == {'nb': 1, 'excedent': 90000 - TOTAL}
    assert _c211(2026) == (90000 * LOYER) // TOTAL + LOYER

def test_note_assiette_dit_la_regle_de_l_annee_du_paiement(db_test):
    _societe(db_test)
    note = _s2044(2026)['note_assiette']
    assert "dans l'année où il est payé" in note and 'mois facturé' in note

def _a_confirmer(annee):
    return _s2044(annee)['encaissements_a_confirmer']

def test_r1_marquer_paye_en_retard_ne_change_pas_l_annee(app_test, db_test):
    """Documentation retirée de la version publique."""
    from datetime import date
    an_flux = date.today().year - 1
    _societe(db_test)
    _flux(db_test, 'FX-R1', f'{an_flux}-12', encaisse=0)
    r = app_test.post('/flux/FX-R1/marquer_paye')
    assert r.status_code in (302, 303)
    conn = sqlite3.connect(db_test)
    enc, dat = conn.execute("SELECT total_encaisse_reel, date_encaissement FROM "
                            "flux_financiers WHERE id_transaction='FX-R1'").fetchone()
    conn.close()
    assert dat == date.today().isoformat() and enc > 0
    assert _c211(an_flux) == (enc * LOYER) // TOTAL
    assert _c211(an_flux + 1) == 0
    assert _a_confirmer(an_flux)['nb'] == 1
    assert _a_confirmer(an_flux)['motifs'] == {
        'date_non_prouvee': 1, 'montant_different': 0}

    assert _s2044(an_flux)['encaissements_sans_date']['nb'] == 0

def test_r1_date_de_la_meme_annee_est_acceptee_sans_avertissement(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-R1B', '2025-12', date_enc='2025-12-28')
    assert _c211(2025) == LOYER
    assert _a_confirmer(2025)['nb'] == 0
    assert _s2044(2025)['encaissements_sans_date']['nb'] == 0

@pytest.mark.parametrize('date_enc,avertit', [
    ('2025-12-31', False), ('2026-01-01', True)], ids=['31_decembre', '01_janvier'])
def test_frontiere_date_d_encaissement_pour_un_flux_de_decembre(
        db_test, date_enc, avertit):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-FR', '2025-12', date_enc=date_enc)
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    assert (_a_confirmer(2025)['nb'] == 1) is avertit
    assert _a_confirmer(2026)['nb'] == 0

def test_r2_detail_de_montant_different_reste_au_mois_facture(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-R2', '2025-12')
    _detail(db_test, 'FX-R2', '2026-01-10', TOTAL - 40000)
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    c = _a_confirmer(2025)
    assert c == {'nb': 1, 'montant': TOTAL, 'mois': ['2025-12'],
                 'motifs': {'date_non_prouvee': 0, 'montant_different': 1}}
    assert _s2044(2025)['encaissements_sans_date']['nb'] == 0
    assert _a_confirmer(2026)['nb'] == 0

def test_r3_rapprochement_approche_de_montant_different(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-R3', '2025-12', date_enc='2026-01-03')
    _ligne(db_test, 'L-R3', '2026-01-02', 64521, 'FX-R3', statut='Rapproché (approx)')
    assert _c211(2025) == LOYER
    assert _c211(2026) == 0
    assert _a_confirmer(2025)['motifs'] == {
        'date_non_prouvee': 0, 'montant_different': 1}
    assert _s2044(2025)['encaissements_sans_date']['nb'] == 0

def test_a_confirmer_motif_montant_prime_sur_motif_date(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-2M', '2025-12', date_enc='2026-02-02')
    _detail(db_test, 'FX-2M', '2026-01-10', 10000)
    assert _a_confirmer(2025)['nb'] == 1
    assert _a_confirmer(2025)['motifs'] == {
        'date_non_prouvee': 0, 'montant_different': 1}

def test_a_confirmer_liste_les_mois_et_cumule_les_montants(db_test):
    _societe(db_test)
    _flux(db_test, 'FX-AC1', '2025-11', date_enc='2026-03-01')
    _flux(db_test, 'FX-AC2', '2025-12', encaisse=40000, loyer=40000, charges=0,
          date_enc='2026-03-01')
    _flux(db_test, 'FX-AC3', '2025-10', date_enc='2025-10-05')
    assert _a_confirmer(2025) == {
        'nb': 2, 'montant': TOTAL + 40000, 'mois': ['2025-11', '2025-12'],
        'motifs': {'date_non_prouvee': 2, 'montant_different': 0}}

def test_hors_annee_paiement_partage_sur_deux_annees(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-HA', '2025-12', encaisse=80000, loyer=72000, charges=8000)
    _detail(db_test, 'FX-HA', '2025-12-20', 40000)
    _detail(db_test, 'FX-HA', '2026-01-10', 40000)
    h26 = _s2044(2026)['encaissements_hors_annee']
    h25 = _s2044(2025)['encaissements_hors_annee']
    assert h26['payes_ici_factures_ailleurs'] == {'nb': 1, 'montant': 40000}
    assert h25['factures_payes_ailleurs'] == {'nb': 1, 'montant': 40000}

def _six_mois_de_credit_reporte(db_test):
    """Documentation retirée de la version publique."""
    report = 0
    for m in range(1, 7):
        _flux(db_test, f'FX-CR{m}', f'2026-0{m}', encaisse=67845,
              date_enc=f'2026-0{m}-05', report=report)
        report -= 3214

def test_trop_percu_report_negatif_chaine_credit_compte_une_fois(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _six_mois_de_credit_reporte(db_test)
    assert _s2044(2026)['trop_percus'] == {'nb': 6, 'excedent': 6 * 3214}

def test_trop_percu_report_positif_arriere_n_est_pas_un_trop_percu(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-RP1', '2026-02', encaisse=TOTAL + 10000, report=10000,
          date_enc='2026-02-05')
    assert _s2044(2026)['trop_percus'] == {'nb': 0, 'excedent': 0}
    _flux(db_test, 'FX-RP2', '2026-03', encaisse=TOTAL + 10000 + 500, report=10000,
          date_enc='2026-03-05')
    assert _s2044(2026)['trop_percus'] == {'nb': 1, 'excedent': 500}

def test_trop_percu_ne_lit_pas_total_appele(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-TA', '2026-03', encaisse=TOTAL, appele=0, date_enc='2026-03-05')
    assert _s2044(2026)['trop_percus']['nb'] == 0
    _flux(db_test, 'FX-TB', '2026-04', encaisse=TOTAL + 100, appele=TOTAL + 100,
          date_enc='2026-04-05')
    assert _s2044(2026)['trop_percus'] == {'nb': 1, 'excedent': 100}

def test_2072_transmet_les_temoins_de_la_2044(db_test):
    from db.fiscal import get_synthese_2072
    _societe(db_test)
    _flux(db_test, 'FX-72', '2026-05')
    s = get_synthese_2072(SOC, 2026)
    assert s['encaissements_sans_date'] == {
        'nb': 1, 'montant': TOTAL, 'mois': ['2026-05']}
    assert s['lignes']['1']['montant'] == LOYER
    assert set(s['encaissements_hors_annee']) == {
        'factures_payes_ailleurs', 'payes_ici_factures_ailleurs'}
    assert s['trop_percus'] == {'nb': 0, 'excedent': 0}
    assert s['encaissements_a_confirmer']['nb'] == 0
    _flux(db_test, 'FX-72B', '2026-06', date_enc='2027-01-02')
    assert get_synthese_2072(SOC, 2026)['encaissements_a_confirmer']['nb'] == 1

def _page_2072(app_test, annee):
    resp = app_test.get(f'/fiscal/2072/{SOC}?annee={annee}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)

def _page_2044(app_test, annee):
    resp = app_test.get(f'/fiscal?societe={SOC}&annee={annee}')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)

def _bloc_span(html, testid):
    i = html.index(f'data-testid="{testid}"')
    return html[html.index('>', i) + 1:html.index('</span>', i)]

def _bloc(html, testid):
    i = html.index(f'data-testid="{testid}"')
    return html[html.rfind('<div', 0, i):html.index('</div>', i)]

@pytest.mark.parametrize('prefixe,page', [
    ('fiscal-2072', _page_2072), ('fiscal-synthese', _page_2044)],
    ids=['page_2072', 'page_2044'])
def test_pages_affichent_le_temoin_sans_date_seulement_si_present(
        app_test, db_test, prefixe, page):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-PG1', '2026-05')
    html = page(app_test, 2026)
    bloc = _bloc(html, f'{prefixe}-encaissements-sans-date')
    assert '2026-05' in bloc and '1 loyer(s) sans date' in ' '.join(bloc.split())
    assert '646,31' in bloc

@pytest.mark.parametrize('prefixe,page', [
    ('fiscal-2072', _page_2072), ('fiscal-synthese', _page_2044)],
    ids=['page_2072', 'page_2044'])
def test_pages_sans_temoin_quand_tout_est_date(app_test, db_test, prefixe, page):
    _societe(db_test)
    _flux(db_test, 'FX-PG2', '2026-05', date_enc='2026-05-06')
    html = page(app_test, 2026)
    assert f'{prefixe}-encaissements-sans-date' not in html
    assert f'{prefixe}-encaissements-hors-annee' not in html
    assert f'{prefixe}-trop-percus' not in html

@pytest.mark.parametrize('prefixe,page', [
    ('fiscal-2072', _page_2072), ('fiscal-synthese', _page_2044)],
    ids=['page_2072', 'page_2044'])
def test_pages_affichent_hors_annee_et_trop_percus(app_test, db_test, prefixe, page):
    _societe(db_test)
    _flux(db_test, 'FX-PG3', '2025-12')
    _ligne(db_test, 'L-PG3', '2026-01-05', TOTAL, 'FX-PG3')
    _flux(db_test, 'FX-PG4', '2026-03', encaisse=90000, date_enc='2026-03-05')
    html = page(app_test, 2026)
    hors = ' '.join(_bloc(html, f'{prefixe}-encaissements-hors-annee').split())
    assert 'payé(s) en 2026' in hors and '646,31' in hors
    trop = ' '.join(_bloc(html, f'{prefixe}-trop-percus').split())
    assert '1 loyer(s) encaissé(s) au-delà' in trop and '253,69' in trop

@pytest.mark.parametrize('prefixe,page', [
    ('fiscal-2072', _page_2072), ('fiscal-synthese', _page_2044)],
    ids=['page_2072', 'page_2044'])
def test_pages_bandeau_a_confirmer_geste_et_motifs(app_test, db_test, prefixe, page):
    """Documentation retirée de la version publique."""
    _societe(db_test)

    conn = sqlite3.connect(db_test)
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    conn.commit()
    conn.close()
    _flux(db_test, 'FX-PB1', '2025-12', date_enc='2026-01-09')
    _flux(db_test, 'FX-PB2', '2025-11')
    _detail(db_test, 'FX-PB2', '2025-11-20', 10000)
    html = page(app_test, 2025)
    bloc = ' '.join(_bloc(html, f'{prefixe}-encaissements-a-confirmer').split())
    assert '2 loyer(s)' in bloc
    assert '2025-11, 2025-12' in bloc

    assert 'date non confirmée' in bloc and 'différent de l\'encaissé' in bloc

    geste = ' '.join(_bloc_span(html, f'{prefixe}-geste-a-confirmer').split())
    assert 'importez le relevé bancaire (rapprochement automatique)' in geste
    assert 'remettez' not in geste
    assert '« Détail paiements »' in geste and '« sans date confirmée »' in geste
    assert 'récapitulatif de l\'import' in geste and 'approché' in geste
    assert 'même mois' not in html
    assert 'Annuler ce rapprochement' not in bloc

    assert 'alert-warning' in html[html.rfind('<div', 0, html.index(
        f'{prefixe}-encaissements-a-confirmer')):html.index(f'{prefixe}-encaissements-a-confirmer')]
    html_vide = page(app_test, 2026)
    assert f'{prefixe}-encaissements-a-confirmer' not in html_vide
    assert f'{prefixe}-geste-a-confirmer' not in html_vide

class _DateFigee(__import__('datetime').date):
    """Documentation retirée de la version publique."""
    @classmethod
    def today(cls):
        return cls(2027, 1, 12)

@pytest.fixture
def jour_fige(monkeypatch):
    for chemin in ('routes.flux.date', 'validators.date', 'db.loyers.date'):
        monkeypatch.setattr(chemin, _DateFigee)

def _flashes(client):
    with client.session_transaction() as sess:
        return list(sess.get('_flashes', []))

def _marquer_paye(client, id_flux):
    r = client.post(f'/flux/{id_flux}/marquer_paye')
    assert r.status_code == 302
    return r

def _modifier_encaisse_a_zero(client, id_flux, mois):
    r = client.post(f'/flux/{id_flux}/modifier', data={
        'id_locataire': LOC, 'mois_facturation': mois,
        'loyer_hc_appele': '600,00', 'charges_appelees': '46,31',
        'total_encaisse_reel': '0', 'date_encaissement': '',
        'type_document': 'Quittance', 'notes_paiement': ''})
    return r

def _detail_paiement(client, id_flux, date_p, montant_euros, jeton):
    return client.post(f'/flux/{id_flux}/paiement', data={
        'montant': montant_euros, 'date_paiement': date_p,
        'mode_paiement': 'Virement', 'soumission_paiement': jeton})

def test_geste_marquer_paye_puis_modifier_puis_detail_paiements(
        app_test, db_test, jour_fige):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-GESTE', '2026-12', encaisse=0)
    _marquer_paye(app_test, 'FX-GESTE')
    assert _c211(2026) == LOYER and _c211(2027) == 0
    assert _a_confirmer(2026)['motifs'] == {
        'date_non_prouvee': 1, 'montant_different': 0}

    r = _modifier_encaisse_a_zero(app_test, 'FX-GESTE', '2026-12')
    assert r.status_code == 302, "Modifier refuse : " + r.get_data(as_text=True)[:300]
    assert _c211(2026) == 0
    assert _a_confirmer(2026)['nb'] == 0

    r = _detail_paiement(app_test, 'FX-GESTE', '2027-01-05', '646,31', 'b' * 32)
    assert r.status_code == 302
    assert not [m for c, m in _flashes(app_test) if c == 'danger']
    conn = sqlite3.connect(db_test)
    enc, dat, stat = conn.execute(
        "SELECT total_encaisse_reel, date_encaissement, statut_paiement "
        "FROM flux_financiers WHERE id_transaction='FX-GESTE'").fetchone()
    nb_details = conn.execute(
        "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction='FX-GESTE'"
    ).fetchone()[0]
    conn.close()
    assert (enc, nb_details, stat) == (TOTAL, 1, 'Soldé')
    assert _c211(2027) == LOYER
    assert _c211(2026) == 0
    assert _a_confirmer(2026)['nb'] == 0
    assert _s2044(2026)['encaissements_sans_date']['nb'] == 0
    h27 = _s2044(2027)['encaissements_hors_annee']
    assert h27['payes_ici_factures_ailleurs'] == {'nb': 1, 'montant': TOTAL}

def test_geste_le_detail_sans_remettre_l_encaisse_a_zero_double_tout(
        app_test, db_test, jour_fige):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _flux(db_test, 'FX-DOUBLE', '2026-12', encaisse=0)
    _marquer_paye(app_test, 'FX-DOUBLE')
    r = _detail_paiement(app_test, 'FX-DOUBLE', '2027-01-05', '646,31', 'c' * 32)
    assert r.status_code == 302
    conn = sqlite3.connect(db_test)
    enc = conn.execute("SELECT total_encaisse_reel FROM flux_financiers "
                       "WHERE id_transaction='FX-DOUBLE'").fetchone()[0]
    conn.close()
    assert enc == 2 * TOTAL

    assert _a_confirmer(2026)['motifs'] == {
        'date_non_prouvee': 0, 'montant_different': 1}
