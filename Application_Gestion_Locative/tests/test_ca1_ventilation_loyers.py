"""Documentation retirée de la version publique."""
import random
import sqlite3

import pytest

from db.loyers import (ajouter_paiement_detail, calculer_solde_chaine_independant,
                       generer_flux_mensuels)
from db.ventilation_loyers import (SQL_APPEL_PROPRE, SQL_FLUX_VIVANT, appel_propre_flux, sql_appel_propre,
                                   sql_flux_vivant, ventiler_chaine_locataire, ventiler_paiements)

LOYER, CHARGES = 60000, 4631
P = LOYER + CHARGES
M1, M2, M3, M4 = '2026-01', '2026-02', '2026-03', '2026-04'
MOIS = [M1, M2, M3, M4]

def _f(mois, enc=0, loyer=LOYER, charges=CHARGES, id_transaction=None, **autres):
    """Documentation retirée de la version publique."""
    d = {'id_transaction': id_transaction or f'Q-{mois}-L', 'mois_facturation': mois,
         'loyer_hc_appele': loyer, 'charges_appelees': charges, 'total_encaisse_reel': enc, 'taux_tva_pdm': None, 'tva_appelee': 0}
    d.update(autres)
    return d

def _quatre_mois(encs, ouverture=0, **kw):
    return ventiler_paiements([_f(m, e) for m, e in zip(MOIS, encs)], ouverture, **kw)

def _col(ventilation, champ):
    return [getattr(m, champ) for m in ventilation.mois]

def test_appel_propre_loyer_plus_charges_et_null_lu_comme_zero():
    assert appel_propre_flux(_f(M1)) == P

    assert appel_propre_flux({'loyer_hc_appele': None, 'charges_appelees': 5000, 'taux_tva_pdm': None, 'tva_appelee': 0}) == 5000
    assert appel_propre_flux({'loyer_hc_appele': 60000, 'charges_appelees': None, 'taux_tva_pdm': None, 'tva_appelee': 0}) == 60000

    assert appel_propre_flux({'loyer_hc_appele': -5000, 'charges_appelees': 0, 'taux_tva_pdm': None, 'tva_appelee': 0}) == -5000

def test_v8_franchise_zero_explicite_ne_ressuscite_pas_total_appele():
    """Documentation retirée de la version publique."""
    assert appel_propre_flux({'loyer_hc_appele': 0, 'charges_appelees': 0, 'total_appele': 129262, 'taux_tva_pdm': None, 'tva_appelee': 0}) == 0
    assert appel_propre_flux({'loyer_hc_appele': None, 'charges_appelees': None, 'total_appele': 129262, 'taux_tva_pdm': None, 'tva_appelee': 0}) == 0

def test_appel_propre_accepte_un_sqlite_row():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT 60000 AS loyer_hc_appele, 4631 AS charges_appelees, 999 AS total_appele, "
                       "0 AS remise_base, 0 AS remise_taxe, 0 AS tva_appelee").fetchone()
    assert appel_propre_flux(row) == P

    temoin = conn.execute("SELECT 60000 AS loyer_hc_appele, 4631 AS charges_appelees, 999 AS total_appele, "
                          "0 AS remise_base, 0 AS remise_taxe, 5000 AS tva_appelee").fetchone()
    assert appel_propre_flux(temoin) == 69631

    sans_tva = conn.execute("SELECT 60000 AS loyer_hc_appele, 4631 AS charges_appelees, 999 AS total_appele, "
                            "0 AS remise_base, 0 AS remise_taxe").fetchone()
    with pytest.raises(IndexError):
        appel_propre_flux(sans_tva)

    sans_remise = conn.execute("SELECT 60000 AS loyer_hc_appele, 4631 AS charges_appelees, 999 AS total_appele, "
                               "0 AS tva_appelee").fetchone()
    with pytest.raises(IndexError):
        appel_propre_flux(sans_remise)
    conn.close()

def test_fragments_sql_alias_et_texte():

    assert sql_appel_propre('f2') == ("(COALESCE(f2.loyer_hc_appele, 0) + COALESCE(f2.charges_appelees, 0) + "
                                      "COALESCE(f2.tva_appelee, 0) - "
                                      "COALESCE(f2.remise_base, 0) - COALESCE(f2.remise_taxe, 0))")
    assert SQL_APPEL_PROPRE == sql_appel_propre('f')
    assert sql_flux_vivant('x') == "(x.archive = 0)"
    assert SQL_FLUX_VIVANT == sql_flux_vivant('f')

def test_v1_s_inv_m3_paye_1500_puis_m1_paye_300_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([30000, 0, 150000, 0])
    assert _col(v, 'impute') == [64631, 64631, 50738, 0]
    assert _col(v, 'reste') == [0, 0, 13893, 64631]
    assert _col(v, 'solde_apres') == [34631, 99262, 13893, 78524]
    assert (v.solde_net, v.credit, v.reste_ouverture) == (78524, 0, 0)
    assert (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (2, M3)

def test_v1_s_tp_trop_percu_de_m1_couvre_m2_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([100000, 0, P, 0])
    assert _col(v, 'impute') == [64631, 64631, 35369, 0]
    assert _col(v, 'reste') == [0, 0, 29262, 64631]
    assert _col(v, 'solde_apres') == [-35369, 29262, 29262, 93893]
    assert v.solde_net == 93893
    assert (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (2, M3)

def test_v1_temoin_sans_paiement_rien_n_est_impute():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([0, 0, 0, 0])
    assert _col(v, 'impute') == [0, 0, 0, 0]
    assert _col(v, 'reste') == [P, P, P, P]
    assert v.solde_net == 4 * P and (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (4, M1)

def test_v1_temoin_tout_paye_aucun_reste():
    v = _quatre_mois([P, P, P, P])
    assert _col(v, 'reste') == [0, 0, 0, 0]
    assert (v.solde_net, v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (0, 0, None)

def test_v2_s_neg_remboursement_reduit_les_fonds_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([100000, -5000, 0, 0])
    assert _col(v, 'impute') == [64631, 30369, 0, 0]
    assert _col(v, 'reste') == [0, 34262, 64631, 64631]
    assert _col(v, 'solde_apres') == [-35369, 34262, 98893, 163524]
    assert v.solde_net == 163524

def test_v2_temoin_encaisse_zero_sur_m2_donne_le_reste_sans_remboursement():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([100000, 0, 0, 0])
    assert _col(v, 'reste') == [0, 29262, 64631, 64631]

def test_v2_remboursements_superieurs_aux_paiements_aucune_imputation_negative():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([0, -5000, 0, 0])
    assert _col(v, 'impute') == [0, 0, 0, 0]
    assert _col(v, 'reste') == [P, P + 5000, P, P]
    assert _col(v, 'reste_loyer') == [P, P, P, P]
    assert _col(v, 'remboursement_ne') == [0, 5000, 0, 0]
    assert _col(v, 'reste_remboursement') == [0, 5000, 0, 0]
    assert v.solde_net == 263524
    assert v.reste_ouverture == 0

def test_v2_remboursement_avec_dette_d_ouverture_ne_reduit_pas_la_dette_en_negatif():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([0, -5000, 0, 0], ouverture=10000)
    assert v.reste_ouverture == 10000
    assert _col(v, 'impute') == [0, 0, 0, 0]
    assert _col(v, 'reste') == [P, P + 5000, P, P]
    assert v.solde_net == 273524

def test_c5_remboursement_depasse_les_fonds_la_dette_nee_est_portee():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([10000, -30000, 0, 0])
    assert _col(v, 'impute') == [10000, 0, 0, 0]
    assert _col(v, 'reste') == [54631, P + 30000, P, P]
    assert _col(v, 'reste_loyer') == [54631, P, P, P]
    assert _col(v, 'remboursement_ne') == [0, 30000, 0, 0]
    assert _col(v, 'reste_remboursement') == [0, 30000, 0, 0]
    assert _col(v, 'solde_apres') == [54631, 149262, 213893, 278524]
    assert (v.solde_net, v.credit, v.reste_ouverture) == (278524, 0, 0)
    assert sum(_col(v, 'reste')) == v.solde_net

def test_c5_deux_remboursements_chacun_porte_sa_dette_datee():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([5000, -10000, -30000, 0])
    assert _col(v, 'impute') == [5000, 0, 0, 0]
    assert _col(v, 'reste') == [59631, P + 10000, P + 30000, P]
    assert _col(v, 'remboursement_ne') == [0, 10000, 30000, 0]
    assert v.solde_net == 293524 and sum(_col(v, 'reste')) == v.solde_net

def test_n2_excedent_de_remboursement_sur_un_mois_en_franchise_compte_comme_mois_a_reste():
    """Documentation retirée de la version publique."""
    v = ventiler_paiements([_f(M1, -5000, loyer=0, charges=0), _f(M2)], 0)
    assert _col(v, 'appele_propre') == [0, P]
    assert _col(v, 'encaisse_rattache') == [-5000, 0]
    assert _col(v, 'impute') == [0, 0]
    assert _col(v, 'reste') == [5000, P]
    assert _col(v, 'solde_apres') == [5000, 69631]
    assert (v.solde_net, v.credit, v.reste_ouverture) == (69631, 0, 0)
    assert (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (2, M1)
    _verifier_invariants(v)

def test_c5_temoin_v2_le_negatif_reduit_les_fonds_quand_ils_suffisent():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([100000, -5000, 0, 0])
    assert _col(v, 'reste') == [0, 34262, P, P]
    assert v.solde_net == 163524 and sum(_col(v, 'reste')) == v.solde_net

def test_v3_avoir_sur_m2_ajoute_aux_fonds_pure():
    """Documentation retirée de la version publique."""
    flux = [_f(M1), _f(M2, loyer=-5000, charges=0), _f(M3), _f(M4)]
    v = ventiler_paiements(flux, 0)
    assert _col(v, 'appele_propre') == [P, -5000, P, P]
    assert _col(v, 'impute') == [5000, 0, 0, 0]
    assert _col(v, 'reste') == [59631, 0, 64631, 64631]
    assert _col(v, 'solde_apres') == [64631, 59631, 124262, 188893]
    assert (v.solde_net, v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (188893, 3, M1)

def test_v4_ouverture_payee_avant_m1_s_rep_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([30000, 0, 0, 0], ouverture=10000)
    assert v.reste_ouverture == 0
    assert _col(v, 'impute') == [20000, 0, 0, 0]
    assert _col(v, 'reste') == [44631, P, P, P]
    assert _col(v, 'solde_apres') == [44631, 109262, 173893, 238524]
    assert v.solde_net == 238524

def test_v4_paiement_inferieur_a_l_ouverture_ne_couvre_aucun_mois():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([5000, 0, 0, 0], ouverture=10000)
    assert v.reste_ouverture == 5000
    assert _col(v, 'impute') == [0, 0, 0, 0]
    assert _col(v, 'reste') == [P, P, P, P]
    assert _quatre_mois([5000, 0, 0, 0], ouverture=0).mois[0].impute == 5000

def test_c3_avoir_disponible_pour_la_dette_d_ouverture_pure():
    """Documentation retirée de la version publique."""
    flux = [_f(M1), _f(M2, loyer=-5000, charges=0), _f(M3), _f(M4)]
    v = ventiler_paiements(flux, 10000)
    assert v.reste_ouverture == 5000
    assert _col(v, 'impute') == [0, 0, 0, 0]
    assert _col(v, 'reste') == [P, 0, P, P]
    assert _col(v, 'solde_apres') == [74631, 69631, 134262, 198893]
    assert (v.solde_net, v.credit, v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (198893, 0, 3, M1)

def test_v5_credit_d_ouverture_ajoute_aux_fonds_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([0, 0, 0, 0], ouverture=-10000)
    assert _col(v, 'impute') == [10000, 0, 0, 0]
    assert _col(v, 'reste') == [54631, P, P, P]
    assert (v.solde_net, v.credit, v.reste_ouverture) == (248524, 0, 0)

def test_v5_credit_net_apres_gros_paiement_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([400000, 0, 0, 0], ouverture=-10000)
    assert _col(v, 'reste') == [0, 0, 0, 0]
    assert (v.solde_net, v.credit, v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (-151476, 151476, 0, None)

def test_v6_borne_sur_m2_exclut_aussi_le_paiement_de_m3_s_inv_pure():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([30000, 0, 150000, 0], jusqu_au_mois=M2)
    assert [m.mois for m in v.mois] == [M1, M2]
    assert _col(v, 'reste') == [34631, 64631]
    assert v.solde_net == 99262

def test_v6_temoin_borne_sur_m3_inclut_le_paiement_de_m3():
    """Documentation retirée de la version publique."""
    v = _quatre_mois([30000, 0, 150000, 0], jusqu_au_mois=M3)
    assert _col(v, 'reste') == [0, 0, 13893]
    complet = _quatre_mois([30000, 0, 150000, 0])
    assert _quatre_mois([30000, 0, 150000, 0], jusqu_au_mois=M4) == complet
    assert complet.solde_net == 78524

def test_v9_deux_flux_vivants_le_meme_mois_inseres_a_l_envers_pure():
    """Documentation retirée de la version publique."""
    flux = [_f(M2, enc=150000, loyer=100000, charges=0, id_transaction='Q-B'),
            _f(M2, enc=0, loyer=100000, charges=0, id_transaction='Q-A')]
    v = ventiler_paiements(flux, 0)
    assert [m.id_transaction for m in v.mois] == ['Q-A', 'Q-B']
    par_id = {m.id_transaction: m for m in v.mois}
    assert (par_id['Q-A'].impute, par_id['Q-A'].reste) == (100000, 0)
    assert (par_id['Q-B'].impute, par_id['Q-B'].reste) == (50000, 50000)
    assert [m.solde_apres for m in v.mois] == [100000, 50000]
    assert v.nb_mois_a_reste == 1

def test_c2_references_libres_dont_l_ordre_alphabetique_contredit_les_mois_pure():
    """Documentation retirée de la version publique."""
    flux = [_f(M1, 0, id_transaction='ZZZ-janvier'), _f(M2, 0, id_transaction='MMM-fevrier'),
            _f(M3, 100000, id_transaction='AAA-mars')]
    v = ventiler_paiements(flux, 0)
    assert [m.id_transaction for m in v.mois] == ['ZZZ-janvier', 'MMM-fevrier', 'AAA-mars']
    assert _col(v, 'impute') == [64631, 35369, 0]
    assert _col(v, 'reste') == [0, 29262, P]
    assert (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (2, M2)

def test_nb_mois_a_reste_compte_des_mois_distincts_pas_des_flux_pure():
    """Documentation retirée de la version publique."""
    meme_mois = ventiler_paiements([_f(M2, id_transaction='Q-A'), _f(M2, id_transaction='Q-B')], 0)
    assert (len(meme_mois.mois), meme_mois.nb_mois_a_reste, meme_mois.plus_ancien_mois_a_reste) == (2, 1, M2)
    deux_mois = ventiler_paiements([_f(M1), _f(M2)], 0)
    assert (deux_mois.nb_mois_a_reste, deux_mois.plus_ancien_mois_a_reste) == (2, M1)

def test_v9_mois_distincts_donnes_dans_le_desordre_sont_tries_pure():
    """Documentation retirée de la version publique."""
    ordre = [_f(M3, 0), _f(M1, 100000), _f(M2, 0)]
    v = ventiler_paiements(ordre, 0)
    assert [m.mois for m in v.mois] == [M1, M2, M3]
    assert _col(v, 'reste') == [0, 29262, P]

def _seed_locataire(db_path, id_loc, ouverture=0):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI CA1', 0)",
                 (f'soc_{id_loc}',))
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive) "
                 "VALUES (?, ?, '1 rue CA1', 40.0, 0)", (f'bien_{id_loc}', f'soc_{id_loc}'))
    conn.execute(
        "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "statut_locataire, loyer_hc_bail, charges_bail, solde_ouverture) "
        "VALUES (?, 'Locataire CA1', ?, '2024-01-01', 'Actif', ?, ?, ?)",
        (id_loc, f'bien_{id_loc}', LOYER, CHARGES, ouverture))
    conn.commit()
    conn.close()

def _tx(id_loc, rang):
    return f'Q-{MOIS[rang - 1]}-{id_loc}'

def _payer(id_loc, rang, montant):
    """Documentation retirée de la version publique."""
    ajouter_paiement_detail(_tx(id_loc, rang), f'{MOIS[rang - 1]}-15', montant, 'Virement', 'REF-CA1', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)

def _sql(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    conn.execute(requete, params)
    conn.commit()
    conn.close()

def _construire(db_path, id_loc, ouverture=0):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_path, id_loc, ouverture)
    for mois in MOIS:
        generer_flux_mensuels(mois)

def _v_base(db, loc): pass

def _v_rep(db, loc): _payer(loc, 1, 30000)

def _v_inv(db, loc):
    _payer(loc, 3, 150000)
    _payer(loc, 1, 30000)

def _v_ann(db, loc):
    _payer(loc, 3, 20000)
    _sql(db, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = ?", (_tx(loc, 2),))

def _v_fr(db, loc):
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0 WHERE id_transaction = ?",
         (_tx(loc, 2),))

def _v_tp(db, loc):
    _payer(loc, 1, 100000)
    _payer(loc, 3, P)

def _v_rap(db, loc):
    _payer(loc, 1, P)
    _payer(loc, 2, P)
    _sql(db, "UPDATE flux_financiers SET rapproche = 1 WHERE id_transaction = ?", (_tx(loc, 2),))

def _v_neg(db, loc):
    _payer(loc, 1, 100000)

    _sql(db, "UPDATE flux_financiers SET total_encaisse_reel = -5000 WHERE id_transaction = ?", (_tx(loc, 2),))

def _v_avoir(db, loc):
    _sql(db, "UPDATE flux_financiers SET loyer_hc_appele = -5000, charges_appelees = 0 WHERE id_transaction = ?",
         (_tx(loc, 2),))

def _v_ouv_neg(db, loc): _payer(loc, 1, 60000)

def _v_annule(db, loc):
    """Documentation retirée de la version publique."""
    _payer(loc, 1, 30000)
    _sql(db, "UPDATE flux_financiers SET statut_paiement = 'Annulé', total_encaisse_reel = 40000 "
             "WHERE id_transaction = ?", (_tx(loc, 3),))

VARIANTES = {
    'base': (0, _v_base, [0, 0, 0, 0], [P, P, P, P], [64631, 129262, 193893, 258524], 258524, MOIS),
    'rep': (10000, _v_rep, [20000, 0, 0, 0], [44631, P, P, P], [44631, 109262, 173893, 238524], 238524, MOIS),
    'inv': (0, _v_inv, [64631, 64631, 50738, 0], [0, 0, 13893, 64631], [34631, 99262, 13893, 78524], 78524, MOIS),

    'ann': (0, _v_ann, [20000, 0, 0], [44631, P, P], [64631, 109262, 173893], 173893, [M1, M3, M4]),

    'fr': (0, _v_fr, [0, 0, 0, 0], [P, 0, P, P], [64631, 64631, 129262, 193893], 193893, MOIS),
    'tp': (0, _v_tp, [64631, 64631, 35369, 0], [0, 0, 29262, 64631], [-35369, 29262, 29262, 93893], 93893, MOIS),
    'rap': (0, _v_rap, [64631, 64631, 0, 0], [0, 0, P, P], [0, 0, 64631, 129262], 129262, MOIS),
    'neg': (0, _v_neg, [64631, 30369, 0, 0], [0, 34262, P, P], [-35369, 34262, 98893, 163524], 163524, MOIS),

    'avoir': (0, _v_avoir, [5000, 0, 0, 0], [59631, 0, P, P], [64631, 59631, 124262, 188893], 188893, MOIS),

    'ouv_neg': (-10000, _v_ouv_neg, [64631, 5369, 0, 0], [0, 59262, P, P], [-5369, 59262, 123893, 188524], 188524, MOIS),

    'annule': (0, _v_annule, [64631, 5369, 0, 0], [0, 59262, P, P], [34631, 99262, 123893, 188524], 188524, MOIS),
}

@pytest.fixture
def semis(app_test, db_test):
    """Documentation retirée de la version publique."""
    def _fabriquer(nom, id_loc='loc_ca1'):
        ouverture, preparation, *_ = VARIANTES[nom]
        _construire(db_test, id_loc, ouverture)
        preparation(db_test, id_loc)
        return id_loc
    return _fabriquer

@pytest.mark.parametrize('nom', sorted(VARIANTES))
def test_chargeur_chiffres_a_la_main_sur_les_variantes(semis, nom):
    """Documentation retirée de la version publique."""
    _, _, imputes, restes, soldes, net, mois = VARIANTES[nom]
    loc = semis(nom)
    v = ventiler_chaine_locataire(loc)
    assert [m.mois for m in v.mois] == mois
    assert _col(v, 'impute') == imputes
    assert _col(v, 'reste') == restes
    assert _col(v, 'solde_apres') == soldes
    assert v.solde_net == net
    assert v.reste_ouverture == 0
    assert v.credit == max(0, -net)

@pytest.mark.parametrize('nom', sorted(VARIANTES))
def test_v10_invariant_solde_net_egal_formule_independante(semis, nom):
    """Documentation retirée de la version publique."""
    loc = semis(nom)
    assert ventiler_chaine_locataire(loc).solde_net == calculer_solde_chaine_independant(loc)
    for borne, suivant in zip(MOIS, MOIS[1:] + ['2026-05']):
        assert (ventiler_chaine_locataire(loc, jusqu_au_mois=borne).solde_net
                == calculer_solde_chaine_independant(loc, avant_mois=suivant)), (nom, borne)

def test_v10_temoin_le_cache_chaine_est_perime_la_ventilation_ne_le_lit_pas(semis, db_test):
    """Documentation retirée de la version publique."""
    loc = semis('inv')
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET solde_comptable = 43893, report_mois_precedent = 129262, "
                 "total_appele = 193893 WHERE id_transaction = ?", (_tx(loc, 3),))
    conn.commit()
    solde_cache_m3 = conn.execute("SELECT solde_comptable FROM flux_financiers WHERE id_transaction = ?",
                                  (_tx(loc, 3),)).fetchone()[0]
    conn.close()
    v = ventiler_chaine_locataire(loc)
    assert solde_cache_m3 != v.mois[2].solde_apres
    assert v.mois[2].solde_apres == 13893

def test_v6_s_inv_borne_a_m2_depuis_la_base(semis):
    """Documentation retirée de la version publique."""
    loc = semis('inv')
    v = ventiler_chaine_locataire(loc, jusqu_au_mois=M2)
    assert [m.mois for m in v.mois] == [M1, M2]
    assert _col(v, 'reste') == [34631, 64631]

def test_v7_flux_archive_exclu_du_chargeur(semis):
    """Documentation retirée de la version publique."""
    loc = semis('ann')
    v = ventiler_chaine_locataire(loc)
    assert [m.mois for m in v.mois] == [M1, M3, M4]
    assert v.solde_net == 173893

def test_v7_flux_annule_non_archive_compte_appel_et_encaisse(semis):
    """Documentation retirée de la version publique."""
    loc = semis('annule')
    v = ventiler_chaine_locataire(loc)
    assert [m.mois for m in v.mois] == MOIS
    assert v.mois[2].encaisse_rattache == 40000
    assert _col(v, 'reste') == [0, 59262, P, P]
    assert v.solde_net == 188524 == calculer_solde_chaine_independant(loc)

def test_v9_chargeur_ne_depend_pas_de_l_ordre_d_insertion(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'loc_v9')
    conn = sqlite3.connect(db_test)
    conn.execute("DROP INDEX IF EXISTS idx_unique_flux_loc_mois")
    for id_tx, enc in (('Q-ZB', 150000), ('Q-ZA', 0)):
        conn.execute(
            "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
            "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
            "VALUES (?, ?, 'loc_v9', 100000, 0, 100000, ?, 'En attente')", (id_tx, M2, enc))
    conn.commit()
    conn.close()
    v = ventiler_chaine_locataire('loc_v9')
    assert [m.id_transaction for m in v.mois] == ['Q-ZA', 'Q-ZB']
    assert _col(v, 'reste') == [0, 50000]

def test_chargeur_locataire_inconnu_ou_vide_renvoie_none(app_test, db_test):
    assert ventiler_chaine_locataire('loc_inexistant') is None
    assert ventiler_chaine_locataire('') is None
    assert ventiler_chaine_locataire(None) is None

def test_chargeur_locataire_sans_flux_ouverture_seule(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'loc_vide', ouverture=10000)
    v = ventiler_chaine_locataire('loc_vide')
    assert v is not None and v.mois == ()
    assert (v.solde_net, v.reste_ouverture, v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (10000, 10000, 0, None)
    assert v.solde_net == calculer_solde_chaine_independant('loc_vide')

def test_chargeur_accepte_une_connexion_fournie(semis, db_test):
    """Documentation retirée de la version publique."""
    loc = semis('inv')
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        assert ventiler_chaine_locataire(loc, conn=conn) == ventiler_chaine_locataire(loc)
    finally:
        conn.close()

def test_chargeur_deux_locataires_ne_se_melangent_pas(semis, db_test):
    """Documentation retirée de la version publique."""
    premier = semis('inv', 'loc_un')
    _seed_locataire(db_test, 'loc_deux')
    for mois in MOIS:
        generer_flux_mensuels(mois)
    v1 = ventiler_chaine_locataire(premier)
    v2 = ventiler_chaine_locataire('loc_deux')
    assert v1.solde_net == 78524
    assert v2.solde_net == 4 * P and _col(v2, 'impute') == [0, 0, 0, 0]

def test_c2_chargeur_references_libres_dont_l_ordre_alphabetique_contredit_les_mois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _construire(db_test, 'loc_ca1')
    renommage = {'ZZZ-janvier': 1, 'MMM-fevrier': 2, 'AAA-mars': 3, 'DDD-avril': 4}
    for nouvel_id, rang in renommage.items():
        _sql(db_test, "UPDATE flux_financiers SET id_transaction = ? WHERE id_transaction = ?",
             (nouvel_id, _tx('loc_ca1', rang)))
    ajouter_paiement_detail('AAA-mars', '2026-03-15', 100000, 'Virement', 'REF-CA1', '',
                            autoriser_trop_percu=True, autoriser_date_future=True)
    v = ventiler_chaine_locataire('loc_ca1')
    assert [m.id_transaction for m in v.mois] == ['ZZZ-janvier', 'MMM-fevrier', 'AAA-mars', 'DDD-avril']
    assert _col(v, 'reste') == [0, 29262, P, P]
    assert (v.nb_mois_a_reste, v.plus_ancien_mois_a_reste) == (3, M2)
    assert v.solde_net == 158524 == calculer_solde_chaine_independant('loc_ca1')

def _verifier_invariants(v):
    """Documentation retirée de la version publique."""
    assert v.reste_ouverture + sum(m.reste for m in v.mois) - v.credit == v.solde_net
    assert v.credit == max(0, -v.solde_net)
    assert v.reste_ouverture >= 0
    for m in v.mois:
        assert m.impute >= 0 and m.reste >= 0
        assert m.impute <= max(0, m.appele_propre)

        assert m.reste == m.reste_loyer + m.reste_remboursement
        assert 0 <= m.reste_loyer <= max(0, m.appele_propre)
        assert m.impute + m.reste_loyer == max(0, m.appele_propre)
        assert 0 <= m.reste_remboursement <= m.remboursement_ne
        assert m.impute_ouverture >= 0
        assert 0 <= m.versement_ouverture <= min(m.impute_ouverture, max(0, m.encaisse_rattache))

    if v.mois:
        assert sum(m.impute_ouverture for m in v.mois) == max(0, v.solde_ouverture) - v.reste_ouverture
    if v.mois:
        assert v.mois[-1].solde_apres == v.solde_net

@pytest.mark.parametrize('nom', sorted(VARIANTES))
def test_c5_invariant_des_restes_sur_toutes_les_variantes_du_chargeur(semis, nom):
    _verifier_invariants(ventiler_chaine_locataire(semis(nom)))

@pytest.mark.parametrize('encs,ouverture', [
    ([0, 0, 0, 0], 0), ([30000, 0, 150000, 0], 0), ([100000, 0, P, 0], 0), ([100000, -5000, 0, 0], 0),
    ([0, -5000, 0, 0], 0), ([0, -5000, 0, 0], 10000), ([10000, -30000, 0, 0], 0), ([5000, -10000, -30000, 0], 0),
    ([30000, 0, 0, 0], 10000), ([5000, 0, 0, 0], 10000), ([0, 0, 0, 0], -10000), ([400000, 0, 0, 0], -10000),
    ([P, P, P, P], 0), ([0, 0, 0, -20000], -10000)])
def test_c5_invariant_des_restes_sur_les_cas_purs(encs, ouverture):
    _verifier_invariants(_quatre_mois(encs, ouverture=ouverture))

def test_c5_invariant_des_restes_sur_les_avoirs_et_les_bornes_pures():
    flux = [_f(M1), _f(M2, loyer=-5000, charges=0), _f(M3, -2000), _f(M4)]
    for borne in (None, M1, M2, M3, M4):
        for ouverture in (0, 10000, -10000):
            _verifier_invariants(ventiler_paiements(flux, ouverture, jusqu_au_mois=borne))

def test_c5_invariant_des_restes_sur_500_tirages_a_graine_fixe():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261029)
    mois_possibles = [f'2026-0{k}' for k in range(1, 7)]
    for tirage in range(500):
        flux = []
        for rang in range(hasard.randint(0, 6)):
            flux.append({'id_transaction': f'T{tirage}-{hasard.randint(0, 99)}-{rang}',
                         'mois_facturation': hasard.choice(mois_possibles),
                         'loyer_hc_appele': hasard.choice([60000, 0, -5000, 12345, 64631, None]),
                         'charges_appelees': hasard.choice([0, 4631, None, -300]),
                         'total_encaisse_reel': hasard.choice([0, 0, 30000, 64631, 150000, -5000, -30000, None]), 'taux_tva_pdm': None, 'tva_appelee': 0})
        ouverture = hasard.choice([0, 10000, -10000, 100000, -100000])
        borne = hasard.choice([None] + mois_possibles)
        _verifier_invariants(ventiler_paiements(flux, ouverture, jusqu_au_mois=borne))
