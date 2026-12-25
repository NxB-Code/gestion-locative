"""Documentation retirée de la version publique."""
from __future__ import annotations

import time
from pathlib import Path

def test_origine_syndic_propose_famille_sgpi_non_vide():
    from db.familles_types_documents import (
        _verifier_coherence_libelles,
        types_attendus_pour_origine,
    )

    types = types_attendus_pour_origine('syndic')

    assert types is not None
    for attendu in (
        "PV d'AG",
        'PV conseil syndical',
        'Budget previsionnel',
        'Decompte annuel de charges',
        'Reglement de copropriete',
        "Carnet d'entretien",
        'Contrat fournisseur',
    ):
        assert attendu in types
    assert _verifier_coherence_libelles() == []

def test_widget_documents_affiche_import_ia_pour_syndic():
    template = Path(__file__).resolve().parents[1] / 'templates' / '_documents_widget.html'
    with open(template, encoding='utf-8') as fp:
        contenu = fp.read()

    assert "'syndic'" in contenu
    assert 'Importer via IA' in contenu
    assert "origine=widget_type_entite" in contenu

def test_sauvegarde_import_ia_syndic_cible_syndic_et_conserve_lien_bien():
    from routes.documents import _cible_document_import_ia

    cible = _cible_document_import_ia(
        {'origine': 'syndic', 'id_entite_source': 'S-SGPI'},
        'C-Zenith',
    )

    assert cible['type_entite'] == 'syndic'
    assert cible['id_entite'] == 'S-SGPI'
    assert cible['biens_lies'] == [('C-Zenith', 'direct')]

def test_sauvegarde_import_ia_origines_existantes_restent_sur_bien():
    from routes.documents import _cible_document_import_ia

    cible = _cible_document_import_ia(
        {'origine': 'bien', 'id_entite_source': 'S-SGPI'},
        'C-Zenith',
    )

    assert cible['type_entite'] == 'bien'
    assert cible['id_entite'] == 'C-Zenith'
    assert cible['biens_lies'] == [('C-Zenith', 'direct')]

def test_schemas_extraction_pure_couvrent_types_sgpi_syndic():
    from services.ia import gemma_import_client as gic

    for type_doc in (
        "Carnet d'entretien",
        'Contrat fournisseur',
        'Reglement de copropriete',
        "PV d'AG",
        'PV conseil syndical',
        'Budget previsionnel',
        'Decompte annuel de charges',
        'Document technique',
        'Diagnostic plomb (CREP — avant 1949)',
        'Diagnostic termites',
    ):
        type_resolu, schema = gic._schema_extraction_pure(type_doc)
        assert type_resolu == type_doc
        assert schema is not gic.SCHEMAS_EXTRACTION_PURE['Autre']
        assert schema.get('champs')

def test_timeout_extraction_pure_borne_un_appel_ia_lent(monkeypatch, tmp_path):
    from services.ia import gemma_import_client as gic

    fichier = tmp_path / 'sgpi.png'
    fichier.write_bytes(b'fake image bytes')

    monkeypatch.setattr(gic, '_detecter_ollama', lambda: ['modele-test'])
    monkeypatch.setattr(
        gic, '_selectionner_modele_ollama',
        lambda modeles, selectionne='auto': 'modele-test',
    )
    monkeypatch.setattr(gic, 'lire_modele_selectionne', lambda: 'auto')
    monkeypatch.setattr(
        gic,
        '_preparer_donnees_multimodales',
        lambda chemin, image_scale=1.0: (['IMG'], '', 1),
    )

    def appel_lent(*args, **kwargs):
        time.sleep(0.35)
        return '{"date_document":"2026-01-01"}'

    monkeypatch.setattr(gic, '_appel_ollama', appel_lent)

    debut = time.perf_counter()
    resultat = gic.analyser_document_extraction_pure(
        str(fichier),
        "Carnet d'entretien",
        modele='modele-test',
        timeout=0.05,
    )
    duree = time.perf_counter() - debut

    assert duree < 0.25
    assert resultat['statut'] == 'ok'
    assert resultat['timeout_depasse'] is True
    assert resultat['verdict_local'] == 'rate_timeout'
    assert resultat['donnees'] == {}

def test_schema_existant_non_regression_facture_travaux():
    from services.ia import gemma_import_client as gic

    type_resolu, schema = gic._schema_extraction_pure('Facture travaux')

    assert type_resolu == 'Facture travaux'
    champs = [c['nom'] for c in schema['champs']]
    assert 'date_facture' in champs
    assert 'montant_total_eur' in champs
