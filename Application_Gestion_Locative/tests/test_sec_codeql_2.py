"""Documentation retirée de la version publique."""
import json
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
DOSSIER_APP = os.path.dirname(DOSSIER_TESTS)
HARNAIS_JS = os.path.join(DOSSIER_TESTS, 'sec_codeql_a_js_harness.js')
NODE = shutil.which('node')
sans_node = pytest.mark.skipif(NODE is None, reason="node absent : le niveau « JS exécuté » est ignoré")

def _script_sans_jinja(nom):
    """Documentation retirée de la version publique."""
    with open(os.path.join(DOSSIER_APP, 'templates', nom), encoding='utf-8') as f:
        source = f.read()
    debut = source.index('{% block scripts %}')
    debut = source.index('<script>', debut) + len('<script>')
    fin = source.index('</script>', debut)
    script = re.sub(r'\{%.*?%\}', '', source[debut:fin], flags=re.S)
    return re.sub(r'\{\{.*?\}\}', 'X', script, flags=re.S)

def _html_avec_jeton(tmp_path, jeton):
    """Documentation retirée de la version publique."""
    script = tmp_path / 'regularisation.script.js'
    script.write_text(_script_sans_jinja('regularisation_rapprochement.html'), encoding='utf-8', newline='\n')
    fichier = tmp_path / 'candidats.json'
    fichier.write_text(json.dumps([{'type_flux': 'releve_bancaire', 'id_flux': 'BK-FICTIF-1', 'libelle': 'Loyer fictif',
                                    'montant_centimes': 65000, 'score': 92}]), encoding='utf-8')
    environnement = dict(os.environ, JETON_CSRF_FICTIF=jeton)
    sortie = subprocess.run([NODE, HARNAIS_JS, str(script), str(fichier)], capture_output=True, encoding='utf-8',
                            timeout=60, env=environnement)
    assert sortie.returncode == 0, sortie.stdout + sortie.stderr
    return json.loads(sortie.stdout)['html']

@sans_node
def test_jeton_csrf_pose_dans_le_tableau_est_echappe(tmp_path):
    """Documentation retirée de la version publique."""
    html = _html_avec_jeton(tmp_path, 'jeton"fictif<x')
    assert 'name="csrf_token" value="jeton&quot;fictif&lt;x"' in html
    assert 'jeton"fictif' not in html and 'fictif<x' not in html
    assert len(re.findall(r'<input type="hidden"', html)) == 6, "le jeton n'a ajouté aucun champ"
    assert re.search(r'<input type="hidden" name="csrf_token" value="([^"<>]*)">', html)

@sans_node
@pytest.mark.parametrize('jeton', ['"><img src=x onerror=alert(1)>', "a'b&c>d", 'jeton"fictif<x'])
def test_jeton_csrf_piege_n_ouvre_ni_attribut_ni_balise(tmp_path, jeton):
    """Documentation retirée de la version publique."""
    html = _html_avec_jeton(tmp_path, jeton)
    assert '<img' not in html
    assert 'onerror=' not in html.replace('onerror=alert(1)&gt;', '')
    correspondance = re.search(r'<input type="hidden" name="csrf_token" value="([^"<>]*)">', html)
    assert correspondance, 'la valeur du jeton doit tenir dans son attribut, sans guillemet ni chevron'
    assert len(re.findall(r'<input type="hidden"', html)) == 6

@sans_node
def test_jeton_csrf_ordinaire_est_rendu_tel_quel(tmp_path):
    """Documentation retirée de la version publique."""
    html = _html_avec_jeton(tmp_path, 'JetonOrdinaire0123-_')
    assert 'name="csrf_token" value="JetonOrdinaire0123-_"' in html

def test_jeton_csrf_getcsrf_n_est_insere_que_par_l_echappeur():
    """Documentation retirée de la version publique."""
    with open(os.path.join(DOSSIER_APP, 'templates', 'regularisation_rapprochement.html'), encoding='utf-8') as f:
        source = f.read()
    assert '${getCsrf()}' not in source
    assert source.count('${echapperHtmlRegul(getCsrf())}') == 1

ORIGINE = 'http://localhost'

def _url(endpoint, **valeurs):
    import app as flask_app_module
    from flask import url_for
    with flask_app_module.app.test_request_context('/'):
        return url_for(endpoint, **valeurs)

def _location_entiere(reponse):
    """Documentation retirée de la version publique."""
    location = reponse.headers['Location']
    return location[len(ORIGINE):] if location.startswith(ORIGINE) else location

def _rediriger(cible, defaut='/defaut-fictif'):
    import app as flask_app_module
    from services.navigation_unifiee import rediriger_localement
    with flask_app_module.app.test_request_context('/'):
        reponse = rediriger_localement(cible, defaut)
        return reponse.status_code, _location_entiere(reponse)

@pytest.mark.parametrize('cible', ['//exemple.org/x', '/\\/exemple.org/x', '//\\exemple.org/x', 'http://exemple.org/',
                                   'https://exemple.org', 'https:', 'javascript:alert(1)'])
def test_aide_adresse_etrangere_mene_au_defaut(cible):
    """Documentation retirée de la version publique."""
    assert _rediriger(cible) == (302, '/defaut-fictif')

@pytest.mark.parametrize('cible', ['///exemple.org/x', '/\t/exemple.org/x', ' //exemple.org/x', '/\n/exemple.org', None, '',
                                   'exemple.org/x', '/\x0b/exemple.org/x', '/\x7f/exemple.org/x', '/\x00/exemple.org/x',
                                   '/\x1f/exemple.org/x'])
def test_aide_seule_valeur_masquee_vide_ou_de_controle_mene_au_defaut(cible):
    """Documentation retirée de la version publique."""
    assert _rediriger(cible) == (302, '/defaut-fictif')

def test_aide_retire_les_antislashs_avant_de_juger():
    """Documentation retirée de la version publique."""
    statut, location = _rediriger('/\\exemple.org/x')
    assert statut == 302
    assert '\\' not in location
    assert location == '/exemple.org/x'

@pytest.mark.parametrize('cible', ['/journal?page=2', '/dashboard-fictif', '/biens?a=1&b=2#ancre',
                                   '/biens/é b?onglet=2#bail'])
def test_aide_chemin_local_est_garde(cible):
    """Documentation retirée de la version publique."""
    assert _rediriger(cible) == (302, cible)

def test_aide_porte_la_garde_et_l_appel_a_redirect_dans_la_meme_fonction():
    """Documentation retirée de la version publique."""
    import inspect
    from services import navigation_unifiee
    source = inspect.getsource(navigation_unifiee.rediriger_localement)
    assert "replace('\\\\', '')" in source
    assert 'urlparse(cible).netloc' in source and 'urlparse(cible).scheme' in source
    assert 'return redirect(cible)' in source and 'return redirect(defaut)' in source

def _poster(app_test, cas, valeur):
    """Documentation retirée de la version publique."""
    if cas in ('niveau', 'densite'):
        endpoint = 'parametres.basculer_niveau_affichage' if cas == 'niveau' else 'parametres.basculer_densite_carte'
        return app_test.post(_url(endpoint), headers={'Referer': valeur})
    donnees = {'next': valeur}
    if cas == 'journal-confirme':
        donnees['confirmation_retour_mode_suivi'] = '1'
    return app_test.post(_url('parametres.journal_retour_mode_suivi', id_action=999999), data=donnees)

DEFAUT_DE = {'niveau': 'dashboard.index', 'densite': 'dashboard.index',
             'journal-refuse': 'parametres.journal_audit_page', 'journal-confirme': 'parametres.journal_audit_page'}

CAS = list(DEFAUT_DE)

@pytest.mark.parametrize('cas', CAS)
@pytest.mark.parametrize('etranger', ['//exemple.org/x', 'http://exemple.org/', 'https:'])
def test_routes_valeur_etrangere_mene_au_defaut_entier(app_test, cas, etranger):
    """Documentation retirée de la version publique."""
    reponse = _poster(app_test, cas, etranger)
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url(DEFAUT_DE[cas])

@pytest.mark.parametrize('cas', CAS)
def test_routes_chemin_local_reste_garde(app_test, cas):
    """Documentation retirée de la version publique."""
    page = _url('parametres.journal_audit_page') + '?page=2'
    valeur = ORIGINE + page if cas in ('niveau', 'densite') else page
    reponse = _poster(app_test, cas, valeur)
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == page

VALEURS_MASQUEES = ['///exemple.org/x', '/\t/exemple.org/x', '%2F%2Fexemple.org']

@pytest.mark.parametrize('cas', ['niveau', 'densite'])
@pytest.mark.parametrize('valeur', VALEURS_MASQUEES)
@pytest.mark.parametrize('prefixe', ['', ORIGINE])
def test_bascules_valeur_masquee_en_referent_mene_au_defaut_entier(app_test, cas, valeur, prefixe):
    """Documentation retirée de la version publique."""
    reponse = _poster(app_test, cas, prefixe + valeur)
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('dashboard.index')

@pytest.mark.parametrize('cas', ['journal-refuse', 'journal-confirme'])
@pytest.mark.parametrize('valeur', VALEURS_MASQUEES)
def test_journal_valeur_masquee_en_next_mene_au_journal_entier(app_test, cas, valeur):
    """Documentation retirée de la version publique."""
    reponse = _poster(app_test, cas, valeur)
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url('parametres.journal_audit_page')

@pytest.mark.parametrize('cas', CAS)
@pytest.mark.parametrize('etranger', ['//exemple.org/x', '///exemple.org/x', '/\t/exemple.org/x'])
def test_routes_l_aide_garde_seule_quand_url_locale_est_neutralisee(app_test, monkeypatch, cas, etranger):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres_mod
    monkeypatch.setattr(parametres_mod, '_url_locale', lambda valeur: valeur)
    valeur = ORIGINE + etranger if cas in ('niveau', 'densite') else etranger
    reponse = _poster(app_test, cas, valeur)
    assert reponse.status_code == 302
    assert _location_entiere(reponse) == _url(DEFAUT_DE[cas])

@pytest.mark.parametrize('cas', CAS)
def test_routes_appellent_l_aide_avec_le_bon_defaut(app_test, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres_mod
    original = parametres_mod.rediriger_localement
    appels = []

    def _espion(cible, defaut):
        appels.append((cible, defaut))
        return original(cible, defaut)

    monkeypatch.setattr(parametres_mod, 'rediriger_localement', _espion)
    page = _url('parametres.journal_audit_page') + '?page=2'
    valeur = ORIGINE + page if cas in ('niveau', 'densite') else page
    reponse = _poster(app_test, cas, valeur)
    assert reponse.status_code == 302
    assert len(appels) == 1, "le puits doit passer par l'aide, une seule fois"
    assert appels[0][1] == _url(DEFAUT_DE[cas])

@pytest.fixture
def racines(tmp_path):
    """Documentation retirée de la version publique."""
    racine = tmp_path / 'sandbox' / 'racine'
    voisin = tmp_path / 'sandbox' / 'racine_autre'
    racine.mkdir(parents=True)
    voisin.mkdir()
    return racine, voisin

@pytest.mark.parametrize('sous_chemin', ['doc.txt', ''])
def test_confinement_dossier_voisin_au_prefixe_partage_est_refuse(racines, sous_chemin):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    racine, voisin = racines
    cible = str(voisin / sous_chemin) if sous_chemin else str(voisin)
    with pytest.raises(ValueError):
        chemin_document_confine(cible, racine=str(racine), autoriser_absolu=True)

def test_confinement_sous_dossier_est_accepte(racines):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    racine, _ = racines
    (racine / 'sous').mkdir()
    attendu = os.path.realpath(str(racine / 'sous' / 'doc.txt'))
    assert chemin_document_confine('sous/doc.txt', racine=str(racine)) == attendu
    assert chemin_document_confine(str(racine / 'sous' / 'doc.txt'), racine=str(racine), autoriser_absolu=True) == attendu

def test_confinement_la_racine_elle_meme_reste_refusee(racines):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    racine, _ = racines
    with pytest.raises(ValueError):
        chemin_document_confine(str(racine), racine=str(racine), autoriser_absolu=True)

@pytest.mark.skipif(sys.platform != 'win32', reason="la casse du disque n'est ignorée que par Windows")
def test_confinement_racine_en_minuscules_accepte_un_sous_dossier(racines):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    racine, _ = racines
    (racine / 'sous').mkdir()
    attendu = os.path.realpath(str(racine / 'sous' / 'doc.txt'))
    assert chemin_document_confine('sous/doc.txt', racine=str(racine).lower()) == attendu

class _FichierFictif:
    def __init__(self, nom, contenu=b'contenu fictif'):
        self.filename = nom
        self._contenu = contenu

    def save(self, destination):
        destination.write(self._contenu)

class _FichiersFictifs:
    def __init__(self, *fichiers):
        self._fichiers = list(fichiers)

    def getlist(self, nom):
        return list(self._fichiers) if nom == 'justificatifs' else []

def _tout_ce_qui_existe(dossier):
    return sorted(os.path.relpath(os.path.join(r, n), dossier) for r, ds, fs in os.walk(dossier) for n in ds + fs)

@pytest.fixture
def flux_isole(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.flux as flux_mod
    racine = tmp_path / 'sandbox' / 'flux'
    racine.mkdir(parents=True)
    monkeypatch.setattr(flux_mod, 'UPLOAD_DIR_FLUX', os.path.realpath(str(racine)))
    appels = []
    monkeypatch.setattr(flux_mod, 'ajouter_document_flux', lambda **kw: appels.append(kw))
    return flux_mod, racine, tmp_path / 'sandbox', appels

def _sauvegarder(flux_mod, id_transaction):
    import app as flask_app_module
    from flask import get_flashed_messages
    with flask_app_module.app.test_request_context('/'):
        flux_mod._sauvegarder_justificatifs_flux(id_transaction, _FichiersFictifs(_FichierFictif('justificatif_fictif.txt')))
        return get_flashed_messages(with_categories=True)

def test_flux_garde_sur_dossier_refuse_un_dossier_voisin(flux_isole, monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    flux_mod, racine, bac, appels = flux_isole
    voisin = os.path.realpath(str(bac / 'flux_autre' / 'FLX-TEST-0002'))
    monkeypatch.setattr(helpers, 'chemin_document_confine', lambda *args, **kwargs: voisin)
    avant = _tout_ce_qui_existe(bac)
    messages = _sauvegarder(flux_mod, 'FLX-TEST-0002')
    assert _tout_ce_qui_existe(bac) == avant, 'rien ne doit être écrit ni créé, ni sous la racine ni chez le voisin'
    assert not os.path.exists(voisin)
    assert appels == []
    texte = ' '.join(m for _, m in messages)
    assert "justificatifs n'ont pas été enregistrés" in texte
    assert 'mène hors du dossier des justificatifs' in texte
    assert any(categorie == 'warning' for categorie, _ in messages)

def test_flux_dossier_ordinaire_reste_ecrit_sous_la_racine(flux_isole):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    messages = _sauvegarder(flux_mod, 'FLX-TEST-0003')
    assert len(os.listdir(racine / 'FLX-TEST-0003')) == 1
    assert len(appels) == 1 and messages == []
