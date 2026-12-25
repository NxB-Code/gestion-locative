"""Documentation retirée de la version publique."""
import ast
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
DOSSIER_APP = os.path.dirname(DOSSIER_TESTS)
NODE = shutil.which('node')
sans_node = pytest.mark.skipif(NODE is None, reason="node absent : le niveau « JS exécuté » est ignoré")
ORIGINE = 'http://localhost'

def _source(*morceaux):
    with open(os.path.join(DOSSIER_APP, *morceaux), encoding='utf-8') as f:
        return f.read()

def _url(endpoint, **valeurs):
    import app as flask_app_module
    from flask import url_for
    with flask_app_module.app.test_request_context('/'):
        return url_for(endpoint, **valeurs)

def _location_entiere(reponse):
    location = reponse.headers['Location']
    return location[len(ORIGINE):] if location.startswith(ORIGINE) else location

ETRANGERS = ['//exemple.org/x', '///exemple.org/x', '/\t/exemple.org/x']

FICHIERS_REDIRECTIONS = {
    'depenses': (('routes', 'depenses.py'), 5),
    'documents': (('routes', 'documents.py'), 18),
    'flux': (('routes', 'flux.py'), 1),
    'regularisations': (('routes', 'locatif', 'regularisations.py'), 2),
}

FORME_DES_PUITS = {
    'depenses': re.compile(r'destination_navigation\(defaut\)'),
    'documents': re.compile(r'\bretour\b|\bfallback_dl\b|\bdestination\b|_documents_retour\('),
    'flux': re.compile(r'url_retour_carte\('),
    'regularisations': re.compile(r'url_retour_carte\('),
}

def _appels(nom_fichier, nom_fonction):
    arbre = ast.parse(_source(*FICHIERS_REDIRECTIONS[nom_fichier][0]))
    return [n for n in ast.walk(arbre)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == nom_fonction]

@pytest.mark.parametrize('nom_fichier', sorted(FICHIERS_REDIRECTIONS))
def test_aucun_puits_n_appelle_redirect_avec_une_valeur_de_la_requete(nom_fichier):
    """Documentation retirée de la version publique."""
    forme = FORME_DES_PUITS[nom_fichier]
    restants = [ast.unparse(n.args[0]) for n in _appels(nom_fichier, 'redirect') if n.args and forme.search(ast.unparse(n.args[0]))]
    assert restants == []

@pytest.mark.parametrize('nom_fichier', sorted(FICHIERS_REDIRECTIONS))
def test_chaque_puits_a_pour_defaut_une_adresse_url_for(nom_fichier):
    """Documentation retirée de la version publique."""
    appels = _appels(nom_fichier, 'rediriger_localement')
    assert len(appels) == FICHIERS_REDIRECTIONS[nom_fichier][1]
    for appel in appels:
        assert len(appel.args) == 2, ast.unparse(appel)
        defaut = appel.args[1]
        assert isinstance(defaut, ast.Call) and isinstance(defaut.func, ast.Name) and defaut.func.id == 'url_for', ast.unparse(appel)

@pytest.mark.parametrize('nom_fichier', sorted(FICHIERS_REDIRECTIONS))
def test_l_aide_est_importee_et_non_recopiee(nom_fichier):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(_source(*FICHIERS_REDIRECTIONS[nom_fichier][0]))
    importe = any(isinstance(n, ast.ImportFrom) and n.module == 'services.navigation_unifiee'
                  and any(a.name == 'rediriger_localement' for a in n.names) for n in ast.walk(arbre))
    definie = any(isinstance(n, ast.FunctionDef) and n.name == 'rediriger_localement' for n in ast.walk(arbre))
    assert importe and not definie

@pytest.fixture
def depenses_brute(monkeypatch):
    import routes.depenses as depenses_mod
    monkeypatch.setattr(depenses_mod, 'destination_navigation', lambda defaut: defaut)

def _depot_qui(monkeypatch, comportement):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po

    def faux(type_entite, id_entite, fichier):
        if comportement == 'refus':
            raise po.DepotRefuse('refus fictif')
        if comportement == 'erreur':
            raise RuntimeError('erreur fictive')
        return 'PJ-FICTIF'
    monkeypatch.setattr(po, 'deposer_piece', faux)
    return next(iter(po.TYPES_OPERATION))

@pytest.mark.parametrize('etranger', ETRANGERS)
@pytest.mark.parametrize('comportement', ['refus', 'erreur', 'succes'])
def test_depenses_depot_piece_etranger_mene_a_la_liste_entiere(app_test, monkeypatch, depenses_brute, comportement, etranger):
    """Documentation retirée de la version publique."""
    type_entite = _depot_qui(monkeypatch, comportement)
    reponse = app_test.post(_url('depenses.piece_operation_deposer', type_entite=type_entite, id_entite='OP-FICTIVE'),
                            data={'retour': etranger})
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('depenses.depenses_liste')

@pytest.mark.parametrize('etranger', ETRANGERS)
def test_depenses_retrait_piece_etranger_mene_a_la_liste_entiere(app_test, depenses_brute, etranger):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url('depenses.piece_operation_retirer', id_document='PJ-INCONNUE'), data={'retour': etranger})
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('depenses.depenses_liste')

def test_depenses_chemin_local_reste_garde(app_test, depenses_brute):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url('depenses.piece_operation_retirer', id_document='PJ-INCONNUE'),
                            data={'retour': '/depenses?page=2'})
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == '/depenses?page=2'

@pytest.fixture
def documents_brut(monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.documents as documents_mod
    monkeypatch.setattr(documents_mod, '_documents_retour', lambda valeur='', defaut=None: valeur or defaut)
    monkeypatch.setattr(documents_mod, 'get_document', lambda id_document: {'id_document': id_document, 'statut': 'Valide'})
    monkeypatch.setattr(documents_mod, 'enregistrer_action', lambda *a, **k: None)
    monkeypatch.setattr(documents_mod, 'archiver_entite', lambda *a, **k: None)
    from db import documents as db_documents
    monkeypatch.setattr(db_documents, 'archiver_document', lambda id_document: True)
    monkeypatch.setattr(db_documents, 'desarchiver_document', lambda id_document: True)
    monkeypatch.setattr(db_documents, 'definir_annee_document', lambda *a, **k: True)

CAS_DOCUMENTS = [
    ('documents.documents_rattacher_locataire', 'DOC-FICTIF', {}, ('documents.documents_liste', {}), 400, 'redirect(retour), 400'),
    ('documents.documents_delier_locataire', 'DOC-FICTIF', {}, ('documents.documents_liste', {}), 400, 'redirect(retour), 400'),
    ('documents.documents_desarchiver', 'DL-1', {}, ('documents.documents_liste', {}), 302, 'redirect(fallback_dl)'),
    ('documents.documents_desarchiver', 'DOC-FICTIF', {}, ('documents.documents_liste', {'archives': 1}), 302, 'redirect(retour)'),
    ('documents.documents_supprimer', 'DOC-FICTIF', {}, ('documents.documents_liste', {}), 302, 'retour or url_for'),
    ('documents.documents_archiver_prudent', 'DOC-FICTIF', {}, ('documents.documents_archivage', {}), 302, 'redirect(retour)'),
    ('documents.documents_desarchiver_prudent', 'DOC-FICTIF', {}, ('documents.documents_liste', {}), 302, 'redirect(retour)'),
    ('documents.documents_definir_annee', 'DOC-FICTIF', {'annee': '1'}, ('documents.documents_sans_date', {}), 302, 'retour or chemin'),
    ('documents.documents_definir_annee', 'DOC-FICTIF', {'annee': '2020'}, ('documents.documents_sans_date', {}), 302, 'retour or chemin'),
]

@pytest.mark.parametrize('etranger', ETRANGERS)
@pytest.mark.parametrize('cas', CAS_DOCUMENTS, ids=[f'{c[0].split(".")[1]}-{c[1]}-{c[5]}-{i}' for i, c in enumerate(CAS_DOCUMENTS)])
def test_documents_etranger_mene_au_defaut_entier(app_test, documents_brut, cas, etranger):
    """Documentation retirée de la version publique."""
    endpoint, identifiant, champs, (cible, params), code, _forme = cas
    reponse = app_test.post(_url(endpoint, id_document=identifiant), data=dict(champs, retour=etranger))
    assert reponse.status_code == code
    assert _location_entiere(reponse) == _url(cible, **params)

@pytest.mark.parametrize('endpoint', ['documents.documents_rattacher_locataire', 'documents.documents_desarchiver_prudent'])
def test_documents_chemin_local_reste_garde(app_test, documents_brut, endpoint):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url(endpoint, id_document='DOC-FICTIF'), data={'retour': '/documents?page=2'})
    assert _location_entiere(reponse) == '/documents?page=2'
    assert reponse.status_code == (400 if endpoint.endswith('rattacher_locataire') else 302)

@pytest.mark.parametrize('etranger', ETRANGERS)
def test_documents_supprimer_document_locataire_etranger_mene_a_la_liste(app_test, documents_brut, monkeypatch, etranger):
    """Documentation retirée de la version publique."""
    import database
    monkeypatch.setattr(database, 'get_document_locataire_by_id', lambda id_doc: {'id': id_doc})
    monkeypatch.setattr(database, 'supprimer_document_locataire', lambda id_doc: None)
    reponse = app_test.post(_url('documents.documents_supprimer', id_document='DL-7'), data={'retour': etranger})
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('documents.documents_liste')

@pytest.mark.parametrize('etranger', ETRANGERS)
@pytest.mark.parametrize('refus', ['locataire_introuvable', 'bien_sans_lien', 'liaison_refusee'])
def test_documents_rattacher_refus_2_a_4_etranger_mene_a_la_liste(app_test, documents_brut, monkeypatch, refus, etranger):
    """Documentation retirée de la version publique."""
    import routes.documents as documents_mod
    locataire = None if refus == 'locataire_introuvable' else {
        'id_locataire': 'LOC-FICTIF', 'identite_complete': 'Locataire fictif',
        'id_bien_affecte': 'B-AUTRE' if refus == 'bien_sans_lien' else 'B-FICTIF'}
    monkeypatch.setattr(documents_mod, 'fetchone', lambda *a, **k: locataire)
    monkeypatch.setattr(documents_mod, 'get_biens_par_document', lambda id_document: [{'id_bien': 'B-FICTIF'}])

    def liaison_refusee(*a, **k):
        raise ValueError('liaison refusée (valeur fictive)')
    monkeypatch.setattr(documents_mod, 'valider_liaison_document_locataire', liaison_refusee)
    reponse = app_test.post(_url('documents.documents_rattacher_locataire', id_document='DOC-FICTIF'),
                            data={'id_locataire': 'LOC-FICTIF', 'retour': etranger})
    assert reponse.status_code == 400
    assert _location_entiere(reponse) == _url('documents.documents_liste')

@pytest.mark.parametrize('etranger', ETRANGERS)
def test_documents_archiver_multiple_carte_etranger_mene_a_l_archivage(app_test, documents_brut, monkeypatch, etranger):
    """Documentation retirée de la version publique."""
    import routes.documents as documents_mod
    from db import documents as db_documents
    monkeypatch.setattr(documents_mod, 'est_carte_interne', lambda: True)
    monkeypatch.setattr(db_documents, 'archiver_documents_multiples', lambda ids: len(ids))
    reponse = app_test.post(_url('documents.documents_archiver_multiple'),
                            data={'ids[]': ['DOC-FICTIF'], 'retour': etranger})
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('documents.documents_archivage')

@pytest.mark.parametrize('etranger', ETRANGERS)
def test_documents_retour_navigation_destination_etrangere_mene_a_la_liste(monkeypatch, etranger):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    import routes.documents as documents_mod
    monkeypatch.setattr(documents_mod, 'destination_navigation', lambda defaut: defaut)
    with flask_app_module.app.test_request_context('/'):
        reponse = documents_mod._retour_navigation(etranger)
        assert reponse.status_code == 302
        assert _location_entiere(reponse) == _url('documents.documents_liste')
        assert _location_entiere(documents_mod._retour_navigation('/documents?page=2')) == '/documents?page=2'

@pytest.mark.parametrize('etranger', ETRANGERS)
def test_flux_paiement_flux_introuvable_etranger_mene_a_la_liste(app_test, monkeypatch, etranger):
    """Documentation retirée de la version publique."""
    import services.retour_carte as retour_carte
    monkeypatch.setattr(retour_carte, 'url_retour_carte', lambda *a, **k: etranger)
    reponse = app_test.post(_url('flux.flux_enregistrer_paiement', id_transaction='TR-INCONNUE'))
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('flux.flux_liste')

def test_flux_paiement_chemin_local_de_la_carte_reste_garde(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.retour_carte as retour_carte
    monkeypatch.setattr(retour_carte, 'url_retour_carte', lambda *a, **k: '/cartographie-patrimoine#noeud=bien:B1')
    reponse = app_test.post(_url('flux.flux_enregistrer_paiement', id_transaction='TR-INCONNUE'))
    assert _location_entiere(reponse) == '/cartographie-patrimoine#noeud=bien:B1'

def _adresse_locale_sure(adresse):
    return (adresse.startswith('/') and not adresse.startswith('//') and '\\' not in adresse
            and not any(ord(c) < 32 or ord(c) == 127 for c in adresse))

@pytest.mark.parametrize('brut', ['http://localhost//exemple.org/x', 'http://localhost///exemple.org/x',
                                  'http://localhost/%2F%2Fexemple.org/x', 'http://localhost/%5Cexemple.org/x',
                                  'http://localhost/\t/exemple.org/x', 'http://localhost/\x7f/exemple.org/x'])
def test_carte_interne_url_interne_ne_rend_jamais_une_adresse_sans_hote_local(brut):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from services.carte_interne import url_interne
    with flask_app_module.app.test_request_context('/'):
        resultat = url_interne(brut, {'carte_interne': '1'})
    assert resultat is None or _adresse_locale_sure(resultat), resultat

@pytest.mark.parametrize('chemin', ['/%2Fexemple.org/x', '/%2F%2Fexemple.org/x', '/%5Cexemple.org/x', '/%09/exemple.org/x'])
def test_carte_interne_requete_de_cadre_hostile_ne_donne_pas_de_location_sans_hote_local(app_test, monkeypatch, chemin):
    """Documentation retirée de la version publique."""
    import services.carte_interne as carte_interne
    vus = []
    origine_url_interne = carte_interne.url_interne

    from flask import request as requete_flask

    def espion(brut, contexte):
        resultat = origine_url_interne(brut, contexte)
        vus.append((brut, resultat, requete_flask.url))
        return resultat
    monkeypatch.setattr(carte_interne, 'url_interne', espion)
    reponse = app_test.get(chemin, headers={'Sec-Fetch-Dest': 'iframe', 'Referer': ORIGINE + '/biens?carte_interne=1'})

    assert vus and vus[0][0] == vus[0][2], vus
    assert all(resultat is None or _adresse_locale_sure(resultat) for _, resultat, _ in vus), vus
    if 'Location' in reponse.headers:
        assert _adresse_locale_sure(_location_entiere(reponse)), reponse.headers['Location']

def _source_carte():
    return _source('static', 'js', 'cartographie_patrimoine.js')

def _fonction_js(source, nom):
    trouve = re.search(r'^  function ' + nom + r'\([^\n]*\).*?^  }', source, re.M | re.S)
    assert trouve, nom
    return trouve.group()

def _node(script):
    sortie = subprocess.run([NODE, '-e', script], capture_output=True, encoding='utf-8', timeout=60)
    assert sortie.returncode == 0, sortie.stdout + sortie.stderr
    return json.loads(sortie.stdout)

@sans_node
def test_escape_html_echappe_les_cinq_caracteres_dont_l_apostrophe():
    """Documentation retirée de la version publique."""
    source = _source_carte()
    script = _fonction_js(source, 'escapeHtml') + '\nconsole.log(JSON.stringify([escapeHtml(' + json.dumps('a\'b"c<d>&') \
        + '), escapeHtml(null), escapeHtml(12)]));'
    assert _node(script) == ['a&#39;b&quot;c&lt;d&gt;&amp;', '', '12']

def test_escape_html_est_de_la_forme_que_codeql_reconnait():
    """Documentation retirée de la version publique."""
    corps = _fonction_js(_source_carte(), 'escapeHtml')
    for motif in ("replace(/&/g, '&amp;')", "replace(/</g, '&lt;')", "replace(/>/g, '&gt;')",
                  "replace(/\"/g, '&quot;')", "replace(/'/g, '&#39;')"):
        assert motif in corps, motif
    assert 'replaceAll' not in corps

def _appels_row(source):
    """Documentation retirée de la version publique."""
    resultats = []
    for debut in re.finditer(r'(?<![\w.])row\(', source):
        if source[max(0, debut.start() - 9):debut.start()] == 'function ':
            continue
        i, profondeur, guillemet, virgule = debut.end(), 1, None, None
        while profondeur:
            c = source[i]
            if guillemet:
                if c == '\\':
                    i += 1
                elif c == guillemet:
                    guillemet = None
            elif c in '"\'`':
                guillemet = c
            elif c in '([{':
                profondeur += 1
            elif c in ')]}':
                profondeur -= 1
            elif c == ',' and profondeur == 1 and virgule is None:
                virgule = i
            i += 1
        if virgule is None:
            continue
        resultats.append((re.sub(r'\s+', ' ', source[debut.end():virgule]).strip(),
                          re.sub(r'\s+', ' ', source[virgule + 1:i - 1]).strip()))
    return resultats

HTML_DU_CODE = [

    re.compile(r'^\w+\.flux_a_jour \? STATUTS_FLUX_SOLDES_LABEL : STATUTS_FLUX_NON_LABEL$'),

    re.compile(r'^\w+\.gestion_deleguee \? "Déléguée" \+ \(\w+\.gestionnaire_nom \? " — " \+ escapeHtml\(\w+\.gestionnaire_nom\) : ""\) : "Directe"$'),

    re.compile(r'^\w+\.portail_url \? \'<a href="\' \+ escapeHtml\(\w+\.portail_url\) \+ \'" target="_blank" rel="noopener">Accéder</a>\' : "—"$'),
]

def _entierement_echappee(valeur):
    """Documentation retirée de la version publique."""
    if not valeur.startswith('escapeHtml('):
        return False
    profondeur, guillemet = 0, None
    for i, c in enumerate(valeur[len('escapeHtml'):], start=len('escapeHtml')):
        if guillemet:
            if c == guillemet:
                guillemet = None
        elif c in '"\'`':
            guillemet = c
        elif c == '(':
            profondeur += 1
        elif c == ')':
            profondeur -= 1
            if profondeur == 0:
                return i == len(valeur) - 1
    return False

def test_chaque_appel_row_a_valeur_texte_passe_par_escape_html():
    """Documentation retirée de la version publique."""
    appels = _appels_row(_source_carte())
    assert len(appels) >= 40, 'la lecture des appels row(...) doit en voir une quarantaine'
    fautifs = [(etiquette, valeur) for etiquette, valeur in appels
               if not _entierement_echappee(valeur) and not any(m.match(valeur) for m in HTML_DU_CODE)]
    assert fautifs == []

@sans_node
@pytest.mark.parametrize('piege', ['"><img src=x onerror=alert(1)>', "'><img src=x onerror=alert(1)>"])
def test_row_a_valeur_texte_piegee_n_ouvre_aucune_balise(piege):
    """Documentation retirée de la version publique."""
    source = _source_carte()
    appels = re.findall(r'^[ \t]*html \+= (row\([^\n]*String\([^\n]*\));[ \t]*$', source, re.M)
    assert len(appels) >= 5, appels
    jeton = json.dumps(piege)
    lignes = ['const s = {nb_impayes_annee: ' + jeton + ', annee_reference: 2025};',
              'const b = {nb_documents: ' + jeton + ', nb_flux: ' + jeton + '};',
              'const l = {nb_documents: ' + jeton + '};',
              'const payload = {annee_reference: 2025};', 'const sorties = [];']
    lignes += ["sorties.push((() => { let html = ''; html += " + a + "; return html; })());" for a in appels]
    script = _fonction_js(source, 'escapeHtml') + '\n' + _fonction_js(source, 'row') + '\n' + '\n'.join(lignes) \
        + '\nconsole.log(JSON.stringify(sorties));'
    for html in _node(script):

        assert '<img' not in html
        assert '&lt;img' in html

@sans_node
def test_row_a_valeur_ordinaire_rend_comme_avant():
    """Documentation retirée de la version publique."""
    source = _source_carte()
    script = _fonction_js(source, 'escapeHtml') + '\n' + _fonction_js(source, 'row') \
        + "\nconsole.log(JSON.stringify(row('Flux', escapeHtml(String(3 || 0)))));"
    assert _node(script) == ('<div class="carto-detail-row"><span class="carto-detail-label">Flux</span>'
                             '<span class="carto-detail-value">3</span></div>')

MOIS_FICTIFS = ['2026-01', '2026-02', '2026-03']

@pytest.fixture
def trois_flux(db_test):
    connexion = sqlite3.connect(db_test)
    try:
        for i, mois in enumerate(MOIS_FICTIFS):
            connexion.execute(
                "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                "VALUES (?, ?, 'LOC-FICTIF', 500, 0, 500, 500, ?, 'Soldé', 0)",
                (f'F-FICTIF-{i}', mois, mois + '-05'))
        connexion.commit()
    finally:
        connexion.close()

@pytest.mark.parametrize('ordre', ['DESC LIMIT 0', 'desc limit 0', 'DESC; SELECT 1', 'ASC LIMIT 0'])
@pytest.mark.parametrize('limit', [None, 10])
def test_get_flux_ordre_etranger_rend_toutes_les_lignes_en_desc(trois_flux, ordre, limit):
    """Documentation retirée de la version publique."""
    from db.entites import get_flux
    lignes = get_flux(ordre=ordre, limit=limit)
    assert [ligne['mois_facturation'] for ligne in lignes] == sorted(MOIS_FICTIFS, reverse=True)

@pytest.mark.parametrize('ordre', ['asc', 'ASC', 'Asc'])
def test_get_flux_ordre_asc_est_conserve(trois_flux, ordre):
    """Documentation retirée de la version publique."""
    from db.entites import get_flux
    assert [ligne['mois_facturation'] for ligne in get_flux(ordre=ordre)] == MOIS_FICTIFS

def test_get_flux_ordre_par_defaut_et_tri_hors_liste(trois_flux):
    """Documentation retirée de la version publique."""
    from db.entites import get_flux
    assert [ligne['mois_facturation'] for ligne in get_flux()] == sorted(MOIS_FICTIFS, reverse=True)
    assert [ligne['mois_facturation'] for ligne in get_flux(tri='1; DROP TABLE flux_financiers', ordre='ASC')] == MOIS_FICTIFS

def test_get_flux_ordre_est_une_constante_dans_le_texte():
    """Documentation retirée de la version publique."""
    source = _source('db', 'entites.py')
    corps = source[source.index('def get_flux('):source.index('def get_flux_synthese(')]
    assert "ordre = 'ASC' if str(ordre).upper() == 'ASC' else 'DESC'" in corps
