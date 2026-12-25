"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
from unittest.mock import patch

import pytest

def _fichier_pdf_factice(tmp_path):
    chemin = tmp_path / 'document_factice.pdf'
    chemin.write_bytes(b'%PDF-1.4 fake, pas un vrai PDF')
    return str(chemin)

@pytest.mark.parametrize('famille,attendu', [
    ('gemma', 1.5),
    ('qwen', 1.0),
    ('qianfan', 1.0),
    ('minicpm', 1.0),
    ('glm_ocr', 1.0),
    ('nanonets', 1.0),
    ('dots_ocr', 1.0),
    ('paddleocr', 1.0),
    ('famille_inconnue_future', 1.0),
])
def test_a1_defauts_par_famille_inchanges(monkeypatch, famille, attendu):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    assert _resoudre_image_scale(famille) == attendu

def test_a2_famille_modele_import_vers_echelle_bout_en_bout(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import (
        _famille_modele_import, _resoudre_image_scale,
    )

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)

    cas = {
        'gemma4:e4b': 1.5,
        'qwen3-vl:4b-instruct': 1.0,
        'maternion/qianfan-ocr:4b': 1.0,
        'openbmb/minicpm-v4.5:8b': 1.0,
        'glm-ocr': 1.0,
        'yasserrmd/nanonets-ocr2-3b': 1.0,
        None: 1.5,
    }
    for modele, attendu in cas.items():
        famille = _famille_modele_import(modele)
        assert _resoudre_image_scale(famille) == attendu, (modele, famille)

def test_b1_override_absent_comportement_inchange(monkeypatch):
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    assert _resoudre_image_scale('qwen') == 1.0
    assert _resoudre_image_scale('gemma') == 1.5

def test_b2_override_vide_ignore_comme_absent(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '')
    assert _resoudre_image_scale('qwen') == 1.0

def test_b3_override_valide_remplace_familles_non_gemma(monkeypatch, caplog):
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '1.5')
    with caplog.at_level(logging.WARNING):
        resultat = _resoudre_image_scale('qwen')
    assert resultat == 1.5
    assert any('IMAGE_SCALE_OVERRIDE' in r.getMessage() for r in caplog.records), (
        "L'activation de l'override doit toujours etre logguee (jamais silencieuse)."
    )

def test_b4_override_valide_remplace_meme_gemma(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '0.8')
    assert _resoudre_image_scale('gemma') == 0.8

def test_b5_override_invalide_non_flottant_ignore(monkeypatch, caplog):
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', 'pas-un-nombre')
    with caplog.at_level(logging.WARNING):
        resultat = _resoudre_image_scale('qwen')
    assert resultat == 1.0
    assert any('IMAGE_SCALE_OVERRIDE' in r.getMessage() for r in caplog.records)

@pytest.mark.parametrize('valeur_hors_bornes', ['0.1', '2.5', '-1', '0'])
def test_b6_override_hors_bornes_ignore(monkeypatch, caplog, valeur_hors_bornes):
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', valeur_hors_bornes)
    with caplog.at_level(logging.WARNING):
        resultat = _resoudre_image_scale('qianfan')
    assert resultat == 1.0
    assert any('IMAGE_SCALE_OVERRIDE' in r.getMessage() for r in caplog.records)

def test_b7_override_bornes_incluses_acceptees(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '0.5')
    assert _resoudre_image_scale('qwen') == 0.5

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '2.0')
    assert _resoudre_image_scale('qwen') == 2.0

def test_c1_extraction_pure_expose_image_scale_utilise_defaut_non_gemma(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    chemin = _fichier_pdf_factice(tmp_path)

    with patch.object(gic, 'detecter_pdf_natif_ou_scan', return_value='scan'), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             return_value=(['b64image'], '', 1),
         ), \
         patch.object(
             gic, '_appel_ollama_borne',
             return_value='{"periode": "2026-06", "montant_eur": 850, '
                           '"locataire_nom": "MARTIN"}',
         ):
        resultat = gic.analyser_document_extraction_pure(
            chemin, 'Quittances de loyer',
            modele='qwen3-vl:4b-instruct',
        )

    assert resultat['statut'] == 'ok'
    assert 'image_scale_utilise' in resultat
    assert resultat['image_scale_utilise'] == 1.0

def test_c2_extraction_pure_expose_image_scale_utilise_defaut_gemma(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    chemin = _fichier_pdf_factice(tmp_path)

    with patch.object(gic, 'detecter_pdf_natif_ou_scan', return_value='scan'), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             return_value=(['b64image'], '', 1),
         ), \
         patch.object(
             gic, '_appel_ollama_borne',
             return_value='{"periode": "2026-06", "montant_eur": 850, '
                           '"locataire_nom": "MARTIN"}',
         ):
        resultat = gic.analyser_document_extraction_pure(
            chemin, 'Quittances de loyer',
            modele='gemma4:e4b',
        )

    assert resultat['image_scale_utilise'] == 1.5

def test_c3_extraction_pure_expose_image_scale_utilise_override(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '1.5')
    chemin = _fichier_pdf_factice(tmp_path)

    with patch.object(gic, 'detecter_pdf_natif_ou_scan', return_value='scan'), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             return_value=(['b64image'], '', 1),
         ), \
         patch.object(
             gic, '_appel_ollama_borne',
             return_value='{"periode": "2026-06", "montant_eur": 850, '
                           '"locataire_nom": "MARTIN"}',
         ):
        resultat = gic.analyser_document_extraction_pure(
            chemin, 'Quittances de loyer',
            modele='maternion/qianfan-ocr:4b',
        )

    assert resultat['image_scale_utilise'] == 1.5

def test_c4_extraction_pure_timeout_expose_image_scale_utilise(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    chemin = _fichier_pdf_factice(tmp_path)

    with patch.object(gic, 'detecter_pdf_natif_ou_scan', return_value='scan'), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             return_value=(['b64image'], '', 1),
         ), \
         patch.object(
             gic, '_appel_ollama_borne',
             side_effect=TimeoutError('Ollama timeout simule'),
         ):
        resultat = gic.analyser_document_extraction_pure(
            chemin, 'Quittances de loyer',
            modele='qwen3-vl:4b-instruct',
        )

    assert resultat['timeout_depasse'] is True
    assert resultat['verdict_local'] == 'rate_timeout'
    assert 'image_scale_utilise' in resultat
    assert resultat['image_scale_utilise'] == 1.0

def test_c5_analyser_document_legacy_expose_image_scale_utilise(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic
    import services.scan_detector as scan_detector

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    chemin = _fichier_pdf_factice(tmp_path)

    with patch.object(
             scan_detector, 'analyser_extractibilite_pdf',
             return_value={'est_scan_degrade': False},
         ), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             return_value=(['b64image'], '', 1),
         ), \
         patch.object(
             gic, '_appel_ollama',
             return_value='{"type_document": "Contrat de bail"}',
         ), \
         patch.object(
             gic, '_detecter_ollama',
             return_value=['maternion/qianfan-ocr:4b'],
         ), \
         patch.object(
             gic, '_selectionner_modele_ollama',
             return_value='maternion/qianfan-ocr:4b',
         ), \
         patch.object(
             gic, 'lire_modele_selectionne',
             return_value='maternion/qianfan-ocr:4b',
         ):
        resultat = gic.analyser_document(chemin)

    assert resultat['statut'] == 'ok'
    assert 'image_scale_utilise' in resultat
    assert resultat['image_scale_utilise'] == 1.0

def test_d1_echelle_par_type_qwen_types_mesures(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    for type_resolu in (
        'Décompte de charges définitif',
        'DPE (Diagnostic de Performance Énergétique)',
        'K-bis (extrait RCS)',
    ):
        assert _resoudre_image_scale('qwen', type_resolu=type_resolu) == 0.8

def test_d2_types_auto_eligibles_et_non_mesures_inchanges(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    for type_resolu in ('Contrat de bail', 'RIB professionnel',
                        'Quittance de loyer', None):
        assert _resoudre_image_scale('qwen', type_resolu=type_resolu) == 1.0

def test_d3_autres_familles_ignorent_la_table_par_type(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    assert _resoudre_image_scale(
        'gemma', type_resolu='K-bis (extrait RCS)') == 1.5
    assert _resoudre_image_scale(
        'qianfan', type_resolu='K-bis (extrait RCS)') == 1.0

def test_d4_override_mesure_prioritaire_sur_la_table_par_type(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.setenv('IMAGE_SCALE_OVERRIDE', '1.2')
    assert _resoudre_image_scale(
        'qwen', type_resolu='K-bis (extrait RCS)') == 1.2

def test_d5_type_bascule_en_auto_reste_a_l_echelle_de_famille(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.import_auto as ia_mod
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    monkeypatch.setattr(ia_mod, 'lire_mode_import', lambda t: ia_mod.MODE_AUTO)
    assert _resoudre_image_scale(
        'qwen', type_resolu='K-bis (extrait RCS)') == 1.0

def test_d6_mode_illisible_fail_closed_echelle_de_famille(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.import_auto as ia_mod
    from services.ia.gemma_import_client import _resoudre_image_scale
    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)
    def _boom(t):
        raise RuntimeError('base indisponible')
    monkeypatch.setattr(ia_mod, 'lire_mode_import', _boom)
    assert _resoudre_image_scale(
        'qwen', type_resolu='K-bis (extrait RCS)') == 1.0

def test_d7_bout_en_bout_cablage_type_resolu_extraction_pure(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.import_auto as ia_mod
    import services.ia.gemma_import_client as gic

    monkeypatch.delenv('IMAGE_SCALE_OVERRIDE', raising=False)

    monkeypatch.setattr(
        ia_mod, 'lire_mode_import', lambda t: ia_mod.MODE_PREPARER,
    )
    chemin = _fichier_pdf_factice(tmp_path)

    captures = {}

    def _preparer_capture(chemin_fichier, image_scale):
        captures['image_scale'] = image_scale
        return (['b64image'], '', 1)

    with patch.object(gic, 'detecter_pdf_natif_ou_scan', return_value='scan'), \
         patch.object(
             gic, '_preparer_donnees_multimodales',
             side_effect=_preparer_capture,
         ), \
         patch.object(
             gic, '_appel_ollama_borne',
             return_value='{"date_emission": "2025-04-14", '
                           '"nom_societe": "SCI TAMARINS", '
                           '"siren": "123456789", '
                           '"rcs_ville": "VALMOUTIER"}',
         ):
        resultat = gic.analyser_document_extraction_pure(
            chemin, 'K-bis (extrait RCS)',
            modele='qwen3-vl:4b-instruct',
        )

    assert captures['image_scale'] == 0.8
    assert resultat['statut'] == 'ok'
    assert resultat['image_scale_utilise'] == 0.8
