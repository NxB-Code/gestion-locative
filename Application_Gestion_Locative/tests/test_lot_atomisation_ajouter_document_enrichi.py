"""Documentation retirée de la version publique."""
from __future__ import annotations

import sqlite3

import pytest

@pytest.fixture
def db_atom(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe) VALUES (?, ?)",
            ('soc_atom', 'SCI Exemple Atomisation'),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_atom_1', 'soc_atom', '1 rue Atomisation', 40.0, 60000),
        )
        conn.execute(
            """INSERT INTO biens (id_bien, id_societe, adresse_complete,
                                   surface_m2, loyer_hc_base, archive)
                   VALUES (?, ?, ?, ?, ?, 0)""",
            ('bien_atom_2', 'soc_atom', '2 rue Atomisation', 55.0, 75000),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_atom_1', 'bien_atom_1', 'Martin Alice', 'Actif'),
        )
        conn.execute(
            """INSERT INTO locataires (id_locataire, id_bien_affecte,
                                        identite_complete, statut_locataire)
                   VALUES (?, ?, ?, ?)""",
            ('loc_atom_2', 'bien_atom_2', 'Durand Bruno', 'Actif'),
        )
        conn.commit()
    finally:
        conn.close()
    return db_test

def _compter(db_path: str, table: str, where: str = '', params=()) -> int:
    conn = sqlite3.connect(db_path)
    try:
        sql = f"SELECT COUNT(*) FROM {table}"
        if where:
            sql += f" WHERE {where}"
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()

def _lier_bail_existant(db_path: str, id_document: str, id_locataire: str, id_bien: str) -> None:
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier, statut, archive)
                   VALUES (?, 'bien', ?, 'bail', ?, 'Valide', 0)""",
            (id_document, id_bien, f'{id_document}.pdf'),
        )
        conn.execute(
            "INSERT INTO document_locataires (id_document, id_locataire) VALUES (?, ?)",
            (id_document, id_locataire),
        )
        conn.commit()
    finally:
        conn.close()

def test_creation_document_simple_champs_identiques_a_l_insertion(db_atom):
    """Documentation retirée de la version publique."""
    from db.documents import ajouter_document_enrichi

    id_doc = ajouter_document_enrichi(
        id_document='DOC-ATOM-1',
        type_entite='bien',
        id_entite='bien_atom_1',
        type_document='DPE',
        nom_fichier='dpe.pdf',
        niveau_exploitation='A',
        score_classification=92,
        annee_document=2026,
        hash_md5='abcdef0123456789',
        montant_cents=12345,
        numero_piece='PIECE-1',
    )
    assert id_doc == 'DOC-ATOM-1'

    conn = sqlite3.connect(db_atom)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM documents WHERE id_document=?", ('DOC-ATOM-1',)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row['type_entite'] == 'bien'
    assert row['id_entite'] == 'bien_atom_1'
    assert row['type_document'] == 'DPE'
    assert row['nom_fichier'] == 'dpe.pdf'
    assert row['niveau_exploitation'] == 'A'
    assert row['score_classification'] == 92
    assert row['annee_document'] == 2026
    assert row['hash_md5'] == 'abcdef0123456789'
    assert row['montant_cents'] == 12345
    assert row['numero_piece'] == 'PIECE-1'
    assert row['date_indexation'] != ''

def test_creation_avec_liaisons_biens_multiples_et_locataire(db_atom):
    """Documentation retirée de la version publique."""
    from db.documents import (
        ajouter_document_enrichi, get_biens_par_document, get_locataires_par_document,
    )

    ajouter_document_enrichi(
        id_document='DOC-ATOM-2',
        type_document='PV AG',
        nom_fichier='pv.pdf',
        biens_lies=[('bien_atom_1', 'multi-biens'), 'bien_atom_2'],
        locataires_lies=['loc_atom_1'],
    )
    biens = get_biens_par_document('DOC-ATOM-2')
    assert {b['id_bien'] for b in biens} == {'bien_atom_1', 'bien_atom_2'}
    type_lien_1 = [b['type_lien'] for b in biens if b['id_bien'] == 'bien_atom_1'][0]
    assert type_lien_1 == 'multi-biens'
    type_lien_2 = [b['type_lien'] for b in biens if b['id_bien'] == 'bien_atom_2'][0]
    assert type_lien_2 == 'direct'

    locataires = get_locataires_par_document('DOC-ATOM-2')
    assert {loc['id_locataire'] for loc in locataires} == {'loc_atom_1'}

def test_date_indexation_auto_remplie_si_absente(db_atom):
    from db.documents import ajouter_document_enrichi

    ajouter_document_enrichi(id_document='DOC-ATOM-3', type_document='test')
    conn = sqlite3.connect(db_atom)
    try:
        val = conn.execute(
            "SELECT date_indexation FROM documents WHERE id_document=?",
            ('DOC-ATOM-3',),
        ).fetchone()[0]
    finally:
        conn.close()
    assert val != ''

    assert 'T' in val and len(val) == 19

def test_date_indexation_preservee_si_fournie(db_atom):
    from db.documents import ajouter_document_enrichi

    ajouter_document_enrichi(
        id_document='DOC-ATOM-4', type_document='test',
        date_indexation='2020-01-01T00:00:00',
    )
    conn = sqlite3.connect(db_atom)
    try:
        val = conn.execute(
            "SELECT date_indexation FROM documents WHERE id_document=?",
            ('DOC-ATOM-4',),
        ).fetchone()[0]
    finally:
        conn.close()
    assert val == '2020-01-01T00:00:00'

def test_id_document_vide_aucune_ecriture_partielle(db_atom):
    from db.documents import ajouter_document_enrichi

    avant = _compter(db_atom, 'documents')
    with pytest.raises(ValueError, match="id_document est obligatoire"):
        ajouter_document_enrichi(id_document='')
    assert _compter(db_atom, 'documents') == avant, (
        "Aucune ecriture ne doit avoir lieu quand id_document est vide"
    )

def test_bail_unique_deja_actif_aucune_ecriture_partielle(db_atom):
    """Documentation retirée de la version publique."""
    from db.documents import ajouter_document_enrichi

    _lier_bail_existant(db_atom, 'DOC-BAIL-EXISTANT', 'loc_atom_1', 'bien_atom_1')

    with pytest.raises(ValueError, match="Un bail valide existe deja"):
        ajouter_document_enrichi(
            id_document='DOC-BAIL-NOUVEAU',
            type_document='bail',
            biens_lies=['bien_atom_1'],
            locataires_lies=['loc_atom_1'],
        )
    assert _compter(db_atom, 'documents', 'id_document=?', ('DOC-BAIL-NOUVEAU',)) == 0, (
        "Le document refuse ne doit pas apparaitre en base"
    )
    assert _compter(db_atom, 'document_biens', 'id_document=?', ('DOC-BAIL-NOUVEAU',)) == 0
    assert _compter(db_atom, 'document_locataires', 'id_document=?', ('DOC-BAIL-NOUVEAU',)) == 0

    assert _compter(db_atom, 'documents', 'id_document=?', ('DOC-BAIL-EXISTANT',)) == 1

def test_rattachement_refuse_locataire_hors_biens_aucune_ecriture_partielle(db_atom):
    """Documentation retirée de la version publique."""
    from db.documents import ajouter_document_enrichi

    with pytest.raises(ValueError, match="Rattachement refuse"):
        ajouter_document_enrichi(
            id_document='DOC-RATTACHEMENT-REFUSE',
            type_document='quittance_loyer',
            biens_lies=['bien_atom_1'],
            locataires_lies=['loc_atom_2'],
        )
    assert _compter(db_atom, 'documents', 'id_document=?', ('DOC-RATTACHEMENT-REFUSE',)) == 0
    assert _compter(db_atom, 'document_biens', 'id_document=?', ('DOC-RATTACHEMENT-REFUSE',)) == 0

def test_valider_document_enrichi_isole_cas_passant(db_atom):
    from db.documents import _valider_document_enrichi

    resultat = _valider_document_enrichi(
        id_document='DOC-VALID-OK',
        type_entite='bien',
        id_entite='bien_atom_1',
        type_document='quittance_loyer',
        statut='Valide',
        biens_lies=['bien_atom_1'],
        locataires_lies=['loc_atom_1'],
    )
    assert resultat is None

def test_valider_document_enrichi_isole_cas_rejete_id_document_vide(db_atom):
    from db.documents import _valider_document_enrichi

    with pytest.raises(ValueError, match="id_document est obligatoire"):
        _valider_document_enrichi(
            id_document='',
            type_entite='',
            id_entite='',
            type_document='',
            statut='Valide',
            biens_lies=None,
            locataires_lies=None,
        )

def test_valider_document_enrichi_isole_cas_rejete_bail_unique(db_atom):
    from db.documents import _valider_document_enrichi

    _lier_bail_existant(db_atom, 'DOC-BAIL-ISOLE', 'loc_atom_1', 'bien_atom_1')
    with pytest.raises(ValueError, match="Un bail valide existe deja"):
        _valider_document_enrichi(
            id_document='DOC-BAIL-ISOLE-2',
            type_entite='bien',
            id_entite='bien_atom_1',
            type_document='bail',
            statut='Valide',
            biens_lies=['bien_atom_1'],
            locataires_lies=['loc_atom_1'],
        )

def test_preparer_document_enrichi_isole_defaut_et_valeur_fournie_preservee():
    from db.documents import _preparer_document_enrichi

    valeur_defaut = _preparer_document_enrichi('')
    assert valeur_defaut != ''
    assert 'T' in valeur_defaut and len(valeur_defaut) == 19

    valeur_fournie = _preparer_document_enrichi('2020-01-01T00:00:00')
    assert valeur_fournie == '2020-01-01T00:00:00'

def test_lier_document_a_locataire_validation_active_par_defaut_cas_passant(db_atom):
    from db.documents import lier_document_a_locataire

    conn = sqlite3.connect(db_atom)
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier, statut, archive)
                   VALUES ('DOC-LIER-OK', 'bien', 'bien_atom_1', 'quittance_loyer',
                           'q.pdf', 'Valide', 0)"""
        )
        conn.commit()
    finally:
        conn.close()

    lier_document_a_locataire('DOC-LIER-OK', 'loc_atom_1', biens_lies=['bien_atom_1'])
    assert _compter(
        db_atom, 'document_locataires',
        'id_document=? AND id_locataire=?', ('DOC-LIER-OK', 'loc_atom_1'),
    ) == 1

def test_lier_document_a_locataire_validation_active_par_defaut_cas_rejete(db_atom):
    """Documentation retirée de la version publique."""
    from db.documents import lier_document_a_locataire

    _lier_bail_existant(db_atom, 'DOC-BAIL-DIRECT', 'loc_atom_1', 'bien_atom_1')
    conn = sqlite3.connect(db_atom)
    try:
        conn.execute(
            """INSERT INTO documents (id_document, type_entite, id_entite,
                                       type_document, nom_fichier, statut, archive)
                   VALUES ('DOC-BAIL-DIRECT-2', 'bien', 'bien_atom_1', 'bail',
                           'bail2.pdf', 'Valide', 0)"""
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(ValueError, match="Un bail valide existe deja"):
        lier_document_a_locataire(
            'DOC-BAIL-DIRECT-2', 'loc_atom_1', biens_lies=['bien_atom_1'],
        )
    assert _compter(
        db_atom, 'document_locataires',
        'id_document=? AND id_locataire=?', ('DOC-BAIL-DIRECT-2', 'loc_atom_1'),
    ) == 0

def test_ajouter_document_enrichi_ne_revalide_plus_apres_commit(db_atom, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.documents as db_docs

    appels = []
    original = db_docs.valider_liaison_document_locataire

    def _espion(*args, **kwargs):
        appels.append((args, kwargs))
        return original(*args, **kwargs)

    monkeypatch.setattr(db_docs, 'valider_liaison_document_locataire', _espion)

    db_docs.ajouter_document_enrichi(
        id_document='DOC-F4-SPY',
        type_document='quittance_loyer',
        biens_lies=['bien_atom_1'],
        locataires_lies=['loc_atom_1'],
    )

    assert len(appels) == 1, (
        f"valider_liaison_document_locataire attendue EXACTEMENT 1 fois "
        f"(pre-commit uniquement, constat F4 corrige) — vue {len(appels)} "
        f"fois : re-validation post-commit toujours presente"
    )

    assert _compter(
        db_atom, 'document_locataires',
        'id_document=? AND id_locataire=?', ('DOC-F4-SPY', 'loc_atom_1'),
    ) == 1
