"""Documentation retirée de la version publique."""
import io
import json
import os
import re
import shutil
import sqlite3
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

PIEGE_IMG = '<img src=x onerror=alert(1)>'
PIEGE_ATTRIBUT = '"><img src=x onerror=alert(1)>'

def _gabarit(nom):
    with open(os.path.join(DOSSIER_APP, 'templates', nom), encoding='utf-8') as f:
        return f.read()

def test_modele_piege_n_est_pas_rendu():
    """Documentation retirée de la version publique."""
    from db.documents import _rendre_textes
    sujet, corps, problemes = _rendre_textes('Bonjour', "{{ ''.__class__.__mro__ }}", {}, set())
    assert (sujet, corps) == ('', '')
    assert any(p['nature'] == 'rendu' for p in problemes)
    assert '<class' not in (sujet + corps)

def test_modele_ordinaire_rend_comme_avant():
    """Documentation retirée de la version publique."""
    from db.documents import _rendre_textes
    contexte = {'nom': 'Locataire Alphatest', 'montant': '650,00', 'retard': True}
    sujet, corps, problemes = _rendre_textes(
        'Quittance de {{ nom }}',
        "Bonjour {{ nom|upper }}, loyer de {{ montant }} €.{% if retard %} Merci de régler.{% endif %}",
        contexte, set(contexte))
    assert problemes == []
    assert sujet == 'Quittance de Locataire Alphatest'
    assert corps == 'Bonjour LOCATAIRE ALPHATEST, loyer de 650,00 €. Merci de régler.'

def test_analyse_et_rendu_n_utilisent_pas_l_environnement_ordinaire(monkeypatch):
    """Documentation retirée de la version publique."""
    import jinja2
    from db.documents import _rendre_textes, analyser_modele_email

    def _interdit(*args, **kwargs):
        raise AssertionError('Environment ordinaire construit : le bac à sable est obligatoire')

    monkeypatch.setattr(jinja2, 'Environment', _interdit)
    assert analyser_modele_email('Sujet', 'Corps {{ x }}', {'x'}) == []
    assert _rendre_textes('Sujet', 'Corps {{ x }}', {'x': '1'}, {'x'})[1] == 'Corps 1'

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

def _sauvegarder(flux_mod, id_transaction, nom_fichier='justificatif_fictif.txt'):
    import app as flask_app_module
    from flask import get_flashed_messages
    with flask_app_module.app.test_request_context('/'):
        flux_mod._sauvegarder_justificatifs_flux(id_transaction, _FichiersFictifs(_FichierFictif(nom_fichier)))
        return get_flashed_messages(with_categories=True)

def _tout_ce_qui_existe(dossier):
    return sorted(os.path.relpath(os.path.join(r, n), dossier)
                  for r, ds, fs in os.walk(dossier) for n in ds + fs)

def test_flux_identifiant_ordinaire_ecrit_sous_la_racine(flux_isole):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    messages = _sauvegarder(flux_mod, 'FLX-TEST-0001')
    fichiers = os.listdir(racine / 'FLX-TEST-0001')
    assert len(fichiers) == 1 and fichiers[0].endswith('_justificatif_fictif.txt')
    assert len(appels) == 1 and appels[0]['id_transaction'] == 'FLX-TEST-0001'
    assert os.path.realpath(appels[0]['chemin_fichier']) == os.path.realpath(str(racine / 'FLX-TEST-0001' / fichiers[0]))
    assert messages == []

@pytest.mark.parametrize('identifiant', ['', '..', '../essai_sortie', '..\\essai_sortie', 'a/b', 'a\\b', 'x:y',
                                           'a\x01b', 'a..b'])
def test_flux_identifiant_mal_forme_refuse_sans_rien_creer(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    avant = _tout_ce_qui_existe(bac)
    messages = _sauvegarder(flux_mod, identifiant)
    assert _tout_ce_qui_existe(bac) == avant, 'rien ne doit être écrit ni créé'
    assert appels == []
    assert not os.path.exists(os.path.join(os.path.dirname(str(bac)), 'essai_sortie'))
    texte = ' '.join(m for _, m in messages)
    assert "justificatifs n'ont pas été enregistrés" in texte
    assert any(categorie == 'warning' for categorie, _ in messages)

@pytest.mark.parametrize('identifiant', ['abc.', 'abc '])
def test_flux_chemin_resolu_refuse_par_le_confinement(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    avant = _tout_ce_qui_existe(bac)
    messages = _sauvegarder(flux_mod, identifiant)
    assert _tout_ce_qui_existe(bac) == avant
    assert appels == []
    assert "justificatifs n'ont pas été enregistrés" in ' '.join(m for _, m in messages)

def test_flux_dossier_qui_sort_de_la_racine_par_un_lien_est_refuse(flux_isole, tmp_path):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    dehors = tmp_path / 'dehors'
    dehors.mkdir()
    lien = racine / 'LIEN-FICTIF'
    try:
        os.symlink(str(dehors), str(lien), target_is_directory=True)
    except (OSError, NotImplementedError, AttributeError):
        if sys.platform != 'win32':
            pytest.skip('lien symbolique impossible')
        resultat = subprocess.run(['cmd', '/c', 'mklink', '/J', str(lien), str(dehors)],
                                  capture_output=True, text=True)
        if resultat.returncode != 0:
            pytest.skip('ni lien symbolique ni jonction possibles ici')
    messages = _sauvegarder(flux_mod, 'LIEN-FICTIF')
    assert os.listdir(dehors) == [], "rien ne doit être écrit hors de la racine"
    assert appels == []
    assert "justificatifs n'ont pas été enregistrés" in ' '.join(m for _, m in messages)

REFERENTS_REFUSES = ['//exemple.org/x', '/\\exemple.org', 'http://exemple.org/', 'http://exemple.org/journal',
                     'http://localhost/\\exemple.org', 'https://localhost.exemple.org/journal']

def _url(endpoint, **valeurs):
    import app as flask_app_module
    from flask import url_for
    with flask_app_module.app.test_request_context('/'):
        return url_for(endpoint, **valeurs)

def _chemin_de(reponse):
    cible = urlsplit(reponse.headers['Location'])
    return cible.path + ('?' + cible.query if cible.query else '')

@pytest.mark.parametrize('endpoint', ['parametres.basculer_niveau_affichage', 'parametres.basculer_densite_carte'])
@pytest.mark.parametrize('referent', REFERENTS_REFUSES)
def test_bascule_affichage_referent_etranger_mene_au_defaut(app_test, endpoint, referent):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url(endpoint), headers={'Referer': referent})
    assert reponse.status_code == 302
    assert _chemin_de(reponse) == _url('dashboard.index')

@pytest.mark.parametrize('endpoint', ['parametres.basculer_niveau_affichage', 'parametres.basculer_densite_carte'])
def test_bascule_affichage_ramene_a_la_page_d_origine(app_test, endpoint):
    """Documentation retirée de la version publique."""
    page = _url('parametres.journal_audit_page') + '?page=2'
    reponse = app_test.post(_url(endpoint), headers={'Referer': 'http://localhost' + page})
    assert reponse.status_code == 302
    assert _chemin_de(reponse) == page

def test_bascule_affichage_sans_referent_mene_au_defaut(app_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url('parametres.basculer_niveau_affichage'))
    assert _chemin_de(reponse) == _url('dashboard.index')

@pytest.mark.parametrize('suivant', ['//exemple.org/x', '/\\exemple.org', 'http://exemple.org/'])
def test_retour_journal_next_etranger_mene_au_journal(app_test, suivant):
    """Documentation retirée de la version publique."""
    url = _url('parametres.journal_retour_mode_suivi', id_action=1)
    reponse = app_test.post(url, data={'next': suivant})
    assert reponse.status_code == 302
    assert _chemin_de(reponse) == _url('parametres.journal_audit_page')

def test_retour_journal_next_local_est_conserve(app_test):
    """Documentation retirée de la version publique."""
    local = _url('dashboard.index') + '?periode=2026'
    url = _url('parametres.journal_retour_mode_suivi', id_action=1)
    reponse = app_test.post(url, data={'next': local})
    assert _chemin_de(reponse) == local

@pytest.mark.parametrize('suivant', ['//exemple.org/x', '/\\exemple.org', 'http://exemple.org/'])
def test_safe_next_url_refuse_les_adresses_etrangeres(suivant):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from services.mode_suivi_retour import _safe_next_url
    with flask_app_module.app.test_request_context('/'):
        assert _safe_next_url(suivant) == '/journal'
        assert _safe_next_url(suivant, defaut='/autre') == '/autre'

def test_safe_next_url_garde_une_page_locale():
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from services.mode_suivi_retour import _safe_next_url
    local = _url('dashboard.index') + '?periode=2026'
    with flask_app_module.app.test_request_context('/'):
        assert _safe_next_url(local) == local

def _location_entiere(reponse, origine):
    """Documentation retirée de la version publique."""
    location = reponse.headers['Location']
    return location[len(origine):] if location.startswith(origine) else location

def test_bascule_densite_ramene_a_une_page_qui_n_est_pas_l_accueil(app_test):
    """Documentation retirée de la version publique."""
    page = _url('parametres.journal_audit_page')
    assert page != _url('dashboard.index')
    reponse = app_test.post(_url('parametres.basculer_densite_carte'), headers={'Referer': 'http://localhost' + page})
    assert reponse.status_code == 302
    assert _location_entiere(reponse, 'http://localhost') == page

@pytest.mark.parametrize('endpoint', ['parametres.basculer_niveau_affichage', 'parametres.basculer_densite_carte'])
@pytest.mark.parametrize('port_referent, attendu_est_la_page', [(5000, True), (6000, False)])
def test_bascule_affichage_compare_aussi_le_port(app_test, endpoint, port_referent, attendu_est_la_page):
    """Documentation retirée de la version publique."""
    base = 'http://127.0.0.1:5000'
    page = _url('parametres.journal_audit_page')
    reponse = app_test.post(_url(endpoint), base_url=base,
                            headers={'Referer': f'http://127.0.0.1:{port_referent}' + page})
    assert reponse.status_code == 302
    assert _location_entiere(reponse, base) == (page if attendu_est_la_page else '/')

@pytest.mark.parametrize('endpoint', ['parametres.basculer_niveau_affichage', 'parametres.basculer_densite_carte'])
@pytest.mark.parametrize('referent', ['http://localhost//exemple.org/x', 'http://localhost/\\exemple.org/x'])
def test_bascule_affichage_chemin_du_meme_hote_qui_vise_un_autre_hote_mene_a_l_accueil(app_test, endpoint, referent):
    """Documentation retirée de la version publique."""
    reponse = app_test.post(_url(endpoint), headers={'Referer': referent})
    assert reponse.status_code == 302
    assert _location_entiere(reponse, 'http://localhost') == '/'

@pytest.mark.parametrize('nom', ['rapprochement.html', 'rapprochement_recapitulatif.html'])
def test_champs_caches_du_rapprochement_crees_par_le_dom(nom):
    """Documentation retirée de la version publique."""
    source = _gabarit(nom)
    assert not re.search(r'form\.innerHTML\s*=', source), 'form.innerHTML = … : champ construit avec une valeur de la page'
    assert re.search(r"\.value\s*=\s*idTrans\b", source), "l'identifiant doit être posé par input.value"
    assert re.search(r"\.name\s*=\s*'id_transaction'", source)
    assert 'csrf_token' in source

def test_comptabilite_socle_liste_des_changements_par_textcontent():
    """Documentation retirée de la version publique."""
    source = _gabarit('comptabilite_socle.html')
    debut = source.index('function ajouterSiChange')
    fin = source.index("ajouterSiChange('Statut'")
    corps = source[debut:fin]
    assert 'innerHTML' not in corps
    assert 'textContent' in corps or 'createTextNode' in corps

def test_regularisation_tableau_des_candidats_est_echappe_en_statique():
    """Documentation retirée de la version publique."""
    source = _gabarit('regularisation_rapprochement.html')
    assert not re.search(r'\$\{\s*\(?\s*c\.(libelle|id_flux|type_flux|montant_centimes|score)\b', source)
    assert not re.search(r'\$\{\s*libelleTypeFlux\(', source)
    assert 'echapperHtmlRegul(' in source

def test_generique_gardien_le_libelle_reste_echappe():
    """Documentation retirée de la version publique."""
    source = _gabarit('rapprochement_generique.html')
    assert re.search(r"\$\{echapperP5_07l\(\(c\.libelle \|\| '—'\)\.substring\(0, 60\)\)\}", source)
    assert re.search(r'value="\$\{echapperP5_07l\(c\.id_flux\)\}"', source)
    assert not re.search(r'\$\{\s*\(?\s*c\.libelle', source)

def _script_sans_jinja(nom):
    """Documentation retirée de la version publique."""
    source = _gabarit(nom)
    debut = source.index('{% block scripts %}')
    debut = source.index('<script>', debut) + len('<script>')
    fin = source.index('</script>', debut)
    script = source[debut:fin]
    script = re.sub(r'\{%.*?%\}', '', script, flags=re.S)
    return re.sub(r'\{\{.*?\}\}', 'X', script, flags=re.S)

def _executer_tableau_regularisation(tmp_path, candidats):
    script = tmp_path / 'regularisation.script.js'
    script.write_text(_script_sans_jinja('regularisation_rapprochement.html'), encoding='utf-8', newline='\n')
    fichier = tmp_path / 'candidats.json'
    fichier.write_text(json.dumps(candidats), encoding='utf-8')
    sortie = subprocess.run([NODE, HARNAIS_JS, str(script), str(fichier)], capture_output=True, encoding='utf-8', timeout=60)
    assert sortie.returncode == 0, sortie.stdout + sortie.stderr
    return json.loads(sortie.stdout)['html']

@sans_node
def test_regularisation_candidat_ordinaire_s_affiche_comme_avant(tmp_path):
    """Documentation retirée de la version publique."""
    html = _executer_tableau_regularisation(tmp_path, [
        {'type_flux': 'releve_bancaire', 'id_flux': 'BK-FICTIF-1', 'libelle': 'Loyer mars fictif',
         'montant_centimes': 65000, 'score': 92}])
    assert 'Relevé bancaire' in html and 'Loyer mars fictif' in html
    assert '650.00' in html and '>92<' in html
    assert 'name="id_flux" value="BK-FICTIF-1"' in html
    assert 'name="montant_centimes" value="65000"' in html
    assert 'name="score_confiance" value="92"' in html

@sans_node
def test_regularisation_libelle_et_identifiants_pieges_restent_du_texte(tmp_path):
    """Documentation retirée de la version publique."""
    html = _executer_tableau_regularisation(tmp_path, [
        {'type_flux': 'depense', 'id_flux': 'x" onfocus="alert(1)', 'libelle': PIEGE_ATTRIBUT,
         'montant_centimes': 1000, 'score': 80},
        {'type_flux': PIEGE_IMG, 'id_flux': PIEGE_IMG, 'libelle': PIEGE_IMG, 'montant_centimes': 1000, 'score': 75}])
    assert '<img' not in html
    assert '&lt;img src=x onerror=alert(1)&gt;' in html
    assert '&quot;&gt;&lt;img' in html
    assert '" onfocus="' not in html

@sans_node
def test_import_d_un_releve_piege_s_affiche_comme_texte_a_la_regularisation(app_test, db_test, tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    con = sqlite3.connect(db_test)
    con.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-SECA', 'SCI Fictive Alpha', 0)")
    con.commit()
    con.close()
    contenu = 'Date;Libellé;Montant\n2026-03-05;' + PIEGE_IMG + ';650,00\n'
    reponse = app_test.post('/rapprochement/upload', data={
        'id_societe': 'SOC-SECA', 'importer_tout_historique': '1',
        'fichier': (io.BytesIO(contenu.encode('utf-8')), 'releve_fictif.csv')}, content_type='multipart/form-data')
    assert reponse.status_code in (200, 302)
    con = sqlite3.connect(db_test)
    lignes = con.execute("SELECT libelle FROM releve_bancaire WHERE id_societe = 'SOC-SECA'").fetchall()
    con.close()
    assert [l[0] for l in lignes] == [PIEGE_IMG], "l'import doit garder le libellé tel quel (c'est l'écran qui échappe)"

    import db.rapprochement_regularisation as regul
    monkeypatch.setattr(regul, 'calculer_score', lambda *a, **k: 100)
    candidats = regul._scanner_source('releve_bancaire', {'id_reg': 'REG-FICTIVE'}, set())
    for c in candidats:
        c.pop('flux', None)
    assert [c['libelle'] for c in candidats] == [PIEGE_IMG]

    html = _executer_tableau_regularisation(tmp_path, candidats)
    assert '<img' not in html
    assert '&lt;img src=x onerror=alert(1)&gt;' in html

HOTES_ETRANGERS = ['http://evil.example', 'http://evil.example:5000', 'http://localhost.evil.example:5000',
                   'http://127.0.0.1.evil.example', 'http://192.168.1.20:5000', 'http://[::2]:5000']
HOTES_LOCAUX = ['http://127.0.0.1:5000', 'http://127.0.0.1', 'http://localhost:5000', 'http://localhost',
                'http://LOCALHOST:5000', 'http://[::1]:5000']

@pytest.fixture
def base_non_touchee(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    appels = []
    monkeypatch.setattr(flask_app_module, '_db_initialized', False)
    monkeypatch.setattr(flask_app_module, '_sauvegarde_quotidienne_avant_init', lambda: appels.append('sauvegarde'))
    monkeypatch.setattr(flask_app_module, 'init_db', lambda: appels.append('init_db'))
    return appels

@pytest.mark.parametrize('base', HOTES_ETRANGERS)
def test_hote_etranger_refuse_en_get_et_en_post_sans_toucher_a_la_base(app_test, base_non_touchee, monkeypatch, base):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    for methode in ('get', 'post'):
        monkeypatch.setattr(flask_app_module, '_db_initialized', False)
        reponse = getattr(app_test, methode)('/', base_url=base)
        assert reponse.status_code == 400, f'{methode} {base}'
    assert base_non_touchee == []

@pytest.mark.parametrize('base', HOTES_LOCAUX)
def test_hote_local_passe_la_garde(app_test, base_non_touchee, monkeypatch, base):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    monkeypatch.setattr(flask_app_module, '_db_initialized', False)
    reponse = app_test.get('/', base_url=base)
    assert reponse.status_code != 400, base
    assert base_non_touchee, 'la requête doit atteindre le traitement habituel'

def test_client_de_test_par_defaut_reste_fonctionnel(app_test):
    """Documentation retirée de la version publique."""
    assert app_test.get('/').status_code != 400

def _fonction_du_gabarit(nom_gabarit, nom_fonction):
    """Documentation retirée de la version publique."""
    source = _gabarit(nom_gabarit)
    debut = source.index('function ' + nom_fonction + '(')
    return source[debut:source.index('\n}', debut) + 2]

def _section(source, debut, fin):
    depart = source.index(debut)
    return source[depart:source.index(fin, depart)]

@sans_node
def test_echapper_p5_07l_reelle_echappe_les_guillemets_d_un_attribut(tmp_path):
    """Documentation retirée de la version publique."""
    script = tmp_path / 'echapper.js'
    script.write_text(_fonction_du_gabarit('rapprochement_generique.html', 'echapperP5_07l'),
                      encoding='utf-8', newline='\n')
    cas = tmp_path / 'cas.json'
    cas.write_text(json.dumps({'nom': 'echapperP5_07l', 'entrees': [
        'x" onfocus="alert(1)', "x' onfocus='alert(1)", PIEGE_IMG, 'Loyer mars 2026 – Élodie-Anne Fictive, n° 12 (appt.)',
        None]}), encoding='utf-8')
    sortie = subprocess.run([NODE, HARNAIS_JS, str(script), str(cas), 'fonction'],
                            capture_output=True, encoding='utf-8', timeout=60)
    assert sortie.returncode == 0, sortie.stdout + sortie.stderr
    double, simple, balise, ordinaire, vide = json.loads(sortie.stdout)['sorties']
    html = '<input type="hidden" name="id_flux" value="%s"><input type="hidden" name="b" value=\'%s\'>' % (double, simple)
    assert '" onfocus="' not in html and "' onfocus='" not in html
    assert '&quot;' in double and '&#39;' in simple
    assert '<img' not in balise and '&lt;img' in balise
    assert ordinaire == 'Loyer mars 2026 – Élodie-Anne Fictive, n° 12 (appt.)', 'une valeur ordinaire sort identique'
    assert vide == ''

def test_rapprochement_tableau_choisir_un_flux_est_echappe():
    """Documentation retirée de la version publique."""
    source = _gabarit('rapprochement.html')
    corps = _section(source, 'tr.innerHTML =', "tr.addEventListener('click'")
    assert not re.search(r'\+\s*\(f\.(loc|bien|mois|statut)\s*\|\|', corps)
    for champ in ('loc', 'bien', 'mois', 'statut'):
        assert 'echapperHtmlRapp(f.%s ||' % champ in corps
    assert 'function echapperHtmlRapp(' in source

def test_rapprochement_cartes_de_suggestions_sont_echappees():
    """Documentation retirée de la version publique."""
    source = _gabarit('rapprochement.html')
    corps = _section(source, 'card.innerHTML =', 'resultsDiv.appendChild(card)')
    assert not re.search(r'\+\s*\(s\.(locataire|mois|raison)\s*\|\|', corps)
    assert 'data-id-transaction="\' + s.id_transaction' not in corps
    assert "s.score + '%'" not in corps
    for attendu in ('echapperHtmlRapp(s.locataire', 'echapperHtmlRapp(s.mois', 'echapperHtmlRapp(s.raison',
                    'echapperHtmlRapp(s.id_transaction)', "data-label=\"' + echapperHtmlRapp(", 'parseInt(s.score, 10)'):
        assert attendu in corps, attendu

def test_rapprochement_recapitulatif_cartes_de_suggestions_sont_echappees():
    """Documentation retirée de la version publique."""
    source = _gabarit('rapprochement_recapitulatif.html')
    corps = _section(source, 'card.innerHTML =', 'resultsDiv.appendChild(card)')
    assert not re.search(r'\+\s*\(s\.(locataire|mois|raison)\s*\|\|', corps)
    assert 'data-id-transaction="\' + s.id_transaction' not in corps
    assert "s.score + '%'" not in corps
    for attendu in ('echapperHtmlRapp(s.locataire', 'echapperHtmlRapp(s.mois', 'echapperHtmlRapp(s.raison',
                    'echapperHtmlRapp(s.id_transaction)', 'parseInt(s.score, 10)'):
        assert attendu in corps, attendu
    assert 'function echapperHtmlRapp(' in source

def test_regularisation_form_ajouter_ligne_est_echappee():
    """Documentation retirée de la version publique."""
    source = _gabarit('regularisation_form.html')
    debut = source.index('function _ajouterLigne(')
    fin = source.find('\nfunction ', debut + 1)
    corps = source[debut:] if fin < 0 else source[debut:fin]
    assert '${parent}' not in corps
    assert 'value="${libelle}"' not in corps
    assert "value=\"${libre ? '_libre' : code}\"" not in corps
    assert corps.count('value="${echapperHtmlLigne(libelle)}"') == 2
    assert corps.count('echapperHtmlLigne(parent)') >= 2
    assert "echapperHtmlLigne(libre ? '_libre' : code)" in corps
    assert 'function echapperHtmlLigne(' in source

@sans_node
def test_regularisation_valeurs_postees_sont_celles_d_origine(tmp_path):
    """Documentation retirée de la version publique."""
    html = _executer_tableau_regularisation(tmp_path, [
        {'type_flux': 'releve_bancaire', 'id_flux': 'BK-FICTIF-1', 'libelle': 'Loyer fictif',
         'montant_centimes': 12345, 'score': 92.5},
        {'type_flux': 'depense', 'id_flux': 'DEP-FICTIF-1', 'libelle': 'Autre fictif',
         'montant_centimes': None, 'score': None}])
    assert 'name="montant_centimes" value="12345"' in html
    assert 'name="score_confiance" value="92.5"' in html
    assert 'name="montant_centimes" value="null"' in html
    assert 'name="score_confiance" value="null"' in html
    assert 'NaN' not in html
    assert '123.45' in html and '>92.5<' in html

@pytest.mark.parametrize('identifiant, present, absent', [
    ('abc.', 'point ou une espace', 'séparateur'),
    ('abc ', 'point ou une espace', 'séparateur'),
    ('a?b', '< > " | ? *', 'séparateur'),
    ('CON', 'nom réservé', 'séparateur'),
    ('a/b', 'séparateur', 'point ou une espace'),
])
def test_flux_refus_des_justificatifs_nomme_la_vraie_cause(flux_isole, identifiant, present, absent):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    messages = _sauvegarder(flux_mod, identifiant)
    texte = ' '.join(m for _, m in messages)
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert present in texte
    assert absent not in texte
    assert appels == []

PHRASE_DE_REPLI = 'mène hors du dossier des justificatifs'

def _creer_lien_vers(lien, cible):
    """Documentation retirée de la version publique."""
    try:
        os.symlink(str(cible), str(lien), target_is_directory=True)
        return True
    except (OSError, NotImplementedError, AttributeError):
        if sys.platform != 'win32':
            return False
        resultat = subprocess.run(['cmd', '/c', 'mklink', '/J', str(lien), str(cible)],
                                  capture_output=True, text=True)
        return resultat.returncode == 0

@pytest.mark.parametrize('identifiant', ['COM1', 'LPT1', 'nul.txt'])
def test_flux_refus_nom_reserve_com_lpt_et_nom_avec_extension(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    avant = _tout_ce_qui_existe(bac)
    texte = ' '.join(m for _, m in _sauvegarder(flux_mod, identifiant))
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert 'nom réservé' in texte
    assert PHRASE_DE_REPLI not in texte
    assert _tout_ce_qui_existe(bac) == avant and appels == []

def test_flux_refus_par_un_lien_vers_l_exterieur_dit_hors_du_dossier(flux_isole, tmp_path):
    """Documentation retirée de la version publique."""
    flux_mod, racine, bac, appels = flux_isole
    dehors = tmp_path / 'dehors_r4'
    dehors.mkdir()
    if not _creer_lien_vers(racine / 'LIEN-R4', dehors):
        pytest.skip('ni lien symbolique ni jonction possibles ici')
    texte = ' '.join(m for _, m in _sauvegarder(flux_mod, 'LIEN-R4'))
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert 'hors du dossier des justificatifs' in texte
    assert os.listdir(dehors) == [] and appels == []

IDENTIFIANTS_PARITE = ['FLX-TEST-0001', 'x.y', 'abc.', 'abc ', 'a<b', 'a>b', 'a"b', 'a|b', 'a?b', 'a*b',
                       'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', 'COM1', 'COM9', 'LPT1', 'LPT9',
                       'nul.txt', 'com1.log', 'Con', 'lpt3']
IDENTIFIANTS_PARITE_ACCEPTES = {'FLX-TEST-0001', 'x.y'}

def test_cause_du_refus_est_en_parite_avec_helpers(flux_isole):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    refuses_par_helpers, ecarts = [], []
    for identifiant in IDENTIFIANTS_PARITE:
        assert '..' not in identifiant and not re.search(r'[/\\:\x00-\x1f]', identifiant), identifiant
        try:
            chemin_document_confine(identifiant, racine=str(racine))
        except ValueError:
            refuses_par_helpers.append(identifiant)
            if flux_mod._cause_refus_confinement(identifiant) == PHRASE_DE_REPLI:
                ecarts.append(identifiant)
        else:
            messages = _sauvegarder(flux_mod, identifiant)
            assert messages == [], f'{identifiant!r} accepté par helpers : aucun refus attendu, reçu {messages}'
    assert not ecarts, f'refusés par helpers mais rangés sous la phrase de repli : {ecarts}'
    assert set(refuses_par_helpers) == set(IDENTIFIANTS_PARITE) - IDENTIFIANTS_PARITE_ACCEPTES, refuses_par_helpers

CAUSES_ATTENDUES_A_LA_MAIN = {
    'abc.': "se termine par un point ou une espace",
    'abc ': "se termine par un point ou une espace",
    'a<b': 'contient l\'un des caractères < > " | ? *',
    'a>b': 'contient l\'un des caractères < > " | ? *',
    'a"b': 'contient l\'un des caractères < > " | ? *',
    'a|b': 'contient l\'un des caractères < > " | ? *',
    'a?b': 'contient l\'un des caractères < > " | ? *',
    'a*b': 'contient l\'un des caractères < > " | ? *',
    'CON': "est un nom réservé par Windows",
    'PRN': "est un nom réservé par Windows",
    'AUX': "est un nom réservé par Windows",
    'NUL': "est un nom réservé par Windows",
    'CONIN$': "est un nom réservé par Windows",
    'CONOUT$': "est un nom réservé par Windows",
    'COM1': "est un nom réservé par Windows",
    'COM9': "est un nom réservé par Windows",
    'LPT1': "est un nom réservé par Windows",
    'LPT9': "est un nom réservé par Windows",
    'nul.txt': "est un nom réservé par Windows",
    'com1.log': "est un nom réservé par Windows",
    'Con': "est un nom réservé par Windows",
    'lpt3': "est un nom réservé par Windows",
}

def test_parite_a_oracle_exact_la_cause_est_la_bonne(flux_isole):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    refuses = set()
    for identifiant in IDENTIFIANTS_PARITE:
        try:
            chemin_document_confine(identifiant, racine=str(racine))
        except ValueError:
            refuses.add(identifiant)
            assert flux_mod._cause_refus_confinement(identifiant) == CAUSES_ATTENDUES_A_LA_MAIN[identifiant], identifiant
    assert refuses == set(CAUSES_ATTENDUES_A_LA_MAIN), sorted(refuses ^ set(CAUSES_ATTENDUES_A_LA_MAIN))

@pytest.mark.parametrize('identifiant', ['COM¹', 'LPT³'])
def test_bords_com_lpt_exposants_sont_des_noms_reserves(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    with pytest.raises(ValueError):
        chemin_document_confine(identifiant, racine=str(racine))
    assert flux_mod._cause_refus_confinement(identifiant) == "est un nom réservé par Windows"
    avant = _tout_ce_qui_existe(bac)
    texte = ' '.join(m for _, m in _sauvegarder(flux_mod, identifiant))
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert "est un nom réservé par Windows" in texte and 'séparateur' not in texte
    assert _tout_ce_qui_existe(bac) == avant and appels == []

@pytest.mark.parametrize('identifiant', ['COM0', 'LPT0'])
def test_bords_com_lpt_zero_sont_des_noms_reserves(flux_isole, identifiant):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    flux_mod, racine, bac, appels = flux_isole
    with pytest.raises(ValueError):
        chemin_document_confine(identifiant, racine=str(racine))
    assert flux_mod._cause_refus_confinement(identifiant) == "est un nom réservé par Windows"
    avant = _tout_ce_qui_existe(bac)
    texte = ' '.join(m for _, m in _sauvegarder(flux_mod, identifiant))
    assert texte.startswith("Les justificatifs n'ont pas été enregistrés :")
    assert 'nom réservé' in texte and 'séparateur' not in texte
    assert _tout_ce_qui_existe(bac) == avant and appels == []

def test_branche_finale_directe_ne_saute_jamais():
    """Documentation retirée de la version publique."""
    import routes.flux as flux_mod
    assert flux_mod._cause_refus_confinement('FLX-TEST-0002') == "mène hors du dossier des justificatifs"
