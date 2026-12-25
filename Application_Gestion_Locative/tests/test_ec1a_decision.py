"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.faits_declares import faits_du_flux, faits_du_versement
from db.garde_exercice_clos import (
    ETAT_DEPOSEE, ETAT_PRESCRITE, ETAT_PRESUMEE, TEXTE_PRESCRITE, declarations_touchees, question_de,
    suite_pour, texte_suite, toutes_prescrites,
)
from tests.ec1a_outils import (
    SOC, bien, depot, detail, exercice, flux, lecture, locataire, paye, poser_reprise, semis_simple, societe, sql,
    versement,
)

AUJ = '2026-11-02'
E = ' €'
P2025 = ('2025-01-01', '2025-12-31')

TEXTE_DUE_2072 = (
    "2072 des revenus de 2025 déposée le 20/05/2026 : ce changement AJOUTE 600,00" + E + ". Une déclaration rectificative est "
    "DUE, au plus tard le 31/12/2028, puis la 2042 (et 2044) de chaque associé est à corriger. Déposée avant toute "
    "demande ou tout contrôle de l'administration, pour une erreur non intentionnelle, l'intérêt de retard est réduit "
    "de moitié si le supplément d'impôt est payé au plus tard à la date limite de l'avis d'imposition (art. 1727 V CGI) ;"
    " la majoration de 10 % de l'art. 1758 A ne s'applique pas.")
TEXTE_POUVEZ_2072 = ("2072 des revenus de 2025 déposée le 20/05/2026 : ce changement RETIRE 600,00" + E + ". Vous POUVEZ réclamer, "
                     "au plus tard le 31/12/2028.")
TEXTE_RATTRAPAGE_AJOUT = ("Logiciel mis à jour ; la déclaration déposée reste juste (elle comptait déjà ce montant). "
                          "Rien à déposer ; à confirmer par le cabinet.")
TEXTE_RATTRAPAGE_RETRAIT = ("Logiciel mis à jour ; la déclaration déposée reste juste (elle ne comptait pas ce montant). "
                            "Rien à déposer ; à confirmer par le cabinet.")

def touches(db, changements, aujourdhui=AUJ):
    """Documentation retirée de la version publique."""
    conn = lecture(db)
    try:
        avant = [f for i in changements for f in faits_du_flux(conn, i)]
        apres = [f for i, s in changements.items() for f in faits_du_flux(conn, i, s)]
        return declarations_touchees(conn, avant, apres, aujourdhui)
    finally:
        conn.close()

def resume(t):
    return (t['id_societe'], t['nature'], t['periode'], t['etat'], t['date'], t['delta_centimes'], t['montant_connu'],
            t['sens'])

def semer_s1(db, date_detail='2026-01-05'):
    """Documentation retirée de la version publique."""
    semis_simple(db)
    paye(db, 'F1', 'LOC-EC', '2026-01', date_detail)
    depot(db, '2072', *P2025, '2026-05-20')

def test_s1_un_detail_redate_en_2025_touche_la_2072_de_2025_pour_600_euros_tresor_lese(db_test):
    semer_s1(db_test)
    assert sql(db_test, "SELECT COUNT(*) FROM exercices_comptables WHERE statut = 'clos'")[0][0] == 0
    t = touches(db_test, {'F1': {'details': [('2025-12-28', 65000)]}})

    assert [resume(x) for x in t] == [(SOC, '2072', P2025, ETAT_DEPOSEE, '2026-05-20', 60000, True, 'tresor')]

def test_s1_l_inverse_retire_600_euros_contribuable_lese(db_test):
    semer_s1(db_test, date_detail='2025-12-28')
    t = touches(db_test, {'F1': {'details': [('2026-01-05', 65000)]}})
    assert [resume(x) for x in t] == [(SOC, '2072', P2025, ETAT_DEPOSEE, '2026-05-20', -60000, True, 'contribuable')]

def test_s1_la_seule_date_d_encaissement_ne_deplace_pas_le_flux_delta_zero(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    flux(db_test, 'F1', 'LOC-EC', '2026-01', encaisse=65000, date_encaissement='2026-01-05')
    depot(db_test, '2072', *P2025, '2026-05-20')
    assert touches(db_test, {'F1': {'flux': {'date_encaissement': '2025-12-28'}}}) == []

def test_s1_un_paiement_deplace_dans_la_meme_annee_ne_touche_rien_b5(db_test):
    """Documentation retirée de la version publique."""
    semer_s1(db_test)
    depot(db_test, '2072', '2026-01-01', '2026-12-31', '2027-05-10')
    assert touches(db_test, {'F1': {'details': [('2026-01-20', 65000)]}}, aujourdhui='2027-06-01') == []

def _fait(nature='2072', periode=P2025, montant=100, origine=('flux', 'X'), date='2025-06-10', connu=True, reprise=None):
    return {'id_societe': SOC, 'nature': nature, 'periode': periode, 'montant_centimes': montant, 'montant_connu': connu,
            'origine': origine, 'date': date, 'id_locataire': 'L', 'mois_reprise': reprise}

def test_une_somme_nulle_sur_deux_faits_ne_touche_rien_b5(db_test):
    """Documentation retirée de la version publique."""
    semer_s1(db_test)
    conn = lecture(db_test)
    avant = [_fait(montant=100, origine=('flux', 'A')), _fait(montant=300, origine=('flux', 'B'))]
    apres = [_fait(montant=300, origine=('flux', 'A')), _fait(montant=100, origine=('flux', 'B'))]
    assert declarations_touchees(conn, avant, apres, AUJ) == []
    conn.close()

def semer_s3(db):
    """Documentation retirée de la version publique."""
    semis_simple(db, regime_2026='2065-IS', cloture='30/06')
    flux(db, 'F-JUIN', 'LOC-EC', '2025-06', report=10000)
    flux(db, 'F-JUIL', 'LOC-EC', '2025-07', report=10000)
    depot(db, '2065', '2024-07-01', '2025-06-30', '2025-09-20')

def test_s3_le_loyer_de_juin_touche_l_exercice_depose_pas_celui_de_juillet(db_test):
    semer_s3(db_test)
    t = touches(db_test, {'F-JUIN': {'supprime': True}}, aujourdhui='2026-09-15')
    assert [resume(x) for x in t] == [
        (SOC, '2065', ('2024-07-01', '2025-06-30'), ETAT_DEPOSEE, '2025-09-20', -65000, True, 'contribuable')]
    assert touches(db_test, {'F-JUIL': {'supprime': True}}, aujourdhui='2026-09-15') == []

def test_s3_juillet_devient_presume_une_fois_la_limite_passee(db_test):
    semer_s3(db_test)
    t = touches(db_test, {'F-JUIL': {'supprime': True}}, aujourdhui='2026-10-01')
    assert [resume(x) for x in t] == [
        (SOC, '2065', ('2025-07-01', '2026-06-30'), ETAT_PRESUMEE, '2026-09-30', -65000, True, 'contribuable')]

def test_s3_un_loyer_annule_n_est_pas_une_creance(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    flux(db_test, 'F-JUIN', 'LOC-EC', '2025-06', statut='Annulé')
    depot(db_test, '2065', '2024-07-01', '2025-06-30', '2025-09-20')
    assert touches(db_test, {'F-JUIN': {'supprime': True}}, aujourdhui='2026-09-15') == []

def touche_ajout(db):
    semer_s1(db)
    return touches(db, {'F1': {'details': [('2025-12-28', 65000)]}})[0]

def touche_retrait(db):
    semer_s1(db, date_detail='2025-12-28')
    return touches(db, {'F1': {'details': [('2026-01-05', 65000)]}})[0]

def test_s4_ajout_les_reponses_donnent_les_suites_et_les_textes(db_test):
    t = touche_ajout(db_test)
    q = question_de(t)
    assert q['question'] == "La déclaration comptait-elle déjà ce montant ?"
    assert q['choix'] == [('plus_exacte', "Non : elle l'avait oublié"), ('deja_compte', "Oui : je mets le logiciel à jour"),
                          ('ne_sait_pas', "Je ne sais pas")]
    assert suite_pour(t, 'plus_exacte') == 'rectificative_due'
    assert texte_suite(t, 'plus_exacte') == TEXTE_DUE_2072
    assert suite_pour(t, 'deja_compte') == 'rattrapage'
    assert texte_suite(t, 'deja_compte') == TEXTE_RATTRAPAGE_AJOUT
    assert suite_pour(t, 'ne_sait_pas') == 'a_verifier_cabinet'
    assert texte_suite(t, 'ne_sait_pas') == (
        "2072 des revenus de 2025 déposée le 20/05/2026 : ce changement AJOUTE 600,00" + E + ". Le logiciel ne sait pas "
        "si la déclaration déposée le comptait : à vérifier par le cabinet. Si elle ne le comptait pas, une déclaration "
        "rectificative est due, au plus tard le 31/12/2028.")

def test_s4_retrait_la_question_est_inversee_b13(db_test):
    t = touche_retrait(db_test)
    q = question_de(t)
    assert q['question'] == "La déclaration comptait-elle ce montant que vous retirez ?"
    assert q['choix'] == [('plus_exacte', "Oui : elle était trop haute"), ('deja_compte', "Non : je mets le logiciel à jour"),
                          ('ne_sait_pas', "Je ne sais pas")]
    assert suite_pour(t, 'plus_exacte') == 'reclamation_possible'
    assert texte_suite(t, 'plus_exacte') == TEXTE_POUVEZ_2072
    assert suite_pour(t, 'deja_compte') == 'rattrapage'
    assert texte_suite(t, 'deja_compte') == TEXTE_RATTRAPAGE_RETRAIT
    assert suite_pour(t, 'ne_sait_pas') == 'a_verifier_cabinet'
    assert texte_suite(t, 'ne_sait_pas') == (
        "2072 des revenus de 2025 déposée le 20/05/2026 : ce changement RETIRE 600,00" + E + ". Le logiciel ne sait pas "
        "si la déclaration déposée le comptait : à vérifier par le cabinet. Si elle le comptait, vous pouvez réclamer, "
        "au plus tard le 31/12/2028.")

def test_s4_aucune_reponse_aucune_suite_la_page_est_reaffichee(db_test):
    t = touche_ajout(db_test)
    for vide in (None, '', 0):
        assert suite_pour(t, vide) is None

@pytest.mark.parametrize('vide', [None, '', 0])
def test_c12_le_texte_exige_la_reponse_jamais_le_texte_due_par_defaut(db_test, vide):
    """Documentation retirée de la version publique."""
    for t in (touche_ajout(db_test), ):
        with pytest.raises(ValueError):
            texte_suite(t, vide)
    with pytest.raises(ValueError):
        texte_suite(t)

def test_c12_le_texte_prescrit_ne_demande_aucune_reponse(db_test):
    semis_simple(db_test)
    paye(db_test, 'F22', 'LOC-EC', '2022-06', '2022-06-10')
    t = touches(db_test, {'F22': {'supprime': True}})[0]
    assert t['etat'] == ETAT_PRESCRITE
    assert texte_suite(t) == TEXTE_PRESCRITE == texte_suite(t, 'plus_exacte')

@pytest.mark.parametrize('reponse', ['pas_deposee', 'peut-etre', 'OUI', 'rectificative_due', 'oui', 'non', 'pas_encore_deposee'])
def test_s4_une_reponse_qui_n_existe_pas_est_refusee(db_test, reponse):
    """Documentation retirée de la version publique."""
    t = touche_ajout(db_test)
    with pytest.raises(ValueError):
        suite_pour(t, reponse)

def test_s4_presumee_offre_pas_encore_deposee_et_la_suite_est_libre(db_test):
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    t = touches(db_test, {'F1': {'supprime': True}})[0]
    assert t['etat'] == ETAT_PRESUMEE
    assert ('pas_deposee', "Pas encore déposée") in question_de(t)['choix']
    assert suite_pour(t, 'pas_deposee') == 'libre'
    assert texte_suite(t, 'pas_deposee') == (
        "Déclaration non déposée à ce jour : pensez à saisir son dépôt dans « Déclarations déposées » dès qu'elle l'est.")
    assert texte_suite(t, 'plus_exacte').startswith(
        "2072 des revenus de 2025 dépôt non saisi, date limite légale passée le 05/05/2026 (la prorogation de l'année "
        "n'est pas connue")

def test_s4_le_texte_is_et_2031_n_a_ni_l_association_ni_l_art_1758_a(db_test):
    semer_s3(db_test)
    conn = lecture(db_test)
    avant = [_fait(nature='2065', periode=('2024-07-01', '2025-06-30'), montant=0, origine=('flux', 'Z'), date='2025-06-01')]
    apres = [_fait(nature='2065', periode=('2024-07-01', '2025-06-30'), montant=65000, origine=('flux', 'Z'),
                   date='2025-06-01')]
    t = declarations_touchees(conn, avant, apres, '2026-09-15')[0]
    conn.close()
    assert texte_suite(t, 'plus_exacte') == (
        "2065 de l'exercice clos le 30/06/2025 déposée le 20/09/2025 : ce changement AJOUTE 650,00" + E +
        ". Une déclaration rectificative est DUE, au plus tard le 31/12/2028. Déposée avant toute demande ou tout "
        "contrôle de l'administration, pour une erreur non intentionnelle, l'intérêt de retard est réduit de moitié si "
        "les droits sont payés avec la rectificative (art. 1727 V CGI).")

def _archiver_un_loyer_paye_en(db, annee, regime_2026, regime, forme, aujourdhui):
    semis_simple(db, regime_2026=regime_2026, regime=regime, forme=forme)
    paye(db, 'F1', 'LOC-EC', f'{annee}-06', f'{annee}-06-10')
    return touches(db, {'F1': {'supprime': True}}, aujourdhui=aujourdhui)

@pytest.mark.parametrize('annee, reg26, reg, forme, aujourdhui, limite, presumee', [

    (2025, '2072-IR', '', 'SCI', '2026-05-04', '2026-05-05', False),
    (2025, '2072-IR', '', 'SCI', '2026-05-05', '2026-05-05', False),
    (2025, '2072-IR', '', 'SCI', '2026-05-06', '2026-05-05', True),

    (2025, '', 'IR', 'Nom propre', '2026-04-02', '2026-04-03', False),
    (2025, '', 'IR', 'Nom propre', '2026-04-03', '2026-04-03', False),
    (2025, '', 'IR', 'Nom propre', '2026-04-04', '2026-04-03', True),

    (2026, '2072-IR', '', 'SCI', '2027-05-04', '2027-05-04', False),
    (2026, '2072-IR', '', 'SCI', '2027-05-05', '2027-05-04', True),
    (2028, '', 'IR', 'Nom propre', '2029-04-04', '2029-04-04', False),
    (2028, '', 'IR', 'Nom propre', '2029-04-05', '2029-04-04', True),
])
def test_s6_la_date_limite_est_strictement_depassee_pour_presumer(db_test, annee, reg26, reg, forme, aujourdhui, limite,
                                                                   presumee):
    t = _archiver_un_loyer_paye_en(db_test, annee, reg26, reg, forme, aujourdhui)
    if not presumee:
        assert t == []
    else:
        assert [(x['etat'], x['date'], x['limite_passee']) for x in t] == [(ETAT_PRESUMEE, limite, True)]

def _semer_s7(db, statut='clos', archive=0):
    semis_simple(db)
    paye(db, 'F1', 'LOC-EC', '2026-03', '2026-03-05')
    exercice(db, '2026-01-01', '2026-12-31', statut=statut, archive=archive)

def test_s7_exercice_clos_rien_depose_avant_la_date_limite_est_presume(db_test):
    _semer_s7(db_test)
    t = touches(db_test, {'F1': {'supprime': True}})
    assert [resume(x) for x in t] == [(SOC, '2072', ('2026-01-01', '2026-12-31'), ETAT_PRESUMEE, '2027-05-04', -60000,
                                       True, 'contribuable')]
    assert t[0]['limite_passee'] is False
    assert "exercice clos, date limite légale le 04/05/2027" in texte_suite(t[0], 'plus_exacte')

@pytest.mark.parametrize('statut, archive', [('ouvert', 0), ('a_verifier', 0), ('clos', 1)])
def test_s7_temoins_un_exercice_non_clos_ou_archive_ne_presume_rien(db_test, statut, archive):
    """Documentation retirée de la version publique."""
    _semer_s7(db_test, statut=statut, archive=archive)
    assert touches(db_test, {'F1': {'supprime': True}}) == []

def test_s7_l_exercice_clos_d_une_autre_societe_ne_presume_rien(db_test):
    semis_simple(db_test)
    societe(db_test, 'AUTRE')
    paye(db_test, 'F1', 'LOC-EC', '2026-03', '2026-03-05')
    exercice(db_test, '2026-01-01', '2026-12-31', id_societe='AUTRE')
    assert touches(db_test, {'F1': {'supprime': True}}) == []

def _somme_faits(db, nature, periode, id_societe=SOC):
    conn = lecture(db)
    try:
        faits = []
        for (i,) in conn.execute("SELECT f.id_transaction FROM flux_financiers f JOIN locataires l ON "
                                 "l.id_locataire = f.id_locataire JOIN biens b ON b.id_bien = l.id_bien_affecte "
                                 "WHERE b.id_societe = ? AND f.archive = 0", (id_societe,)).fetchall():
            faits += faits_du_flux(conn, i)
        for (v,) in conn.execute("SELECT v.id_versement FROM versements_gestionnaire v JOIN biens b ON "
                                 "b.id_bien = v.id_bien WHERE b.id_societe = ?", (id_societe,)).fetchall():
            faits += [f for f in faits_du_versement(conn, v)[0] if f['origine'][0] == 'versement']
        return sum(f['montant_centimes'] for f in faits if f['nature'] == nature and tuple(f['periode']) == periode)
    finally:
        conn.close()

@pytest.mark.parametrize('regime_2026, regime, forme, nature', [
    ('2072-IR', '', 'SCI', '2072'), ('', 'IR', 'Nom propre', '2044'), ('', 'Micro-foncier', 'Nom propre', '2042')])
def test_s8_parite_ir_avec_un_bien_en_gestion_deleguee(db_test, regime_2026, regime, forme, nature):
    """Documentation retirée de la version publique."""
    from db.fiscal.moteur_ir import calculer_ir
    semis_simple(db_test, regime_2026=regime_2026, regime=regime, forme=forme)
    bien(db_test, 'B-GD')
    locataire(db_test, 'LOC-GD', 'B-GD')
    paye(db_test, 'F-A1', 'LOC-EC', '2026-04', '2026-04-05')
    paye(db_test, 'F-A2', 'LOC-EC', '2026-05', '2026-05-05')
    paye(db_test, 'F-G1', 'LOC-GD', '2026-01', '2026-01-05')
    paye(db_test, 'F-G2', 'LOC-GD', '2026-02', '2026-02-05')
    paye(db_test, 'F-G3', 'LOC-GD', '2026-03', '2026-03-05')
    paye(db_test, 'F-DEC', 'LOC-EC', '2025-12', '2026-01-10')
    versement(db_test, 'V1', 'B-GD', '2026-01-01', '2026-02-28', 120000)
    ligne_211 = calculer_ir(SOC, 2026)['lignes']['211']
    assert ligne_211 == 360000
    assert _somme_faits(db_test, nature, ('2026-01-01', '2026-12-31')) == 360000
    assert _somme_faits(db_test, nature, P2025) == 0

@pytest.mark.parametrize('regime_2026, regime, nature', [('2065-IS', '', '2065'), ('LMNP-BIC', '', '2031'),
                                                         ('', 'LMP', '2031')])
def test_s8_parite_is_et_bic_avec_les_creances(db_test, regime_2026, regime, nature):
    """Documentation retirée de la version publique."""
    from db.fiscal.creances import recettes_dues, total_societe
    semis_simple(db_test, regime_2026=regime_2026, regime=regime, forme='SARL')
    for i, m in enumerate(('2026-01', '2026-02', '2026-03'), 1):
        flux(db_test, f'F{i}', 'LOC-EC', m, report=7000 * i)
    flux(db_test, 'F-ANN', 'LOC-EC', '2026-04', statut='Annulé')
    flux(db_test, 'F-AUTRE', 'LOC-EC', '2025-12')
    conn = lecture(db_test)
    try:
        attendu = total_societe(recettes_dues(conn, SOC, '2026-01-01', '2026-12-31'))['total']
    finally:
        conn.close()
    assert attendu == 195000
    assert _somme_faits(db_test, nature, ('2026-01-01', '2026-12-31')) == 195000
    assert _somme_faits(db_test, nature, P2025) == 65000

def test_s9_deux_colonnes_de_regime_touchent_les_deux_declarations(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='2072-IR', regime='IS')
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    depot(db_test, '2072', *P2025, '2026-05-20')
    t = touches(db_test, {'F1': {'supprime': True}})
    assert [(x['nature'], x['etat'], x['delta_centimes']) for x in t] == [
        ('2065', ETAT_PRESUMEE, -65000), ('2072', ETAT_DEPOSEE, -60000)]

def test_s9_temoin_les_deux_colonnes_a_la_meme_nature_ne_touchent_qu_une_declaration(db_test):
    semis_simple(db_test, regime_2026='2072-IR', regime='IR')
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    depot(db_test, '2072', *P2025, '2026-05-20')
    t = touches(db_test, {'F1': {'supprime': True}})
    assert [(x['nature'], x['etat'], x['delta_centimes']) for x in t] == [('2072', ETAT_DEPOSEE, -60000)]

def test_s10_les_faits_apres_sont_lus_dans_la_transaction_ouverte_b11(db_test):
    """Documentation retirée de la version publique."""
    semer_s1(db_test)
    conn = lecture(db_test)
    avant = faits_du_flux(conn, 'F1')
    conn.execute("DELETE FROM flux_paiements_details WHERE id_transaction = 'F1'")
    conn.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
                 "VALUES ('F1', '2025-12-28', 65000, 'Virement')")
    apres = faits_du_flux(conn, 'F1')
    t = declarations_touchees(conn, avant, apres, AUJ)
    conn.rollback()
    conn.close()
    assert [resume(x) for x in t] == [(SOC, '2072', P2025, ETAT_DEPOSEE, '2026-05-20', 60000, True, 'tresor')]

    assert sql(db_test, "SELECT date_paiement FROM flux_paiements_details WHERE id_transaction = 'F1'") == [('2026-01-05',)]

def test_s11_un_loyer_deplace_d_une_societe_a_l_autre_touche_les_deux_b12(db_test):
    semis_simple(db_test)
    societe(db_test, 'SOC-B')
    bien(db_test, 'BIEN-B', 'SOC-B')
    locataire(db_test, 'LOC-B', 'BIEN-B')
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    depot(db_test, '2072', *P2025, '2026-05-20')
    depot(db_test, '2072', *P2025, '2026-05-22', id_societe='SOC-B')
    t = touches(db_test, {'F1': {'flux': {'id_locataire': 'LOC-B'}}})
    assert [resume(x) for x in t] == [
        ('SOC-B', '2072', P2025, ETAT_DEPOSEE, '2026-05-22', 60000, True, 'tresor'),
        (SOC, '2072', P2025, ETAT_DEPOSEE, '2026-05-20', -60000, True, 'contribuable')]

def _semer_s12(db):
    semis_simple(db)
    paye(db, 'F22', 'LOC-EC', '2022-06', '2022-06-10')
    paye(db, 'F23', 'LOC-EC', '2023-06', '2023-06-10')

def test_s12a_au_02_11_2026_la_2072_de_2022_est_prescrite_celle_de_2023_presumee(db_test):
    _semer_s12(db_test)
    t = touches(db_test, {'F22': {'supprime': True}, 'F23': {'supprime': True}})
    assert [(x['periode'][0][:4], x['etat'], x['date']) for x in t] == [
        ('2022', ETAT_PRESCRITE, '2025-12-31'), ('2023', ETAT_PRESUMEE, '2024-05-03')]
    assert question_de(t[0]) is None and suite_pour(t[0], 'deja_compte') is None
    assert texte_suite(t[0]) == TEXTE_PRESCRITE == (
        "Période prescrite : plus aucune rectification ni réclamation sur l'impôt de cette période. Si un déficit né de "
        "cette période est encore reporté, il reste contrôlable dans la limite du reliquat : voir le cabinet.")

@pytest.mark.parametrize('aujourdhui, etat', [('2025-12-30', ETAT_PRESUMEE), ('2025-12-31', ETAT_PRESUMEE),
                                              ('2026-01-01', ETAT_PRESCRITE)])
def test_s12_le_dernier_jour_du_delai_de_reprise_n_est_pas_encore_prescrit(db_test, aujourdhui, etat):
    """Documentation retirée de la version publique."""
    _semer_s12(db_test)
    t = touches(db_test, {'F22': {'supprime': True}}, aujourdhui=aujourdhui)
    assert [x['etat'] for x in t] == [etat]

def test_s12b_une_2065_prescrite_porte_la_meme_phrase_sans_cas_particulier(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    flux(db_test, 'F-OLD', 'LOC-EC', '2022-01')
    depot(db_test, '2065', '2021-07-01', '2022-06-30', '2022-09-15')
    t = touches(db_test, {'F-OLD': {'supprime': True}})
    assert [(x['nature'], x['etat'], x['periode']) for x in t] == [('2065', ETAT_PRESCRITE, ('2021-07-01', '2022-06-30'))]
    assert texte_suite(t[0]) == TEXTE_PRESCRITE

def test_s12c_toutes_prescrites_pas_de_page(db_test):
    _semer_s12(db_test)
    t = touches(db_test, {'F22': {'supprime': True}})
    assert toutes_prescrites(t) is True
    mixte = touches(db_test, {'F22': {'supprime': True}, 'F23': {'supprime': True}})
    assert toutes_prescrites(mixte) is False and toutes_prescrites([]) is False

def test_s12d_2065_contribuable_lese_aucune_date_calculee(db_test):
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    flux(db_test, 'F1', 'LOC-EC', '2025-10')
    depot(db_test, '2065', '2025-07-01', '2026-06-30', '2026-09-20')
    t = touches(db_test, {'F1': {'supprime': True}})
    assert texte_suite(t[0], 'plus_exacte') == (
        "2065 de l'exercice clos le 30/06/2026 déposée le 20/09/2026 : ce changement RETIRE 650,00" + E +
        ". Vous POUVEZ réclamer, au plus tard le 31/12 de la 2e année suivant le dernier versement de l'IS de cet "
        "exercice (en général le solde) ; si la société était déficitaire, le déficit reportable augmente, sans date "
        "certaine : voir le cabinet.")
    assert t[0]['fin_reclamation'] is None

def test_une_date_estimee_est_dite_estimee_dans_le_texte(db_test):
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    depot(db_test, '2072', *P2025, '2026-05-05', estimee=1)
    t = touches(db_test, {'F1': {'supprime': True}})
    assert texte_suite(t[0], 'plus_exacte').startswith(
        "2072 des revenus de 2025 date estimée le 05/05/2026 : ce changement RETIRE")

def _semer_s13(db):
    """Documentation retirée de la version publique."""
    semis_simple(db, id_locataire='T2')
    locataire(db, 'T1', 'BIEN-EC')
    paye(db, 'F-T1', 'T1', '2025-06', '2025-06-10')
    paye(db, 'F-T2', 'T2', '2025-06', '2025-06-12')
    poser_reprise(db, 'T1', '2026-07')

def test_s13_le_locataire_sans_reprise_reste_presume_pour_2025(db_test):
    _semer_s13(db_test)
    t = touches(db_test, {'F-T2': {'supprime': True}})
    assert [(x['etat'], x['delta_centimes']) for x in t] == [(ETAT_PRESUMEE, -60000)]

def test_s13_le_locataire_repris_en_2026_n_est_jamais_presume_pour_2025(db_test):
    _semer_s13(db_test)
    assert touches(db_test, {'F-T1': {'supprime': True}}) == []

def test_s13_les_deux_ensemble_la_declaration_est_presumee_pour_le_seul_locataire_au_dessus_du_plancher(db_test):
    _semer_s13(db_test)
    t = touches(db_test, {'F-T1': {'supprime': True}, 'F-T2': {'supprime': True}})
    assert [(x['etat'], x['delta_centimes']) for x in t] == [(ETAT_PRESUMEE, -60000)]

def test_s13_le_plancher_est_la_reprise_seule_le_bord_du_mois(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    paye(db_test, 'F-AVANT', 'LOC-EC', '2025-05', '2025-05-31')
    paye(db_test, 'F-REPRISE', 'LOC-EC', '2025-06', '2025-06-01')
    poser_reprise(db_test, 'LOC-EC', '2025-06')
    assert touches(db_test, {'F-AVANT': {'supprime': True}}) == []
    assert [x['etat'] for x in touches(db_test, {'F-REPRISE': {'supprime': True}})] == [ETAT_PRESUMEE]

def test_un_depot_saisi_prime_sur_le_plancher(db_test):
    """Documentation retirée de la version publique."""
    _semer_s13(db_test)
    depot(db_test, '2072', *P2025, '2026-05-20')
    assert [x['etat'] for x in touches(db_test, {'F-T1': {'supprime': True}})] == [ETAT_DEPOSEE]

def _semer_s14(db):
    """Documentation retirée de la version publique."""
    semis_simple(db, regime_2026='', regime='IR', forme='Nom propre')
    paye(db, 'F-FEV', 'LOC-EC', '2026-02', '2026-02-05')
    versement(db, 'V1', 'BIEN-EC', '2026-01-01', '2026-03-31', 150000, date='2026-04-05')
    depot(db, '2044', '2026-01-01', '2026-12-31', '2027-04-10')

def test_s14_un_paiement_corrige_sur_un_loyer_couvert_ne_touche_pas_la_2044(db_test):
    _semer_s14(db_test)

    changement = {'F-FEV': {'flux': {'total_encaisse_reel': 50000}, 'details': [('2026-02-05', 50000)]}}
    assert touches(db_test, changement, aujourdhui='2027-06-01') == []

def test_s14_le_meme_paiement_corrige_sur_un_loyer_non_couvert_touche_la_2044(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='', regime='IR', forme='Nom propre')
    paye(db_test, 'F-FEV', 'LOC-EC', '2026-02', '2026-02-05')
    depot(db_test, '2044', '2026-01-01', '2026-12-31', '2027-04-10')
    changement = {'F-FEV': {'flux': {'total_encaisse_reel': 50000}, 'details': [('2026-02-05', 50000)]}}
    t = touches(db_test, changement, aujourdhui='2027-06-01')
    assert [(x['nature'], x['delta_centimes']) for x in t] == [('2044', -13847)]

def test_s14_un_versement_modifie_qui_ne_couvre_plus_le_loyer_touche_la_2044(db_test):
    _semer_s14(db_test)
    conn = lecture(db_test)
    avant, apres = faits_du_versement(conn, 'V1', {'versement': {'periode_fin': '2026-01-31'}})
    t = declarations_touchees(conn, avant, apres, '2027-06-01')
    conn.close()

    assert [resume(x) for x in t] == [
        (SOC, '2044', ('2026-01-01', '2026-12-31'), ETAT_DEPOSEE, '2027-04-10', 60000, True, 'tresor')]

def test_s14_supprimer_le_versement_retire_sa_recette_et_remet_le_loyer(db_test):
    _semer_s14(db_test)
    conn = lecture(db_test)
    avant, apres = faits_du_versement(conn, 'V1', {'supprime': True})
    t = declarations_touchees(conn, avant, apres, '2027-06-01')
    conn.close()
    assert [x['delta_centimes'] for x in t] == [60000 - 150000]

def test_s14_un_loyer_couvert_par_deux_versements_reste_couvert_si_l_un_disparait(db_test):
    _semer_s14(db_test)
    versement(db_test, 'V2', 'BIEN-EC', '2026-02-01', '2026-02-28', 60000, date='2026-03-05')
    conn = lecture(db_test)
    avant, apres = faits_du_versement(conn, 'V1', {'supprime': True})
    t = declarations_touchees(conn, avant, apres, '2027-06-01')
    conn.close()
    assert [x['delta_centimes'] for x in t] == [-150000]

def test_un_fait_au_montant_inconnu_qui_entre_touche_avec_un_sens_inconnu(db_test):
    semer_s1(db_test)
    conn = lecture(db_test)
    t = declarations_touchees(conn, [], [_fait(montant=0, connu=False)], AUJ)
    conn.close()
    assert [(x['etat'], x['montant_connu'], x['sens'], x['delta_centimes']) for x in t] == [
        (ETAT_DEPOSEE, False, 'inconnu', 0)]
    assert [c for c, _ in question_de(t[0])['choix']] == ['ne_sait_pas']
    assert suite_pour(t[0], 'ne_sait_pas') == 'a_verifier_cabinet'
    with pytest.raises(ValueError):
        suite_pour(t[0], 'deja_compte')

def test_un_fait_inconnu_present_des_deux_cotes_ne_touche_rien(db_test):
    semer_s1(db_test)
    conn = lecture(db_test)
    f = _fait(montant=0, connu=False)
    assert declarations_touchees(conn, [f], [f], AUJ) == []
    conn.close()

def test_un_sens_inconnu_presume_offre_aussi_pas_deposee(db_test):
    semis_simple(db_test)
    conn = lecture(db_test)
    t = declarations_touchees(conn, [], [_fait(montant=0, connu=False)], AUJ)
    conn.close()
    assert [x['etat'] for x in t] == [ETAT_PRESUMEE]
    assert [c for c, _ in question_de(t[0])['choix']] == ['ne_sait_pas', 'pas_deposee']

def test_un_loyer_archive_n_a_aucun_fait_et_l_archiver_retire_les_siens(db_test):
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    paye(db_test, 'F2', 'LOC-EC', '2025-07', '2025-07-10', archive=1)
    conn = lecture(db_test)
    assert faits_du_flux(conn, 'F2') == []
    assert [f['montant_centimes'] for f in faits_du_flux(conn, 'F1')] == [60000]
    assert faits_du_flux(conn, 'F1', {'flux': {'archive': 1}}) == []
    assert faits_du_flux(conn, 'F1', {'supprime': True}) == []
    conn.close()

def test_un_loyer_neuf_a_des_faits_apres_et_aucun_avant(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    depot(db_test, '2072', *P2025, '2026-05-20')
    conn = lecture(db_test)
    ligne = {'mois_facturation': '2025-06', 'id_locataire': 'LOC-EC', 'loyer_hc_appele': 60000, 'charges_appelees': 5000,
             'total_appele': 65000, 'total_encaisse_reel': 65000, 'archive': 0, 'taux_tva_pdm': None, 'tva_appelee': 0,
             'tva_base_ht': None}
    assert faits_du_flux(conn, None) == []
    apres = faits_du_flux(conn, None, {'flux': ligne, 'details': [('2025-06-10', 65000)]})
    t = declarations_touchees(conn, [], apres, AUJ)
    conn.close()
    assert [resume(x) for x in t] == [(SOC, '2072', P2025, ETAT_DEPOSEE, '2026-05-20', 60000, True, 'tresor')]

def test_un_loyer_sans_bien_ou_sans_societe_n_a_pas_de_declaration(db_test):
    societe(db_test)
    bien(db_test, 'B-SANS-SOCIETE', id_societe=SOC)
    sql(db_test, "UPDATE biens SET id_societe = NULL WHERE id_bien = 'B-SANS-SOCIETE'")
    locataire(db_test, 'LOC-SANS-SOC', 'B-SANS-SOCIETE')
    sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, statut_locataire, archive) "
                 "VALUES ('LOC-ORPH', 'Locataire orphelin', 'Actif', 0)")
    paye(db_test, 'F-A', 'LOC-SANS-SOC', '2025-06', '2025-06-10')
    paye(db_test, 'F-B', 'LOC-ORPH', '2025-06', '2025-06-10')
    conn = lecture(db_test)
    assert faits_du_flux(conn, 'F-A') == [] and faits_du_flux(conn, 'F-B') == []
    conn.close()

def _211(id_societe=SOC):
    from db.fiscal.moteur_ir import calculer_ir
    return calculer_ir(id_societe, 2026)['lignes']['211']

def _geste_versement(db, id_versement, surcharge, ecriture, societes=(SOC,)):
    """Documentation retirée de la version publique."""
    avant_211 = {s: _211(s) for s in societes}
    conn = lecture(db)
    avant, apres = faits_du_versement(conn, id_versement, surcharge)
    t = declarations_touchees(conn, avant, apres, '2027-06-01')
    conn.close()
    ecriture(db)
    vrai = {s: _211(s) - avant_211[s] for s in societes}
    return {(x['id_societe'], x['nature']): x['delta_centimes'] for x in t}, {s: d for s, d in vrai.items() if d}

def _semer_trois_loyers(db):
    semis_simple(db, regime_2026='', regime='IR', forme='Nom propre')
    for ident, mois in (('F-JAN', '2026-01'), ('F-FEV', '2026-02'), ('F-MAR', '2026-03')):
        paye(db, ident, 'LOC-EC', mois, mois + '-05')
    depot(db, '2044', '2026-01-01', '2026-12-31', '2027-04-10')

def test_c1_extension_d_un_versement_retire_le_loyer_qu_il_se_met_a_couvrir(db_test):
    """Documentation retirée de la version publique."""
    _semer_trois_loyers(db_test)
    versement(db_test, 'V1', 'BIEN-EC', '2026-01-01', '2026-01-31', 60000, date='2026-02-05')
    decide, vrai = _geste_versement(
        db_test, 'V1', {'versement': {'periode_fin': '2026-02-28'}},
        lambda db: sql(db, "UPDATE versements_gestionnaire SET periode_fin = '2026-02-28' WHERE id_versement = 'V1'"))
    assert vrai == {SOC: -60000} and decide == {(SOC, '2044'): -60000}

def test_c1_creation_d_un_versement_qui_couvre_deux_loyers_ne_change_rien_au_total(db_test):
    """Documentation retirée de la version publique."""
    _semer_trois_loyers(db_test)
    neuf = {'id_versement': 'V9', 'id_bien': 'BIEN-EC', 'id_locataire': None, 'date_versement': '2026-04-05',
            'periode_debut': '2026-02-01', 'periode_fin': '2026-03-31', 'loyer_brut_encaisse': 120000,
            'honoraires_gestionnaire': 0, 'autres_retenues': 0, 'montant_net_recu': 120000}
    decide, vrai = _geste_versement(db_test, None, {'versement': neuf},
                                    lambda db: versement(db, 'V9', 'BIEN-EC', '2026-02-01', '2026-03-31', 120000,
                                                         date='2026-04-05'))
    assert vrai == {} and decide == {}

def test_c1_deplacement_d_un_versement_de_janvier_a_mars_ne_change_rien_au_total(db_test):
    _semer_trois_loyers(db_test)
    versement(db_test, 'V1', 'BIEN-EC', '2026-01-01', '2026-01-31', 60000, date='2026-02-05')
    decide, vrai = _geste_versement(
        db_test, 'V1', {'versement': {'periode_debut': '2026-03-01', 'periode_fin': '2026-03-31'}},
        lambda db: sql(db, "UPDATE versements_gestionnaire SET periode_debut = '2026-03-01', periode_fin = '2026-03-31' "
                           "WHERE id_versement = 'V1'"))
    assert vrai == {} and decide == {}

def test_c1_temoin_reduction_du_versement_les_deux_loyers_redeviennent_comptes(db_test):
    """Documentation retirée de la version publique."""
    _semer_trois_loyers(db_test)
    versement(db_test, 'V1', 'BIEN-EC', '2026-01-01', '2026-03-31', 180000, date='2026-04-05')
    decide, vrai = _geste_versement(
        db_test, 'V1', {'versement': {'periode_fin': '2026-01-31'}},
        lambda db: sql(db, "UPDATE versements_gestionnaire SET periode_fin = '2026-01-31' WHERE id_versement = 'V1'"))
    assert vrai == {SOC: 120000} and decide == {(SOC, '2044'): 120000}

@pytest.mark.parametrize('autre_societe, attendu', [

    (False, {(SOC, '2044'): 10000}),

    (True, {(SOC, '2044'): -40000, ('SOC-B', '2044'): 50000}),
])
def test_c1_un_versement_qui_change_de_bien_ou_de_societe_est_juste_des_deux_cotes(db_test, autre_societe, attendu):
    semis_simple(db_test, regime_2026='', regime='IR', forme='Nom propre')
    soc_b = 'SOC-B' if autre_societe else SOC
    if autre_societe:
        societe(db_test, 'SOC-B', regime_2026='', regime='IR', forme='Nom propre')
        depot(db_test, '2044', '2026-01-01', '2026-12-31', '2027-04-10', id_societe='SOC-B')
    bien(db_test, 'BIEN-B', soc_b)
    locataire(db_test, 'LOC-B', 'BIEN-B')
    paye(db_test, 'FA', 'LOC-EC', '2026-01', '2026-01-05')
    paye(db_test, 'FB', 'LOC-B', '2026-01', '2026-01-05', loyer=50000, charges=5000)
    depot(db_test, '2044', '2026-01-01', '2026-12-31', '2027-04-10')
    versement(db_test, 'V1', 'BIEN-EC', '2026-01-01', '2026-01-31', 100000, date='2026-02-05')
    decide, vrai = _geste_versement(
        db_test, 'V1', {'versement': {'id_bien': 'BIEN-B'}},
        lambda db: sql(db, "UPDATE versements_gestionnaire SET id_bien = 'BIEN-B' WHERE id_versement = 'V1'"),
        societes=(SOC, soc_b))
    assert decide == attendu
    assert vrai == {s: d for (s, _), d in attendu.items()}

def test_c1_le_couple_partage_le_meme_ensemble_de_loyers_concernes(db_test):
    """Documentation retirée de la version publique."""
    _semer_trois_loyers(db_test)
    versement(db_test, 'V1', 'BIEN-EC', '2026-01-01', '2026-01-31', 60000, date='2026-02-05')
    conn = lecture(db_test)
    avant, apres = faits_du_versement(conn, 'V1', {'versement': {'periode_fin': '2026-02-28'}})
    conn.close()
    assert sorted(f['origine'][1] for f in avant if f['origine'][0] == 'flux') == ['F-FEV']
    assert [f['origine'][1] for f in apres if f['origine'][0] == 'flux'] == []
    assert [f['montant_centimes'] for f in avant if f['origine'][0] == 'versement'] == [60000]
    assert [f['montant_centimes'] for f in apres if f['origine'][0] == 'versement'] == [60000]

def test_c9_le_montant_d_une_declaration_presumee_exclut_les_faits_sous_le_plancher(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    flux(db_test, 'F1', 'LOC-EC', '2025-07', encaisse=65000)
    detail(db_test, 'F1', '2025-06-28', 30000)
    detail(db_test, 'F1', '2025-07-03', 35000)
    poser_reprise(db_test, 'LOC-EC', '2025-07')
    t = touches(db_test, {'F1': {'supprime': True}})
    assert [(x['etat'], x['delta_centimes'], x['sens']) for x in t] == [(ETAT_PRESUMEE, -32308, 'contribuable')]
    assert "323,08" in texte_suite(t[0], 'plus_exacte')

def test_c9_un_changement_entierement_sous_le_plancher_n_est_pas_presume(db_test):
    semis_simple(db_test)
    flux(db_test, 'F1', 'LOC-EC', '2025-07', encaisse=65000)
    detail(db_test, 'F1', '2025-06-28', 65000)
    poser_reprise(db_test, 'LOC-EC', '2025-07')
    assert touches(db_test, {'F1': {'supprime': True}}) == []

def test_c9_un_depot_saisi_garde_le_montant_total_meme_sous_le_plancher(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    flux(db_test, 'F1', 'LOC-EC', '2025-07', encaisse=65000)
    detail(db_test, 'F1', '2025-06-28', 30000)
    detail(db_test, 'F1', '2025-07-03', 35000)
    poser_reprise(db_test, 'LOC-EC', '2025-07')
    depot(db_test, '2072', *P2025, '2026-05-20')
    assert [x['delta_centimes'] for x in touches(db_test, {'F1': {'supprime': True}})] == [-60000]

def test_c9_un_changement_de_somme_nulle_au_dessus_du_plancher_n_est_pas_presume_meme_si_un_fait_sous_le_plancher_change(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    conn = lecture(db_test)
    sous = _fait(montant=30000, origine=('flux', 'SOUS'), date='2025-06-28', reprise='2025-07')
    avant = [sous, _fait(montant=10000, origine=('flux', 'B'), date='2025-08-01', reprise='2025-07'),
             _fait(montant=20000, origine=('flux', 'C'), date='2025-09-01', reprise='2025-07')]
    apres = [_fait(montant=20000, origine=('flux', 'B'), date='2025-08-01', reprise='2025-07'),
             _fait(montant=10000, origine=('flux', 'C'), date='2025-09-01', reprise='2025-07')]
    assert declarations_touchees(conn, avant, apres, AUJ) == []

    t = declarations_touchees(conn, avant, apres[:1], AUJ)
    conn.close()
    assert [(x['etat'], x['delta_centimes']) for x in t] == [(ETAT_PRESUMEE, 20000 - 10000 - 20000)]

def test_c11_un_mois_facture_mal_forme_donne_un_fait_au_montant_inconnu_pas_aucun_fait(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='2065-IS', cloture='31/12')
    flux(db_test, 'F1', 'LOC-EC', '2025-06')
    depot(db_test, '2065', *P2025, '2026-05-20')
    conn = lecture(db_test)
    avant = faits_du_flux(conn, 'F1')
    apres = faits_du_flux(conn, 'F1', {'flux': {'mois_facturation': '2025-9'}})
    t = declarations_touchees(conn, avant, apres, AUJ)
    conn.close()
    assert [(f['montant_centimes'], f['montant_connu']) for f in avant] == [(65000, True)]
    assert [(f['montant_centimes'], f['montant_connu'], f['nature']) for f in apres] == [(0, False, '2065')]
    assert [(x['nature'], x['etat'], x['montant_connu'], x['sens']) for x in t] == [('2065', ETAT_DEPOSEE, False, 'inconnu')]

def test_c11_sans_annee_lisible_rien_a_placer(db_test):
    semis_simple(db_test, regime_2026='2065-IS', cloture='31/12')
    flux(db_test, 'F1', 'LOC-EC', '2025-06')
    conn = lecture(db_test)
    assert faits_du_flux(conn, 'F1', {'flux': {'mois_facturation': 'juin'}}) == []
    conn.close()

def _touche_synthetique(db, nature, periode, delta, depot_le='2026-05-20'):
    depot(db, nature, *periode, depot_le)
    conn = lecture(db)
    apres = [_fait(nature=nature, periode=periode, montant=abs(delta), date=periode[0])] if delta > 0 else []
    avant = [_fait(nature=nature, periode=periode, montant=abs(delta), date=periode[0])] if delta < 0 else []
    (t,) = declarations_touchees(conn, avant, apres, AUJ)
    conn.close()
    return t

def test_c4_la_2031_recoit_le_texte_ir_et_la_2042_c_pro_est_a_corriger(db_test):
    """Documentation retirée de la version publique."""
    societe(db_test, regime_2026='LMNP-BIC', forme='Nom propre')
    t = _touche_synthetique(db_test, '2031', P2025, 65000)
    assert texte_suite(t, 'plus_exacte') == (
        "2031 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : ce changement AJOUTE 650,00" + E + ". Une déclaration "
        "rectificative est DUE, au plus tard le 31/12/2028 ; la 2042-C-PRO est alors à corriger dans le même délai. "
        "Déposée avant toute demande ou tout contrôle de l'administration, pour une erreur non intentionnelle, l'intérêt de "
        "retard est réduit de moitié si le supplément d'impôt est payé au plus tard à la date limite de l'avis d'imposition "
        "(art. 1727 V CGI) ; la majoration de 10 % de l'art. 1758 A ne s'applique pas.")

@pytest.mark.parametrize('nature, intitule', [
    ('2072', "2072 des revenus de 2025"), ('2044', "2044 des revenus de 2025"),
    ('2042', "2042 (case 4BE) des revenus de 2025"), ('2042-C-PRO', "2042-C-PRO des revenus de 2025"),
    ('2065', "2065 de l'exercice clos le 31/12/2025"), ('2031', "2031 de l'exercice clos le 31/12/2025")])
def test_les_intitules_disent_l_annee_des_revenus_ou_la_cloture(db_test, nature, intitule):
    """Documentation retirée de la version publique."""
    societe(db_test)
    t = _touche_synthetique(db_test, nature, P2025, -65000)
    assert texte_suite(t, 'plus_exacte').startswith(intitule + " déposée le 20/05/2026 : ce changement RETIRE")
