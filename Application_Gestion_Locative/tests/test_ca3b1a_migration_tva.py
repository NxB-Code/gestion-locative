"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from db import migration_tva_loyers as mig
from db import schema
from db.migration_tva_loyers import (
    COLONNES, DEFINITION_FLUX_TAUX, DEFINITION_FLUX_TVA, DEFINITION_LOCATAIRES_REGIME, DEFINITION_LOCATAIRES_TAUX,
    ID_MIGRATION, MSG_SQL, NOMS_DECLENCHEURS, migrer_tva_loyers,
)

NOUVELLES = {'locataires': ('regime_tva', 'taux_tva_pdm'), 'flux_financiers': ('taux_tva_pdm', 'tva_appelee')}

def schema_ancien_gabarit():
    """Documentation retirée de la version publique."""
    lignes = [l for l in schema.SCHEMA.splitlines()
              if not re.match(r'\s+(regime_tva|taux_tva_pdm|tva_appelee)\s', l) and 'CA-3b1-alpha' not in l
              and '20261101_ca3b1a_tva_loyers' not in l]
    texte = '\n'.join(lignes)
    return re.sub(r',(\s*\n\);)', r'\1', texte)

def base_ancienne(avec_lignes=True):
    c = sqlite3.connect(':memory:')
    c.executescript(schema_ancien_gabarit())
    if avec_lignes:
        c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Test')")
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, loyer_hc_bail, charges_bail, mois_reprise) "
                  "VALUES ('L1', 'Locataire Un', 50000, 5000, '2026-07')")
        c.execute("INSERT INTO locataires (id_locataire, identite_complete, loyer_hc_bail) VALUES ('L2', 'Locataire Deux', 80000)")
        for i, (m, enc) in enumerate((('2026-01', 55000), ('2026-02', 0), ('2026-03', 60000)), 1):
            c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                      "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) VALUES (?, ?, 'L1', 50000, 5000, 55000, ?, 'Soldé')",
                      (f'F{i}', m, enc))
        c.commit()
    return c

def base_gabarit_courant():
    c = sqlite3.connect(':memory:')
    c.executescript(schema.SCHEMA)
    return c

def colonnes(c, table):
    return {r[1] for r in c.execute(f'PRAGMA table_info({table})')}

def toutes_les_lignes(c, table, hors=()):
    """Documentation retirée de la version publique."""
    noms = [n for n in colonnes(c, table) if n not in NOUVELLES.get(table, ()) and n not in hors]
    noms.sort()
    return noms, c.execute(f'SELECT {", ".join(noms)} FROM {table} ORDER BY 1').fetchall()

def schema_sql(c):
    return c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()

def normalise(sql):
    return ' '.join((sql or '').split())

@pytest.fixture
def migree():
    c = base_ancienne()
    migrer_tva_loyers(c)
    c.commit()
    yield c
    c.close()

def refuse(c, sql, params=()):
    """Documentation retirée de la version publique."""
    try:
        c.execute(sql, params)
    except sqlite3.IntegrityError as exc:
        return str(exc)
    return None

def test_temoin_l_ancien_gabarit_n_a_aucune_des_quatre_colonnes():
    c = base_ancienne()
    for table, noms in NOUVELLES.items():
        assert not (set(noms) & colonnes(c, table)), table
    assert not {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} & set(NOMS_DECLENCHEURS)

def test_migration_ajoute_les_quatre_colonnes_sans_ecrire_une_ligne_et_tout_est_non_decide():
    c = base_ancienne()
    avant = {t: toutes_les_lignes(c, t) for t in NOUVELLES}
    nb = {t: c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in NOUVELLES}
    changements = c.total_changes
    migrer_tva_loyers(c)
    assert c.total_changes == changements
    for table, noms in NOUVELLES.items():
        assert set(noms) <= colonnes(c, table)
        assert toutes_les_lignes(c, table) == avant[table]
        assert c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == nb[table]
    assert c.execute("SELECT COUNT(*), COUNT(regime_tva), COUNT(taux_tva_pdm) FROM locataires").fetchone() == (2, 0, 0)
    assert c.execute("SELECT COUNT(*), COUNT(taux_tva_pdm), SUM(tva_appelee) FROM flux_financiers").fetchone() == (3, 0, 0)
    assert {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} >= set(NOMS_DECLENCHEURS)

def test_deux_lancements_sur_l_ancienne_base_le_second_ne_change_rien():
    c = base_ancienne()
    migrer_tva_loyers(c)
    apres_1 = schema_sql(c)
    lignes_1 = {t: toutes_les_lignes(c, t) for t in NOUVELLES}
    toutes_1 = c.execute("SELECT * FROM flux_financiers ORDER BY id_transaction").fetchall()
    changements = c.total_changes
    migrer_tva_loyers(c)
    assert schema_sql(c) == apres_1
    assert {t: toutes_les_lignes(c, t) for t in NOUVELLES} == lignes_1
    assert c.execute("SELECT * FROM flux_financiers ORDER BY id_transaction").fetchall() == toutes_1
    assert c.total_changes == changements

def test_chaine_complete_de_demarrage_deux_fois_sur_l_ancienne_base():
    """Documentation retirée de la version publique."""
    c = base_ancienne()

    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (id TEXT PRIMARY KEY, "
              "applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))")
    for mig_id, _fonction, _tolerante in schema.MIGRATIONS_VERSIONNEES:
        if mig_id != ID_MIGRATION:
            c.execute("INSERT INTO schema_migrations (id) VALUES (?)", (mig_id,))
    c.commit()

    def demarrer():
        c.executescript(schema.SCHEMA)
        schema._migrate(c)
        schema._appliquer_migrations_versionnees(c)
        c.commit()

    demarrer()
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (ID_MIGRATION,)).fetchone()[0] == 1
    for table, noms in NOUVELLES.items():
        assert set(noms) <= colonnes(c, table)

    assert c.execute("SELECT loyer_hc_bail, charges_bail, mois_reprise, regime_tva, taux_tva_pdm FROM locataires "
                     "WHERE id_locataire='L1'").fetchone() == (50000, 5000, '2026-07', None, None)
    assert c.execute("SELECT total_appele, total_encaisse_reel, taux_tva_pdm, tva_appelee FROM flux_financiers "
                     "WHERE id_transaction='F1'").fetchone() == (55000, 55000, None, 0)
    figee = (schema_sql(c), c.execute("SELECT * FROM flux_financiers ORDER BY 1").fetchall(),
             c.execute("SELECT * FROM locataires ORDER BY 1").fetchall(),
             c.execute("SELECT id FROM schema_migrations ORDER BY id").fetchall())
    demarrer()
    assert (schema_sql(c), c.execute("SELECT * FROM flux_financiers ORDER BY 1").fetchall(),
            c.execute("SELECT * FROM locataires ORDER BY 1").fetchall(),
            c.execute("SELECT id FROM schema_migrations ORDER BY id").fetchall()) == figee

@pytest.mark.parametrize('table, colonne, definition', COLONNES)
def test_gabarit_et_migration_ont_la_meme_colonne_et_le_meme_texte(migree, table, colonne, definition):
    gabarit = base_gabarit_courant()
    c_gab = [r for r in gabarit.execute(f'PRAGMA table_info({table})') if r[1] == colonne]
    c_mig = [r for r in migree.execute(f'PRAGMA table_info({table})') if r[1] == colonne]
    assert len(c_gab) == len(c_mig) == 1
    assert c_gab[0][2:] == c_mig[0][2:]
    fragment = f'{colonne} {definition}'
    for base in (gabarit, migree):
        sql = normalise(base.execute("SELECT sql FROM sqlite_master WHERE name = ?", (table,)).fetchone()[0])
        assert fragment in sql, (table, colonne)

@pytest.mark.parametrize('sql, valeur', [
    ("UPDATE locataires SET regime_tva = ? WHERE id_locataire = 'LT'", 'inconnu'),
    ("UPDATE locataires SET taux_tva_pdm = ? WHERE id_locataire = 'LT'", 550.5),
    ("UPDATE locataires SET taux_tva_pdm = ? WHERE id_locataire = 'LT'", 10001),
    ("UPDATE flux_financiers SET taux_tva_pdm = ? WHERE id_transaction = 'FG'", 550.5),
    ("UPDATE flux_financiers SET taux_tva_pdm = ? WHERE id_transaction = 'FG'", 10001),
    ("UPDATE flux_financiers SET taux_tva_pdm = ? WHERE id_transaction = 'FG'", -1),
    ("UPDATE flux_financiers SET taux_tva_pdm = ? WHERE id_transaction = 'FG'", 'abc'),
    ("UPDATE flux_financiers SET tva_appelee = ? WHERE id_transaction = 'FG'", 'abc'),
    ("UPDATE flux_financiers SET tva_appelee = ? WHERE id_transaction = 'FG'", 12.5),
    ("UPDATE flux_financiers SET tva_appelee = ? WHERE id_transaction = 'FG'", None),
])
def test_le_gabarit_des_bases_neuves_refuse_les_memes_valeurs(sql, valeur):
    """Documentation retirée de la version publique."""
    c = base_gabarit_courant()
    c.execute("INSERT INTO locataires (id_locataire) VALUES ('LT')")
    c.execute("INSERT INTO flux_financiers (id_transaction, taux_tva_pdm, tva_appelee) VALUES ('FG', 1000, 0)")
    assert refuse(c, sql, (valeur,)) is not None

def test_le_gabarit_des_bases_neuves_a_les_valeurs_par_defaut_non_decidees():
    c = base_gabarit_courant()
    c.execute("INSERT INTO locataires (id_locataire) VALUES ('LT')")
    c.execute("INSERT INTO flux_financiers (id_transaction) VALUES ('FG')")
    assert c.execute("SELECT regime_tva, taux_tva_pdm FROM locataires").fetchone() == (None, None)
    assert c.execute("SELECT taux_tva_pdm, tva_appelee FROM flux_financiers").fetchone() == (None, 0)

def test_la_base_neuve_trace_la_migration_et_a_les_deux_declencheurs(app_test, db_test):
    c = sqlite3.connect(db_test)
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (ID_MIGRATION,)).fetchone()[0] == 1
    assert {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_tva_flux_%'")} \
        == set(NOMS_DECLENCHEURS)
    for table, noms in NOUVELLES.items():
        assert set(noms) <= colonnes(c, table)
    c.close()

TAUX_ACCEPTES = [None, 0, 1, 550, 1000, 10000, 100.0]
TAUX_REFUSES = [550.5, 'abc', '', -1, 10001, 10000.5, b'1000', '10 %']

def _sem_locataire(c, id_loc='LT'):
    c.execute("INSERT OR IGNORE INTO locataires (id_locataire) VALUES (?)", (id_loc,))

@pytest.mark.parametrize('valeur', TAUX_ACCEPTES)
def test_taux_du_contrat_accepte(migree, valeur):
    _sem_locataire(migree)
    assert refuse(migree, "UPDATE locataires SET taux_tva_pdm = ? WHERE id_locataire = 'LT'", (valeur,)) is None
    stocke = migree.execute("SELECT taux_tva_pdm, typeof(taux_tva_pdm) FROM locataires WHERE id_locataire='LT'").fetchone()
    assert stocke == (None, 'null') if valeur is None else stocke[1] == 'integer'

@pytest.mark.parametrize('valeur', TAUX_REFUSES)
def test_taux_du_contrat_refuse(migree, valeur):
    _sem_locataire(migree)
    assert refuse(migree, "UPDATE locataires SET taux_tva_pdm = ? WHERE id_locataire = 'LT'", (valeur,)) is not None

@pytest.mark.parametrize('valeur', TAUX_ACCEPTES)
def test_taux_du_flux_accepte(migree, valeur):

    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm) VALUES ('FX', 'L1', ?)",
                  (valeur,)) is None

@pytest.mark.parametrize('valeur', TAUX_REFUSES)
def test_taux_du_flux_refuse(migree, valeur):
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm) VALUES ('FX', 'L1', ?)",
                  (valeur,)) is not None
    assert migree.execute("SELECT COUNT(*) FROM flux_financiers WHERE id_transaction = 'FX'").fetchone()[0] == 0

@pytest.mark.parametrize('regime', [None] + list(mig.REGIMES))
def test_regime_accepte(migree, regime):
    _sem_locataire(migree)
    assert refuse(migree, "UPDATE locataires SET regime_tva = ? WHERE id_locataire = 'LT'", (regime,)) is None

@pytest.mark.parametrize('regime', ['inconnu', '', 'Exonere', 'exonéré', 'taxable', ' exonere', 5, b'exonere'])
def test_regime_refuse(migree, regime):
    _sem_locataire(migree)
    assert refuse(migree, "UPDATE locataires SET regime_tva = ? WHERE id_locataire = 'LT'", (regime,)) is not None

@pytest.mark.parametrize('tva', [0, 1234, -500, 10 ** 9])
def test_tva_appelee_acceptee_sans_borne_de_signe(migree, tva):
    """Documentation retirée de la version publique."""
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('FX', 'L1', 1000, ?)", (tva,)) is None

@pytest.mark.parametrize('tva', ['abc', 12.5, b'12', ''])
def test_tva_appelee_refusee_si_pas_entiere(migree, tva):
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('FX', 'L1', 1000, ?)", (tva,)) is not None

def test_tva_appelee_vaut_zero_par_defaut_et_refuse_null(migree):
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire) VALUES ('FX', 'L1')") is None
    assert migree.execute("SELECT tva_appelee, typeof(tva_appelee), taux_tva_pdm FROM flux_financiers "
                          "WHERE id_transaction='FX'").fetchone() == (0, 'integer', None)
    message = refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                             "VALUES ('FY', 'L1', 1000, NULL)")
    assert message is not None and 'NOT NULL' in message

@pytest.mark.parametrize('tva', [1, -1, 500, -500, 12345])
def test_insert_taux_vide_et_tva_non_nulle_refuse(migree, tva):
    message = refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, tva_appelee) VALUES ('FX', 'L1', ?)",
                     (tva,))
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT COUNT(*) FROM flux_financiers WHERE id_transaction = 'FX'").fetchone()[0] == 0

def test_insert_temoins_qui_different_sur_un_seul_critere_et_passent(migree):
    """Documentation retirée de la version publique."""
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('T1', 'L1', 1000, 500)") is None
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('T2', 'L1', NULL, 0)") is None
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('T3', 'L1', 1, 500)") is None
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('T4', 'L1', 1000, -500)") is None
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                          "VALUES ('T5', 'L1', 0, 0)") is None

@pytest.mark.parametrize('tva', [1, -1, 500, -500])
def test_insert_taux_zero_decide_et_tva_non_nulle_refuse(migree, tva):
    """Documentation retirée de la version publique."""
    message = refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) "
                             "VALUES ('FX', 'L1', 0, ?)", (tva,))
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT COUNT(*) FROM flux_financiers WHERE id_transaction = 'FX'").fetchone()[0] == 0

def test_update_taux_zero_decide_et_tva_non_nulle_refuse(migree):
    migree.execute("INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) VALUES ('Z0', 'L1', 0, 0)")
    message = refuse(migree, "UPDATE flux_financiers SET tva_appelee = 500 WHERE id_transaction = 'Z0'")
    assert message is not None and 'TVA incoherente' in message
    _flux_decide(migree, 'FD', 1000, 500)
    message = refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = 0 WHERE id_transaction = 'FD'")
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT taux_tva_pdm, tva_appelee FROM flux_financiers WHERE id_transaction='FD'").fetchone() == (1000, 500)

    assert refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = 0, tva_appelee = 0 WHERE id_transaction = 'FD'") is None
    assert refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = 1, tva_appelee = 500 WHERE id_transaction = 'Z0'") is None

def test_insert_tva_nulle_taux_vide_la_trace_est_celle_du_declencheur(migree):
    """Documentation retirée de la version publique."""
    message = refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, tva_appelee) VALUES ('FX', 'L1', NULL)")
    assert message is not None and 'TVA incoherente' in message

def test_insert_or_replace_ne_contourne_pas_le_declencheur(migree):
    message = refuse(migree, "INSERT OR REPLACE INTO flux_financiers (id_transaction, id_locataire, tva_appelee) "
                             "VALUES ('F1', 'L1', 777)")
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT total_appele FROM flux_financiers WHERE id_transaction = 'F1'").fetchone()[0] == 55000

def _flux_decide(c, id_flux='FD', taux=1000, tva=500):
    c.execute("INSERT INTO flux_financiers (id_transaction, id_locataire, taux_tva_pdm, tva_appelee) VALUES (?, 'L1', ?, ?)",
              (id_flux, taux, tva))

def test_update_qui_efface_le_taux_d_un_flux_qui_porte_une_tva_refuse(migree):
    _flux_decide(migree)
    message = refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = NULL WHERE id_transaction = 'FD'")
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT taux_tva_pdm, tva_appelee FROM flux_financiers WHERE id_transaction='FD'").fetchone() == (1000, 500)

@pytest.mark.parametrize('tva', [1, -300, 12345])
def test_update_qui_pose_une_tva_sur_un_flux_sans_taux_refuse(migree, tva):
    message = refuse(migree, "UPDATE flux_financiers SET tva_appelee = ? WHERE id_transaction = 'F1'", (tva,))
    assert message is not None and 'TVA incoherente' in message
    assert migree.execute("SELECT tva_appelee FROM flux_financiers WHERE id_transaction='F1'").fetchone()[0] == 0

def test_update_tva_nulle_sur_un_flux_sans_taux_la_trace_est_celle_du_declencheur(migree):
    message = refuse(migree, "UPDATE flux_financiers SET tva_appelee = NULL WHERE id_transaction = 'F1'")
    assert message is not None and 'TVA incoherente' in message

def test_update_temoins_qui_passent(migree):
    _flux_decide(migree)

    assert refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = 1000, tva_appelee = 5500 WHERE id_transaction = 'F2'") is None

    assert refuse(migree, "UPDATE flux_financiers SET taux_tva_pdm = NULL, tva_appelee = 0 WHERE id_transaction = 'FD'") is None

    assert refuse(migree, "UPDATE flux_financiers SET total_encaisse_reel = 1 WHERE id_transaction = 'F3'") is None

    assert refuse(migree, "UPDATE flux_financiers SET tva_appelee = -250 WHERE id_transaction = 'F2'") is None

def test_update_or_replace_ne_contourne_pas_le_declencheur(migree):
    message = refuse(migree, "UPDATE OR REPLACE flux_financiers SET tva_appelee = 9 WHERE id_transaction = 'F1'")
    assert message is not None and 'TVA incoherente' in message

def test_les_deux_declencheurs_existent_et_portent_le_message(migree):
    sql = {r[0]: r[1] for r in migree.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'")}
    assert set(NOMS_DECLENCHEURS) <= set(sql)
    for nom in NOMS_DECLENCHEURS:
        assert MSG_SQL in sql[nom] and 'IS NOT 0' in sql[nom] and 'COALESCE(NEW.taux_tva_pdm, 0) = 0' in sql[nom]
    assert "'" not in MSG_SQL

def test_un_declencheur_perime_est_repose(migree):
    """Documentation retirée de la version publique."""
    attendu = migree.execute("SELECT sql FROM sqlite_master WHERE name = 'trg_tva_flux_insert'").fetchone()[0]
    migree.execute("DROP TRIGGER trg_tva_flux_insert")
    migree.execute("CREATE TRIGGER trg_tva_flux_insert BEFORE INSERT ON flux_financiers WHEN 0 BEGIN SELECT 1; END")
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, tva_appelee) VALUES ('FX', 'L1', 9)") is None
    migree.execute("DELETE FROM flux_financiers WHERE id_transaction = 'FX'")
    migrer_tva_loyers(migree)
    assert migree.execute("SELECT sql FROM sqlite_master WHERE name = 'trg_tva_flux_insert'").fetchone()[0] == attendu
    assert refuse(migree, "INSERT INTO flux_financiers (id_transaction, id_locataire, tva_appelee) VALUES ('FX', 'L1', 9)") is not None

def test_le_retour_arriere_des_declencheurs_en_cas_d_echec(migree, monkeypatch):
    """Documentation retirée de la version publique."""
    avant = {r[0]: r[1] for r in migree.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_tva_%'")}
    assert set(avant) == set(NOMS_DECLENCHEURS)
    casse = dict(mig._DDL_DECLENCHEURS)
    casse['trg_tva_flux_update'] = "CREATE TRIGGER trg_tva_flux_update BEFORE UPDATE ON table_qui_n_existe_pas BEGIN SELECT 1; END"
    monkeypatch.setattr(mig, '_DDL_DECLENCHEURS', casse)
    with pytest.raises(sqlite3.Error):
        mig.poser_declencheurs(migree)
    assert not migree.in_transaction
    apres = {r[0]: r[1] for r in migree.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'trg_tva_%'")}
    assert apres == avant
    assert refuse(migree, "UPDATE flux_financiers SET tva_appelee = 9 WHERE id_transaction = 'F1'") is not None

def test_la_base_neuve_a_aussi_la_garde(app_test, db_test):
    c = sqlite3.connect(db_test)
    message = refuse(c, "INSERT INTO flux_financiers (id_transaction, id_locataire, tva_appelee) VALUES ('FX', NULL, 5)")
    assert message is not None and 'TVA incoherente' in message
    c.close()

def test_migration_inscrite_une_fois_en_fin_de_registre_et_non_tolerante():
    """Documentation retirée de la version publique."""
    from db.point_de_reprise import ID_MIGRATION as ID_REPRISE
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_MIGRATION) == 1 and len(ids) == len(set(ids))
    assert ids.index(ID_REPRISE) < ids.index(ID_MIGRATION)
    entree = schema.MIGRATIONS_VERSIONNEES[ids.index(ID_MIGRATION)]
    assert entree[1] is migrer_tva_loyers and entree[2] is False

def test_les_regimes_du_check_sont_ceux_du_module_de_calcul():
    from db import tva_loyers
    assert tva_loyers.REGIMES is mig.REGIMES or tuple(tva_loyers.REGIMES) == tuple(mig.REGIMES)
    assert set(tva_loyers.MENTIONS) == set(mig.REGIMES)
    assert set(tva_loyers.REGIMES_TAXABLES) <= set(mig.REGIMES)
