"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db import migration_series_indices as mig
from db import schema
from db.migration_series_indices import ID_MIGRATION, migrer_series_indices
from tests.test_lot_b6_sauvegarde_avant_migration import (   # noqa: F401  (fixtures importees)
    _avant_migration, _ids_traces, _sql, base, dest,
)

SOURCE_IRL = 'https://www.insee.fr/fr/statistiques/9081853'
SOURCE_SERIE_ILC = 'https://www.insee.fr/fr/statistiques/serie/001532540'

IRL_T3_2026 = {'continental': '148.06', 'corse': '143.80', 'article73': '145.21'}

ILC_INSEE = {
    ('T2', 2018): ('112.59', '2018-09-19', '244', '3614278'),
    ('T2', 2020): ('115.42', '2020-09-25', '245', '4766249'),
    ('T3', 2020): ('115.70', '2020-12-18', '326', '4993855'),
    ('T2', 2021): ('118.41', '2021-09-24', '247', '5425497'),
    ('T3', 2021): ('119.70', '2021-12-22', '339', '6013234'),
    ('T2', 2022): ('123.65', '2022-09-23', '249', '6530896'),
    ('T3', 2022): ('126.13', '2022-12-16', '332', '6675086'),
    ('T2', 2023): ('131.81', '2023-09-26', '242', '7672228'),
    ('T3', 2023): ('133.66', '2023-12-20', '321', '7738676'),
    ('T2', 2024): ('136.72', '2024-09-24', '238', '8256809'),
    ('T3', 2024): ('137.71', '2024-12-17', '311', '8305223'),
    ('T2', 2025): ('136.81', '2025-09-23', '239', '8642162'),
    ('T3', 2025): ('137.09', '2025-12-16', '311', '8681593'),
}

def base_ancienne():
    """Documentation retirée de la version publique."""
    from db.indexation_commerciale import migrer_series_ilc_verifiees
    from db.revision_irl import migrer_revision_irl, migrer_series_irl_2025t3_2026t2
    c = sqlite3.connect(':memory:')
    c.executescript(schema.SCHEMA)
    migrer_revision_irl(c)
    migrer_series_irl_2025t3_2026t2(c)
    migrer_series_ilc_verifiees(c)
    c.execute("UPDATE series_ilc_verifiees SET numero_ir=NULL WHERE indice='ILC' AND trimestre='T2' AND annee=2026")
    c.commit()
    return c

def tout(c):
    return (c.execute("SELECT * FROM series_irl_verifiees ORDER BY territoire, annee, trimestre").fetchall(),
            c.execute("SELECT * FROM series_ilc_verifiees ORDER BY indice, annee, trimestre").fetchall())

def temoins(c):
    return c.execute("SELECT type_action, entite_id, detail_avant, detail_apres FROM journal_audit "
                     "WHERE type_action LIKE 'conflit_indice_%' ORDER BY id_action").fetchall()

def test_temoin_l_ancienne_base_n_a_ni_le_t3_2026_ni_les_13_ilc_ni_le_numero_ir():
    c = base_ancienne()
    assert c.execute("SELECT COUNT(*) FROM series_irl_verifiees WHERE trimestre='T3' AND annee=2026").fetchone()[0] == 0
    for (trimestre, annee) in ILC_INSEE:
        assert c.execute("SELECT COUNT(*) FROM series_ilc_verifiees WHERE trimestre=? AND annee=?",
                         (trimestre, annee)).fetchone()[0] == 0, (trimestre, annee)
    assert c.execute("SELECT numero_ir FROM series_ilc_verifiees WHERE trimestre='T2' AND annee=2026").fetchone() == (None,)

def test_migration_depuis_l_ancienne_base_ajoute_le_t3_2026_les_13_ilc_et_le_numero_ir():
    c = base_ancienne()
    nb_irl, nb_ilc = (c.execute("SELECT COUNT(*) FROM series_irl_verifiees").fetchone()[0],
                      c.execute("SELECT COUNT(*) FROM series_ilc_verifiees").fetchone()[0])
    migrer_series_indices(c)
    lignes = c.execute("SELECT territoire, valeur, publie_le, source, verifie FROM series_irl_verifiees "
                       "WHERE trimestre='T3' AND annee=2026 ORDER BY territoire").fetchall()
    assert lignes == [('article73', '145.21', '2026-10-15', SOURCE_IRL, 1),
                      ('continental', '148.06', '2026-10-15', SOURCE_IRL, 1),
                      ('corse', '143.80', '2026-10-15', SOURCE_IRL, 1)]
    assert c.execute("SELECT COUNT(*) FROM series_irl_verifiees").fetchone()[0] == nb_irl + 3
    for (trimestre, annee), (valeur, *_reste) in ILC_INSEE.items():
        assert c.execute("SELECT valeur, source, verifie FROM series_ilc_verifiees WHERE indice='ILC' "
                         "AND trimestre=? AND annee=?", (trimestre, annee)).fetchall() == [
            (valeur, SOURCE_SERIE_ILC, 1)], (trimestre, annee)
    assert c.execute("SELECT COUNT(*) FROM series_ilc_verifiees").fetchone()[0] == nb_ilc + len(ILC_INSEE)
    assert c.execute("SELECT numero_ir FROM series_ilc_verifiees WHERE trimestre='T2' AND annee=2026").fetchone() == ('227',)
    assert temoins(c) == []

def test_aucune_ligne_ancienne_n_est_reecrite_par_la_migration():
    c = base_ancienne()
    avant_irl, avant_ilc = tout(c)
    migrer_series_indices(c)
    apres_irl, apres_ilc = tout(c)
    assert [l for l in apres_irl if l in avant_irl] == avant_irl
    assert [l for l in apres_ilc if l not in avant_ilc] and len(apres_ilc) == len(avant_ilc) + len(ILC_INSEE)
    modifiees = [l for l in avant_ilc if l not in apres_ilc]
    assert [(l[1], l[2]) for l in modifiees] == [('T2', 2026)]

def test_base_neuve_porte_le_tableau_de_controle_irl_et_ilc(db_test):
    for territoire, valeur in IRL_T3_2026.items():
        assert _sql(db_test, "SELECT valeur, publie_le, source, verifie FROM series_irl_verifiees "
                             "WHERE territoire=? AND trimestre='T3' AND annee=2026", (territoire,)) == [
            (valeur, '2026-10-15', SOURCE_IRL, 1)], territoire
    for (trimestre, annee), (valeur, *_reste) in ILC_INSEE.items():
        assert _sql(db_test, "SELECT valeur, source, verifie FROM series_ilc_verifiees WHERE indice='ILC' "
                             "AND trimestre=? AND annee=?", (trimestre, annee)) == [
            (valeur, SOURCE_SERIE_ILC, 1)], (trimestre, annee)
    assert _sql(db_test, "SELECT numero_ir, publie_le, valeur FROM series_ilc_verifiees "
                         "WHERE indice='ILC' AND trimestre='T2' AND annee=2026") == [('227', '2026-09-23', '137.16')]

def test_deuxieme_passage_n_ecrit_rien():
    c = base_ancienne()
    migrer_series_indices(c)
    etat = tout(c)
    journal = c.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    changements = c.total_changes
    migrer_series_indices(c)
    assert c.total_changes == changements
    assert tout(c) == etat and c.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0] == journal

def test_valeur_identique_ecrite_autrement_n_est_pas_un_conflit():
    """Documentation retirée de la version publique."""
    c = base_ancienne()
    c.execute("INSERT INTO series_irl_verifiees VALUES ('continental','T3',2026,'148.060','2026-10-15',"
              "'https://www.insee.fr/saisie',1)")
    c.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, "
              "verifie) VALUES ('ILC','T2',2024,'136.720','2024-09-24',NULL,'https://www.insee.fr/saisie',1)")
    migrer_series_indices(c)
    assert temoins(c) == []
    assert c.execute("SELECT valeur FROM series_irl_verifiees WHERE territoire='continental' AND trimestre='T3' "
                     "AND annee=2026").fetchall() == [('148.060',)]

def _collision():
    c = base_ancienne()
    c.execute("INSERT INTO series_irl_verifiees VALUES ('continental','T3',2026,'999.99','2026-10-20',"
              "'https://www.insee.fr/saisie-irl',1)")
    c.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, "
              "verifie) VALUES ('ILC','T2',2024,'888.88','2024-09-30',NULL,'https://www.insee.fr/saisie-ilc',1)")
    c.commit()
    return c

def test_une_saisie_manuelle_differente_est_gardee_et_tracee():
    c = _collision()
    migrer_series_indices(c)
    assert c.execute("SELECT valeur, publie_le, source FROM series_irl_verifiees WHERE territoire='continental' "
                     "AND trimestre='T3' AND annee=2026").fetchall() == [
        ('999.99', '2026-10-20', 'https://www.insee.fr/saisie-irl')]
    assert c.execute("SELECT valeur, publie_le, source FROM series_ilc_verifiees WHERE indice='ILC' AND "
                     "trimestre='T2' AND annee=2024").fetchall() == [
        ('888.88', '2024-09-30', 'https://www.insee.fr/saisie-ilc')]
    assert temoins(c) == [
        ('conflit_indice_irl', 'IRL-T3-2026-continental', 'valeur gardee 999.99',
         'valeur officielle INSEE 148.06 non ecrite'),
        ('conflit_indice_ilc', 'ILC-T2-2024', 'valeur gardee 888.88', 'valeur officielle INSEE 136.72 non ecrite')]

    assert c.execute("SELECT valeur FROM series_irl_verifiees WHERE territoire='corse' AND trimestre='T3' "
                     "AND annee=2026").fetchall() == [('143.80',)]
    assert c.execute("SELECT valeur FROM series_ilc_verifiees WHERE indice='ILC' AND trimestre='T3' "
                     "AND annee=2024").fetchall() == [('137.71',)]

def test_le_temoin_n_est_ecrit_qu_une_fois():
    c = _collision()
    for _ in range(3):
        migrer_series_indices(c)
    assert len(temoins(c)) == 2

def test_une_saisie_manuelle_qui_differe_d_un_seul_centime_est_gardee_et_tracee_une_fois():
    """Documentation retirée de la version publique."""
    c = base_ancienne()
    c.execute("INSERT INTO series_irl_verifiees VALUES ('corse','T3',2026,'143.81','2026-10-20','https://www.insee.fr/saisie',1)")
    c.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, verifie) "
              "VALUES ('ILC','T2',2024,'136.73','2024-09-30',NULL,'https://www.insee.fr/saisie',1)")
    for _ in range(2):
        migrer_series_indices(c)
    assert c.execute("SELECT valeur FROM series_irl_verifiees WHERE territoire='corse' AND trimestre='T3' "
                     "AND annee=2026").fetchall() == [('143.81',)]
    assert c.execute("SELECT valeur FROM series_ilc_verifiees WHERE indice='ILC' AND trimestre='T2' "
                     "AND annee=2024").fetchall() == [('136.73',)]
    assert temoins(c) == [
        ('conflit_indice_irl', 'IRL-T3-2026-corse', 'valeur gardee 143.81', 'valeur officielle INSEE 143.80 non ecrite'),
        ('conflit_indice_ilc', 'ILC-T2-2024', 'valeur gardee 136.73', 'valeur officielle INSEE 136.72 non ecrite')]

def test_un_temoin_deja_ecrit_pour_une_autre_valeur_n_empeche_pas_le_suivant():
    """Documentation retirée de la version publique."""
    c = _collision()
    migrer_series_indices(c)
    c.execute("UPDATE series_ilc_verifiees SET valeur='777.77' WHERE trimestre='T2' AND annee=2024")
    migrer_series_indices(c)
    ilc = [t for t in temoins(c) if t[0] == 'conflit_indice_ilc']
    assert [t[2] for t in ilc] == ['valeur gardee 888.88', 'valeur gardee 777.77']

@pytest.mark.parametrize('modification', [
    "UPDATE series_ilc_verifiees SET publie_le='2026-09-24' WHERE trimestre='T2' AND annee=2026",
    "UPDATE series_ilc_verifiees SET valeur='137.17' WHERE trimestre='T2' AND annee=2026",
    "UPDATE series_ilc_verifiees SET numero_ir='999' WHERE trimestre='T2' AND annee=2026",
    "UPDATE series_ilc_verifiees SET publie_le=NULL WHERE trimestre='T2' AND annee=2026",
], ids=['date_saisie', 'valeur_saisie', 'numero_deja_saisi', 'date_absente'])
def test_le_numero_d_ir_ne_complete_que_la_ligne_exacte_du_semis(modification):
    c = base_ancienne()
    c.execute(modification)
    avant = c.execute("SELECT valeur, publie_le, numero_ir FROM series_ilc_verifiees WHERE trimestre='T2' "
                      "AND annee=2026").fetchall()
    migrer_series_indices(c)
    apres = c.execute("SELECT valeur, publie_le, numero_ir FROM series_ilc_verifiees WHERE trimestre='T2' "
                      "AND annee=2026").fetchall()
    assert apres == avant

def test_le_numero_d_ir_ne_touche_pas_les_autres_trimestres_a_numero_vide():
    c = base_ancienne()
    avant = c.execute("SELECT trimestre, annee, numero_ir FROM series_ilc_verifiees WHERE indice='ILC' AND "
                      "NOT (trimestre='T2' AND annee=2026) ORDER BY annee, trimestre").fetchall()
    migrer_series_indices(c)
    apres = c.execute("SELECT trimestre, annee, numero_ir FROM series_ilc_verifiees WHERE indice='ILC' AND "
                      "(trimestre, annee) IN (%s) ORDER BY annee, trimestre" % ','.join(
                          "('%s',%d)" % (t, a) for t, a, _n in avant)).fetchall()
    assert apres == avant

def test_migration_en_fin_de_registre_non_tolerante_une_seule_fois():
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_MIGRATION) == 1
    assert ids.index(ID_MIGRATION) > ids.index('20261101_ca3b1a_tva_loyers')
    (entree,) = [m for m in schema.MIGRATIONS_VERSIONNEES if m[0] == ID_MIGRATION]
    assert entree[1] is migrer_series_indices and entree[2] is False
    assert ID_MIGRATION not in ('20261012_series_irl_2025T3_2026T2', '20261025_series_ilc_verifiees')

def test_constantes_alignees_sur_les_modules_d_origine():
    from db import indexation_commerciale as ic
    from db import revision_irl
    assert mig.TERRITOIRES_IRL == tuple(revision_irl.TERRITOIRES)
    assert mig.SOURCE_SERIE_ILC == ic.SOURCE_SERIE_ILC

    graine = {(t, a): (v, p, n) for t, a, v, p, n in ic.GRAINE_ILC}
    assert graine[('T2', 2026)] == ('137.16', '2026-09-23', '227')
    assert mig.ILC_NUMERO_IR == ('T2', 2026, '137.16', '2026-09-23', '227')

    assert not {(t, a) for t, a, *_ in ic.GRAINE_ILC} & {(t, a) for t, a, _v in mig.ILC_COMPLEMENT}

def test_les_constantes_de_la_migration_sont_le_tableau_de_controle():
    assert {(t, a): v for t, a, v in mig.ILC_COMPLEMENT} == {k: v[0] for k, v in ILC_INSEE.items()}
    assert len(mig.ILC_COMPLEMENT) == len(ILC_INSEE)
    ((annee, trimestre, publication, *valeurs, source),) = mig.IRL_COMPLEMENT
    assert (annee, trimestre, publication, source) == (2026, 'T3', '2026-10-15', SOURCE_IRL)
    assert dict(zip(mig.TERRITOIRES_IRL, valeurs)) == IRL_T3_2026
    assert all(isinstance(v, str) for v in valeurs)

def test_base_en_attente_sauvegarde_forcee_puis_indices_semes(base, dest):
    import database
    _sql(base, "DELETE FROM schema_migrations WHERE id=?", (ID_MIGRATION,))
    _sql(base, "DELETE FROM series_irl_verifiees WHERE trimestre='T3' AND annee=2026")
    for (trimestre, annee) in ILC_INSEE:
        _sql(base, "DELETE FROM series_ilc_verifiees WHERE indice='ILC' AND trimestre=? AND annee=?", (trimestre, annee))
    _sql(base, "UPDATE series_ilc_verifiees SET numero_ir=NULL WHERE trimestre='T2' AND annee=2026")
    nb_irl = _sql(base, "SELECT COUNT(*) FROM series_irl_verifiees")[0][0]

    database.init_db()

    (nom,) = _avant_migration(dest)
    import os
    copie = os.path.join(dest, nom)
    assert _sql(copie, "SELECT COUNT(*) FROM series_irl_verifiees")[0][0] == nb_irl
    assert ID_MIGRATION not in _ids_traces(copie)
    assert ID_MIGRATION in _ids_traces(base)
    assert _sql(base, "SELECT COUNT(*) FROM series_irl_verifiees")[0][0] == nb_irl + 3
    assert _sql(base, "SELECT numero_ir FROM series_ilc_verifiees WHERE indice='ILC' AND trimestre='T2' "
                      "AND annee=2026") == [('227',)]
    database.init_db()
    assert len(_avant_migration(dest)) == 1
