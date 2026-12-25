# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import pytest

from services import taxe_fonciere as tf

MR = tf.TRAITEMENT_MISE_EN_RECOUVREMENT
SIX, AE = tf.METHODE_SIX_SIX, tf.METHODE_ANNEE_ENTIERE
RAN = tf.IMPUTATION_REPORT_A_NOUVEAU
TAXES = {2023: 984000, 2024: 1024001, 2025: 1065000, 2026: 1109003, 2027: 1150000}

def un_avis(annee, centimes, date_avis=None, reception=None, recouvrement=None, id_bien=''):
    return {'annee': annee, 'montant_total_centimes': centimes, 'id_bien': id_bien,
            'date_avis': date_avis or '%d-08-01' % annee, 'date_reception': reception,
            'date_mise_en_recouvrement': recouvrement}

AVIS = [un_avis(a, t, '%d-08-31' % a, '%d-09-05' % a, '%d-08-31' % a) for a, t in TAXES.items()]

def exercice_clos(n):
    return '%d-07-01' % (n - 1), '%d-06-30' % n

def signe(retraitement):
    assert retraitement.statut == 'valeur'
    return {tf.SENS_REINTEGRATION: -1, tf.SENS_DEDUCTION: 1, tf.SENS_NUL: 0}[retraitement.sens] * retraitement.montant_centimes

def charge(n, methode, precedente, avis=AVIS, arrete=None, **kw):
    debut, fin = exercice_clos(n)
    return tf.charge_taxe_fonciere(debut, fin, avis, arrete, MR, methode=methode, methode_precedente=precedente, **kw)

def chaine_c(n, methode, precedente, **kw):
    """Documentation retirée de la version publique."""
    if n == 2024:
        return charge(n, methode, precedente, arrete='2024-07-31', **kw)
    return charge(n, methode, precedente, arrete='%d-07-31' % n, connaissance_au_precedent='%d-07-31' % (n - 1), debut_portion=None, **kw)

CHAINE_A = [(2024, SIX, None, 1004001, 0, 0, 512001, -20001),
            (2025, SIX, SIX, 1044500, 0, 0, 532500, -20499),
            (2026, AE, SIX, 1641503, 532500, 0, 1109003, -576503),
            (2027, AE, AE, 1150000, 0, 0, 1150000, -40997)]
CHAINE_B = [(2024, AE, None, 1024001, 0, 0, 1024001, -40001),
            (2025, AE, AE, 1065000, 0, 0, 1065000, -40999),
            (2026, SIX, AE, 554502, -532500, 0, 554502, 510498),
            (2027, SIX, SIX, 1129501, 0, 0, 575000, -20498)]
CHAINE_C = [(2024, SIX, None, 984000, 0, 0, 492000, 0),
            (2025, SIX, SIX, 1044002, 0, 20001, 512001, -20001),
            (2026, AE, SIX, 1617999, 532500, 20499, 1065000, -552999),
            (2027, AE, AE, 1153006, 0, 44003, 1109003, -44003)]

def verifie(r, attendu):
    n, methode, precedente, total, rattrapage, correction, rattachee, retraitement = attendu
    assert r.statut == 'valeur', r.raison
    assert r.methode == methode and r.methode_precedente == precedente
    assert (r.charge_centimes, r.rattrapage_centimes, r.correction_centimes, r.part_rattachee_centimes) == (
        total, rattrapage, correction, rattachee)
    assert signe(r.retraitement) == retraitement

@pytest.mark.parametrize('attendu', CHAINE_A, ids=lambda a: 'A-%d' % a[0])
def test_chaine_a_information_complete(attendu):
    verifie(charge(attendu[0], attendu[1], attendu[2]), attendu)

@pytest.mark.parametrize('attendu', CHAINE_B, ids=lambda a: 'B-%d' % a[0])
def test_chaine_b_information_complete(attendu):
    verifie(charge(attendu[0], attendu[1], attendu[2]), attendu)

@pytest.mark.parametrize('attendu', CHAINE_C, ids=lambda a: 'C-%d' % a[0])
def test_chaine_c_arrete_au_31_juillet(attendu):
    verifie(chaine_c(attendu[0], attendu[1], attendu[2]), attendu)

def test_chaine_c_2024_la_part_de_l_annee_est_estimee():
    r = chaine_c(2024, SIX, None)
    assert (r.cap.centimes, r.cap.base) == (492000, tf.BASE_ESTIMEE)
    assert r.retraitement.sens == tf.SENS_NUL

def test_chaine_c_2026_la_taxe_portee_est_estimee_sur_l_avis_precedent():
    r = chaine_c(2026, AE, SIX)
    assert (r.cap.annee, r.cap.centimes, r.cap.base) == (2026, 1065000, tf.BASE_ESTIMEE)
    assert (r.part_n1.centimes, r.part_n1.base) == (0, tf.BASE_HORS_EXERCICE)

def test_raccord_des_chaines_somme_des_charges_et_des_retraitements():
    """Documentation retirée de la version publique."""
    for chaine, somme, retraitements in ((CHAINE_A, 4840004, -658000), (CHAINE_B, 3773004, 409000), (CHAINE_C, 4799007, -617003)):
        assert sum(a[3] for a in chaine) == somme
        assert sum(a[7] for a in chaine) == retraitements
    rs = [charge(a[0], a[1], a[2]) for a in CHAINE_A]
    assert sum(r.charge_centimes for r in rs) == 4840004
    assert sum(signe(r.retraitement) for r in rs) == -658000
    rs = [charge(a[0], a[1], a[2]) for a in CHAINE_B]
    assert sum(r.charge_centimes for r in rs) == 3773004
    assert sum(signe(r.retraitement) for r in rs) == 409000
    rs = [chaine_c(a[0], a[1], a[2]) for a in CHAINE_C]
    assert sum(r.charge_centimes for r in rs) == 4799007
    assert sum(signe(r.retraitement) for r in rs) == -617003

def test_a_ran_le_rattrapage_va_au_report_a_nouveau():
    rs = [charge(a[0], a[1], a[2], imputation_rattrapage=RAN if a[0] == 2026 else None) for a in CHAINE_A]
    r = rs[2]
    assert (r.charge_centimes, r.rattrapage_centimes, r.report_a_nouveau_centimes) == (1109003, 532500, 532500)
    assert (r.imputation, r.imputation_sans_objet, r.correction_centimes, r.part_rattachee_centimes) == (RAN, False, 0, 1109003)
    assert signe(r.retraitement) == -44003
    assert sum(x.charge_centimes for x in rs) == 4307504
    assert sum(x.report_a_nouveau_centimes for x in rs) == 532500
    assert sum(x.charge_centimes + x.report_a_nouveau_centimes for x in rs) == 4840004
    assert sum(signe(x.retraitement) for x in rs) == -125500

def test_b_report_demande_apres_l_annee_entiere_est_sans_objet():
    r = charge(2026, SIX, AE, imputation_rattrapage=RAN)
    assert (r.charge_centimes, r.rattrapage_centimes, r.correction_centimes, r.part_rattachee_centimes) == (554502, -532500, 0, 554502)
    assert (r.imputation, r.imputation_sans_objet, r.report_a_nouveau_centimes) == (tf.IMPUTATION_RESULTAT, True, 0)
    assert signe(r.retraitement) == 510498

def test_report_demande_sans_bascule_est_sans_objet():
    r = charge(2025, SIX, SIX, imputation_rattrapage=RAN)
    assert (r.charge_centimes, r.imputation, r.imputation_sans_objet, r.report_a_nouveau_centimes) == (
        1044500, tf.IMPUTATION_RESULTAT, True, 0)
    r = charge(2027, AE, AE, imputation_rattrapage=RAN)
    assert (r.charge_centimes, r.imputation, r.imputation_sans_objet) == (1150000, tf.IMPUTATION_RESULTAT, True)

def test_d_exercice_court_la_correction_seule_est_portee():
    r = tf.charge_taxe_fonciere('2026-07-01', '2026-12-31', AVIS, '2027-01-31', MR, connaissance_au_precedent='2026-07-31',
                                debut_precedent='2025-07-01', debut_portion=None, methode=AE, methode_precedente=AE)
    assert (r.charge_centimes, r.rattrapage_centimes, r.correction_centimes, r.part_rattachee_centimes) == (44003, 0, 44003, 1109003)
    assert (r.part_n1.centimes, r.part_n1.base, r.cap.centimes, r.cap.base) == (0, tf.BASE_HORS_EXERCICE, 0, tf.BASE_HORS_EXERCICE)
    assert signe(r.retraitement) == 1065000

def test_temoin_six_partout_et_annee_entiere_partout():
    six = [charge(n, SIX, None if n == 2024 else SIX).charge_centimes for n in (2024, 2025, 2026, 2027)]
    assert six == [1004001, 1044500, 1087002, 1129501] and sum(six) == 4265004
    ae = [charge(n, AE, None if n == 2024 else AE).charge_centimes for n in (2024, 2025, 2026, 2027)]
    assert ae == [1024001, 1065000, 1109003, 1150000] and sum(ae) == 4348004

@pytest.mark.parametrize('n', (2024, 2025, 2026, 2027))
def test_non_regression_les_parametres_neufs_ne_changent_rien(n):
    debut, fin = exercice_clos(n)
    sans = tf.charge_taxe_fonciere(debut, fin, AVIS, None, MR)
    avec = tf.charge_taxe_fonciere(debut, fin, AVIS, None, MR, methode=SIX, methode_precedente=None, imputation_rattrapage=None)
    assert sans == avec
    assert sans.rattrapage_centimes == 0 and sans.methode == SIX and sans.methode_precedente is None
    assert sans.part_rattachee_centimes == sans.cap.centimes
    en_chaine = tf.charge_taxe_fonciere(debut, fin, AVIS, None, MR, methode=SIX, methode_precedente=SIX)
    assert en_chaine.charge_centimes == sans.charge_centimes

def test_a_servir_annee_de_cloture_sans_aucun_avis_connu():
    r = charge(2026, AE, None, avis=[un_avis(2026, 1109003, '2026-08-31', '2026-09-05', '2026-08-31')], arrete='2026-07-31')
    assert (r.statut, r.charge_centimes, r.rattrapage_centimes) == ('a_servir', None, None)
    assert r.raison == "aucun avis connu pour estimer la charge à payer"

def test_a_servir_avis_de_l_annee_precedente_absent_pour_le_rattrapage():
    r = charge(2026, AE, SIX, avis=[a for a in AVIS if a['annee'] in (2024, 2026)])
    assert (r.statut, r.charge_centimes, r.rattrapage_centimes) == ('a_servir', None, None)
    assert r.raison == "l'avis de 2025 est absent : le rattrapage du changement de méthode n'est pas calculable"

def test_a_servir_avis_de_l_annee_precedente_inconnu_a_l_arrete():
    avis = [un_avis(2026, 1109003, '2026-01-15', '2026-02-01', '2026-01-15'), un_avis(2025, 1065000, '2025-08-31', '2026-09-05', '2025-08-31')]
    r = charge(2026, AE, SIX, avis=avis, arrete='2026-07-31')
    assert (r.statut, r.charge_centimes, r.rattrapage_centimes) == ('a_servir', None, None)
    assert r.raison == "aucun avis de 2024 ou 2025 connu à l'arrêté : le rattrapage du changement de méthode n'est pas calculable"

def test_a_servir_methode_precedente_a_indiquer():
    r = charge(2026, AE, tf.METHODE_A_INDIQUER)
    assert (r.statut, r.charge_centimes, r.rattrapage_centimes) == ('a_servir', None, None)
    assert r.raison == "Indiquez d'abord la méthode de l'exercice du 01/07/2024 au 30/06/2025."
    assert r.methode_precedente == tf.METHODE_A_INDIQUER

def test_a_servir_methode_a_indiquer():
    r = charge(2026, tf.METHODE_A_INDIQUER, None)
    assert (r.statut, r.charge_centimes, r.rattrapage_centimes) == ('a_servir', None, None)
    assert r.raison == "Méthode à indiquer : cet exercice est terminé, le logiciel ne suppose pas la méthode suivie."
    assert r.methode == tf.METHODE_A_INDIQUER

def test_refus_methode_inconnue():
    with pytest.raises(ValueError):
        charge(2026, 'autre', None)

def test_refus_methode_precedente_inconnue():
    with pytest.raises(ValueError):
        charge(2026, AE, 'autre')

def test_refus_imputation_inconnue():
    with pytest.raises(ValueError):
        charge(2026, AE, SIX, imputation_rattrapage='autre')
