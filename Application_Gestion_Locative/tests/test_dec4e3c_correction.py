"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
import types

import pytest
from bs4 import BeautifulSoup

import routes.fiscal as routes_fiscal
from db import balance_importee as bi
from db import core
from db.fiscal import d2065_balance as ab
from services import liasse_is_ecran as E
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

IDENT = 'SOC-IS'
ANNEE = 2026
BENEFICE = {'101300': -150000, '706100': -1000000, '512000': 1150000}
LIBELLE_VERROU = 'Lever le verrou de clôture (écran CPT-4b)'
LIBELLE_CLOTURE = "Voir la clôture de l'exercice (écran CPT-4b)"
MESSAGE_A_VERIFIER = "Résultat à vérifier : l'opération peut être enregistrée en tout ou partie."

def _saisie(soldes):
    montant = lambda c: f"{c // 100},{c % 100:02d}"
    return [(c, 'x', montant(v) if v > 0 else '', montant(-v) if v < 0 else '') for c, v in sorted(soldes.items()) if v]

def _importer(db, ident, id_exercice, soldes):
    conn = lecture(db)
    try:
        bi.importer_saisie(conn, ident, id_exercice, 'cloture', _saisie(soldes))
        conn.commit()
    finally:
        conn.close()

def semer(db, ident=IDENT, debut='2025-07-01', fin='2026-06-30'):
    sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2023', '')")
    semer_societe(db, ident, regime_2026='IS', regime='IS', forme='SCI', cloture='30/06')
    semer_exercice(db, debut, fin, statut='ouvert', id_societe=ident)
    ex = f'EX-{ident}-{debut}'
    _importer(db, ident, ex, BENEFICE)
    an = int(debut[:4])
    semer_exercice(db, f'{an - 1}{debut[4:]}', f'{debut[:4]}-06-30', statut='ouvert', id_societe=ident)
    _importer(db, ident, f'EX-{ident}-{an - 1}{debut[4:]}', {'101300': -150000, '512000': 150000})
    return ex

@pytest.fixture
def monde(db_test, app_test):
    ex = semer(db_test)
    app_test.get('/fiscal/hub')
    return ex

def contenu_base(db):
    conn = sqlite3.connect(db)
    try:
        return list(conn.iterdump())
    finally:
        conn.close()

def complements_en_base(db):
    lignes = sql(db, "SELECT valeur FROM parametres WHERE cle LIKE 'liasse_is_complements:%'")
    return json.loads(lignes[0][0]) if lignes else None

def nb_audit(db):
    return sql(db, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'complements_liasse_is_enregistres'")[0][0]

def flashes(client):
    with client.session_transaction() as session:
        return [message for _categorie, message in session.get('_flashes', [])]

def lire_formulaire(html):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(html, 'html.parser')
    trouves = soupe.find_all('form', attrs={'data-testid': 'liasse-is-complements'})
    assert len(trouves) == 1, f"{len(trouves)} formulaire(s) de compléments"
    formulaire = trouves[0]
    champs = []
    for champ in formulaire.find_all(['input', 'select', 'textarea']):
        nom_champ = champ.get('name')
        if not nom_champ or champ.has_attr('disabled') or champ.get('type') in ('submit', 'button'):
            continue
        champs.append((nom_champ, champ.get_text() if champ.name == 'textarea' else champ.get('value', '')))
    return (formulaire.get('method') or 'get').lower(), formulaire.get('action', ''), champs

def page(app, formulaire='2058-B', ident=IDENT, annee=ANNEE, **extra):
    r = app.get(f'/fiscal/2065/{ident}', query_string={'annee': annee, 'formulaire': formulaire, **extra})
    assert r.status_code == 200, r.status_code
    return r.get_data(as_text=True)

def poster(app, html, modifs, **requete):
    """Documentation retirée de la version publique."""
    methode, action, champs = lire_formulaire(html)
    assert methode == 'post'
    envoi = dict(champs)
    for nom_champ in modifs:
        assert nom_champ in envoi, nom_champ
    envoi.update(modifs)
    return app.post(action, data=envoi, **requete)

def nom(form, case):
    return f'c__{form}__{case}'

def champ_rendu(html, form, case):
    return BeautifulSoup(html, 'html.parser').find('input', attrs={'name': nom(form, case)})

def refus(html):
    return BeautifulSoup(html, 'html.parser').find(attrs={'data-testid': 'liasse-is-complements-refus'})

def texte(bloc):
    return ' '.join(bloc.get_text(' ', strip=True).split())

def _poser_etat(db, ex, geste):
    sql(db, "INSERT INTO cpt_clotures (id_exercice, date_cloture, total_debit, total_credit, nb_ecritures) VALUES (?, '2026-06-30', 0, 0, 0)", (ex,))
    sql(db, "UPDATE exercices_comptables SET statut = 'clos' WHERE id_exercice = ?", (ex,))
    if geste is None:
        return
    for (nom_declencheur,) in sql(db, "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'cpt_journal_clotures'"):
        sql(db, f'DROP TRIGGER "{nom_declencheur}"')
    empreinte = 'e' * 64
    ecrire = lambda g, h, arrete, sauvegarde: sql(
        db, "INSERT INTO cpt_journal_clotures (id_societe, id_exercice, geste, horodatage, initiales, profil, accuse_ecritures_cloture, "
            "accuse_exercice_vide, date_arrete, date_cloture, total_debit, total_credit, nb_ecritures, empreinte_registre, sauvegarde_nom, "
            "sauvegarde_dossier, sauvegarde_sha256, sauvegarde_octets, sauvegarde_controle) VALUES (?, ?, ?, ?, 'P.A.', 'societe_is', 1, 1, ?, "
            "'2026-06-30', 0, 0, 0, ?, ?, ?, ?, ?, ?)",
        (IDENT, ex, g, h, arrete, empreinte) + sauvegarde)
    ecrire('verrouillage', '2026-11-12T10:00:00', None, ('gestion_backup_cloture_x.db', 'D', 'a' * 64, 1, 'ok'))
    if geste == 'arrete':
        ecrire('arrete', '2026-11-12T11:00:00', '2026-09-30', (None, None, None, None, None))

ETATS = [pytest.param(None, LIBELLE_CLOTURE, id='herite'), pytest.param('verrouillage', LIBELLE_VERROU, id='verrouille'),
         pytest.param('arrete', LIBELLE_CLOTURE, id='arrete')]

def lien_du_get(html):
    return BeautifulSoup(html, 'html.parser').find('a', attrs={'data-testid': 'liasse-is-complements-verrou-lien'})

def post_force(app, ex, formulaire='2058-B', **champs):
    return app.post(f'/fiscal/2065/{IDENT}/complements', data={'annee': str(ANNEE), 'formulaire': formulaire, 'id_exercice': ex, **champs})

def test_ca45_un_refus_reaffiche_la_saisie_postee_et_non_les_valeurs_en_base(monde, app_test, db_test):
    assert poster(app_test, page(app_test, 'tout'), {nom('2058-B', 'K4'): '186 420'}).status_code == 302
    assert complements_en_base(db_test) == {'2058-B': {'K4': 18642000}}
    html = page(app_test, 'tout')
    assert champ_rendu(html, '2058-B', 'K4')['value'] == '186 420,00'
    avant, audit = contenu_base(db_test), nb_audit(db_test)
    r = poster(app_test, html, {nom('2058-B', 'K4'): '5', nom('2058-A', 'WD'): 'abc'})
    assert r.status_code == 422 and contenu_base(db_test) == avant and nb_audit(db_test) == audit
    suite = r.get_data(as_text=True)
    assert texte(refus(suite)) == 'Montant illisible pour 2058-A WD.'
    assert champ_rendu(suite, '2058-B', 'K4')['value'] == '5'
    assert champ_rendu(suite, '2058-A', 'WD')['value'] == 'abc'

def test_ca45_un_champ_vide_poste_puis_refuse_est_reaffiche_vide_et_non_rempli_depuis_la_base(monde, app_test, db_test):
    poster(app_test, page(app_test, 'tout'), {nom('2058-B', 'K4'): '186 420'})
    avant = contenu_base(db_test)
    r = poster(app_test, page(app_test, 'tout'), {nom('2058-B', 'K4'): '', nom('2058-A', 'WD'): 'abc'})
    assert r.status_code == 422 and contenu_base(db_test) == avant
    assert champ_rendu(r.get_data(as_text=True), '2058-B', 'K4')['value'] == ''

@pytest.mark.parametrize('geste,libelle', ETATS)
def test_le_get_d_un_exercice_clos_rend_le_libelle_et_l_adresse_de_l_issue_que_le_coeur_donne(monde, app_test, db_test, geste, libelle):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    _poser_etat(db_test, monde, geste)
    adresse = f'/comptabilite/socle/{IDENT}/exercice/{monde}/cloture'
    lien = lien_du_get(page(app_test, '2058-B'))
    assert lien.get_text(strip=True) == libelle and lien['href'] == adresse
    bloc = refus(post_force(app_test, monde, **{nom('2058-B', 'K4'): '1'}).get_data(as_text=True))
    assert (bloc.find('a').get_text(strip=True), bloc.find('a')['href']) == (lien.get_text(strip=True), lien['href'])

@pytest.mark.parametrize('geste', ['verrouillage', None])
def test_le_lien_du_get_suit_le_libelle_du_coeur_et_n_est_jamais_recopie(monde, app_test, db_test, monkeypatch, geste):
    _poser_etat(db_test, monde, geste)
    cle = 'ISSUE_VERROU' if geste else 'ISSUE_CLOTURE'
    monkeypatch.setitem(getattr(ab.ad, cle), 'libelle', 'Libellé changé par le cœur')
    assert lien_du_get(page(app_test, '2058-B')).get_text(strip=True) == 'Libellé changé par le cœur'

def test_le_get_d_un_exercice_clos_n_ecrit_rien(monde, app_test, db_test):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    _poser_etat(db_test, monde, 'verrouillage')
    avant = contenu_base(db_test)
    page(app_test, '2058-B')
    assert contenu_base(db_test) == avant

def offerte(form, case, nombre=False):
    return {'form': form, 'case': case, 'libelle': 'x', 'est_nombre': nombre, 'ligne_de_travail': False}

def test_m2_un_champ_absent_du_post_garde_la_valeur_en_base(monde, app_test, db_test):
    html = page(app_test, '2058-A')
    poster(app_test, html, {nom('2058-A', 'WD'): '12,5'})
    assert complements_en_base(db_test) == {'2058-A': {'WD': 1250}}
    _, action, champs = lire_formulaire(page(app_test, '2058-A'))
    sans = {n: v for n, v in champs if n != nom('2058-A', 'WD')}
    avant = contenu_base(db_test)
    r = app_test.post(action, data=sans)
    assert r.status_code == 302 and complements_en_base(db_test) == {'2058-A': {'WD': 1250}} and contenu_base(db_test) == avant

def test_m2_un_formulaire_poste_avec_un_autre_choix_de_page_ne_vide_pas_les_cases_non_envoyees(monde, app_test, db_test):
    poster(app_test, page(app_test, '2058-A'), {nom('2058-A', 'WD'): '12,5'})
    avant, audit = contenu_base(db_test), nb_audit(db_test)
    r = poster(app_test, page(app_test, '2058-B'), {'formulaire': 'tout'})
    assert r.status_code == 302 and complements_en_base(db_test) == {'2058-A': {'WD': 1250}}
    assert contenu_base(db_test) == avant and nb_audit(db_test) == audit

def test_m2_un_champ_present_et_vide_remet_toujours_la_case_a_servir(monde, app_test, db_test):
    poster(app_test, page(app_test, '2058-A'), {nom('2058-A', 'WD'): '12,5'})
    assert poster(app_test, page(app_test, '2058-A'), {nom('2058-A', 'WD'): ''}).status_code == 302
    assert complements_en_base(db_test) == {'2058-A': {'WD': None}}

def test_m2_lire_saisie_ne_rend_que_les_champs_presents():
    cases = [offerte('2058-A', 'WD'), offerte('2058-A', 'WE'), offerte('2058-B', 'K4')]
    assert E.lire_saisie({nom('2058-A', 'WD'): '', nom('2058-B', 'K4'): '3'}, cases) == {'2058-A': {'WD': None}, '2058-B': {'K4': 300}}
    assert E.lire_saisie({}, cases) == {} and E.lire_saisie({nom('2058-A', 'WE'): None}, cases) == {'2058-A': {'WE': None}}

def test_m2_la_fusion_garde_la_base_pour_une_case_absente_de_la_saisie_et_vide_une_case_presente_et_nulle():
    cases = [offerte('2058-A', 'WD'), offerte('2058-A', 'WE'), offerte('2058-B', 'K4')]
    base = {'2058-A': {'WD': 500, 'WE': 700}, '2058-B': {'K4': 18642000}}
    assert E.fusionner_complements(base, {}, cases) == base
    assert E.fusionner_complements(base, {'2058-A': {'WD': 900}}, cases) == {'2058-A': {'WD': 900, 'WE': 700}, '2058-B': {'K4': 18642000}}
    assert E.fusionner_complements(base, {'2058-A': {'WD': None}}, cases) == {'2058-A': {'WD': None, 'WE': 700}, '2058-B': {'K4': 18642000}}

def lire(brut, nombre=False, form='2058-A', case='WE'):
    return E.lire_saisie({nom(form, case): brut}, [offerte(form, case, nombre)])[form][case]

@pytest.mark.parametrize('brut,attendu', [('999999999999999', 99999999999999900), ('999 999 999 999 999,99', 99999999999999999),
                                          ('-999 999 999 999 999', -99999999999999900), ('1 000 000 000 000', 100000000000000)])
def test_quinze_chiffres_de_partie_entiere_sont_encore_lus(brut, attendu):
    v = lire(brut)
    assert v == attendu and type(v) is int

@pytest.mark.parametrize('brut', ['1000000000000000', '1 000 000 000 000 000', '-1 000 000 000 000 000,50', '9' * 30, '9' * 4301, '9' * 4301 + ',5',
                                  '0000000000000001'])
def test_seize_chiffres_ou_plus_de_partie_entiere_d_un_montant_sont_refuses_sans_resultat_incertain(brut):
    with pytest.raises(E.SaisieIllisible) as e:
        lire(brut)
    assert str(e.value) == 'Montant illisible pour 2058-A WE.'

@pytest.mark.parametrize('brut,attendu', [('999999999999999', 999999999999999), ('-999999999999999', -999999999999999), ('0', 0)])
def test_un_nombre_de_quinze_chiffres_est_encore_lu_brut(brut, attendu):
    v = lire(brut, nombre=True, form='2058-B', case='K4-TER')
    assert v == attendu and type(v) is int

@pytest.mark.parametrize('brut', ['1000000000000000', '-1000000000000000', '9' * 4301, '-' + '9' * 4301])
def test_un_nombre_de_plus_de_quinze_chiffres_est_refuse_sans_resultat_incertain(brut):
    with pytest.raises(E.SaisieIllisible) as e:
        lire(brut, nombre=True, form='2058-B', case='K4-TER')
    assert str(e.value) == 'Nombre entier attendu pour 2058-B K4-TER.'

@pytest.mark.parametrize('saisi,message', [('1000000000000000', 'Montant illisible pour 2058-A WE.'),
                                           ('9' * 4301, 'Montant illisible pour 2058-A WE.')])
def test_un_montant_trop_long_poste_est_refuse_en_422_nomme_la_case_et_reaffiche_la_saisie(monde, app_test, db_test, saisi, message):
    html = page(app_test, '2058-A')
    avant, audit = contenu_base(db_test), nb_audit(db_test)
    r = poster(app_test, html, {nom('2058-A', 'WE'): saisi, nom('2058-A', 'WD'): '15'})
    assert r.status_code == 422 and texte(refus(r.get_data(as_text=True))) == message
    assert contenu_base(db_test) == avant and nb_audit(db_test) == audit and flashes(app_test) == []
    assert champ_rendu(r.get_data(as_text=True), '2058-A', 'WE')['value'] == saisi and champ_rendu(r.get_data(as_text=True), '2058-A', 'WD')['value'] == '15'

@pytest.mark.parametrize('saisi', ['1000000000000000', '9' * 4301])
def test_un_nombre_trop_long_poste_est_refuse_en_422_et_n_ecrit_rien(monde, app_test, db_test, saisi):
    avant = contenu_base(db_test)
    r = poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4-TER'): saisi})
    assert r.status_code == 422 and texte(refus(r.get_data(as_text=True))) == 'Nombre entier attendu pour 2058-B K4-TER.'
    assert contenu_base(db_test) == avant and flashes(app_test) == []

@pytest.mark.parametrize('geste,libelle', ETATS)
def test_o30_apres_un_422_sur_un_exercice_clos_la_lecture_seule_montre_la_base_et_jamais_la_saisie_refusee(monde, app_test, db_test, geste, libelle):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    _poser_etat(db_test, monde, geste)
    avant = contenu_base(db_test)
    r = post_force(app_test, monde, **{nom('2058-B', 'K4'): '1'})
    assert r.status_code == 422 and contenu_base(db_test) == avant
    soupe = BeautifulSoup(r.get_data(as_text=True), 'html.parser')
    lecture_seule = soupe.find(attrs={'data-testid': 'liasse-is-complements-verrouille'})
    k4 = lecture_seule.find(attrs={'data-testid': 'liasse-is-complement-lecture', 'data-champ': nom('2058-B', 'K4')})
    assert k4.get_text(strip=True) == '186 420,00' and not lecture_seule.find_all('input') and not soupe.find_all('form', attrs={'data-testid': 'liasse-is-complements'})

def test_o31_post_sur_une_societe_inconnue_flash_retour_au_hub_404_en_carte_interne_et_rien_d_ecrit(monde, app_test, db_test):
    _, _, champs = lire_formulaire(page(app_test, '2058-B'))
    envoi = {**dict(champs), nom('2058-B', 'K4'): '5'}
    avant = contenu_base(db_test)
    r = app_test.post('/fiscal/2065/ABSENTE/complements', data=envoi)
    assert r.status_code == 302 and r.headers['Location'].endswith('/fiscal/hub') and flashes(app_test) == ['Société introuvable.']
    assert app_test.post('/fiscal/2065/ABSENTE/complements?carte_interne=1', data=envoi).status_code == 404
    assert contenu_base(db_test) == avant

def test_o31_post_sur_une_entite_a_l_ir_renvoie_vers_sa_synthese_400_en_carte_interne_et_rien_d_ecrit(monde, app_test, db_test):
    semer_societe(db_test, 'SOC-IR', regime_2026='2072-IR', forme='SCI')
    _, _, champs = lire_formulaire(page(app_test, '2058-B'))
    envoi = {**dict(champs), nom('2058-B', 'K4'): '5'}
    avant = contenu_base(db_test)
    r = app_test.post('/fiscal/2065/SOC-IR/complements', data=envoi)
    assert r.status_code == 302 and 'societe=SOC-IR' in r.headers['Location'] and 'id_societe=' not in r.headers['Location']
    assert flashes(app_test) == ["La liasse de l'impôt sur les sociétés ne concerne que les entités à l'IS."]
    assert app_test.post('/fiscal/2065/SOC-IR/complements?carte_interne=1', data=envoi).status_code == 400
    assert contenu_base(db_test) == avant

def test_o31_post_sur_une_entite_au_regime_vide_renvoie_vers_sa_fiche_et_rien_d_ecrit(monde, app_test, db_test):
    semer_societe(db_test, 'SOC-VIDE', regime_2026='', regime='', forme='SCI')
    _, _, champs = lire_formulaire(page(app_test, '2058-B'))
    avant = contenu_base(db_test)
    r = app_test.post('/fiscal/2065/SOC-VIDE/complements', data={**dict(champs), nom('2058-B', 'K4'): '5'})
    assert r.status_code == 302 and r.headers['Location'].endswith('/societes/SOC-VIDE/modifier')
    assert flashes(app_test) == ["Le régime fiscal de cette entité n'est pas renseigné."] and contenu_base(db_test) == avant

def test_o32_une_erreur_inattendue_donne_la_page_a_verifier_jamais_une_500_et_rien_d_ecrit(monde, app_test, db_test, monkeypatch):
    def casse(_conn, _id_societe, _id_exercice, _fusion):
        raise RuntimeError('panne simulée')
    html = page(app_test, '2058-B')
    avant = contenu_base(db_test)
    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', casse)
    r = poster(app_test, html, {nom('2058-B', 'K4'): '5'})
    assert r.status_code == 302 and r.headers['Location'].endswith(f'/fiscal/2065/{IDENT}?annee={ANNEE}&formulaire=2058-B#complements')
    messages = flashes(app_test)
    assert len(messages) == 1 and messages[0].startswith(MESSAGE_A_VERIFIER) and 'Compléments enregistrés.' not in messages
    assert contenu_base(db_test) == avant
    unifiee = poster(app_test, html, {nom('2058-B', 'K4'): '5'}, headers={'X-Navigation-Unifiee': '1'})
    assert unifiee.get_json()['etat'] == 'a_verifier' and contenu_base(db_test) == avant

def test_o43_la_page_porte_exactement_un_element_complements_et_c_est_le_formulaire(monde, app_test):
    cibles = BeautifulSoup(page(app_test, '2058-B'), 'html.parser').find_all(id='complements')
    assert len(cibles) == 1 and cibles[0].name == 'form' and cibles[0]['data-testid'] == 'liasse-is-complements'

@pytest.mark.parametrize('geste,libelle', ETATS)
def test_o43_l_exercice_clos_porte_aussi_l_ancre_complements_sur_sa_carte_en_lecture_seule(monde, app_test, db_test, geste, libelle):
    _poser_etat(db_test, monde, geste)
    cibles = BeautifulSoup(page(app_test, '2058-B'), 'html.parser').find_all(id='complements')
    assert len(cibles) == 1 and cibles[0]['data-testid'] == 'liasse-is-complements-verrouille'

def test_o45_l_etiquette_de_g_compta_informatisee_dit_l_unite(monde, app_test):
    etiquette = BeautifulSoup(page(app_test, '2065'), 'html.parser').find('label', attrs={'for': nom('2065', 'G-COMPTA-INFORMATISEE')})
    assert ' '.join(etiquette.get_text(' ', strip=True).split()).endswith('(1 = oui, 0 = non)')

def test_o46_la_lecture_seule_dit_ligne_de_travail_et_non_le_code_d_une_ligne_de_travail(monde, app_test, db_test):
    _poser_etat(db_test, monde, 'verrouillage')
    soupe = BeautifulSoup(page(app_test, '2058-A'), 'html.parser')
    valeur = soupe.find(attrs={'data-testid': 'liasse-is-complement-lecture', 'data-champ': nom('2058-A', 'R-WQ-AUT')})
    terme = valeur.find_previous_sibling('dt').get_text(' ', strip=True)
    assert terme.startswith('ligne de travail : ') and 'R-WQ-AUT' not in terme
    autre = soupe.find(attrs={'data-testid': 'liasse-is-complement-lecture', 'data-champ': nom('2058-A', 'WD')})
    assert autre.find_previous_sibling('dt').get_text(' ', strip=True).startswith('WD : ')

def test_o48_l_etat_de_saisie_du_formulaire_est_propre_au_get_et_refus_apres_un_422(monde, app_test):
    html = page(app_test, '2058-A')
    assert BeautifulSoup(html, 'html.parser').find('form', attrs={'data-testid': 'liasse-is-complements'})['data-carte-etat-saisie'] == 'propre'
    r = poster(app_test, html, {nom('2058-A', 'WD'): 'abc'})
    assert r.status_code == 422
    assert BeautifulSoup(r.get_data(as_text=True), 'html.parser').find('form', attrs={'data-testid': 'liasse-is-complements'})['data-carte-etat-saisie'] == 'refus'

def _ecritures_sql(c, ecritures):
    c.set_trace_callback(lambda s: ecritures.append(s) if re.match(r'\s*(INSERT|UPDATE|DELETE|REPLACE)\b', s, re.I) else None)
    return c

@pytest.mark.parametrize('geste', ['ouvert', None, 'verrouillage', 'arrete'], ids=['ouvert', 'herite', 'verrouille', 'arrete'])
def test_le_get_n_emet_aucune_ecriture_et_n_appelle_le_coeur_que_sur_un_exercice_clos(monde, app_test, db_test, monkeypatch, geste):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    if geste != 'ouvert':
        _poser_etat(db_test, monde, geste)
    appels, ecritures, vrai, ouvrir = [], [], ab.enregistrer_complements_liasse_is, core.get_db

    def espion(conn, id_societe, id_exercice, complements, *a, **k):
        appels.append(complements)
        return vrai(conn, id_societe, id_exercice, complements, *a, **k)

    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', espion)
    monkeypatch.setattr(core, 'get_db', lambda: _ecritures_sql(ouvrir(), ecritures))
    avant = contenu_base(db_test)
    page(app_test, '2058-B')
    assert contenu_base(db_test) == avant
    assert ecritures == []
    assert appels == ([] if geste == 'ouvert' else [{}])

@pytest.mark.parametrize('formulaire', ['2058-B', 'tout', '2065'])
def test_le_get_seul_d_un_exercice_ouvert_avec_complements_laisse_la_base_identique(monde, app_test, db_test, formulaire):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    avant = contenu_base(db_test)
    page(app_test, formulaire)
    assert contenu_base(db_test) == avant and complements_en_base(db_test) == {'2058-B': {'K4': 18642000}}

def test_le_get_d_un_exercice_clos_laisse_la_base_identique_empreinte_complete(monde, app_test, db_test):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    _poser_etat(db_test, monde, 'verrouillage')
    avant = contenu_base(db_test)
    page(app_test, '2058-B')
    page(app_test, 'tout')
    assert contenu_base(db_test) == avant and nb_audit(db_test) == 1

def test_le_get_n_ecrit_rien_meme_si_le_verrou_est_leve_entre_la_route_et_le_coeur(monde, app_test, db_test, monkeypatch):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    faux = types.SimpleNamespace(**{n: getattr(routes_fiscal.journal_clotures, n) for n in dir(routes_fiscal.journal_clotures) if not n.startswith('__')})
    faux.message_exercice_verrouille = lambda _conn, _ex, *a, **k: 'Exercice verrouillé.'
    monkeypatch.setattr(routes_fiscal, 'journal_clotures', faux)
    avant, audit = contenu_base(db_test), nb_audit(db_test)
    page(app_test, '2058-B')
    assert contenu_base(db_test) == avant
    assert nb_audit(db_test) == audit and complements_en_base(db_test) == {'2058-B': {'K4': 18642000}}

class _ConnEspion:
    def __init__(self):
        self.annulations = 0

    def rollback(self):
        self.annulations += 1

def test_le_rollback_de_l_issue_du_coeur_tourne_aussi_sur_la_branche_du_refus(monkeypatch):
    refus = types.SimpleNamespace(motif='Exercice verrouillé.', issue={'libelle': 'x', 'adresse': 'y'})

    def refuse(*_a, **_k):
        raise ab.ComplementRefuse(refus)

    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', refuse)
    conn = _ConnEspion()
    assert routes_fiscal._issue_du_coeur(conn, IDENT, 'EX') == refus.issue and conn.annulations == 1

def test_le_rollback_de_l_issue_du_coeur_tourne_aussi_quand_le_coeur_n_a_pas_refuse(monkeypatch):
    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', lambda *_a, **_k: None)
    conn = _ConnEspion()
    assert routes_fiscal._issue_du_coeur(conn, IDENT, 'EX') is None and conn.annulations == 1

def test_m_o1_apres_un_422_un_champ_absent_du_post_reaffiche_la_valeur_en_base_et_non_une_case_vide(monde, app_test, db_test):
    poster(app_test, page(app_test, '2058-B'), {nom('2058-B', 'K4'): '186 420'})
    assert complements_en_base(db_test) == {'2058-B': {'K4': 18642000}}
    _, action, champs = lire_formulaire(page(app_test, '2058-B'))
    assert nom('2058-B', 'K4') in dict(champs) and nom('2058-B', 'K4-TER') in dict(champs)
    envoi = {n: v for n, v in champs if n != nom('2058-B', 'K4')}
    envoi[nom('2058-B', 'K4-TER')] = 'abc'
    avant = contenu_base(db_test)
    r = app_test.post(action, data=envoi)
    assert r.status_code == 422 and contenu_base(db_test) == avant
    suite = r.get_data(as_text=True)
    assert texte(refus(suite)) == 'Nombre entier attendu pour 2058-B K4-TER.'
    assert champ_rendu(suite, '2058-B', 'K4')['value'] == '186 420,00'
    assert champ_rendu(suite, '2058-B', 'K4-TER')['value'] == 'abc'
