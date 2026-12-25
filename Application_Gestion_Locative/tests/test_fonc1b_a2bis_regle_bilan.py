"""Documentation retirée de la version publique."""
import random

from db.quittances_presentation import cases_bilan
from db.ventilation_loyers import document_du_mois, ventiler_paiements

LOYER, CHARGES = 60000, 4631
APPEL = LOYER + CHARGES

def _chaine(encaisses, ouverture=0, appels=None):
    """Documentation retirée de la version publique."""
    appels = appels or [(LOYER, CHARGES)] * len(encaisses)
    return ventiler_paiements([{'id_transaction': f'Q-2026-{i:02d}-L', 'mois_facturation': f'2026-{i:02d}',
                                'loyer_hc_appele': hc, 'charges_appelees': ch, 'total_encaisse_reel': enc,
                                'date_encaissement': f'2026-{i:02d}-15' if enc else '',
                                'taux_tva_pdm': None, 'tva_appelee': 0}
                               for i, ((hc, ch), enc) in enumerate(zip(appels, encaisses), start=1)], ouverture)

def _cases(ventilation, premier, dernier=None):
    c = cases_bilan(ventilation, f'2026-{premier:02d}', f'2026-{(dernier or premier):02d}')
    return [c['solde_anterieur'], c['periode'], c['total'], c['regle'], c['net']]

def test_p10_janvier_1000_fevrier_rien_mars_un_appel():
    """Documentation retirée de la version publique."""
    v = _chaine([100000, 0, APPEL])
    assert _cases(v, 2) == [-35369, 64631, 29262, 29262, 0]
    assert _cases(v, 1) == [0, 64631, 64631, 100000, -35369]
    assert _cases(v, 3) == [29262, 64631, 93893, 64631, 29262]

def test_p13_encaisse_negatif_garde_provisoire_ancienne_lecture():
    """Documentation retirée de la version publique."""
    v = _chaine([100000, -50000, 74631])
    assert _cases(v, 2) == [-35369, 64631, 29262, -50000, 79262]

def test_p6_mars_et_premier_trimestre_soldes_par_avril():
    """Documentation retirée de la version publique."""
    v = _chaine([APPEL, APPEL, 0, 129262])
    assert _cases(v, 3) == [0, 64631, 64631, 64631, 0]
    assert _cases(v, 4) == [64631, 64631, 129262, 129262, 0]
    assert _cases(v, 1, 3) == [0, 193893, 193893, 193893, 0]

def test_locataire_qui_verse_trop_chaque_mois_reste_inchange():
    """Documentation retirée de la version publique."""
    v = _chaine([100000, 100000, 100000])
    assert _cases(v, 1) == [0, 64631, 64631, 100000, -35369]
    assert _cases(v, 2) == [-35369, 64631, 29262, 100000, -70738]
    assert _cases(v, 3) == [-70738, 64631, -6107, 100000, -106107]

def test_arriere_d_ouverture_verse_en_partie_doc_4_v4g_inchange():
    """Documentation retirée de la version publique."""
    v = _chaine([9100], ouverture=13700, appels=[(52800, 3400)])
    assert _cases(v, 1) == [13700, 56200, 69900, 9100, 60800]

def test_versement_tardif_sur_un_mois_imputé_a_l_arriere_et_au_mois_courant_s_inv():
    """Documentation retirée de la version publique."""
    v = _chaine([30000, 0, 150000])
    assert _cases(v, 1) == [0, 64631, 64631, 64631, 0]
    assert _cases(v, 2) == [34631, 64631, 99262, 99262, 0]
    assert _cases(v, 3) == [99262, 64631, 163893, 150000, 13893]

def test_avoir_cas_a_janvier_impaye_fevrier_avoir_de_300_rien_encaisse():
    """Documentation retirée de la version publique."""
    v = _chaine([0, 0], appels=[(LOYER, CHARGES), (-30000, 0)])
    assert _cases(v, 1) == [0, 64631, 64631, 30000, 34631]
    assert _cases(v, 2) == [64631, -30000, 34631, 0, 34631]

def test_avoir_cas_b_janvier_impaye_fevrier_avoir_mars_paye():
    """Documentation retirée de la version publique."""
    v = _chaine([0, 0, APPEL], appels=[(LOYER, CHARGES), (-30000, 0), (LOYER, CHARGES)])
    assert _cases(v, 1) == [0, 64631, 64631, 64631, 0]
    assert _cases(v, 2) == [64631, -30000, 34631, 34631, 0]
    assert _cases(v, 3) == [34631, 64631, 99262, 64631, 34631]

def test_phrase_versement_arriere_ne_cite_jamais_une_part_d_avoir():
    """Documentation retirée de la version publique."""
    b = _chaine([0, 0, APPEL], appels=[(LOYER, CHARGES), (-30000, 0), (LOYER, CHARGES)])
    for i in (1, 2, 3):
        assert document_du_mois(b, f'Q-2026-{i:02d}-L')['versement_ouverture'] == 0
    jan = document_du_mois(b, 'Q-2026-01-L')['mention_imputation']
    assert jan == "Payé par des versements d'autres mois (art. 1342-10 du Code civil)."
    mars = document_du_mois(b, 'Q-2026-03-L')['mention_imputation']
    from helpers import montant_fr
    assert mars == (f'Versements enregistrés sur ce mois : {montant_fr(64631)}, dont {montant_fr(34631)} affectés à des dettes '
                    'plus anciennes ou au crédit de votre compte (art. 1342-10 du Code civil).')
    a = _chaine([0], appels=[(-30000, 0)])
    assert document_du_mois(a, 'Q-2026-01-L')['versement_ouverture'] == 0
    avoir_seul = _chaine([0], ouverture=40000, appels=[(-30000, 0)])
    assert document_du_mois(avoir_seul, 'Q-2026-01-L')['impute_ouverture'] == 30000
    assert document_du_mois(avoir_seul, 'Q-2026-01-L')['versement_ouverture'] == 0
    mixte = _chaine([10000], ouverture=40000, appels=[(-30000, 0)])
    assert document_du_mois(mixte, 'Q-2026-01-L')['impute_ouverture'] == 40000
    assert document_du_mois(mixte, 'Q-2026-01-L')['versement_ouverture'] == 10000

def test_propriete_une_quittance_n_a_jamais_un_net_positif_un_recu_partiel_toujours():
    """Documentation retirée de la version publique."""
    hasard = random.Random(20261201)
    vus = {'quittance': 0, 'recu_partiel': 0}
    for _ in range(400):
        n = hasard.randint(1, 5)
        appels = [(hasard.choice([60000, 52800, 0]), hasard.choice([4631, 3400])) if hasard.random() > 0.15 else (-20000, 0)
                  for _ in range(n)]
        encaisses = [hasard.choice([0, 0, 30000, 64631, 100000, 150000]) for _ in range(n)]
        ouverture = hasard.choice([0, 0, 13700, -20000])
        v = _chaine(encaisses, ouverture=ouverture, appels=appels)
        for i in range(1, n + 1):
            doc = document_du_mois(v, f'Q-2026-{i:02d}-L')
            c = _cases(v, i)
            assert c[2] - c[3] == c[4], (appels, encaisses, ouverture, i)
            if doc['code'] == 'quittance':
                assert c[4] <= 0, (appels, encaisses, ouverture, i, c)
                vus['quittance'] += 1
            elif doc['code'] == 'recu_partiel':
                assert c[4] > 0, (appels, encaisses, ouverture, i, c)
                vus['recu_partiel'] += 1
    assert vus['quittance'] > 100 and vus['recu_partiel'] > 50, vus
