"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import migration_fonc1b_communications as mig
from db.schema import MIGRATIONS_VERSIONNEES, _appliquer_migrations_versionnees

NOUVELLES = ('code_document', 'periode')
ANCIENNES = ['id_communication', 'id_locataire', 'date_communication', 'type_communication', 'objet', 'contenu',
             'destinataire', 'envoye_par', 'id_flux', 'statut']

def _colonnes(conn):
    return [l[1] for l in conn.execute("PRAGMA table_info(communications)").fetchall()]

@pytest.fixture
def base_ancienne(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    for nom in NOUVELLES:
        conn.execute(f"ALTER TABLE communications DROP COLUMN {nom}")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete) VALUES ('L-BIS', 'Locataire bis')")
    conn.execute("INSERT INTO communications (id_locataire, date_communication, type_communication, objet, contenu, "
                 "destinataire, envoye_par, id_flux, statut) VALUES ('L-BIS', '2026-01-05', 'Quittance', "
                 "'Recu de paiement partiel — 2026-01', 'courrier', 'exemple01@example.invalid', 'Le bailleur lui-même', 'F1', 'Envoyé')")
    conn.commit()
    yield conn
    conn.close()

def _empreinte(conn):
    """Documentation retirée de la version publique."""
    sortie = []
    for nom, sql in conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                                 "ORDER BY name").fetchall():
        sortie.append((nom, sql))
        if nom != 'journal_audit':
            sortie.append(conn.execute(f'SELECT * FROM "{nom}" ORDER BY 1').fetchall())
    return sortie

def test_registre_porte_la_migration_au_rang_57():
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert mig.ID_MIGRATION == '20261130_fonc1b_communications_code_document'
    assert ids.index(mig.ID_MIGRATION) == 56
    assert MIGRATIONS_VERSIONNEES[56][2] is False

def test_colonnes_presentes_apres_migration(base_ancienne):
    assert _colonnes(base_ancienne) == ANCIENNES
    assert mig.migrer_communications_code_document(base_ancienne) == 2
    assert _colonnes(base_ancienne) == ANCIENNES + list(NOUVELLES)

def test_migration_rejouee_empreinte_inchangee(base_ancienne):
    mig.migrer_communications_code_document(base_ancienne)
    base_ancienne.commit()
    avant = _empreinte(base_ancienne)
    assert mig.migrer_communications_code_document(base_ancienne) == 0
    assert _empreinte(base_ancienne) == avant

def test_ligne_ancienne_garde_toutes_ses_valeurs(base_ancienne):
    mig.migrer_communications_code_document(base_ancienne)
    ligne = base_ancienne.execute("SELECT * FROM communications").fetchone()
    assert tuple(ligne[:10])[1:] == ('L-BIS', '2026-01-05', 'Quittance', 'Recu de paiement partiel — 2026-01', 'courrier',
                                      'exemple01@example.invalid', 'Le bailleur lui-même', 'F1', 'Envoyé')
    assert tuple(ligne[10:]) == ('', '')

def test_une_seule_colonne_manquante_n_ajoute_que_celle_la(base_ancienne):
    base_ancienne.execute("ALTER TABLE communications ADD COLUMN code_document TEXT DEFAULT ''")
    assert mig.migrer_communications_code_document(base_ancienne) == 1
    assert _colonnes(base_ancienne) == ANCIENNES + ['code_document', 'periode']

def test_registre_rejoue_sur_base_ancienne_ajoute_les_colonnes(db_test):
    conn = sqlite3.connect(db_test)
    for nom in NOUVELLES:
        conn.execute(f"ALTER TABLE communications DROP COLUMN {nom}")
    conn.execute("DELETE FROM schema_migrations WHERE id = ?", (mig.ID_MIGRATION,))
    conn.commit()
    _appliquer_migrations_versionnees(conn)
    conn.commit()
    assert _colonnes(conn) == ANCIENNES + list(NOUVELLES)
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (mig.ID_MIGRATION,)).fetchone()[0] == 1
    conn.close()
