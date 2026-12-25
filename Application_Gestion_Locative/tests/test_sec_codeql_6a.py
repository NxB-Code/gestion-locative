"""Documentation retirée de la version publique."""
import ast
import html as _html
import io
import json
import logging
import re
import sqlite3
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent

TEMOIN = "détail interne témoin C:/chemin/fictif"
TEMOIN_ASCII = "C:/chemin/fictif"

def _tout_le_texte(rep):
    """Documentation retirée de la version publique."""
    brut = rep.get_data(as_text=True)
    decode = json.dumps(rep.get_json(silent=True), ensure_ascii=False)
    return brut + '\n' + decode

def _sans_temoin(rep):
    texte = _tout_le_texte(rep)
    assert TEMOIN not in texte
    assert TEMOIN_ASCII not in texte

def _messages():
    from services.refus_metier import MESSAGE_ERREUR_INTERNE, MESSAGE_IA_INDISPONIBLE
    return MESSAGE_ERREUR_INTERNE, MESSAGE_IA_INDISPONIBLE

def _panne(*_args, **_kwargs):
    raise RuntimeError(TEMOIN)

def test_ia_statut_message_generique_detail_au_journal(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama
    _, ia = _messages()
    monkeypatch.setattr(bootstrap_ollama, 'get_etat_bootstrap', _panne)
    caplog.set_level(logging.WARNING)
    rep = app_test.get('/api/ia/statut')
    assert rep.status_code == 200
    assert rep.get_json()['message'] == ia
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

def _deps_rapprochement(proposer):
    return {
        'TYPES_ORIGINE_VALIDES': ('facture',),
        '_lire_origine': lambda type_origine, id_origine: {'id': id_origine},
        'diagnostiquer_origine_rapprochement': lambda type_origine, id_origine, origine=None: {'ok': True},
        'proposer_pour_origine': proposer,
    }

def test_rapprochement_generique_proposer_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.comptabilite as compta
    interne, _ = _messages()
    monkeypatch.setattr(compta, '_import_p5_07l', lambda: _deps_rapprochement(_panne))
    caplog.set_level(logging.WARNING)
    rep = app_test.post('/rapprochement/facture/ORIG-FICTIF/proposer')
    assert rep.status_code == 500
    assert rep.get_json() == {'erreur': interne, 'candidats': []}
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

def _document_factice(monkeypatch):
    import routes.documents as docs
    monkeypatch.setattr(docs, 'get_document', lambda id_document: {'id_document': id_document, 'chemin_fichier': ''})
    monkeypatch.setattr(docs, '_resoudre_chemin_document_niveau3', lambda doc: 'Dossier-fictif/document.pdf')

def test_analyser_gemma_exception_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.ia import gemma_import_client
    _, ia = _messages()
    _document_factice(monkeypatch)
    monkeypatch.setattr(gemma_import_client, 'analyser_document', _panne)
    caplog.set_level(logging.WARNING)
    rep = app_test.post('/documents/DOC-FICTIF/analyser_gemma')
    corps = rep.get_json()
    assert corps['statut'] == 'erreur' and corps['message'] == 'IA non disponible'
    assert corps['detail'] == ia
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

CONSIGNE_OLLAMA_INJOIGNABLE = ("Ollama n'est pas joignable sur 127.0.0.1:11434. "
                               "Verifiez qu'il est lance ou utilisez le mode de saisie manuelle.")

def test_analyser_gemma_consigne_constante_passe_mot_pour_mot(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia import gemma_import_client
    _document_factice(monkeypatch)
    monkeypatch.setattr(gemma_import_client, 'analyser_document',
                        lambda chemin: {'statut': 'erreur', 'erreur': CONSIGNE_OLLAMA_INJOIGNABLE, 'duree_ms': 5})
    rep = app_test.post('/documents/DOC-FICTIF/analyser_gemma')
    assert rep.get_json()['detail'] == CONSIGNE_OLLAMA_INJOIGNABLE

def _import_pret(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    from services.ia import gemma_import_client as gic
    from services import scan_detector
    monkeypatch.setattr(gic, '_detecter_ollama', lambda *_a, **_k: ['gemma4:e4b'])
    monkeypatch.setattr(gic, '_selectionner_modele_ollama', lambda modeles, selectionne='auto': 'gemma4:e4b')
    monkeypatch.setattr(gic, 'lire_modele_selectionne', lambda: 'auto')
    monkeypatch.setattr(scan_detector, 'analyser_extractibilite_pdf', lambda chemin: {'est_scan_degrade': False})
    monkeypatch.setattr(gic, 'detecter_pdf_natif_ou_scan', lambda chemin: 'scan')
    pdf = tmp_path / 'document_fictif.pdf'
    pdf.write_bytes(b'%PDF-1.4 fictif')
    return gic, str(pdf)

def _preparation_ok(*_a, **_k):
    return ['image-fictive'], '', 1

@pytest.mark.parametrize('cas', ['classique-preparation', 'classique-appel', 'pure-preparation', 'pure-appel',
                                 'texte-appel'])
def test_import_source_texte_fixe_detail_au_journal(db_test, monkeypatch, tmp_path, caplog, cas):
    """Documentation retirée de la version publique."""
    gic, pdf = _import_pret(monkeypatch, tmp_path)
    if cas.endswith('preparation'):
        monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _panne)
        attendu = gic.MESSAGE_PREPARATION_IMPOSSIBLE
    else:
        monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _preparation_ok)
        monkeypatch.setattr(gic, '_appel_ollama', _panne)
        monkeypatch.setattr(gic, '_appel_ollama_borne', _panne)
        attendu = gic.MESSAGE_APPEL_OLLAMA_TEXTE if cas == 'texte-appel' else gic.MESSAGE_APPEL_OLLAMA
    caplog.set_level(logging.WARNING)
    if cas.startswith('classique'):
        resultat = gic.analyser_document(pdf)
    elif cas.startswith('pure'):
        resultat = gic.analyser_document_extraction_pure(pdf, 'Quittances de loyer', modele='gemma4:e4b')
    else:
        resultat = gic.analyser_document_extraction_pure_texte('Texte fictif du document', 'Quittances de loyer',
                                                               modele='gemma4:e4b')
    assert resultat['statut'] == 'erreur' and resultat['erreur'] == attendu
    assert TEMOIN not in json.dumps(resultat, ensure_ascii=False)
    assert TEMOIN in caplog.text

def test_import_source_fichier_introuvable_sans_chemin(db_test, monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    gic, _pdf = _import_pret(monkeypatch, tmp_path)
    absent = TEMOIN_ASCII + '/absent.pdf'
    for resultat in (gic.analyser_document(absent),
                     gic.analyser_document_extraction_pure(absent, 'Quittances de loyer', modele='gemma4:e4b')):
        assert resultat['statut'] == 'erreur' and resultat['erreur'] == gic.MESSAGE_FICHIER_INTROUVABLE
        assert TEMOIN_ASCII not in json.dumps(resultat, ensure_ascii=False)

def test_analyser_gemma_appel_en_panne_par_la_route(app_test, monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    import routes.documents as docs
    gic, pdf = _import_pret(monkeypatch, tmp_path)
    monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _preparation_ok)
    monkeypatch.setattr(gic, '_appel_ollama', _panne)
    monkeypatch.setattr(docs, 'get_document', lambda id_document: {'id_document': id_document, 'chemin_fichier': ''})
    monkeypatch.setattr(docs, '_resoudre_chemin_document_niveau3', lambda doc: pdf)
    caplog.set_level(logging.WARNING)
    rep = app_test.post('/documents/DOC-FICTIF/analyser_gemma')
    assert rep.get_json()['detail'] == gic.MESSAGE_APPEL_OLLAMA
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

def test_tentatives_epuisees_classees_par_le_vrai_classement_de_l_import(app_test, monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    gic, _pdf = _import_pret(monkeypatch, tmp_path)
    monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _preparation_ok)

    def _epuise(*_a, **_k):
        raise RuntimeError(f"Ollama indisponible apres 3 tentatives (derniere erreur : ConnectionError : {TEMOIN})")

    monkeypatch.setattr(gic, '_appel_ollama', _epuise)
    caplog.set_level(logging.WARNING)
    donnees = {'fichier': (io.BytesIO(b'%PDF-1.4 fictif r2 tentatives'), 'document_fictif_r2.pdf')}
    rep = app_test.post('/documents/importer/analyser', data=donnees, content_type='multipart/form-data',
                        follow_redirects=False)
    assert rep.status_code in (302, 303)
    assert 'preview' in rep.headers.get('Location', '')
    with app_test.session_transaction() as session:
        messages = [m for (_c, m) in (session.get('_flashes') or [])]
    assert any("lecture automatique n'est pas disponible" in m for m in messages), messages
    assert all(TEMOIN not in m and TEMOIN_ASCII not in m for m in messages)
    assert TEMOIN in caplog.text

    assert gic._texte_erreur_appel_ollama(RuntimeError(TEMOIN), gic.MESSAGE_APPEL_OLLAMA) == gic.MESSAGE_APPEL_OLLAMA

def _epuise(*_a, **_k):
    raise RuntimeError(f"Ollama indisponible apres 3 tentatives (derniere erreur : ConnectionError : {TEMOIN})")

@pytest.mark.parametrize('site', ['classique', 'pure', 'texte'])
def test_tentatives_epuisees_aux_trois_sites_du_service(db_test, monkeypatch, tmp_path, site):
    """Documentation retirée de la version publique."""
    gic, pdf = _import_pret(monkeypatch, tmp_path)
    monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _preparation_ok)
    monkeypatch.setattr(gic, '_appel_ollama', _epuise)
    monkeypatch.setattr(gic, '_appel_ollama_borne', _epuise)
    if site == 'classique':
        resultat = gic.analyser_document(pdf)
    elif site == 'pure':
        resultat = gic.analyser_document_extraction_pure(pdf, 'Quittances de loyer', modele='gemma4:e4b')
    else:
        resultat = gic.analyser_document_extraction_pure_texte('Texte fictif du document', 'Quittances de loyer',
                                                               modele='gemma4:e4b')
    assert resultat['statut'] == 'erreur' and resultat['erreur'] == gic.MESSAGE_OLLAMA_EPUISE
    assert TEMOIN not in json.dumps(resultat, ensure_ascii=False)

def _route_import_prete(monkeypatch):
    """Documentation retirée de la version publique."""
    from services import cache_ia
    monkeypatch.setattr(cache_ia, 'obtenir_modele_actif_pour_cache', lambda *_a, **_k: None)

def _poster_import(client, voie, marque):
    donnees = {'fichier': (io.BytesIO(b'%PDF-1.4 fictif r3 ' + marque.encode()), f'document_fictif_{marque}.pdf')}
    if voie == 'pure':
        donnees['type_document_selectionne'] = 'Quittances de loyer'
    return client.post('/documents/importer/analyser', data=donnees, content_type='multipart/form-data',
                       follow_redirects=False)

def _flashes_de(client):
    with client.session_transaction() as session:
        return [m for (_c, m) in (session.get('_flashes') or [])]

@pytest.mark.parametrize('voie', ['classique', 'pure'])
def test_tentatives_epuisees_levees_jusqu_a_la_route_d_import(app_test, monkeypatch, tmp_path, voie):
    """Documentation retirée de la version publique."""
    gic, _pdf = _import_pret(monkeypatch, tmp_path)
    _route_import_prete(monkeypatch)
    monkeypatch.setattr(gic, 'analyser_document' if voie == 'classique' else 'analyser_document_extraction_pure',
                        _epuise)
    rep = _poster_import(app_test, voie, f'epuise-{voie}')
    assert rep.status_code in (302, 303)
    assert 'preview' in rep.headers.get('Location', '')
    messages = _flashes_de(app_test)
    assert any("lecture automatique n'est pas disponible" in m for m in messages), messages
    assert all(TEMOIN not in m and TEMOIN_ASCII not in m for m in messages)

@pytest.mark.parametrize('lieu', ['service', 'route'])
def test_panne_generique_va_a_la_previsualisation(app_test, monkeypatch, tmp_path, lieu):
    """Documentation retirée de la version publique."""
    from routes import documents_import
    gic, _pdf = _import_pret(monkeypatch, tmp_path)
    _route_import_prete(monkeypatch)
    if lieu == 'service':
        monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _preparation_ok)
        monkeypatch.setattr(gic, '_appel_ollama', _panne)
        attendu = gic.MESSAGE_APPEL_OLLAMA
    else:
        monkeypatch.setattr(gic, 'analyser_document', _panne)
        attendu = documents_import.MESSAGE_ANALYSE_INTERNE
    rep = _poster_import(app_test, 'classique', f'generique-{lieu}')
    assert rep.status_code in (302, 303)
    assert 'preview' in rep.headers.get('Location', '')
    assert not any("lecture automatique n'est pas disponible" in m for m in _flashes_de(app_test))
    page = app_test.get(rep.headers['Location'])
    texte = _html.unescape(page.get_data(as_text=True))
    assert attendu in texte
    assert TEMOIN not in texte and TEMOIN_ASCII not in texte

def test_regularisation_rapprochement_proposer_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.locatif.regularisations as regul
    interne, _ = _messages()
    monkeypatch.setattr(regul, 'get_regularisation', lambda id_reg: {'id_regularisation': id_reg})
    monkeypatch.setattr(regul, 'proposer_rapprochements_auto', _panne)
    caplog.set_level(logging.WARNING)
    rep = app_test.post('/regularisation/REG-FICTIVE/rapprochement/proposer')
    assert rep.status_code == 500
    assert rep.get_json() == {'erreur': interne, 'candidats': []}
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

def _poster_decompte(client, monkeypatch, extraire):
    import routes.locatif.regularisations as regul
    from services.gemma_client import GemmaClient
    monkeypatch.setattr(regul, '_gemma_est_actif', lambda: True)
    monkeypatch.setattr(GemmaClient, 'extraire_decompte_syndic', extraire)
    donnees = {'decompte_syndic_fichier': (io.BytesIO(b'%PDF-1.4 fictif'), 'decompte_fictif.pdf')}
    return client.post('/regularisation/gemma/analyser', data=donnees, content_type='multipart/form-data')

def test_gemma_analyser_exception_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    interne, _ = _messages()
    caplog.set_level(logging.WARNING)
    rep = _poster_decompte(app_test, monkeypatch, lambda self, chemin: _panne())
    assert rep.status_code == 500
    assert rep.get_json() == {'statut': 'erreur', 'erreur': interne, 'lignes': []}
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

TEXTE_CONVERSION = "Conversion PDF impossible ; le détail est dans le journal."
TEXTE_MOTEUR_OLLAMA = "Erreur du moteur ollama ; le détail est dans le journal."
TEXTE_SANS_RUNTIME = ("Aucun runtime Gemma disponible (ni Ollama ni llama.cpp embarque). Verifiez vos parametres dans "
                      "Parametres > IA locale.")

def _client_gemma_pret(monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    from services import gemma_client
    from services.gemma_client import GemmaClient
    monkeypatch.setattr(GemmaClient, 'resoudre_runtime', lambda self: ('ollama', 'modele-fictif', 'http://127.0.0.1:9'))
    monkeypatch.setattr(gemma_client, '_recuperer_corrections_recentes', lambda limit=5: [])
    pdf = tmp_path / 'decompte_fictif.pdf'
    pdf.write_bytes(b'%PDF-1.4 fictif')
    return GemmaClient(), str(pdf)

def test_gemma_source_conversion_pdf_texte_fixe_detail_au_journal(monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    from services import gemma_client
    client, pdf = _client_gemma_pret(monkeypatch, tmp_path)
    monkeypatch.setattr(gemma_client, '_pdf_vers_donnees_multimodales', _panne)
    caplog.set_level(logging.WARNING)
    resultat = client.extraire_decompte_syndic(pdf)
    assert resultat['statut'] == 'erreur' and resultat['erreur'] == TEXTE_CONVERSION
    assert TEMOIN not in json.dumps(resultat, ensure_ascii=False)
    assert TEMOIN in caplog.text

def test_gemma_source_erreur_du_moteur_texte_fixe_detail_au_journal(monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    from services import gemma_client
    client, pdf = _client_gemma_pret(monkeypatch, tmp_path)
    monkeypatch.setattr(gemma_client, '_pdf_vers_donnees_multimodales', lambda chemin: (['image-fictive'], 'texte fictif', 1))
    monkeypatch.setattr(gemma_client, '_appel_ollama', _panne)
    caplog.set_level(logging.WARNING)
    resultat = client.extraire_decompte_syndic(pdf)
    assert resultat['statut'] == 'erreur' and resultat['erreur'] == TEXTE_MOTEUR_OLLAMA
    assert TEMOIN not in json.dumps(resultat, ensure_ascii=False)
    assert TEMOIN in caplog.text

def test_gemma_analyser_message_constant_passe_mot_pour_mot(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    constant = {'statut': 'erreur', 'erreur': TEXTE_SANS_RUNTIME, 'lignes': [], 'nb_pages_analysees': 0, 'duree_ms': 2,
                'runtime_utilise': None, 'modele_utilise': None, 'meta': {}}
    rep = _poster_decompte(app_test, monkeypatch, lambda self, chemin: constant)
    assert rep.status_code == 200
    assert rep.get_json() == constant

def test_gemma_analyser_exception_de_conversion_par_la_route(app_test, monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    import routes.locatif.regularisations as regul
    from services import gemma_client
    from services.gemma_client import GemmaClient
    monkeypatch.setattr(regul, '_gemma_est_actif', lambda: True)
    monkeypatch.setattr(GemmaClient, 'resoudre_runtime', lambda self: ('ollama', 'modele-fictif', 'http://127.0.0.1:9'))
    monkeypatch.setattr(GemmaClient, 'est_disponible', lambda self: True)
    monkeypatch.setattr(gemma_client, '_recuperer_corrections_recentes', lambda limit=5: [])
    monkeypatch.setattr(gemma_client, '_pdf_vers_donnees_multimodales', _panne)
    caplog.set_level(logging.WARNING)
    donnees = {'decompte_syndic_fichier': (io.BytesIO(b'%PDF-1.4 fictif'), 'decompte_fictif.pdf')}
    rep = app_test.post('/regularisation/gemma/analyser', data=donnees, content_type='multipart/form-data')
    assert rep.status_code == 200
    assert rep.get_json()['erreur'] == TEXTE_CONVERSION
    _sans_temoin(rep)
    assert TEMOIN in caplog.text

def test_gemma_analyser_resultat_sans_erreur_passe_tel_quel(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    ok = {'statut': 'ok', 'erreur': None, 'lignes': [{'poste': 'Eau', 'montant': 12.5}], 'nb_pages_analysees': 1,
          'duree_ms': 3, 'runtime_utilise': 'ollama', 'modele_utilise': 'modele-fictif', 'meta': {'syndic': 'Syndic fictif'}}
    rep = _poster_decompte(app_test, monkeypatch, lambda self, chemin: ok)
    assert rep.get_json() == ok
    partiel = dict(ok, statut='partiel', erreur='Aucune ligne detectee.', lignes=[])
    rep = _poster_decompte(app_test, monkeypatch, lambda self, chemin: partiel)
    assert rep.get_json() == partiel

def test_demarrage_refuse_garde_le_texte_du_refus(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import app as app_module
    from db.backup import DemarrageRefuse
    texte = "Copie intacte dans le dossier fictif ; puis relancez."

    def _refus():
        raise DemarrageRefuse(texte)

    monkeypatch.setattr(app_module, '_db_initialized', False)
    monkeypatch.setattr(app_module, '_sauvegarde_quotidienne_avant_init', lambda: None)
    monkeypatch.setattr(app_module, 'init_db', _refus)
    rep = app_test.get('/verifier/token-inexistant-fictif')
    assert rep.status_code == 503
    assert rep.get_data(as_text=True) == 'Demarrage refuse - ' + texte

def _est_la_variable(noeud, nom):
    return isinstance(noeud, ast.Name) and noeud.id == nom

TOUTES_LES_FORMES = ('str', 'repr', 'fchaine', 'args', 'format', 'pourcent', 'attributs')

def _zones_d_exception(fonction, parametres):
    """Documentation retirée de la version publique."""
    zones = [(g, g.name) for g in ast.walk(fonction) if isinstance(g, ast.ExceptHandler) and g.name]
    zones += [(fonction, a.arg) for a in fonction.args.args if a.arg in parametres]
    return zones

def _est_une_forme(noeud, nom, formes):
    if (isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) and noeud.func.id in ('str', 'repr')
            and noeud.func.id in formes and noeud.args and _est_la_variable(noeud.args[0], nom)):
        return True
    if 'fchaine' in formes and isinstance(noeud, ast.FormattedValue) and _est_la_variable(noeud.value, nom):
        return True
    if isinstance(noeud, ast.Attribute) and _est_la_variable(noeud.value, nom):
        if ('args' in formes and noeud.attr == 'args') or ('attributs' in formes and noeud.attr in ('filename', 'strerror')):
            return True
    if ('format' in formes and isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute)
            and noeud.func.attr == 'format'
            and any(_est_la_variable(a, nom) for a in list(noeud.args) + [k.value for k in noeud.keywords])):
        return True
    if 'pourcent' in formes and isinstance(noeud, ast.BinOp) and isinstance(noeud.op, ast.Mod):
        droite = noeud.right.elts if isinstance(noeud.right, ast.Tuple) else [noeud.right]
        return any(_est_la_variable(d, nom) for d in droite)
    return False

def _appels_str_de_l_exception(chemin, noms_fonctions=None, formes=TOUTES_LES_FORMES, str_lower_admis=False,
                               parametres=()):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(chemin.read_text(encoding='utf-8'))
    trouves = []
    for fonction in ast.walk(arbre):
        if not isinstance(fonction, ast.FunctionDef):
            continue
        if noms_fonctions is not None and fonction.name not in noms_fonctions:
            continue
        for zone, nom in _zones_d_exception(fonction, parametres):
            au_journal = {id(n) for appel in ast.walk(zone)
                          if isinstance(appel, ast.Call) and isinstance(appel.func, ast.Attribute)
                          and isinstance(appel.func.value, ast.Name) and appel.func.value.id == 'logging'
                          for n in ast.walk(appel)}
            admis = set()
            if str_lower_admis:
                admis = {id(appel.func.value) for appel in ast.walk(zone)
                         if isinstance(appel, ast.Call) and isinstance(appel.func, ast.Attribute)
                         and appel.func.attr == 'lower' and isinstance(appel.func.value, ast.Call)}
            for noeud in ast.walk(zone):
                if id(noeud) in au_journal or id(noeud) in admis:
                    continue
                if _est_une_forme(noeud, nom, formes):
                    trouves.append((fonction.name, noeud.lineno))
    return trouves

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/comptabilite.py', {'rapprochement_generique_proposer'}),
    ('routes/documents.py', {'documents_analyser_gemma', 'documents_rattacher_locataire'}),
    ('routes/locatif/regularisations.py', {'regularisation_rapprochement_proposer', 'regularisation_gemma_analyser'}),
    ('routes/api_ia.py', {'ia_statut'}),
    ('routes/sinistres.py', {'sinistres_ajouter', 'sinistres_modifier'}),
    ('routes/travaux.py', {'travaux_ajouter', 'travaux_modifier'}),
])
def test_aucun_str_de_l_exception_dans_les_reponses(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

def test_le_releve_ast_voit_toutes_les_formes(tmp_path):
    """Documentation retirée de la version publique."""
    source = tmp_path / 'formes_fictives.py'
    source.write_text(
        "def vue():\n"
        "    try:\n"
        "        pass\n"
        "    except Exception as e:\n"
        "        a = str(e)\n"
        "        b = repr(e)\n"
        "        c = f'echec : {e}'\n"
        "        d = e.args\n"
        "        f = 'echec : {}'.format(e)\n"
        "        g = 'echec : %s' % e\n"
        "        h = 'echec : %s %s' % (1, e)\n"
        "        i = e.filename\n"
        "        j = e.strerror\n"
        "        k = str(e).lower()\n"
        "        autre = 'constant'\n"
        "        x = str(autre)\n"
        "        logging.warning(f'journal : {e}', exc_info=True)\n"
        "\n"
        "def recoit(exc, texte):\n"
        "    return f'{texte} : {exc}'\n", encoding='utf-8')
    tout = sorted(ligne for _f, ligne in _appels_str_de_l_exception(source, parametres=('exc',)))
    assert tout == [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 20]
    admis = sorted(ligne for _f, ligne in _appels_str_de_l_exception(source, str_lower_admis=True))
    assert admis == [5, 6, 7, 8, 9, 10, 11, 12, 13]

def test_import_source_aucun_texte_d_exception_dans_tout_le_module():
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / 'services/ia/gemma_import_client.py', str_lower_admis=True,
                                      parametres=('exc',)) == []

def test_import_route_erreur_de_l_analyse_est_une_constante():
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / 'routes/documents_import.py').read_text(encoding='utf-8'))
    fonction = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == 'documents_importer_analyser')
    valeurs = []
    for noeud in ast.walk(fonction):
        if (isinstance(noeud, ast.Assign) and any(_est_la_variable(c, 'resultat_ia') for c in noeud.targets)
                and isinstance(noeud.value, ast.Dict)):
            for cle, valeur in zip(noeud.value.keys, noeud.value.values):
                if isinstance(cle, ast.Constant) and cle.value == 'erreur':
                    valeurs.append(valeur)
    assert len(valeurs) >= 3
    for valeur in valeurs:
        assert not isinstance(valeur, ast.JoinedStr), ast.dump(valeur)
        assert not (isinstance(valeur, ast.Call) and isinstance(valeur.func, ast.Name) and valeur.func.id in ('str', 'repr'))

def test_demarrage_refuse_sans_str_de_l_exception():
    """Documentation retirée de la version publique."""
    assert [x for x in _appels_str_de_l_exception(APP / 'app.py') if x[0] == 'setup'] == []

def test_message_pour_utilisateur_refus_metier_et_erreur_interne(caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur, MESSAGE_ERREUR_INTERNE
    assert message_pour_utilisateur(RefusMetier("Texte écrit pour l'utilisateur.")) == "Texte écrit pour l'utilisateur."
    caplog.set_level(logging.WARNING)
    assert message_pour_utilisateur(ValueError(TEMOIN)) == MESSAGE_ERREUR_INTERNE
    assert TEMOIN in caplog.text

def test_refus_metier_reste_un_value_error_avec_son_texte():
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    exc = RefusMetier("Refus fictif.")
    assert isinstance(exc, ValueError)
    assert exc.message_utilisateur == "Refus fictif." and str(exc) == "Refus fictif."
    with pytest.raises(ValueError):
        raise RefusMetier("Refus fictif.")

def test_demarrage_refuse_porte_un_texte_montrable_sans_changer_de_famille():
    """Documentation retirée de la version publique."""
    from db.backup import DemarrageRefuse
    from services.refus_metier import message_pour_utilisateur
    exc = DemarrageRefuse("Texte de refus fictif.")
    assert isinstance(exc, RuntimeError) and not isinstance(exc, ValueError)
    assert message_pour_utilisateur(exc) == "Texte de refus fictif."

def test_marqueur_range_le_texte_du_raise_pour_les_sous_classes_et_sans_argument():
    """Documentation retirée de la version publique."""
    from db.backup import DemarrageRefuse, SauvegardeAvantMigrationImpossible
    from services.refus_metier import MessageUtilisateur, RefusMetier, message_pour_utilisateur
    exc = SauvegardeAvantMigrationImpossible('disque fictif plein', 'Dossier-fictif', geste='Libérez de la place.')
    assert exc.message_utilisateur == str(exc)
    assert exc.message_utilisateur.startswith('Sauvegarde impossible avant mise à jour de la base : disque fictif plein')
    assert message_pour_utilisateur(exc) == str(exc)
    assert DemarrageRefuse().message_utilisateur == ''
    assert 'message_utilisateur' in vars(RefusMetier('Refus fictif.'))
    assert not isinstance(getattr(MessageUtilisateur, 'message_utilisateur', None), property)

def _sous_classes_de_demarrage_refuse():
    from db.backup import MigrationEchoueeApresSauvegarde, RestaurationNonTracee, SauvegardeAvantMigrationImpossible
    from db.garde_version import BasePlusRecenteQueLeCode, CodeNonValide
    return [
        SauvegardeAvantMigrationImpossible('disque fictif plein', 'Dossier-fictif'),
        MigrationEchoueeApresSauvegarde('cause fictive', 'Dossier-fictif/sauvegarde.db'),
        RestaurationNonTracee('Trace de restauration fictive non écrite.'),
        CodeNonValide('branche', 'repere-fictif'),
        BasePlusRecenteQueLeCode(['migration_fictive_1', 'migration_fictive_2'], 'Dossier-fictif/base.db'),
    ]

@pytest.mark.parametrize('rang', range(5))
def test_les_cinq_sous_classes_de_demarrage_refuse_montrent_leur_texte(rang):
    """Documentation retirée de la version publique."""
    from db.backup import DemarrageRefuse
    from services.refus_metier import message_pour_utilisateur
    exc = _sous_classes_de_demarrage_refuse()[rang]
    assert isinstance(exc, DemarrageRefuse)
    assert exc.message_utilisateur == str(exc) != ''
    assert message_pour_utilisateur(exc) == str(exc)

def test_les_deux_classes_de_refus_sont_des_refus_metier_et_des_value_error():
    """Documentation retirée de la version publique."""
    from helpers import MontantInvalideError
    from db.travaux_paiement import DatePaiementInvalide
    from services.refus_metier import RefusMetier
    for classe in (MontantInvalideError, DatePaiementInvalide):
        assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)

def test_temoin_helpers_montant_invalide_meme_texte_et_memes_except():
    """Documentation retirée de la version publique."""
    from helpers import MontantInvalideError, valider_montant_saisi
    attendu = ("Le montant « abc » saisi pour « Montant HT » n'est pas un nombre valide. "
               "Corrigez-le (exemple : 1234.56).")
    for capture in (ValueError, MontantInvalideError):
        with pytest.raises(capture) as info:
            valider_montant_saisi('abc', 'Montant HT')
        assert str(info.value) == attendu

def test_temoin_travaux_date_paiement_meme_texte_et_memes_except():
    """Documentation retirée de la version publique."""
    from db.travaux_paiement import DatePaiementInvalide, valider_date_paiement
    attendu = ("La date de paiement « 31/02/2026 » n'est pas une date valide : saisissez-la au format "
               "jour/mois/année, ou laissez le champ vide.")
    for capture in (ValueError, DatePaiementInvalide):
        with pytest.raises(capture) as info:
            valider_date_paiement('31/02/2026')
        assert str(info.value) == attendu

def test_temoin_sinistres_validation_meme_texte_et_memes_except():
    """Documentation retirée de la version publique."""
    from routes.sinistres import _valider_saisie_sinistre
    from services.refus_metier import RefusMetier
    cas = [({'montant_estime': '-5'}, "Montant estimé ne peut pas être négatif."),
           ({'montant_indemnise': '-0.001'}, "Montant indemnisé ne peut pas être négatif."),
           ({'date_sinistre': '2026-13-45'}, "Date du sinistre doit être une date valide au format AAAA-MM-JJ."),
           ({'date_cloture': 'demain'}, "Date de clôture doit être une date valide au format AAAA-MM-JJ.")]
    for formulaire, attendu in cas:
        with pytest.raises(ValueError) as info:
            _valider_saisie_sinistre(formulaire)
        assert str(info.value) == attendu
        assert isinstance(info.value, RefusMetier)

def test_temoin_documents_validateurs_meme_texte_et_memes_except(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.documents as docs
    from services.refus_metier import RefusMetier

    with pytest.raises(ValueError) as info:
        docs.valider_liaison_document_locataire('DOC-FICTIF', 'LOC-FICTIF')
    assert str(info.value) == "Locataire introuvable" and isinstance(info.value, RefusMetier)

    monkeypatch.setattr(docs, 'fetchone', lambda *a, **k: {'id_locataire': 'LOC-F', 'id_bien_affecte': 'BIEN-X'})
    monkeypatch.setattr(docs, '_biens_document_pour_validation', lambda id_document, biens_lies=None: {'BIEN-Y'})
    with pytest.raises(ValueError) as info:
        docs.valider_liaison_document_locataire('DOC-FICTIF', 'LOC-F')
    assert str(info.value) == "Rattachement refuse : le locataire n'appartient a aucun bien lie au document."
    assert isinstance(info.value, RefusMetier)

    monkeypatch.setattr(docs, 'fetchone',
                        lambda *a, **k: {'id_document': 'DOC-1', 'nom_affiche': 'Bail fictif', 'nom_fichier': ''})
    with pytest.raises(ValueError) as info:
        docs.valider_document_bail_unique_locataire('DOC-2', 'LOC-F', type_document='bail', statut='Valide', archive=0)
    assert str(info.value) == ("Un bail valide existe deja pour ce locataire (Bail fictif). "
                               "Archivez-le avant d'en valider un autre.")
    assert isinstance(info.value, RefusMetier)

    with pytest.raises(ValueError) as info:
        docs.valider_liaison_document_locataire('', '')
    assert not isinstance(info.value, RefusMetier)

VOIES = ('navigation', 'carte', 'classique')

def _poster(client, url, donnees, voie):
    entetes = {'X-Navigation-Unifiee': '1'} if voie == 'navigation' else {}
    donnees = dict(donnees, carte_interne='1') if voie == 'carte' else dict(donnees)
    return client.post(url, data=donnees, headers=entetes)

def _verifier_texte_vu(rep, voie, texte):
    """Documentation retirée de la version publique."""
    if voie == 'navigation':
        assert rep.status_code == 422 and rep.get_json()['messages'] == [texte]
    elif voie == 'carte':
        assert rep.status_code == 422 and rep.get_json()['carte_refus']['message'] == texte
    else:
        assert texte in _html.unescape(rep.get_data(as_text=True))

@pytest.mark.parametrize('voie', VOIES)
@pytest.mark.parametrize('url', ['/sinistres/ajouter'])
def test_sinistres_refus_metier_garde_son_texte_par_les_trois_voies(app_test, voie, url):
    """Documentation retirée de la version publique."""
    rep = _poster(app_test, url, {'montant_estime': '-5'}, voie)
    _verifier_texte_vu(rep, voie, "Montant estimé ne peut pas être négatif.")

@pytest.mark.parametrize('voie', VOIES)
def test_sinistres_erreur_interne_donne_le_generique_par_les_trois_voies(app_test, monkeypatch, caplog, voie):
    """Documentation retirée de la version publique."""
    import routes.sinistres as sinistres
    interne, _ = _messages()
    monkeypatch.setattr(sinistres, '_valider_saisie_sinistre', lambda formulaire: (_ for _ in ()).throw(ValueError(TEMOIN)))
    caplog.set_level(logging.WARNING)
    rep = _poster(app_test, '/sinistres/ajouter', {'montant_estime': '10'}, voie)
    if voie == 'navigation':
        assert rep.get_json()['messages'] == [interne]
    elif voie == 'carte':
        assert rep.get_json()['carte_refus']['message'] == interne
    else:
        assert interne in _html.unescape(rep.get_data(as_text=True))
    assert TEMOIN not in _html.unescape(_tout_le_texte(rep)) and TEMOIN_ASCII not in _tout_le_texte(rep)
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('voie', VOIES)
@pytest.mark.parametrize('donnees,texte', [
    ({'montant_ttc': 'abc'}, "Le montant « abc » saisi pour « Montant TTC » n'est pas un nombre valide. "
                              "Corrigez-le (exemple : 1234.56)."),
    ({'montant_ttc': '10', 'date_paiement': '31/02/2026'},
     "La date de paiement « 31/02/2026 » n'est pas une date valide : saisissez-la au format "
     "jour/mois/année, ou laissez le champ vide."),
])
def test_travaux_refus_metier_garde_son_texte_par_les_trois_voies(app_test, voie, donnees, texte):
    """Documentation retirée de la version publique."""
    rep = _poster(app_test, '/travaux/ajouter', dict(donnees, id_bien='BIEN-FICTIF'), voie)
    _verifier_texte_vu(rep, voie, texte)

def _poster_rattachement(client, monkeypatch, voie):
    import routes.documents as docs
    monkeypatch.setattr(docs, 'get_document', lambda id_document: {
        'id_document': id_document, 'type_document': 'bail', 'statut': 'Valide', 'archive': 0})
    monkeypatch.setattr(docs, 'fetchone', lambda *a, **k: {
        'id_locataire': 'LOC-FICTIF', 'id_bien_affecte': 'BIEN-FICTIF', 'identite_complete': 'Locataire fictif'})
    monkeypatch.setattr(docs, 'get_biens_par_document', lambda id_document: [])
    donnees = {'id_locataire': 'LOC-FICTIF'}
    if voie == 'carte':
        donnees['carte_interne'] = '1'
    return client.post('/documents/DOC-FICTIF/rattacher_locataire', data=donnees)

def _flashes(client):
    with client.session_transaction() as session:
        return [message for _categorie, message in session.get('_flashes', [])]

@pytest.mark.parametrize('voie', ['carte', 'classique'])
def test_documents_rattachement_refus_metier_garde_son_texte(app_test, monkeypatch, voie):
    """Documentation retirée de la version publique."""
    rep = _poster_rattachement(app_test, monkeypatch, voie)
    if voie == 'carte':
        assert rep.status_code == 422 and rep.get_json()['carte_refus']['message'] == "Locataire introuvable"
    else:
        assert rep.status_code == 400 and _flashes(app_test) == ["Locataire introuvable"]

@pytest.mark.parametrize('voie', ['carte', 'classique'])
def test_documents_rattachement_erreur_interne_donne_le_generique(app_test, monkeypatch, caplog, voie):
    """Documentation retirée de la version publique."""
    import routes.documents as docs
    interne, _ = _messages()
    monkeypatch.setattr(docs, 'valider_liaison_document_locataire',
                        lambda *a, **k: (_ for _ in ()).throw(ValueError(TEMOIN)))
    caplog.set_level(logging.WARNING)
    rep = _poster_rattachement(app_test, monkeypatch, voie)
    if voie == 'carte':
        assert rep.get_json()['carte_refus']['message'] == interne
        _sans_temoin(rep)
    else:
        assert _flashes(app_test) == [interne]
    assert TEMOIN in caplog.text

_ANCIENNE_EMPRUNTS = r'[+-]?[\d.,]*\d[\d.,]*'

SAISIES_MONTANT = ['', '-', '+', '.', ',', '.,', ',.', '+-1', '--1', '1.2.3', '12,', ',5', '12', '12,5', '2318.46', '+12,5',
                   '-0,5', '1.234', '1.234,56', '1,234.56', '12a', 'abc', '²', '١٢', '1,2,3', '..1', '5.', '–']

def _ancienne_montant_saisi(texte, euros_ou_none):
    """Documentation retirée de la version publique."""
    propre = str(texte).strip()
    if propre in ('-', '–', '—'):
        return 0
    if not re.fullmatch(_ANCIENNE_EMPRUNTS, propre):
        return None
    corps = propre.lstrip('+-')
    if len(re.findall(r'[.,]', corps)) == 1 and re.search(r'[.,]\d{3,}$', corps):
        return None
    if '.' in corps and ',' in corps and not re.fullmatch(r'\d{1,2}', re.split(r'[.,]', corps)[-1]):
        return None
    return euros_ou_none(propre)

def test_emprunts_montant_saisi_meme_ensemble_accepte(monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    from db.emprunts import montant_saisi_en_centimes
    assert len(SAISIES_MONTANT) >= 12
    forme_stricte = {'+12,5': '12,5', ',5': '0,5', '12,': '12,0', '5.': '5.0', '..1': '0..1'}

    def temoin(propre):
        return ('PASSE', propre)

    monkeypatch.setattr(helpers, 'euros_to_cents_ou_none', temoin)
    for saisie in SAISIES_MONTANT:
        attendu = _ancienne_montant_saisi(saisie, temoin)
        if saisie in forme_stricte:
            assert attendu == ('PASSE', saisie), repr(saisie)
            attendu = ('PASSE', forme_stricte[saisie])
        assert montant_saisi_en_centimes(saisie) == attendu, repr(saisie)
    assert set(forme_stricte) <= set(SAISIES_MONTANT)
    assert montant_saisi_en_centimes('.') is None and montant_saisi_en_centimes(',.') is None
    assert montant_saisi_en_centimes('12,') == ('PASSE', '12,0')

_ANCIENNE_LOYERS = r'\d+[.,]\d+|\d+'

SAISIES_INDICE = ['', '143,46', '143.46', '1.2.3', '12,', ',5', '2026 T1 143,46', 'T3-2025 142.06 puis 7', '1,2,3', '12',
                  '12.', '0,0', 'abc', '١٢٣', '1..2', '10 20,5 30.75']

def _regex_de_loyers():
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / 'db' / 'loyers.py').read_text(encoding='utf-8'))
    motifs = [noeud.args[0].value for noeud in ast.walk(arbre)
              if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) and noeud.func.attr == 'findall'
              and noeud.args and isinstance(noeud.args[0], ast.Constant) and isinstance(noeud.args[0].value, str)
              and r'\d+' in noeud.args[0].value and '[.,]' in noeud.args[0].value]
    assert len(motifs) == 1, motifs
    return motifs[0]

def test_loyers_jetons_de_l_indice_memes_jetons():
    """Documentation retirée de la version publique."""
    nouveau = _regex_de_loyers()
    assert len(SAISIES_INDICE) >= 12
    for saisie in SAISIES_INDICE:
        assert re.findall(nouveau, saisie) == re.findall(_ANCIENNE_LOYERS, saisie), repr(saisie)
    assert re.findall(nouveau, '1.2.3') == ['1.2', '3']

_REFERENCE_KBIS = re.compile(
    r'D[eé]nomination(?:\s+ou\s+raison\s+sociale)?\s*:?\s*([A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ'
    r'0-9][A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9 \-\'.&]{0,79})'
    r'|Raison\s+sociale\s*:?\s*([A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9][A-ZÉÈÊËÀÂÙÛÜÎÏÔŒÆÇ0-9 \-\'.&]{0,79})',
    re.IGNORECASE,
)

TEXTES_KBIS = [
    '', 'Dénomination : SCI DES TILLEULS', 'Denomination SCI FICTIVE', 'Dénomination ou raison sociale : ÉTABLISSEMENTS ÇA & CIE',
    'Raison sociale : SCI L\'ÉCUREUIL', 'raison sociale: sci minuscule', 'Dénomination :', 'Dénomination : - tiret',
    'Dénomination : ŒUVRES ÆOLIENNES', 'Raison sociale : SA 12-34.56 & ASSOCIÉS', 'Dénomination : ÀÂÙÛÜÎÏÔ',
    'Raison sociale : ' + 'A' * 100, 'Dénomination ou raison sociale  :  SOCIÉTÉ ÉLÈVE', 'Autre ligne sans rien',
    'Dénomination : 3 SCI', "Raison sociale : D'ARTAGNAN ET FILS",
]

def test_recherche_denomination_kbis_memes_reconnaissances():
    """Documentation retirée de la version publique."""
    from db.recherche import _PAT_DENOMINATION_KBIS as nouveau
    assert len(TEXTES_KBIS) >= 12
    for texte in TEXTES_KBIS:
        anciens = [m.groups() for m in _REFERENCE_KBIS.finditer(texte)]
        nouveaux = [m.groups() for m in nouveau.finditer(texte)]
        assert nouveaux == anciens, repr(texte)
    assert nouveau.flags & re.IGNORECASE

def test_recherche_denomination_kbis_aucune_plage_en_double():
    """Documentation retirée de la version publique."""
    from db.recherche import _PAT_DENOMINATION_KBIS as motif
    classes = re.findall(r'\[((?:[^\]\\]|\\.)*)\]', motif.pattern)
    assert len(classes) >= 4
    for contenu in classes:
        assert contenu.count('A-Z') <= 1, contenu

COUPLES = {
    'societes': 'id_societe', 'biens': 'id_bien', 'locataires': 'id_locataire', 'travaux': 'id_travaux',
    'sinistres': 'id_sinistre', 'depenses': 'id_depense', 'artisans': 'id_artisan', 'documents': 'id_document',
}

def _base_minimale():
    conn = sqlite3.connect(':memory:')
    for table, colonne in COUPLES.items():
        conn.execute(f"CREATE TABLE {table} ({colonne} TEXT PRIMARY KEY, archive INTEGER, date_archive TEXT)")
        conn.execute(f"INSERT INTO {table} VALUES ('CIBLE', 1, '2026-01-01')")
        conn.execute(f"INSERT INTO {table} VALUES ('AUTRE', 1, '2026-02-02')")
    return conn

@pytest.mark.parametrize('table,colonne', sorted(COUPLES.items()))
def test_restaurer_entite_chacun_des_huit_couples(table, colonne):
    """Documentation retirée de la version publique."""
    from db.operations import restaurer_entite
    conn = _base_minimale()
    restaurer_entite(table, colonne, 'CIBLE', conn=conn)
    assert conn.execute(f"SELECT archive, date_archive FROM {table} WHERE {colonne}='CIBLE'").fetchone() == (0, '')
    assert conn.execute(f"SELECT archive, date_archive FROM {table} WHERE {colonne}='AUTRE'").fetchone() == (1, '2026-02-02')
    for autre in COUPLES:
        if autre != table:
            assert conn.execute(f"SELECT archive FROM {autre} WHERE {COUPLES[autre]}='CIBLE'").fetchone() == (1,)

@pytest.mark.parametrize('table,colonne', [('biens', 'id_societe'), ('societes', 'id_bien'), ('inconnue', 'id_inconnu'),
                                           ('sqlite_master', 'name')])
def test_restaurer_entite_couple_inconnu_refuse(table, colonne):
    """Documentation retirée de la version publique."""
    from db.operations import restaurer_entite
    conn = _base_minimale()
    with pytest.raises(ValueError, match='Table non restaurable'):
        restaurer_entite(table, colonne, 'CIBLE', conn=conn)
    assert conn.execute("SELECT COUNT(*) FROM biens WHERE archive=0").fetchone() == (0,)

def test_restaurer_entite_requetes_constantes():
    """Documentation retirée de la version publique."""
    from db import operations
    source = (APP / 'db' / 'operations.py').read_text(encoding='utf-8')
    fonction = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == 'restaurer_entite')
    for noeud in ast.walk(fonction):
        assert not isinstance(noeud, ast.JoinedStr)
        assert not (isinstance(noeud, ast.Attribute) and noeud.attr == 'format')
        assert not (isinstance(noeud, ast.BinOp) and isinstance(noeud.op, (ast.Add, ast.Mod)))
    attendu = {(t, c): f"UPDATE {t} SET archive=0, date_archive='' WHERE {c}=?" for t, c in COUPLES.items()}
    assert operations._REQUETES_RESTAURATION == attendu

def test_restauration_parite_avec_la_liste_blanche_de_la_route():
    """Documentation retirée de la version publique."""
    from db import operations
    arbre = ast.parse((APP / 'routes' / 'parametres.py').read_text(encoding='utf-8'))
    fonction = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == 'archives_restaurer')
    affectation = next(n for n in ast.walk(fonction) if isinstance(n, ast.Assign)
                       and any(_est_la_variable(c, 'tables_autorisees') for c in n.targets))
    liste_blanche = ast.literal_eval(affectation.value)
    assert set(operations._REQUETES_RESTAURATION) == set(liste_blanche.items())
    assert len(liste_blanche) == 8
