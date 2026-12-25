"""Documentation retirée de la version publique."""
import importlib
import sqlite3

import pytest

from db import migration_fonc1b_communications as mig_comm
from db.schema import MIGRATIONS_VERSIONNEES, _appliquer_migrations_versionnees

COLONNES = (('biens', 'identifiant_fiscal_local'), ('locataires', 'libelle_provisions'))

POSTERIEURES = ('provisions_regularisees', 'impots_refactures', 'tva_base_ht', 'jour_limite_paiement', 'periodicite_avis',
                'adresse_preneur', 'motif_fin_loyer', 'date_fin_loyer', 'logement_au_depart',
                'suivants_connus', 'fin_bail_a_la_sortie')

def _mig():
    """Documentation retirée de la version publique."""
    return importlib.import_module('db.migration_fonc1b_biens_baux')

def _infos(conn, table):
    return [(l[1], l[2], l[4]) for l in conn.execute(f"PRAGMA table_info({table})").fetchall()]

def _noms(conn, table):
    return [n for n, _t, _d in _infos(conn, table)]

@pytest.fixture
def base_ancienne(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    for table, nom in COLONNES:
        if nom in _noms(conn, table):
            conn.execute(f"ALTER TABLE {table} DROP COLUMN {nom}")
    conn.execute("INSERT INTO biens (id_bien, adresse_complete, type_lot, surface_m2, loyer_hc_base, charges_base) "
                 "VALUES ('B-FIC', '1 rue Fictive, 99999 Ville', 'Studio', 21.5, 45000, 3000)")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete) VALUES ('L-FIC', 'Locataire fictif')")
    conn.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, notes) "
                 "VALUES ('L-FIC', 3, 'Renouvelé', 'Signé', '2026-01-01', '2028-12-31', 'note fictive')")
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

def test_registre_porte_la_migration_juste_apres_celle_des_communications():
    """Documentation retirée de la version publique."""
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    mig = _mig()
    assert ids.count(mig.ID_MIGRATION) == 1
    assert ids.index(mig.ID_MIGRATION) == ids.index(mig_comm.ID_MIGRATION) + 1
    assert ids.index(mig.ID_MIGRATION) == 57
    assert MIGRATIONS_VERSIONNEES[57][2] is False

def test_colonnes_text_vides_par_defaut(base_ancienne):
    """Documentation retirée de la version publique."""
    mig = _mig()
    assert mig.migrer_biens_baux(base_ancienne) == 2
    for table, nom in COLONNES:
        assert (nom, 'TEXT', "''") in _infos(base_ancienne, table)
    assert base_ancienne.execute("SELECT identifiant_fiscal_local FROM biens").fetchone() == ('',)
    assert base_ancienne.execute("SELECT libelle_provisions FROM locataires").fetchone() == ('',)

def test_migration_rejouee_sans_effet_et_sans_erreur(base_ancienne):
    """Documentation retirée de la version publique."""
    mig = _mig()
    assert mig.migrer_biens_baux(base_ancienne) == 2
    base_ancienne.commit()
    avant = _empreinte(base_ancienne)
    assert mig.migrer_biens_baux(base_ancienne) == 0
    assert _empreinte(base_ancienne) == avant

def test_lignes_existantes_gardent_toutes_leurs_valeurs(base_ancienne):
    """Documentation retirée de la version publique."""
    _mig().migrer_biens_baux(base_ancienne)
    bien = base_ancienne.execute("SELECT * FROM biens WHERE id_bien = 'B-FIC'").fetchone()
    assert bien[:2] == ('B-FIC', None) and bien[2:4] == ('1 rue Fictive, 99999 Ville', 'Studio')
    assert bien[5:8] == (21.5, 45000, 3000)
    assert bien[-1] == ''
    bail = base_ancienne.execute("SELECT * FROM baux WHERE id_locataire = 'L-FIC'").fetchone()
    assert bail[1:5] == ('L-FIC', 3, 'Renouvelé', 'Signé')
    assert bail[7:10] == ('2026-01-01', '2028-12-31', 'note fictive')
    assert 'libelle_provisions' not in _noms(base_ancienne, 'baux')
    assert base_ancienne.execute("SELECT libelle_provisions FROM locataires WHERE id_locataire = 'L-FIC'").fetchone() == ('',)
    assert base_ancienne.execute("SELECT COUNT(*) FROM biens").fetchone() == (1,)
    assert base_ancienne.execute("SELECT COUNT(*) FROM baux").fetchone() == (1,)

def test_colonne_deja_presente_gardee_avec_sa_valeur(base_ancienne):
    """Documentation retirée de la version publique."""
    base_ancienne.execute("ALTER TABLE biens ADD COLUMN identifiant_fiscal_local TEXT DEFAULT ''")
    base_ancienne.execute("UPDATE biens SET identifiant_fiscal_local = 'IFL-FICTIF-1'")
    assert _mig().migrer_biens_baux(base_ancienne) == 1
    assert base_ancienne.execute("SELECT identifiant_fiscal_local FROM biens").fetchone() == ('IFL-FICTIF-1',)
    assert _noms(base_ancienne, 'locataires')[-1] == 'libelle_provisions'
    assert 'libelle_provisions' not in _noms(base_ancienne, 'baux')

def test_base_vierge_colonne_sur_locataires_et_absente_de_baux(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    assert ('libelle_provisions', 'TEXT', "''") in _infos(conn, 'locataires')
    assert 'libelle_provisions' not in _noms(conn, 'baux')
    conn.close()

def test_base_existante_colonne_sur_locataires_et_absente_de_baux(base_ancienne):
    """Documentation retirée de la version publique."""
    mig = _mig()
    mig.migrer_biens_baux(base_ancienne)
    assert 'libelle_provisions' in _noms(base_ancienne, 'locataires')
    assert 'libelle_provisions' not in _noms(base_ancienne, 'baux')
    assert mig.migrer_biens_baux(base_ancienne) == 0
    assert _noms(base_ancienne, 'locataires').count('libelle_provisions') == 1

def test_gabarit_egal_a_une_base_migree(db_test):
    """Documentation retirée de la version publique."""
    gabarit = sqlite3.connect(db_test)
    attendu = {t: [i for i in _infos(gabarit, t) if i[0] not in POSTERIEURES] for t, _n in COLONNES}
    for table, nom in COLONNES:
        assert nom in _noms(gabarit, table)
        gabarit.execute(f"ALTER TABLE {table} DROP COLUMN {nom}")
    _mig().migrer_biens_baux(gabarit)
    for table, _nom in COLONNES:
        assert [i for i in _infos(gabarit, table) if i[0] not in POSTERIEURES] == attendu[table]
    gabarit.close()

def test_registre_rejoue_sur_base_ancienne_ajoute_les_colonnes(base_ancienne):
    """Documentation retirée de la version publique."""
    mig = _mig()
    base_ancienne.execute("DELETE FROM schema_migrations WHERE id = ?", (mig.ID_MIGRATION,))
    base_ancienne.commit()
    _appliquer_migrations_versionnees(base_ancienne)
    base_ancienne.commit()
    for table, nom in COLONNES:
        assert nom in _noms(base_ancienne, table)
    assert base_ancienne.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (mig.ID_MIGRATION,)).fetchone() == (1,)
