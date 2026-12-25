"""Documentation retirée de la version publique."""
import ast
import json
import re
import sqlite3
from pathlib import Path

import pytest

from db import declarations_deposees as dd
from db import schema
from db.faits_declares import faits_du_flux
from db.garde_exercice_clos import declarations_touchees
from tests.ec1a_outils import SOC, depot, flux, lecture, locataire, paye, poser_reprise, semis_simple, societe, sql

APP = Path(__file__).resolve().parent.parent
P2025 = ('2025-01-01', '2025-12-31')

def journal(db, type_action=None):
    requete = "SELECT type_action, entite_type, entite_id, description, detail_avant, detail_apres, id_societe, " \
              "est_automatique FROM journal_audit"
    if type_action:
        return sql(db, requete + " WHERE type_action = ? ORDER BY id_action", (type_action,))
    return sql(db, requete + " WHERE type_action LIKE 'declaration_%' ORDER BY id_action")

def _base_avant_le_lot():
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.executescript(schema.SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (id TEXT PRIMARY KEY, "
              "applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))")
    for mig_id, _f, _t in schema.MIGRATIONS_VERSIONNEES:
        if mig_id != dd.ID_MIGRATION:
            c.execute("INSERT INTO schema_migrations (id) VALUES (?)", (mig_id,))
    c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Test')")
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete) VALUES ('B1', 'S1', 'Adresse B1')")
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, loyer_hc_bail) "
              "VALUES ('L1', 'Locataire Un', 'B1', 60000)")
    c.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
              "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
              "VALUES ('F1', '2026-01', 'L1', 60000, 5000, 65000, 65000, 'Soldé')")
    c.commit()
    return c

def _etat(c):
    return ([tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")],
            {t: [tuple(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY rowid')]
             for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                                   "ORDER BY name").fetchall()})

def test_la_base_d_avant_le_lot_n_a_pas_la_table():
    c = _base_avant_le_lot()
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'declarations_deposees'").fetchone()
    assert not c.execute("SELECT 1 FROM schema_migrations WHERE id = ?", (dd.ID_MIGRATION,)).fetchone()

def test_la_migration_cree_la_table_et_l_index_sans_ecrire_une_ligne_ni_toucher_aux_autres_tables():
    c = _base_avant_le_lot()
    avant = _etat(c)
    changements = c.total_changes
    schema._appliquer_migrations_versionnees(c)
    c.commit()
    apres = _etat(c)

    assert {t: l for t, l in apres[1].items() if t in avant[1] and t != 'schema_migrations'}         == {t: l for t, l in avant[1].items() if t != 'schema_migrations'}
    assert apres[1]['declarations_deposees'] == [] and set(apres[1]) - set(avant[1]) == {'declarations_deposees'}
    nouveaux = {n for _, n, _ in apres[0]} - {n for _, n, _ in avant[0]}
    assert nouveaux == {'declarations_deposees', dd.NOM_INDEX_UNICITE}
    assert c.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 0
    assert c.total_changes - changements == 1
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (dd.ID_MIGRATION,)).fetchone()[0] == 1

def test_deux_demarrages_de_suite_le_second_ne_change_rien():
    """Documentation retirée de la version publique."""
    c = _base_avant_le_lot()

    def demarrer():
        c.executescript(schema.SCHEMA)
        schema._migrate(c)
        schema._appliquer_migrations_versionnees(c)
        c.commit()

    demarrer()
    premier = _etat(c)
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (dd.ID_MIGRATION,)).fetchone()[0] == 1
    demarrer()

    second = _etat(c)
    assert second[0] == premier[0]
    assert {t: lignes for t, lignes in second[1].items() if lignes != premier[1].get(t)} == {}
    assert len(premier[1]) > 50
    assert second[1]['declarations_deposees'] == [] and len(second[1]['flux_financiers']) == 1

def test_la_migration_rejouee_directement_deux_fois_est_idempotente():
    c = _base_avant_le_lot()
    dd.migrer_declarations_deposees(c)
    c.execute("INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot) "
              "VALUES ('S1', '2072', '2025-01-01', '2025-12-31', '2026-05-20')")
    avant = [tuple(r) for r in c.execute("SELECT * FROM declarations_deposees")]
    sql_table = c.execute("SELECT sql FROM sqlite_master WHERE name = 'declarations_deposees'").fetchone()[0]
    dd.migrer_declarations_deposees(c)
    assert [tuple(r) for r in c.execute("SELECT * FROM declarations_deposees")] == avant
    assert c.execute("SELECT sql FROM sqlite_master WHERE name = 'declarations_deposees'").fetchone()[0] == sql_table

def test_l_index_perime_est_remplace_par_la_migration(db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute(f"DROP INDEX {dd.NOM_INDEX_UNICITE}")
    c.execute(f"CREATE UNIQUE INDEX {dd.NOM_INDEX_UNICITE} ON declarations_deposees (id_societe, nature)")
    dd.migrer_declarations_deposees(c)
    assert c.execute("SELECT sql FROM sqlite_master WHERE name = ?", (dd.NOM_INDEX_UNICITE,)).fetchone()[0] \
        == dd.DDL_INDEX_UNICITE
    c.close()

def test_le_registre_porte_la_migration_une_fois_en_fin_de_liste_et_non_tolerante():
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(dd.ID_MIGRATION) == 1
    entree = schema.MIGRATIONS_VERSIONNEES[ids.index(dd.ID_MIGRATION)]
    assert entree[1] is dd.migrer_declarations_deposees and entree[2] is False

    assert ids.index(dd.ID_MIGRATION) > ids.index(schema.ID_MIGRATION_TVA_LOYERS)

def test_la_base_neuve_a_la_table_la_trace_et_l_index(db_test):
    c = sqlite3.connect(db_test)
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (dd.ID_MIGRATION,)).fetchone()[0] == 1
    assert c.execute("SELECT sql FROM sqlite_master WHERE name = ?", (dd.NOM_INDEX_UNICITE,)).fetchone()[0] \
        == dd.DDL_INDEX_UNICITE
    assert c.execute("SELECT sql FROM sqlite_master WHERE name = 'declarations_deposees'").fetchone()[0] \
        == dd.DDL_TABLE.replace(' IF NOT EXISTS', '')
    colonnes = [r[1] for r in c.execute("PRAGMA table_info(declarations_deposees)")]
    assert colonnes == ['id', 'id_societe', 'nature', 'periode_debut', 'periode_fin', 'date_depot', 'date_estimee',
                        'rectificative', 'note', 'archive', 'cree_le']
    c.close()

def test_aucun_gabarit_ne_cree_la_table_hors_de_la_migration():
    assert 'declarations_deposees' not in schema.SCHEMA

BASE = {'id_societe': 'S1', 'nature': '2072', 'periode_debut': '2025-01-01', 'periode_fin': '2025-12-31',
        'date_depot': '2026-05-20', 'date_estimee': 0, 'rectificative': 0, 'archive': 0}

@pytest.fixture
def table(db_test):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Un')")
    c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S2', 'SCI Deux')")
    c.commit()
    yield c
    c.close()

def inserer(c, **valeurs):
    ligne = dict(BASE, **valeurs)
    colonnes = list(ligne)
    return c.execute(f"INSERT INTO declarations_deposees ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                     [ligne[k] for k in colonnes])

def refuse(c, **valeurs):
    try:
        inserer(c, **valeurs)
    except sqlite3.IntegrityError:
        return True
    return False

def test_la_ligne_de_base_est_acceptee_et_les_valeurs_par_defaut_sont_celles_du_lot(table):
    table.execute("INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot) "
                  "VALUES ('S1', '2072', '2025-01-01', '2025-12-31', '2026-05-20')")
    ligne = table.execute("SELECT date_estimee, rectificative, archive, note, cree_le FROM declarations_deposees").fetchone()
    assert ligne[:3] == (0, 0, 0) and ligne[3] == '' and re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', ligne[4])

@pytest.mark.parametrize('colonne', ['id_societe', 'nature', 'periode_debut', 'periode_fin', 'date_depot', 'date_estimee',
                                     'rectificative', 'archive'])
def test_aucune_colonne_obligatoire_n_accepte_null(table, colonne):
    assert refuse(table, **{colonne: None})

@pytest.mark.parametrize('nature', ['2043', '', '2072 ', 'ca3', 'TVA'])
def test_une_nature_hors_liste_est_refusee(table, nature):
    assert refuse(table, nature=nature)

@pytest.mark.parametrize('nature', ['2072', '2044', '2042', '2065', '2031', '2042-C-PRO', 'CA3', 'CA12'])
def test_les_huit_natures_sont_acceptees_dont_la_tva(table, nature):
    assert not refuse(table, nature=nature)

@pytest.mark.parametrize('colonne', ['periode_debut', 'periode_fin', 'date_depot'])
@pytest.mark.parametrize('valeur', ['2026-1-1', '26-01-01', '2026/01/01', '2026-01-011', '', '2025-02-30', '2026-13-01',
                                    '2026-00-10', 'AAAA-MM-JJ', b'2026-01-01'])
def test_une_date_mal_formee_ou_qui_n_existe_pas_est_refusee(table, colonne, valeur):
    assert refuse(table, **{colonne: valeur})

def test_les_dates_valides_aux_bords_sont_acceptees(table):
    assert not refuse(table, periode_debut='2024-02-29', periode_fin='2024-12-31', date_depot='2025-01-01')
    assert not refuse(table, nature='2044', periode_debut='2025-01-01', periode_fin='2025-12-31',
                      date_depot='2025-12-31')

def test_le_debut_ne_peut_pas_suivre_la_fin(table):
    assert refuse(table, periode_debut='2026-01-01', periode_fin='2025-12-31', date_depot='2026-06-01')
    assert not refuse(table, nature='2044', periode_debut='2025-12-31', periode_fin='2025-12-31')

def test_le_depot_ne_peut_pas_preceder_la_fin_de_la_periode(table):
    assert refuse(table, date_depot='2025-12-30')
    assert not refuse(table, nature='2044', date_depot='2025-12-31')

@pytest.mark.parametrize('colonne', ['date_estimee', 'rectificative', 'archive'])
@pytest.mark.parametrize('valeur, refusee', [(0, False), (1, False), (2, True), (-1, True), (0.5, True), ('abc', True),
                                             (b'1', True), (None, True)])
def test_un_booleen_est_un_entier_zero_ou_un(table, colonne, valeur, refusee):
    assert refuse(table, **{colonne: valeur}) is refusee

def test_une_seule_declaration_non_rectificative_par_periode_parmi_les_non_archivees(table):
    inserer(table)
    assert refuse(table, date_depot='2026-06-01')
    assert not refuse(table, id_societe='S2')
    assert not refuse(table, nature='2044')
    assert not refuse(table, periode_debut='2024-01-01', periode_fin='2024-12-31')
    assert not refuse(table, periode_debut='2025-01-01', periode_fin='2025-06-30', nature='2072')

def test_plusieurs_rectificatives_sont_permises_et_ne_comptent_pas_dans_l_unicite(table):
    inserer(table)
    for jour in ('2026-07-01', '2026-08-01', '2026-09-01'):
        assert not refuse(table, rectificative=1, date_depot=jour)
    assert table.execute("SELECT COUNT(*) FROM declarations_deposees WHERE rectificative = 1").fetchone()[0] == 3
    assert refuse(table, date_depot='2026-10-01')

def test_un_depot_archive_libere_la_place_et_plusieurs_archives_coexistent(table):
    inserer(table, archive=1)
    inserer(table, archive=1, date_depot='2026-06-01')
    assert not refuse(table)
    assert refuse(table, date_depot='2026-07-01')

def test_archiver_puis_restaurer_un_doublon_vivant_est_refuse_par_l_index(table):
    inserer(table, archive=1)
    inserer(table)
    with pytest.raises(sqlite3.IntegrityError):
        table.execute("UPDATE declarations_deposees SET archive = 0 WHERE archive = 1")

def test_la_cle_etrangere_refuse_une_societe_inconnue_quand_elle_est_active(table):
    table.execute("PRAGMA foreign_keys = ON")
    assert refuse(table, id_societe='INCONNUE')

def test_aucun_code_de_production_n_efface_le_registre():
    """Documentation retirée de la version publique."""
    motif = re.compile(r"DELETE\s+FROM\s+declarations_deposees|INSERT\s+OR\s+REPLACE\s+INTO\s+declarations_deposees|"
                       r"REPLACE\s+INTO\s+declarations_deposees|DROP\s+TABLE[^'\"]*declarations_deposees", re.I)
    fautifs = []
    for chemin in sorted(APP.rglob('*.py')):
        rel = chemin.relative_to(APP).as_posix()
        if rel.startswith(('tests/', 'Verifications/', 'scripts/', 'tools/', '.venv')):
            continue
        for noeud in ast.walk(ast.parse(chemin.read_text(encoding='utf-8-sig'))):
            if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and motif.search(noeud.value):
                fautifs.append(rel)
    assert fautifs == [], fautifs
    assert motif.search("DELETE FROM declarations_deposees WHERE id = 1")
    assert motif.search("INSERT OR REPLACE INTO declarations_deposees (a) VALUES (1)")

@pytest.fixture
def conn_soc(db_test):
    societe(db_test)
    c = lecture(db_test)
    yield c
    c.close()

def test_ajouter_ecrit_le_depot_et_une_ligne_de_journal_structuree(conn_soc, db_test):
    id_depot = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20', note='cabinet', maintenant='2026-11-02 10:00:00')
    conn_soc.commit()
    ligne = dd.depot(conn_soc, id_depot)
    assert (ligne['id_societe'], ligne['nature'], ligne['periode_debut'], ligne['periode_fin'], ligne['date_depot'],
            ligne['date_estimee'], ligne['rectificative'], ligne['archive'], ligne['note']) == (
        SOC, '2072', '2025-01-01', '2025-12-31', '2026-05-20', 0, 0, 0, 'cabinet')
    (entree,) = journal(db_test)
    assert entree[:3] == ('declaration_depot_ajout', 'declaration_deposee', str(id_depot))
    assert "2072 du 01/01/2025 au 31/12/2025, déposée le 20/05/2026" in entree[3]
    assert entree[4] == '' and json.loads(entree[5])['date_depot'] == '2026-05-20'
    assert entree[6] == SOC and entree[7] == 0
    assert sql(db_test, "SELECT date_action FROM journal_audit WHERE type_action = 'declaration_depot_ajout'") \
        == [('2026-11-02 10:00:00',)]

def test_le_journal_est_dans_la_transaction_de_l_appelant_annule_avec_elle(conn_soc, db_test):
    """Documentation retirée de la version publique."""
    dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20')
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees")[0][0] == 0
    assert sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE type_action = 'declaration_depot_ajout'")[0][0] == 0
    conn_soc.rollback()
    assert conn_soc.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 0
    assert conn_soc.execute("SELECT COUNT(*) FROM journal_audit WHERE type_action LIKE 'declaration_%'").fetchone()[0] == 0

def test_corriger_et_archiver_sont_journalises_avant_apres_dans_la_meme_transaction(conn_soc, db_test):
    id_depot = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20')
    conn_soc.commit()
    dd.corriger(conn_soc, id_depot, '2026-05-22', date_estimee=1, note='vraie date')
    dd.archiver(conn_soc, id_depot)
    conn_soc.rollback()
    assert dd.depot(conn_soc, id_depot)['date_depot'] == '2026-05-20' and dd.depot(conn_soc, id_depot)['archive'] == 0
    assert [l[0] for l in journal(db_test)] == ['declaration_depot_ajout']
    dd.corriger(conn_soc, id_depot, '2026-05-22', date_estimee=1, note='vraie date')
    dd.archiver(conn_soc, id_depot)
    conn_soc.commit()
    lignes = journal(db_test)
    assert [l[0] for l in lignes] == ['declaration_depot_ajout', 'declaration_depot_correction',
                                      'declaration_depot_archivage']
    correction = lignes[1]
    assert json.loads(correction[4])['date_depot'] == '2026-05-20' and json.loads(correction[5])['date_depot'] == '2026-05-22'
    assert json.loads(correction[5])['date_estimee'] == 1 and json.loads(correction[5])['note'] == 'vraie date'
    assert json.loads(lignes[2][4])['archive'] == 0 and json.loads(lignes[2][5])['archive'] == 1

def test_archiver_ne_supprime_jamais_la_ligne(conn_soc):
    id_depot = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20')
    dd.archiver(conn_soc, id_depot)
    assert conn_soc.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 1
    assert dd.lister(conn_soc, SOC) == []
    assert [d['id'] for d in dd.lister(conn_soc, SOC, avec_archives=True)] == [id_depot]
    assert dd.deposees_pour(conn_soc, SOC, '2072', *P2025) == []

@pytest.mark.parametrize('arguments, fragment', [
    (('INCONNUE', '2072', *P2025, '2026-05-20'), "Société introuvable"),
    ((SOC, '2043', *P2025, '2026-05-20'), "inconnue"),
    ((SOC, '2072', '2025-12-31', '2025-01-01', '2026-05-20'), "finit avant de commencer"),
    ((SOC, '2072', *P2025, '2025-12-30'), "précède la fin de la période (31/12/2025)"),
    ((SOC, '2072', *P2025, '2026-02-30'), "illisible"),
    ((SOC, '2072', *P2025, ''), "illisible"),
])
def test_les_refus_disent_ce_qui_bloque_et_n_ecrivent_rien(conn_soc, db_test, arguments, fragment):
    with pytest.raises(dd.RefusDeclaration) as exc:
        dd.ajouter(conn_soc, *arguments)
    assert fragment in str(exc.value)
    assert conn_soc.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 0
    assert conn_soc.execute("SELECT COUNT(*) FROM journal_audit WHERE type_action LIKE 'declaration_%'").fetchone()[0] == 0

def test_un_depot_le_jour_meme_de_la_fin_de_periode_est_accepte(conn_soc):
    """Documentation retirée de la version publique."""
    id_depot = dd.ajouter(conn_soc, SOC, '2044', *P2025, '2025-12-31')
    assert dd.depot(conn_soc, id_depot)['date_depot'] == '2025-12-31'

def test_un_doublon_est_refuse_avec_son_issue_et_une_rectificative_est_permise(conn_soc):
    dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20')
    with pytest.raises(dd.RefusDeclaration) as exc:
        dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-06-01')
    assert "déjà enregistrée (déposée le 20/05/2026)" in str(exc.value) and "corrigez-la" in str(exc.value)
    assert "rectificative" in str(exc.value)
    dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-06-01', rectificative=1)
    dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-07-01', rectificative=1)
    assert len(dd.deposees_pour(conn_soc, SOC, '2072', *P2025)) == 3
    assert dd.deposees_pour(conn_soc, SOC, '2072', *P2025)[0]['date_depot'] == '2026-07-01'

def test_corriger_refuse_un_depot_archive_ou_une_date_trop_tot_ou_un_doublon(conn_soc):
    a = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-05-20')
    b = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-06-01', rectificative=1)
    with pytest.raises(dd.RefusDeclaration, match="précède la fin"):
        dd.corriger(conn_soc, a, '2025-06-01')
    with pytest.raises(dd.RefusDeclaration, match="autre déclaration non rectificative"):
        dd.corriger(conn_soc, b, '2026-06-01', rectificative=0)
    dd.archiver(conn_soc, a)
    with pytest.raises(dd.RefusDeclaration, match="archivé"):
        dd.corriger(conn_soc, a, '2026-05-21')
    with pytest.raises(dd.RefusDeclaration, match="déjà archivé"):
        dd.archiver(conn_soc, a)
    with pytest.raises(dd.RefusDeclaration, match="introuvable"):
        dd.archiver(conn_soc, 99999)
    dd.corriger(conn_soc, b, '2026-06-01', rectificative=0)

AUJ = '2026-11-02'

def _semer_geste(db):
    """Documentation retirée de la version publique."""
    semis_simple(db)
    for ident, mois in (('F24', '2024-06'), ('F25', '2025-06'), ('F26', '2026-03')):
        flux(db, ident, 'LOC-EC', mois)

def test_les_periodes_proposees_sont_toutes_les_periodes_finies_non_prescrites_pas_tapees(db_test):
    """Documentation retirée de la version publique."""
    _semer_geste(db_test)
    conn = lecture(db_test)
    propositions = dd.periodes_proposees(conn, SOC, AUJ)
    conn.close()
    assert [(p['nature'], p['debut'], p['fin'], p['libelle'], p['deposee']) for p in propositions] == [
        ('2072', '2025-01-01', '2025-12-31', '2025', False), ('2072', '2024-01-01', '2024-12-31', '2024', False),
        ('2072', '2023-01-01', '2023-12-31', '2023', False)]

@pytest.mark.parametrize('aujourdhui, proposee', [('2026-12-31', False), ('2027-01-01', True)])
def test_une_periode_n_est_proposee_que_le_lendemain_de_sa_fin(db_test, aujourdhui, proposee):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    conn = lecture(db_test)
    debuts = [p['debut'] for p in dd.periodes_proposees(conn, SOC, aujourdhui)]
    conn.close()
    assert ('2026-01-01' in debuts) is proposee

@pytest.mark.parametrize('aujourdhui, proposee', [('2025-12-30', True), ('2025-12-31', True), ('2026-01-01', False)])
def test_une_periode_reste_proposee_jusqu_au_dernier_jour_de_reprise(db_test, aujourdhui, proposee):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    conn = lecture(db_test)
    debuts = [p['debut'] for p in dd.periodes_proposees(conn, SOC, aujourdhui)]
    conn.close()
    assert ('2022-01-01' in debuts) is proposee

def test_c3_un_loyer_de_janvier_paye_en_decembre_a_sa_declaration_proposee(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    paye(db_test, 'F1', 'LOC-EC', '2025-01', '2024-12-28')
    conn = lecture(db_test)
    fait_2024 = [f for f in faits_du_flux(conn, 'F1') if f['nature'] == '2072']
    proposees = [p['debut'] for p in dd.periodes_proposees(conn, SOC, AUJ)]
    conn.close()
    assert [(f['periode'][0], f['montant_centimes']) for f in fait_2024] == [('2024-01-01', 60000)]
    assert '2024-01-01' in proposees and '2025-01-01' in proposees
    assert '2022-01-01' not in proposees and '2026-01-01' not in proposees

def test_une_societe_a_l_is_se_voit_proposer_ses_exercices_pas_l_annee_civile(db_test):
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    conn = lecture(db_test)
    propositions = dd.periodes_proposees(conn, SOC, AUJ)
    conn.close()

    assert [(p['nature'], p['debut'], p['fin'], p['libelle']) for p in propositions] == [
        ('2065', '2025-07-01', '2026-06-30', 'du 01/07/2025 au 30/06/2026'),
        ('2065', '2024-07-01', '2025-06-30', 'du 01/07/2024 au 30/06/2025'),
        ('2065', '2023-07-01', '2024-06-30', 'du 01/07/2023 au 30/06/2024'),
        ('2065', '2022-07-01', '2023-06-30', 'du 01/07/2022 au 30/06/2023')]

def test_une_periode_deja_deposee_est_marquee_deposee(db_test):
    _semer_geste(db_test)
    depot(db_test, '2072', *P2025, '2026-05-20')
    conn = lecture(db_test)
    marques = {p['debut']: p['deposee'] for p in dd.periodes_proposees(conn, SOC, AUJ)}
    conn.close()
    assert marques == {'2025-01-01': True, '2024-01-01': False, '2023-01-01': False}

def test_le_plancher_est_celui_du_locataire_dans_le_geste_deposees_jusqu_au(db_test):
    """Documentation retirée de la version publique."""
    _semer_geste(db_test)
    poser_reprise(db_test, 'LOC-EC', '2025-03')
    sql(db_test, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = 'F26'")
    conn = lecture(db_test)
    geste = dd.periodes_proposees(conn, SOC, AUJ, depuis_premier_loyer=True)
    formulaire = dd.periodes_proposees(conn, SOC, AUJ)
    conn.close()
    assert [p['debut'] for p in geste] == ['2025-01-01']
    assert len(formulaire) == 3

def test_deposees_jusqu_au_cree_les_depots_manquants_a_la_date_limite_legale_estimee(db_test):
    _semer_geste(db_test)
    depot(db_test, '2072', '2023-01-01', '2023-12-31', '2024-05-06')
    conn = lecture(db_test)
    crees = dd.deposer_jusqu_au(conn, SOC, '2026-06-30', AUJ, maintenant='2026-11-02 11:00:00')
    conn.commit()

    assert [(d['periode_debut'], d['date_depot'], d['date_estimee'], d['rectificative']) for d in crees] == [
        ('2025-01-01', '2026-05-05', 1, 0), ('2024-01-01', '2025-05-05', 1, 0)]
    assert [d['nature'] for d in crees] == ['2072', '2072']
    assert len(journal(db_test, 'declaration_depot_ajout')) == 2
    assert dd.deposer_jusqu_au(conn, SOC, '2026-06-30', AUJ) == []
    assert conn.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 3
    conn.close()

@pytest.mark.parametrize('jusqu_au, attendues', [

    ('2025-05-04', []),
    ('2025-05-05', ['2024-01-01']),
    ('2026-05-04', ['2024-01-01']),
    ('2026-05-05', ['2025-01-01', '2024-01-01']),
    ('2026-11-02', ['2025-01-01', '2024-01-01']),
])
def test_c2_seules_les_periodes_dont_la_date_limite_est_echue_et_jamais_un_depot_apres_la_date_dite(
        db_test, jusqu_au, attendues):
    _semer_geste(db_test)
    conn = lecture(db_test)
    crees = dd.deposer_jusqu_au(conn, SOC, jusqu_au, AUJ)
    conn.close()
    assert [d['periode_debut'] for d in crees] == attendues
    assert all(d['date_depot'] <= jusqu_au for d in crees)

def test_c2_deposees_jusqu_au_le_15_02_2026_ne_depose_pas_la_2072_de_2025_et_la_laisse_libre(db_test):
    """Documentation retirée de la version publique."""
    semis_simple(db_test)
    paye(db_test, 'F25', 'LOC-EC', '2025-06', '2025-06-10')
    paye(db_test, 'F24', 'LOC-EC', '2024-06', '2024-06-10')
    conn = lecture(db_test)
    crees = dd.deposer_jusqu_au(conn, SOC, '2026-02-15', '2026-02-15')
    conn.commit()
    assert [(d['periode_debut'], d['date_depot']) for d in crees] == [('2024-01-01', '2025-05-05')]
    t = declarations_touchees(conn, faits_du_flux(conn, 'F25'), faits_du_flux(conn, 'F25', {'supprime': True}),
                              '2026-02-16')
    conn.close()
    assert t == []

def test_c2_une_date_dans_le_futur_est_refusee_sans_rien_ecrire(db_test):
    _semer_geste(db_test)
    conn = lecture(db_test)
    with pytest.raises(dd.RefusDeclaration) as exc:
        dd.deposer_jusqu_au(conn, SOC, '2026-11-03', AUJ)
    assert "03/11/2026) est postérieure à aujourd'hui (02/11/2026)" in str(exc.value)
    assert conn.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 0
    assert [d['periode_debut'] for d in dd.deposer_jusqu_au(conn, SOC, '2026-11-02', AUJ)] == ['2025-01-01', '2024-01-01']
    conn.close()

def test_un_depot_existant_n_est_pas_recree_mais_un_archive_l_est(db_test):
    _semer_geste(db_test)
    depot(db_test, '2072', *P2025, '2026-04-20')
    depot(db_test, '2072', '2024-01-01', '2024-12-31', '2025-04-20', archive=1)
    conn = lecture(db_test)
    crees = dd.deposer_jusqu_au(conn, SOC, '2026-06-30', AUJ)
    conn.close()
    assert [d['periode_debut'] for d in crees] == ['2024-01-01']
    assert sql(db_test, "SELECT date_depot FROM declarations_deposees WHERE periode_debut = '2025-01-01'") \
        == [('2026-04-20',)]

def test_la_date_estimee_d_un_exercice_is_est_la_cloture_plus_trois_mois(db_test):
    semis_simple(db_test, regime_2026='2065-IS', cloture='30/06')
    flux(db_test, 'F1', 'LOC-EC', '2024-09')
    conn = lecture(db_test)
    crees = dd.deposer_jusqu_au(conn, SOC, '2026-10-01', AUJ)
    conn.close()
    assert [(d['periode_fin'], d['date_depot']) for d in crees] == [('2026-06-30', '2026-09-30'),
                                                                    ('2025-06-30', '2025-09-30')]

def test_c8_un_depot_date_dans_le_futur_est_refuse_le_jour_meme_est_accepte(conn_soc):
    with pytest.raises(dd.RefusDeclaration) as exc:
        dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-11-03', aujourdhui='2026-11-02')
    assert "est dans le futur" in str(exc.value) and "03/11/2026" in str(exc.value)
    assert conn_soc.execute("SELECT COUNT(*) FROM declarations_deposees").fetchone()[0] == 0
    id_depot = dd.ajouter(conn_soc, SOC, '2072', *P2025, '2026-11-02', aujourdhui='2026-11-02')
    with pytest.raises(dd.RefusDeclaration, match="est dans le futur"):
        dd.corriger(conn_soc, id_depot, '2026-11-03', aujourdhui='2026-11-02')
    dd.corriger(conn_soc, id_depot, '2026-11-01', aujourdhui='2026-11-02')
    assert dd.depot(conn_soc, id_depot)['date_depot'] == '2026-11-01'

def _repondre_pas_encore_deposee(db, reponse='pas_deposee', quand='2026-06-10 09:00:00'):
    """Documentation retirée de la version publique."""
    semis_simple(db)
    paye(db, 'F1', 'LOC-EC', '2025-06', '2025-06-10')
    conn = lecture(db)
    avant = faits_du_flux(conn, 'F1')
    apres = faits_du_flux(conn, 'F1', {'supprime': True})
    (touche,) = declarations_touchees(conn, avant, apres, '2026-06-10')
    assert touche['etat'] == 'presumee'
    dd.journaliser_reponse(conn, touche, reponse, 'libre', maintenant=quand)
    conn.commit()
    return conn

def test_s15_un_depot_date_avant_la_reponse_liste_le_changement(db_test):
    conn = _repondre_pas_encore_deposee(db_test)
    assert dd.changements_avant_depot(conn, SOC) == []
    dd.ajouter(conn, SOC, '2072', *P2025, '2026-05-20')
    liste = dd.changements_avant_depot(conn, SOC)
    conn.close()
    assert liste == [{'reponse_le': '2026-06-10 09:00:00', 'nature': '2072', 'periode_debut': '2025-01-01',
                      'periode_fin': '2025-12-31', 'delta_centimes': -60000, 'sens': 'contribuable',
                      'id_depot': 1, 'date_depot': '2026-05-20'}]

def test_s15_un_depot_posterieur_a_la_reponse_ne_liste_rien(db_test):
    conn = _repondre_pas_encore_deposee(db_test)
    dd.ajouter(conn, SOC, '2072', *P2025, '2026-06-15')
    assert dd.changements_avant_depot(conn, SOC) == []
    conn.close()

def test_c6_un_depot_du_meme_jour_que_la_reponse_est_liste(db_test):
    """Documentation retirée de la version publique."""
    conn = _repondre_pas_encore_deposee(db_test)
    dd.ajouter(conn, SOC, '2072', *P2025, '2026-06-10')
    assert [d['date_depot'] for d in dd.changements_avant_depot(conn, SOC)] == ['2026-06-10']
    conn.close()

def test_s15_les_autres_reponses_et_les_autres_periodes_ne_sont_jamais_listees(db_test):
    conn = _repondre_pas_encore_deposee(db_test, reponse='ne_sait_pas')
    dd.ajouter(conn, SOC, '2072', *P2025, '2026-05-20')
    assert dd.changements_avant_depot(conn, SOC) == []
    conn.close()

def test_s15_un_depot_d_une_autre_periode_ou_archive_ne_liste_rien(db_test):
    conn = _repondre_pas_encore_deposee(db_test)
    dd.ajouter(conn, SOC, '2072', '2024-01-01', '2024-12-31', '2025-05-20')
    id_depot = dd.ajouter(conn, SOC, '2072', *P2025, '2026-05-20')
    dd.archiver(conn, id_depot)
    assert dd.changements_avant_depot(conn, SOC) == []
    conn.close()

def test_la_reponse_est_une_ligne_de_journal_structuree(db_test):
    conn = _repondre_pas_encore_deposee(db_test)
    conn.close()
    (ligne,) = journal(db_test, 'declaration_reponse')
    assert ligne[2] == f"{SOC}|2072|2025-01-01|2025-12-31" and ligne[6] == SOC
    assert json.loads(ligne[5]) == {'nature': '2072', 'periode_debut': '2025-01-01', 'periode_fin': '2025-12-31',
                                    'delta_centimes': -60000, 'sens': 'contribuable', 'etat': 'presumee',
                                    'reponse': 'pas_deposee', 'suite': 'libre'}
