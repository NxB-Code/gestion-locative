"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

def _inserer_document_minimal(db_path, id_document, nom_fichier, *, type_document='Devis'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """INSERT INTO documents
                   (id_document, type_document, nom_fichier, statut, archive)
               VALUES (?, ?, ?, 'Valide', 0)""",
            (id_document, type_document, nom_fichier),
        )
        conn.commit()
    finally:
        conn.close()

def test_T1_badge_liste_present_document_import_auto_non_revu(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    _inserer_document_minimal(db_test, 'DOC-R3M8-1', 'devis_r3m8_liste.pdf')
    enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_r3m8_liste.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-R3M8-1',
    )

    r = app_test.get('/documents')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'data-testid="badge-import-auto-non-revu"' in body
    assert 'Importé auto' in body

def test_T2_badge_fiche_present_avec_libelle_explicite(app_test, db_test):
    from services.import_auto import enregistrer_import_auto

    _inserer_document_minimal(db_test, 'DOC-R3M8-2', 'devis_r3m8_fiche.pdf')
    enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_r3m8_fiche.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-R3M8-2',
    )

    r = app_test.get('/documents/DOC-R3M8-2/modifier')
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert 'data-testid="alerte-document-import-auto-non-revu"' in body
    assert "Document créé par l'import automatique, non revu manuellement." in body

def test_T3_document_ordinaire_aucun_badge_ni_liste_ni_fiche(app_test, db_test):
    _inserer_document_minimal(db_test, 'DOC-R3M8-3', 'devis_ordinaire.pdf')

    r_liste = app_test.get('/documents')
    assert r_liste.status_code == 200
    assert 'data-testid="badge-import-auto-non-revu"' not in r_liste.get_data(as_text=True)

    r_fiche = app_test.get('/documents/DOC-R3M8-3/modifier')
    assert r_fiche.status_code == 200
    assert 'data-testid="alerte-document-import-auto-non-revu"' not in r_fiche.get_data(as_text=True)

def test_T4_document_import_auto_revu_aucun_badge(app_test, db_test):
    from services.import_auto import enregistrer_import_auto, marquer_revu

    _inserer_document_minimal(db_test, 'DOC-R3M8-4', 'devis_revu.pdf')
    id_journal = enregistrer_import_auto(
        type_document='Devis', nom_fichier='devis_revu.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-R3M8-4',
    )
    assert marquer_revu(id_journal, True) is True

    r_liste = app_test.get('/documents')
    assert 'data-testid="badge-import-auto-non-revu"' not in r_liste.get_data(as_text=True)

    r_fiche = app_test.get('/documents/DOC-R3M8-4/modifier')
    assert 'data-testid="alerte-document-import-auto-non-revu"' not in r_fiche.get_data(as_text=True)

def test_T5_liste_3_documents_import_auto_une_seule_requete_enrichissement(
    app_test, db_test, monkeypatch,
):
    from services.import_auto import enregistrer_import_auto
    import routes.documents as documents_route

    for i in range(3):
        id_doc = f'DOC-R3M8-N1-{i}'
        _inserer_document_minimal(db_test, id_doc, f'devis_n1_{i}.pdf')
        enregistrer_import_auto(
            type_document='Devis', nom_fichier=f'devis_n1_{i}.pdf', donnees={},
            alertes_mineures=[], id_document_cree=id_doc,
        )

    requetes = []
    fetchall_original = documents_route.fetchall

    def _fetchall_espion(query, params=()):
        requetes.append(query)
        return fetchall_original(query, params)

    monkeypatch.setattr(documents_route, 'fetchall', _fetchall_espion)

    r = app_test.get('/documents')
    assert r.status_code == 200

    assert r.get_data(as_text=True).count(
        'data-testid="badge-import-auto-non-revu"') == 3

    requetes_journal = [q for q in requetes if 'journal_imports_auto' in q]
    assert len(requetes_journal) == 1, (
        "Enrichissement import auto attendu en UNE requête groupée pour "
        f"toute la page, vu {len(requetes_journal)} requêtes : {requetes_journal}"
    )

def test_T6_compteur_nb_imports_auto_non_revus_inchange(app_test, db_test):
    from routes.documents import _nb_imports_auto_non_revus
    from services.import_auto import enregistrer_import_auto, marquer_revu

    id_revu = enregistrer_import_auto(
        type_document='Devis', nom_fichier='cpt_1.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-R3M8-CPT-1',
    )
    enregistrer_import_auto(
        type_document='Devis', nom_fichier='cpt_2.pdf', donnees={},
        alertes_mineures=[], id_document_cree='DOC-R3M8-CPT-2',
    )
    assert marquer_revu(id_revu, True) is True

    assert _nb_imports_auto_non_revus() == 1
