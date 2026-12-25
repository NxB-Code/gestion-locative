"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.core import get_db_context
from db.fiscal import _resultat_avant_amort_bic, get_synthese_2044, get_synthese_2072, get_synthese_fiscale_v2
from db.fiscal.creances import bornes_annee_civile, recettes_dues
from tests.test_moteur_ir_unique import (  # noqa: F401 -- `semis` est une fixture réutilisée
    ANNEE as ANNEE_IR, LIGNES_ATTENDUES, SOC as SOC_IR, semis,
)

SOC = 'SOC-BA'
BM1, BM2 = 'BIEN-BA-1', 'BIEN-BA-2'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _donnees_anciennes(db, annee=2015):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', ?, '')",
         (str(annee),))

def _societe(db, id_soc=SOC, regime='LMNP', assujetti=0):
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, assujetti_tva) "
             "VALUES (?, ?, ?, ?)", (id_soc, 'Société ' + id_soc, regime, assujetti))

def _bien(db, id_bien, id_soc=SOC, deleguee=0, taux_tva=0, gestion_pct=0):
    _sql(db, "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, taxe_fonciere, "
             "assurance_annuelle, interet_emprunt, frais_gestion_pct, gestion_deleguee, taux_tva) "
             "VALUES (?, ?, ?, 60.0, 0, 0, 0, ?, ?, ?)",
         (id_bien, id_soc, 'Adresse ' + id_bien, gestion_pct, deleguee, taux_tva))

def _locataire(db, id_loc, id_bien):
    _sql(db, "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
             "date_entree_bail, statut_locataire, loyer_hc_bail) VALUES (?, ?, ?, '2024-01-01', 'Actif', 0)",
         (id_loc, 'Locataire ' + id_loc, id_bien))

_AUCUN = object()

def _flux(db, id_loc, mois, loyer=70000, charges=5000, encaisse=0, statut='Impayé', report=0, archive=0,
          total_appele=_AUCUN):
    """Documentation retirée de la version publique."""
    if total_appele is _AUCUN:
        total_appele = (loyer or 0) + (charges or 0) + report
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, report_mois_precedent, total_encaisse_reel, statut_paiement, archive) "
             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
         (f'FLX-{id_loc}-{mois}', mois, id_loc, loyer, charges, total_appele, report, encaisse, statut, archive))

def _du(db, debut, fin, id_soc=SOC, id_bien=None):
    with get_db_context() as conn:
        return recettes_dues(conn, id_soc, debut, fin, id_bien)

def _civile(db, annee, id_soc=SOC):
    return _du(db, *bornes_annee_civile(annee), id_soc=id_soc)

def _v2(annee, id_soc=SOC):
    return get_synthese_fiscale_v2(annee, id_soc)['societes'][0]

def _semer_lmnp(db):
    """Documentation retirée de la version publique."""
    _societe(db)
    _bien(db, BM1)
    _bien(db, BM2, deleguee=1)
    for loc, bien in (('LA', BM1), ('LB', BM1), ('LC', BM2)):
        _locataire(db, loc, bien)
    _flux(db, 'LA', '2025-09', statut='Annulé')
    _flux(db, 'LA', '2025-10', encaisse=75000, statut='Soldé')
    _flux(db, 'LA', '2025-11')
    _flux(db, 'LA', '2025-12', encaisse=75000, statut='Soldé')
    _flux(db, 'LB', '2025-12')
    _flux(db, 'LB', '2026-01', encaisse=150000, statut='Soldé', report=75000)
    _flux(db, 'LC', '2025-12')

@pytest.fixture
def lmnp(db_test):
    _semer_lmnp(db_test)
    return db_test

def test_semis_lmnp_exercice_2025_est_le_du_et_non_l_encaisse(lmnp):
    """Documentation retirée de la version publique."""
    s = _v2(2025)
    assert s['lignes_formulaire']['recettes_bic'] == 375000
    assert s['lignes_formulaire']['charges_bic'] == 25000
    assert s['lignes_formulaire']['resultat_avant_amort'] == 350000
    assert s['totaux']['loyers_bruts'] == 375000 and s['totaux']['revenu_net'] == 350000

    assert sum(l['loyers_encaisses'] for l in s['lignes']) == 150000 != s['totaux']['loyers_bruts']
    par_bien = {l['id_bien']: l['loyers_bruts'] for l in s['lignes']}
    assert par_bien == {BM1: 300000, BM2: 75000}

def test_semis_lmnp_exercice_2026_ne_compte_pas_l_arriere_du_report(lmnp):
    """Documentation retirée de la version publique."""
    s = _v2(2026)
    assert s['lignes_formulaire']['recettes_bic'] == 75000
    assert s['lignes_formulaire']['charges_bic'] == 5000
    assert s['lignes_formulaire']['resultat_avant_amort'] == 70000
    assert sum(l['loyers_encaisses'] for l in s['lignes']) == 150000

def test_la_note_d_assiette_dit_les_creances_acquises(lmnp):
    s = _v2(2025)
    notes = [a for a in s['alertes'] if a.startswith('Recettes : loyers et charges dus')]
    assert len(notes) == 1
    assert "créances acquises, CGI art. 38, 2 bis, a" in notes[0] and "payés ou non" in notes[0]
    assert "provision ou une perte validée" in notes[0]
    assert not [a for a in s['alertes'] if 'Assiette BIC/IS' in a or 'QA_04' in a]

@pytest.mark.parametrize('regime', ['LMP', 'IS'])
def test_lmp_et_is_lisent_le_meme_lecteur(db_test, regime):
    """Documentation retirée de la version publique."""
    _semer_lmnp(db_test)
    _sql(db_test, "UPDATE societes SET regime_fiscal = ? WHERE id_societe = ?", (regime, SOC))
    s = _v2(2025)
    assert s['regime_fiscal'] == regime
    assert s['totaux']['loyers_bruts'] == 375000 and s['totaux']['charges_deductibles'] == 25000
    assert s['totaux']['revenu_net'] == 350000
    assert _v2(2026)['totaux']['loyers_bruts'] == 75000

def test_s1_un_loyer_echu_impaye_au_31_12_est_une_recette_de_l_exercice(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, BM1)
    _locataire(db_test, 'LA', BM1)
    _flux(db_test, 'LA', '2025-12', encaisse=75000, statut='Soldé')

    _societe(db_test, 'SOC-AUTRE')
    _bien(db_test, 'BIEN-AUTRE', 'SOC-AUTRE')
    _locataire(db_test, 'LZ', 'BIEN-AUTRE')
    _flux(db_test, 'LZ', '2025-12', loyer=99900, charges=0)
    assert _civile(db_test, 2025) == {BM1: {'loyer_hc': 70000, 'provisions': 5000, 'total': 75000, 'nb_flux': 1}}
    assert _civile(db_test, 2026) == {}
    assert _civile(db_test, 2025, id_soc='SOC-AUTRE') == {
        'BIEN-AUTRE': {'loyer_hc': 99900, 'provisions': 0, 'total': 99900, 'nb_flux': 1}}
    assert _v2(2025)['totaux']['loyers_bruts'] == 75000 and _v2(2026)['totaux']['loyers_bruts'] == 0

def test_s5_arriere_par_report_n_est_pas_compte_deux_fois(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, BM1)
    _locataire(db_test, 'LB', BM1)
    _flux(db_test, 'LB', '2025-12')
    _flux(db_test, 'LB', '2026-01', encaisse=150000, statut='Soldé', report=75000)
    assert _civile(db_test, 2025)[BM1]['total'] == 75000
    assert _civile(db_test, 2026)[BM1]['total'] == 75000
    assert _civile(db_test, 2026)[BM1]['nb_flux'] == 1
    with get_db_context() as conn:
        faux = conn.execute("SELECT SUM(total_appele) FROM flux_financiers WHERE mois_facturation LIKE '2026-%'")
        assert faux.fetchone()[0] == 150000

def test_s6_annule_archive_tropercu_et_gestion_deleguee(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    for bien, deleguee in (('B-ANN', 0), ('B-ARC', 0), ('B-TROP', 0), ('B-DEL', 1)):
        _bien(db_test, bien, deleguee=deleguee)
        _locataire(db_test, 'L-' + bien, bien)
    _flux(db_test, 'L-B-ANN', '2025-06', statut='Annulé')
    _flux(db_test, 'L-B-ARC', '2025-06', archive=1)
    _flux(db_test, 'L-B-TROP', '2025-06', encaisse=83000, statut='Trop-perçu')
    _flux(db_test, 'L-B-DEL', '2025-06')
    assert _civile(db_test, 2025) == {
        'B-TROP': {'loyer_hc': 70000, 'provisions': 5000, 'total': 75000, 'nb_flux': 1},
        'B-DEL': {'loyer_hc': 70000, 'provisions': 5000, 'total': 75000, 'nb_flux': 1},
    }

    assert _du(db_test, '2025-01-01', '2025-12-31', id_bien='B-DEL') == {
        'B-DEL': {'loyer_hc': 70000, 'provisions': 5000, 'total': 75000, 'nb_flux': 1}}
    assert _du(db_test, '2025-01-01', '2025-12-31', id_bien='B-ANN') == {}

def test_r1_avoir_negatif_null_et_ligne_ancienne(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    for bien in ('B-AV', 'B-NULL', 'B-OLD', 'B-ZERO'):
        _bien(db_test, bien)
        _locataire(db_test, 'L-' + bien, bien)
    _flux(db_test, 'L-B-AV', '2025-03', loyer=-20000, charges=0, statut='Soldé')
    _flux(db_test, 'L-B-NULL', '2025-03', loyer=None, charges=5000, total_appele=99999)
    _flux(db_test, 'L-B-OLD', '2025-03', loyer=None, charges=None, total_appele=75000)
    _flux(db_test, 'L-B-ZERO', '2025-03', loyer=0, charges=0, total_appele=75000)
    r = _civile(db_test, 2025)
    assert r['B-AV'] == {'loyer_hc': -20000, 'provisions': 0, 'total': -20000, 'nb_flux': 1}
    assert r['B-NULL'] == {'loyer_hc': 0, 'provisions': 5000, 'total': 5000, 'nb_flux': 1}
    assert r['B-OLD'] == {'loyer_hc': 75000, 'provisions': 0, 'total': 75000, 'nb_flux': 1}
    assert r['B-ZERO'] == {'loyer_hc': 0, 'provisions': 0, 'total': 0, 'nb_flux': 1}

def test_s7_exercice_clos_au_30_06_compte_06_2026_et_pas_07_2026(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, regime='IS')
    _bien(db_test, BM1)
    _locataire(db_test, 'LA', BM1)
    _flux(db_test, 'LA', '2025-06', loyer=50000, charges=0)
    _flux(db_test, 'LA', '2025-07', loyer=60000, charges=0)
    _flux(db_test, 'LA', '2026-06', loyer=70000, charges=5000)
    _flux(db_test, 'LA', '2026-07', loyer=90000, charges=5000)
    cloture_2026 = _du(db_test, '2025-07-01', '2026-06-30')[BM1]
    assert cloture_2026 == {'loyer_hc': 130000, 'provisions': 5000, 'total': 135000, 'nb_flux': 2}
    cloture_2027 = _du(db_test, '2026-07-01', '2027-06-30')[BM1]
    assert cloture_2027 == {'loyer_hc': 90000, 'provisions': 5000, 'total': 95000, 'nb_flux': 1}

    assert _du(db_test, '2026-06-15', '2026-06-15')[BM1]['total'] == 75000

    assert _civile(db_test, 2026)[BM1]['total'] == 170000
    assert bornes_annee_civile(2026) == ('2026-01-01', '2026-12-31')

@pytest.mark.parametrize('annee, attendu', [(2025, 350000), (2026, 70000)])
def test_s10_parite_miroir_39c_sur_le_semis_lmnp(lmnp, annee, attendu):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        miroir = _resultat_avant_amort_bic(conn, SOC, annee)
    assert miroir == _v2(annee)['lignes_formulaire']['resultat_avant_amort'] == attendu

def test_s10_parite_avec_frais_de_gestion_estimes_sur_les_loyers_dus(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, BM1, gestion_pct=10)
    _locataire(db_test, 'LA', BM1)
    _flux(db_test, 'LA', '2025-01', encaisse=75000, statut='Soldé')
    _flux(db_test, 'LA', '2025-02', statut='Annulé')
    with get_db_context() as conn:
        miroir = _resultat_avant_amort_bic(conn, SOC, 2025)
    assert miroir == _v2(2025)['lignes_formulaire']['resultat_avant_amort'] == 63000

def test_s11_la_2044_et_la_2072_de_l_ir_sont_identiques_et_ne_lisent_pas_les_creances(semis, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.par_regime as par_regime
    appels = []

    def espion(*args, **kwargs):
        appels.append(args[1])
        raise AssertionError("l'IR ne doit pas lire les créances acquises")

    monkeypatch.setattr(par_regime, 'recettes_dues', espion)
    assert {c: l['montant'] for c, l in get_synthese_2044(SOC_IR, ANNEE_IR)['lignes'].items()} == LIGNES_ATTENDUES
    s2072 = get_synthese_2072(SOC_IR, ANNEE_IR)
    assert s2072['lignes']['2']['montant'] == 486801 and s2072['lignes']['4']['montant'] == 378599
    assert get_synthese_fiscale_v2(ANNEE_IR, SOC_IR)['societes'][0]['totaux']['loyers_bruts'] == 1020000
    _sql(semis, "UPDATE societes SET regime_fiscal = 'Micro-foncier' WHERE id_societe = ?", (SOC_IR,))
    assert get_synthese_fiscale_v2(ANNEE_IR, SOC_IR)['societes'][0]['lignes_formulaire'] == {'4BE': 1020000}
    assert appels == []

    _sql(semis, "UPDATE societes SET regime_fiscal = 'LMNP' WHERE id_societe = ?", (SOC_IR,))
    with pytest.raises(AssertionError, match="créances acquises"):
        get_synthese_fiscale_v2(ANNEE_IR, SOC_IR)
    assert appels == [SOC_IR]

def _notes_impayes(s):
    return [a for a in s['alertes'] if a.startswith("Loyers de l'exercice non encaissés")]

def test_s1bis_la_note_non_encaisses_ne_compte_pas_un_arriere_solde_par_un_report(lmnp):
    """Documentation retirée de la version publique."""
    notes = _notes_impayes(_v2(2025))
    assert len(notes) == 1
    assert "1 loyer(s), 750.00 €" in notes[0] and "à provisionner ou à suivre" in notes[0]
    assert "compris dans les recettes" in notes[0]
    assert _notes_impayes(_v2(2026)) == []

def test_s1bis_arriere_partiellement_solde_par_le_report(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, BM1)
    _locataire(db_test, 'LB', BM1)
    _flux(db_test, 'LB', '2025-12')
    _flux(db_test, 'LB', '2026-01', encaisse=50000, statut='Partiel', report=75000)
    n25, n26 = _notes_impayes(_v2(2025)), _notes_impayes(_v2(2026))
    assert len(n25) == 1 and "1 loyer(s), 250.00 €" in n25[0]
    assert len(n26) == 1 and "1 loyer(s), 750.00 €" in n26[0]

def test_s1bis_sans_flux_suivant_l_impaye_reste_compte(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, BM1)
    _locataire(db_test, 'LB', BM1)
    _flux(db_test, 'LB', '2025-12')
    n25 = _notes_impayes(_v2(2025))
    assert len(n25) == 1 and "1 loyer(s), 750.00 €" in n25[0]

def _points_ht_ttc(s):
    return [p for p in s.get('alertes_provisoires', []) if p['code'] == 'montants_ht_ttc_a_confirmer']

def test_r3_societe_assujettie_et_bien_a_tva_leve_un_point_sans_convertir(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, assujetti=1)
    _bien(db_test, BM1, taux_tva=10)
    _bien(db_test, BM2, taux_tva=20)
    _locataire(db_test, 'LA', BM1)
    _locataire(db_test, 'LB', BM2)
    _flux(db_test, 'LA', '2025-03')
    _flux(db_test, 'LB', '2025-03')
    s = _v2(2025)
    assert s['totaux']['loyers_bruts'] == 150000
    points = _points_ht_ttc(s)
    assert len(points) == 1
    assert points[0]['nombre'] == 2 and points[0]['montant'] == 150000
    assert points[0]['lien'] == '/biens'
    assert "Montants HT ou TTC à confirmer" in points[0]['message']
    assert [a for a in s['alertes'] if a.startswith('Montants HT ou TTC à confirmer')] == [points[0]['message']]

def test_r3_un_seul_bien_a_tva_lie_au_bien(db_test):
    _societe(db_test, assujetti=1)
    _bien(db_test, BM1, taux_tva=10)
    _bien(db_test, BM2, taux_tva=0)
    _locataire(db_test, 'LA', BM1)
    _locataire(db_test, 'LB', BM2)
    _flux(db_test, 'LA', '2025-03')
    _flux(db_test, 'LB', '2025-03')
    p = _points_ht_ttc(_v2(2025))[0]
    assert p['nombre'] == 1 and p['montant'] == 75000 and p['lien'] == f'/biens/{BM1}/modifier'

@pytest.mark.parametrize('assujetti, taux', [(0, 10), (1, 0)])
def test_r3_pas_de_point_sans_assujettissement_ou_sans_taux(db_test, assujetti, taux):
    """Documentation retirée de la version publique."""
    _societe(db_test, assujetti=assujetti)
    _donnees_anciennes(db_test)
    _bien(db_test, BM1, taux_tva=taux)
    _locataire(db_test, 'LA', BM1)
    _flux(db_test, 'LA', '2025-03')
    s = _v2(2025)
    assert 'alertes_provisoires' not in s and s['totaux']['loyers_bruts'] == 75000
    assert not [a for a in s['alertes'] if 'HT ou TTC' in a]

def _flux_brut(db, id_t, mois, loc, loyer=70000, charges=5000, encaisse=0, statut='Soldé'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, report_mois_precedent, total_encaisse_reel, statut_paiement, "
                 "archive) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0)",
                 (id_t, mois, loc, loyer, charges, loyer + charges, encaisse, statut))
    conn.commit()
    conn.close()

def _un_bien(db, regime='LMNP', assujetti=0, taux=0):
    _societe(db, regime=regime, assujetti=assujetti)
    _bien(db, BM1, taux_tva=taux)
    _locataire(db, 'LA', BM1)

def _impayes(annee):
    from db.fiscal.creances import loyers_non_encaisses
    with get_db_context() as conn:
        return loyers_non_encaisses(conn, SOC, *bornes_annee_civile(annee))

def test_c1_un_mois_avec_jour_ou_sur_un_chiffre_ne_sort_pas_de_la_recette(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-03', encaisse=75000, statut='Soldé')
    _flux_brut(db_test, 'F-JOUR', '2025-12-15', 'LA')
    _flux_brut(db_test, 'F-CHIFFRE', '2025-9', 'LA')
    _flux_brut(db_test, 'F-VIDE', '', 'LA')
    _flux_brut(db_test, 'F-AUTRE', '2026-12-15', 'LA')
    assert _civile(db_test, 2025)[BM1]['total'] == 225000 and _civile(db_test, 2025)[BM1]['nb_flux'] == 3
    assert _civile(db_test, 2026)[BM1]['total'] == 75000
    s = _v2(2025)
    assert s['totaux']['loyers_bruts'] == 225000
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_financiers WHERE mois_facturation LIKE '2025-%'") == [(3,)]

    n = _notes_impayes(s)
    assert len(n) == 1 and "2 loyer(s), 1500.00 €" in n[0]

def test_c2_un_report_negatif_eteint_le_reste_du(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-01', encaisse=83000, statut='Trop-perçu')
    _flux(db_test, 'LA', '2025-02', encaisse=67000, statut='Soldé', report=-8000)
    assert _impayes(2025) == {'nombre': 0, 'montant': 0}
    assert _notes_impayes(_v2(2025)) == []

    _sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 66000 WHERE id_transaction = 'FLX-LA-2025-02'")
    assert _impayes(2025) == {'nombre': 1, 'montant': 1000}

def test_c3_imputation_la_plus_ancienne_d_abord_a_cheval_sur_deux_exercices(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-12')
    _flux(db_test, 'LA', '2026-01', report=75000)
    _flux(db_test, 'LA', '2026-02', encaisse=75000, statut='Partiel', report=150000)
    assert _impayes(2025) == {'nombre': 0, 'montant': 0}
    assert _impayes(2026) == {'nombre': 2, 'montant': 150000}
    n25, n26 = _notes_impayes(_v2(2025)), _notes_impayes(_v2(2026))
    assert n25 == [] and len(n26) == 1 and "2 loyer(s), 1500.00 €" in n26[0]

def test_c3_variante_2024_2025(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test)
    _flux(db_test, 'LA', '2024-12')
    _flux(db_test, 'LA', '2025-01', report=75000)
    _flux(db_test, 'LA', '2025-02', encaisse=75000, statut='Partiel', report=150000)
    assert _impayes(2024) == {'nombre': 0, 'montant': 0}
    assert _impayes(2025) == {'nombre': 2, 'montant': 150000}

def test_statut_null_est_une_recette_et_un_impaye(db_test):
    """Documentation retirée de la version publique."""
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-03', statut=None)
    assert _civile(db_test, 2025)[BM1]['total'] == 75000
    n = _notes_impayes(_v2(2025))
    assert len(n) == 1 and "1 loyer(s), 750.00 €" in n[0]
    _flux(db_test, 'LA', '2025-04', statut='Annulé')
    assert _civile(db_test, 2025)[BM1]['nb_flux'] == 1

def test_la_note_des_impayes_ignore_un_flux_archive(db_test):
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-03', archive=1)
    _flux(db_test, 'LA', '2025-04')
    n = _notes_impayes(_v2(2025))
    assert len(n) == 1 and "1 loyer(s), 750.00 €" in n[0]

def test_la_note_des_impayes_ne_lit_pas_une_autre_societe(db_test):
    _un_bien(db_test)
    _flux(db_test, 'LA', '2025-03')
    _societe(db_test, 'SOC-AUTRE')
    _bien(db_test, 'BIEN-AUTRE', 'SOC-AUTRE')
    _locataire(db_test, 'LZ', 'BIEN-AUTRE')
    _flux(db_test, 'LZ', '2025-03')
    _flux(db_test, 'LZ', '2025-04')
    n = _notes_impayes(_v2(2025))
    assert len(n) == 1 and "1 loyer(s), 750.00 €" in n[0]

@pytest.mark.parametrize('regime', ['LMP', 'IS'])
def test_note_impayes_et_r3_aussi_en_lmp_et_is(db_test, regime):
    """Documentation retirée de la version publique."""
    _un_bien(db_test, regime=regime, assujetti=1, taux=10)
    _flux(db_test, 'LA', '2025-03')
    s = _v2(2025)
    assert [a for a in s['alertes'] if a.startswith('Recettes : loyers et charges dus')]
    assert len(_notes_impayes(s)) == 1 and "1 loyer(s), 750.00 €" in _notes_impayes(s)[0]
    assert len(_points_ht_ttc(s)) == 1

def test_r3_un_bien_a_tva_sans_flux_n_est_pas_compte(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, assujetti=1)
    _bien(db_test, BM1, taux_tva=10)
    _bien(db_test, BM2, taux_tva=20)
    _locataire(db_test, 'LA', BM1)
    _flux(db_test, 'LA', '2025-03')
    p = _points_ht_ttc(_v2(2025))
    assert len(p) == 1 and p[0]['nombre'] == 1 and p[0]['montant'] == 75000
    assert p[0]['lien'] == f'/biens/{BM1}/modifier'
