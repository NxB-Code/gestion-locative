"""Documentation retirée de la version publique."""
import importlib
import sqlite3

import pytest

from db import backup

ID_NEUVE = '20261223_preavis_fin_loyer'
ID_PRECEDENTE = '20261213_tvaloy_l7t1c_adresse_preneur'
COLONNES = ('motif_fin_loyer', 'date_fin_loyer', 'logement_au_depart', 'suivants_connus', 'fin_bail_a_la_sortie')
DECLENCHEURS = ['trg_fin_loyer_logement', 'trg_fin_loyer_retour', 'trg_fin_loyer_suivant']
SELECT_DECLENCHEURS = "SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'trg_fin_loyer%' ORDER BY name"

def _mig():
    return importlib.import_module('db.migration_preavis_fin_loyer')

def _lignes(chemin, requete, params=()):
    conn = sqlite3.connect(chemin)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _colonnes(chemin):
    return {l[1]: (l[2], l[3], l[4]) for l in _lignes(chemin, "PRAGMA table_info(locataires)")}

def test_base_vierge_porte_les_colonnes_vides_par_defaut_et_les_declencheurs(db_test):
    assert [n for n, in _lignes(db_test, SELECT_DECLENCHEURS)] == DECLENCHEURS
    colonnes = _colonnes(db_test)
    for nom in COLONNES:
        assert colonnes[nom] == ('TEXT', 1, "''"), (nom, colonnes.get(nom))

def test_migration_ajoute_les_colonnes_sans_toucher_aux_lignes_puis_ne_fait_plus_rien():
    mig = _mig()
    assert mig.ID_MIGRATION == ID_NEUVE
    vide = sqlite3.connect(':memory:')
    assert mig.migrer_fin_loyer(vide) == 0
    vide.close()
    conn = sqlite3.connect(':memory:')
    conn.execute("CREATE TABLE locataires (id_locataire TEXT PRIMARY KEY, identite_complete TEXT)")
    conn.execute("INSERT INTO locataires VALUES ('L-1', 'Locataire fictif 1')")
    assert mig.migrer_fin_loyer(conn) == 5
    assert conn.execute("SELECT * FROM locataires").fetchall() == [('L-1', 'Locataire fictif 1', '', '', '', '', '')]
    assert conn.execute(SELECT_DECLENCHEURS).fetchall() == []
    conn.execute("UPDATE locataires SET motif_fin_loyer = 'un_mois', date_fin_loyer = '2027-05-20'")
    assert mig.migrer_fin_loyer(conn) == 0
    assert conn.execute("SELECT motif_fin_loyer, date_fin_loyer FROM locataires").fetchall() == [('un_mois', '2027-05-20')]
    conn.close()

def test_registre_la_migration_vient_en_dernier_des_migrations_connues_et_n_est_pas_toleree():
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_NEUVE) == 1
    assert ids.index(ID_NEUVE) > ids.index(ID_PRECEDENTE)
    entree = MIGRATIONS_VERSIONNEES[ids.index(ID_NEUVE)]
    assert entree[1] is _mig().migrer_fin_loyer and entree[2] is False

@pytest.fixture
def base_de_la_1_0(db_test, tmp_path):
    """Documentation retirée de la version publique."""
    from db.operations import set_parametre
    destination = tmp_path / 'sauvegardes'
    destination.mkdir()
    set_parametre('backup_destination', str(destination))
    _lignes(db_test, "INSERT INTO locataires (id_locataire, identite_complete, loyer_hc_bail) VALUES ('L-1.0', 'Fictif', 90000)")
    _lignes(db_test, "DELETE FROM schema_migrations WHERE id = ?", (ID_NEUVE,))
    for nom in DECLENCHEURS:
        _lignes(db_test, f"DROP TRIGGER {nom}")
    for nom in COLONNES:
        _lignes(db_test, f"ALTER TABLE locataires DROP COLUMN {nom}")
    backup.reinitialiser_sauvegardes_forcees_pour_tests()
    yield db_test, destination
    backup.reinitialiser_sauvegardes_forcees_pour_tests()

def test_base_existante_sauvegardee_avant_puis_migree_sans_changer_une_ligne(base_de_la_1_0):
    from db import schema
    chemin, destination = base_de_la_1_0
    avant = _lignes(chemin, "SELECT * FROM locataires")
    schema.init_db()
    copies = sorted(destination.glob('*_avant_migration_*'))
    assert len(copies) == 1
    assert not set(COLONNES) & set(_colonnes(str(copies[0])))
    assert _lignes(str(copies[0]), "SELECT * FROM locataires") == avant
    apres = _lignes(chemin, "SELECT * FROM locataires")
    assert [ligne[:-5] for ligne in apres] == avant and [ligne[-5:] for ligne in apres] == [('',) * 5]
    assert [n for n, in _lignes(chemin, SELECT_DECLENCHEURS)] == DECLENCHEURS
    assert _lignes(chemin, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (ID_NEUVE,)) == [(1,)]

def test_les_colonnes_ont_le_meme_type_sur_une_base_neuve_et_sur_une_base_migree(db_test, base_de_la_1_0):
    from db import schema
    chemin, _ = base_de_la_1_0
    schema.init_db()
    migrees = _colonnes(chemin)
    assert [migrees[n] for n in COLONNES] == [('TEXT', 1, "''")] * 5
