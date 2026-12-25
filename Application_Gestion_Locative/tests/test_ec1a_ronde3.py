"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest
from werkzeug.datastructures import MultiDict

from db import declarations_deposees as dd
from db.faits_declares import faits_du_flux, faits_du_versement
from db.garde_exercice_clos import (
    ETAT_DEPOSEE, ETAT_PRESUMEE, date_limite_depot, declarations_touchees, question_de, suite_pour, texte_suite,
)
from tests.ec1a_outils import (
    SOC, bien, cocher, decocher, depot, exercice, flux, flux_sans_controle, formulaires_rendus, lecture, locataire,
    paye, poser_reprise, semis_simple, societe, sql, versement,
)
from tests.test_ec1a_decision import AUJ, E, P2025, _fait, _touche_synthetique, touches
from tests.test_ec1a_ecran import PERIODE_2025, URL, champ, client, verdict  # noqa: F401  (client : fixture réutilisée)

def _formulaire(client, fin_action, page_html=None):
    page = page_html if page_html is not None else client.get(URL, query_string={'id_societe': SOC}).get_data(as_text=True)
    trouves = [f for f in formulaires_rendus(page) if f[0].endswith(fin_action)]
    assert len(trouves) == 1, (fin_action, [f[0] for f in formulaires_rendus(page)])
    return trouves[0]

def _remplir(champs, **valeurs):
    return [(n, valeurs.get(n, v)) for n, v in champs]

def _envoi_ajout(client, cases=(), **valeurs):
    action, champs = _formulaire(client, '/ajouter')
    champs = _remplir(champs, **dict({'periode': PERIODE_2025, 'date_depot': '2026-05-20'}, **valeurs))
    for nom in cases:
        champs = cocher(champs, nom)
    return client.post(action, data=MultiDict(champs)), champs

def test_v1_le_formulaire_rendu_envoie_zero_puis_un_pour_une_case_cochee(client):
    """Documentation retirée de la version publique."""
    _, champs = _envoi_ajout(client, cases=('date_estimee', 'rectificative'))
    noms = [(n, v) for n, v in champs if n in ('date_estimee', 'rectificative')]
    assert noms == [('date_estimee', '0'), ('date_estimee', '1'), ('rectificative', '0'), ('rectificative', '1')]

@pytest.mark.parametrize('cases, attendu', [
    ((), (0, 0)), (('date_estimee',), (1, 0)), (('rectificative',), (0, 1)), (('date_estimee', 'rectificative'), (1, 1))])
def test_v1_ajout_une_sonde_par_case(client, db_test, cases, attendu):
    r, _ = _envoi_ajout(client, cases=cases)
    assert r.status_code == 302
    assert sql(db_test, "SELECT date_estimee, rectificative FROM declarations_deposees") == [attendu]

def test_v1_ajout_d_une_rectificative_est_accepte_et_l_original_ne_bouge_pas(client, db_test):
    depot(db_test, '2072', *P2025, '2026-05-20')
    r, _ = _envoi_ajout(client, cases=('rectificative',), date_depot='2026-07-01')
    assert r.status_code == 302
    assert sql(db_test, "SELECT id, date_depot, date_estimee, rectificative, archive FROM declarations_deposees ORDER BY id") \
        == [(1, '2026-05-20', 0, 0, 0), (2, '2026-07-01', 0, 1, 0)]

def _envoi_correction(client, id_depot, cases=(), decochees=(), **valeurs):
    action, champs = _formulaire(client, f'/{id_depot}/corriger')
    champs = _remplir(champs, **valeurs)
    for nom in decochees:
        champs = decocher(champs, nom)
    for nom in cases:
        champs = cocher(champs, nom)
    return client.post(action, data=MultiDict(champs)), champs

def test_v1_corriger_seulement_la_note_d_une_rectificative_estimee_ne_change_rien_d_autre(client, db_test):
    """Documentation retirée de la version publique."""
    depot(db_test, '2072', *P2025, '2026-05-20')
    depot(db_test, '2072', *P2025, '2026-07-01', estimee=1, rectificative=1, note='avant')
    avant = sql(db_test, "SELECT id_societe, nature, periode_debut, periode_fin, date_depot, date_estimee, rectificative, "
                         "archive FROM declarations_deposees ORDER BY id")
    r, champs = _envoi_correction(client, 2, note='nouvelle note')
    assert ('date_estimee', '1') in champs and ('rectificative', '1') in champs
    assert r.status_code == 302, verdict(r.get_data(as_text=True))
    assert sql(db_test, "SELECT id_societe, nature, periode_debut, periode_fin, date_depot, date_estimee, rectificative, "
                        "archive FROM declarations_deposees ORDER BY id") == avant
    assert sql(db_test, "SELECT note FROM declarations_deposees ORDER BY id") == [('',), ('nouvelle note',)]

@pytest.mark.parametrize('case, autre', [('date_estimee', 'rectificative'), ('rectificative', 'date_estimee')])
def test_v1_corriger_decocher_une_case_garde_l_autre(client, db_test, case, autre):
    depot(db_test, '2072', *P2025, '2026-07-01', estimee=1, rectificative=1)
    r, _ = _envoi_correction(client, 1, decochees=(case,))
    assert r.status_code == 302
    assert sql(db_test, f"SELECT {case}, {autre} FROM declarations_deposees") == [(0, 1)]

@pytest.mark.parametrize('case, autre', [('date_estimee', 'rectificative'), ('rectificative', 'date_estimee')])
def test_v1_corriger_cocher_une_case_vide_garde_l_autre_vide(client, db_test, case, autre):
    depot(db_test, '2072', *P2025, '2026-05-20')
    r, _ = _envoi_correction(client, 1, cases=(case,))
    assert r.status_code == 302
    assert sql(db_test, f"SELECT {case}, {autre} FROM declarations_deposees") == [(1, 0)]

def test_v1_un_refus_d_ajout_garde_les_cases_cochees_et_le_renvoi_du_formulaire_reaffiche_aboutit(client, db_test):
    r, _ = _envoi_ajout(client, cases=('date_estimee', 'rectificative'), date_depot='2025-12-30', note='ma note')
    page = r.get_data(as_text=True)
    assert r.status_code == 200 and "précède la fin de la période" in verdict(page)
    assert re.search(r'name="date_estimee" value="1" checked', page) and re.search(r'name="rectificative" value="1" checked', page)

    action, champs = _formulaire(client, '/ajouter', page)
    assert ('date_estimee', '1') in champs and ('rectificative', '1') in champs and ('note', 'ma note') in champs
    champs = _remplir(champs, date_depot='2026-05-20')
    assert client.post(action, data=MultiDict(champs)).status_code == 302
    assert sql(db_test, "SELECT date_estimee, rectificative, note FROM declarations_deposees") == [(1, 1, 'ma note')]

def test_v1_un_refus_de_correction_garde_les_cases_cochees_dans_la_ligne(client, db_test):
    depot(db_test, '2072', *P2025, '2026-05-20')
    r, _ = _envoi_correction(client, 1, cases=('date_estimee', 'rectificative'), date_depot='2025-06-01')
    page = r.get_data(as_text=True)
    assert r.status_code == 200
    ligne = re.search(r'<tr data-depot="1".*?</tr>', page, re.S).group(0)
    assert re.search(r'name="date_estimee" value="1" checked', ligne) and re.search(r'name="rectificative" value="1" checked', ligne)
    assert sql(db_test, "SELECT date_estimee, rectificative FROM declarations_deposees") == [(0, 0)]

def test_e06_une_ecriture_du_registre_ouvre_sa_transaction_en_immediat_avant_la_premiere_ecriture(client, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import core
    trace = []
    ouvrir = core.get_db

    def ouvrir_avec_trace():
        conn = ouvrir()
        conn.set_trace_callback(trace.append)
        return conn

    monkeypatch.setattr(core, 'get_db', ouvrir_avec_trace)
    r, _ = _envoi_ajout(client)
    assert r.status_code == 302
    instructions = [t.strip().upper() for t in trace]
    ouverture = next(i for i, t in enumerate(instructions) if t.startswith('BEGIN IMMEDIATE'))
    ecriture = next(i for i, t in enumerate(instructions) if t.startswith('INSERT INTO DECLARATIONS_DEPOSEES'))
    assert ouverture < ecriture

def _categories_des_flashs(client):
    with client.session_transaction() as s:
        return [c for c, _ in s.get('_flashes', [])]

def test_e08_la_categorie_du_flash_d_un_succes_est_success_et_un_refus_n_en_pose_aucun(client, db_test):
    _envoi_ajout(client)
    assert _categories_des_flashs(client) == ['success']
    with client.session_transaction() as s:
        s.pop('_flashes', None)
    _envoi_ajout(client, date_depot='2025-12-30')
    assert _categories_des_flashs(client) == []
    r = client.post(f"{URL}/{SOC}/1/corriger", data={'date_depot': '2026-05-21'})
    assert r.status_code == 302 and _categories_des_flashs(client) == ['success']
    with client.session_transaction() as s:
        s.pop('_flashes', None)
    client.post(f"{URL}/{SOC}/1/archiver")
    assert _categories_des_flashs(client) == ['success']
    with client.session_transaction() as s:
        s.pop('_flashes', None)
    client.post(f"{URL}/{SOC}/deposees-jusqu-au", data={'jusqu_au': '2026-06-30'})
    assert _categories_des_flashs(client) == ['success']

def test_une_erreur_qui_n_est_pas_une_date_n_est_pas_dite_date_illisible(client, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def casse(*a, **k):
        raise ValueError("boum de calcul")
    action, champs = _formulaire(client, '/ajouter')
    champs = _remplir(champs, periode=PERIODE_2025, date_depot='2026-05-20')
    monkeypatch.setattr(dd, 'periodes_proposees', casse)
    r = client.post(action, data=MultiDict(champs))
    page = r.get_data(as_text=True)
    assert r.status_code == 302 and 'illisible' not in page
    assert _categories_des_flashs(client) == ['warning']
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)]

@pytest.mark.parametrize('regime_2026, nature', [('2065-IS', '2065'), ('LMNP-BIC', '2031')])
def test_v2_la_creance_suit_la_regle_des_null_valeurs_ecrites_a_la_main(db_test, regime_2026, nature):
    """Documentation retirée de la version publique."""
    from db.fiscal.creances import recettes_dues, total_societe
    semis_simple(db_test, regime_2026=regime_2026, forme='SARL')
    flux_sans_controle(db_test, 'FA', 'LOC-EC', '2026-01', None, None, 65000)
    flux_sans_controle(db_test, 'FB', 'LOC-EC', '2026-02', 60000, None, 65000)
    flux_sans_controle(db_test, 'FC', 'LOC-EC', '2026-03', None, 5000, 65000)
    flux_sans_controle(db_test, 'FD', 'LOC-EC', '2026-04', 0, 0, 65000)
    conn = lecture(db_test)
    try:
        faits = {i: [f['montant_centimes'] for f in faits_du_flux(conn, i) if f['nature'] == nature]
                 for i in ('FA', 'FB', 'FC', 'FD')}
        verite = total_societe(recettes_dues(conn, SOC, '2026-01-01', '2026-12-31'))['total']
    finally:
        conn.close()
    assert faits == {'FA': [65000], 'FB': [60000], 'FC': [5000], 'FD': []}
    assert verite == 130000 and sum(sum(v) for v in faits.values()) == 130000

def _geste(db, aujourdhui=AUJ, soc=SOC):
    conn = lecture(db)
    try:
        return [(p['nature'], p['debut']) for p in dd.periodes_proposees(conn, soc, aujourdhui, depuis_premier_loyer=True)]
    finally:
        conn.close()

def test_v3_m07_l_exercice_clos_le_mois_du_premier_loyer_est_propose(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    flux(db_test, 'F1', 'LOC-EC', '2025-06')
    assert _geste(db_test) == [('2065', '2025-07-01'), ('2065', '2024-07-01')]

    sql(db_test, "UPDATE flux_financiers SET mois_facturation = '2025-07' WHERE id_transaction = 'F1'")
    assert _geste(db_test) == [('2065', '2025-07-01')]

def test_v3_m10_le_loyer_du_mois_meme_de_la_reprise_ouvre_la_premiere_periode(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    flux(db_test, 'F0', 'LOC-EC', '2025-02')
    flux(db_test, 'F1', 'LOC-EC', '2025-03')
    poser_reprise(db_test, 'LOC-EC', '2025-03')
    assert _geste(db_test) == [('2072', '2025-01-01')]
    sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = 'F1'")
    assert _geste(db_test) == []

def test_v3_m11_un_loyer_archive_ne_compte_pas_pour_le_premier_mois(db_test):
    semis_simple(db_test)
    flux(db_test, 'F-ARCHIVE', 'LOC-EC', '2023-06', archive=1)
    flux(db_test, 'F1', 'LOC-EC', '2025-06')
    assert _geste(db_test) == [('2072', '2025-01-01')]

def test_v3_m63_une_societe_a_versements_seuls_a_ses_periodes(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    versement(db_test, 'V1', 'BIEN-EC', '2025-01-01', '2025-03-31', 180000, date='2025-04-05')
    assert _geste(db_test) == [('2072', '2025-01-01')]
    sql(db_test, "UPDATE versements_gestionnaire SET periode_debut = '', periode_fin = '' WHERE id_versement = 'V1'")
    assert _geste(db_test) == [('2072', '2025-01-01')]

def test_v3_une_societe_sans_loyer_ni_versement_n_a_aucune_periode_de_geste(db_test):
    semis_simple(db_test)
    assert _geste(db_test) == []

def test_v3_m64_un_mois_facture_mal_forme_n_ouvre_pas_de_periode(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    flux_sans_controle(db_test, 'F-MAL', 'LOC-EC', '2024-0', 60000, 5000, 65000)
    flux(db_test, 'F1', 'LOC-EC', '2025-06')
    assert _geste(db_test) == [('2072', '2025-01-01')]

def test_m23_au_jour_meme_de_la_date_limite_la_limite_n_est_pas_passee(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2026-03', '2026-03-05')
    exercice(db_test, '2026-01-01', '2026-12-31', statut='clos')
    jour = touches(db_test, {'F1': {'supprime': True}}, aujourdhui='2027-05-04')[0]
    lendemain = touches(db_test, {'F1': {'supprime': True}}, aujourdhui='2027-05-05')[0]
    assert (jour['limite_passee'], lendemain['limite_passee']) == (False, True)
    assert "exercice clos, date limite légale le 04/05/2027" in texte_suite(jour, 'plus_exacte')
    assert "date limite légale passée le 04/05/2027" in texte_suite(lendemain, 'plus_exacte')

def test_m28_un_fait_au_montant_inconnu_qui_sort_touche_la_declaration(db_test):
    semis_simple(db_test)
    depot(db_test, '2072', *P2025, '2026-05-20')
    conn = lecture(db_test)
    t = declarations_touchees(conn, [_fait(montant=0, connu=False)], [], AUJ)
    conn.close()
    assert [(x['etat'], x['sens'], x['montant_connu']) for x in t] == [(ETAT_DEPOSEE, 'inconnu', False)]

@pytest.mark.parametrize('avant_connu, apres_connu', [(False, True), (True, False)])
def test_m29_un_fait_qui_passe_de_connu_a_inconnu_a_montant_egal_touche_la_declaration(db_test, avant_connu, apres_connu):
    semis_simple(db_test)
    depot(db_test, '2072', *P2025, '2026-05-20')
    conn = lecture(db_test)
    t = declarations_touchees(conn, [_fait(montant=0, connu=avant_connu)], [_fait(montant=0, connu=apres_connu)], AUJ)
    conn.close()
    assert [(x['sens'], x['montant_connu']) for x in t] == [('inconnu', False)]

def test_m31_le_plancher_choisit_les_faits_qui_decident_de_l_exercice_clos(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    exercice(db_test, '2026-01-01', '2026-03-31', statut='clos')
    p2026 = ('2026-01-01', '2026-12-31')
    a = _fait(periode=p2026, montant=10000, origine=('flux', 'A'), date='2026-03-05', reprise='2026-07')
    b = _fait(periode=p2026, montant=20000, origine=('flux', 'B'), date='2026-08-05')
    conn = lecture(db_test)
    assert declarations_touchees(conn, [a, b], [], AUJ) == []

    b_clos = _fait(periode=p2026, montant=20000, origine=('flux', 'B'), date='2026-03-06')
    t = declarations_touchees(conn, [a, b_clos], [], AUJ)
    conn.close()
    assert [(x['etat'], x['delta_centimes']) for x in t] == [(ETAT_PRESUMEE, -20000)]

def test_m33_la_decision_cite_le_dernier_depot_d_une_periode_rectifiee(db_test):
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    depot(db_test, '2072', *P2025, '2026-05-20')
    depot(db_test, '2072', *P2025, '2026-07-01', rectificative=1)
    t = touches(db_test, {'F1': {'supprime': True}})[0]
    assert (t['id_depot'], t['date_depot'], t['date']) == (2, '2026-07-01', '2026-07-01')
    assert "déposée le 01/07/2026" in texte_suite(t, 'plus_exacte')

@pytest.mark.parametrize('fin, attendu', [
    ('2026-11-30', '2027-03-01'),
    ('2027-11-30', '2028-02-29'),
    ('2026-05-31', '2026-08-31'),
    ('2026-08-31', '2026-11-30'),
])
def test_m40_cloture_en_fin_de_mois_plus_trois_mois_ne_deborde_jamais(fin, attendu):
    """Documentation retirée de la version publique."""
    debut = f"{int(fin[:4]) - 1}-{fin[5:7]}-01"
    assert date_limite_depot('2065', debut, fin) == attendu

def test_m57_la_recette_d_un_versement_suit_le_bien_en_regime_mixte(db_test):
    """Documentation retirée de la version publique."""
    societe(db_test, regime_2026='mixte-BIC-2044', forme='Nom propre')
    bien(db_test, 'B-MEUBLE', regime_location='Meublé')
    bien(db_test, 'B-NU', regime_location='Vide')
    versement(db_test, 'V-MEUBLE', 'B-MEUBLE', '2026-01-01', '2026-03-31', 180000, date='2026-04-05')
    versement(db_test, 'V-NU', 'B-NU', '2026-01-01', '2026-03-31', 90000, date='2026-04-05')
    conn = lecture(db_test)
    meuble = faits_du_versement(conn, 'V-MEUBLE')[0]
    nu = faits_du_versement(conn, 'V-NU')[0]
    conn.close()
    assert meuble == []
    assert [(f['nature'], f['montant_centimes']) for f in nu] == [('2044', 90000)]

def test_m01_une_periode_d_un_seul_jour_est_acceptee_et_l_inverse_refusee(db_test):
    societe(db_test)
    conn = lecture(db_test)
    id_depot = dd.ajouter(conn, SOC, '2044', '2025-12-31', '2025-12-31', '2026-05-20', aujourdhui='2026-11-02')
    assert dd.depot(conn, id_depot)['periode_debut'] == '2025-12-31'
    with pytest.raises(dd.RefusDeclaration, match="finit avant de commencer"):
        dd.ajouter(conn, SOC, '2042', '2026-01-01', '2025-12-31', '2026-05-20', aujourdhui='2026-11-02')
    conn.close()

PREFIXE_JE_NE_SAIS_PAS = ". Le logiciel ne sait pas si la déclaration déposée le comptait : à vérifier par le cabinet."

@pytest.mark.parametrize('nature, delta, attendu', [
    ('2044', 65000, "2044 des revenus de 2025 déposée le 20/05/2026 : ce changement AJOUTE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle ne le comptait pas, une déclaration rectificative est due, au plus tard le 31/12/2028."),
    ('2031', 65000, "2031 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : ce changement AJOUTE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle ne le comptait pas, une déclaration rectificative est due, au plus tard le 31/12/2028."),
    ('2065', 65000, "2065 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : ce changement AJOUTE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle ne le comptait pas, une déclaration rectificative est due, au plus tard le 31/12/2028."),
    ('2044', -65000, "2044 des revenus de 2025 déposée le 20/05/2026 : ce changement RETIRE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle le comptait, vous pouvez réclamer, au plus tard le 31/12/2028."),
    ('2031', -65000, "2031 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : ce changement RETIRE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle le comptait, vous pouvez réclamer, au plus tard le 31/12/2028."),
    ('2065', -65000, "2065 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : ce changement RETIRE 650,00" + E
        + PREFIXE_JE_NE_SAIS_PAS + " Si elle le comptait, une réclamation est possible ; son délai dépend du dernier "
        "versement de l'IS : voir le cabinet."),
])
def test_t_je_ne_sais_pas_a_sens_connu(db_test, nature, delta, attendu):
    societe(db_test)
    t = _touche_synthetique(db_test, nature, P2025, delta)
    assert suite_pour(t, 'ne_sait_pas') == 'a_verifier_cabinet'
    texte = texte_suite(t, 'ne_sait_pas')
    assert texte == attendu

    assert '1727' not in texte and '1758' not in texte and 'associé' not in texte and '2042-C-PRO' not in texte

def test_t_je_ne_sais_pas_d_une_presumee_garde_le_segment_de_depot_non_saisi(db_test):
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    t = touches(db_test, {'F1': {'supprime': True}})[0]
    assert t['etat'] == ETAT_PRESUMEE
    assert texte_suite(t, 'ne_sait_pas') == (
        "2072 des revenus de 2025 dépôt non saisi, date limite légale passée le 05/05/2026 (la prorogation de l'année "
        "n'est pas connue du logiciel) : ce changement RETIRE 600,00" + E + PREFIXE_JE_NE_SAIS_PAS
        + " Si elle le comptait, vous pouvez réclamer, au plus tard le 31/12/2028.")

@pytest.mark.parametrize('nature, attendu', [
    ('2072', "2072 des revenus de 2025 déposée le 20/05/2026 : le montant de ce changement n'est pas connu. À vérifier par le "
             "cabinet, de préférence avant le 31/12/2028 (délai de réclamation, le plus court)."),
    ('2031', "2031 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : le montant de ce changement n'est pas connu. À "
             "vérifier par le cabinet, de préférence avant le 31/12/2028 (délai de réclamation, le plus court)."),
    ('2065', "2065 de l'exercice clos le 31/12/2025 déposée le 20/05/2026 : le montant de ce changement n'est pas connu. À "
             "vérifier par le cabinet (délai de réclamation : voir le cabinet)."),
])
def test_t_sens_inconnu_texte_et_libelle_du_choix(db_test, nature, attendu):
    semis_simple(db_test)
    depot(db_test, nature, *P2025, '2026-05-20')
    conn = lecture(db_test)
    (t,) = declarations_touchees(conn, [], [_fait(nature=nature, montant=0, connu=False)], AUJ)
    conn.close()
    assert t['sens'] == 'inconnu'
    q = question_de(t)
    assert q['question'] == "Le montant de ce changement n'est pas connu : la déclaration est à vérifier par le cabinet."
    assert q['choix'] == [('ne_sait_pas', "Compris : à vérifier par le cabinet")]
    assert suite_pour(t, 'ne_sait_pas') == 'a_verifier_cabinet'
    assert texte_suite(t, 'ne_sait_pas') == attendu

@pytest.mark.parametrize('nature', ['2072', '2044', '2042', '2042-C-PRO', '2065', '2031'])
@pytest.mark.parametrize('etat', ['deposee', 'presumee'])
def test_t_chaque_touche_porte_fin_reprise_et_fin_reclamation(db_test, nature, etat):
    """Documentation retirée de la version publique."""
    societe(db_test)
    if etat == 'deposee':
        depot(db_test, nature, *P2025, '2026-05-20')
    conn = lecture(db_test)
    (t,) = declarations_touchees(conn, [_fait(nature=nature, montant=100)], [], AUJ)
    conn.close()
    assert t['etat'] == etat
    assert t['fin_reprise'] == '2028-12-31'
    assert t['fin_reclamation'] == (None if nature == '2065' else '2028-12-31')
