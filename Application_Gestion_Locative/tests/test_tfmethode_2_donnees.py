# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3
from pathlib import Path

import pytest

from db import methode_taxe_fonciere as mtf
from db import schema
from db.avis_taxe_fonciere import AvisInvalide, migrer_cpt3_avis_taxe_fonciere
from services import taxe_fonciere as tf

RACINE = Path(__file__).resolve().parent.parent
AUJOURDHUI = '2026-12-07'

def _base_avant_le_lot():
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.executescript(schema.SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (id TEXT PRIMARY KEY, "
              "applique_le TEXT NOT NULL DEFAULT (datetime('now', 'localtime')))")
    for mig_id, _f, _t in schema.MIGRATIONS_VERSIONNEES:
        if mig_id != mtf.ID_MIGRATION:
            c.execute("INSERT INTO schema_migrations (id) VALUES (?)", (mig_id,))

    migrer_cpt3_avis_taxe_fonciere(c)
    c.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('S1', 'SCI Test')")
    c.commit()
    return c

def _etat(c):
    return ([tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")],
            {t: [tuple(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY rowid')]
             for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                                   "ORDER BY name").fetchall()})

def _exercice(c, ident, debut, fin, statut='ouvert', societe='S1', archive=0):
    c.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, statut, archive) "
              "VALUES (?, ?, ?, ?, ?, ?)", (ident, societe, debut, fin, statut, archive))

@pytest.fixture
def base(db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON')
    for ident, nom, archive in (('S1', 'SCI Test', 0), ('S2', 'SCI Autre', 0), ('S3', 'SCI Archivee', 1)):
        c.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, ?)", (ident, nom, archive))
    _exercice(c, 'EX1', '2025-07-01', '2026-06-30')
    _exercice(c, 'EX2', '2026-07-01', '2027-06-30')
    _exercice(c, 'EXA', '2024-07-01', '2025-06-30', archive=1)
    _exercice(c, 'EXS2', '2026-07-01', '2027-06-30', societe='S2')
    c.commit()
    yield c
    c.close()

def _compte(c):
    return (c.execute("SELECT COUNT(*) FROM methode_taxe_fonciere").fetchone()[0],
            c.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0])

def test_la_migration_cree_une_table_sans_ecrire_une_ligne_ni_toucher_aux_autres():
    c = _base_avant_le_lot()
    _exercice(c, 'EX1', '2025-07-01', '2026-06-30')
    c.execute("INSERT INTO avis_taxe_fonciere (id_societe, id_bien, annee, montant_total_centimes, date_avis) "
              "VALUES ('S1', '', 2024, 1200000, '2024-08-01')")
    c.execute("INSERT INTO parametres (cle, valeur) VALUES ('traitement_is_taxe_fonciere:S1', 'mise_en_recouvrement')")
    c.commit()
    avant = _etat(c)
    changements = c.total_changes
    schema._appliquer_migrations_versionnees(c)
    c.commit()
    apres = _etat(c)
    assert {t: l for t, l in apres[1].items() if t in avant[1] and t != 'schema_migrations'} \
        == {t: l for t, l in avant[1].items() if t != 'schema_migrations'}
    assert [o for o in apres[0] if o[1] in {n for _, n, _ in avant[0]}] == avant[0]
    assert len(avant[1]['avis_taxe_fonciere']) == 1 and len(avant[1]['parametres']) >= 1
    assert set(apres[1]) - set(avant[1]) == {'methode_taxe_fonciere'} and apres[1]['methode_taxe_fonciere'] == []
    nouveaux = {n for _, n, _ in apres[0]} - {n for _, n, _ in avant[0]}
    assert nouveaux == {'methode_taxe_fonciere', 'idx_methode_taxe_fonciere_exercice'} | {d[0] for d in mtf.DECLENCHEURS}
    assert len(mtf.DECLENCHEURS) == 5
    assert c.total_changes - changements == 1
    stable = [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")]
    mtf.migrer_tfmethode_methode_exercice(c)
    assert [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name")] == stable

def test_l_entree_du_registre_suit_celle_de_l_adresse_du_preneur():
    """Documentation retirée de la version publique."""
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(mtf.ID_MIGRATION) == 1
    rang = ids.index(mtf.ID_MIGRATION)
    assert ids[rang - 1] == schema.ID_MIGRATION_TVALOY_L7T1C_ADRESSE_PRENEUR
    assert schema.MIGRATIONS_VERSIONNEES[rang][1:] == (mtf.migrer_tfmethode_methode_exercice, False)

def test_une_ligne_ne_se_modifie_ni_ne_se_supprime(base):
    ligne = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere')
    with pytest.raises(sqlite3.IntegrityError) as e1:
        base.execute("UPDATE methode_taxe_fonciere SET methode = 'six_six' WHERE id = ?", (ligne['id'],))
    assert str(e1.value) == 'Une methode enregistree ne se modifie pas : enregistrez-en une nouvelle, la derniere fait foi.'
    with pytest.raises(sqlite3.IntegrityError) as e2:
        base.execute("DELETE FROM methode_taxe_fonciere WHERE id = ?", (ligne['id'],))
    assert str(e2.value) == 'Une methode enregistree ne se supprime pas : enregistrez-en une nouvelle, la derniere fait foi.'

def test_une_seconde_ligne_racine_pour_le_meme_exercice_est_refusee(base):
    mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere')
    with pytest.raises(sqlite3.IntegrityError) as e:
        base.execute("INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode) VALUES ('S1', 'EX1', 'six_six')")
    assert 'deja enregistree' in str(e.value)

def test_un_remplacement_doit_viser_la_derniere_ligne(base):
    premiere = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere')
    mtf.ecrire_methode(base, 'S1', 'EX1', 'six_six')
    with pytest.raises(sqlite3.IntegrityError) as e:
        base.execute("INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode, remplace_id) "
                     "VALUES ('S1', 'EX1', 'annee_entiere', ?)", (premiere['id'],))
    assert str(e.value) == 'Une nouvelle methode vise la derniere de cet exercice.'

def test_l_id_deja_pris_est_refuse(base):
    ligne = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere')
    with pytest.raises(sqlite3.IntegrityError) as e:
        base.execute("INSERT INTO methode_taxe_fonciere (id, id_societe, id_exercice, methode) VALUES (?, 'S1', 'EX2', 'six_six')",
                     (ligne['id'],))
    assert 'ecrasement' in str(e.value)

def test_la_base_refuse_une_methode_inconnue_et_le_report_a_nouveau_en_six_six(base):
    with pytest.raises(sqlite3.IntegrityError):
        base.execute("INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode) VALUES ('S1', 'EX1', 'autre')")
    with pytest.raises(sqlite3.IntegrityError):
        base.execute("INSERT INTO methode_taxe_fonciere (id_societe, id_exercice, methode, imputation_rattrapage) "
                     "VALUES ('S1', 'EX1', 'six_six', 'report_a_nouveau')")
    assert _compte(base)[0] == 0

def test_les_valeurs_des_check_egalent_les_constantes(base):
    sql = base.execute("SELECT sql FROM sqlite_master WHERE name = 'methode_taxe_fonciere'").fetchone()[0]
    for m in tf.METHODES:
        assert f"'{m}'" in sql
    for i in tf.IMPUTATIONS:
        assert f"'{i}'" in sql
    assert "IN ('annee_entiere', 'six_six')" in sql and "IN ('resultat', 'report_a_nouveau')" in sql

def test_ecrire_methode_la_vie_d_un_exercice(base):
    a = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere')
    assert a['remplace_id'] is None and _compte(base) == (1, 1)
    b = mtf.ecrire_methode(base, 'S1', 'EX1', 'six_six')
    assert b['remplace_id'] == a['id'] and _compte(base) == (2, 2)
    assert mtf.lire_methodes(base, 'S1')['EX1']['methode'] == 'six_six'
    c = mtf.ecrire_methode(base, 'S1', 'EX1', 'six_six')
    assert c['id'] == b['id'] and _compte(base) == (2, 2)
    d = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere', 'report_a_nouveau')
    assert d['imputation_rattrapage'] == 'report_a_nouveau' and d['remplace_id'] == b['id']
    vivantes = mtf.lire_methodes(base, 'S1')
    assert set(vivantes) == {'EX1'} and vivantes['EX1']['imputation_rattrapage'] == 'report_a_nouveau'
    assert [h['id'] for h in mtf.historique_methodes(base, 'S1')] == [d['id'], b['id'], a['id']]

def test_une_imputation_vide_vaut_aucune(base):
    ligne = mtf.ecrire_methode(base, 'S1', 'EX1', 'annee_entiere', '')
    assert ligne['imputation_rattrapage'] is None

@pytest.mark.parametrize('societe, exercice, methode, imputation, message', [
    ('S1', 'EX1', 'autre', None, "Méthode inconnue : choisissez l'année entière ou 6 mois + 6 mois."),
    ('S1', 'EX1', 'annee_entiere', 'bizarre',
     "Choix du rattrapage inconnu : choisissez le résultat de l'exercice ou le report à nouveau."),
    ('S1', 'EX1', 'six_six', 'report_a_nouveau',
     "Le report à nouveau ne vaut que pour un passage à l'année entière : rien n'a été enregistré."),
    ('S1', 'EXS2', 'annee_entiere', None, 'Exercice introuvable : choisissez un exercice de la liste.'),
    ('S1', 'EXA', 'annee_entiere', None, 'Exercice introuvable : choisissez un exercice de la liste.'),
    ('S1', 'NEANT', 'annee_entiere', None, 'Exercice introuvable : choisissez un exercice de la liste.'),
    ('S9', 'EX1', 'annee_entiere', None, 'Société introuvable : choisissez une société de la liste.'),
])
def test_les_refus_disent_le_message_exact_et_n_ecrivent_rien(base, societe, exercice, methode, imputation, message):
    avant = _compte(base)
    with pytest.raises(AvisInvalide) as e:
        mtf.ecrire_methode(base, societe, exercice, methode, imputation)
    assert str(e.value) == message
    assert _compte(base) == avant

def test_une_societe_archivee_est_refusee(base):
    _exercice(base, 'EXS3', '2026-07-01', '2027-06-30', societe='S3')
    avant = _compte(base)
    with pytest.raises(AvisInvalide) as e:
        mtf.ecrire_methode(base, 'S3', 'EXS3', 'annee_entiere')
    assert 'archivée' in str(e.value)
    assert _compte(base) == avant

def test_la_methode_d_une_societe_n_est_pas_lue_pour_une_autre(base):
    mtf.ecrire_methode(base, 'S1', 'EX1', 'six_six')
    mtf.ecrire_methode(base, 'S2', 'EXS2', 'annee_entiere')
    assert set(mtf.lire_methodes(base, 'S1')) == {'EX1'} and set(mtf.lire_methodes(base, 'S2')) == {'EXS2'}

def test_ecrivain_unique():
    fichiers = [p for p in RACINE.rglob('*.py') if 'tests' not in p.relative_to(RACINE).parts
                and 'INSERT INTO methode_taxe_fonciere' in p.read_text(encoding='utf-8', errors='replace')]
    assert [p.name for p in fichiers] == ['methode_taxe_fonciere.py']

@pytest.mark.parametrize('statut, fin, vivante, attendu', [
    ('clos', '2025-06-30', None, ('a_indiquer', False)),
    ('ouvert', '2026-06-30', None, ('a_indiquer', False)),
    ('ouvert', '2027-06-30', None, ('annee_entiere', True)),
    ('a_verifier', '2027-06-30', None, ('annee_entiere', True)),
    ('clos', '2027-06-30', None, ('a_indiquer', False)),
    ('ouvert', '2026-12-07', None, ('annee_entiere', True)),
    ('ouvert', '2026-12-06', None, ('a_indiquer', False)),
    ('ouvert', '2027-06-30', {'methode': 'six_six'}, ('six_six', False)),
    ('clos', '2025-06-30', {'methode': 'annee_entiere'}, ('annee_entiere', False)),
])
def test_methode_par_defaut(statut, fin, vivante, attendu):
    assert mtf.methode_de_l_exercice({'statut': statut, 'date_fin': fin}, vivante, AUJOURDHUI) == attendu

@pytest.mark.parametrize('aujourdhui', [None, '', 'pas une date'])
def test_la_date_du_jour_est_obligatoire(aujourdhui):
    with pytest.raises(ValueError):
        mtf.methode_de_l_exercice({'statut': 'ouvert', 'date_fin': '2027-06-30'}, None, aujourdhui)

def test_imputation_par_defaut():
    assert mtf.imputation_de_l_exercice(None) == ('resultat', True)
    assert mtf.imputation_de_l_exercice({'imputation_rattrapage': None}) == ('resultat', True)
    assert mtf.imputation_de_l_exercice({'imputation_rattrapage': 'report_a_nouveau'}) == ('report_a_nouveau', False)
