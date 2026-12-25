# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import registre_cpt as reg
from db import schema

def _base_avant(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'avant.db'), isolation_level=None)
    conn.executescript(schema.SCHEMA)
    for sid, nom, regime, forme in (
            ('S-IS', 'SCI Saule', 'IS', 'SCI'), ('S-LMNP', 'Exploitant', 'LMNP', 'Nom propre'),
            ('S-LMP', 'Exploitant pro', 'LMP', 'Nom propre'),
            ('S-IR', 'SCI IR', 'IR', 'SCI'), ('S-IRS', 'SCI IR ponctuée', 'IR', ' s.c.i. '),
            ('S-NP', 'Revenus fonciers', 'IR', 'Nom propre'), ('S-NP2', 'Régime libre', 'Nom propre', ''),
            ('S-SARL', 'SARL à l IR', 'IR', 'SARL'), ('S-VIDE', 'Sans régime', '', 'SCI'),
            ('S-MIN', 'Régime en minuscules', ' is ', 'SCI')):
        conn.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique) VALUES (?, ?, ?, ?)",
                     (sid, nom, regime, forme))
    for ide, soc, statut in (('EX-IS', 'S-IS', 'a_verifier'), ('EX-LMNP', 'S-LMNP', 'a_verifier'), ('EX-IR', 'S-IR', 'a_verifier'),
                             ('EX-CLOS', 'S-LMP', 'clos')):
        conn.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, statut) "
                     "VALUES (?, ?, '2026-01-01', '2026-12-31', ?)", (ide, soc, statut))
    return conn

def _empreinte(conn, ignorer_cpt=True):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                                         "ORDER BY name")
              if not (ignorer_cpt and r[0].startswith('cpt_'))]
    return {t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}

def _etat_cpt(conn):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'cpt_%' ORDER BY name")]
    return {t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}

def _schema(conn):
    return conn.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()

def test_migration_inscrite_une_seule_fois_apres_la_migration_sy1():
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]

    assert ids.index('20261028_copro_controle_appels') < ids.index(reg.MIGRATION_ID)
    assert reg.MIGRATION_ID == '20261028_c1a_registre_partie_double'
    assert ids.count(reg.MIGRATION_ID) == 1
    entree = schema.MIGRATIONS_VERSIONNEES[ids.index(reg.MIGRATION_ID)]
    assert entree[1] is reg.migrer_registre_cpt and entree[2] is False

def test_base_neuve_a_la_migration_tracee_et_les_tables(db_test):
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (reg.MIGRATION_ID,)).fetchone()[0] == 1
    for t in reg.TABLES_REGISTRE:
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0] == 1
    noms = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'trg_cpt_%'")}
    assert noms == set(reg.DECLENCHEURS_ATTENDUS) and len(noms) == len(reg.DECLENCHEURS_ATTENDUS)
    assert conn.execute("SELECT COUNT(*) FROM cpt_plan").fetchone()[0] == 0
    conn.close()

def test_migration_n_ecrit_que_dans_les_tables_cpt_et_ensemence_les_bonnes_entites(tmp_path):
    conn = _base_avant(tmp_path)
    avant = _empreinte(conn)
    nb_tables_avant = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
    reg.migrer_registre_cpt(conn)
    assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] == nb_tables_avant + 10
    assert _empreinte(conn) == avant

    attendues = {'S-IS', 'S-LMNP', 'S-LMP', 'S-MIN', 'S-IR', 'S-IRS'}
    assert {r[0] for r in conn.execute("SELECT id_societe FROM cpt_entites WHERE partie_double = 1")} == attendues
    assert conn.execute("SELECT COUNT(*) FROM cpt_entites").fetchone()[0] == len(attendues)
    assert {r[0] for r in conn.execute("SELECT DISTINCT id_societe FROM cpt_plan")} == attendues
    assert {r[0] for r in conn.execute("SELECT DISTINCT id_societe FROM cpt_journaux")} == attendues
    assert [r[0] for r in conn.execute("SELECT code FROM cpt_journaux WHERE id_societe = 'S-IS' ORDER BY code")] == [
        'AC', 'AN', 'BQ', 'OD', 'VT']
    n = lambda soc: conn.execute("SELECT COUNT(*) FROM cpt_plan WHERE id_societe = ?", (soc,)).fetchone()[0]  # noqa: E731

    assert n('S-IS') == n('S-MIN') == 48 + 8
    assert n('S-LMNP') == n('S-LMP') == 49 + 8
    assert n('S-IR') == n('S-IRS') == 38 + 8
    assert conn.execute("SELECT COUNT(*) FROM cpt_plan WHERE origine = 'pcg' AND actif = 1").fetchone()[0] == (
        n('S-IS') * 2 + n('S-LMNP') * 2 + n('S-IR') * 2)
    for soc, present, absent in (('S-IR', '455000', '444000'), ('S-IR', '101300', '695100'), ('S-IS', '444000', '108000'),
                                 ('S-IS', '695100', '108000'), ('S-LMNP', '108000', '455000')):
        comptes = {r[0] for r in conn.execute("SELECT compte FROM cpt_plan WHERE id_societe = ?", (soc,))}
        assert present in comptes and absent not in comptes, (soc, present, absent)

def test_migration_rejouee_ne_change_rien(tmp_path):
    conn = _base_avant(tmp_path)
    reg.migrer_registre_cpt(conn)
    etat, structure, total = _etat_cpt(conn), _schema(conn), conn.total_changes
    toutes = _empreinte(conn, ignorer_cpt=False)
    reg.migrer_registre_cpt(conn)
    assert conn.total_changes == total
    assert _etat_cpt(conn) == etat and _schema(conn) == structure and _empreinte(conn, ignorer_cpt=False) == toutes
    assert etat['cpt_plan']

def test_migration_rejouee_garde_ajouts_et_desactivations_et_realigne_les_libelles_inutilises(tmp_path):
    conn = _base_avant(tmp_path)
    reg.migrer_registre_cpt(conn)

    conn.execute("UPDATE cpt_plan SET actif = 0 WHERE id_societe = 'S-IS' AND compte = '622610'")
    conn.execute("DELETE FROM cpt_plan WHERE id_societe = 'S-IS' AND compte = '622700'")
    conn.execute("INSERT INTO cpt_plan (id_societe, compte, libelle, origine) VALUES ('S-IS', '622900', 'Ajout', 'ajout')")
    conn.execute("UPDATE cpt_plan SET libelle = 'Mon libellé' WHERE id_societe = 'S-IS' AND compte = '622800'")
    reg.migrer_registre_cpt(conn)
    assert conn.execute("SELECT actif, libelle FROM cpt_plan WHERE id_societe = 'S-IS' AND compte = '622610'").fetchone() == (
        0, 'Honoraires comptables')
    assert conn.execute("SELECT libelle, origine FROM cpt_plan WHERE id_societe = 'S-IS' AND compte = '622900'"
                        ).fetchone() == ('Ajout', 'ajout')
    assert conn.execute("SELECT COUNT(*) FROM cpt_plan WHERE id_societe = 'S-IS' AND compte IN ('622700', '622900')"
                        ).fetchone()[0] == 2
    assert conn.execute("SELECT libelle FROM cpt_plan WHERE id_societe = 'S-IS' AND compte = '622800'"
                        ).fetchone()[0] == 'Honoraires divers'

def test_exercice_deja_clos_avant_la_migration_reste_tel_quel(tmp_path):
    conn = _base_avant(tmp_path)
    reg.migrer_registre_cpt(conn)
    assert conn.execute("SELECT statut FROM exercices_comptables WHERE id_exercice = 'EX-CLOS'").fetchone()[0] == 'clos'
    assert conn.execute("SELECT COUNT(*) FROM cpt_clotures").fetchone()[0] == 0
    conn.execute("UPDATE exercices_comptables SET libelle = 'Renommé' WHERE id_exercice = 'EX-CLOS'")

def test_ensemencer_entite_regime_sans_registre_ne_fait_rien(tmp_path):
    conn = _base_avant(tmp_path)
    reg.migrer_registre_cpt(conn)

    assert reg.ensemencer_entite(conn, 'S-NP', 'IR', 'Nom propre') == 0
    assert reg.ensemencer_entite(conn, 'S-SARL', 'IR', 'SARL') == 0
    assert reg.ensemencer_entite(conn, 'S-NP2', 'Nom propre') == 0
    assert reg.ensemencer_entite(conn, 'S-VIDE', '', 'SCI') == 0
    assert conn.execute("SELECT COUNT(*) FROM cpt_entites WHERE id_societe IN ('S-NP', 'S-SARL', 'S-NP2', 'S-VIDE')"
                        ).fetchone()[0] == 0
    assert reg.ensemencer_entite(conn, 'S-NP', 'IS', 'SCI') > 0

def test_profils_de_plan_par_regime_et_forme():
    assert reg.profil_pour('IS', 'SCI') == 'societe_is' and reg.profil_pour('is', '') == 'societe_is'
    assert reg.profil_pour('LMNP', 'Nom propre') == 'exploitant' and reg.profil_pour('LMP') == 'exploitant'
    assert reg.profil_pour('IR', 'SCI') == 'sci_ir' and reg.profil_pour('ir', 'S.C.I.') == 'sci_ir'
    assert reg.profil_pour('IR', 'Nom propre') is None and reg.profil_pour('IR', '') is None
    assert reg.profil_pour('IR', 'SARL') is None and reg.profil_pour('Nom propre', 'SCI') is None
    assert reg.profil_pour(None, None) is None

def test_plans_par_profil_constante_unique_et_sci_ir_sans_impot_sur_les_benefices():
    assert set(reg.PLANS_PAR_PROFIL) == {'societe_is', 'exploitant', 'sci_ir'}
    societe = {c.numero for c in reg.PLANS_PAR_PROFIL['societe_is']}
    sci_ir = {c.numero for c in reg.PLANS_PAR_PROFIL['sci_ir']}

    assert societe - sci_ir == {'444000', '695100', '445510', '445660', '445670', '445711', '448600', '468600',
                                '468700', '486000'}
    assert sci_ir <= societe
    assert {'455000', '101300', '110000', '706100'} <= sci_ir
    assert reg.plan_pour_regime('IR', 'SCI') == reg.PLANS_PAR_PROFIL['sci_ir']

def _codes(plan):
    return [c.numero for c in plan]

def _tous_les_plans():
    return list(reg.PLANS_PAR_PROFIL.values()) + list(reg.PLANS_PAR_ENTITE.values())

def test_plan_sans_doublon_ni_compte_mal_forme():
    for plan in _tous_les_plans():
        assert len(set(_codes(plan))) == len(plan)
        for c in plan:
            assert c.numero.isdigit() and len(c.numero) == 6 and c.numero[0] in '1234567', c
            assert c.libelle.strip() and c.niveau in reg.NIVEAUX
            assert c.pcg.isdigit() and c.pcg[:3] == c.numero[:3], c

def test_plan_ni_67_ni_77_ni_79():
    """Documentation retirée de la version publique."""
    for plan in _tous_les_plans():
        for code in _codes(plan):
            assert not code.startswith(('671', '771', '6788', '7788', '79')), code
        assert {'672000', '772000', '678000', '778000'} <= set(_codes(plan))

@pytest.mark.parametrize('regime, present, absent', [
    ('IS', {'101300', '110000', '119000', '444000', '455000', '695100', '445711'}, {'108000'}),
    ('LMNP', {'108000', '445710', '408100', '418100'}, {'101300', '110000', '119000', '444000', '455000', '695100',
                                                       '445711'}),
    ('LMP', {'108000', '706000'}, {'444000', '455000', '695100'}),
])
def test_plan_societe_et_plan_exploitant(regime, present, absent):
    codes = set(_codes(reg.plan_pour_regime(regime)))
    assert present <= codes and not (absent & codes)

    assert {'120000', '129000', '164000', '165000', '213100', '281840', '401000', '411000', '512000', '622610',
            '635120', '661100', '681120', '706100', '708100'} <= codes
    assert reg.plan_pour_regime('IR') is None and reg.plan_pour_regime('') is None and reg.plan_pour_regime(None) is None

def test_libelles_cles_du_plan():
    societe = {c.numero: c.libelle for c in reg.plan_pour_regime('IS')}
    exploitant = {c.numero: c.libelle for c in reg.plan_pour_regime('LMNP')}
    assert societe['101300'] == 'Capital souscrit appelé versé' and '101300' not in exploitant
    assert societe['706100'] == 'Loyers' and societe['695100'] == 'Impôts sur les bénéfices dus en France'
    assert exploitant['108000'] == "Compte de l'exploitant"
