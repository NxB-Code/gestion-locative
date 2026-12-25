"""Documentation retirée de la version publique."""
from __future__ import annotations

import os
import sys
from unittest import mock

import pytest

_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _RACINE not in sys.path:
    sys.path.insert(0, _RACINE)

def test_T1_familles_par_origine_contient_6_cles():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import FAMILLES_PAR_ORIGINE
    assert set(FAMILLES_PAR_ORIGINE.keys()) == {
        'locataire', 'bien', 'societe', 'artisan', 'syndic', 'global',
    }

def test_T2_familles_non_vides_sauf_global():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import FAMILLES_PAR_ORIGINE
    for cle in ('locataire', 'bien', 'societe', 'artisan'):
        famille = FAMILLES_PAR_ORIGINE[cle]
        assert famille is not None, f"famille {cle!r} doit etre une liste"
        assert len(famille) >= 5, (
            f"famille {cle!r} doit contenir au moins 5 types (trouve {len(famille)})"
        )
    assert FAMILLES_PAR_ORIGINE['global'] is None, \
        "'global' doit etre None (pas de restriction)"

def test_T3_tous_libelles_sont_canoniques():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import _verifier_coherence_libelles
    anomalies = _verifier_coherence_libelles()
    assert anomalies == [], (
        "Incoherences detectees entre FAMILLE_* et TYPES_DOCS_* :\n"
        + "\n".join(anomalies)
    )

def test_T4_types_attendus_pour_origine():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import (
        FAMILLE_LOCATAIRE, types_attendus_pour_origine,
    )
    assert types_attendus_pour_origine('locataire') == FAMILLE_LOCATAIRE
    assert types_attendus_pour_origine('global') is None
    assert types_attendus_pour_origine('') is None
    assert types_attendus_pour_origine(None) is None
    assert types_attendus_pour_origine('inconnu') is None

    assert types_attendus_pour_origine('LOCATAIRE') == FAMILLE_LOCATAIRE

def test_T5_libelle_origine():
    """Documentation retirée de la version publique."""
    from db.familles_types_documents import libelle_origine
    assert 'locataire' in libelle_origine('locataire').lower()
    assert 'bien' in libelle_origine('bien').lower()
    assert 'societe' in libelle_origine('societe').lower() \
        or 'société' in libelle_origine('societe').lower()
    assert 'artisan' in libelle_origine('artisan').lower()
    assert libelle_origine('') == ''

def test_T6_prompt_cible_longueur_sous_plafond():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import construire_prompt_cible
    from db.familles_types_documents import (
        FAMILLE_LOCATAIRE, FAMILLE_BIEN, FAMILLE_SOCIETE, FAMILLE_ARTISAN,
    )

    societes = [
        {'id_societe': f'SOC-{i}', 'nom_societe': f'SCI Test Longnom {i}'}
        for i in range(12)
    ]
    biens = [
        {'id_bien': f'BIEN-{i}',
         'adresse_complete': f'{i} rue test longue adresse, Villefictive 99100'}
        for i in range(15)
    ]

    for origine, famille in [
        ('locataire', FAMILLE_LOCATAIRE),
        ('bien', FAMILLE_BIEN),
        ('societe', FAMILLE_SOCIETE),
        ('artisan', FAMILLE_ARTISAN),
    ]:
        p = construire_prompt_cible(origine, famille, societes=societes, biens=biens)
        assert len(p) <= 1500, (
            f"prompt cible '{origine}' depasse 1500 chars : {len(p)}"
        )

def test_T7_prompt_cible_contient_liste_types():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import construire_prompt_cible
    from db.familles_types_documents import FAMILLE_LOCATAIRE

    p = construire_prompt_cible(
        'locataire', FAMILLE_LOCATAIRE,
        societes=[], biens=[],
    )

    assert 'provient de la fiche locataire' in p.lower(), \
        "la consigne 'provient de la fiche {famille}' doit apparaitre"

    for t in FAMILLE_LOCATAIRE[:5]:
        assert t in p, f"type attendu absent du prompt : {t!r}"

def test_T8_prompt_cible_bien_mentionne_schema_json():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import construire_prompt_cible
    from db.familles_types_documents import FAMILLE_ARTISAN

    p = construire_prompt_cible('artisan', FAMILLE_ARTISAN)
    assert 'JSON' in p or 'json' in p, "le prompt doit mentionner JSON"
    assert 'type_document' in p
    assert 'date_document' in p
    assert 'score_confiance' in p

def test_T9_analyser_document_types_attendus_appelle_prompt_cible(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    pdf = tmp_path / 'fake.pdf'
    pdf.write_bytes(b'%PDF-1.4\n%EOF\n')

    prompts_vus: list[str] = []

    def _mock_detecter():
        return [{'name': 'gemma4:e4b'}]

    def _mock_selectionner(modeles, selectionne='auto'):
        return 'gemma4:e4b'

    def _mock_preparer(chemin, image_scale=1.5):
        return (['BASE64'], '', 1)

    def _mock_appel_ollama(base_url, modele, prompt_systeme, texte_natif,
                           images_b64, timeout):
        prompts_vus.append(prompt_systeme)
        return '{"type_document": "Facture travaux", "score_confiance": 0.9}'

    monkeypatch.setattr(gic, '_detecter_ollama', _mock_detecter)
    monkeypatch.setattr(gic, '_selectionner_modele_ollama', _mock_selectionner)
    monkeypatch.setattr(gic, '_preparer_donnees_multimodales', _mock_preparer)
    monkeypatch.setattr(gic, '_appel_ollama', _mock_appel_ollama)
    monkeypatch.setattr(gic, 'lire_modele_selectionne', lambda: 'auto')

    r = gic.analyser_document(
        str(pdf),
        types_attendus=['Facture travaux', 'Devis', 'Autre'],
        famille_origine='artisan',
    )
    assert r['statut'] == 'ok'
    assert len(prompts_vus) == 1
    p = prompts_vus[0]
    assert 'provient de la fiche artisan' in p.lower()
    assert 'Facture travaux' in p

    assert len(p) <= 1500, (
        f"prompt passe a Ollama non conforme au prompt cible (len={len(p)})"
    )

def test_T10_analyser_document_sans_types_conserve_historique(
    monkeypatch, tmp_path,
):
    """Documentation retirée de la version publique."""
    import services.ia.gemma_import_client as gic

    pdf = tmp_path / 'fake.pdf'
    pdf.write_bytes(b'%PDF-1.4\n%EOF\n')

    prompts_vus: list[str] = []

    def _mock_appel_ollama(base_url, modele, prompt_systeme, texte_natif,
                           images_b64, timeout):
        prompts_vus.append(prompt_systeme)
        return '{"type_document": "Autre", "score_confiance": 0.3}'

    monkeypatch.setattr(gic, '_detecter_ollama', lambda: [{'name': 'gemma4:e4b'}])
    monkeypatch.setattr(gic, '_selectionner_modele_ollama',
                        lambda modeles, selectionne='auto': 'gemma4:e4b')
    monkeypatch.setattr(gic, '_preparer_donnees_multimodales',
                        lambda chemin, image_scale=1.5: (['BASE64'], '', 1))
    monkeypatch.setattr(gic, '_appel_ollama', _mock_appel_ollama)
    monkeypatch.setattr(gic, 'lire_modele_selectionne', lambda: 'auto')

    r = gic.analyser_document(str(pdf))
    assert r['statut'] == 'ok'
    p = prompts_vus[0]

    assert len(p) > 2000, (
        f"prompt historique (types_attendus=None) attendu > 2000 chars, "
        f"trouve {len(p)}. Regression possible du routage."
    )

    assert 'provient de la fiche' not in p.lower()

@pytest.fixture
def client_app(db_test):
    """Documentation retirée de la version publique."""
    import app as app_module
    app_module.app.config['TESTING'] = True
    app_module.app.config['WTF_CSRF_ENABLED'] = False
    app_module.app.config['SECRET_KEY'] = 'test-secret-key-refonte-ia'
    return app_module.app.test_client()

def test_T11_route_importer_formulaire_origine_locataire(client_app, db_test):
    """Documentation retirée de la version publique."""
    import sqlite3
    with sqlite3.connect(db_test) as conn:
        conn.execute("INSERT INTO societes(id_societe,nom_societe) VALUES ('soc_refonte', 'Société source fictive')")
        conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2) VALUES ('bien_refonte','soc_refonte','Adresse source fictive',45)")
        conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,statut_locataire) VALUES ('LOC-TEST-123','bien_refonte','Dossier source fictif','Actif')")
    response = client_app.get(
        '/documents/importer?origine=locataire&id_entite=LOC-TEST-123'
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert 'bandeau-origine' in html, \
        "le bandeau d'origine (id=bandeau-origine) doit s'afficher"

    assert 'fiche locataire' in html

    assert 'LOC-TEST-123' in html

    assert 'name="origine"' in html
    assert 'value="locataire"' in html

def test_T12_route_importer_formulaire_origine_global_sans_bandeau(
    client_app,
):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/importer')
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert 'bandeau-origine' not in html, (
        "le bandeau d'origine ne doit PAS apparaitre en mode global"
    )

def test_T13_schemas_champs_couvre_20_types_frequents():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import SCHEMAS_CHAMPS_PAR_TYPE
    types_prioritaires = [
        'Contrat de bail', 'Quittances de loyer', 'État des lieux entrée',
        'État des lieux sortie', 'Attestation assurance MRH',
        'Facture travaux', 'Devis',
        'Assurance PNO (Propriétaire Non Occupant)', 'Taxe foncière',
        'DPE (Diagnostic de Performance Énergétique)',
        'Diagnostic amiante (DTA — avant 1997)',
        'K-bis (extrait RCS)', 'Statuts signés (version en vigueur)',
        'RIB professionnel', 'PV Assemblée Générale Ordinaire (AGO)',
        'Déclaration fiscale annuelle (2044/2031/2065)',
        'Garantie décennale', "Contrat d'entretien",
        'Titre de propriété', "Avis de situation SIRENE",
    ]
    manquants = [t for t in types_prioritaires if t not in SCHEMAS_CHAMPS_PAR_TYPE]
    assert manquants == [], (
        f"SCHEMAS_CHAMPS_PAR_TYPE manque des types prioritaires : {manquants}"
    )

    assert 'Autre' in SCHEMAS_CHAMPS_PAR_TYPE, \
        "SCHEMAS_CHAMPS_PAR_TYPE doit inclure le fallback 'Autre'"

def test_T14_schemas_champs_retourne_liste_non_vide():
    """Documentation retirée de la version publique."""
    from services.ia.gemma_import_client import SCHEMAS_CHAMPS_PAR_TYPE
    for type_doc, champs in SCHEMAS_CHAMPS_PAR_TYPE.items():
        assert isinstance(champs, list), (
            f"{type_doc!r} : valeur doit etre une liste (trouve {type(champs)})"
        )
        assert len(champs) >= 2, (
            f"{type_doc!r} : schema trop court ({len(champs)} champs)"
        )
        for c in champs:
            assert isinstance(c, str), f"{type_doc!r} : champ {c!r} non str"
            assert c, f"{type_doc!r} : champ vide detecte"

def test_T15_route_importer_sans_parametre_fonctionne(client_app):
    """Documentation retirée de la version publique."""
    response = client_app.get('/documents/importer')
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert '<form' in html.lower()

    assert 'name="fichier"' in html
    assert 'name="bien"' in html

    assert 'types probables' not in html, \
        "le bandeau types probables ne doit pas s'afficher en mode global"
