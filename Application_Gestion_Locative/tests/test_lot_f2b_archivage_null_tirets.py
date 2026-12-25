"""Documentation retirée de la version publique."""
import sqlite3

def _inserer_document(db_path, id_document, type_document, annee_document=2020,
                       archive=0, type_entite='bien', id_entite='libre'):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT OR IGNORE INTO documents
            (id_document, type_entite, id_entite, type_document,
             annee_document, archive, date_archive, statut)
           VALUES (?, ?, ?, ?, ?, ?, '', 'Valide')""",
        (id_document, type_entite, id_entite, type_document, annee_document, archive)
    )
    conn.commit()
    conn.close()

def test_get_candidats_archivage_exclut_type_document_null(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage

    _inserer_document(db_test, 'DOC-F2B-NULL-1', None)

    candidats = get_candidats_archivage(annee_max=2024)
    ids = [d['id_document'] for d in candidats]
    assert 'DOC-F2B-NULL-1' not in ids, (
        "Un document avec type_document NULL ne doit pas devenir candidat "
        "a l'archivage (regression ternaire Lot A5 corrigee par Lot F2b)"
    )

def test_count_candidats_archivage_exclut_type_document_null(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import count_candidats_archivage

    _inserer_document(db_test, 'DOC-F2B-NULL-2', None)

    total = count_candidats_archivage(annee_max=2024)
    assert total == 0, (
        "count_candidats_archivage ne doit pas compter un document avec "
        "type_document NULL"
    )

def test_type_document_vide_reste_candidat(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage, count_candidats_archivage

    _inserer_document(db_test, 'DOC-F2B-VIDE-1', '')

    candidats = get_candidats_archivage(annee_max=2024)
    ids = [d['id_document'] for d in candidats]
    assert 'DOC-F2B-VIDE-1' in ids, (
        "Un document avec type_document = '' (chaine vide) doit rester "
        "candidat a l'archivage (choix tranche, different de NULL)"
    )
    total = count_candidats_archivage(annee_max=2024)
    assert total == len(candidats) == 1

def test_get_et_count_coherents_avec_mix_null_vide_protege(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage, count_candidats_archivage

    _inserer_document(db_test, 'DOC-F2B-MIX-NULL', None)
    _inserer_document(db_test, 'DOC-F2B-MIX-VIDE', '')
    _inserer_document(db_test, 'DOC-F2B-MIX-PROTEGE', 'Contrat de bail')
    _inserer_document(db_test, 'DOC-F2B-MIX-NORMAL', 'Facture travaux')

    candidats = get_candidats_archivage(annee_max=2024)
    ids = [d['id_document'] for d in candidats]
    total = count_candidats_archivage(annee_max=2024)

    assert 'DOC-F2B-MIX-NULL' not in ids
    assert 'DOC-F2B-MIX-PROTEGE' not in ids
    assert 'DOC-F2B-MIX-VIDE' in ids
    assert 'DOC-F2B-MIX-NORMAL' in ids
    assert total == len(candidats) == 2

def test_normaliser_type_document_em_dash_matche_tiret_ascii():
    """Documentation retirée de la version publique."""
    from db.documents import _normaliser_type_document

    forme_protegee = 'Diagnostic amiante (DTA — avant 1997)'
    forme_ascii = 'Diagnostic amiante (DTA - avant 1997)'
    assert _normaliser_type_document(forme_ascii) == _normaliser_type_document(forme_protegee)

def test_normaliser_type_document_en_dash_matche_tiret_ascii():
    """Documentation retirée de la version publique."""
    from db.documents import _normaliser_type_document

    assert _normaliser_type_document('valeur A – B') == _normaliser_type_document('valeur A - B')

def test_get_candidats_archivage_protege_variante_ascii_du_em_dash(db_test):
    """Documentation retirée de la version publique."""
    from db.documents import get_candidats_archivage

    _inserer_document(db_test, 'DOC-F2B-TIRET-ASCII', 'Diagnostic amiante (DTA - avant 1997)')

    candidats = get_candidats_archivage(annee_max=2024)
    ids = [d['id_document'] for d in candidats]
    assert 'DOC-F2B-TIRET-ASCII' not in ids, (
        "La variante tiret ASCII du libelle protege em-dash doit etre "
        "protegee (R2-m8)"
    )

def test_normaliser_type_document_cas_existants_toujours_verts():
    """Documentation retirée de la version publique."""
    from db.documents import _normaliser_type_document

    assert _normaliser_type_document('ETAT DES LIEUX ENTREE') == \
        _normaliser_type_document('État des lieux entrée')
    assert _normaliser_type_document('K-bis (extrait RCS)') == \
        _normaliser_type_document('k bis extrait rcs')
    assert _normaliser_type_document(None) == ''
    assert _normaliser_type_document('') == ''
    assert _normaliser_type_document('   ') == ''

def test_create_function_norm_type_doc_archivage_deterministic(monkeypatch, db_test):
    """Documentation retirée de la version publique."""
    import sqlite3 as sqlite3_module
    from db import documents as documents_module

    appels = []
    original_connect = sqlite3_module.connect

    class _ConnexionEspion(sqlite3_module.Connection):
        def create_function(self, *args, **kwargs):
            appels.append((args, kwargs))
            return super().create_function(*args, **kwargs)

    def _connect_avec_espion(*args, **kwargs):
        kwargs.setdefault('factory', _ConnexionEspion)
        return original_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3_module, 'connect', _connect_avec_espion)

    documents_module.get_candidats_archivage(annee_max=2024)
    documents_module.count_candidats_archivage(annee_max=2024)

    assert len(appels) == 2, f"Attendu 2 appels create_function, obtenu {len(appels)}"
    for args, kwargs in appels:
        assert args[0] == '_norm_type_doc_archivage'
        assert kwargs.get('deterministic') is True, (
            "create_function doit etre appele avec deterministic=True "
            f"(Python 3.14 / SQLite >= 3.8.3) — args={args} kwargs={kwargs}"
        )
