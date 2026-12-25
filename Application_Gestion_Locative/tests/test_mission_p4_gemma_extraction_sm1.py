"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys
import sqlite3

import pytest
from flask import Flask
from flask import url_for as _flask_url_for
from werkzeug.routing import BuildError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

def _tolerant_url_for(endpoint, **values):
    """Documentation retirée de la version publique."""
    try:
        return _flask_url_for(endpoint, **values)
    except BuildError:
        return '#'

def _build_app_parametres():
    """Documentation retirée de la version publique."""
    from routes import parametres as mod_parametres
    from helpers import cents_to_euros as _c2e

    tpl_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
    app = Flask(__name__, template_folder=tpl_dir)
    app.secret_key = "cle-test-p4-sm1"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_env.filters['cents_to_euros'] = _c2e
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr

    app.jinja_env.globals['csrf_token'] = lambda: 'test-csrf-token'

    app.jinja_env.globals['url_for'] = _tolerant_url_for
    app.register_blueprint(mod_parametres.bp)
    return app

def _build_app_locatif():
    """Documentation retirée de la version publique."""
    from routes.locatif import bp as locatif_bp
    from helpers import cents_to_euros as _c2e

    tpl_dir = os.path.join(os.path.dirname(__file__), "..", "templates")
    app = Flask(__name__, template_folder=tpl_dir)
    app.secret_key = "cle-test-p4-sm1"
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_env.filters['cents_to_euros'] = _c2e
    app.jinja_env.filters["montant_fr"] = __import__("helpers").montant_fr

    app.jinja_env.globals['csrf_token'] = lambda: 'test-csrf-token'

    app.jinja_env.globals['url_for'] = _tolerant_url_for
    app.register_blueprint(locatif_bp)
    return app

def _init_db_test(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    from db import core as db_core

    donnees_dir = tmp_path / "donnees"
    donnees_dir.mkdir()
    db_path = str(donnees_dir / "gestion.db")
    monkeypatch.setattr(db_core, 'DB_PATH', db_path)
    monkeypatch.setattr(database, 'DB_PATH', db_path)
    database.init_db()
    return db_path

def test_1_gemma_client_importable():
    """Documentation retirée de la version publique."""
    from services.gemma_client import GemmaClient  # noqa: F401
    from services.gemma_client import (  # noqa: F401
        demarrer_llama_server,
        arreter_llama_server,
        get_chemins_gemma,
        resoudre_chemin_modele,
        POSTES_GEMMA_STANDARDS,
    )
    assert GemmaClient is not None
    assert len(POSTES_GEMMA_STANDARDS) == 11, "11 postes standards attendus"

def test_2_fallback_runtime_indisponible():
    """Documentation retirée de la version publique."""
    from services.gemma_client import GemmaClient

    client = GemmaClient(base_url='http://127.0.0.1:9999', timeout_ping=0.5)

    resultat = client.est_disponible()
    assert resultat is False, "est_disponible() doit retourner False si le service ne repond pas"

def test_2b_fallback_extraction_runtime_absent(tmp_path):
    """Documentation retirée de la version publique."""
    from services.gemma_client import GemmaClient

    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    client = GemmaClient(base_url='http://127.0.0.1:9998', timeout_ping=0.5)
    res = client.extraire_decompte_syndic(str(fake_pdf))
    assert res['statut'] == 'erreur'
    assert res['lignes'] == []
    assert 'indisponible' in (res['erreur'] or '').lower() or 'erreur' in (res['erreur'] or '').lower()

def test_3_parametres_gemma_seed_apres_init_db(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = _init_db_test(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT cle, valeur FROM parametres WHERE cle IN ('gemma_actif','gemma_modele_actif','gemma_port')"
    ).fetchall()
    conn.close()

    params = {r['cle']: r['valeur'] for r in rows}
    assert params.get('gemma_actif') == '0', "gemma_actif doit valoir '0' par defaut"
    assert params.get('gemma_modele_actif') == 'e2b', "gemma_modele_actif doit valoir 'e2b' par defaut"
    assert params.get('gemma_port') == '8081', "gemma_port doit valoir '8081' par defaut"

def test_4_route_analyse_sans_fichier(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = _init_db_test(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE parametres SET valeur='1' WHERE cle='gemma_actif'")
    conn.commit()
    conn.close()

    app = _build_app_locatif()
    with app.test_client() as client:
        resp = client.post('/regularisation/gemma/analyser', data={})
    assert resp.status_code == 400, f"Attendu 400, obtenu {resp.status_code}"
    data = resp.get_json()
    assert data is not None, "Reponse doit etre JSON"
    assert data['statut'] == 'erreur'
    assert 'fichier' in data['erreur'].lower()

def test_5_route_analyse_gemma_desactive(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = _init_db_test(tmp_path, monkeypatch)

    app = _build_app_locatif()
    with app.test_client() as client:
        import io as _io
        resp = client.post(
            '/regularisation/gemma/analyser',
            data={
                'decompte_syndic_fichier': (_io.BytesIO(b'%PDF-1.4\n%%EOF\n'), 'fake.pdf'),
            },
            content_type='multipart/form-data',
        )
    assert resp.status_code == 503, f"Attendu 503, obtenu {resp.status_code}"
    data = resp.get_json()
    assert data is not None
    assert data['statut'] == 'erreur'

    assert data['erreur'] == 'La lecture automatique viendra dans une prochaine version : complétez les champs.'
    assert data['lignes'] == []

def test_6_hub_parametres_contient_carte_ia_locale():
    """Documentation retirée de la version publique."""
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "templates", "parametres_hub.html"
    )
    with open(chemin, encoding="utf-8") as f:
        source = f.read()
    assert 'IA locale' in source, "Libelle 'IA locale' attendu dans le hub"
    assert 'parametres_gemma' in source, "Endpoint parametres_gemma attendu dans le hub"

def test_7_page_parametres_gemma_accessible(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    _init_db_test(tmp_path, monkeypatch)

    app = _build_app_parametres()
    with app.test_client() as client:
        resp = client.get('/parametres/gemma')
    assert resp.status_code == 200, f"Attendu 200, obtenu {resp.status_code}"
    html = resp.get_data(as_text=True)
    assert 'Gemma' in html

    assert ('Service actif' in html
            or 'Service inactif' in html
            or 'Modele' in html
            or 'Modèle' in html)

def test_8_formulaire_regul_affiche_bouton_gemma(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    _init_db_test(tmp_path, monkeypatch)

    app = _build_app_locatif()
    with app.test_client() as client:
        resp = client.get('/regularisation/ajouter')
    assert resp.status_code == 200, f"Attendu 200, obtenu {resp.status_code}"
    html = resp.get_data(as_text=True)
    assert 'btn-gemma-analyser' in html, "Bouton Gemma absent du formulaire"
    assert 'bi-robot' in html, "Icone robot absente du bouton"

    assert 'disabled' in html.split('btn-gemma-analyser')[1][:500], \
        "Le bouton Gemma doit etre disabled tant que gemma_actif=0"

def test_9_compatibilite_v1_creation_regul_sans_gemma(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    db_path = _init_db_test(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc1','SCI Test')")
    conn.execute("""INSERT OR IGNORE INTO biens
        (id_bien, adresse_complete, id_societe, surface_m2)
        VALUES ('bien1','1 rue Test','soc1',50)""")
    conn.execute("""INSERT OR IGNORE INTO locataires
        (id_locataire,identite_complete,id_bien_affecte,type_charges,statut_locataire)
        VALUES ('loc1','Dupont Jean','bien1','Provision','Actif')""")
    conn.commit()
    conn.close()

    app = _build_app_locatif()
    with app.test_client() as client:
        resp = client.post('/regularisation/ajouter', data={
            'id_locataire':    'loc1',
            'annee':           '2024',
            'charges_appelees':'500.00',
            'charges_reelles': '520.00',
            'statut':          'A régulariser',
        }, follow_redirects=False)
    assert resp.status_code in (200, 302), f"Code inattendu : {resp.status_code}"

    conn2 = sqlite3.connect(db_path)
    nb = conn2.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire='loc1' AND archive=0"
    ).fetchone()[0]
    conn2.close()
    assert nb >= 1, "La regularisation V1 doit etre enregistree normalement sans Gemma"

def test_10_fallback_llama_cpp_parametres_alignes_par_famille(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.gemma_client as gemma_client

    payloads_captures = []

    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                'choices': [
                    {'message': {'content': '{"lignes": [], "meta": {}}'}}
                ]
            }

    def _fake_post(url, json, timeout):  # noqa: A002 - signature imposee par requests
        payloads_captures.append(json)
        return _FakeResponse()

    monkeypatch.setattr(gemma_client.requests, 'post', _fake_post)

    gemma_client._appel_llama_cpp(
        base_url='http://127.0.0.1:8081',
        modele='gemma-3-e2b-it-q4_k_m.gguf',
        prompt_systeme='sys',
        texte_natif='texte',
        images_b64=[],
        timeout=5,
    )
    assert len(payloads_captures) == 1
    payload_gemma = payloads_captures[0]
    assert payload_gemma['temperature'] == 0.0
    assert payload_gemma['max_tokens'] == 3072
    assert (
        payload_gemma['max_tokens']
        == gemma_client._MAX_TOKENS_FALLBACK_LLAMA_CPP_DEFAUT
    )
    assert payload_gemma['response_format'] == {'type': 'json_object'}

    parametres_gemma_origine = dict(
        gemma_client._PARAMETRES_PAR_MODELE['gemma']
    )
    monkeypatch.setitem(
        gemma_client._PARAMETRES_PAR_MODELE,
        'gemma',
        {**parametres_gemma_origine, 'temperature': 0.3, 'num_predict': 777},
    )
    gemma_client._appel_llama_cpp(
        base_url='http://127.0.0.1:8081',
        modele='gemma-3-e2b-it-q4_k_m.gguf',
        prompt_systeme='sys',
        texte_natif='texte',
        images_b64=[],
        timeout=5,
    )
    assert len(payloads_captures) == 2
    payload_patch = payloads_captures[1]
    assert payload_patch['temperature'] == 0.3, (
        "Le fallback doit suivre _PARAMETRES_PAR_MODELE, pas une valeur figee."
    )
    assert payload_patch['max_tokens'] == 777, (
        "Le fallback doit suivre num_predict quand la famille le definit."
    )
