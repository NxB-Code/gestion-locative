"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

from db.core import get_db_context
from db.fiscal import get_synthese_2044, get_synthese_2072, get_synthese_fiscale_v2
from db.constats_charges import (
    ConstatInvalide, MIGRATION_ID, carte_constats, enregistrer_constat, jours_vacants, lire_225,
    lire_montant_saisi, points_constats, proposer_depart, proposer_vacance, refus_recuperable, retirer_constat,
)

SOC = 'SOC-H2'
ANNEE = 2026
TOTAL_225 = 33400

REVENU_AVANT = 606000
ANCIENNE_225_SEMIS = 126500
CODES_225 = {'constat_depart_a_valider', 'constat_vacance_a_valider', 'bail_non_saisi', 'depart_sans_date',
             'deduction_ancienne_regle'}

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _societe(db, id_soc=SOC, regime='IR'):
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren, "
             "regime_fiscal_2026) VALUES (?, ?, ?, 0, '123456789', '2072-IR')", (id_soc, 'SCI ' + id_soc, regime))
    _sql(db, "INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, "
             "numero_fiscal) VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')",
         ('ASSO-' + id_soc, id_soc))

def _bien(db, id_bien, id_soc=SOC, statut='Loué'):
    _sql(db, "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
             "surface_m2, statut_bien, archive) VALUES (?, ?, ?, 70000, 5000, 45.0, ?, 0)",
         (id_bien, id_soc, 'Adresse ' + id_bien, statut))

def _locataire(db, id_loc, id_bien, entree='2024-01-01', statut='Actif', expiration='', archive=0):
    _sql(db, "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, ?, ?, ?, 70000, ?)",
         (id_loc, 'Locataire ' + id_loc, id_bien, entree, expiration, statut, archive))

def _historique(db, id_bien, id_loc, debut, fin):
    _sql(db, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) VALUES (?, ?, ?, ?)",
         (id_bien, id_loc, debut, fin))

def _loyers(db, id_loc, annee=ANNEE, loyer=70000, charges=5000, mois=range(1, 13)):
    for m in mois:
        _sql(db, "INSERT OR IGNORE INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                 "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)",
             (f'FLX-{id_loc}-{annee}-{m:02d}', f'{annee}-{m:02d}', id_loc, loyer, charges, loyer + charges,
              loyer + charges))

def _remboursement_provisions(db, id_loc, montant=5000, annee=ANNEE):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, archive) "
             "VALUES (?, ?, ?, 0, ?, 0, ?, 'Soldé', 0)",
         (f'FLX-{id_loc}-REMB', f'{annee}-12', id_loc, montant, -montant))

def _depense(db, id_dep, categorie, montant, date_dep='2026-03-01', id_soc=SOC, id_bien='BIEN-L1', recuperable=0,
             part_teom=None, archive=0):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, ?, ?, ?)",
         (id_dep, date_dep, categorie, montant, id_soc, id_bien, recuperable, archive, part_teom))

def _regularisation(db, id_reg, id_loc, annee, appelees, reelles, statut='Régularisé', archive=0):
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut, archive) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
         (id_reg, annee, id_loc, appelees, reelles, reelles - appelees, statut, archive))

def _semer(db):
    """Documentation retirée de la version publique."""
    _societe(db)

    _bien(db, 'BIEN-L1')
    _locataire(db, 'L1', 'BIEN-L1')
    _loyers(db, 'L1', mois=range(1, 12))
    _remboursement_provisions(db, 'L1')
    _depense(db, 'D-L1-COPRO', 'Charges de copropriété', 90000, '2026-06-15', recuperable=1)
    _depense(db, 'D-L1-TF1', 'Taxe foncière', 120000, '2026-10-01', part_teom=18000)
    _depense(db, 'D-L1-TF2', 'Taxe foncière', 60000, '2026-10-02', part_teom=None)
    _regularisation(db, 'REG-L1', 'L1', 2026, 60000, 90000)

    _bien(db, 'BIEN-L2', statut='Vacant')
    _locataire(db, 'L2', 'BIEN-L2', statut='Sorti')
    _historique(db, 'BIEN-L2', 'L2', '2024-01-01', '2026-12-31')

    _bien(db, 'BIEN-L3')
    _locataire(db, 'L3', 'BIEN-L3', statut='Sorti')
    _historique(db, 'BIEN-L3', 'L3', '2024-01-01', '2027-01-01')

    _bien(db, 'BIEN-L3B')
    _locataire(db, 'L3B', 'BIEN-L3B', expiration='2026-06-30')

    _bien(db, 'BIEN-L4', statut='Vacant')
    _locataire(db, 'L4', 'BIEN-L4', statut='Sorti')
    _historique(db, 'BIEN-L4', 'L4', '2024-01-01', '2026-06-30')
    _depense(db, 'D-L4-REC', 'Eau', 36500, '2026-10-15', id_bien='BIEN-L4', recuperable=1)

    _bien(db, 'BIEN-L5', statut='Disponible')
    _depense(db, 'D-L5-REC', 'Eau', 50000, '2026-05-10', id_bien='BIEN-L5', recuperable=1)

def _constater_semis(db):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    enregistrer_constat(SOC, ANNEE, 'depart', 0, id_locataire='L4')
    enregistrer_constat(SOC, ANNEE, 'vacance', 18400, id_bien='BIEN-L4')

@pytest.fixture
def semis(db_test):
    _semer(db_test)
    return db_test

def _225_2044(annee=ANNEE, id_soc=SOC):
    return get_synthese_2044(id_soc, annee)['lignes']['225']['montant']

def _225_2072(annee=ANNEE, id_soc=SOC):
    return get_synthese_2072(id_soc, annee)['lignes']['2e']['montant']

def _soc_v2(annee=ANNEE, id_soc=SOC):
    (soc,) = [s for s in get_synthese_fiscale_v2(annee, id_soc)['societes'] if s['id_societe'] == id_soc]
    return soc

def _225_v2(annee=ANNEE, id_soc=SOC):
    return _soc_v2(annee, id_soc)['lignes_formulaire']['225']

def _trois_vues(annee=ANNEE, id_soc=SOC):
    return _225_2044(annee, id_soc), _225_2072(annee, id_soc), _225_v2(annee, id_soc)

def _codes(annee=ANNEE, id_soc=SOC):
    return {p['code']: p for p in points_constats(id_soc, annee)}

def _ligne(carte, cle):
    (ligne,) = [l for l in carte['lignes'] if l['cle'] == cle]
    return ligne

def test_semis_trois_vues_donnent_la_meme_225_de_334_euros(semis):
    _constater_semis(semis)

    s2044, s2072, v2 = _trois_vues()

    assert (s2044, s2072, v2) == (TOTAL_225,) * 3
    assert s2044 != 0
    assert s2044 != ANCIENNE_225_SEMIS

def test_semis_sans_constat_la_225_vaut_zero_dans_les_trois_vues_et_les_points_apparaissent(semis):
    assert _trois_vues() == (0, 0, 0)

    codes = _codes()
    assert codes['constat_depart_a_valider']['nombre'] == 2
    assert (codes['constat_vacance_a_valider']['nombre'], codes['constat_vacance_a_valider']['montant']) == (1, 36500)
    assert (codes['bail_non_saisi']['nombre'], codes['bail_non_saisi']['montant']) == (1, 50000)
    assert 'depart_sans_date' not in codes and 'deduction_ancienne_regle' not in codes

    assert {'constat_depart_a_valider', 'constat_vacance_a_valider', 'bail_non_saisi'} <= \
        {a['code'] for a in get_synthese_2044(SOC, ANNEE)['alertes_provisoires']}
    assert {'constat_depart_a_valider', 'constat_vacance_a_valider', 'bail_non_saisi'} <= \
        {a['code'] for a in get_synthese_2072(SOC, ANNEE)['alertes_provisoires']}

def test_semis_chaque_constat_leve_son_point_et_les_autres_restent(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    assert _codes()['constat_depart_a_valider']['nombre'] == 1
    enregistrer_constat(SOC, ANNEE, 'depart', 0, id_locataire='L4')
    codes = _codes()
    assert 'constat_depart_a_valider' not in codes
    assert 'constat_vacance_a_valider' in codes and 'bail_non_saisi' in codes
    enregistrer_constat(SOC, ANNEE, 'vacance', 18400, id_bien='BIEN-L4')
    codes = _codes()
    assert 'constat_vacance_a_valider' not in codes and 'bail_non_saisi' in codes

def test_semis_revenu_net_baisse_exactement_de_la_225_dans_les_trois_vues(semis):
    avant_2044 = get_synthese_2044(SOC, ANNEE)
    avant_v2 = _soc_v2()
    forfait = avant_2044['lignes']['222']['montant']

    assert forfait == 2000

    assert (avant_2044['revenu_net'], avant_v2['totaux']['revenu_net']) == (REVENU_AVANT, REVENU_AVANT)

    _constater_semis(semis)
    apres_2044 = get_synthese_2044(SOC, ANNEE)
    apres_v2 = _soc_v2()

    assert (apres_2044['revenu_net'], apres_v2['totaux']['revenu_net']) == (REVENU_AVANT - TOTAL_225,) * 2
    assert avant_2044['revenu_net'] - apres_2044['revenu_net'] == TOTAL_225
    assert avant_v2['totaux']['revenu_net'] - apres_v2['totaux']['revenu_net'] == TOTAL_225
    assert apres_2044['total_charges'] - avant_2044['total_charges'] == TOTAL_225
    assert get_synthese_2072(SOC, ANNEE)['lignes']['2']['montant'] == apres_2044['total_charges']

def test_semis_227_et_information_des_recuperables_payees(semis):
    s = get_synthese_2044(SOC, ANNEE)

    assert s['lignes']['227']['montant'] == 162000
    rp = s['recuperables_payees']
    assert (rp['montant'], rp['nombre'], rp['dont_teom']) == (194500, 4, 18000)
    assert get_synthese_2072(SOC, ANNEE)['recuperables_payees'] == rp

def test_un_seul_lecteur_les_trois_vues_lisent_lire_225(semis):
    _constater_semis(semis)
    with get_db_context() as conn:
        lecture = lire_225(conn, SOC, ANNEE)

    assert lecture['montant'] == TOTAL_225 and lecture['nombre'] == 3
    assert lecture['par_motif'] == {'depart': 15000, 'vacance': 18400}
    assert get_synthese_2044(SOC, ANNEE)['constats_225']['montant'] == lecture['montant']

def test_b1_en_place_toute_l_annee_aucun_constat_aucun_point_225_zero(db_test):
    _societe(db_test)
    _bien(db_test, 'BIEN-L1')
    _locataire(db_test, 'L1', 'BIEN-L1')
    _loyers(db_test, 'L1', mois=range(1, 12))
    _remboursement_provisions(db_test, 'L1')
    _depense(db_test, 'D-COPRO', 'Charges de copropriété', 90000, '2026-06-15', recuperable=1)
    _regularisation(db_test, 'REG-L1', 'L1', 2026, 60000, 90000)

    assert _trois_vues() == (0, 0, 0)
    assert not (_codes().keys() & CODES_225)
    assert get_synthese_2044(SOC, ANNEE)['recuperables_payees']['montant'] == 90000

    from tests.test_lot_ventilation_encaisses_negatifs import _provisions_encaissees
    assert _provisions_encaissees(db_test, 'L1') == 50000
    assert 90000 - 50000 == 40000 != _225_2044()

def test_b1_pont_refuse_et_aucune_depense_229_pour_ce_locataire_en_place(db_test):
    from db.loyers import generer_depense_pour_regularisation

    _societe(db_test)
    _bien(db_test, 'BIEN-L1')
    _locataire(db_test, 'L1', 'BIEN-L1')
    _regularisation(db_test, 'REG-L1', 'L1', 2026, 60000, 90000)

    ok, message, id_dep = generer_depense_pour_regularisation('REG-L1')

    assert (ok, id_dep) == (False, None)
    assert 'locataire en place' in message
    assert _sql(db_test, "SELECT COUNT(*) FROM depenses") == [(0,)]
    assert get_synthese_2044(SOC, ANNEE)['lignes']['229']['montant'] == 0

def test_b2_depart_le_31_decembre_compte_en_2026_pas_en_2027(semis):
    enregistrer_constat(SOC, 2026, 'depart', 15000, id_locataire='L2')

    assert _trois_vues(2026) == (15000,) * 3
    assert _trois_vues(2027) == (0, 0, 0)
    with pytest.raises(ConstatInvalide, match='Aucun départ de ce locataire'):
        enregistrer_constat(SOC, 2027, 'depart', 15000, id_locataire='L2')
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(1,)]

def test_b3_depart_le_1er_janvier_2027_rien_en_2026_et_le_point_apparait_en_2027(semis):

    carte_2026 = carte_constats(SOC, 2026)
    assert 'depart:L3' not in {l['cle'] for l in carte_2026['lignes']}
    assert _codes(2026)['constat_depart_a_valider']['nombre'] == 2

    carte_2027 = carte_constats(SOC, 2027)
    assert 'depart:L3' in {l['cle'] for l in carte_2027['lignes']}
    assert _ligne(carte_2027, 'depart:L3')['date_evenement'] == '2027-01-01'
    assert _codes(2027)['constat_depart_a_valider']['nombre'] == 1

    with pytest.raises(ConstatInvalide, match='Aucun départ de ce locataire'):
        enregistrer_constat(SOC, 2026, 'depart', 100, id_locataire='L3')
    enregistrer_constat(SOC, 2027, 'depart', 100, id_locataire='L3')
    assert 'constat_depart_a_valider' not in _codes(2027)
    assert _trois_vues(2027) == (100,) * 3

def test_b3bis_une_echeance_de_bail_depassee_sans_sorti_n_est_pas_un_depart(semis):
    from db.operations import date_depart_fiscale

    assert date_depart_fiscale('L3B') is None
    assert 'depart:L3B' not in {l['cle'] for l in carte_constats(SOC, 2026)['lignes']}
    with pytest.raises(ConstatInvalide, match='Aucun départ'):
        enregistrer_constat(SOC, 2026, 'depart', 100, id_locataire='L3B')

    _sql(semis, "UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire='L3B'")
    assert date_depart_fiscale('L3B') == '2026-06-30'
    assert 'depart:L3B' in {l['cle'] for l in carte_constats(SOC, 2026)['lignes']}

def test_date_depart_fiscale_ordre_des_sources_et_valeurs_illisibles(db_test):
    from db.operations import date_depart_fiscale

    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti', expiration='2026-03-01')
    assert date_depart_fiscale('A') == '2026-03-01'
    _sql(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles) "
                  "VALUES ('R1', 'A', '2026-02-10')")
    assert date_depart_fiscale('A') == '2026-02-10'
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-01-20')
    assert date_depart_fiscale('A') == '2026-01-20'

    _locataire(db_test, 'Z', 'B', statut='Sorti', expiration='pas une date')
    assert date_depart_fiscale('Z') is None
    _locataire(db_test, 'Y', 'B', statut='Actif', expiration='2026-03-01')
    assert date_depart_fiscale('Y') is None
    assert date_depart_fiscale('INCONNU') is None

def test_un_sorti_sans_date_lisible_leve_le_point_d_et_laisse_la_carte_le_dire(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'Z', 'B', statut='Sorti', expiration='')

    assert _codes()['depart_sans_date']['nombre'] == 1
    assert [s['id_locataire'] for s in carte_constats(SOC, ANNEE)['sortis_sans_date']] == ['Z']

    _sql(db_test, "UPDATE locataires SET date_entree_bail='2027-02-01' WHERE id_locataire='Z'")
    assert 'depart_sans_date' not in _codes()

def test_b4_vacance_184_jours_proposition_184_euros_et_constat_valide(semis):
    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:BIEN-L4')

    assert (ligne['jours_vacants'], ligne['jours_annee'], ligne['base']) == (184, 365, 36500)
    assert ligne['proposition'] == 18400
    assert ligne['sans_occupant'] is False and ligne['constat'] is None

    enregistrer_constat(SOC, ANNEE, 'vacance', ligne['proposition'], id_bien='BIEN-L4')
    assert _225_2044() == 18400
    (detail,) = _sql(semis, "SELECT detail_proposition FROM constats_charges_non_recuperees")[0]
    assert json.loads(detail) == {'base': 36500, 'jours_vacants': 184, 'jours_annee': 365,
                                  'sans_occupant': False, 'proposition': 18400}

def test_b4_variante_sans_constat_le_point_b_reste_et_la_225_vaut_zero(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 0, id_locataire='L4')

    assert _225_2044() == 0
    assert _codes()['constat_vacance_a_valider']['nombre'] == 1

def test_le_bailleur_valide_un_autre_montant_que_la_proposition(semis):
    enregistrer_constat(SOC, ANNEE, 'vacance', 12345, id_bien='BIEN-L4')

    assert _trois_vues() == (12345,) * 3

def test_un_zero_calcule_ne_leve_aucun_point_seul_un_constat_saisi_le_fait(db_test):

    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-12-30')
    _depense(db_test, 'D', 'Eau', 100, '2026-05-01', id_bien='B', recuperable=1)

    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:B')
    assert (ligne['jours_vacants'], ligne['proposition']) == (1, 0)
    assert _codes()['constat_vacance_a_valider']['nombre'] == 1
    enregistrer_constat(SOC, ANNEE, 'vacance', 0, id_bien='B')
    assert 'constat_vacance_a_valider' not in _codes()
    assert _225_2044() == 0

def test_arrondi_demi_haut_et_annee_bissextile():

    assert proposer_vacance(183, 1, 366) == 1
    assert proposer_vacance(915, 1, 366) == 3
    assert proposer_vacance(36500, 184, 365) == 18400
    assert proposer_vacance(0, 184, 365) == 0 and proposer_vacance(36500, 0, 365) == 0
    assert jours_vacants([], 2028) == (366, 366)
    assert jours_vacants([(date(2028, 2, 28), date(2028, 3, 1))], 2028) == (366 - 3, 366)

def test_jours_vacants_intervalles_trou_central_chevauchement_et_bornes():
    debut_an, fin_an = date(2026, 1, 1), date(2026, 12, 31)
    assert jours_vacants([(None, None)], 2026) == (0, 365)
    assert jours_vacants([(None, date(2026, 6, 30))], 2026) == (184, 365)
    assert jours_vacants([(date(2026, 3, 1), None)], 2026) == (59, 365)

    assert jours_vacants([(None, date(2026, 3, 31)), (date(2026, 4, 15), None)], 2026) == (14, 365)

    assert jours_vacants([(None, date(2026, 8, 31)), (date(2026, 6, 1), None)], 2026) == (0, 365)
    assert jours_vacants([(None, date(2026, 6, 30)), (date(2026, 7, 1), None)], 2026) == (0, 365)

    assert jours_vacants([(None, date(2025, 12, 31))], 2026) == (365, 365)
    assert jours_vacants([(date(2027, 1, 1), None)], 2026) == (365, 365)
    assert (debut_an, fin_an) == (date(2026, 1, 1), date(2026, 12, 31))

def test_b5_un_bien_sans_aucun_occupant_ne_recoit_jamais_de_proposition_de_vacance(semis):
    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:BIEN-L5')

    assert ligne['sans_occupant'] is True and ligne['proposition'] is None
    assert ligne['base'] == 50000
    assert _codes()['bail_non_saisi']['nombre'] == 1
    assert 'BIEN-L5' not in [l['id_bien'] for l in carte_constats(SOC, ANNEE)['lignes']
                             if l['motif'] == 'vacance' and l['proposition']]
    assert _225_2044() == 0

def test_b5_le_bailleur_peut_valider_lui_meme_la_vacance_d_un_bien_sans_locataire_enregistre(semis):
    enregistrer_constat(SOC, ANNEE, 'vacance', 50000, id_bien='BIEN-L5', notes='bien réellement vacant')

    assert 'bail_non_saisi' not in _codes()
    assert _225_2044() == 50000
    (detail,) = _sql(semis, "SELECT detail_proposition FROM constats_charges_non_recuperees")[0]
    assert json.loads(detail)['sans_occupant'] is True and json.loads(detail)['proposition'] is None

@pytest.mark.parametrize('statut', ['Disponible', 'Vacant'])
def test_vacance_statut_courant_du_bien_ne_decide_pas_B4(db_test, statut):

    _societe(db_test)
    _bien(db_test, 'B', statut=statut)
    _locataire(db_test, 'A', 'B')
    _depense(db_test, 'D', 'Eau', 36500, '2026-05-01', id_bien='B', recuperable=1)

    assert 'vacance:B' not in {l['cle'] for l in carte_constats(SOC, ANNEE)['lignes']}
    assert not (_codes().keys() & CODES_225)
    assert _225_2044() == 0

def test_q4_la_proposition_de_vacance_ne_lit_que_les_recuperables_non_archives_de_l_annee(semis):

    _depense(semis, 'X-NONREC', 'Eau', 99900, '2026-10-16', id_bien='BIEN-L4', recuperable=0)
    _depense(semis, 'X-COPRO229', 'Charges de copropriété', 88800, '2026-10-17', id_bien='BIEN-L4', recuperable=0)
    _depense(semis, 'X-ARCH', 'Eau', 77700, '2026-10-18', id_bien='BIEN-L4', recuperable=1, archive=1)
    _depense(semis, 'X-2025', 'Eau', 66600, '2025-12-31', id_bien='BIEN-L4', recuperable=1)
    _depense(semis, 'X-2027', 'Eau', 55500, '2027-01-01', id_bien='BIEN-L4', recuperable=1)
    _depense(semis, 'X-DISTRIB', 'Distribution aux associés (non déductible)', 44400, '2026-10-19', id_bien='BIEN-L4',
             recuperable=1)
    _depense(semis, 'X-AUTRE-BIEN', 'Eau', 33300, '2026-10-20', id_bien='BIEN-L1', recuperable=1)

    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:BIEN-L4')

    assert ligne['base'] == 36500 and ligne['proposition'] == 18400

def test_la_part_teom_d_une_taxe_fonciere_entre_dans_la_base_de_vacance(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-06-30')
    _depense(db_test, 'D-TF', 'Taxe foncière', 120000, '2026-10-01', id_bien='B', part_teom=36500)
    _depense(db_test, 'D-TF-NULL', 'Taxe foncière', 120000, '2026-10-02', id_bien='B', part_teom=None)
    _depense(db_test, 'D-TF-REC', 'Taxe foncière', 10000, '2026-10-03', id_bien='B', recuperable=1, part_teom=9999)

    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:B')

    assert ligne['base'] == 36500 + 10000
    assert get_synthese_2044(SOC, ANNEE)['recuperables_payees']['dont_teom'] == 36500

def test_proposition_de_depart_par_composantes_et_plancher_zero(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-11-30')
    _loyers(db_test, 'A', mois=range(1, 12))
    _regularisation(db_test, 'R26', 'A', 2026, 55000, 90000)
    _regularisation(db_test, 'R25-ARCH', 'A', 2025, 1000, 777700, archive=1)
    _regularisation(db_test, 'R27', 'A', 2027, 1000, 888800)

    p = proposer_depart('A', 2026)

    assert (p['charges_reelles'], p['nb_regularisations'], p['provisions_encaissees']) == (90000, 1, 55000)
    assert p['proposition'] == 35000 and p['retenue_dg_charges'] == 0

    _sql(db_test, "UPDATE regularisations_charges SET charges_reelles=40000 WHERE id_reg='R26'")
    assert proposer_depart('A', 2026)['proposition'] == 0

    assert _ligne(carte_constats(SOC, ANNEE), 'depart:A')['proposition']['proposition'] == 0

def test_proposition_de_depart_le_remboursement_de_provisions_augmente_la_proposition(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-12-31')
    _loyers(db_test, 'A', mois=range(1, 12))
    _regularisation(db_test, 'R26', 'A', 2026, 60000, 65000)

    assert proposer_depart('A', 2026)['proposition'] == 10000
    _remboursement_provisions(db_test, 'A', 5000)
    assert proposer_depart('A', 2026)['proposition'] == 15000

def test_proposition_de_depart_provisions_des_annees_precedentes_comptent(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-02-28')
    _loyers(db_test, 'A', annee=2025)
    _loyers(db_test, 'A', annee=2026, mois=[1, 2])
    _regularisation(db_test, 'R25', 'A', 2025, 60000, 80000)
    _regularisation(db_test, 'R26', 'A', 2026, 10000, 30000)

    p = proposer_depart('A', 2026)

    assert (p['charges_reelles'], p['provisions_encaissees'], p['proposition']) == (110000, 70000, 40000)

def test_une_nouvelle_validation_met_le_meme_constat_a_jour_sans_doublon(semis):
    id1 = enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    id2 = enregistrer_constat(SOC, ANNEE, 'depart', 9900, id_locataire='L2', notes='corrigé')

    assert id1 == id2
    assert _sql(semis, "SELECT COUNT(*), montant, notes FROM constats_charges_non_recuperees") == [(1, 9900, 'corrigé')]
    assert _225_2044() == 9900

def test_un_constat_actif_par_locataire_et_par_annee_un_autre_motif_la_meme_annee_est_refuse(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')

    with pytest.raises(ConstatInvalide, match='la charge ne se déduit qu.une fois la même année'):
        enregistrer_constat(SOC, ANNEE, 'expulsion', 100, id_locataire='L2', date_evenement='2026-03-01')
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(1,)]

    enregistrer_constat(SOC, 2027, 'depart', 100, id_locataire='L3')
    enregistrer_constat(SOC, 2026, 'surendettement', 100, id_locataire='L3', date_evenement='2026-05-05')
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(3,)]

    retirer_constat(SOC, _sql(semis, "SELECT id_constat FROM constats_charges_non_recuperees WHERE id_locataire='L2'")[0][0])
    enregistrer_constat(SOC, ANNEE, 'expulsion', 100, id_locataire='L2', date_evenement='2026-03-01')
    assert _225_2044() == 100 + 100

def test_expulsion_2025_puis_depart_2026_est_permis_et_le_constat_2025_ne_leve_pas_le_point_de_2026(semis):

    enregistrer_constat(SOC, 2025, 'expulsion', 5000, id_locataire='L4', date_evenement='2025-11-01')

    assert _codes()['constat_depart_a_valider']['nombre'] == 2
    assert _ligne(carte_constats(SOC, ANNEE), 'depart:L4')['deja_constate_ailleurs'] is None
    enregistrer_constat(SOC, ANNEE, 'depart', 0, id_locataire='L4')
    assert _codes()['constat_depart_a_valider']['nombre'] == 1
    assert _225_2044(2025) == 5000 and _225_2044(ANNEE) == 0

def test_expulsion_et_surendettement_exigent_une_date_dans_l_annee_et_acceptent_un_locataire_en_place(semis):
    for date_invalide, motif in [('', 'date du jugement'), ('pas une date', 'date du jugement'),
                                 ('2025-12-31', 'n.est pas en 2026'), ('2027-01-01', 'n.est pas en 2026')]:
        with pytest.raises(ConstatInvalide, match=motif):
            enregistrer_constat(SOC, ANNEE, 'expulsion', 100, id_locataire='L1', date_evenement=date_invalide)
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

    enregistrer_constat(SOC, ANNEE, 'expulsion', 25000, id_locataire='L1', date_evenement='2026-12-31')

    assert _225_2044() == 25000
    (ligne,) = _sql(semis, "SELECT motif, date_evenement, id_bien FROM constats_charges_non_recuperees")
    assert ligne == ('expulsion', '2026-12-31', 'BIEN-L1')
    assert 'constat_depart_a_valider' in _codes()

def test_les_gardes_serveur_refusent_et_n_ecrivent_rien(semis):
    _societe(semis, 'SOC-AUTRE')
    _bien(semis, 'BIEN-AUTRE', 'SOC-AUTRE')
    _locataire(semis, 'LA', 'BIEN-AUTRE')
    cas = [
        (dict(id_societe=SOC, annee=ANNEE, motif='depart', montant_centimes=100, id_locataire='LA'), 'n.appartient pas'),
        (dict(id_societe=SOC, annee=ANNEE, motif='depart', montant_centimes=100, id_locataire='INCONNU'), 'n.appartient pas'),
        (dict(id_societe=SOC, annee=ANNEE, motif='vacance', montant_centimes=100, id_bien='BIEN-AUTRE'), 'n.appartient pas'),
        (dict(id_societe=SOC, annee=ANNEE, motif='vacance', montant_centimes=100, id_bien=''), 'n.appartient pas'),
        (dict(id_societe=SOC, annee=ANNEE, motif='inconnu', montant_centimes=100, id_locataire='L2'), 'Motif'),
        (dict(id_societe=SOC, annee=ANNEE, motif='depart', montant_centimes=-1, id_locataire='L2'), 'négatif'),
        (dict(id_societe=SOC, annee=1999, motif='depart', montant_centimes=1, id_locataire='L2'), 'Année invalide'),
        (dict(id_societe='SOC-INCONNUE', annee=ANNEE, motif='depart', montant_centimes=1, id_locataire='L2'), 'IR'),
    ]
    for kwargs, fragment in cas:
        with pytest.raises(ConstatInvalide, match=fragment):
            enregistrer_constat(**kwargs)
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

def test_une_societe_hors_ir_n_a_ni_point_ni_constat(db_test):
    _societe(db_test, regime='LMNP')
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-06-30')
    _depense(db_test, 'D', 'Eau', 36500, '2026-10-15', id_bien='B', recuperable=1)

    assert points_constats(SOC, ANNEE) == []
    assert not (get_synthese_2044(SOC, ANNEE)['alertes_provisoires'] and
                {a['code'] for a in get_synthese_2044(SOC, ANNEE)['alertes_provisoires']} & CODES_225)
    with pytest.raises(ConstatInvalide, match='IR'):
        enregistrer_constat(SOC, ANNEE, 'depart', 100, id_locataire='A')

@pytest.mark.parametrize('saisie, centimes', [('0', 0), ('0,00', 0), ('184', 18400), ('184,00', 18400), ('1 234,56', 123456),
                                              ('1.234,56', 123456), ('12.5', 1250)])
def test_montant_saisi_zero_accepte_et_formats_francais(saisie, centimes):
    assert lire_montant_saisi(saisie) == centimes

@pytest.mark.parametrize('saisie', ['', '   ', None, 'abc', '1 €', '-5', '12,3,4,5x'])
def test_montant_saisi_vide_illisible_ou_negatif_refuse(saisie):
    with pytest.raises(ConstatInvalide):
        lire_montant_saisi(saisie)

def test_retirer_un_constat_remet_le_point_et_ne_touche_ni_une_autre_societe_ni_un_constat_retire(semis):
    _societe(semis, 'SOC-AUTRE')
    id_constat = enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')

    with pytest.raises(ConstatInvalide, match="n'existe pas"):
        retirer_constat('SOC-AUTRE', id_constat)
    assert _225_2044() == 15000
    assert retirer_constat(SOC, id_constat) == ANNEE
    assert _225_2044() == 0 and _codes()['constat_depart_a_valider']['nombre'] == 2
    with pytest.raises(ConstatInvalide):
        retirer_constat(SOC, id_constat)
    assert _sql(semis, "SELECT archive, date_archive != '' FROM constats_charges_non_recuperees") == [(1, 1)]
    enregistrer_constat(SOC, ANNEE, 'depart', 7000, id_locataire='L2')
    assert _225_2044() == 7000

def test_le_lecteur_225_filtre_par_societe_annee_et_archive(semis):
    _societe(semis, 'SOC-AUTRE')
    _bien(semis, 'BIEN-AUTRE', 'SOC-AUTRE')
    _locataire(semis, 'LA', 'BIEN-AUTRE', statut='Sorti')
    _historique(semis, 'BIEN-AUTRE', 'LA', '2024-01-01', '2026-02-01')
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    enregistrer_constat(SOC, 2027, 'depart', 600, id_locataire='L3')
    enregistrer_constat('SOC-AUTRE', ANNEE, 'depart', 99900, id_locataire='LA')
    archive = enregistrer_constat(SOC, ANNEE, 'depart', 77700, id_locataire='L4')
    retirer_constat(SOC, archive)

    assert _trois_vues(ANNEE, SOC) == (15000,) * 3
    assert _trois_vues(2027, SOC) == (600,) * 3
    assert _trois_vues(ANNEE, 'SOC-AUTRE') == (99900,) * 3

def test_la_carte_liste_les_constats_valides_de_l_annee_seulement(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    enregistrer_constat(SOC, 2027, 'depart', 600, id_locataire='L3')

    carte = carte_constats(SOC, ANNEE)

    assert [(c['motif'], c['montant'], c['date_fr']) for c in carte['valides']] == [('depart', 15000, '31/12/2026')]
    assert carte['total'] == 15000 and carte['a_valider'] == 3
    assert [l['id_locataire'] for l in carte['locataires_choix']] == ['L1', 'L2', 'L3', 'L3B', 'L4']

def _page_2072(app_test, annee=ANNEE, id_soc=SOC):
    r = app_test.get(f'/fiscal/2072/{id_soc}?annee={annee}')
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _formulaire(page, cle):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(page, 'html.parser')
    (form,) = soupe.select(f'form[data-testid="fiscal-2072-constat-ligne"][data-cle="{cle}"]')
    champs = {i['name']: i.get('value', '') for i in form.select('input[name]')}
    return form['action'], champs

def test_la_page_2072_montre_la_carte_avec_une_ligne_par_depart_et_par_vacance(app_test, semis):
    page = _page_2072(app_test)
    soupe = BeautifulSoup(page, 'html.parser')

    assert soupe.select_one('#constats-225[data-testid="fiscal-2072-constats-225"]')
    cles = [f['data-cle'] for f in soupe.select('form[data-testid="fiscal-2072-constat-ligne"]')]
    assert cles == ['depart:L2', 'depart:L4', 'vacance:BIEN-L4', 'vacance:BIEN-L5']
    assert 'Charges non récupérées (ligne 225)' in page

    assert '184 jours vacants' in page and 'value="184.00"' in page
    assert 'Aucun locataire enregistré pour ce bien' in page
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

def test_chaque_formulaire_de_la_carte_porte_son_jeton_csrf_et_une_confirmation(app_test, semis):
    soupe = BeautifulSoup(_page_2072(app_test), 'html.parser')
    formulaires = soupe.select('#constats-225 form')

    assert len(formulaires) == 5
    for f in formulaires:
        assert f.select_one('input[name="csrf_token"]'), f
        assert f['method'] == 'post' and 'confirm(' in f['onsubmit']

def test_valider_un_depart_par_la_route_avec_les_champs_du_html_rendu(app_test, semis):
    action, champs = _formulaire(_page_2072(app_test), 'depart:L2')
    assert champs['motif'] == 'depart' and champs['id_locataire'] == 'L2' and champs['annee'] == '2026'

    r = app_test.post(action, data={**champs, 'montant': '150,00'}, follow_redirects=False)

    assert r.status_code == 302 and r.headers['Location'].endswith('#constats-225')
    assert _sql(semis, "SELECT motif, montant, id_bien, date_evenement FROM constats_charges_non_recuperees") == [
        ('depart', 15000, 'BIEN-L2', '2026-12-31')]
    page = _page_2072(app_test)
    assert 'Validé' in page and 'fiscal-2072-constat-valide-ligne' in page
    assert _225_2072() == 15000

def test_valider_zero_euro_est_un_constat_a_part_entiere_qui_leve_le_point(app_test, semis):
    action, champs = _formulaire(_page_2072(app_test), 'depart:L4')

    r = app_test.post(action, data={**champs, 'montant': '0'}, follow_redirects=False)

    assert r.status_code == 302
    assert _sql(semis, "SELECT montant FROM constats_charges_non_recuperees") == [(0,)]
    assert 'constat_depart_a_valider' in _codes() and _codes()['constat_depart_a_valider']['nombre'] == 1
    assert _225_2044() == 0

@pytest.mark.parametrize('saisie, fragment', [('', 'un champ vide'), ('abc', 'pas lisible'), ('-5', 'pas lisible'),
                                              ('12 €', 'pas lisible')])
def test_un_montant_vide_ou_illisible_est_refuse_sans_ecriture_et_reaffiche_la_saisie(app_test, semis, saisie, fragment):
    action, champs = _formulaire(_page_2072(app_test), 'depart:L2')

    r = app_test.post(action, data={**champs, 'montant': saisie})

    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert fragment in page
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]
    _, champs_apres = _formulaire(page, 'depart:L2')
    assert champs_apres['montant'] == saisie

def test_un_depart_hors_annee_ou_un_locataire_d_une_autre_societe_est_refuse_par_la_route(app_test, semis):
    _societe(semis, 'SOC-AUTRE')
    _bien(semis, 'BIEN-AUTRE', 'SOC-AUTRE')
    _locataire(semis, 'LA', 'BIEN-AUTRE')
    action = f'/fiscal/2072/{SOC}/constats-225'

    r1 = app_test.post(action, data={'annee': '2027', 'motif': 'depart', 'id_locataire': 'L2', 'montant': '10'})
    r2 = app_test.post(action, data={'annee': '2026', 'motif': 'depart', 'id_locataire': 'LA', 'montant': '10'})
    r3 = app_test.post(action, data={'annee': 'xxxx', 'motif': 'depart', 'id_locataire': 'L2', 'montant': '10'})

    assert r1.status_code == 200 and 'Aucun départ de ce locataire' in r1.get_data(as_text=True)
    assert r2.status_code == 200 and 'appartient pas à cette société' in r2.get_data(as_text=True)
    assert r3.status_code == 302
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

def test_valider_une_vacance_et_un_jugement_d_expulsion_par_la_route(app_test, semis):
    action, champs = _formulaire(_page_2072(app_test), 'vacance:BIEN-L4')
    assert champs['id_bien'] == 'BIEN-L4' and champs['motif'] == 'vacance'

    r1 = app_test.post(action, data={**champs, 'montant': '184,00'})
    r2 = app_test.post(action, data={'annee': '2026', 'motif': 'expulsion', 'id_locataire': 'L1',
                                     'date_evenement': '2026-09-09', 'montant': '75'})

    assert (r1.status_code, r2.status_code) == (302, 302)
    assert _225_2044() == 18400 + 7500
    page = _page_2072(app_test)
    assert "Jugement d'expulsion" in page and '09/09/2026' in page

def test_retirer_un_constat_par_la_route(app_test, semis):
    id_constat = enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    soupe = BeautifulSoup(_page_2072(app_test), 'html.parser')
    (form,) = [f for f in soupe.select('#constats-225 form') if f['action'].endswith(f'/{id_constat}/retirer')]
    assert form.select_one('input[name="csrf_token"]') and 'confirm(' in form['onsubmit']

    r = app_test.post(form['action'], data={}, follow_redirects=False)

    assert r.status_code == 302
    assert _225_2044() == 0 and _sql(semis, "SELECT archive FROM constats_charges_non_recuperees") == [(1,)]
    r2 = app_test.post(form['action'], data={}, follow_redirects=False)
    assert r2.status_code == 302

def test_la_route_refuse_une_societe_hors_ir_et_une_societe_inconnue(app_test, db_test):
    _societe(db_test, regime='LMNP')

    r1 = app_test.post(f'/fiscal/2072/{SOC}/constats-225', data={'annee': '2026', 'motif': 'vacance',
                                                                  'id_bien': 'B', 'montant': '1'})
    r2 = app_test.post('/fiscal/2072/INCONNUE/constats-225', data={'annee': '2026', 'montant': '1'})

    assert (r1.status_code, r2.status_code) == (302, 302)
    assert _sql(db_test, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

def test_la_page_2072_est_provisoire_tant_que_des_points_restent_et_plus_une_fois_tout_constate(app_test, semis):
    avant = _page_2072(app_test)
    assert 'data-alerte="constat_depart_a_valider"' in avant and 'data-alerte="bail_non_saisi"' in avant
    assert 'PROVISOIRE' in avant

    _constater_semis(semis)
    enregistrer_constat(SOC, ANNEE, 'vacance', 50000, id_bien='BIEN-L5')
    apres = _page_2072(app_test)

    for code in ('constat_depart_a_valider', 'constat_vacance_a_valider', 'bail_non_saisi'):
        assert f'data-alerte="{code}"' not in apres

def test_l_information_des_recuperables_payees_est_sur_la_2072_la_synthese_et_l_attestation(app_test, semis):
    page_2072 = _page_2072(app_test)
    assert 'data-testid="fiscal-2072-recuperables-neutres"' in page_2072
    assert '1 945,00' in page_2072.replace(' ', ' ') and 'neutres' in page_2072

    synthese = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}')
    assert synthese.status_code == 200
    assert 'data-testid="fiscal-synthese-recuperables-neutres"' in synthese.get_data(as_text=True)

    attestation = app_test.get(f'/fiscal/2072/{SOC}/attestation/ASSO-{SOC}?annee={ANNEE}')
    assert attestation.status_code == 200
    assert 'data-testid="attestation-recuperables-neutres"' in attestation.get_data(as_text=True)

def test_sans_recuperable_payee_aucune_ligne_d_information(app_test, db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B')

    assert 'fiscal-2072-recuperables-neutres' not in _page_2072(app_test)

def test_la_preparation_fiscale_porte_les_points_avec_un_geste_vers_la_carte(app_test, semis):
    from db.fiscal_preparation import get_preparation_fiscale
    from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base

    details = {d['code']: d for d in get_preparation_fiscale(SOC, ANNEE)['details_manques']}

    for code in ('constat_depart_a_valider', 'constat_vacance_a_valider', 'bail_non_saisi'):
        assert code in details and details[code]['gravite'] == 'a_verifier'
        geste = geste_donnee_base(details[code], SOC, ANNEE)
        assert geste['url'].startswith(f'/fiscal/2072/{SOC}?annee=2026&a_faire=constat_225')
        assert geste['url'].endswith('#constats-225') and geste['bouton'] and len(geste['bouton'].split()) <= 4
        assert phrase_donnee_base(details[code], ANNEE) != 'Donnée de base à compléter'
        page = app_test.get(geste['url'].split('#')[0])
        assert page.status_code == 200
        assert 'data-a-faire="constat_225"' in page.get_data(as_text=True)
    assert 'départ' in phrase_donnee_base(details['constat_depart_a_valider'], ANNEE)
    assert '2 départs' in phrase_donnee_base(details['constat_depart_a_valider'], ANNEE)

def test_les_gestes_des_points_d_et_f_et_leurs_bandeaux(app_test, db_test):
    from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base, CODES_A_FAIRE

    assert {'constat_225', 'deduction_ancienne'} <= CODES_A_FAIRE
    geste_d = geste_donnee_base({'code': 'depart_sans_date', 'nombre': 1}, SOC, ANNEE)
    geste_f = geste_donnee_base({'code': 'deduction_ancienne_regle', 'nombre': 2, 'montant': 33742}, SOC, ANNEE)
    assert 'a_faire=constat_225' in geste_d['url']
    assert geste_f['url'].startswith(f'/depenses?id_societe={SOC}&annee=2026&q=') and 'a_faire=deduction_ancienne' in geste_f['url']
    assert 'régularisation' in phrase_donnee_base({'code': 'deduction_ancienne_regle', 'nombre': 2, 'montant': 33742}, ANNEE)
    page = app_test.get(geste_f['url'])
    assert page.status_code == 200 and 'data-a-faire="deduction_ancienne"' in page.get_data(as_text=True)

def _form_depense(**surcharge):
    base = {'date_depense': '2026-05-05', 'montant': '400.00', 'categorie': 'Distribution aux associés (non déductible)',
            'libelle': 'Versement', 'id_societe': SOC, 'id_bien': 'BIEN-L1', 'recuperable': '1'}
    base.update(surcharge)
    return base

def test_refus_recuperable_pour_chaque_categorie_non_deductible_et_seulement_elles():
    from db.fiscal._commun import CATEGORIES_NON_DEDUCTIBLES

    for categorie in CATEGORIES_NON_DEDUCTIBLES:
        assert refus_recuperable(categorie, 1) and categorie in refus_recuperable(categorie, '1')
        assert refus_recuperable(categorie, 0) is None and refus_recuperable(categorie, '') is None
    for categorie in ('Taxe foncière', 'Eau', 'Charges de copropriété', 'Autre', '', None):
        assert refus_recuperable(categorie, 1) is None

def test_le_formulaire_refuse_une_distribution_cochee_recuperable_sans_ecriture_et_reaffiche(app_test, semis):
    avant = _sql(semis, "SELECT COUNT(*) FROM depenses")[0][0]

    r = app_test.post('/depenses/ajouter', data=_form_depense(libelle='Reste affiché'))

    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert "n'est pas déductible" in page and 'Reste affiché' in page
    assert _sql(semis, "SELECT COUNT(*) FROM depenses") == [(avant,)]

def test_le_formulaire_accepte_la_meme_depense_non_recuperable_et_une_taxe_recuperable(app_test, semis):
    r1 = app_test.post('/depenses/ajouter', data=_form_depense(recuperable='0', libelle='Versement 0'))

    r2 = app_test.post('/depenses/ajouter', data=_form_depense(categorie='Charges de copropriété', recuperable='1', libelle='Eau refacturée',
                                                               montant='401.00'))

    assert (r1.status_code, r2.status_code) == (302, 302)
    assert _sql(semis, "SELECT recuperable FROM depenses WHERE libelle IN ('Versement 0')") == [(0,)]
    assert _sql(semis, "SELECT recuperable FROM depenses WHERE libelle='Eau refacturée'") == [(1,)]

def test_modifier_refuse_de_cocher_recuperable_une_categorie_non_deductible(app_test, semis):
    _depense(semis, 'D-DISTRIB', 'Distribution aux associés (non déductible)', 40000, '2026-05-05', recuperable=0)

    r = app_test.post('/depenses/D-DISTRIB/modifier', data=_form_depense(libelle='Versement'))

    assert r.status_code == 200 and "n'est pas déductible" in r.get_data(as_text=True)
    assert _sql(semis, "SELECT recuperable FROM depenses WHERE id_depense='D-DISTRIB'") == [(0,)]

    r2 = app_test.post('/depenses/D-DISTRIB/modifier', data=_form_depense(categorie='Charges de copropriété', libelle='Eau'))
    assert r2.status_code == 302
    assert _sql(semis, "SELECT categorie, recuperable FROM depenses WHERE id_depense='D-DISTRIB'") == [('Charges de copropriété', 1)]

def test_le_formulaire_depense_dit_que_la_charge_recuperable_est_neutre(app_test, semis):
    page = app_test.get('/depenses/ajouter').get_data(as_text=True)

    assert 'neutre tant que le locataire est en place' in page and 'ligne 225' in page

def test_migration_inscrite_au_registre_apres_les_precedentes_et_non_tolerante():
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]

    assert MIGRATION_ID == '20261022_constats_charges_non_recuperees' and len(ids) == len(set(ids))
    assert ids.index('20261021_depenses_part_teom') < ids.index(MIGRATION_ID)
    assert [m for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID][0][2] is False

def test_migration_cree_la_table_sans_donnee_se_rejoue_et_garde_les_donnees(tmp_path):
    from db.constats_charges import migrer_constats_charges
    conn = sqlite3.connect(str(tmp_path / 'ancienne.db'))
    conn.execute("CREATE TABLE societes (id_societe TEXT PRIMARY KEY)")

    for _ in range(2):
        migrer_constats_charges(conn)
    conn.execute("INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, montant) "
                 "VALUES ('S', 'B', 'L', 2026, 'depart', 123)")
    migrer_constats_charges(conn)

    assert conn.execute("SELECT id_societe, montant, archive FROM constats_charges_non_recuperees").fetchall() \
        == [('S', 123, 0)]
    colonnes = {r[1] for r in conn.execute("PRAGMA table_info(constats_charges_non_recuperees)")}
    assert {'id_constat', 'id_societe', 'id_bien', 'id_locataire', 'annee', 'motif', 'date_evenement', 'montant',
            'detail_proposition', 'notes', 'date_saisie', 'archive', 'date_archive'} <= colonnes
    conn.close()

def test_une_base_neuve_a_la_table_et_la_migration_est_tracee(db_test):
    assert _sql(db_test, "SELECT name FROM sqlite_master WHERE name='constats_charges_non_recuperees'")
    assert _sql(db_test, "SELECT id FROM schema_migrations WHERE id='20261022_constats_charges_non_recuperees'")
    assert _sql(db_test, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]

def test_la_base_refuse_un_montant_negatif_un_motif_inconnu_et_les_doublons_actifs(db_test):
    _societe(db_test)
    insertion = ("INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, montant, "
                 "archive) VALUES (?, ?, ?, ?, ?, ?, ?)")
    with pytest.raises(sqlite3.IntegrityError):
        _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'depart', -1, 0))
    with pytest.raises(sqlite3.IntegrityError):
        _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'autre', 1, 0))

    _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'depart', 1, 0))
    with pytest.raises(sqlite3.IntegrityError):
        _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'depart', 2, 0))
    _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'depart', 2, 1))
    _sql(db_test, insertion, (SOC, 'B', 'L', 2027, 'depart', 2, 0))
    _sql(db_test, insertion, (SOC, 'B', 'L', 2026, 'expulsion', 2, 0))

    _sql(db_test, insertion, (SOC, 'BV', None, 2026, 'vacance', 1, 0))
    with pytest.raises(sqlite3.IntegrityError):
        _sql(db_test, insertion, (SOC, 'BV', None, 2026, 'vacance', 2, 0))
    _sql(db_test, insertion, (SOC, 'BV2', None, 2026, 'vacance', 2, 0))

def test_c1_un_constat_de_depart_dont_le_depart_a_change_d_annee_devient_a_revoir_et_reste_compte(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    assert 'constat_a_revoir' not in _codes()

    _sql(semis, "UPDATE historique_occupation SET date_fin='2027-03-01' WHERE id_locataire='L2'")

    point = _codes()['constat_a_revoir']
    assert (point['nombre'], point['montant']) == (1, 15000)
    assert 'départ' in point['message'] and "n'est plus enregistré en 2026" in point['message']
    assert point['libelle_lien'] == 'Revoir le constat' and point['lien'].endswith('#constats-225')
    assert _trois_vues() == (15000,) * 3
    (valide,) = carte_constats(SOC, ANNEE)['valides']
    assert valide['a_revoir'] and 'plus enregistré' in valide['a_revoir']

    retirer_constat(SOC, valide['id_constat'])
    assert 'constat_a_revoir' not in _codes() and _225_2044() == 0

def test_c1_un_locataire_qui_n_est_plus_de_la_societe_rend_aussi_son_constat_de_depart_a_revoir(semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    _sql(semis, "UPDATE locataires SET id_bien_affecte='BIEN-HORS' WHERE id_locataire='L2'")

    assert _codes()['constat_a_revoir']['nombre'] == 1

def test_c2_un_constat_de_vacance_dont_les_jours_vacants_sont_tombes_a_zero_devient_a_revoir(semis):
    enregistrer_constat(SOC, ANNEE, 'vacance', 18400, id_bien='BIEN-L4')
    assert 'constat_a_revoir' not in _codes()

    _locataire(semis, 'L4B', 'BIEN-L4', entree='2026-07-01')

    point = _codes()['constat_a_revoir']
    assert (point['nombre'], point['montant']) == (1, 18400) and 'aucun jour vacant' in point['message']
    assert _225_2044() == 18400
    assert 'vacance:BIEN-L4' in {l['cle'] for l in carte_constats(SOC, ANNEE)['lignes']}

def test_c2_un_bien_archive_rend_sa_vacance_a_revoir_mais_une_vacance_sans_occupant_ou_une_expulsion_ne_le_sont_pas(semis):
    enregistrer_constat(SOC, ANNEE, 'vacance', 50000, id_bien='BIEN-L5')
    enregistrer_constat(SOC, ANNEE, 'expulsion', 100, id_locataire='L1', date_evenement='2026-02-02')
    assert 'constat_a_revoir' not in _codes()

    enregistrer_constat(SOC, ANNEE, 'vacance', 18400, id_bien='BIEN-L4')
    _sql(semis, "UPDATE biens SET archive=1 WHERE id_bien='BIEN-L4'")

    assert 'constat_a_revoir' not in _codes()
    assert _225_2044() == 68500

def test_les_constats_a_revoir_ont_leur_geste_et_leur_phrase_et_la_page_les_montre(app_test, semis):
    from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    _sql(semis, "UPDATE historique_occupation SET date_fin='2027-03-01' WHERE id_locataire='L2'")

    detail = {'code': 'constat_a_revoir', 'nombre': 1, 'montant': 15000}
    geste = geste_donnee_base(detail, SOC, ANNEE)
    assert geste['url'].startswith(f'/fiscal/2072/{SOC}?annee=2026&a_faire=constat_225') and geste['bouton'] == 'Revoir le constat'
    assert 'à revoir' in phrase_donnee_base(detail, ANNEE) and '150,00' in phrase_donnee_base(detail, ANNEE)
    page = _page_2072(app_test)
    assert 'data-alerte="constat_a_revoir"' in page and 'fiscal-2072-constat-a-revoir' in page

def _depart_avec_pont(db):
    _societe(db)
    _bien(db, 'B')
    _locataire(db, 'A', 'B', statut='Sorti')
    _historique(db, 'B', 'A', '2024-01-01', '2026-03-31')
    _regularisation(db, 'R25', 'A', 2025, 60000, 90000)
    _depense(db, 'D-PONT', 'Charges de copropriété', 30000, '2025-12-20', id_bien='B')
    _sql(db, "UPDATE depenses SET id_regularisation_source='R25' WHERE id_depense='D-PONT'")

def test_c3_la_proposition_de_depart_retranche_les_depenses_deja_deduites_par_l_ancien_pont_et_les_affiche(app_test, db_test):
    _depart_avec_pont(db_test)

    p = proposer_depart('A', 2026)

    assert (p['charges_reelles'], p['deja_deduit_pont'], p['nb_pont']) == (90000, 30000, 1)
    assert p['proposition'] == 60000
    page = _page_2072(app_test)
    assert 'fiscal-2072-deja-deduit-pont' in page and '300,00' in page.replace(' ', ' ')

def test_c3_seules_les_depenses_de_pont_actives_du_locataire_et_des_annees_retenues_sont_retranchees(db_test):
    _depart_avec_pont(db_test)
    _depense(db_test, 'D-PONT-ARCH', 'Charges de copropriété', 11100, '2025-12-21', id_bien='B', archive=1)
    _sql(db_test, "UPDATE depenses SET id_regularisation_source='R25' WHERE id_depense='D-PONT-ARCH'")
    _locataire(db_test, 'AUTRE', 'B', statut='Actif')
    _regularisation(db_test, 'R-AUTRE', 'AUTRE', 2025, 1000, 5000)
    _depense(db_test, 'D-PONT-AUTRE', 'Charges de copropriété', 22200, '2025-12-22', id_bien='B')
    _sql(db_test, "UPDATE depenses SET id_regularisation_source='R-AUTRE' WHERE id_depense='D-PONT-AUTRE'")
    _regularisation(db_test, 'R27', 'A', 2027, 1000, 5000)
    _depense(db_test, 'D-PONT-27', 'Charges de copropriété', 33300, '2027-12-22', id_bien='B')
    _sql(db_test, "UPDATE depenses SET id_regularisation_source='R27' WHERE id_depense='D-PONT-27'")

    p = proposer_depart('A', 2026)

    assert (p['deja_deduit_pont'], p['nb_pont'], p['proposition']) == (30000, 1, 60000)

def test_c3_le_point_f_dit_de_faire_un_constat_de_depart_ou_d_archiver(db_test):
    _depart_avec_pont(db_test)

    point = _codes(2025)['deduction_ancienne_regle']

    assert 'constat de départ' in point['message'] and 'archivez la dépense' in point['message']
    assert 'ressaisi' not in point['message']
    bandeau = open('templates/_bandeau_a_faire.html', encoding='utf-8').read()
    assert 'ressaisissez-la' not in bandeau and 'faites un constat de départ' in bandeau

def test_verrou_le_point_f_ne_porte_que_sur_l_annee_examinee(db_test):
    _depart_avec_pont(db_test)

    assert 'deduction_ancienne_regle' in _codes(2025)
    assert 'deduction_ancienne_regle' not in _codes(2026)
    assert 'deduction_ancienne_regle' not in _codes(2024)

def _jours_vacants_du_bien(id_bien, annee):
    from db.constats_charges import _collecter, _situation_biens
    (s,) = [s for s in _situation_biens(_collecter(SOC, annee)) if s['id_bien'] == id_bien]
    return s['jours_vacants']

def test_c4_un_locataire_parti_puis_revenu_n_est_pas_un_bien_vacant_ni_un_depart(db_test):
    from db.operations import date_depart_fiscale
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', entree='2025-09-01', statut='Actif')
    _historique(db_test, 'B', 'A', '2024-01-01', '2025-06-01')
    _depense(db_test, 'D', 'Eau', 36500, '2026-05-01', id_bien='B', recuperable=1)

    assert date_depart_fiscale('A') is None
    assert 'vacance:B' not in {l['cle'] for l in carte_constats(SOC, 2026)['lignes']}
    assert _jours_vacants_du_bien('B', 2026) == 0
    assert not (_codes(2026).keys() & CODES_225)
    assert 'depart:A' not in {l['cle'] for l in carte_constats(SOC, 2025)['lignes']}

    assert _jours_vacants_du_bien('B', 2025) == 91

def test_c4_une_fin_anterieure_a_l_entree_la_plus_recente_est_ecartee_aussi_pour_l_echeance(db_test):
    from db.operations import date_depart_fiscale
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', entree='2025-09-01', statut='Sorti', expiration='2025-06-30')

    assert date_depart_fiscale('A') is None
    _sql(db_test, "UPDATE locataires SET date_expiration_bail='2025-09-01' WHERE id_locataire='A'")
    assert date_depart_fiscale('A') == '2025-09-01'

def test_c5_sans_regularisation_un_remboursement_de_provisions_ne_cree_aucune_proposition(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-12-31')
    _remboursement_provisions(db_test, 'A', 5000)

    p = proposer_depart('A', 2026)

    assert (p['charges_reelles'], p['provisions_encaissees'], p['proposition']) == (0, -5000, 0)

def test_c5_la_proposition_ne_depasse_jamais_les_charges_reelles_retenues(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-12-31')
    _regularisation(db_test, 'R26', 'A', 2026, 5000, 10000)
    _remboursement_provisions(db_test, 'A', 5000)

    assert proposer_depart('A', 2026)['proposition'] == 10000

def test_c6_un_successeur_entre_avant_l_annee_prouve_que_le_depart_est_anterieur(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'ANCIEN', 'B', entree='2020-01-01', statut='Sorti', expiration='')
    _locataire(db_test, 'SUCC', 'B', entree='2025-06-01', statut='Actif')

    assert 'depart_sans_date' not in _codes(2026)
    assert 'depart_sans_date' in _codes(2025)
    assert carte_constats(SOC, 2026)['sortis_sans_date'] == []

def test_c6_un_successeur_entre_pendant_ou_apres_l_annee_ou_plus_ancien_ne_prouve_rien(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'ANCIEN', 'B', entree='2020-01-01', statut='Sorti', expiration='')
    _locataire(db_test, 'SUCC', 'B', entree='2026-02-01', statut='Actif')
    assert _codes(2026)['depart_sans_date']['nombre'] == 1

    _sql(db_test, "UPDATE locataires SET date_entree_bail='2019-01-01' WHERE id_locataire='SUCC'")
    assert _codes(2026)['depart_sans_date']['nombre'] == 1

@pytest.mark.parametrize('saisie', ['1.234', '0,005', '12,345', '1 234,567', '0.001'])
def test_c7_plus_de_deux_decimales_est_refuse(saisie):
    with pytest.raises(ConstatInvalide, match='plus de deux décimales'):
        lire_montant_saisi(saisie)

@pytest.mark.parametrize('saisie, centimes', [('12,5', 1250), ('12.50', 1250), ('0,05', 5), ('1.234,56', 123456),
                                              ('12,345.67', 1234567), ('1 000', 100000), ('7', 700)])
def test_c7_deux_decimales_ou_moins_et_separateurs_de_milliers_restent_acceptes(saisie, centimes):
    assert lire_montant_saisi(saisie) == centimes

def test_c7_la_route_refuse_plus_de_deux_decimales_sans_ecriture_et_reaffiche_la_saisie(app_test, semis):
    action, champs = _formulaire(_page_2072(app_test), 'depart:L2')

    r = app_test.post(action, data={**champs, 'montant': '1.234'})

    assert r.status_code == 200 and 'plus de deux décimales' in r.get_data(as_text=True)
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(0,)]
    assert _formulaire(r.get_data(as_text=True), 'depart:L2')[1]['montant'] == '1.234'

def test_l_ecran_de_regularisation_renvoie_vers_la_carte_de_l_annee_du_depart_seulement_si_le_depart_est_lisible(app_test, semis):
    _regularisation(semis, 'REG-L2', 'L2', 2025, 1000, 5000)
    _regularisation(semis, 'REG-L1B', 'L1', 2025, 1000, 5000)

    parti = app_test.get('/regularisation/REG-L2/rapprochement').get_data(as_text=True)
    en_place = app_test.get('/regularisation/REG-L1B/rapprochement').get_data(as_text=True)

    assert f'href="/fiscal/2072/{SOC}?annee=2026#constats-225"' in parti and 'carte des constats 2026' in parti
    assert 'Charges non récupérées : déductibles au départ du locataire' in en_place
    assert 'regularisation-lien-constats' not in en_place
    for page in (parti, en_place):
        assert 'Ajouter aux d' not in page and 'case 225' not in page and 'cette génération' not in page

def test_le_bouton_retirer_porte_un_nom_accessible_avec_le_locataire_ou_le_bien_et_l_annee(app_test, semis):
    enregistrer_constat(SOC, ANNEE, 'depart', 15000, id_locataire='L2')
    enregistrer_constat(SOC, ANNEE, 'vacance', 100, id_bien='BIEN-L5')

    soupe = BeautifulSoup(_page_2072(app_test), 'html.parser')
    labels = sorted(b['aria-label'] for b in soupe.select('#constats-225 form button[aria-label]'))

    assert labels == ['Retirer le constat de Adresse BIEN-L5 2026', 'Retirer le constat de Locataire L2 2026']

def test_verrou_un_locataire_archive_sans_depart_n_est_pas_un_occupant(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', archive=1)
    _depense(db_test, 'D', 'Eau', 36500, '2026-05-01', id_bien='B', recuperable=1)

    ligne = _ligne(carte_constats(SOC, ANNEE), 'vacance:B')

    assert ligne['sans_occupant'] is True and ligne['proposition'] is None
    assert _codes()['bail_non_saisi']['nombre'] == 1

def test_verrou_les_provisions_encaissees_apres_le_depart_ne_comptent_pas(db_test):
    _societe(db_test)
    _bien(db_test, 'B')
    _locataire(db_test, 'A', 'B', statut='Sorti')
    _historique(db_test, 'B', 'A', '2024-01-01', '2026-03-31')
    _loyers(db_test, 'A', mois=[1, 2, 3])
    _loyers(db_test, 'A', annee=2027, mois=[1])
    _regularisation(db_test, 'R26', 'A', 2026, 10000, 20000)

    p = proposer_depart('A', 2026)

    assert (p['provisions_encaissees'], p['proposition']) == (15000, 5000)

def test_verrou_une_vacance_est_refusee_sur_un_bien_archive(semis):

    _sql(semis, "UPDATE biens SET archive=1 WHERE id_bien='BIEN-L4'")
    enregistrer_constat(SOC, ANNEE, 'vacance', 100, id_bien='BIEN-L4')
    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(1,)]
    _sql(semis, "UPDATE depenses SET archive=1 WHERE id_bien='BIEN-L4'")
    with pytest.raises(ConstatInvalide, match='archivé'):
        enregistrer_constat(SOC, ANNEE, 'vacance', 200, id_bien='BIEN-L4')

    assert _sql(semis, "SELECT COUNT(*) FROM constats_charges_non_recuperees") == [(1,)]
