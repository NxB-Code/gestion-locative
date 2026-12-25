"""Documentation retirée de la version publique."""
import html
import json
import re

import pytest
from werkzeug.datastructures import MultiDict

from db import garde_exercice_clos as garde
from db import journal_clotures as jc
from db.garde_gestes import CleDeReponseEnDouble
from db.loyers import MSG_FLUX_RAPPROCHE
from tests.ec1a_outils import SOC, flux, detail, formulaires_rendus, paye, semis_simple, sql

URL_DEPOTS = '/comptabilite/declarations'
CLE_2025 = '2072__2025-01-01__2025-12-31'
CLE_2024 = '2072__2024-01-01__2024-12-31'
JETON_PERIME = '2072|2025-01-01|2025-12-31|-1|deposee'
NBSP = ' '
SIX_CENTS = f'600,00{NBSP}€'
TROIS_CENTS = f'300,00{NBSP}€'
DEUX_CENT_TRENTE_77 = f'230,77{NBSP}€'
JOURS = ('2026-12-15', '2027-01-12')
GESTES = ('corriger', 'supprimer', 'dater', 'recaler')
TITRES = {'corriger': 'corriger ce paiement', 'supprimer': 'supprimer ce paiement', 'dater': 'dater ce paiement',
          'recaler': "recaler l'encaissé sur les paiements"}
TEXTE_RETRAIT_2025 = ("2072 des revenus de 2025 déposée le 20/05/2026 : ce changement RETIRE " + SIX_CENTS +
                      ". Vous POUVEZ réclamer, au plus tard le 31/12/2028.")

@pytest.fixture(params=JOURS)
def jour(request):
    return request.param

@pytest.fixture
def declare(app_test, db_test, monkeypatch, jour):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: jour)
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: jour)
    semis_simple(db_test)
    r = app_test.post(f"{URL_DEPOTS}/{SOC}/ajouter", data={'periode': '2072|2025-01-01|2025-12-31', 'date_depot': '2026-05-20'})
    assert r.status_code == 302
    return db_test

def _payer(db, ident='F25', mois='2025-12', date_paiement='2025-12-28'):
    paye(db, ident, 'LOC-EC', mois, date_paiement)

def _encaisse_sans_date(db):
    """Documentation retirée de la version publique."""
    flux(db, 'F25', 'LOC-EC', '2025-12', encaisse=65000, date_encaissement='')

def _encaisse_sous_les_paiements(db):
    """Documentation retirée de la version publique."""
    flux(db, 'F25', 'LOC-EC', '2025-12', encaisse=40000, date_encaissement='')
    detail(db, 'F25', '2025-12-28', 65000)

SEMIS = {'corriger': _payer, 'supprimer': _payer, 'dater': _encaisse_sans_date, 'recaler': _encaisse_sous_les_paiements}

DONNEES = {'corriger': {'montant': '650.00', 'date_paiement': '2026-01-05'}, 'supprimer': {},
           'dater': {'montant': '650.00', 'date_paiement': '2026-01-05'}, 'recaler': {}}

def _url(db, geste, ident='F25'):
    if geste in ('corriger', 'supprimer'):
        id_detail = sql(db, "SELECT id FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id", (ident,))[0][0]
        return f"/flux/{ident}/paiement/{id_detail}/{geste}"
    return f"/flux/{ident}/paiement/{geste}"

def _poster(client, db, geste, donnees=None, ident='F25', suffixe='', **options):
    return client.post(_url(db, geste, ident) + suffixe, data=DONNEES[geste] if donnees is None else donnees, **options)

def _etat(db):
    """Documentation retirée de la version publique."""
    return [sql(db, f"SELECT * FROM {t} ORDER BY 1") for t in
            ('flux_financiers', 'flux_paiements_details', 'releve_bancaire', 'journal_audit')]

def _page(reponse):
    return html.unescape(reponse.get_data(as_text=True))

def _flashes(client):
    with client.session_transaction() as s:
        return [(c, str(m)) for c, m in s.get('_flashes', [])]

def _reponses_journal(db):
    return [json.loads(l[0]) for l in sql(db, "SELECT detail_apres FROM journal_audit WHERE type_action = 'declaration_reponse' "
                                              "ORDER BY id_action")]

def _reposter(client, reponse, par_cle, jetons=None):
    """Documentation retirée de la version publique."""
    formes = [(a, c) for a, c in formulaires_rendus(reponse.get_data(as_text=True)) if any(n.startswith('jeton__') for n, _ in c)]
    assert len(formes) == 1, formes
    action, champs = formes[0]
    champs = [(n, v) for n, v in champs if not n.startswith('reponse__')]
    if jetons:
        champs = [(n, jetons.get(n[len('jeton__'):], v)) if n.startswith('jeton__') else (n, v) for n, v in champs]
    champs += [('reponse__' + cle, code) for cle, code in par_cle.items()]
    return client.post(action, data=MultiDict(champs))

def test_supprimer_loyer_d_octobre_2026_exercice_ouvert_aucune_question(app_test, declare):
    _payer(declare, 'F26', '2026-10', '2026-10-05')
    r = _poster(app_test, declare, 'supprimer', ident='F26')
    assert r.status_code == 302
    assert sql(declare, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = 'F26'") == [(0,)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'paiement_detail_supprime'") == [(1,)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

def test_corriger_loyer_d_octobre_2026_exercice_ouvert_aucune_question(app_test, declare):
    _payer(declare, 'F26', '2026-10', '2026-10-05')
    r = _poster(app_test, declare, 'corriger', {'montant': '325.00', 'date_paiement': '2026-10-06'}, ident='F26')
    assert r.status_code == 302
    assert sql(declare, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction = 'F26'") == [(32500, '2026-10-06')]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

def test_dater_loyer_d_octobre_2026_exercice_ouvert_aucune_question(app_test, declare):
    flux(declare, 'F26', 'LOC-EC', '2026-10', encaisse=65000, date_encaissement='')
    r = _poster(app_test, declare, 'dater', {'montant': '650.00', 'date_paiement': '2026-10-06'}, ident='F26')
    assert r.status_code == 302
    assert sql(declare, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction = 'F26'") == [(65000, '2026-10-06')]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

def test_recaler_loyer_d_octobre_2026_exercice_ouvert_aucune_question(app_test, declare):
    flux(declare, 'F26', 'LOC-EC', '2026-10', encaisse=40000, date_encaissement='')
    detail(declare, 'F26', '2026-10-05', 65000)
    r = _poster(app_test, declare, 'recaler', {}, ident='F26')
    assert r.status_code == 302
    assert sql(declare, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = 'F26'") == [(65000,)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

ATTENDU_PHRASE = {'corriger': f"Cette modification retire {SIX_CENTS} des loyers encaissés en 2025.",
                  'supprimer': f"Cette modification retire {SIX_CENTS} des loyers encaissés en 2025.",
                  'dater': f"Cette modification retire {SIX_CENTS} des loyers encaissés en 2025.",
                  'recaler': f"Cette modification ajoute {DEUX_CENT_TRENTE_77} aux loyers encaissés en 2025."}

@pytest.mark.parametrize('geste', GESTES)
def test_geste_sur_declaration_deposee_sans_reponse_rend_la_question_et_n_ecrit_rien(app_test, declare, geste):
    """Documentation retirée de la version publique."""
    SEMIS[geste](declare)
    avant = _etat(declare)
    r = _poster(app_test, declare, geste)
    assert r.status_code == 200
    page = _page(r)
    assert 'Exercice déjà déclaré' in page
    assert page.count('data-testid="depense-question"') == 1
    assert re.findall(r'data-declaration="([^"]*)"', page) == [CLE_2025]
    assert f"Vous allez {TITRES[geste]} : une question se pose d'abord sur la déclaration déjà faite." in page
    assert '2072 des revenus de 2025' in page and 'déposée le 20/05/2026' in page
    assert ATTENDU_PHRASE[geste] in page
    assert page.count('name="reponse__') == 3 and f'name="jeton__{CLE_2025}"' in page and ' checked' not in page.split('depense-question"')[1]
    assert _etat(declare) == avant

def test_recaler_question_de_l_ajout_trois_choix_du_sens_tresor(app_test, declare):
    """Documentation retirée de la version publique."""
    _encaisse_sous_les_paiements(declare)
    page = _page(_poster(app_test, declare, 'recaler'))
    assert "La déclaration comptait-elle déjà ce montant ?" in page
    assert "Non : elle l'avait oublié" in page and "Oui : je mets le logiciel à jour" in page and "Je ne sais pas" in page

def test_supprimer_question_du_retrait_trois_choix_aucun_coche(app_test, declare):
    _payer(declare)
    page = _page(_poster(app_test, declare, 'supprimer'))
    assert "La déclaration comptait-elle ce montant que vous retirez ?" in page
    assert "Oui : elle était trop haute" in page and "Non : je mets le logiciel à jour" in page and "Je ne sais pas" in page
    assert 'checked' not in page.split('depense-question"')[1]

def test_supprimer_reponse_oui_trop_haute_supprime_le_paiement_ecrit_une_ligne_de_reponse_et_avertit(app_test, declare):
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')
    assert question.status_code == 200
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert r.status_code == 302
    assert sql(declare, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = 'F25'") == [(0,)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'paiement_detail_supprime'") == [(1,)]
    assert _reponses_journal(declare) == [{'nature': '2072', 'periode_debut': '2025-01-01', 'periode_fin': '2025-12-31',
                                           'delta_centimes': -60000, 'sens': 'contribuable', 'etat': 'deposee',
                                           'reponse': 'plus_exacte', 'suite': 'reclamation_possible'}]
    assert ('warning', TEXTE_RETRAIT_2025) in _flashes(app_test)

def test_supprimer_si_la_trace_de_la_reponse_echoue_le_paiement_n_est_pas_supprime(app_test, declare, monkeypatch):
    """Documentation retirée de la version publique."""
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')

    def panne(*a, **k):
        raise RuntimeError('panne de la trace')

    monkeypatch.setattr('db.declarations_deposees.journaliser_reponse', panne)
    avant = _etat(declare)
    with pytest.raises(RuntimeError, match='panne de la trace'):
        _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert _etat(declare) == avant

def test_supprimer_reponse_non_je_mets_le_logiciel_a_jour_suite_rattrapage(app_test, declare):
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')
    r = _reposter(app_test, question, {CLE_2025: 'deja_compte'})
    assert r.status_code == 302
    assert sql(declare, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = 'F25'") == [(0,)]
    ligne, = _reponses_journal(declare)
    assert (ligne['reponse'], ligne['suite']) == ('deja_compte', 'rattrapage')
    assert ('warning', garde.TEXTE_RATTRAPAGE_RETRAIT) in _flashes(app_test)

def test_supprimer_reponse_je_ne_sais_pas_suite_a_verifier_par_le_cabinet(app_test, declare):
    _payer(declare)
    r = _reposter(app_test, _poster(app_test, declare, 'supprimer'), {CLE_2025: 'ne_sait_pas'})
    assert r.status_code == 302
    ligne, = _reponses_journal(declare)
    assert (ligne['reponse'], ligne['suite']) == ('ne_sait_pas', 'a_verifier_cabinet')

def test_supprimer_formulaire_reposte_sans_reponse_rend_encore_la_question_rien_n_est_ecrit(app_test, declare):
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')
    avant = _etat(declare)
    r = _reposter(app_test, question, {})
    assert r.status_code == 200 and 'Exercice déjà déclaré' in _page(r)
    assert _etat(declare) == avant

def test_supprimer_reponse_inconnue_rend_encore_la_question_rien_n_est_ecrit(app_test, declare):
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')
    avant = _etat(declare)
    r = _reposter(app_test, question, {CLE_2025: 'nimporte_quoi'})
    assert r.status_code == 200 and 'Exercice déjà déclaré' in _page(r)
    assert _etat(declare) == avant

def test_supprimer_jeton_perime_avec_reponse_valable_rend_encore_la_question_rien_n_est_ecrit(app_test, declare):
    _payer(declare)
    question = _poster(app_test, declare, 'supprimer')
    avant = _etat(declare)
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'}, jetons={CLE_2025: JETON_PERIME})
    assert r.status_code == 200 and 'Exercice déjà déclaré' in _page(r)
    assert _etat(declare) == avant

def test_corriger_montant_650_vers_325_meme_date_question_du_retrait_de_300_euros(app_test, declare):
    _payer(declare)
    avant = _etat(declare)
    r = _poster(app_test, declare, 'corriger', {'montant': '325.00', 'date_paiement': '2025-12-28'})
    assert r.status_code == 200
    assert f"Cette modification retire {TROIS_CENTS} des loyers encaissés en 2025." in _page(r)
    assert _etat(declare) == avant
    ecrit = _reposter(app_test, r, {CLE_2025: 'plus_exacte'})
    assert ecrit.status_code == 302
    assert sql(declare, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction = 'F25'") == [(32500, '2025-12-28')]
    assert _reponses_journal(declare)[0]['delta_centimes'] == -30000

def test_corriger_date_du_28_12_2025_au_05_01_2026_une_seule_carte_celle_de_2025(app_test, declare):
    """Documentation retirée de la version publique."""
    _payer(declare)
    r = _poster(app_test, declare, 'corriger')
    page = _page(r)
    assert r.status_code == 200 and page.count('data-testid="depense-question"') == 1
    assert '2072 des revenus de 2025' in page and 'des revenus de 2026' not in page
    ecrit = _reposter(app_test, r, {CLE_2025: 'plus_exacte'})
    assert ecrit.status_code == 302
    assert sql(declare, "SELECT date_paiement FROM flux_paiements_details WHERE id_transaction = 'F25'") == [('2026-01-05',)]
    assert len(_reponses_journal(declare)) == 1

def test_corriger_date_de_2025_vers_2024_deux_declarations_deux_cartes_une_seule_reponse_n_ecrit_rien(app_test, declare):
    """Documentation retirée de la version publique."""
    r = app_test.post(f"{URL_DEPOTS}/{SOC}/ajouter", data={'periode': '2072|2024-01-01|2024-12-31', 'date_depot': '2025-05-20'})
    assert r.status_code == 302
    _payer(declare)
    donnees = {'montant': '650.00', 'date_paiement': '2024-12-28'}
    question = _poster(app_test, declare, 'corriger', donnees)
    page = _page(question)
    assert question.status_code == 200 and page.count('data-testid="depense-question"') == 2
    assert '2072 des revenus de 2024' in page and '2072 des revenus de 2025' in page
    assert f"Cette modification ajoute {SIX_CENTS} aux loyers encaissés en 2024." in page
    assert f"Cette modification retire {SIX_CENTS} des loyers encaissés en 2025." in page
    avant = _etat(declare)
    une = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert une.status_code == 200 and 'Exercice déjà déclaré' in _page(une)
    assert _etat(declare) == avant
    deux = _reposter(app_test, question, {CLE_2025: 'plus_exacte', CLE_2024: 'plus_exacte'})
    assert deux.status_code == 302
    assert sql(declare, "SELECT date_paiement FROM flux_paiements_details WHERE id_transaction = 'F25'") == [('2024-12-28',)]
    assert sorted((l['periode_debut'], l['delta_centimes']) for l in _reponses_journal(declare)) == [
        ('2024-01-01', 60000), ('2025-01-01', -60000)]

def test_corriger_date_dans_la_meme_annee_28_12_vers_15_12_2025_aucune_question(app_test, declare):
    """Documentation retirée de la version publique."""
    _payer(declare)
    r = _poster(app_test, declare, 'corriger', {'montant': '650.00', 'date_paiement': '2025-12-15'})
    assert r.status_code == 302
    assert sql(declare, "SELECT date_paiement FROM flux_paiements_details WHERE id_transaction = 'F25'") == [('2025-12-15',)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

def test_dater_encaisse_sans_date_au_05_01_2026_question_du_retrait_sur_2025(app_test, declare):
    _encaisse_sans_date(declare)
    avant = _etat(declare)
    question = _poster(app_test, declare, 'dater')
    assert question.status_code == 200
    assert f"Cette modification retire {SIX_CENTS} des loyers encaissés en 2025." in _page(question)
    assert _etat(declare) == avant
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert r.status_code == 302
    assert sql(declare, "SELECT montant_paye, date_paiement FROM flux_paiements_details WHERE id_transaction = 'F25'") == [(65000, '2026-01-05')]
    assert sql(declare, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = 'F25'") == [(65000,)]
    assert _reponses_journal(declare)[0]['delta_centimes'] == -60000

def test_recaler_encaisse_400_sur_paiements_650_question_de_l_ajout_de_230_77_euros(app_test, declare):
    """Documentation retirée de la version publique."""
    _encaisse_sous_les_paiements(declare)
    avant = _etat(declare)
    question = _poster(app_test, declare, 'recaler')
    assert question.status_code == 200
    assert f"Cette modification ajoute {DEUX_CENT_TRENTE_77} aux loyers encaissés en 2025." in _page(question)
    assert _etat(declare) == avant
    r = _reposter(app_test, question, {CLE_2025: 'plus_exacte'})
    assert r.status_code == 302
    assert sql(declare, "SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = 'F25'") == [(65000,)]
    ligne, = _reponses_journal(declare)
    assert (ligne['delta_centimes'], ligne['sens'], ligne['suite']) == (23077, 'tresor', 'rectificative_due')

@pytest.mark.parametrize('geste', GESTES)
def test_loyer_rapproche_le_refus_existant_s_affiche_sans_question_ni_ecriture(app_test, declare, geste):
    SEMIS[geste](declare)

    sql(declare, "UPDATE flux_financiers SET rapproche = 1 WHERE id_transaction = 'F25'")
    avant = _etat(declare)
    r = _poster(app_test, declare, geste)
    assert r.status_code == 302
    assert ('danger', MSG_FLUX_RAPPROCHE) in _flashes(app_test)
    assert _etat(declare) == avant

def test_supprimer_avec_la_connexion_de_l_appelant_ne_pose_aucune_garde(declare):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.loyers import supprimer_paiement_detail
    _payer(declare)
    id_detail = sql(declare, "SELECT id FROM flux_paiements_details WHERE id_transaction = 'F25'")[0][0]
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        resultat = supprimer_paiement_detail('F25', id_detail, _connexion=conn)
    assert resultat.textes_declarations == []
    assert sql(declare, "SELECT COUNT(*) FROM flux_paiements_details WHERE id_transaction = 'F25'") == [(0,)]
    assert sql(declare, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_reponse'") == [(0,)]

@pytest.mark.parametrize('geste', GESTES)
def test_cle_en_double_sort_de_la_route_et_rien_n_est_ecrit(app_test, declare, monkeypatch, geste):
    """Documentation retirée de la version publique."""
    SEMIS[geste](declare)
    reel = garde.declarations_touchees
    monkeypatch.setattr(garde, 'declarations_touchees', lambda *a, **k: list(reel(*a, **k)) * 2)
    avant = _etat(declare)
    with pytest.raises(CleDeReponseEnDouble):
        _poster(app_test, declare, geste)
    assert _etat(declare) == avant

def test_chemin_3_carte_interne_par_la_vraie_route_de_suppression_200_et_presentation_carte(app_test, declare):
    """Documentation retirée de la version publique."""
    _payer(declare)
    carte = _poster(app_test, declare, 'supprimer', suffixe='?carte_interne=1')
    classique = _poster(app_test, declare, 'supprimer')
    page_c, page_1 = carte.get_data(as_text=True), classique.get_data(as_text=True)
    assert carte.status_code == 200 and classique.status_code == 200
    assert 'data-testid="depense-question"' in page_c and 'data-carte-formulaire' not in page_c
    assert carte.headers.get('X-Frame-Options') == 'SAMEORIGIN' and 'X-Frame-Options' not in classique.headers
    assert '<body class="layout-carte-interne"' in page_c and '<body class="layout-carte-interne"' not in page_1
    assert 'js/carte_interne.js' in page_c and 'js/carte_interne.js' not in page_1
    actions = re.findall(r'action="(/flux/F25/paiement/[^"]*)"', page_c)
    assert len(actions) == 1 and '/supprimer?carte_interne=1' in actions[0]

def test_chemin_2_navigation_unifiee_par_la_vraie_route_de_suppression_json_confirmation(app_test, declare):
    _payer(declare)
    avant = _etat(declare)
    r = _poster(app_test, declare, 'supprimer', {'nav_formulaire': 'F-SL2A'}, headers={'X-Navigation-Unifiee': '1'})
    corps = json.loads(r.get_data(as_text=True))
    assert corps['etat'] == 'confirmation' and corps['formulaire'] == 'F-SL2A'
    assert 'data-nav-formulaire="F-SL2A"' in corps['formulaire_html'] and 'depense-question' in corps['formulaire_html']
    assert _etat(declare) == avant
