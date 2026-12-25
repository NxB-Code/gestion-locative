"""Documentation retirée de la version publique."""
import dataclasses
import html
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from db import releves_liasse as R
from db.fiscal.liasse.correspondance import ErreurCorrespondance
from routes import controle_liasse as route
from tests.ir4_outils import sql
from tests.test_dec5_2072_base import DEBUT, FIN, _empreinte, _ouvrir, deux_biens, louee  # noqa: F401

APP = Path(__file__).resolve().parent.parent
FORMULAIRE = re.compile(r'<form method="post" action="([^"]*)" data-testid="controle-liasse-(?:creer|saisie-formulaire)">')
PERIODE_HORS_REGISTRE = ('2025-01-01', '2025-06-30')
MESSAGE_PLANCHER = "Le logiciel ne contient pas de données avant le"

def url(ident, debut=DEBUT, fin=FIN, nature='2072'):
    return f"/controle-liasse/{ident}/{nature}/{debut}/{fin}"

def url_saisie(ident, formulaire, portee=''):
    return f"{url(ident)}/saisie/{formulaire}" + (f"?portee={portee}" if portee else '')

@pytest.fixture
def ctx(louee, app_test, monkeypatch):
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-11-02')
    db, ident = louee
    app_test.get(url(ident))
    return SimpleNamespace(client=app_test, db=db, ident=ident)

@pytest.fixture
def csrf_actif(app_test):
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    try:
        yield app_test
    finally:
        app_test.application.config['WTF_CSRF_ENABLED'] = False

def lire(reponse, statut=200):
    assert reponse.status_code == statut, reponse.status_code
    return html.unescape(reponse.get_data(as_text=True))

def champs(texte):
    """Documentation retirée de la version publique."""
    return {m.group(1): m.group(2) for m in re.finditer(r'<input [^>]*?name="([^"]*)"[^>]*?value="([^"]*)"', texte)}

def action(texte):
    trouve = FORMULAIRE.search(texte)
    assert trouve, 'aucun formulaire dans la page'
    return html.unescape(trouve.group(1))

def nb_releves(db):
    c = _ouvrir(db)
    try:
        return c.execute("SELECT COUNT(*) FROM releves_liasse").fetchone()[0], c.execute("SELECT COUNT(*) FROM releves_liasse_cases").fetchone()[0]
    finally:
        c.close()

def commencer(ctx, presentation='cerfa'):
    reponse = ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': presentation})
    assert reponse.status_code == 302
    return reponse

def poster_grille(ctx, formulaire, portee_url='', modifs=None, retirer=(), **extra):
    """Documentation retirée de la version publique."""
    ouverte = lire(ctx.client.get(url_saisie(ctx.ident, formulaire, portee_url)))
    donnees = champs(ouverte)
    changes = {f"{route.PREFIXE_CHAMP}{code}|N": texte for code, texte in (modifs or {}).items()}
    changes.update(extra)
    for nom in (*changes, *retirer):
        assert nom in donnees, f"le champ {nom!r} n'existe pas dans le formulaire rendu"
    donnees.update(changes)
    for nom in retirer:
        del donnees[nom]
    return ctx.client.post(action(ouverte), data=donnees)

def en_vigueur(ctx):
    c = _ouvrir(ctx.db)
    try:
        return {x['code_recu']: x['valeur'] for x in R.cases_en_vigueur(c, R.releve_en_vigueur(c, ctx.ident, '2072', DEBUT, FIN)['id'])}
    finally:
        c.close()

def test_le_formulaire_commencer_la_saisie_rendu_est_poste_avec_le_csrf_actif(ctx, csrf_actif):
    p = lire(ctx.client.get(url(ctx.ident)))
    assert 'Commencer la saisie' in p
    donnees = champs(p)
    assert donnees.get('csrf_token')
    option = re.search(r'<select[^>]*name="presentation".*?<option value="([^"]+)"', p, re.S).group(1)
    sans = ctx.client.post(action(p), data={'presentation': option})
    assert sans.status_code == 400 and nb_releves(ctx.db) == (0, 0)
    reponse = ctx.client.post(action(p), data={'csrf_token': donnees['csrf_token'], 'presentation': option}, follow_redirects=True)
    suite = lire(reponse)
    assert "Relevé commencé : la déclaration du registre porte sur 2072, du 01/01/2025 au 31/12/2025." in suite
    assert 'la déclaration enregistrée' not in suite
    assert nb_releves(ctx.db)[0] == 1 and 'controle-liasse-lien-saisie' in suite and 'data-formulaire="2072-A1"' in suite
    c = _ouvrir(ctx.db)
    try:
        releve = R.releve_en_vigueur(c, ctx.ident, '2072', DEBUT, FIN)
    finally:
        c.close()
    assert releve['presentation'] == option and releve['variante'] == 'initiale'

def test_une_periode_absente_du_registre_est_refusee_sans_ecriture(ctx):
    avant = _empreinte(ctx.db)
    reponse = ctx.client.post(url(ctx.ident, *PERIODE_HORS_REGISTRE) + '/creer', data={'presentation': 'cerfa'})
    p = lire(reponse, 422)
    assert route.PHRASE_HORS_REGISTRE in p and 'controle-liasse-refus-creation' in p
    assert _empreinte(ctx.db) == avant and nb_releves(ctx.db) == (0, 0)

def test_une_adresse_forgee_est_refusee_et_le_corps_du_post_ne_remplace_ni_la_periode_ni_la_variante(ctx):
    forge = {'presentation': 'cerfa', 'variante': 'rectificative', 'periode_debut': '2025-01-01', 'periode_fin': '2025-06-30', 'debut': '2025-02-01',
             'fin': '2025-11-30'}
    refus = ctx.client.post(url(ctx.ident, *PERIODE_HORS_REGISTRE) + '/creer', data=forge)
    assert refus.status_code == 422 and nb_releves(ctx.db) == (0, 0)
    assert ctx.client.post(url(ctx.ident) + '/creer', data=forge).status_code == 302
    c = _ouvrir(ctx.db)
    try:
        lignes = c.execute("SELECT periode_debut, periode_fin, variante FROM releves_liasse").fetchall()
    finally:
        c.close()
    assert [tuple(ligne) for ligne in lignes] == [(DEBUT, FIN, 'initiale')]

def test_r5_un_depot_non_archive_dit_la_declaration_enregistree(ctx):
    c = _ouvrir(ctx.db)
    try:
        c.execute("INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot, archive) "
                  "VALUES (?, '2072', ?, ?, '2026-05-10', 0)", (ctx.ident, DEBUT, FIN))
        c.commit()
    finally:
        c.close()
    suite = lire(ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': 'cerfa'}, follow_redirects=True))
    assert "Relevé commencé : la déclaration enregistrée porte sur 2072, du 01/01/2025 au 31/12/2025." in suite
    assert 'la déclaration du registre' not in suite

def test_un_depot_non_archive_du_registre_suffit(ctx, monkeypatch):
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2025-02-01')
    c = _ouvrir(ctx.db)
    try:
        assert not route._periode_au_registre(c, ctx.ident, '2072', DEBUT, FIN)
        c.execute("INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot, archive) "
                  "VALUES (?, '2072', ?, ?, '2026-05-10', 0)", (ctx.ident, DEBUT, FIN))
        assert route._periode_au_registre(c, ctx.ident, '2072', DEBUT, FIN)
        c.execute("UPDATE declarations_deposees SET archive = 1")
        assert not route._periode_au_registre(c, ctx.ident, '2072', DEBUT, FIN)
    finally:
        c.close()

def test_c15b_le_plancher_refuse_la_creation_en_422_sans_ecriture(ctx):
    sql(ctx.db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2026', '')")
    avant = _empreinte(ctx.db)
    p = lire(ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': 'cerfa'}), 422)
    assert MESSAGE_PLANCHER in p and 'Commencer la saisie' not in p
    assert _empreinte(ctx.db) == avant and nb_releves(ctx.db) == (0, 0)

def test_un_refus_reaffiche_le_formulaire_rempli_pour_la_meme_societe_avec_son_statut(ctx, monkeypatch):
    def refuse(*a, **k):
        raise R.RefusReleve('note', "Note trop longue.", statut=422)
    monkeypatch.setattr(route, 'creer_releve', refuse)
    p = lire(ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': 'cabinet'}), 422)
    assert 'Note trop longue.' in p and '<option value="cabinet" selected>' in p and 'SOC-L' in p
    assert action(p) == url(ctx.ident) + '/creer' and nb_releves(ctx.db) == (0, 0)

def test_une_presentation_forgee_est_refusee_en_400_et_un_doublon_en_422(ctx):
    forge = lire(ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': 'edi'}), 400)
    assert 'Commencer la saisie' in forge and nb_releves(ctx.db) == (0, 0)
    commencer(ctx)
    double = lire(ctx.client.post(url(ctx.ident) + '/creer', data={'presentation': 'cerfa'}), 422)
    assert re.search(r"Un relevé est déjà saisi pour cette déclaration et cette période \(n° \d+\) : complétez-le, ou annulez-le\.", double)
    assert nb_releves(ctx.db)[0] == 1

def test_r4_hors_registre_la_page_n_offre_aucun_bouton_et_dit_pourquoi(ctx):
    p = lire(ctx.client.get(url(ctx.ident, *PERIODE_HORS_REGISTRE)))
    assert 'Commencer la saisie' not in p and 'controle-liasse-creer' not in p and route.PHRASE_HORS_REGISTRE in p
    assert p.count(route.PHRASE_HORS_REGISTRE) == 1
    assert 'Commencer la saisie' in lire(ctx.client.get(url(ctx.ident)))

def test_la_grille_a_une_ligne_par_code_et_demande_d_abord_l_immeuble(ctx):
    commencer(ctx)
    avant = _empreinte(ctx.db)
    choix = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1')))
    assert route.PHRASE_PORTEE_A_CHOISIR in choix and 'name="jeton"' not in choix and 'controle-liasse-saisie-ligne' not in choix
    assert url_saisie(ctx.ident, '2072-A1', 'BL').replace('?', '?') in choix.replace('&amp;', '&')
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    grille = R_grille(ctx)
    noms = [n for n in champs(p) if n.startswith(route.PREFIXE_CHAMP)]
    assert sorted(noms) == sorted(f"{route.PREFIXE_CHAMP}{code}|{col}" for code, col in grille) and len(noms) >= 20
    assert route.AIDE_SAISIE in p and route.AIDE_LIGNE_LIBRE in p and champs(p)['jeton'] == '0' and champs(p)['portee'] == 'BL'
    a2 = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A2')))
    assert 'A.U.' in a2 and 'A.D.' in a2
    assert lire(ctx.client.get(url_saisie(ctx.ident, '2072-SD')))
    assert _empreinte(ctx.db) == avant
    assert ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'ZZ')).status_code == 404
    assert ctx.client.get(url_saisie(ctx.ident, 'ZZ')).status_code == 404

def R_grille(ctx):
    from tests.test_dec5_2072_base import _grille
    return _grille(ctx.db, ctx.ident, '2072-A1')

def test_sans_releve_la_grille_renvoie_a_la_page_de_controle(ctx):
    reponse = ctx.client.get(url_saisie(ctx.ident, '2072-SD'))
    assert reponse.status_code == 302 and reponse.headers['Location'].endswith(url(ctx.ident))
    assert ctx.client.post(url_saisie(ctx.ident, '2072-SD'), data={'jeton': '0'}).status_code == 302

def test_c15a_commencer_puis_saisir_la_grille_rendue_donne_les_etats_attendus(ctx, csrf_actif):
    p = lire(ctx.client.get(url(ctx.ident)))
    ctx.client.post(action(p), data={'csrf_token': champs(p)['csrf_token'], 'presentation': 'cerfa'})
    ouverte = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    donnees = champs(ouverte)
    donnees.update({f"{route.PREFIXE_CHAMP}{c}|N": v for c, v in {'1': '9600', '5': '9600', '6': '412', '8': '318', '9': '1204',
                                                                '17': '1210'}.items()})
    reponse = ctx.client.post(action(ouverte), data=donnees, follow_redirects=True)
    suite = lire(reponse)
    assert "6 cases enregistrées, 0 corrigées, 0 retirées." in suite
    ligne = re.search(r'data-case="1" data-etat="([a-z_]+)"', suite)
    assert ligne and ligne.group(1) == 'concorde' and nb_releves(ctx.db)[1] == 6

def test_poster_la_grille_rendue_sans_rien_changer_n_ecrit_rien(ctx):
    commencer(ctx)
    assert poster_grille(ctx, '2072-A1', 'BL', {'1': '9600'}).status_code == 302
    avant = _empreinte(ctx.db)
    reponse = poster_grille(ctx, '2072-A1', 'BL')
    assert reponse.status_code == 302 and _empreinte(ctx.db) == avant
    assert "0 cases enregistrées, 0 corrigées, 0 retirées." in lire(ctx.client.get(url(ctx.ident)))

def test_un_champ_change_ecrit_une_ligne_un_champ_vide_ecrit_un_retrait(ctx):
    commencer(ctx)
    poster_grille(ctx, '2072-A1', 'BL', {'1': '9600', '5': '100'})
    assert nb_releves(ctx.db)[1] == 2
    reponse = poster_grille(ctx, '2072-A1', 'BL', {'1': '9700', '5': ''})
    assert reponse.status_code == 302 and nb_releves(ctx.db)[1] == 4
    assert "0 cases enregistrées, 1 corrigées, 1 retirées." in lire(ctx.client.get(url(ctx.ident)))
    c = _ouvrir(ctx.db)
    try:
        en_vigueur = {(x['code_recu']): x['valeur'] for x in R.cases_en_vigueur(c, R.releve_en_vigueur(c, ctx.ident, '2072', DEBUT, FIN)['id'])}
    finally:
        c.close()
    assert en_vigueur == {'1': 9700}
    rouvert = champs(lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL'))))
    assert rouvert[f"{route.PREFIXE_CHAMP}1|N"] == '9700' and rouvert[f"{route.PREFIXE_CHAMP}5|N"] == ''

def test_une_valeur_illisible_refuse_tout_et_reaffiche_tout_ce_qui_a_ete_tape(ctx):
    commencer(ctx)
    avant = _empreinte(ctx.db)
    reponse = poster_grille(ctx, '2072-A1', 'BL', {'1': '9600', '5': '12abc'}, nl_code='9 TER', nl_libelle="Dont travaux d'urgence",
                            nl_montant='300')
    p = lire(reponse, 422)
    assert 'Montant illisible' in p and _empreinte(ctx.db) == avant
    rendu = champs(p)
    assert rendu[f"{route.PREFIXE_CHAMP}1|N"] == '9600' and rendu[f"{route.PREFIXE_CHAMP}5|N"] == '12abc'
    assert (rendu['nl_code'], rendu['nl_libelle'], rendu['nl_montant']) == ('9 TER', "Dont travaux d'urgence", '300')
    assert rendu['portee'] == 'BL' and 'SOC-L' in p and action(p) == url_saisie(ctx.ident, '2072-A1')

def test_r6_un_post_enregistrer_sans_csrf_est_refuse_en_400_sans_ecriture(ctx, csrf_actif):
    p = lire(ctx.client.get(url(ctx.ident)))
    ctx.client.post(action(p), data={'csrf_token': champs(p)['csrf_token'], 'presentation': 'cerfa'})
    ouverte = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    donnees = champs(ouverte)
    donnees[f"{route.PREFIXE_CHAMP}1|N"] = '9600'
    avant = _empreinte(ctx.db)
    del donnees['csrf_token']
    assert ctx.client.post(action(ouverte), data=donnees).status_code == 400 and _empreinte(ctx.db) == avant
    donnees['csrf_token'] = champs(ouverte)['csrf_token']
    assert ctx.client.post(action(ouverte), data=donnees).status_code == 302 and en_vigueur(ctx) == {'1': 9600}

def test_page_perimee_le_second_onglet_est_refuse_sans_ecriture(ctx):
    commencer(ctx)
    onglet_1 = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    onglet_2 = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    premier = champs(onglet_1)
    premier[f"{route.PREFIXE_CHAMP}1|N"] = '9600'
    assert ctx.client.post(action(onglet_1), data=premier).status_code == 302
    avant = _empreinte(ctx.db)
    second = champs(onglet_2)
    second[f"{route.PREFIXE_CHAMP}6|N"] = '412'
    p = lire(ctx.client.post(action(onglet_2), data=second), 422)
    assert 'a changé' in p and _empreinte(ctx.db) == avant

def test_r1_la_page_perimee_est_reaffichee_avec_les_valeurs_en_base_et_la_reposter_n_efface_rien(ctx):
    commencer(ctx)
    onglet_1 = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    onglet_2 = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    premier = champs(onglet_1)
    premier[f"{route.PREFIXE_CHAMP}1|N"] = '9600'
    assert ctx.client.post(action(onglet_1), data=premier).status_code == 302
    avant = _empreinte(ctx.db)
    second = champs(onglet_2)
    second[f"{route.PREFIXE_CHAMP}6|N"] = '412'
    refus = lire(ctx.client.post(action(onglet_2), data=second), 422)
    rendu = champs(refus)
    assert _empreinte(ctx.db) == avant
    assert rendu[f"{route.PREFIXE_CHAMP}1|N"] == '9600' and rendu[f"{route.PREFIXE_CHAMP}6|N"] == ''
    assert rendu['jeton'] != second['jeton'] and rendu['jeton'] == champs(lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL'))))['jeton']
    assert 'Vous aviez tapé 412.' in refus and 'Vous aviez laissé cette case vide.' in refus
    assert refus.count('controle-liasse-saisie-mention') == 2
    reponse = ctx.client.post(action(refus), data=rendu)
    assert reponse.status_code == 302 and en_vigueur(ctx) == {'1': 9600}

def test_un_jeton_illisible_ou_absent_est_un_refus_pas_une_erreur(ctx, monkeypatch):
    monkeypatch.setitem(ctx.client.application.config, 'PROPAGATE_EXCEPTIONS', False)
    commencer(ctx)
    for jeton in ('abc', '', '-1'):
        p = lire(poster_grille(ctx, '2072-A1', 'BL', {'1': '9600'}, jeton=jeton), 422)
        assert 'a changé' in p
    p = lire(poster_grille(ctx, '2072-A1', 'BL', {'1': '9600'}, retirer=('jeton',)), 422)
    assert 'a changé' in p
    assert nb_releves(ctx.db)[1] == 0

def test_m4_une_ligne_libre_de_bout_en_bout_non_rapprochee_retrouvee_puis_retiree(ctx):
    commencer(ctx)
    reponse = poster_grille(ctx, '2072-A1', 'BL', {'1': '9600'}, nl_code='9 TER', nl_libelle="Dont travaux d'urgence", nl_montant='300')
    assert reponse.status_code == 302
    p = lire(ctx.client.get(url(ctx.ident)))
    ligne = re.search(r'<tr data-testid="controle-liasse-ligne" data-case="9 TER" data-etat="([a-z_]+)">(.*?)</tr>', p, re.S)
    assert ligne and ligne.group(1) == 'non_rapprochee' and "Dont travaux d'urgence" in ligne.group(2) and '300' in ligne.group(2)
    assert re.search(r'data-etat="non_rapprochee">[^<]*: 1</span>', p)
    rouvert = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    libre = re.search(r'data-testid="controle-liasse-ligne-libre" data-code="9 TER">(.*?)</tr>', rouvert, re.S)
    assert libre and "Dont travaux d'urgence" in libre.group(1) and champs(rouvert)[f"{route.PREFIXE_CHAMP}9 TER|N"] == '300'
    assert poster_grille(ctx, '2072-A1', 'BL', {'9 TER': ''}).status_code == 302
    apres = lire(ctx.client.get(url(ctx.ident)))
    assert 'data-case="9 TER"' not in apres
    assert f"{route.PREFIXE_CHAMP}9 TER|N" not in champs(lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL'))))

def test_r3_un_controle_qui_echoue_pendant_le_post_repond_422_avec_les_valeurs_tapees_et_n_ecrit_rien(ctx, monkeypatch):
    monkeypatch.setitem(ctx.client.application.config, 'PROPAGATE_EXCEPTIONS', False)
    commencer(ctx)
    ouverte = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    donnees = champs(ouverte)
    donnees[f"{route.PREFIXE_CHAMP}1|N"] = '9600'
    donnees['nl_code'], donnees['nl_libelle'], donnees['nl_montant'] = '9 TER', 'Travaux', '300'
    avant = _empreinte(ctx.db)

    def casse(*a, **k):
        raise ErreurCorrespondance("ligne 3 illisible")
    monkeypatch.setattr(route, 'charger_correspondance', casse)
    p = lire(ctx.client.post(action(ouverte), data=donnees), 422)
    assert route.PHRASE_CORRESPONDANCE in p and 'Ce que vous aviez tapé' in p and _empreinte(ctx.db) == avant
    tapes = p.split('controle-liasse-saisie-tapes')[1]
    assert '1 : 9600' in tapes and '9 TER Travaux : 300' in tapes

def test_r7_le_rappel_du_cabinet_est_dans_la_ligne_de_sa_case(ctx):
    commencer(ctx, 'cabinet')
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    ligne = lambda code: re.search(rf'<tr data-testid="controle-liasse-saisie-ligne" data-code="{code}">(.*?)</tr>', p, re.S).group(1)
    assert 'ligne 11 du cabinet = ligne 10 du formulaire officiel' in ligne('11')
    assert 'du cabinet = ligne' not in ligne('1') and 'du cabinet = ligne' not in ligne('2')

def test_r7_un_repere_du_logiciel_est_dit_sur_sa_ligne(ctx):
    commencer(ctx)
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-SD')))
    ligne = lambda code: re.search(rf'<tr data-testid="controle-liasse-saisie-ligne" data-code="{code}">(.*?)</tr>', p, re.S).group(1)
    assert f"{route.REPERE_DU_LOGICIEL} :" in ligne('R1') and 'Total des recettes' in ligne('R1')
    assert route.REPERE_DU_LOGICIEL not in lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))

def test_r7_un_calcul_refuse_est_dit_sur_la_grille_avec_son_issue(ctx, monkeypatch):
    commencer(ctx)
    vrai = route.cl.liasse_calculee
    issue = {'libelle': 'Aller ailleurs', 'endpoint': 'comptabilite.declarations_deposees_vue', 'params': {'id_societe': ctx.ident}}
    monkeypatch.setattr(route.cl, 'liasse_calculee', lambda *a, **k: dataclasses.replace(vrai(*a, **k), motif='Motif de test', issue=issue))
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A1', 'BL')))
    assert route.PHRASE_CALCUL_INCONNU in p and re.search(r'<a href="[^"]+">Aller ailleurs</a>', p)
    assert 'controle-liasse-saisie-ligne' in p

def test_r8_la_grille_d_une_autre_portee_est_vide_et_la_poster_n_ecrit_rien(ctx):
    commencer(ctx)
    assert poster_grille(ctx, '2072-A1', 'BL', {'1': '9600', '5': '100'}).status_code == 302
    portees = re.findall(r'portee=([^"&]+)', lire(ctx.client.get(url_saisie(ctx.ident, '2072-A2'))))
    assert portees
    premier = next(n for n in champs(lire(ctx.client.get(url_saisie(ctx.ident, '2072-A2', portees[1])))) if n.startswith(route.PREFIXE_CHAMP))
    assert poster_grille(ctx, '2072-A2', portees[1], {premier[len(route.PREFIXE_CHAMP):-2]: '77'}).status_code == 302
    avant = _empreinte(ctx.db)
    p = lire(ctx.client.get(url_saisie(ctx.ident, '2072-A2', portees[0])))
    valeurs = {n: v for n, v in champs(p).items() if n.startswith(route.PREFIXE_CHAMP)}
    assert valeurs and set(valeurs.values()) == {''} and 'controle-liasse-ligne-libre' not in p
    assert poster_grille(ctx, '2072-A2', portees[0]).status_code == 302 and _empreinte(ctx.db) == avant
    assert en_vigueur(ctx)['1'] == 9600 and en_vigueur(ctx)['5'] == 100 and len(en_vigueur(ctx)) == 3

def test_r9_le_bilan_distingue_les_corrigees_des_retirees(ctx):
    commencer(ctx)
    assert poster_grille(ctx, '2072-A1', 'BL', {'1': '9600', '5': '100', '6': '50'}).status_code == 302
    assert poster_grille(ctx, '2072-A1', 'BL', {'1': '9700', '5': '200', '6': ''}).status_code == 302
    assert "0 cases enregistrées, 2 corrigées, 1 retirées." in lire(ctx.client.get(url(ctx.ident)))

def test_une_portee_hors_liste_est_refusee_en_400_sans_ecriture(ctx):
    commencer(ctx)
    avant = _empreinte(ctx.db)
    p = lire(poster_grille(ctx, '2072-A1', 'BL', {'1': '9600'}, portee='ZZ'), 400)
    assert 'portée' in p.lower() and _empreinte(ctx.db) == avant
    sd = lire(poster_grille(ctx, '2072-SD', '', {'R1': '5'}, portee='BL'), 400)
    assert _empreinte(ctx.db) == avant and 'portée' in sd.lower()

def test_les_nouveaux_gabarits_sont_sans_conversion_dans_value_et_sans_jeton_interdit():
    jetons = tuple(a + b for a, b in (('liasse_', 'recue'), ('re', 'cue_ie'), ('re', 'cue_d_ie'), ('liasse_', 'ie')))
    for nom in ('controle_liasse_saisie.html', 'controle_liasse.html'):
        texte = (APP / 'templates' / nom).read_text(encoding='utf-8')
        for interdit in ('cents_to_euros', '/ 100', '| format', 'int(', 'role="alert"', 'liasse reçue', *jetons):
            assert interdit not in texte, (nom, interdit)
        assert not re.search(r'(?<![0-9])(19|20)[0-9]{2}(?![0-9])', texte.replace('2072', ''))
    source = (APP / 'routes' / 'controle_liasse.py').read_text(encoding='utf-8')
    for phrase in (route.PHRASE_HORS_REGISTRE, route.PHRASE_SANS_RELEVE, route.AIDE_SAISIE, route.AIDE_LIGNE_LIBRE):
        assert 'liasse reçue' not in phrase and 'annuler' not in phrase.lower()
    for phrase in (route.PHRASE_MOTIF_REQUIS, route.PHRASE_PAGE_PERIMEE, route.TITRE_ANNULER, route.CHAMP_MOTIF, route.AIDE_ANNULER,
                   route.BOUTON_ANNULER, route.MENTION_LIGNE_NEUVE):
        assert 'liasse reçue' not in phrase and 'liasse recue' not in phrase.lower()
    routes = re.findall(r"@bp\.route\('([^']*)', methods=\[([^\]]*)\]\)", source)
    assert [(r[0].split('<periode_fin>', 1)[-1].lstrip('/'), r[1]) for r in routes] == [
        ('', "'GET'"), ('creer', "'POST'"), ('saisie/<formulaire>', "'GET'"), ('saisie/<formulaire>', "'POST'"), ('annuler', "'POST'")]
    assert source.count('def annuler(') == 1
