"""Documentation retirée de la version publique."""
import html
import json
import re
import sqlite3
from pathlib import Path

import pytest

from db import migration_nature_fiscale as mig
from db import schema
from db.migration_nature_fiscale import (
    COLONNE, DEFINITION_NATURE, ID_MIGRATION, MSG_SQL, NOMS_DECLENCHEURS, migrer_nature_fiscale,
)
from tests.test_oracles_officiels_foncier import SOC, _bien, _depense, _societe, _sql
from tests.test_ventilation_rechargee_et_relisible import (   # noqa: F401  (semis de la route de regularisation)
    ANNEE as ANNEE_REG, ID_LOCATAIRE, ID_REG, _lignes as _lignes_simples, _seed_base,
)

def schema_ancien_gabarit():
    """Documentation retirée de la version publique."""
    lignes = [l for l in schema.SCHEMA.splitlines()
              if not re.match(r'\s+nature_fiscale\s', l) and 'OR-C1 : nature fiscale' not in l
              and '20261102_orc1_nature_fiscale' not in l]
    return re.sub(r',(\s*\n\);)', r'\1', '\n'.join(lignes))

def base_ancienne(avec_lignes=True):
    c = sqlite3.connect(':memory:')
    c.executescript(schema_ancien_gabarit())
    if avec_lignes:
        c.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire) VALUES ('R1', 2024, 'L1')")
        for ordre, (poste, rec, qp) in enumerate((('Honoraires', 0, 800), ('Ordures', 1, 180), ('Travaux', 0, 200),
                                                  ('Sans drapeau', None, 5))):
            c.execute("INSERT INTO regularisation_lignes (id_reg, ordre, poste, recuperable, montant_total_syndic, "
                      "quote_part_locataire) VALUES ('R1', ?, ?, ?, ?, ?)", (ordre, poste, rec, qp, qp))
        c.commit()
    return c

def colonnes(c):
    return [r[1] for r in c.execute('PRAGMA table_info(regularisation_lignes)')]

def anciennes_lignes(c):
    noms = [n for n in colonnes(c) if n != COLONNE]
    return noms, c.execute(f'SELECT {", ".join(noms)} FROM regularisation_lignes ORDER BY id_ligne').fetchall()

@pytest.fixture
def migree():
    c = base_ancienne()
    migrer_nature_fiscale(c)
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

def test_temoin_l_ancien_gabarit_n_a_ni_la_colonne_ni_les_declencheurs():
    c = base_ancienne()
    assert COLONNE not in colonnes(c)
    assert not {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} & set(NOMS_DECLENCHEURS)

def test_migration_ajoute_la_colonne_sans_ecrire_une_ligne_et_tout_reste_deductible():
    c = base_ancienne()
    noms_avant, avant = anciennes_lignes(c)
    changements = c.total_changes
    migrer_nature_fiscale(c)
    assert c.total_changes == changements
    assert COLONNE in colonnes(c) and colonnes(c)[-1] == COLONNE
    assert anciennes_lignes(c) == (noms_avant, avant)
    assert c.execute("SELECT COUNT(*), COUNT(nature_fiscale), SUM(nature_fiscale='deductible') "
                     "FROM regularisation_lignes").fetchone() == (4, 4, 4)
    assert {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} >= set(NOMS_DECLENCHEURS)

def test_deux_lancements_le_second_ne_change_rien():
    c = base_ancienne()
    migrer_nature_fiscale(c)
    apres_1 = c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall()
    toutes_1 = c.execute("SELECT * FROM regularisation_lignes ORDER BY id_ligne").fetchall()
    changements = c.total_changes
    migrer_nature_fiscale(c)
    assert c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall() == apres_1
    assert c.execute("SELECT * FROM regularisation_lignes ORDER BY id_ligne").fetchall() == toutes_1
    assert c.total_changes == changements

def test_gabarit_egal_migration_definition_de_la_colonne():
    """Documentation retirée de la version publique."""
    neuve = sqlite3.connect(':memory:')
    neuve.executescript(schema.SCHEMA)
    migree_ = base_ancienne(avec_lignes=False)
    migrer_nature_fiscale(migree_)

    def definition(c):
        (info,) = [r for r in c.execute('PRAGMA table_info(regularisation_lignes)') if r[1] == COLONNE]
        sql = c.execute("SELECT sql FROM sqlite_master WHERE name='regularisation_lignes'").fetchone()[0]
        return info[2:5], ' '.join(sql.split())

    (info_n, sql_n), (info_m, sql_m) = definition(neuve), definition(migree_)
    assert info_n == info_m == ('TEXT', 1, "'deductible'")
    check = ' '.join(mig.CHECK_NATURE.split())
    assert check in sql_n and check in sql_m
    assert ' '.join(DEFINITION_NATURE.split()) in sql_m

    assert colonnes(neuve)[-1] == colonnes(migree_)[-1] == COLONNE

@pytest.mark.parametrize('nature', [None, '', 'Deductible', 'non deductible', 'autre', 1])
def test_check_refuse_toute_valeur_hors_liste_et_le_null(migree, nature):
    erreur = refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                            "VALUES ('R1', 'X', 0, ?)", (nature,))
    assert erreur is not None, nature

def test_les_deux_natures_sont_acceptees_sur_une_ligne_non_recuperable(migree):
    for nature in ('deductible', 'non_deductible'):
        assert refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                              "VALUES ('R1', 'X', 0, ?)", (nature,)) is None, nature

@pytest.mark.parametrize('recuperable', [1, None], ids=['recuperable', 'recuperable_NULL'])
def test_declencheur_insert_refuse_non_deductible_sur_une_ligne_recuperable(migree, recuperable):
    """Documentation retirée de la version publique."""
    avant = migree.execute("SELECT COUNT(*) FROM regularisation_lignes").fetchone()[0]
    erreur = refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                            "VALUES ('R1', 'X', ?, 'non_deductible')", (recuperable,))
    assert erreur is not None and MSG_SQL in erreur
    assert migree.execute("SELECT COUNT(*) FROM regularisation_lignes").fetchone()[0] == avant

@pytest.mark.parametrize('recuperable', [0, 1, None], ids=['non_recuperable', 'recuperable', 'recuperable_NULL'])
def test_le_complement_une_ligne_deductible_passe_quel_que_soit_le_drapeau(migree, recuperable):
    """Documentation retirée de la version publique."""
    assert refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                          "VALUES ('R1', 'X', ?, 'deductible')", (recuperable,)) is None

def test_declencheur_update_nature_vers_non_deductible_sur_ligne_recuperable(migree):
    erreur = refuse(migree, "UPDATE regularisation_lignes SET nature_fiscale='non_deductible' WHERE poste='Ordures'")
    assert erreur is not None and MSG_SQL in erreur
    assert migree.execute("SELECT nature_fiscale FROM regularisation_lignes WHERE poste='Ordures'").fetchone() == (
        'deductible',)

def test_declencheur_update_ligne_non_deductible_rendue_recuperable(migree):
    migree.execute("UPDATE regularisation_lignes SET nature_fiscale='non_deductible' WHERE poste='Travaux'")
    for valeur in ('1', 'NULL'):
        erreur = refuse(migree, f"UPDATE regularisation_lignes SET recuperable={valeur} WHERE poste='Travaux'")
        assert erreur is not None and MSG_SQL in erreur, valeur
    assert migree.execute("SELECT recuperable, nature_fiscale FROM regularisation_lignes WHERE poste='Travaux'"
                          ).fetchone() == (0, 'non_deductible')

def test_declencheur_update_ne_bloque_pas_les_autres_modifications(migree):
    migree.execute("UPDATE regularisation_lignes SET nature_fiscale='non_deductible' WHERE poste='Travaux'")
    assert refuse(migree, "UPDATE regularisation_lignes SET quote_part_locataire=250, notes='x' WHERE poste='Travaux'") is None
    assert refuse(migree, "UPDATE regularisation_lignes SET nature_fiscale='deductible', recuperable=1 "
                          "WHERE poste='Travaux'") is None

def test_insert_or_replace_ne_contourne_pas_le_declencheur(migree):
    id_ligne = migree.execute("SELECT id_ligne FROM regularisation_lignes WHERE poste='Ordures'").fetchone()[0]
    erreur = refuse(migree, "INSERT OR REPLACE INTO regularisation_lignes (id_ligne, id_reg, poste, recuperable, "
                            "nature_fiscale) VALUES (?, 'R1', 'Ordures', 1, 'non_deductible')", (id_ligne,))
    assert erreur is not None
    assert migree.execute("SELECT recuperable, nature_fiscale FROM regularisation_lignes WHERE id_ligne=?",
                          (id_ligne,)).fetchone() == (1, 'deductible')

def test_declencheur_perime_est_repose_par_la_migration(migree):
    migree.execute("DROP TRIGGER trg_reglignes_nonded_insert")
    migree.execute("CREATE TRIGGER trg_reglignes_nonded_insert BEFORE INSERT ON regularisation_lignes "
                   "WHEN 0 BEGIN SELECT 1; END")
    assert refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                          "VALUES ('R1', 'X', 1, 'non_deductible')") is None
    migree.execute("DELETE FROM regularisation_lignes WHERE poste='X'")
    migrer_nature_fiscale(migree)
    assert refuse(migree, "INSERT INTO regularisation_lignes (id_reg, poste, recuperable, nature_fiscale) "
                          "VALUES ('R1', 'X', 1, 'non_deductible')") is not None

def test_migration_inscrite_en_fin_de_registre_non_tolerante_une_seule_fois():
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_MIGRATION) == 1
    assert ids.index(ID_MIGRATION) > ids.index('20261102_orc1_series_indices') > ids.index('20261101_ca3b1a_tva_loyers')
    (entree,) = [m for m in schema.MIGRATIONS_VERSIONNEES if m[0] == ID_MIGRATION]
    assert entree[1] is migrer_nature_fiscale and entree[2] is False

def test_base_de_l_ancien_code_migree_par_init_db_deux_fois_aucune_ligne_reecrite(db_test):
    """Documentation retirée de la version publique."""
    import database
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire) VALUES ('RX', 2024, 'LX')")
    conn.execute("INSERT INTO regularisation_lignes (id_reg, poste, recuperable) VALUES ('RX', 'Un', 0)")
    conn.execute("DROP TRIGGER trg_reglignes_nonded_insert")
    conn.execute("DROP TRIGGER trg_reglignes_nonded_update")
    conn.execute("ALTER TABLE regularisation_lignes DROP COLUMN nature_fiscale")
    conn.execute("DELETE FROM schema_migrations WHERE id=?", (ID_MIGRATION,))
    conn.commit()
    conn.close()
    database.init_db()
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT poste, recuperable, nature_fiscale FROM regularisation_lignes").fetchall() == [
        ('Un', 0, 'deductible')]
    avant = conn.execute("SELECT * FROM regularisation_lignes").fetchall()
    conn.close()
    database.init_db()
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT * FROM regularisation_lignes").fetchall() == avant
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE id=?", (ID_MIGRATION,)).fetchone()[0] == 1
    conn.close()

def _regul_base(db):
    """Documentation retirée de la version publique."""
    _seed_base(db)

    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut) VALUES (?, ?, ?, 120000, 18000, -102000, 'A régulariser')", (ID_REG, ANNEE_REG, ID_LOCATAIRE))

def _natures(db, id_reg=ID_REG):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT poste, recuperable, nature_fiscale FROM regularisation_lignes WHERE id_reg=? "
                            "ORDER BY ordre, id_ligne", (id_reg,)).fetchall()
    finally:
        conn.close()

def test_ecrivain_sans_la_cle_ecrit_deductible_et_avec_la_cle_ecrit_la_nature(db_test):
    from db.loyers import get_regularisation_lignes, save_regularisation_lignes
    _regul_base(db_test)
    save_regularisation_lignes(ID_REG, [
        {'poste': 'Ancien appelant', 'recuperable': 0, 'quote_part_locataire': 100},
        {'poste': 'Travaux', 'recuperable': 0, 'quote_part_locataire': 200, 'nature_fiscale': 'non_deductible'},
        {'poste': 'Ascenseur', 'recuperable': 1, 'quote_part_locataire': 300, 'nature_fiscale': 'deductible'},
    ])
    assert _natures(db_test) == [('Ancien appelant', 0, 'deductible'), ('Travaux', 0, 'non_deductible'),
                                 ('Ascenseur', 1, 'deductible')]
    assert [l['nature_fiscale'] for l in get_regularisation_lignes(ID_REG)] == [
        'deductible', 'non_deductible', 'deductible']

def test_ecrivain_refuse_non_deductible_sur_recuperable_et_ne_remplace_rien(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import save_regularisation_lignes
    _regul_base(db_test)
    save_regularisation_lignes(ID_REG, [{'poste': 'Avant', 'recuperable': 0, 'quote_part_locataire': 100,
                                         'nature_fiscale': 'non_deductible'}])
    with pytest.raises(sqlite3.IntegrityError):
        save_regularisation_lignes(ID_REG, [{'poste': 'Apres', 'recuperable': 1, 'quote_part_locataire': 100,
                                             'nature_fiscale': 'non_deductible'}])
    assert _natures(db_test) == [('Avant', 0, 'non_deductible')]

LIGNES_POST = [
    ('Travaux agrandissement Zeta', '0', 'non_deductible', '4000.00', '200.00'),
    ('Ascenseur Zeta', '1', 'deductible', '2000.00', '180.00'),
    ('Honoraires syndic Zeta', '0', 'deductible', '9000.00', '800.00'),
]

def _donnees(lignes=LIGNES_POST, avec_natures=True, natures=None):
    d = {
        "annee": str(ANNEE_REG), "id_locataire": ID_LOCATAIRE, "charges_appelees": "1200.00",
        "charges_reelles": "0", "statut": "A régulariser", "date_reg": f"{ANNEE_REG}-06-30",
        "ventilation_geree": "1", "confirmer_ecrasement": "1",

        "maj_total": "1",
        "ligne_poste": ["_libre"] * len(lignes), "ligne_libelle": [l[0] for l in lignes],
        "ligne_parent": [""] * len(lignes), "ligne_recuperable": [l[1] for l in lignes],
        "ligne_montant_total_syndic": [l[3] for l in lignes], "ligne_quote_part": [l[4] for l in lignes],
        "ligne_notes": [""] * len(lignes),
    }
    if avec_natures:
        d["ligne_nature_fiscale"] = natures if natures is not None else [l[2] for l in lignes]
    return d

def _etat_json(corps):
    """Documentation retirée de la version publique."""
    m = re.search(r'name="vc02_ventilation_serveur"[^>]*value=\'([^\']*)\'', corps)
    assert m, "le champ vc02_ventilation_serveur est absent du HTML rendu"
    return json.loads(html.unescape(m.group(1)))

def _alertes_danger(corps):
    """Documentation retirée de la version publique."""
    blocs = re.findall(r'class="alert alert-danger[^"]*"[^>]*>(.*?)</div>', corps, flags=re.S)
    return [' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', b)).split()) for b in blocs]

def test_route_enregistre_la_nature_de_chaque_ligne_alignee_par_position(app_test, db_test):
    _regul_base(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees())
    assert r.status_code == 302, r.get_data(as_text=True)[:400]
    assert _natures(db_test) == [('Travaux agrandissement Zeta', 0, 'non_deductible'),
                                 ('Ascenseur Zeta', 1, 'deductible'),
                                 ('Honoraires syndic Zeta', 0, 'deductible')]

def test_route_liste_absente_toutes_deductibles_compatibilite_des_anciens_envois(app_test, db_test):
    _regul_base(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(avec_natures=False))
    assert r.status_code == 302
    assert [n for _p, _r, n in _natures(db_test)] == ['deductible'] * 3

def _regul_existante(db):
    """Documentation retirée de la version publique."""
    _regul_base(db)
    from db.loyers import save_regularisation_lignes
    save_regularisation_lignes(ID_REG, [
        {'poste': 'Ligne avant 1', 'recuperable': 0, 'quote_part_locataire': 111, 'montant_total_syndic': 111,
         'nature_fiscale': 'non_deductible'},
        {'poste': 'Ligne avant 2', 'recuperable': 1, 'quote_part_locataire': 222, 'montant_total_syndic': 222},
    ])
    return _natures(db)

@pytest.mark.parametrize('natures, fragment', [
    (['non_deductible', 'deductible'], 'incomplet ou périmé'),
    (['non_deductible', 'deductible', 'deductible', 'deductible'], 'incomplet ou périmé'),
], ids=['liste_trop_courte', 'liste_trop_longue'])
def test_route_comptage_faux_refuse_sans_ecrire_et_reaffiche_la_saisie(app_test, db_test, natures, fragment):
    avant = _regul_existante(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(natures=natures))
    corps = r.get_data(as_text=True)
    assert r.status_code == 200
    assert any(fragment in m and 'Fiscalité' in m for m in _alertes_danger(corps)), _alertes_danger(corps)
    assert _natures(db_test) == avant
    postees = [(l['poste'], l['quote_part_locataire'], l['recuperable']) for l in _etat_json(corps)['lignes']]
    assert postees == [('Travaux agrandissement Zeta', 20000, 0), ('Ascenseur Zeta', 18000, 1),
                       ('Honoraires syndic Zeta', 80000, 0)]

def test_route_valeur_hors_liste_refuse_nomme_le_poste_et_reaffiche(app_test, db_test):
    avant = _regul_existante(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(natures=['deductible', 'deductible', 'fiscal?']))
    corps = r.get_data(as_text=True)
    assert r.status_code == 200 and _natures(db_test) == avant
    messages = _alertes_danger(corps)
    assert any('Fiscalité illisible' in m and 'Honoraires syndic Zeta' in m and 'Travaux agrandissement' not in m
               for m in messages), messages

    assert any('« Déductible » ou « Non déductible des revenus fonciers »' in m for m in messages), messages
    assert [l['nature_fiscale'] for l in _etat_json(corps)['lignes']] == ['deductible'] * 3

def test_route_non_deductible_sur_ligne_recuperable_refuse_dit_quoi_changer_et_reaffiche_tel_que_poste(app_test, db_test):
    avant = _regul_existante(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(natures=['non_deductible', 'non_deductible', 'deductible']))
    corps = r.get_data(as_text=True)
    assert r.status_code == 200 and _natures(db_test) == avant
    messages = [m for m in _alertes_danger(corps) if 'Rien n\'a été enregistré' in m]
    assert len(messages) == 1, _alertes_danger(corps)
    (m,) = messages
    assert 'Ascenseur Zeta' in m and 'Travaux agrandissement' not in m and 'Honoraires' not in m
    assert 'décochez « récupérable »' in m and "« Déductible »" in m

    assert 'grisé' in m and "l'écran l'affiche maintenant" in m
    assert 'puis choisissez « Non déductible des revenus fonciers »' in m
    assert [(l['poste'], l['recuperable'], l['nature_fiscale']) for l in _etat_json(corps)['lignes']] == [
        ('Travaux agrandissement Zeta', 0, 'non_deductible'), ('Ascenseur Zeta', 1, 'non_deductible'),
        ('Honoraires syndic Zeta', 0, 'deductible')]

def test_route_le_refus_n_attend_pas_la_liste_complete_une_seule_ligne_suffit(app_test, db_test):
    """Documentation retirée de la version publique."""
    avant = _regul_existante(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(lignes=[LIGNES_POST[1]], natures=['non_deductible']))
    assert r.status_code == 200 and _natures(db_test) == avant
    assert any('Ascenseur Zeta' in m for m in _alertes_danger(r.get_data(as_text=True)))

_APPEL = re.compile(r'_ajouterLigne\(\s*("(?:[^"\\]|\\.)*"),\s*("(?:[^"\\]|\\.)*"),\s*(true|false),\s*'
                    r'("(?:[^"\\]|\\.)*"),\s*(true|false),\s*("(?:[^"\\]|\\.)*")\s*\)')

def _appels_rejeu(corps):
    """Documentation retirée de la version publique."""
    return [(json.loads(a[1]), a[2] == 'true', a[4] == 'true', json.loads(a[5])) for a in _APPEL.findall(corps)]

def _poster_ce_que_rejoue_le_formulaire(client, corps, montants):
    """Documentation retirée de la version publique."""
    appels = _appels_rejeu(corps)
    lignes = [(lib, '1' if rec else '0', nat if (nat == 'non_deductible' and not rec) else 'deductible',
               montants[lib][0], montants[lib][1]) for lib, _libre, rec, nat in appels]
    return client.post("/regularisation/ajouter", data=_donnees(lignes=lignes)), appels

def test_aller_retour_enregistrer_rouvrir_reenregistrer_sans_toucher_la_nature_est_inchangee(app_test, db_test):
    _regul_base(db_test)
    assert app_test.post("/regularisation/ajouter", data=_donnees()).status_code == 302
    avant = _natures(db_test)
    corps = app_test.get(f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE_REG}").get_data(as_text=True)
    appels = _appels_rejeu(corps)
    assert appels == [('Travaux agrandissement Zeta', True, False, 'non_deductible'),
                      ('Ascenseur Zeta', True, True, 'deductible'),
                      ('Honoraires syndic Zeta', True, False, 'deductible')]
    montants = {l[0]: (l[3], l[4]) for l in LIGNES_POST}
    r, _ = _poster_ce_que_rejoue_le_formulaire(app_test, corps, montants)
    assert r.status_code == 302
    assert _natures(db_test) == avant

def test_aller_retour_apres_changement_de_nature_la_nouvelle_nature_est_rouverte(app_test, db_test):
    _regul_base(db_test)
    app_test.post("/regularisation/ajouter", data=_donnees())
    nouvelles = [LIGNES_POST[0][:2] + ('deductible',) + LIGNES_POST[0][3:], LIGNES_POST[1],
                 LIGNES_POST[2][:2] + ('non_deductible',) + LIGNES_POST[2][3:]]
    assert app_test.post("/regularisation/ajouter", data=_donnees(lignes=nouvelles)).status_code == 302
    corps = app_test.get(f"/regularisation/ajouter?locataire={ID_LOCATAIRE}&annee={ANNEE_REG}").get_data(as_text=True)
    assert [a[3] for a in _appels_rejeu(corps)] == ['deductible', 'deductible', 'non_deductible']

def test_ecran_de_confirmation_d_ecrasement_reaffiche_la_nature_de_la_saisie_en_cours(app_test, db_test):
    """Documentation retirée de la version publique."""
    avant = _regul_existante(db_test)
    donnees = _donnees()
    del donnees["confirmer_ecrasement"]
    r = app_test.post("/regularisation/ajouter", data=donnees)
    corps = r.get_data(as_text=True)
    assert r.status_code == 200 and "existe déjà" in corps
    assert _natures(db_test) == avant
    assert [a[3] for a in _appels_rejeu(corps)] == ['non_deductible', 'deductible', 'deductible']
    assert [a[0] for a in _appels_rejeu(corps)] == [l[0] for l in LIGNES_POST]

def test_changement_de_dossier_neutralise_la_ventilation_et_ne_refuse_pas_sa_fiscalite(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_base(db_test)
    donnees = _donnees(natures=['fiscal?', 'non_deductible', 'deductible'])
    donnees.update({"saisie_source_loc": "AUTRE-LOCATAIRE", "saisie_source_annee": str(ANNEE_REG)})
    r = app_test.post("/regularisation/ajouter", data=donnees)
    alertes = _alertes_danger(r.get_data(as_text=True))
    assert not [a for a in alertes if 'iscalité' in a or 'non déductible' in a], alertes
    assert _natures(db_test) == []

    r = app_test.post("/regularisation/ajouter", data=_donnees(natures=['fiscal?', 'non_deductible', 'deductible']))
    assert any('Fiscalité illisible' in a for a in _alertes_danger(r.get_data(as_text=True)))

FRAGMENT_ANCIEN_FORMULAIRE = "date d'avant le choix de la fiscalité des lignes : rechargez la page"

def test_liste_absente_avec_une_ligne_non_deductible_en_base_refuse_sans_rien_ecrire(app_test, db_test):
    """Documentation retirée de la version publique."""
    avant = _regul_existante(db_test)
    assert ('Ligne avant 1', 0, 'non_deductible') in avant
    r = app_test.post("/regularisation/ajouter", data=_donnees(avec_natures=False))
    corps = r.get_data(as_text=True)
    assert r.status_code == 200 and _natures(db_test) == avant
    assert any(FRAGMENT_ANCIEN_FORMULAIRE in m for m in _alertes_danger(corps)), _alertes_danger(corps)
    assert [l['poste'] for l in _etat_json(corps)['lignes']] == [l[0] for l in LIGNES_POST]

def test_liste_absente_refus_leve_en_rechargeant_le_renvoi_avec_la_liste_aboutit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_existante(db_test)
    assert app_test.post("/regularisation/ajouter", data=_donnees(avec_natures=False)).status_code == 200
    r = app_test.post("/regularisation/ajouter", data=_donnees())
    assert r.status_code == 302
    assert _natures(db_test) == [('Travaux agrandissement Zeta', 0, 'non_deductible'), ('Ascenseur Zeta', 1, 'deductible'),
                                 ('Honoraires syndic Zeta', 0, 'deductible')]

def test_liste_absente_sans_ligne_non_deductible_en_base_comportement_actuel(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_base(db_test)
    from db.loyers import save_regularisation_lignes
    save_regularisation_lignes(ID_REG, [{'poste': 'Ligne avant', 'recuperable': 0, 'quote_part_locataire': 111}])
    r = app_test.post("/regularisation/ajouter", data=_donnees(avec_natures=False))
    assert r.status_code == 302
    assert [n for _p, _r, n in _natures(db_test)] == ['deductible'] * 3

def test_liste_absente_sans_ligne_postee_montant_global_n_est_pas_refuse(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_existante(db_test)
    donnees = _donnees(lignes=[], avec_natures=False)
    donnees["charges_reelles"] = "1500.00"
    r = app_test.post("/regularisation/ajouter", data=donnees)
    assert r.status_code == 302
    assert _natures(db_test) == []

def test_liste_presente_avec_une_ligne_non_deductible_en_base_n_est_pas_concernee(app_test, db_test):
    _regul_existante(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees())
    assert r.status_code == 302
    assert [n for _p, _r, n in _natures(db_test)] == ['non_deductible', 'deductible', 'deductible']

def test_liste_absente_et_changement_de_dossier_ne_refuse_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_existante(db_test)
    donnees = _donnees(avec_natures=False)
    donnees.update({"saisie_source_loc": "AUTRE-LOCATAIRE", "saisie_source_annee": str(ANNEE_REG)})
    r = app_test.post("/regularisation/ajouter", data=donnees)
    assert not [a for a in _alertes_danger(r.get_data(as_text=True)) if FRAGMENT_ANCIEN_FORMULAIRE in a]

LIGNES_S4 = [
    ('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
    ('Avoir travaux', 1, 0, -3000, -3000, 'non_deductible'),
    ('ordures_menageres', 0, 1, 18000, 18000, 'deductible'),
]

def test_s4_avoir_non_deductible_donne_la_composante_negative_expliquee(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S4', LIGNES_S4)
    res = _proposer()
    assert (res['p229'], res['rnr'], res['proposition']) == (120000, 80000, 40000)
    assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde']) == (
        -3000, 18000, 25000)
    assert res['composition_affichable'] is False and res['composition_motif'] == 'composante_negative'

def test_s4_a_l_ecran_la_decomposition_n_est_pas_affichee_et_la_phrase_est_la(app_test, db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S4', LIGNES_S4)

    res = _proposer()
    assert res['composition_affichable'] is False and res['composition_motif'] == 'composante_negative'
    corps = _page_2072(app_test)
    _ecran_sans_la_proposition(corps)
    assert "la décomposition n'est pas affichée" not in corps

def test_le_refus_de_comptage_rend_aussi_les_lignes_avec_leur_nature_dans_les_appels_de_rejeu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _regul_base(db_test)
    r = app_test.post("/regularisation/ajouter", data=_donnees(natures=['non_deductible', 'deductible', 'fiscal?']))
    assert r.status_code == 200

    assert [a[3] for a in _appels_rejeu(r.get_data(as_text=True))] == ['non_deductible', 'deductible', 'deductible']

def _gabarit():
    brut = (Path(__file__).resolve().parent.parent / 'templates' / 'regularisation_form.html').read_text(encoding='utf-8')
    return re.sub(r'\{#.*?#\}', '', brut, flags=re.S)

def _corps_fonction(nom):
    texte = _gabarit()
    debut = texte.index(f'function {nom}(')
    suite = texte.find('\nfunction ', debut + 1)
    return texte[debut:suite if suite != -1 else len(texte)]

def test_gabarit_un_seul_champ_cache_nature_toujours_soumis_et_un_select_sans_name():
    texte = _gabarit()
    champs = [b for b in re.findall(r'<input\b[^>]*>', texte) if 'name="ligne_nature_fiscale"' in b]
    assert len(champs) == 1 and 'type="hidden"' in champs[0] and 'ligne-nature-fiscale-valeur' in champs[0]
    selects = re.findall(r'<select\b[^>]*>', texte)
    choix = [s for s in selects if 'ligne-nature-fiscale-choix' in s]
    assert len(choix) == 1 and 'name=' not in choix[0], choix
    for valeur, libelle in (('deductible', 'Déductible'), ('non_deductible', 'Non déductible des revenus fonciers')):
        assert re.search(rf'<option value="{valeur}"[^>]*>{re.escape(libelle)}</option>', texte), valeur

def test_gabarit_la_fonction_de_creation_prend_la_nature_et_la_pose_dans_le_champ_cache():
    texte = _gabarit()
    assert re.search(r'function _ajouterLigne\(code, libelle, libre, parent, recuperable, nature\)', texte)
    assert "(nature === 'non_deductible' && !recupFlag) ? 'non_deductible' : 'deductible'" in texte
    assert 'value="${natureVal}"' in texte
    assert "${recupFlag ? 'disabled' : ''}" in texte

def test_gabarit_basculer_recuperable_ramene_la_nature_a_deductible_et_desactive_le_choix():
    corps = _corps_fonction('majRecupLigne')
    assert "choix.value = 'deductible'" in corps and 'choix.disabled = checkbox.checked' in corps
    assert 'valeurNature.value = choix.value' in corps
    suivi = _corps_fonction('majNatureLigne')
    assert 'input.ligne-nature-fiscale-valeur' in suivi and 'valeur.value = choix.value' in suivi

def test_gabarit_aucun_accent_grave_ne_ferme_le_gabarit_de_chaine_javascript():
    """Documentation retirée de la version publique."""
    corps = _corps_fonction('_ajouterLigne')
    assert corps.count('`') % 2 == 0, corps.count('`')
    for commentaire in re.findall(r'<!--.*?-->', corps, flags=re.S):
        assert '`' not in commentaire, commentaire[:200]

    assert 'name="ligne_nature_fiscale"' in corps

def test_gabarit_les_trois_rejeux_portent_la_nature():
    texte = _gabarit()

    boucle = texte[texte.index('{% if lignes_existantes %}'):]
    boucle = boucle[:boucle.index('{% endif %}')]
    assert "(lg['nature_fiscale'] or 'deductible')|tojson" in boucle

    assert "lg.recuperable !== 0, lg.nature_fiscale || 'deductible')" in texte

    assert texte.count("recupBool, 'deductible')") == 2

ANNEE_DECL = 2025

def _regul(db, id_reg, lignes, locataire='LOC-B1', statut='Régularisé'):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut, date_reg, archive) VALUES (?, 2024, ?, 100000, 100000, 0, ?, '', 0)",
         (id_reg, locataire, statut))
    for ordre, (poste, libre, rec, mt, qp, nature) in enumerate(lignes):
        _sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
                 "montant_total_syndic, quote_part_locataire, notes, nature_fiscale) "
                 "VALUES (?, ?, ?, ?, '', ?, ?, ?, '', ?)", (id_reg, ordre, poste, libre, rec, mt, qp, nature))

def _societe_p229(db, p229):

    _sql(db, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2024', '')")
    _societe(db)
    _bien(db, 'B1')
    _depense(db, 'DEP-COPRO', 'Charges de copropriété', p229, 2024, 'B1')

def _proposer():
    from db.fiscal.refs_2072 import calculer_proposition_reintegration_copro
    return calculer_proposition_reintegration_copro(SOC, ANNEE_DECL)

LIGNES_SEPARATEUR = [
    ('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
    ('Travaux agrandissement', 1, 0, 20000, 20000, 'non_deductible'),
    ('Avoir travaux', 1, 0, -3000, -3000, 'non_deductible'),
    ('Poste non deductible a zero', 1, 0, 5000, 0, 'non_deductible'),
    ('ordures_menageres', 0, 1, 18000, 18000, 'deductible'),
]

def test_le_semis_separe_les_lectures_candidates_valeurs_calculees_a_la_main():
    """Documentation retirée de la version publique."""
    p229 = 120000
    rnr_juste = 80000
    rnr_ignorant_la_nature = 80000 + 20000 - 3000 + 0
    rnr_sans_avoir = 80000 + 20000 + 0
    propositions = {p229 - rnr_juste, p229 - rnr_ignorant_la_nature, p229 - rnr_sans_avoir}
    assert propositions == {40000, 23000, 20000}
    assert p229 - rnr_juste == 40000

    assert 20000 - 3000 == 17000 != 20000 + 3000

def test_chemin_principal_rnr_proposition_et_composantes(db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_SEPARATEUR)
    res = _proposer()
    assert (res['p229'], res['rnr'], res['proposition']) == (120000, 80000, 40000)
    assert res['composante_non_deductibles'] == 17000
    assert res['composante_recuperables'] == 18000
    assert res['composante_solde'] == 5000
    assert res['composition_affichable'] is True and res['composition_motif'] is None
    assert (res['composante_non_deductibles'] + res['composante_recuperables'] + res['composante_solde']
            == res['proposition'])

    assert res['rnr_quote_parts_partielles'] == [] and res['rnr_quote_parts_absentes'] is False

def test_chemin_orphelines_meme_rnr_que_le_chemin_principal(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire) "
                  "VALUES ('LOC-ORPH', 'Locataire orphelin', '', 'Actif')")
    _regul(db_test, 'REG-ORPH', LIGNES_SEPARATEUR, locataire='LOC-ORPH')
    res = _proposer()
    (orph,) = res['regularisations_sans_societe']
    assert orph['rnr_non_compte'] == 80000 and orph['nb_lignes_retenues'] == 1
    assert res['rnr'] == 0

def test_chemins_empreinte_d9_une_ligne_non_deductible_a_zero_ne_cree_aucun_acquittement(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import (_empreinte_qp_nr_nulles, _ventiler_lignes_non_recuperables,
                                     empreinte_acquittement_qp_nr)
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-ND', LIGNES_SEPARATEUR)
    deductible_a_zero = [(*l[:5], 'deductible') if l[0] == 'Poste non deductible a zero' else l
                         for l in LIGNES_SEPARATEUR]
    _bien(db_test, 'B2')
    _regul(db_test, 'REG-DED', deductible_a_zero, locataire='LOC-B2')
    assert empreinte_acquittement_qp_nr('REG-ND') == ''
    assert empreinte_acquittement_qp_nr('REG-DED') != ''
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    lignes = [dict(r) for r in conn.execute(
        "SELECT id_reg, poste, poste_libre, quote_part_locataire, montant_total_syndic, nature_fiscale "
        "FROM regularisation_lignes WHERE id_reg='REG-ND' AND recuperable=0 ORDER BY id_ligne")]
    conn.close()
    _, detail, nb_retenues, nb_non_nulles = _ventiler_lignes_non_recuperables(lignes)
    assert _empreinte_qp_nr_nulles(detail) == ''
    assert (nb_retenues, nb_non_nulles) == (1, 1)

    ancien = [{'poste': 'P', 'poste_libre': False, 'quote_part_locataire': 0, 'exclu_fonds_travaux': False,
               'montant_total_syndic': 5}]
    assert _empreinte_qp_nr_nulles(ancien) != ''
    ancien_exclu = [{'poste': 'P', 'poste_libre': False, 'quote_part_locataire': 0, 'exclu_fonds_travaux': True}]
    assert _empreinte_qp_nr_nulles(ancien_exclu) == ''

def test_fonds_travaux_reste_exclu_par_son_nom_meme_declare_deductible(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-FT', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                               ('Fonds travaux ALUR', 1, 0, 30000, 30000, 'deductible')])
    res = _proposer()
    assert res['rnr'] == 80000 and res['proposition'] == 40000
    (reg,) = res['regularisations']
    detail = {l['poste']: l for l in reg['lignes_non_recuperables']}
    assert detail['Fonds travaux ALUR']['exclu_fonds_travaux'] is True
    assert detail['Fonds travaux ALUR']['exclu_non_deductible'] is False
    assert detail['Honoraires syndic']['entre_dans_rnr'] is True

@pytest.mark.parametrize('rnr, proposition, affichable, motif', [
    (0, 100000, True, None),
    (1, 99999, True, None),
    (99999, 1, True, None),
    (100000, 0, True, None),
    (100001, 0, False, 'borne_basse'),
    (-1, 100000, False, 'borne_haute'),
], ids=['rnr_0', 'rnr_1', 'rnr_p229_moins_1', 'rnr_p229', 'rnr_p229_plus_1', 'rnr_moins_1'])
def test_bords_de_la_proposition_a_zero_et_a_p229_et_a_un_centime(db_test, rnr, proposition, affichable, motif):
    _societe_p229(db_test, 100000)

    lignes = ([('Honoraires syndic', 1, 0, rnr, rnr, 'deductible')] if rnr else
              [('ordures_menageres', 0, 1, 0, 0, 'deductible')])
    _regul(db_test, 'REG-B', lignes)
    res = _proposer()
    assert (res['rnr'], res['proposition']) == (rnr, proposition)
    assert (res['composition_affichable'], res['composition_motif']) == (affichable, motif)

    assert res['composante_solde'] == proposition - res['composante_non_deductibles'] - res['composante_recuperables']
    if affichable:
        assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde']) == (
            0, 0, proposition)

@pytest.mark.parametrize('non_deductible, recuperable, affichable, motif, solde', [
    (20000, 18000, True, None, 2000),
    (30000, 10000, True, None, 0),
    (30000, 10001, False, 'composante_negative', -1),
], ids=['notice', 'solde_zero', 'solde_moins_un'])
def test_composantes_le_solde_a_zero_est_affiche_a_moins_un_centime_il_est_explique(
        db_test, non_deductible, recuperable, affichable, motif, solde):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-C', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                              ('Travaux agrandissement', 1, 0, non_deductible, non_deductible, 'non_deductible'),
                              ('ordures_menageres', 0, 1, recuperable, recuperable, 'deductible')])
    res = _proposer()
    assert res['proposition'] == 40000
    assert (res['composante_solde'], res['composition_affichable'], res['composition_motif']) == (solde, affichable, motif)

def test_un_avoir_recuperable_donne_une_composante_negative_expliquee_pas_affichee(db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-A', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                              ('ordures_menageres', 0, 1, -500, -500, 'deductible')])
    res = _proposer()
    assert res['proposition'] == 40000 and res['composante_recuperables'] == -500
    assert (res['composition_affichable'], res['composition_motif']) == (False, 'composante_negative')

def test_sans_regularisation_la_proposition_est_none_et_le_contrat_des_deux_retours_est_le_meme(db_test):
    _societe_p229(db_test, 120000)
    vide = _proposer()
    _regul(db_test, 'REG-OR', LIGNES_SEPARATEUR)
    plein = _proposer()
    assert vide['proposition'] is None
    for cle in ('composante_non_deductibles', 'composante_recuperables', 'composante_solde',
                'composition_affichable', 'composition_motif'):
        assert cle in vide and cle in plein, cle
    assert vide['composition_affichable'] is False and vide['composante_solde'] is None

def test_formule_inchangee_les_trois_composantes_ne_modifient_pas_la_proposition(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    toutes_deductibles = [(*l[:5], 'deductible') for l in LIGNES_SEPARATEUR]
    _regul(db_test, 'REG-OR', toutes_deductibles)
    assert _proposer()['proposition'] == 23000
    _sql(db_test, "UPDATE regularisation_lignes SET nature_fiscale='non_deductible' "
                  "WHERE poste IN ('Travaux agrandissement', 'Avoir travaux', 'Poste non deductible a zero')")
    assert _proposer()['proposition'] == 40000

def _page_2072(client):
    r = client.get(f'/fiscal/2072/{SOC}?annee={ANNEE_DECL}')
    assert r.status_code == 200
    return html.unescape(r.get_data(as_text=True))

def _texte(corps, testid, balise='div'):
    m = re.search(rf'data-testid="{testid}"[^>]*>(.*?)</{balise}>', corps, flags=re.S)
    assert m, testid
    return ' '.join(re.sub(r'<[^>]+>', ' ', m.group(1)).split())

REPERES_RETIRES = ('fiscal-2072-reintegration-proposition', 'fiscal-2072-reintegration-composition',
                   'fiscal-2072-composante-non-deductibles', 'fiscal-2072-composante-recuperables', 'fiscal-2072-composante-solde',
                   'fiscal-2072-dont-fonds-travaux', 'fiscal-2072-composition-borne', 'fiscal-2072-note-poste-non-deductible',
                   'fiscal-2072-libelle-rnr', 'Sous-total RNR')

def _ecran_sans_la_proposition(corps):
    for repere in REPERES_RETIRES:
        assert repere not in corps, repere

def test_calcul_donne_les_trois_composantes_et_leur_total_et_la_page_n_en_porte_aucun_repere(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                               ('Travaux agrandissement', 1, 0, 20000, 20000, 'non_deductible'),
                               ('ordures_menageres', 0, 1, 18000, 18000, 'deductible')])
    res = _proposer()
    assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde']) == (20000, 18000, 2000)
    assert res['proposition'] == 40000 and res['composition_affichable'] is True and res['composition_motif'] is None
    _ecran_sans_la_proposition(_page_2072(app_test))

def test_ecran_n_affiche_aucun_poste_ni_badge_de_la_ligne_non_deductible(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                               ('Travaux agrandissement', 1, 0, 20000, 20000, 'non_deductible')])
    lignes = {lg['poste']: lg for reg in _proposer()['regularisations'] for lg in reg['lignes_non_recuperables']}
    assert (lignes['Travaux agrandissement']['quote_part_locataire'], lignes['Travaux agrandissement']['exclu_non_deductible']) == (20000, True)
    assert (lignes['Honoraires syndic']['quote_part_locataire'], lignes['Honoraires syndic']['exclu_non_deductible']) == (80000, False)
    corps = re.sub(r'\s+', ' ', _page_2072(app_test))
    assert 'Travaux agrandissement' not in corps and '(non déductible, exclu)' not in corps and 'Honoraires syndic' not in corps

@pytest.mark.parametrize('rnr, phrase', [
    (100001, 'Charges déductibles supérieures aux provisions : rien à réintégrer.'),
    (-1, 'Avoir supérieur aux charges déductibles'),
], ids=['borne_basse', 'borne_haute'])
def test_calcul_borne_la_proposition_et_la_page_ne_contient_pas_la_phrase_de_la_borne(app_test, db_test, rnr, phrase):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 100000)
    _regul(db_test, 'REG-B', [('Honoraires syndic', 1, 0, rnr, rnr, 'deductible')])
    res = _proposer()
    assert (res['composition_affichable'], res['composition_motif']) == (False, 'borne_basse' if rnr > 0 else 'borne_haute')
    assert res['proposition'] == (0 if rnr > 0 else 100000)
    corps = _page_2072(app_test)
    assert phrase not in corps
    _ecran_sans_la_proposition(corps)

def test_ecran_composante_negative_pas_affichee_sans_explication(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-A', [('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
                              ('ordures_menageres', 0, 1, -500, -500, 'deductible')])
    res = _proposer()
    assert res['composition_affichable'] is False and res['composition_motif'] == 'composante_negative'
    assert res['composante_recuperables'] == -500
    corps = _page_2072(app_test)
    assert "la décomposition n'est pas affichée" not in corps
    _ecran_sans_la_proposition(corps)

def test_saisie_enregistree_garde_la_trace_des_composantes_dans_le_detail(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_SEPARATEUR)
    r = app_test.post(f'/fiscal/2072/{SOC}/reintegration', data={'annee': str(ANNEE_DECL), 'montant': '400,00',
                                                                 'confirmer': '1'})
    assert r.status_code in (200, 302)
    conn = sqlite3.connect(db_test)
    ligne = conn.execute("SELECT montant, detail_calcul FROM reintegrations_provisions_copro WHERE id_societe=?",
                         (SOC,)).fetchone()
    conn.close()
    assert ligne[0] == 40000
    detail = json.loads(ligne[1])
    assert (detail['composante_non_deductibles'], detail['composante_recuperables'], detail['composante_solde']) == (
        17000, 18000, 5000)
    assert detail['proposition'] == 40000

def test_la_composition_est_rendue_dans_le_bloc_de_la_proposition_pas_dans_un_bandeau_neuf(app_test, db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_SEPARATEUR)
    res = _proposer()
    assert (res['composante_non_deductibles'], res['composante_recuperables'], res['composante_solde'], res['proposition']) == (
        17000, 18000, 5000, 40000)
    _ecran_sans_la_proposition(_page_2072(app_test))

LIGNES_BASE_2B = [
    ('Honoraires syndic', 1, 0, 80000, 80000, 'deductible'),
    ('ordures_menageres', 0, 1, 18000, 18000, 'deductible'),
]
FONDS = ('Fonds travaux ALUR', 1, 0, 15000, 15000, 'deductible')

@pytest.fixture
def avant_echeance_n1(monkeypatch):
    """Documentation retirée de la version publique."""
    from datetime import date
    from db import revision_irl
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: date(2025, 3, 1))

def test_fonds_de_travaux_va_dans_les_charges_non_deductibles_jamais_dans_le_solde(db_test, avant_echeance_n1):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S2', LIGNES_BASE_2B + [FONDS])
    res = _proposer()
    assert (res['p229'], res['rnr'], res['proposition']) == (120000, 80000, 40000)
    assert (res['composante_non_deductibles'], res['composante_dont_fonds_travaux'], res['composante_recuperables'],
            res['composante_solde']) == (15000, 15000, 18000, 7000)
    assert res['composition_affichable'] is True and res['composition_motif'] is None

def test_fonds_de_travaux_et_ligne_non_deductible_se_cumulent_et_aucune_ligne_n_est_comptee_deux_fois(db_test, avant_echeance_n1):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S2B', LIGNES_BASE_2B + [
        FONDS,
        ('Travaux agrandissement', 1, 0, 20000, 20000, 'non_deductible'),
        ('Fonds de travaux (loi ALUR) 2', 1, 0, 6000, 6000, 'non_deductible')])
    res = _proposer()
    assert res['rnr'] == 80000 and res['proposition'] == 40000
    assert (res['composante_non_deductibles'], res['composante_dont_fonds_travaux']) == (41000, 21000)
    assert res['composante_solde'] == 40000 - 41000 - 18000
    assert res['composition_motif'] == 'composante_negative'

def test_ecran_fonds_de_travaux_150_180_70_avec_la_mention_dont_fonds(app_test, db_test, avant_echeance_n1):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-S2', LIGNES_BASE_2B + [FONDS])

    res = _proposer()
    assert (res['composante_non_deductibles'], res['composante_dont_fonds_travaux'], res['composante_recuperables'],
            res['composante_solde']) == (15000, 15000, 18000, 7000)
    _ecran_sans_la_proposition(_page_2072(app_test))

def test_ecran_sans_fonds_de_travaux_pas_de_mention_dont_fonds(app_test, db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B)
    assert 'fiscal-2072-dont-fonds-travaux' not in _page_2072(app_test)

PHRASE_VENTILATION = "Répartition non affichée : au moins une régularisation n'est pas entièrement ventilée"

def _semer_d3(db):
    _bien(db, 'B2')
    _regul(db, 'REG-SV', [], locataire='LOC-B2')

def _semer_q4(db):
    _sql(db, "UPDATE regularisations_charges SET total_decompte_syndic=50000 WHERE id_reg='REG-OR'")

def _semer_d9(db):
    _sql(db, "INSERT INTO regularisation_lignes (id_reg, ordre, poste, poste_libre, poste_parent, recuperable, "
             "montant_total_syndic, quote_part_locataire, notes, nature_fiscale) "
             "VALUES ('REG-OR', 9, 'Syndic quote-part non renseignee', 1, '', 0, 5000, 0, '', 'deductible')")

def _semer_absentes(db):
    _sql(db, "UPDATE regularisation_lignes SET quote_part_locataire=0 WHERE id_reg='REG-OR' AND poste='Honoraires syndic'")

@pytest.mark.parametrize('semer, attendu_rnr', [
    (_semer_d3, 80000), (_semer_q4, 80000), (_semer_d9, 80000), (_semer_absentes, 0)],
    ids=['D3_aucune_ventilation', 'Q4_ventilation_insuffisante', 'D9_quote_part_non_renseignee',
         'toutes_les_quotes_parts_a_zero'])
def test_un_temoin_de_ventilation_masque_la_composition_et_nomme_le_motif(app_test, db_test, semer, attendu_rnr):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B)
    avant = _proposer()
    assert avant['composition_affichable'] is True
    semer(db_test)
    res = _proposer()
    assert res['rnr'] == attendu_rnr
    assert res['composition_affichable'] is False and res['composition_motif'] == 'ventilation_incomplete'
    corps = _page_2072(app_test)

    assert PHRASE_VENTILATION not in corps
    _ecran_sans_la_proposition(corps)

def test_d9_acquittee_la_composition_redevient_affichee(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import acquitter_qp_nr_nulles, empreinte_acquittement_qp_nr
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B)
    _semer_d9(db_test)
    assert _proposer()['composition_motif'] == 'ventilation_incomplete'
    assert acquitter_qp_nr_nulles('REG-OR', SOC, 2024, empreinte_acquittement_qp_nr('REG-OR'))
    res = _proposer()
    assert res['composition_affichable'] is True and res['composition_motif'] is None

def test_le_temoin_de_ventilation_l_emporte_sur_la_composante_negative(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B + [('ordures avoir', 0, 1, -20000, -20000, 'deductible')])
    assert _proposer()['composition_motif'] == 'composante_negative'
    _semer_d3(db_test)
    assert _proposer()['composition_motif'] == 'ventilation_incomplete'

def test_la_borne_l_emporte_sur_le_temoin_de_ventilation(db_test):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 100000)
    _regul(db_test, 'REG-B', [('Honoraires syndic', 1, 0, 100001, 100001, 'deductible')])
    _semer_d3(db_test)
    assert _proposer()['composition_motif'] == 'borne_basse'

def test_ecran_les_libelles_de_la_notice_et_du_rnr(app_test, db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B)
    corps = _page_2072(app_test)

    _ecran_sans_la_proposition(corps)
    for retire in ("Charges déductibles (quotes-parts non récupérables des régularisations 2024", 'charges non déductibles',
                   'charges récupérables sur les locataires', 'solde positif (provisions non utilisées)',
                   'provisions non consommées', 'RNR (quotes-parts', "n'avez pas indiquées poste par poste"):
        assert retire not in corps, retire

NOTE_POSTE_NON_DEDUCTIBLE = ("Un poste non déductible laissé sur « Déductible » diminue ce montant : vérifiez la colonne "
                             "« Fiscalité » des régularisations.")

def test_ecran_la_note_du_poste_non_deductible_est_affichee_avec_la_composition_et_un_rnr_positif(app_test, db_test):
    _societe_p229(db_test, 120000)
    _regul(db_test, 'REG-OR', LIGNES_BASE_2B)

    res = _proposer()
    assert res['rnr'] == 80000 and res['composition_affichable'] is True
    corps = _page_2072(app_test)
    assert NOTE_POSTE_NON_DEDUCTIBLE not in corps
    _ecran_sans_la_proposition(corps)

@pytest.mark.parametrize('rnr, presente', [(1, True), (0, False)], ids=['rnr_un_centime', 'rnr_nul'])
def test_ecran_le_seuil_de_la_note_est_eprouve_au_bord_rnr_un_centime_et_rnr_nul(app_test, db_test, rnr, presente):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    lignes = ([('Honoraires syndic', 1, 0, rnr, rnr, 'deductible')] if rnr else
              [('ordures_menageres', 0, 1, 18000, 18000, 'deductible')])
    _regul(db_test, 'REG-SEUIL', lignes)
    res = _proposer()
    assert res['rnr'] == rnr and res['composition_affichable'] is True

    assert (res['rnr'] > 0) is presente
    corps = _page_2072(app_test)
    assert 'fiscal-2072-note-poste-non-deductible' not in corps and NOTE_POSTE_NON_DEDUCTIBLE not in corps

def _semer_composition_negative(db):
    _regul(db, 'REG-OR', LIGNES_BASE_2B + [('ordures avoir', 0, 1, -20000, -20000, 'deductible')])

@pytest.mark.parametrize('semer, motif', [
    (lambda db: (_regul(db, 'REG-OR', LIGNES_BASE_2B), _semer_q4(db)), 'ventilation_incomplete'),
    (lambda db: _semer_composition_negative(db), 'composante_negative'),
], ids=['ventilation_incomplete', 'composante_negative'])
def test_ecran_la_note_reste_affichee_quand_la_composition_est_masquee(app_test, db_test, semer, motif):
    """Documentation retirée de la version publique."""
    _societe_p229(db_test, 120000)
    semer(db_test)
    res = _proposer()
    assert res['composition_affichable'] is False and res['composition_motif'] == motif and res['rnr'] == 80000

    corps = _page_2072(app_test)
    assert NOTE_POSTE_NON_DEDUCTIBLE not in corps
    _ecran_sans_la_proposition(corps)

def test_ecran_la_note_est_affichee_en_borne_basse_rnr_positif(app_test, db_test):
    _societe_p229(db_test, 100000)
    _regul(db_test, 'REG-B', [('Honoraires syndic', 1, 0, 100001, 100001, 'deductible')])
    res = _proposer()
    assert res['composition_motif'] == 'borne_basse' and res['rnr'] == 100001

    assert NOTE_POSTE_NON_DEDUCTIBLE not in _page_2072(app_test)

def test_ecran_aucune_note_quand_le_rnr_est_negatif_borne_haute(app_test, db_test):
    _societe_p229(db_test, 100000)
    _regul(db_test, 'REG-B', [('Honoraires syndic', 1, 0, -1, -1, 'deductible')])
    res = _proposer()
    assert res['composition_motif'] == 'borne_haute' and res['rnr'] == -1
    assert 'fiscal-2072-note-poste-non-deductible' not in _page_2072(app_test)

def test_p229_nul_et_quotes_parts_a_zero_ne_nomme_pas_de_ventilation_incomplete_mais_le_temoin_reste(app_test, db_test):
    """Documentation retirée de la version publique."""

    _sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2024', '')")
    _societe(db_test)
    _bien(db_test, 'B1')
    _regul(db_test, 'REG-Z', [('Honoraires syndic', 1, 0, 5000, 0, 'deductible')])
    res = _proposer()
    assert res['p229'] == 0 and res['rnr_quote_parts_absentes'] is True
    assert res['composition_motif'] != 'ventilation_incomplete'
    corps = _page_2072(app_test)
    assert PHRASE_VENTILATION not in corps and 'voir les alertes' not in corps

    _depense(db_test, 'DEP-COPRO', 'Charges de copropriété', 120000, 2024, 'B1')
    res = _proposer()
    assert res['p229'] == 120000 and res['composition_motif'] == 'ventilation_incomplete'

    assert PHRASE_VENTILATION not in _page_2072(app_test)

def _effacer_la_ventilation(app_test, db_test, lignes):
    """Documentation retirée de la version publique."""
    from db.loyers import sauvegarder_regularisations_groupees, save_regularisation_lignes
    from tests.test_guide_ventilation_deux_crans_et_gabarit import ANNEE as ANNEE_J2, CHARGES_APPELEES
    from tests.test_guide_ventilation_deux_crans_et_gabarit import ID_LOC, ID_REG as ID_REG_J2, _post, _seed
    _seed(db_test)
    sauvegarder_regularisations_groupees(ANNEE_J2, [{
        'id_locataire': ID_LOC, 'charges_appelees': CHARGES_APPELEES,
        'charges_reelles': 90000, 'statut': 'Régularisé', 'notes': '',
    }])
    save_regularisation_lignes(ID_REG_J2, lignes)
    return _post(app_test, 1000, remplacer_ventilation='1').get_data(as_text=True)

LIGNES_J2 = [
    {'poste': 'ascenseur', 'quote_part_locataire': 90000, 'montant_total_syndic': 900000, 'recuperable': 1},
    {'poste': 'Ravalement (art. 606)', 'quote_part_locataire': 30000, 'montant_total_syndic': 300000,
     'recuperable': 0, 'nature_fiscale': 'deductible'},
    {'poste': 'Travaux agrandissement', 'quote_part_locataire': 20000, 'montant_total_syndic': 200000,
     'recuperable': 0, 'nature_fiscale': 'non_deductible'},
]

def test_effacement_ne_compte_que_les_postes_non_recuperables_ET_deductibles(app_test, db_test):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    corps = html.unescape(_effacer_la_ventilation(app_test, db_test, LIGNES_J2))
    assert 'NON récupérables et déductibles' in corps and '1 de ces postes' in corps
    assert montant_fr(30000) in corps and montant_fr(50000) not in corps

def test_effacement_de_postes_tous_non_deductibles_ne_parle_pas_de_la_reintegration(app_test, db_test):
    """Documentation retirée de la version publique."""
    seulement_nd = [LIGNES_J2[0], LIGNES_J2[2]]
    corps = html.unescape(_effacer_la_ventilation(app_test, db_test, seulement_nd))
    assert 'NON récupérables' not in corps and 'case D3' not in corps

def test_entonnoir_lit_une_ligne_sans_la_cle_nature_comme_deductible():
    """Documentation retirée de la version publique."""
    from db.fiscal.refs_2072 import _ventiler_lignes_non_recuperables
    sous_total, detail, nb, nb_nn = _ventiler_lignes_non_recuperables(
        [{'poste': 'Honoraires', 'poste_libre': 1, 'quote_part_locataire': 5, 'montant_total_syndic': 5}])
    assert (sous_total, nb, nb_nn) == (5, 1, 1)
    assert detail[0]['nature_fiscale'] == 'deductible' and detail[0]['entre_dans_rnr'] is True

