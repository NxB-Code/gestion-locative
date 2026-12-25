"""Documentation retirée de la version publique."""
import pytest

import database as db
from db.core import get_db_context
from db.fiscal import _resultat_avant_amort_bic, get_synthese_fiscale_v2
from db.fiscal.amortissements import (
    initialiser_amortissements_bien, lire_travaux_engages, preparer_initialisation_amortissements,
    travaux_engages_par_bien,
)
from db.fiscal.exercice import bornes_exercice
from services.export_depenses_comptable import lire_lignes_fiscales
from tests.test_k2_dossier_comptable import _bien, _sql, _societe, _travail
from tests.test_lot_b2_amortissement_par_travaux import BIEN as BIEN_B2, _semer as _semer_b2, _travaux as _travaux_b2

SOC, BIEN = 'C3-S', 'C3-B'
TEXTE_FIN_MANQUANTE = "Date de fin des travaux manquante : saisissez-la pour que la dépense soit déduite."
TEXTE_HT_MANQUANT = "Montant hors taxe des travaux à saisir."
TEXTE_SANS_TVA = "Ce bien est noté loué sans TVA : ses travaux sont retenus TTC."

def _entite(db_test, regime='LMNP', assujettie=0, taux=0.0, cloture='31/12'):
    _societe(db_test, SOC, regime, cloture=cloture)
    _bien(db_test, BIEN, SOC)
    _sql(db_test, "UPDATE societes SET assujetti_tva = ? WHERE id_societe = ?", (assujettie, SOC))
    _sql(db_test, "UPDATE biens SET taux_tva = ? WHERE id_bien = ?", (taux, BIEN))

def _travail_c3(db_test, id_t, ttc, ht=None, **plus):
    _travail(db_test, id_t, BIEN, ttc, **plus)
    _sql(db_test, "UPDATE travaux SET montant_ht = ? WHERE id_travaux = ?", (ttc if ht is None else ht, id_t))

def _engage(annee):
    with get_db_context() as conn:
        ex = bornes_exercice(conn, SOC, annee)
        return travaux_engages_par_bien(conn, SOC, ex['debut'], ex['fin'])

def _lecteur(annee):
    with get_db_context() as conn:
        ex = bornes_exercice(conn, SOC, annee)
        return lire_travaux_engages(conn, SOC, ex['debut'], ex['fin'])

def _synthese(annee):
    return get_synthese_fiscale_v2(annee, SOC)['societes'][0]

def _codes(societe):
    return [p['code'] for p in societe.get('alertes_provisoires', [])]

def _point(societe, code):
    return next(p for p in societe.get('alertes_provisoires', []) if p['code'] == code)

def _export(annee):
    with get_db_context() as conn:
        return lire_lignes_fiscales(conn, SOC, annee)

def _travaux_exportes(lues):
    return {t['id_travaux']: t for t in lues['travaux']}

@pytest.mark.parametrize('regime', ['LMNP', 'LMP', 'IS'])
def test_c3_chantier_debut_2025_fin_2026_est_deduit_en_2026_et_pas_en_2025(db_test, regime):
    """Documentation retirée de la version publique."""
    _entite(db_test, regime)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2025-12-20', date_fin='2026-01-10')
    assert _engage(2025) == {}
    assert _engage(2026) == {BIEN: 50000}
    assert _synthese(2025)['lignes'][0]['travaux'] == 0
    assert _synthese(2026)['lignes'][0]['travaux'] == 50000

def test_c3_le_miroir_39c_suit_la_date_de_fin(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    with get_db_context() as conn:
        avant = {a: _resultat_avant_amort_bic(conn, SOC, a) for a in (2025, 2026)}
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2025-12-20', date_fin='2026-01-10')
    with get_db_context() as conn:
        apres = {a: _resultat_avant_amort_bic(conn, SOC, a) for a in (2025, 2026)}
    assert apres[2025] == avant[2025]
    assert apres[2026] == avant[2026] - 50000

def test_c3_date_fin_vide_n_est_jamais_deduit_et_le_point_le_dit(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    assert _engage(2026) == {} and _engage(2025) == {} and _engage(2027) == {}
    soc = _synthese(2026)
    assert soc['lignes'][0]['travaux'] == 0
    assert 'travaux_date_fin_manquante' in _codes(soc)
    point = _point(soc, 'travaux_date_fin_manquante')
    assert point['message'] == TEXTE_FIN_MANQUANTE and point['nombre'] == 1 and point['montant'] == 50000
    assert point['rend_provisoire'] is True
    assert TEXTE_FIN_MANQUANTE in soc['alertes']

def test_c3_travail_en_cours_sans_date_de_fin_ne_leve_aucun_point(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', statut='En cours')
    _travail_c3(db_test, 'C3-T2', 40000, date_debut='2026-03-01', statut='Planifié')
    _travail_c3(db_test, 'C3-T3', 30000, date_debut='2026-03-01', deductible=0)
    _travail_c3(db_test, 'C3-T4', 20000, date_debut='2026-03-01', archive=1)
    _travail_c3(db_test, 'C3-T5', 10000, date_debut='2026-03-01', amortissable=1)
    soc = _synthese(2026)
    assert 'travaux_date_fin_manquante' not in _codes(soc)
    assert _engage(2026) == {}

def test_c3_date_courte_aaaa_mm_est_comptee_dans_son_exercice(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2025-12', date_fin='2026-01')
    assert _engage(2025) == {} and _engage(2026) == {BIEN: 50000}

def test_c3_exercice_non_civil_suit_la_fin(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', cloture='30/06')
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2025-06-15', date_fin='2025-07-10')
    assert _engage(2025) == {} and _engage(2026) == {BIEN: 50000}

def test_d1_export_et_moteur_d_accord_sur_un_chantier_a_cheval(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2025-12-20', date_fin='2026-01-10')
    en_2026, en_2025 = _export(2026), _export(2025)
    assert _travaux_exportes(en_2026)['C3-T1']['deductible_centimes'] == 50000
    assert en_2026['total_deductible'] == sum(_engage(2026).values()) == 50000
    assert 'C3-T1' not in _travaux_exportes(en_2025)
    assert en_2025['total_deductible'] == sum(_engage(2025).values()) == 0

def test_d1_export_montre_un_travail_sans_date_de_fin_a_zero_avec_son_motif(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test)
    _travail_c3(db_test, 'C3-T1', 50000, date_debut='2026-03-01', date_fin='')
    lues = _export(2026)
    t = _travaux_exportes(lues)['C3-T1']
    assert t['deductible_centimes'] == 0 and 'fin' in t['motif'].lower()
    assert lues['total_deductible'] == sum(_engage(2026).values()) == 0

def test_d1_export_lit_le_montant_hors_taxe_du_moteur(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 110000, ht=100000, date_debut='2026-02-01', date_fin='2026-03-01')
    lues = _export(2026)
    assert _engage(2026) == {BIEN: 100000}
    assert _travaux_exportes(lues)['C3-T1']['deductible_centimes'] == 100000
    assert lues['total_deductible'] == 100000
    assert _synthese(2026)['lignes'][0]['travaux'] == 100000

def test_c3_societe_assujettie_et_bien_a_10_pour_cent_retient_le_hors_taxe(db_test):
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 440000, ht=400000, date_debut='2026-02-01', date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 400000}
    ligne = _lecteur(2026)[0]
    assert ligne['montant_retenu'] == 400000 and 'montant_ttc' not in ligne
    assert 'travaux_bien_sans_tva' not in [i['code'] for i in _synthese(2026).get('informations', [])]

def test_c3_taux_5_5_est_un_bien_a_la_tva(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=5.5)
    _travail_c3(db_test, 'C3-T1', 105500, ht=100000, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 100000}

def test_c3_garage_a_zero_pour_cent_d_une_societe_assujettie_reste_en_ttc_et_le_dit(db_test):
    _entite(db_test, assujettie=1, taux=0)
    _travail_c3(db_test, 'C3-T1', 120000, ht=100000, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 120000}
    infos = _synthese(2026).get('informations', [])
    info = next(i for i in infos if i['code'] == 'travaux_bien_sans_tva')
    assert info['message'] == TEXTE_SANS_TVA and info['id_bien'] == BIEN

def test_c3_garage_sans_travail_deduit_dans_l_exercice_n_a_pas_d_information(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=0)
    _travail_c3(db_test, 'C3-T1', 120000, ht=100000, date_fin='2025-03-01')
    assert 'travaux_bien_sans_tva' not in [i['code'] for i in _synthese(2026).get('informations', [])]

def test_c3_societe_non_assujettie_retient_le_ttc_meme_si_le_bien_est_a_10_pour_cent(db_test):
    _entite(db_test, assujettie=0, taux=10)
    _travail_c3(db_test, 'C3-T1', 440000, ht=400000, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 440000}
    assert 'travaux_bien_sans_tva' not in [i['code'] for i in _synthese(2026).get('informations', [])]

def test_c3_hors_taxe_absent_rien_n_est_deduit_et_le_point_le_dit(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, assujettie=1, taux=10)
    _travail_c3(db_test, 'C3-T1', 110000, ht=0, date_fin='2026-03-01')
    assert _engage(2026) == {} and _lecteur(2026) == []
    soc = _synthese(2026)
    assert soc['lignes'][0]['travaux'] == 0
    point = _point(soc, 'travaux_montant_ht_manquant')
    assert point['message'] == TEXTE_HT_MANQUANT and point['nombre'] == 1 and point['montant'] == 110000
    assert point['rend_provisoire'] is True
    assert TEXTE_HT_MANQUANT in soc['alertes']
    export = _travaux_exportes(_export(2026))['C3-T1']
    assert export['deductible_centimes'] == 0 and 'hors taxe' in export['motif'].lower()

def test_c3_hors_taxe_absent_ne_leve_rien_pour_une_societe_non_assujettie_ni_un_bien_a_zero(db_test):
    _entite(db_test, assujettie=1, taux=0)
    _travail_c3(db_test, 'C3-T1', 110000, ht=0, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 110000}
    assert 'travaux_montant_ht_manquant' not in _codes(_synthese(2026))

def test_c3_is_assujettie_bien_taxe_retient_le_hors_taxe(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', assujettie=1, taux=20)
    _travail_c3(db_test, 'C3-T1', 120000, ht=100000, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 100000}

def test_c3_is_assujettie_bien_taxe_resultat_inchange_quand_ht_egale_ttc(db_test):
    """Documentation retirée de la version publique."""
    _entite(db_test, 'IS', assujettie=1, taux=20)
    _travail_c3(db_test, 'C3-T1', 100000, ht=100000, date_fin='2026-03-01')
    assert _engage(2026) == {BIEN: 100000}

def _assujettir_b2(flag, taux):
    db.execute("UPDATE societes SET assujetti_tva = ? WHERE id_societe = 'S-B2'", (flag,))
    db.execute("UPDATE biens SET taux_tva = ? WHERE id_bien = ?", (taux, BIEN_B2))

def _ligne_amortie(id_travaux='TRV-1'):
    return next(l for l in preparer_initialisation_amortissements(BIEN_B2)['lignes'] if l.get('id_source') == id_travaux)

def test_q2_travaux_amortis_assujettie_et_bien_taxe_base_hors_taxe(db_test):
    _semer_b2([])
    _assujettir_b2(1, 10)
    _travaux_b2('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    assert _ligne_amortie()['valeur_origine'] == 1_000_000

def test_q2_travaux_amortis_assujettie_et_bien_a_zero_base_ttc_sans_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer_b2([])
    _assujettir_b2(1, 0)
    _travaux_b2('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    _travaux_b2('TRV-2', 'Garage', 600_000, '2025-04-15', 10, ht=0)
    lignes = {l['id_source']: l for l in preparer_initialisation_amortissements(BIEN_B2)['lignes']
              if l.get('id_source')}
    assert lignes['TRV-1']['valeur_origine'] == 1_200_000 and lignes['TRV-1']['statut'] == 'à créer'
    assert lignes['TRV-2']['valeur_origine'] == 600_000 and lignes['TRV-2']['statut'] == 'à créer'

def test_q2_travaux_amortis_societe_non_assujettie_base_ttc_meme_bien_taxe(db_test):
    _semer_b2([])
    _assujettir_b2(0, 10)
    _travaux_b2('TRV-1', 'Rénovation', 1_200_000, '2025-03-15', 10, ht=1_000_000)
    assert _ligne_amortie()['valeur_origine'] == 1_200_000
    assert initialiser_amortissements_bien(BIEN_B2)['crees'] == 1

def test_q2_travaux_amortis_et_travaux_en_charge_lisent_le_meme_lecteur_de_base(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import amortissements
    assert hasattr(amortissements, 'base_des_travaux_du_bien')
    _entite(db_test, assujettie=1, taux=10)
    with get_db_context() as conn:
        assert amortissements.base_des_travaux_du_bien(conn, SOC, BIEN) == 'HT'
    _sql(db_test, "UPDATE biens SET taux_tva = 0 WHERE id_bien = ?", (BIEN,))
    with get_db_context() as conn:
        assert amortissements.base_des_travaux_du_bien(conn, SOC, BIEN) == 'TTC'
