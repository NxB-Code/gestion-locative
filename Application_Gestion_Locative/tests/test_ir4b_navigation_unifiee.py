"""Documentation retirée de la version publique."""
import ast
import re
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

from db.cles_repartition import REFUS_LOGEMENT_OFFERT
from tests.ir4_outils import N, SOC, semer_variante, sql
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import ROUTES, _alertes, _creer, _donnees, _formulaire_creation, _geste, _html, _ligne, _ligne_cle, _poster, _soupe, _suivre
from tests.test_ir4b_ecran_vide import _bloc, _geste as _geste_offre, _repondre

APP = Path(__file__).resolve().parent.parent
REQUETE = 'requete-de-test-2d8'
LIEN_FICHE = 'Indiquer la date de mise en location'
SYNTHESE_INDISPONIBLE = "Impossible de générer la synthèse 2072 pour cette société."
GESTE_INCONNU = ("Cette action n'est pas reconnue par le logiciel : rien n'a été enregistré. Rechargez la page de la "
                 "déclaration 2072, puis refaites votre choix avec les boutons de la page.")
TABLES = ('cles_repartition', 'cles_repartition_parts', 'charges_communes_cles')

ROUTES_DU_LOT = {'fiscal_2072_cle_charge', 'fiscal_2072_cles', 'fiscal_2072_cle', 'fiscal_2072_immeuble_offre'}
TESTS_PAR_ROUTE = {
    'fiscal_2072_cle_charge': ('test_2d8_cle_charge_succes_et_refus_en_json', 'test_2d8_redirection_synthese_cle_charge'),
    'fiscal_2072_cles': ('test_2d8_cles_creation_succes_et_refus_en_json', 'test_2d8_dupliquer_puis_enregistrer_la_copie_en_json'),
    'fiscal_2072_cle': ('test_2d8_cle_les_gestes_reussissent_en_json', 'test_2d8_cle_les_refus_en_json_sans_rien_ecrire'),
    'fiscal_2072_immeuble_offre': ('test_2d8_immeuble_offre_succes_et_refus_en_json', 'test_2d8_redirection_synthese_immeuble_offre'),
}

ROUTES_HORS_LOT = {'reintegration', 'constats-225', 'constats-225/<n>/retirer', 'fonds-travaux', 'fonds-travaux-depose',
                   'qp-nr-acquittement'}

def _poster_nav(app, url, donnees, ident):
    """Documentation retirée de la version publique."""
    corps = dict(donnees, nav_formulaire=ident)
    return app.post(url, data=corps, headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': REQUETE, 'X-Nav-Formulaire': ident})

def _nav(app, formulaire, **modifs):
    donnees = _donnees(formulaire)
    donnees.update(modifs)
    return _poster_nav(app, formulaire['action'], donnees, formulaire['data-nav-formulaire'])

def _json(reponse, url, ident):
    """Documentation retirée de la version publique."""
    assert reponse.mimetype == 'application/json', (reponse.status_code, reponse.mimetype)
    corps = reponse.get_json()
    assert corps['navigation_unifiee'] == 1 and corps['formulaire'] == ident and corps['requete'] == REQUETE, corps
    assert corps['action'] == url and corps['methode'] == 'POST', corps
    assert isinstance(corps['messages'], list) and all(isinstance(m, str) for m in corps['messages']), corps
    return corps

def _succes(reponse, formulaire, destination):
    corps = _json(reponse, formulaire['action'], formulaire['data-nav-formulaire'])
    assert reponse.status_code == 200 and corps['etat'] == 'succes', corps

    avant_ancre, ancre = destination.split('#')
    assert re.fullmatch(re.escape(avant_ancre) + r'&maj=[0-9a-f]{8}#' + re.escape(ancre), corps['destination']), corps
    assert 'destination' in corps
    return corps

def _refus(reponse, formulaire_ou_url, messages, ident=None):
    url = formulaire_ou_url['action'] if not isinstance(formulaire_ou_url, str) else formulaire_ou_url
    ident = ident or formulaire_ou_url['data-nav-formulaire']
    corps = _json(reponse, url, ident)
    assert reponse.status_code == 422 and corps['etat'] == 'refus', (reponse.status_code, corps)
    assert corps['messages'] == messages, corps['messages']
    return corps

def _empreinte(db):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        return list(conn.iterdump())
    finally:
        conn.close()

def _etat_ecritures(db):
    return [sql(db, f"SELECT * FROM {t} ORDER BY 1, 2") for t in TABLES] + [sql(db, "SELECT COUNT(*) FROM journal_audit")]

def _page(app):
    return _soupe(app)

def _semer_complet(db, app):
    """Documentation retirée de la version publique."""
    semer_s_ir4b(db)
    semer_variante(db, 'APV')
    _suivre(app, _creer(app, 'Moitié', 'Une note', B2='50', LOG='50'))
    return _page(app)

def test_2d8_cle_charge_succes_et_refus_en_json(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _ligne(soupe, 'D-TF-COM').select_one('form')
    identifiant = _ligne_cle(soupe, 'Moitié')['data-id']
    avant = _etat_ecritures(db_test)
    _refus(_nav(app_test, formulaire, id_cle='999'), formulaire, ["Clé inconnue pour cette société."])
    assert _etat_ecritures(db_test) == avant
    corps = _succes(_nav(app_test, formulaire, id_cle=identifiant), formulaire, f'{ROUTES}?annee={N}#fiscal-2072-charges-communes')
    assert 'Répartition de la charge mise à jour.' in corps['messages']
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles")[0][0] == 1

def test_2d8_cles_creation_succes_et_refus_en_json(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _formulaire_creation(soupe)
    avant = _etat_ecritures(db_test)
    _refus(_nav(app_test, formulaire, nom='', part_B2='100'), formulaire, ["Donnez un nom à la clé."])
    _refus(_nav(app_test, formulaire, nom='X'), formulaire, ["Saisissez au moins un pourcentage."])
    assert _etat_ecritures(db_test) == avant
    corps = _succes(_nav(app_test, formulaire, nom='Tiers', part_B2='40', part_LOG='60'), formulaire, f'{ROUTES}?annee={N}#fiscal-2072-cles')
    assert corps['messages'] == ['Clé enregistrée.']
    assert sql(db_test, "SELECT COUNT(*) FROM cles_repartition")[0][0] == 2

def test_2d8_dupliquer_puis_enregistrer_la_copie_en_json(app_test, db_test):
    """Documentation retirée de la version publique."""
    soupe = _semer_complet(db_test, app_test)
    copie = BeautifulSoup(_html(_geste(app_test, soupe, 'Moitié', 'dupliquer')), 'html.parser')
    creation = _formulaire_creation(copie)
    assert _donnees(creation)['nom'] == 'Moitié (copie)' and _donnees(creation)['part_B2'] == '50,00'
    corps = _succes(_nav(app_test, creation, nom='Moitié bis'), creation, f'{ROUTES}?annee={N}#fiscal-2072-cles')
    assert corps['messages'] == ['Clé enregistrée.']
    assert sql(db_test, "SELECT p.id_bien, p.part FROM cles_repartition_parts p JOIN cles_repartition c ON c.id_cle = p.id_cle "
                        "WHERE c.nom = 'Moitié bis' ORDER BY p.id_bien") == [('B2', 5000), ('LOG', 5000)]

def test_2d8_cle_les_gestes_reussissent_en_json(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    renommer = _ligne_cle(soupe, 'Moitié').select_one('form[data-testid="fiscal-2072-cle-renommer"]')
    corps = _succes(_nav(app_test, renommer, nom='Moitié 2'), renommer, f'{ROUTES}?annee={N}#fiscal-2072-cles')
    assert corps['messages'] == ['Clé modifiée.']
    soupe = _page(app_test)
    archiver = _ligne_cle(soupe, 'Moitié 2').select_one('form[data-testid="fiscal-2072-cle-archiver"]')
    assert _succes(_nav(app_test, archiver), archiver, f'{ROUTES}?annee={N}#fiscal-2072-cles')['messages'] == ['Clé archivée.']
    soupe = _page(app_test)
    reactiver = _ligne_cle(soupe, 'Moitié 2').select_one('form[data-testid="fiscal-2072-cle-reactiver"]')
    assert _succes(_nav(app_test, reactiver), reactiver, f'{ROUTES}?annee={N}#fiscal-2072-cles')['messages'] == ['Clé réactivée.']
    assert sql(db_test, "SELECT nom, archive FROM cles_repartition") == [('Moitié 2', 0)]

def test_2d8_cle_les_refus_en_json_sans_rien_ecrire(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    renommer = _ligne_cle(soupe, 'Moitié').select_one('form[data-testid="fiscal-2072-cle-renommer"]')
    identifiant = _ligne_cle(soupe, 'Moitié')['data-id']
    avant = _etat_ecritures(db_test)
    _refus(_nav(app_test, renommer, nom=''), renommer, ["Donnez un nom à la clé."])
    for geste in ('xyz', '', 'dupliquer'):
        _refus(_nav(app_test, renommer, action=geste), renommer, [GESTE_INCONNU])
    inconnue = f'{ROUTES}/cles/999'
    _refus(_poster_nav(app_test, inconnue, {**_donnees(renommer), 'action': 'modifier', 'nom': 'Z'}, renommer['data-nav-formulaire']),
           inconnue, ["Clé inconnue pour cette société."], renommer['data-nav-formulaire'])
    assert identifiant and _etat_ecritures(db_test) == avant

def test_2d8_immeuble_offre_succes_et_refus_en_json(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _geste_offre(soupe, 'APV', 'non_offert')
    avant = _etat_ecritures(db_test)
    _refus(_nav(app_test, formulaire, id_bien='LOG'), formulaire, [f"Cet immeuble n'est pas vide toute l'année {N} : il n'y a rien à déclarer."])
    assert _etat_ecritures(db_test) == avant
    corps = _succes(_nav(app_test, formulaire), formulaire, f'{ROUTES}?annee={N}#fiscal-2072-charges-communes')
    assert corps['messages'] == ['Réponse enregistrée.']

def test_2d8_refus_offert_sur_un_logement_porte_le_lien_en_navigation_unifiee(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _geste_offre(soupe, 'APV', 'non_offert')
    avant = _etat_ecritures(db_test)
    corps = _refus(_nav(app_test, formulaire, offre='offert'), formulaire, [REFUS_LOGEMENT_OFFERT])
    bloc = BeautifulSoup(corps['formulaire_html'], 'html.parser')
    patron = bloc.select_one('form')
    assert patron['data-nav-formulaire'] == formulaire['data-nav-formulaire'] and patron['action'] == formulaire['action']
    liens = bloc.select('[data-carte-confirmation] a')
    assert len(liens) == 1 and liens[0].get_text(strip=True) == LIEN_FICHE and liens[0]['href'] == '/biens/APV/modifier#mise-en-location'
    assert _etat_ecritures(db_test) == avant

def test_2d8_refus_offert_sur_un_logement_porte_le_lien_sans_javascript(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'APV')
    suite = _suivre(app_test, _repondre(app_test, 'APV', 'non_offert'))
    reponse = _poster(app_test, _geste_offre(suite, 'APV', ''), offre='offert')
    assert reponse.status_code == 200
    page = BeautifulSoup(_html(reponse), 'html.parser')
    assert REFUS_LOGEMENT_OFFERT in ' '.join(_alertes(page))
    liens = _bloc(page, 'immeuble-reponse', 'APV')[0].select('a[data-testid="fiscal-2072-lien-mise-en-location"]')
    assert len(liens) == 1 and liens[0].get_text(strip=True) == LIEN_FICHE and liens[0]['href'] == '/biens/APV/modifier#mise-en-location'

@pytest.mark.parametrize('suffixe, donnees', [
    ('cle-charge', {'origine': 'depense', 'id_origine': 'D-TF-COM', 'id_cle': ''}),
    ('cles', {'nom': 'X', 'part_B2': '100'}),
    ('cles/1', {'action': 'archiver'}),
    ('immeuble-offre', {'id_bien': 'APV', 'offre': 'non_offert'}),
], ids=['cle-charge', 'cles', 'cle', 'immeuble-offre'])
def test_2d8_societe_introuvable_refus_json_sur_chaque_route(app_test, db_test, suffixe, donnees):
    semer_s_ir4b(db_test)
    url = f'/fiscal/2072/INCONNUE/{suffixe}'
    _refus(_poster_nav(app_test, url, {'annee': str(N), **donnees}, 'vc05-test'), url, ["Société introuvable."], 'vc05-test')

def test_2d8_redirection_synthese_cle_charge(app_test, db_test, monkeypatch):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _ligne(soupe, 'D-TF-COM').select_one('form')
    monkeypatch.setattr('routes.fiscal.get_synthese_2072', lambda *a, **k: None)
    _refus(_nav(app_test, formulaire), formulaire, [SYNTHESE_INDISPONIBLE])
    reponse = app_test.post(formulaire['action'], data=_donnees(formulaire))
    assert reponse.status_code == 302 and urlsplit(reponse.headers['Location']).path == '/fiscal'

def test_2d8_redirection_synthese_immeuble_offre(app_test, db_test, monkeypatch):
    soupe = _semer_complet(db_test, app_test)
    formulaire = _geste_offre(soupe, 'APV', 'non_offert')
    monkeypatch.setattr('routes.fiscal.get_synthese_2072', lambda *a, **k: None)
    _refus(_nav(app_test, formulaire), formulaire, [SYNTHESE_INDISPONIBLE])
    reponse = app_test.post(formulaire['action'], data=_donnees(formulaire))
    assert reponse.status_code == 302 and urlsplit(reponse.headers['Location']).path == '/fiscal'

def test_2d8_redirection_synthese_de_dupliquer_n_existe_plus(app_test, db_test):
    """Documentation retirée de la version publique."""
    source = (APP / 'routes' / 'fiscal.py').read_text(encoding='utf-8')
    assert source.count(SYNTHESE_INDISPONIBLE) == 2

@pytest.mark.parametrize('fonction, geste', [
    ('choisir_cle', 'charge'), ('creer_cle', 'creation'), ('modifier_cle', 'renommer'), ('repondre_immeuble', 'offre'),
])
def test_2d8_exception_a_verifier_en_json(app_test, db_test, monkeypatch, fonction, geste):
    soupe = _semer_complet(db_test, app_test)
    formulaire = {'charge': lambda: _ligne(soupe, 'D-TF-COM').select_one('form'),
                  'creation': lambda: _formulaire_creation(soupe),
                  'renommer': lambda: _ligne_cle(soupe, 'Moitié').select_one('form[data-testid="fiscal-2072-cle-renommer"]'),
                  'offre': lambda: _geste_offre(soupe, 'APV', 'non_offert')}[geste]()

    def exploser(*a, **k):
        raise RuntimeError('panne simulée')
    monkeypatch.setattr(f'routes.fiscal.{fonction}', exploser)
    donnees = _donnees(formulaire)
    if geste == 'charge':
        donnees['id_cle'] = '1'
    if geste == 'creation':
        donnees.update(nom='Panne', part_B2='100')
    reponse = _poster_nav(app_test, formulaire['action'], donnees, formulaire['data-nav-formulaire'])
    corps = _json(reponse, formulaire['action'], formulaire['data-nav-formulaire'])
    assert reponse.status_code == 500 and corps['etat'] == 'a_verifier' and corps['destination'] == f'{ROUTES}?annee={N}', corps

def test_2d8_dupliquer_est_un_lien_get_et_n_ecrit_rien(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    ligne = _ligne_cle(soupe, 'Moitié')
    assert ligne.select('form[data-testid="fiscal-2072-cle-dupliquer"]') == []
    lien = ligne.select_one('a[data-testid="fiscal-2072-cle-dupliquer"]')
    assert lien.get_text(strip=True) == 'Dupliquer' and not lien.find_parent('form')
    cible = urlsplit(lien['href'])
    assert cible.path == ROUTES and parse_qs(cible.query) == {'annee': [str(N)], 'dupliquer': [ligne['data-id']]}
    assert cible.fragment == 'fiscal-2072-cles'
    _page(app_test)
    avant = _empreinte(db_test)
    page = BeautifulSoup(_html(app_test.get(lien['href'])), 'html.parser')
    assert _empreinte(db_test) == avant
    assert _donnees(_formulaire_creation(page))['nom'] == 'Moitié (copie)'
    for inconnu in ('999', 'abc'):
        page = BeautifulSoup(_html(app_test.get(f'{ROUTES}?annee={N}&dupliquer={inconnu}')), 'html.parser')
        assert "Clé inconnue pour cette société." in _alertes(page) and _donnees(_formulaire_creation(page))['nom'] == ''
        assert _empreinte(db_test) == avant

def _routes_du_lot_detectees():
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / 'routes' / 'fiscal.py').read_text(encoding='utf-8'))
    trouvees = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.FunctionDef) and any('POST' in ast.dump(d) for d in noeud.decorator_list):
            if any(isinstance(n, ast.Call) and getattr(n.func, 'id', '') == '_garde_cles_2072' for n in ast.walk(noeud)):
                trouvees.add(noeud.name)
    return trouvees

def test_2d8_verrou_toute_route_du_lot_a_ses_tests_de_navigation_unifiee():
    assert _routes_du_lot_detectees() == ROUTES_DU_LOT, (
        "une route du lot est apparue (ou a disparu) : ajoutez-la à ROUTES_DU_LOT ET écrivez ses tests de navigation unifiée "
        "(succès, chaque refus, à vérifier) dans ce fichier")
    for fonction, test in TESTS_PAR_ROUTE.items():
        assert fonction in ROUTES_DU_LOT and all(callable(globals().get(nom)) for nom in test), (fonction, test)
    assert set(TESTS_PAR_ROUTE) == ROUTES_DU_LOT

    faux = ast.parse("@bp.route('/x', methods=['POST'])\ndef nouvelle(id_societe):\n    _garde_cles_2072(id_societe)\n")
    assert any(isinstance(n, ast.FunctionDef) and any('POST' in ast.dump(d) for d in n.decorator_list) for n in ast.walk(faux))

def test_2d8_verrou_les_formulaires_a_navigation_unifiee_de_la_page_sont_tous_connus(app_test, db_test):
    soupe = _semer_complet(db_test, app_test)
    vus = set()
    for formulaire in soupe.select('form[data-nav-formulaire]'):
        action = re.sub(r'(?<=/cles/)\d+|(?<=/constats-225/)\d+', '<n>', formulaire['action'])
        if not action.startswith('/fiscal/2072/'):
            continue
        vus.add(action.split('/', 4)[4])
    lot = {'cle-charge', 'cles', 'cles/<n>', 'immeuble-offre'}
    assert lot <= vus, sorted(lot - vus)
    assert vus - lot <= ROUTES_HORS_LOT, sorted(vus - lot - ROUTES_HORS_LOT)
