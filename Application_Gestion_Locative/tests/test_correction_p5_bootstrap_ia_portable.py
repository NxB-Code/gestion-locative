"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys
import time
from unittest.mock import patch, MagicMock

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

@pytest.fixture(autouse=True)
def _reset_etat_bootstrap():
    """Documentation retirée de la version publique."""
    from services.bootstrap_ollama import reinitialiser_etat_bootstrap
    reinitialiser_etat_bootstrap()
    yield
    reinitialiser_etat_bootstrap()

def test_t1_verifier_modele_deja_present():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lister_modeles_ollama',
                      return_value=['maternion/qianfan-ocr:4b', 'gemma4:e4b']):

        with patch.object(boot, '_executer_ollama_pull') as pull_mock:
            result = boot.verifier_modele_ou_pull(
                'maternion/qianfan-ocr:4b', pull_si_absent=True,
            )
            pull_mock.assert_not_called()

    assert result['statut'] == 'present'
    assert result['modele'] == 'maternion/qianfan-ocr:4b'

def test_t2_verifier_modele_absent_pull_reussit():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lister_modeles_ollama',
                      return_value=['autre:tag']):
        with patch.object(boot, '_executer_ollama_pull',
                          return_value=(True, '')) as pull_mock:
            result = boot.verifier_modele_ou_pull(
                'qwen3-vl:4b-instruct',
                pull_si_absent=True,
                timeout_pull_s=30,
            )
            pull_mock.assert_called_once_with('qwen3-vl:4b-instruct', 30)

    assert result['statut'] == 'pulled'
    assert result['modele'] == 'qwen3-vl:4b-instruct'
    assert 'duree_s' in result

def test_t3_verifier_modele_absent_pull_echoue():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lister_modeles_ollama',
                      return_value=[]):
        with patch.object(boot, '_executer_ollama_pull',
                          return_value=(False, 'Reseau coupe')):
            result = boot.verifier_modele_ou_pull(
                'qwen3-vl:4b-instruct',
                pull_si_absent=True,
            )

    assert result['statut'] == 'echec'
    assert result['modele'] == 'qwen3-vl:4b-instruct'
    assert 'raison' in result
    assert 'Reseau coupe' in result['raison']

def test_t3b_verifier_modele_ollama_ko():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lister_modeles_ollama', return_value=None):
        result = boot.verifier_modele_ou_pull(
            'qwen3-vl:4b-instruct', pull_si_absent=True,
        )

    assert result['statut'] == 'echec'
    assert "n'est pas joignable" in result['raison']

def test_t3c_verifier_modele_pull_refuse_hors_liste():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lister_modeles_ollama', return_value=[]):
        with patch.object(boot, '_executer_ollama_pull') as pull_mock:
            result = boot.verifier_modele_ou_pull(
                'qwen3-vl:8b',
                pull_si_absent=True,
            )
            pull_mock.assert_not_called()

    assert result['statut'] == 'echec'
    assert 'Pull non autorise' in result['raison']

def test_t4_bootstrap_cible_qianfan_presente():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lire_modele_selectionne_safe',
                      return_value='maternion/qianfan-ocr:4b'):
        with patch.object(boot, '_lister_modeles_ollama',
                          return_value=['maternion/qianfan-ocr:4b']):
            resultat = boot.bootstrap_modele_actif()

    assert resultat['statut'] == 'present'
    assert resultat['modele_actif'] == 'maternion/qianfan-ocr:4b'

    etat = boot.get_etat_bootstrap()
    assert etat['statut'] == 'present'
    assert etat['modele_actif'] == 'maternion/qianfan-ocr:4b'

def test_t5_bootstrap_fallback_gemma():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    ollama_lists = [
        ['gemma4:e4b'],
        ['gemma4:e4b'],
    ]

    with patch.object(boot, '_lire_modele_selectionne_safe',
                      return_value='maternion/qianfan-ocr:4b'):
        with patch.object(boot, '_lister_modeles_ollama',
                          side_effect=ollama_lists):
            with patch.object(
                boot, '_executer_ollama_pull',
                return_value=(False, 'Reseau KO'),
            ):
                resultat = boot.bootstrap_modele_actif()

    assert resultat['statut'] == 'fallback_gemma'
    assert resultat['modele_actif'] == boot.MODELE_FALLBACK_GEMMA
    assert resultat['modele_cible'] == 'maternion/qianfan-ocr:4b'

    etat = boot.get_etat_bootstrap()
    assert etat['statut'] == 'fallback_gemma'
    assert etat['modele_actif'] == 'gemma4:e4b'

def test_t6_bootstrap_critique_tout_absent():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    with patch.object(boot, '_lire_modele_selectionne_safe',
                      return_value='maternion/qianfan-ocr:4b'):
        with patch.object(boot, '_lister_modeles_ollama',
                          return_value=[]):
            with patch.object(
                boot, '_executer_ollama_pull',
                return_value=(False, 'Ollama eteint'),
            ):
                resultat = boot.bootstrap_modele_actif()

    assert resultat['statut'] == 'critique'
    assert resultat['modele_actif'] is None

    etat = boot.get_etat_bootstrap()
    assert etat['statut'] == 'critique'
    assert etat['message'] and 'indisponible' in etat['message'].lower()

def test_t7_appel_ollama_retry_succes_3e():
    """Documentation retirée de la version publique."""
    from services import gemma_client

    compteur = {'appels': 0}

    def _fake_appel_une_fois(**kwargs):
        compteur['appels'] += 1
        if compteur['appels'] < 3:
            raise ConnectionError(
                f"tentative {compteur['appels']} : port 11434 ferme"
            )
        return '{"ok": true}'

    with patch.object(gemma_client, '_appel_ollama_une_fois',
                      side_effect=_fake_appel_une_fois):
        with patch.object(gemma_client.time, 'sleep'):
            resultat = gemma_client._appel_ollama(
                base_url='http://127.0.0.1:11434',
                modele='gemma4:e4b',
                prompt_systeme='sys',
                texte_natif='',
                images_b64=[],
                timeout=10.0,
            )

    assert resultat == '{"ok": true}'
    assert compteur['appels'] == 3

def test_t8_appel_ollama_retry_epuise():
    """Documentation retirée de la version publique."""
    from services import gemma_client

    compteur = {'appels': 0}

    def _toujours_timeout(**kwargs):
        compteur['appels'] += 1
        raise TimeoutError(f"timed out (tentative {compteur['appels']})")

    with patch.object(gemma_client, '_appel_ollama_une_fois',
                      side_effect=_toujours_timeout):
        with patch.object(gemma_client.time, 'sleep'):
            with pytest.raises(RuntimeError) as exc_info:
                gemma_client._appel_ollama(
                    base_url='http://127.0.0.1:11434',
                    modele='gemma4:e4b',
                    prompt_systeme='sys',
                    texte_natif='',
                    images_b64=[],
                    timeout=10.0,
                )

    assert compteur['appels'] == 3

    assert 'tentatives' in str(exc_info.value).lower()

def test_t8b_appel_ollama_erreur_non_transitoire_pas_de_retry():
    """Documentation retirée de la version publique."""
    from services import gemma_client

    compteur = {'appels': 0}

    def _erreur_http(**kwargs):
        compteur['appels'] += 1
        raise RuntimeError('Ollama HTTP 500 : internal server error')

    with patch.object(gemma_client, '_appel_ollama_une_fois',
                      side_effect=_erreur_http):
        with patch.object(gemma_client.time, 'sleep'):
            with pytest.raises(RuntimeError):
                gemma_client._appel_ollama(
                    base_url='http://127.0.0.1:11434',
                    modele='gemma4:e4b',
                    prompt_systeme='sys',
                    texte_natif='',
                    images_b64=[],
                    timeout=10.0,
                )

    assert compteur['appels'] == 1

def _app_flask_test():
    """Documentation retirée de la version publique."""
    from flask import Flask
    from routes.api_ia import bp as api_ia_bp
    app = Flask(__name__)
    app.register_blueprint(api_ia_bp)
    return app

def test_t9_endpoint_api_ia_statut_present():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    app = _app_flask_test()

    boot._ETAT_GLOBAL.set(
        statut='present',
        modele_actif='maternion/qianfan-ocr:4b',
        modele_cible='maternion/qianfan-ocr:4b',
        progression_pct=100,
        message='Modele operationnel.',
    )

    with app.test_client() as client:
        resp = client.get('/api/ia/statut')

    assert resp.status_code == 200
    data = resp.get_json()
    assert data['statut'] == 'present'
    assert data['modele_actif'] == 'maternion/qianfan-ocr:4b'
    assert data['modele_cible'] == 'maternion/qianfan-ocr:4b'
    assert data['progression_pct'] == 100

    assert 'derniere_maj_ts' not in data

def test_t9b_endpoint_api_ia_statut_pulling():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    app = _app_flask_test()

    boot._ETAT_GLOBAL.set(
        statut='pulling',
        modele_cible='maternion/qianfan-ocr:4b',
        progression_pct=45,
        message='Telechargement Qianfan-OCR : 45%',
    )

    with app.test_client() as client:
        resp = client.get('/api/ia/statut')

    data = resp.get_json()
    assert data['statut'] == 'pulling'
    assert data['progression_pct'] == 45
    assert 'Telechargement' in data['message']

def test_t10_demarrer_bootstrap_async_non_bloquant():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    def _bootstrap_long(**kwargs):

        time.sleep(1.0)
        return {'statut': 'present', 'modele_actif': 'gemma4:e4b',
                'modele_cible': 'gemma4:e4b', 'message': 'OK'}

    with patch.object(boot, 'bootstrap_modele_actif',
                      side_effect=_bootstrap_long):
        t0 = time.time()
        thread = boot.demarrer_bootstrap_async()
        duree_appel = time.time() - t0

    assert duree_appel < 0.3, (
        f"demarrer_bootstrap_async a bloque {duree_appel:.3f}s, attendu < 0.3s"
    )
    assert thread.is_alive() or thread.daemon, (
        "Le thread doit etre demon (pour ne pas bloquer l'arret Flask)"
    )
    assert thread.daemon, "Le thread DOIT etre demon"

def test_t10b_bootstrap_async_catche_exception_interne():
    """Documentation retirée de la version publique."""
    from services import bootstrap_ollama as boot

    def _bootstrap_crash(**kwargs):
        raise RuntimeError('crash interne bootstrap')

    with patch.object(boot, 'bootstrap_modele_actif',
                      side_effect=_bootstrap_crash):
        thread = boot.demarrer_bootstrap_async()
        thread.join(timeout=2.0)

    etat = boot.get_etat_bootstrap()
    assert etat['statut'] == 'critique'
    assert 'erreur interne' in (etat['message'] or '').lower()

def test_t11_flash_ollama_indisponible_route_analyser(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    import importlib
    import io

    if 'app' in sys.modules:
        del sys.modules['app']
    import app as flask_app_module
    flask_app = flask_app_module.app
    flask_app.config['TESTING'] = True
    flask_app.config['WTF_CSRF_ENABLED'] = False
    flask_app.secret_key = 'test-secret'

    from services.ia import gemma_import_client

    def _fake_analyser(chemin, **kwargs):
        return {
            'statut': 'erreur',
            'erreur': "Ollama n'est pas joignable sur 127.0.0.1:11434.",
            'donnees': {},
        }

    client = flask_app.test_client()
    pdf_bytes = b'%PDF-1.4\n%fake pdf for test\n%%EOF'

    with patch.object(gemma_import_client, 'analyser_document',
                      side_effect=_fake_analyser):
        resp = client.post(
            '/documents/importer/analyser',
            data={
                'fichier': (io.BytesIO(pdf_bytes), 'test.pdf'),
            },
            content_type='multipart/form-data',
            follow_redirects=False,
        )

    assert resp.status_code in (302, 303)
    location = resp.headers.get('Location', '')
    assert '/documents/importer/preview/' in location

    with client.session_transaction() as sess:
        flashes = sess.get('_flashes') or []

    messages = [m for (_, m) in flashes]
    message_clair = any(
        ("lecture automatique n'est pas disponible" in m and 'est gardé' in m)
        for m in messages
    )
    assert message_clair, (
        f"Flash utilisateur clair attendu (lecture indisponible, fichier gardé). "
        f"Flashes recus : {flashes}"
    )

def test_t12_bandeau_include_dans_base_html():
    """Documentation retirée de la version publique."""
    chemin_base = os.path.join(
        _RACINE, 'templates', 'base.html',
    )
    with open(chemin_base, encoding='utf-8') as f:
        contenu = f.read()
    assert '_bandeau_ia_statut.html' in contenu, (
        "base.html doit inclure _bandeau_ia_statut.html"
    )

def test_t12b_fragment_bandeau_structure():
    """Documentation retirée de la version publique."""
    chemin_fragment = os.path.join(
        _RACINE, 'templates', '_bandeau_ia_statut.html',
    )
    with open(chemin_fragment, encoding='utf-8') as f:
        contenu = f.read()
    for ident in (
        'bandeau-ia-statut',
        'bandeau-ia-contenu',
        'bandeau-ia-icon',
        'bandeau-ia-message',
        'bandeau-ia-progress',
    ):
        assert ident in contenu, (
            f"id `{ident}` attendu dans _bandeau_ia_statut.html"
        )

    assert 'bandeau_ia_statut.js' in contenu

def test_t12c_js_polling_present():
    """Documentation retirée de la version publique."""
    chemin_js = os.path.join(
        _RACINE, 'static', 'js', 'bandeau_ia_statut.js',
    )
    with open(chemin_js, encoding='utf-8') as f:
        contenu = f.read()
    assert '/api/ia/statut' in contenu
    assert 'setInterval' in contenu

    for etat in ('pulling', 'fallback_gemma', 'critique', 'present'):
        assert etat in contenu, f"Le JS doit gerer l'etat `{etat}`"
