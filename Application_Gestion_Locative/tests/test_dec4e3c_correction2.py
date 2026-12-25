"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from db import balance_importee as bi
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

IDENT = 'SOC-IS'
ANNEE = 2026
BENEFICE = {'101300': -150000, '706100': -1000000, '512000': 1150000}
DEPART = f'/fiscal/2065/{IDENT}?annee={ANNEE}&formulaire=2058-B'
RACINE = Path(__file__).resolve().parent.parent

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

def flashes(client):
    with client.session_transaction() as session:
        return [message for _categorie, message in session.get('_flashes', [])]

def page(app, formulaire='2058-B', **extra):
    r = app.get(f'/fiscal/2065/{IDENT}', query_string={'annee': ANNEE, 'formulaire': formulaire, **extra})
    assert r.status_code == 200, r.status_code
    return r.get_data(as_text=True)

def poster(app, html, valeur, **requete):
    formulaire = BeautifulSoup(html, 'html.parser').find('form', attrs={'data-testid': 'liasse-is-complements'})
    envoi = {c.get('name'): c.get('value', '') for c in formulaire.find_all('input') if c.get('name') and c.get('type') not in ('submit', 'button')}
    envoi['c__2058-B__K4'] = valeur
    return app.post(formulaire.get('action'), data=envoi, **requete)

def _destination(reponse, unifiee):
    if unifiee:
        assert reponse.status_code == 200 and reponse.get_json()['etat'] == 'succes'
        return reponse.get_json()['destination']
    assert reponse.status_code == 302
    return reponse.headers['Location']

def _decouper(destination):
    """Documentation retirée de la version publique."""
    reste, _, ancre = destination.partition('#')
    chemin, _, requete = reste.partition('?')
    parametres = {}
    for morceau in requete.split('&'):
        if morceau:
            nom, _, valeur = morceau.partition('=')
            parametres.setdefault(nom, []).append(valeur)
    return chemin, parametres, ancre

def _jeton(destination):
    _chemin, parametres, ancre = _decouper(destination)
    assert ancre == 'complements', destination
    valeurs = parametres.get('maj')
    assert valeurs is not None and len(valeurs) == 1 and re.fullmatch(r'[0-9a-f]{8}', valeurs[0]), destination
    return valeurs[0]

def _sans_ancre(destination):
    return destination.split('#', 1)[0]

@pytest.mark.parametrize('unifiee', [False, True], ids=['302', 'navigation_unifiee'])
def test_la_destination_de_succes_d_une_valeur_ecrite_differe_de_la_page_de_depart_au_dela_de_l_ancre(monde, app_test, db_test, unifiee):
    entetes = {'X-Navigation-Unifiee': '1'} if unifiee else {}
    r = poster(app_test, page(app_test), '5', headers=entetes)
    destination = _destination(r, unifiee)
    _jeton(destination)
    assert complements_en_base(db_test) == {'2058-B': {'K4': 500}}
    chemin, parametres, _ancre = _decouper(destination)
    assert chemin == f'/fiscal/2065/{IDENT}'
    assert parametres['annee'] == [str(ANNEE)] and parametres['formulaire'] == ['2058-B']
    assert _sans_ancre(destination) != DEPART and _sans_ancre(destination).endswith('&maj=' + _jeton(destination))

@pytest.mark.parametrize('unifiee', [False, True], ids=['302', 'navigation_unifiee'])
def test_la_reecriture_identique_differe_aussi_de_la_page_de_depart_et_de_la_precedente(monde, app_test, db_test, unifiee):
    entetes = {'X-Navigation-Unifiee': '1'} if unifiee else {}
    html = page(app_test)
    premiere = _destination(poster(app_test, html, '5', headers=entetes), unifiee)
    avant = contenu_base(db_test)
    seconde = _destination(poster(app_test, page(app_test, maj=_jeton(premiere)), '5', headers=entetes), unifiee)
    troisieme = _destination(poster(app_test, html, '5', headers=entetes), unifiee)
    assert contenu_base(db_test) == avant
    jetons = {_jeton(premiere), _jeton(seconde), _jeton(troisieme)}
    assert len(jetons) == 3, jetons
    assert _sans_ancre(seconde) != _sans_ancre(premiere) and _sans_ancre(seconde) != DEPART

def test_le_refus_et_a_verifier_gardent_leur_destination_sans_maj(monde, app_test, db_test, monkeypatch):
    from db.fiscal import d2065_balance as ab
    html = page(app_test)
    r = poster(app_test, html, 'abc', headers={'X-Navigation-Unifiee': '1'})
    assert r.status_code == 422 and 'maj' not in json.dumps(r.get_json())
    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('panne')))
    r = poster(app_test, html, '5')
    assert r.status_code == 302 and r.headers['Location'].endswith('formulaire=2058-B#complements') and 'maj' not in r.headers['Location']

@pytest.mark.parametrize('formulaire', ['2058-B', 'tout'])
def test_le_get_avec_maj_laisse_la_base_identique_et_le_message_ne_s_affiche_qu_une_fois(monde, app_test, db_test, formulaire):
    destination = _destination(poster(app_test, page(app_test), '5'), False)
    jeton = _jeton(destination)
    avant = contenu_base(db_test)
    premier = app_test.get(f'/fiscal/2065/{IDENT}', query_string={'annee': ANNEE, 'formulaire': formulaire, 'maj': jeton})
    assert premier.status_code == 200 and 'Compléments enregistrés.' in premier.get_data(as_text=True)
    assert contenu_base(db_test) == avant
    second = app_test.get(f'/fiscal/2065/{IDENT}', query_string={'annee': ANNEE, 'formulaire': formulaire, 'maj': jeton})
    assert second.status_code == 200 and 'Compléments enregistrés.' not in second.get_data(as_text=True)
    assert contenu_base(db_test) == avant and flashes(app_test) == []

def test_la_valeur_de_maj_ne_change_rien_a_la_page_rendue(monde, app_test):
    def texte_visible(html):
        return BeautifulSoup(html, 'html.parser').get_text(' ', strip=True)
    page(app_test)
    sans = texte_visible(page(app_test))
    assert 'Compléments enregistrés' not in sans
    assert texte_visible(page(app_test, maj='aaaaaaaa')) == sans == texte_visible(page(app_test, maj='bbbbbbbb'))

def test_aucune_route_ni_aucun_gabarit_ne_lit_maj():
    lisent = []
    for dossier, motif in (('routes', '*.py'), ('services', '*.py'), ('templates', '*.html'), ('static/js', '*.js')):
        for fichier in (RACINE / dossier).rglob(motif):
            for numero, ligne in enumerate(fichier.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                if re.search(r"""args(\.get|\[)\(?\s*['"]maj['"]|request\.values.*['"]maj['"]|[?&]maj\b(?!=)""", ligne):
                    lisent.append(f'{fichier.name}:{numero}')
    assert lisent == []
