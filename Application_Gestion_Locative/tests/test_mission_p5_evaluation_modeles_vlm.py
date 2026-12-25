"""Documentation retirée de la version publique."""
from __future__ import annotations

from unittest.mock import patch

import pytest

def test_t1_famille_modele_detecte_gemma():
    from services.gemma_client import _famille_modele
    assert _famille_modele('gemma4:e4b') == 'gemma'
    assert _famille_modele('gemma4:e2b') == 'gemma'
    assert _famille_modele('gemma4:latest') == 'gemma'
    assert _famille_modele(None) == 'gemma'
    assert _famille_modele('') == 'gemma'

def test_t1_famille_modele_detecte_qwen():
    from services.gemma_client import _famille_modele
    assert _famille_modele('qwen3-vl:4b') == 'qwen'
    assert _famille_modele('qwen3-vl:8b') == 'qwen'
    assert _famille_modele('qwen2-vl:2b') == 'qwen'
    assert _famille_modele('qwen3-vl:latest') == 'qwen'

def test_t1_famille_modele_detecte_qianfan():
    """Documentation retirée de la version publique."""
    from services.gemma_client import _famille_modele
    assert _famille_modele('maternion/Qianfan-OCR:4b') == 'qianfan'
    assert _famille_modele('maternion/qianfan-ocr:4b') == 'qianfan'

def test_t1_famille_modele_detecte_minicpm():
    from services.gemma_client import _famille_modele
    assert _famille_modele('openbmb/minicpm-v4.5:8b') == 'minicpm'
    assert _famille_modele('openbmb/MiniCPM-V4.5:8b') == 'minicpm'

def test_t1_famille_modele_detecte_paddleocr():
    from services.gemma_client import _famille_modele
    assert _famille_modele('MedAIBase/PaddleOCR-VL') == 'paddleocr'
    assert _famille_modele('paddleocr-vl:1.5') == 'paddleocr'

def test_t2_parametres_gemma_sans_num_ctx_force():
    """Documentation retirée de la version publique."""
    from services.gemma_client import _parametres_ollama_pour_modele
    p = _parametres_ollama_pour_modele('gemma4:e4b')
    assert p.get('temperature') == 0.0
    assert p.get('format') == 'json'
    assert 'num_ctx' not in p

def test_t2_parametres_qwen_num_ctx_16384_num_predict_4096():
    from services.gemma_client import _parametres_ollama_pour_modele
    for tag in ('qwen3-vl:4b', 'qwen3-vl:8b'):
        p = _parametres_ollama_pour_modele(tag)
        assert p.get('temperature') == 0.0
        assert p.get('format') == 'json'
        assert p.get('num_ctx') == 16384
        assert p.get('num_predict') >= 4096

def test_t2_parametres_qianfan_herite_cadrage_qwen():
    """Documentation retirée de la version publique."""
    from services.gemma_client import _parametres_ollama_pour_modele
    p = _parametres_ollama_pour_modele('maternion/Qianfan-OCR:4b')
    assert p.get('temperature') == 0.0
    assert p.get('format') == 'json'
    assert p.get('num_ctx') == 16384
    assert p.get('num_predict') >= 4096

def test_t2_parametres_minicpm_contexte_plus_court():
    """Documentation retirée de la version publique."""
    from services.gemma_client import _parametres_ollama_pour_modele
    p = _parametres_ollama_pour_modele('openbmb/minicpm-v4.5:8b')
    assert p.get('temperature') == 0.0
    assert p.get('format') == 'json'
    assert p.get('num_ctx') == 8192

    assert p.get('num_predict') == 2048

def test_t2_appel_ollama_think_false_qianfan(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.gemma_client as gc

    payloads_captures: list[dict] = []

    class ReponseFactice:
        status_code = 200

        def json(self):
            return {'message': {'content': '{"type_document": "Autre"}'}}

    def faux_post(url, json, timeout):  # noqa: ARG001
        payloads_captures.append(dict(json))
        return ReponseFactice()

    monkeypatch.setattr(gc.requests, 'post', faux_post)

    gc._appel_ollama(
        base_url='http://127.0.0.1:11434',
        modele='maternion/Qianfan-OCR:4b',
        prompt_systeme='PROMPT',
        texte_natif='',
        images_b64=['FAUX_B64'],
        timeout=30,
    )

    assert len(payloads_captures) == 1
    assert payloads_captures[0].get('think') is False, (
        "Qianfan (base Qwen3-4B) doit recevoir think=False pour eviter le "
        "burn de tokens en reasoning interne."
    )

def test_t2_appel_ollama_sans_think_pour_minicpm(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.gemma_client as gc

    payloads_captures: list[dict] = []

    class ReponseFactice:
        status_code = 200

        def json(self):
            return {'message': {'content': '{"type_document": "Autre"}'}}

    def faux_post(url, json, timeout):  # noqa: ARG001
        payloads_captures.append(dict(json))
        return ReponseFactice()

    monkeypatch.setattr(gc.requests, 'post', faux_post)

    gc._appel_ollama(
        base_url='http://127.0.0.1:11434',
        modele='openbmb/minicpm-v4.5:8b',
        prompt_systeme='PROMPT',
        texte_natif='',
        images_b64=['FAUX_B64'],
        timeout=30,
    )

    assert len(payloads_captures) == 1
    assert 'think' not in payloads_captures[0], (
        "MiniCPM ne doit pas recevoir think=False (pas de mode reasoning "
        "Ollama)."
    )

@pytest.mark.parametrize('modele,prompt_attendu', [
    ('qwen3-vl:8b',                  'construire_prompt_qwen_optimise'),
    ('maternion/Qianfan-OCR:4b',     'construire_prompt_qianfan'),
    ('openbmb/minicpm-v4.5:8b',      'construire_prompt_minicpm'),
])
def test_t3_analyser_document_route_prompt_par_famille(
    tmp_path, modele, prompt_attendu,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    pdf_factice = tmp_path / 'doc.pdf'
    pdf_factice.write_bytes(b'%PDF-1.4 fake')

    appels: dict[str, int] = {
        'construire_prompt_qwen_optimise': 0,
        'construire_prompt_qianfan': 0,
        'construire_prompt_minicpm': 0,
        'construire_prompt_import_enrichi': 0,
    }

    def faire_faux(nom: str):
        def _fake(*_a, **_kw):
            appels[nom] += 1
            return f'PROMPT_{nom.upper()}'
        return _fake

    with patch.object(gic, '_detecter_ollama', return_value=[modele]), \
         patch.object(gic, '_selectionner_modele_ollama', return_value=modele), \
         patch.object(gic, 'lire_modele_selectionne', return_value=modele), \
         patch.object(gic, '_preparer_donnees_multimodales',
                      return_value=(['BASE64_FAUX'], '', 1)), \
         patch.object(gic, 'construire_prompt_qwen_optimise',
                      side_effect=faire_faux('construire_prompt_qwen_optimise')), \
         patch.object(gic, 'construire_prompt_qianfan',
                      side_effect=faire_faux('construire_prompt_qianfan')), \
         patch.object(gic, 'construire_prompt_minicpm',
                      side_effect=faire_faux('construire_prompt_minicpm')), \
         patch.object(gic, 'construire_prompt_import_enrichi',
                      side_effect=faire_faux('construire_prompt_import_enrichi')), \
         patch.object(gic, '_appel_ollama',
                      return_value='{"type_document": "Autre"}'):
        res = gic.analyser_document(str(pdf_factice))

    assert res['statut'] == 'ok'
    assert appels[prompt_attendu] == 1, (
        f"Pour modele={modele!r}, la fonction {prompt_attendu} devait "
        f"etre appelee exactement une fois. Appels observes : {appels}"
    )

    for nom, n in appels.items():
        if nom == prompt_attendu:
            continue
        assert n == 0, (
            f"Pour modele={modele!r}, {nom} a ete appelee {n} fois "
            "(doit etre 0)."
        )

def test_t4_prompt_qianfan_contient_types_canoniques_et_est_concis():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import construire_prompt_qianfan

    societes = [{'id_societe': 'SOC-TAMARIX', 'nom_societe': 'SCI TAMARINS'}]
    biens = [{'id_bien': 'BIEN-TAMARIX', 'adresse_complete': '7 allée des Tests'}]
    p = construire_prompt_qianfan(societes=societes, biens=biens)

    assert len(p) <= 2000, f"Prompt Qianfan trop long : {len(p)} chars"
    assert 'Facture travaux' in p
    assert 'Quittance loyer recue' in p or 'Quittance' in p
    assert 'SCI TAMARINS' in p
    assert 'SOC-TAMARIX' in p

    assert 'Extract' in p or 'JSON' in p

def test_t4_prompt_minicpm_insiste_sur_json_et_contient_types():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import construire_prompt_minicpm

    p = construire_prompt_minicpm(societes=[], biens=[])

    assert 'JSON' in p
    assert 'markdown' in p.lower()

    assert 'Facture travaux' in p
    assert 'Assurance PNO' in p or 'PNO' in p

def test_t4_famille_modele_import_iso_gemma_client():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _famille_modele_import
    from services.gemma_client import _famille_modele

    cas = [
        'gemma4:e4b',
        'qwen3-vl:4b',
        'qwen3-vl:8b',
        'maternion/Qianfan-OCR:4b',
        'openbmb/minicpm-v4.5:8b',
        'MedAIBase/PaddleOCR-VL',
        None,
        '',
    ]
    for m in cas:
        assert _famille_modele_import(m) == _famille_modele(m), (
            f"Divergence de famille pour {m!r} : "
            f"import_client={_famille_modele_import(m)!r} vs "
            f"gemma_client={_famille_modele(m)!r}"
        )

def test_t5_ui_parametres_gemma_contient_radios_4_nouveaux_modeles():
    """Documentation retirée de la version publique."""
    from pathlib import Path

    template = (
        Path(__file__).resolve().parent.parent
        / 'templates' / 'parametres_gemma.html'
    )
    html = template.read_text(encoding='utf-8')

    assert 'value="qwen3-vl:8b"' in html
    assert 'value="maternion/qianfan-ocr:4b"' in html
    assert 'value="openbmb/minicpm-v4.5:8b"' in html

    assert 'qwen8b_disponible' in html
    assert 'qianfan_disponible' in html
    assert 'minicpm_disponible' in html

    assert 'PaddleOCR' in html

def test_t5_modeles_selectionnables_contient_4_nouveaux():
    from services.gemma_client import MODELES_SELECTIONNABLES
    assert 'qwen3-vl:8b' in MODELES_SELECTIONNABLES
    assert 'maternion/qianfan-ocr:4b' in MODELES_SELECTIONNABLES
    assert 'openbmb/minicpm-v4.5:8b' in MODELES_SELECTIONNABLES

def test_t5_selectionner_modele_force_qwen8b():
    """Documentation retirée de la version publique."""
    from services.gemma_client import _selectionner_modele_ollama

    r = _selectionner_modele_ollama(
        ['qwen3-vl:8b', 'gemma4:e4b'], selectionne='qwen3-vl:8b',
    )
    assert r == 'qwen3-vl:8b'

    r = _selectionner_modele_ollama(
        ['qwen3-vl:4b', 'gemma4:e4b'], selectionne='qwen3-vl:8b',
    )
    assert r is None

def test_t5_selectionner_modele_force_qianfan():
    from services.gemma_client import _selectionner_modele_ollama
    r = _selectionner_modele_ollama(
        ['maternion/Qianfan-OCR:4b', 'gemma4:e4b'],
        selectionne='maternion/qianfan-ocr:4b',
    )
    assert r == 'maternion/Qianfan-OCR:4b'

def test_t5_selectionner_modele_force_minicpm():
    from services.gemma_client import _selectionner_modele_ollama
    r = _selectionner_modele_ollama(
        ['openbmb/minicpm-v4.5:8b', 'gemma4:e4b'],
        selectionne='openbmb/minicpm-v4.5:8b',
    )
    assert r == 'openbmb/minicpm-v4.5:8b'

def test_t6_paddleocr_est_disponible_false_sans_tag():
    from services.paddleocr_client import est_disponible
    assert est_disponible(None) is False
    assert est_disponible([]) is False
    assert est_disponible(['gemma4:e4b', 'qwen3-vl:8b']) is False

def test_t6_paddleocr_analyser_document_retourne_erreur_gracieuse():
    from services.paddleocr_client import analyser_document_paddleocr
    r = analyser_document_paddleocr('/chemin/imaginaire.pdf')
    assert r['statut'] == 'erreur'
    assert 'PaddleOCR-VL' in (r.get('erreur') or '')
    assert r['donnees'] == {}
    assert r['runtime_utilise'] is None

def test_t7_non_regression_gemma_toujours_prompt_enrichi(tmp_path):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    pdf_factice = tmp_path / 'doc.pdf'
    pdf_factice.write_bytes(b'%PDF-1.4 fake')

    appels = {'enrichi': 0, 'qwen': 0, 'qianfan': 0, 'minicpm': 0}

    with patch.object(gic, '_detecter_ollama', return_value=['gemma4:e4b']), \
         patch.object(gic, '_selectionner_modele_ollama', return_value='gemma4:e4b'), \
         patch.object(gic, 'lire_modele_selectionne', return_value='gemma4:e4b'), \
         patch.object(gic, '_preparer_donnees_multimodales',
                      return_value=(['BASE64_FAUX'], '', 1)), \
         patch.object(gic, 'construire_prompt_import_enrichi',
                      side_effect=lambda *a, **kw: appels.__setitem__('enrichi', appels['enrichi'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_qwen_optimise',
                      side_effect=lambda *a, **kw: appels.__setitem__('qwen', appels['qwen'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_qianfan',
                      side_effect=lambda *a, **kw: appels.__setitem__('qianfan', appels['qianfan'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_minicpm',
                      side_effect=lambda *a, **kw: appels.__setitem__('minicpm', appels['minicpm'] + 1) or 'PROMPT'), \
         patch.object(gic, '_appel_ollama',
                      return_value='{"type_document": "Autre"}'):
        gic.analyser_document(str(pdf_factice))

    assert appels == {'enrichi': 1, 'qwen': 0, 'qianfan': 0, 'minicpm': 0}

def test_t7_non_regression_qwen4b_toujours_prompt_qwen_optimise(tmp_path):
    import services.ia.gemma_import_client as gic

    pdf_factice = tmp_path / 'doc.pdf'
    pdf_factice.write_bytes(b'%PDF-1.4 fake')

    appels = {'enrichi': 0, 'qwen': 0, 'qianfan': 0, 'minicpm': 0}

    with patch.object(gic, '_detecter_ollama', return_value=['qwen3-vl:4b']), \
         patch.object(gic, '_selectionner_modele_ollama', return_value='qwen3-vl:4b'), \
         patch.object(gic, 'lire_modele_selectionne', return_value='qwen3-vl:4b'), \
         patch.object(gic, '_preparer_donnees_multimodales',
                      return_value=(['BASE64_FAUX'], '', 1)), \
         patch.object(gic, 'construire_prompt_import_enrichi',
                      side_effect=lambda *a, **kw: appels.__setitem__('enrichi', appels['enrichi'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_qwen_optimise',
                      side_effect=lambda *a, **kw: appels.__setitem__('qwen', appels['qwen'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_qianfan',
                      side_effect=lambda *a, **kw: appels.__setitem__('qianfan', appels['qianfan'] + 1) or 'PROMPT'), \
         patch.object(gic, 'construire_prompt_minicpm',
                      side_effect=lambda *a, **kw: appels.__setitem__('minicpm', appels['minicpm'] + 1) or 'PROMPT'), \
         patch.object(gic, '_appel_ollama',
                      return_value='{"type_document": "Autre"}'):
        gic.analyser_document(str(pdf_factice))

    assert appels == {'enrichi': 0, 'qwen': 1, 'qianfan': 0, 'minicpm': 0}
