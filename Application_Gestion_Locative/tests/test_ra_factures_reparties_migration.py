# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.factures_reparties import (
    CLES_ADMISES, MIGRATION_ID, NOMS_DECLENCHEURS, migrer_factures_reparties,
)

ANCIENNES = ('id_depense, date_depense, categorie, sous_categorie, libelle, montant, id_societe, id_bien, '
             'fournisseur, reference, notes, rapproche, id_ligne_bancaire, archive, recuperable, part_teom')

CAT = 'Travaux / Entretien'
DATE = '2026-03-15'

def _base_avant_ra(tmp_path, nom='avant.db'):
    conn = sqlite3.connect(str(tmp_path / nom))
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute("CREATE TABLE societes (id_societe TEXT PRIMARY KEY, nom_societe TEXT)")
    conn.execute("CREATE TABLE documents (id_document TEXT PRIMARY KEY, nom TEXT)")
    conn.execute("""CREATE TABLE depenses (
        id_depense TEXT PRIMARY KEY, date_depense TEXT DEFAULT '', categorie TEXT DEFAULT '',
        sous_categorie TEXT DEFAULT '', libelle TEXT DEFAULT '', montant INTEGER DEFAULT 0,
        id_societe TEXT DEFAULT '', id_bien TEXT DEFAULT '', fournisseur TEXT DEFAULT '',
        reference TEXT DEFAULT '', notes TEXT DEFAULT '', rapproche INTEGER DEFAULT 0,
        id_ligne_bancaire TEXT DEFAULT '', archive INTEGER DEFAULT 0, recuperable INTEGER DEFAULT 0,
        part_teom INTEGER DEFAULT NULL)""")

    conn.execute("""CREATE TRIGGER chk_dep_montant_insert BEFORE INSERT ON depenses
        WHEN NEW.montant IS NOT NULL AND NEW.montant <= 0 BEGIN SELECT RAISE(ABORT, 'montant dépense doit être > 0'); END""")
    conn.execute("""CREATE TRIGGER chk_dep_montant_update BEFORE UPDATE ON depenses
        WHEN NEW.montant IS NOT NULL AND NEW.montant <= 0 BEGIN SELECT RAISE(ABORT, 'montant dépense doit être > 0'); END""")
    conn.execute("INSERT INTO societes VALUES ('SOC-TAM', 'SCI Tamarix'), ('SOC-SAU', 'SCI Saule')")
    conn.execute("INSERT INTO documents VALUES ('DOC-1', 'facture.pdf')")
    for ident, soc, montant, ref in (('D1', 'SOC-TAM', 72000, 'SYN-2026-03'), ('D2', 'SOC-SAU', 48000, 'SYN-2026-03'),
                                     ('D3', 'SOC-TAM', 5000, 'AUTRE')):
        conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                     "fournisseur, reference) VALUES (?, '2026-03-02', 'Copropriété', 'Appel', ?, ?, ?, 'SYNDIC-X', ?)",
                     (ident, montant, soc, 'B-' + soc[-3:], ref))
    conn.commit()
    return conn

def _migree(tmp_path, nom='migree.db'):
    conn = _base_avant_ra(tmp_path, nom)
    migrer_factures_reparties(conn)
    conn.commit()
    return conn

def _empreinte(conn):
    """Documentation retirée de la version publique."""
    objets = conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' "
                          "ORDER BY type, name").fetchall()
    contenu = {n: conn.execute(f'SELECT * FROM "{n}" ORDER BY 1').fetchall() for (t, n, _x, _y) in objets if t == 'table'}
    return objets, contenu

def _entete(conn, ident='FAC-1', payeuse='SOC-TAM', total=120000, **sur):
    valeurs = dict(id_facture=ident, date_facture='2026-03-02', date_paiement=DATE, categorie=CAT, montant_total=total,
                   id_societe_payeuse=payeuse, payeur_libelle='', id_societe_nommee=payeuse, cle='montants')
    if payeuse is None:
        valeurs['payeur_libelle'] = 'Gérante (compte personnel)'
    valeurs.update(sur)
    conn.execute(f"INSERT INTO factures_reparties ({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})",
                 tuple(valeurs.values()))

def _part(conn, ident, facture='FAC-1', societe='SOC-TAM', bien='B-CAM', montant=72000, categorie=CAT, date=DATE, **sur):
    valeurs = dict(id_depense=ident, id_facture_repartie=facture, id_societe=societe, id_bien=bien, montant=montant,
                   categorie=categorie, date_depense=date, libelle='Part', rang_repartition=1, poids_numerique='72000')
    valeurs.update(sur)
    conn.execute(f"INSERT INTO depenses ({', '.join(valeurs)}) VALUES ({', '.join('?' * len(valeurs))})",
                 tuple(valeurs.values()))

def _facture_ouverte(conn, ident='FAC-1', **sur):
    """Documentation retirée de la version publique."""
    _entete(conn, ident, **sur)
    _part(conn, 'P-' + ident + '-1', ident, 'SOC-TAM', 'B-CAM', 72000, rang_repartition=1, poids_numerique='72000')
    _part(conn, 'P-' + ident + '-2', ident, 'SOC-SAU', 'B-SAU', 48000, rang_repartition=2, poids_numerique='48000')

def _facture_scellee(conn, ident='FAC-1', **sur):
    _facture_ouverte(conn, ident, **sur)
    conn.execute("UPDATE factures_reparties SET scellee = 1 WHERE id_facture = ?", (ident,))

def _refus(conn, requete, params=(), fragment=''):
    """Documentation retirée de la version publique."""
    conn.commit()
    with pytest.raises(sqlite3.IntegrityError, match=fragment):
        conn.execute(requete, params)
    conn.rollback()

def _compte(conn, table):
    return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

def test_v_a1_colonnes_types_defauts_index_et_huit_declencheurs(tmp_path):
    conn = _base_avant_ra(tmp_path)
    assert 'id_facture_repartie' not in {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
    migrer_factures_reparties(conn)
    conn.commit()

    dep = {r[1]: r for r in conn.execute('PRAGMA table_info(depenses)')}
    for nom, type_ in (('id_facture_repartie', 'TEXT'), ('poids_repartition', 'TEXT'), ('poids_numerique', 'TEXT'),
                       ('rang_repartition', 'INTEGER')):
        assert nom in dep, nom
        assert dep[nom][2] == type_ and dep[nom][3] == 0 and dep[nom][4] in (None, 'NULL'), nom
    fr = {r[1]: r for r in conn.execute('PRAGMA table_info(factures_reparties)')}
    assert set(fr) == {
        'id_facture', 'date_facture', 'date_paiement', 'fournisseur', 'reference', 'libelle', 'notes', 'categorie',
        'sous_categorie', 'montant_total', 'montant_ht', 'montant_tva', 'id_societe_payeuse', 'payeur_libelle',
        'id_societe_nommee', 'nommee_libelle', 'cle', 'pret_commun', 'contrat_pret_commun', 'id_depense_paiement',
        'id_document_principal', 'id_facture_remplacee', 'doublons_ecartes', 'scellee', 'archive', 'date_archive',
        'cree_le'}
    assert fr['id_facture'][5] == 1
    for nom in ('date_paiement', 'categorie', 'montant_total', 'cle', 'payeur_libelle', 'nommee_libelle', 'scellee',
                'archive', 'pret_commun', 'contrat_pret_commun', 'doublons_ecartes', 'date_archive', 'cree_le',
                'date_facture'):
        assert fr[nom][3] == 1, nom
    for nom in ('id_societe_payeuse', 'id_societe_nommee', 'montant_ht', 'montant_tva', 'id_depense_paiement',
                'id_document_principal', 'id_facture_remplacee'):
        assert fr[nom][3] == 0 and fr[nom][4] in (None, 'NULL'), nom
    assert fr['scellee'][4] == '0' and fr['archive'][4] == '0' and fr['pret_commun'][4] == '0'
    assert fr['date_facture'][4] == "''" and fr['payeur_libelle'][4] == "''"

    index = {r[1] for r in conn.execute("SELECT * FROM sqlite_master WHERE type = 'index'")}
    assert {'idx_depenses_facture_repartie', 'idx_factures_reparties_payeuse'} <= index
    declencheurs = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert len(NOMS_DECLENCHEURS) == 8 and set(NOMS_DECLENCHEURS) <= declencheurs
    assert sorted(CLES_ADMISES) == ['montants', 'parts_egales', 'pourcentages', 'surfaces', 'tantiemes']

def test_v_a1_les_check_de_l_entete_refusent_et_un_entete_valide_s_insere(tmp_path):
    conn = _migree(tmp_path)
    _refus(conn, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                 "id_societe_payeuse, cle) VALUES ('F-X', ?, ?, 100, 'SOC-TAM', 'loyers')", (DATE, CAT), 'CHECK')
    _refus(conn, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                 "id_societe_payeuse, cle) VALUES ('F-X', ?, ?, 0, 'SOC-TAM', 'montants')", (DATE, CAT), 'CHECK')
    _refus(conn, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                 "id_societe_payeuse, payeur_libelle, cle) VALUES ('F-X', ?, ?, 100, NULL, '  ', 'montants')",
           (DATE, CAT), 'CHECK')
    _refus(conn, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                 "id_societe_payeuse, cle, pret_commun, contrat_pret_commun) "
                 "VALUES ('F-X', ?, ?, 100, 'SOC-TAM', 'montants', 1, ' ')", (DATE, CAT), 'CHECK')
    _refus(conn, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                 "id_societe_payeuse, cle, montant_ht) VALUES ('F-X', ?, ?, 100, 'SOC-TAM', 'montants', -1)",
           (DATE, CAT), 'CHECK')
    assert _compte(conn, 'factures_reparties') == 0

    _entete(conn, 'F-OK')
    _entete(conn, 'F-PRET', pret_commun=1, contrat_pret_commun='PRET-123')
    _entete(conn, 'F-NP', payeuse=None)
    lignes = conn.execute("SELECT id_facture, cle, scellee, archive, date_archive FROM factures_reparties "
                          "ORDER BY id_facture").fetchall()
    assert [tuple(l) for l in lignes] == [('F-NP', 'montants', 0, 0, ''), ('F-OK', 'montants', 0, 0, ''),
                                          ('F-PRET', 'montants', 0, 0, '')]

def _formulation_b(conn):
    """Documentation retirée de la version publique."""
    groupes = conn.execute("SELECT reference, fournisseur FROM depenses GROUP BY reference, fournisseur "
                           "HAVING COUNT(*) > 1").fetchall()
    for n, (reference, fournisseur) in enumerate(groupes, 1):
        ident = f'FAC-AUTO-{n}'
        total = conn.execute("SELECT SUM(montant) FROM depenses WHERE reference = ? AND fournisseur = ?",
                             (reference, fournisseur)).fetchone()[0]
        conn.execute("INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                     "id_societe_payeuse, cle) VALUES (?, '2026-03-02', 'Copropriété', ?, 'SOC-TAM', 'montants')",
                     (ident, total))
        conn.execute("UPDATE depenses SET id_facture_repartie = ? WHERE reference = ? AND fournisseur = ?",
                     (ident, reference, fournisseur))

def test_v_a2_la_migration_n_ecrit_aucune_ligne_existante(tmp_path):
    conn = _base_avant_ra(tmp_path)
    avant = conn.execute(f'SELECT {ANCIENNES} FROM depenses ORDER BY id_depense').fetchall()
    assert len(avant) == 3 and avant[0][0] == 'D1'
    migrer_factures_reparties(conn)
    conn.commit()
    assert conn.execute(f'SELECT {ANCIENNES} FROM depenses ORDER BY id_depense').fetchall() == avant
    assert _compte(conn, 'factures_reparties') == 0
    nouvelles = conn.execute("SELECT COUNT(*) FROM depenses WHERE id_facture_repartie IS NOT NULL OR "
                             "poids_repartition IS NOT NULL OR poids_numerique IS NOT NULL OR "
                             "rang_repartition IS NOT NULL").fetchone()[0]
    assert nouvelles == 0
    assert _compte(conn, 'depenses') == 3

def test_v_a2_temoin_la_formulation_b_ecrirait_sur_ce_semis(tmp_path):
    """Documentation retirée de la version publique."""
    conn = _migree(tmp_path)
    conn.execute('DROP TRIGGER trg_fr_part_figee')
    _formulation_b(conn)
    assert _compte(conn, 'factures_reparties') == 1
    liees = [r[0] for r in conn.execute("SELECT id_depense FROM depenses WHERE id_facture_repartie IS NOT NULL "
                                         "ORDER BY 1")]
    assert liees == ['D1', 'D2']

def test_v_a3_second_passage_aucun_changement_ni_erreur(tmp_path):
    conn = _base_avant_ra(tmp_path)
    assert 'factures_reparties' not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    migrer_factures_reparties(conn)
    conn.commit()
    premier = _empreinte(conn)
    assert any(t == 'trigger' for (t, _n, _tb, _s) in premier[0])
    migrer_factures_reparties(conn)
    conn.commit()
    assert _empreinte(conn) == premier

def test_v_a4_registre_derniere_entree_non_tolerante_et_tracee(db_test):
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert MIGRATION_ID == '20261027_factures_reparties'
    assert ids.count(MIGRATION_ID) == 1 and len(ids) == len(set(ids))
    assert ids[ids.index('20261026_deficits_is_initial') + 1] == MIGRATION_ID
    entree = MIGRATIONS_VERSIONNEES[ids.index(MIGRATION_ID)]
    assert entree[1] is migrer_factures_reparties and entree[2] is False
    assert len(ids) >= 28
    conn = sqlite3.connect(db_test)
    try:
        assert MIGRATION_ID in {r[0] for r in conn.execute("SELECT id FROM schema_migrations")}
        assert 'factures_reparties' in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    finally:
        conn.close()

@pytest.mark.parametrize('raison, sur, fragment', [
    ('part négative', dict(montant=-1), 'absent ou négatif'),
    ('part nulle d\'une société NON payeuse', dict(montant=0, societe='SOC-SAU', bien='B-SAU'), 'peut avoir une part à zéro'),
    ('part positive sans bien (vide)', dict(bien=''), 'porte un bien'),
    ('part positive sans bien (NULL)', dict(bien=None), 'porte un bien'),
    ('part positive sans bien (espaces)', dict(bien='  '), 'porte un bien'),
    ('part sans société', dict(societe=''), 'porte une société'),
    ('part archivée dès la création', dict(archive=1), 'archivée à sa création'),
])
def test_v_a5a_t1_refuse_une_part_hors_position_fermee(tmp_path, raison, sur, fragment):
    conn = _migree(tmp_path)
    _entete(conn)
    avant = _compte(conn, 'depenses')
    _refus(conn, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                 "date_depense, archive) VALUES ('P-X', 'FAC-1', ?, ?, ?, ?, ?, ?)",
           (sur.get('societe', 'SOC-TAM'), sur.get('bien', 'B-CAM'), sur.get('montant', 100), CAT, DATE,
            sur.get('archive', 0)), fragment)
    assert _compte(conn, 'depenses') == avant

def test_v_a5a_t1_refuse_une_part_nulle_ou_bancaire_sous_payeuse_null_et_une_facture_absente(tmp_path):
    conn = _migree(tmp_path)
    _entete(conn, 'FAC-NP', payeuse=None)
    avant = _compte(conn, 'depenses')

    _refus(conn, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                 "date_depense) VALUES ('P-Z', 'FAC-NP', 'SOC-TAM', '', 0, ?, ?)", (CAT, DATE), 'peut avoir une part à zéro')

    _refus(conn, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                 "date_depense, id_ligne_bancaire) VALUES ('P-L', 'FAC-NP', 'SOC-TAM', 'B-CAM', 100, ?, ?, 'LIGNE-1')",
           (CAT, DATE), 'aucune ligne bancaire')

    _refus(conn, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                 "date_depense) VALUES ('P-A', 'FAC-ABSENTE', 'SOC-TAM', 'B-CAM', 100, ?, ?)", (CAT, DATE), 'introuvable')
    assert _compte(conn, 'depenses') == avant

    _part(conn, 'P-OK', 'FAC-NP', 'SOC-TAM', 'B-CAM', 100)
    _entete(conn, 'FAC-P', payeuse='SOC-TAM')
    _part(conn, 'P-NULLE', 'FAC-P', 'SOC-TAM', '', 0, rang_repartition=0, categorie='Avance')
    assert _compte(conn, 'depenses') == avant + 2

def test_v_a5a_t1_refuse_une_part_dans_une_facture_scellee_ou_archivee(tmp_path):
    conn = _migree(tmp_path)
    _facture_scellee(conn, 'FAC-S')
    _facture_ouverte(conn, 'FAC-A')
    conn.execute("UPDATE factures_reparties SET archive = 1 WHERE id_facture = 'FAC-A'")
    avant = _compte(conn, 'depenses')
    for ident in ('FAC-S', 'FAC-A'):
        _refus(conn, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                     "date_depense) VALUES ('P-N', ?, 'SOC-TAM', 'B-CAM', 100, ?, ?)", (ident, CAT, DATE),
               'archivée ou déjà scellée')
    assert _compte(conn, 'depenses') == avant
    _entete(conn, 'FAC-O')
    _part(conn, 'P-N', 'FAC-O', montant=100)
    assert _compte(conn, 'depenses') == avant + 1

def test_v_a5a_bis_la_garde_montant_positif_reste_pour_toute_depense_ordinaire(tmp_path):
    """Documentation retirée de la version publique."""
    conn = _migree(tmp_path)
    for montant in (0, -5):
        _refus(conn, "INSERT INTO depenses (id_depense, montant, id_societe) VALUES ('D-N', ?, 'SOC-TAM')", (montant,),
               'doit être > 0')
        _refus(conn, "UPDATE depenses SET montant = ? WHERE id_depense = 'D3'", (montant,), 'doit être > 0')
    assert _compte(conn, 'depenses') == 3 and conn.execute("SELECT montant FROM depenses WHERE id_depense = 'D3'").fetchone()[0] == 5000
    _entete(conn)
    _part(conn, 'P-NULLE', 'FAC-1', 'SOC-TAM', '', 0, rang_repartition=0, categorie='Avance')
    assert conn.execute("SELECT montant FROM depenses WHERE id_depense = 'P-NULLE'").fetchone()[0] == 0
    conn.execute("UPDATE depenses SET notes = 'x' WHERE id_depense = 'P-NULLE'")
    assert conn.execute("SELECT notes FROM depenses WHERE id_depense = 'P-NULLE'").fetchone()[0] == 'x'

_MODIFS_FIGEES = [
    ('montant', "montant = 70000"), ('société', "id_societe = 'SOC-SAU'"), ('bien', "id_bien = 'B-AUTRE'"),
    ('bien vidé', "id_bien = ''"), ('date', "date_depense = '2026-03-16'"), ('catégorie', "categorie = 'Assurance'"),
    ('rang', "rang_repartition = 9"), ('poids numérique', "poids_numerique = '1'"),
    ('détachement seul', "id_facture_repartie = NULL"),
    ('détachement AVEC montant changé (B-prime)', "id_facture_repartie = NULL, montant = 1"),
    ('changement de facture', "id_facture_repartie = 'FAC-2'"),
]

@pytest.mark.parametrize('scellee', [False, True], ids=['ouverte', 'scellee'])
@pytest.mark.parametrize('nom, affectation', _MODIFS_FIGEES, ids=[m[0] for m in _MODIFS_FIGEES])
def test_v_a5b_t2_refuse_de_deplacer_ou_rechiffrer_une_part_d_une_facture_active(tmp_path, nom, affectation, scellee):
    conn = _migree(tmp_path)
    (_facture_scellee if scellee else _facture_ouverte)(conn)
    _entete(conn, 'FAC-2')
    avant = conn.execute("SELECT * FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()
    _refus(conn, f"UPDATE depenses SET {affectation} WHERE id_depense = 'P-FAC-1-1'", (), 'figée')
    assert conn.execute("SELECT * FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone() == avant

def test_v_a5b_t2_refuse_de_rattacher_une_depense_ordinaire_et_temoin_d_ecriture(tmp_path):
    conn = _migree(tmp_path)
    _facture_ouverte(conn)
    _refus(conn, "UPDATE depenses SET id_facture_repartie = 'FAC-1' WHERE id_depense = 'D3'", (), 'ne se rattache pas')
    assert conn.execute("SELECT id_facture_repartie FROM depenses WHERE id_depense = 'D3'").fetchone()[0] is None

    conn.execute("UPDATE depenses SET notes = 'à voir', libelle = 'Nouveau libellé' WHERE id_depense = 'P-FAC-1-1'")
    assert tuple(conn.execute("SELECT notes, libelle FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()) \
        == ('à voir', 'Nouveau libellé')

    conn.execute("UPDATE depenses SET montant = 72000, id_societe = 'SOC-TAM', id_bien = ' B-CAM ', categorie = ?, "
                 "date_depense = ? WHERE id_depense = 'P-FAC-1-1'", (CAT, DATE))

def test_v_a5b_t2_une_facture_archivee_n_est_plus_gardee_par_t2(tmp_path):
    """Documentation retirée de la version publique."""
    conn = _migree(tmp_path)
    _facture_ouverte(conn)
    conn.execute("UPDATE factures_reparties SET archive = 1 WHERE id_facture = 'FAC-1'")
    conn.execute("UPDATE depenses SET id_facture_repartie = NULL WHERE id_depense = 'P-FAC-1-1'")
    assert conn.execute("SELECT id_facture_repartie FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()[0] is None

def test_v_a5c_t3_archivage_d_une_part(tmp_path):
    conn = _migree(tmp_path)
    _facture_scellee(conn)
    _refus(conn, "UPDATE depenses SET archive = 1 WHERE id_depense = 'P-FAC-1-1'", (), 'annulez la répartition')
    assert conn.execute("SELECT archive FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()[0] == 0

    conn.execute("UPDATE factures_reparties SET archive = 1 WHERE id_facture = 'FAC-1'")
    conn.execute("UPDATE depenses SET archive = 1 WHERE id_depense = 'P-FAC-1-1'")
    assert conn.execute("SELECT archive FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()[0] == 1
    _refus(conn, "UPDATE depenses SET archive = 0 WHERE id_depense = 'P-FAC-1-1'", (), 'ne se désarchive pas')
    assert conn.execute("SELECT archive FROM depenses WHERE id_depense = 'P-FAC-1-1'").fetchone()[0] == 1

    conn.execute("UPDATE depenses SET archive = 1 WHERE id_depense = 'D3'")
    assert conn.execute("SELECT archive FROM depenses WHERE id_depense = 'D3'").fetchone()[0] == 1

def test_v_a5d_t4_et_t6_une_part_et_une_entete_ne_se_suppriment_pas(tmp_path):
    conn = _migree(tmp_path)
    _facture_scellee(conn)
    n_dep, n_fac = _compte(conn, 'depenses'), _compte(conn, 'factures_reparties')
    _refus(conn, "DELETE FROM depenses WHERE id_depense = 'P-FAC-1-1'", (), 'ne se supprime pas')
    _refus(conn, "DELETE FROM factures_reparties WHERE id_facture = 'FAC-1'", (), 'ne se supprime pas')
    assert (_compte(conn, 'depenses'), _compte(conn, 'factures_reparties')) == (n_dep, n_fac)

    conn.execute("UPDATE factures_reparties SET archive = 1 WHERE id_facture = 'FAC-1'")
    _refus(conn, "DELETE FROM depenses WHERE id_depense = 'P-FAC-1-2'", (), 'ne se supprime pas')
    _refus(conn, "DELETE FROM factures_reparties WHERE id_facture = 'FAC-1'", (), 'ne se supprime pas')

    conn.execute("DELETE FROM depenses WHERE id_depense = 'D3'")
    assert _compte(conn, 'depenses') == n_dep - 1

@pytest.mark.parametrize('affectation', [
    "montant_total = 120001", "cle = 'pourcentages'", "categorie = 'Assurance'", "id_societe_payeuse = 'SOC-SAU'",
    "id_societe_payeuse = NULL, payeur_libelle = 'Gérante'", "id_societe_nommee = 'SOC-SAU'", "nommee_libelle = 'X'",
    "payeur_libelle = 'Autre'", "date_paiement = '2026-03-16'", "date_facture = '2026-03-03'",
    "pret_commun = 1, contrat_pret_commun = 'PRET-9'",
    "doublons_ecartes = 'D1'", "id_facture = 'FAC-9'", "scellee = 0",
])
def test_v_a5e_t5_une_facture_scellee_est_figee(tmp_path, affectation):
    conn = _migree(tmp_path)
    _facture_scellee(conn)
    avant = conn.execute("SELECT * FROM factures_reparties").fetchone()
    _refus(conn, f"UPDATE factures_reparties SET {affectation} WHERE id_facture = 'FAC-1'", (), 'scellée')
    assert conn.execute("SELECT * FROM factures_reparties").fetchone() == avant

def test_v_a5e_t5_permis_sur_une_facture_scellee_et_desarchivage_refuse(tmp_path):
    conn = _migree(tmp_path)
    _facture_scellee(conn)
    conn.execute("UPDATE factures_reparties SET id_document_principal = 'DOC-1', notes = 'pièce jointe', "
                 "id_depense_paiement = 'P-FAC-1-1' WHERE id_facture = 'FAC-1'")
    assert tuple(conn.execute("SELECT id_document_principal, notes, id_depense_paiement FROM factures_reparties")
                 .fetchone()) == ('DOC-1', 'pièce jointe', 'P-FAC-1-1')
    conn.execute("UPDATE factures_reparties SET archive = 1, date_archive = '2026-10-27' WHERE id_facture = 'FAC-1'")
    assert conn.execute("SELECT archive FROM factures_reparties").fetchone()[0] == 1
    _refus(conn, "UPDATE factures_reparties SET archive = 0 WHERE id_facture = 'FAC-1'", (), 'ne se désarchive pas')
    assert conn.execute("SELECT archive FROM factures_reparties").fetchone()[0] == 1

def _sceller(conn, ident='FAC-1'):
    conn.execute("UPDATE factures_reparties SET scellee = 1 WHERE id_facture = ?", (ident,))

def test_v_a5f_t7_somme_nombre_de_parts_categorie_et_date(tmp_path):
    conn = _migree(tmp_path)

    _entete(conn, 'F-SOMME', total=120000)
    _part(conn, 'S1', 'F-SOMME', montant=72000)
    _part(conn, 'S2', 'F-SOMME', 'SOC-SAU', 'B-SAU', 47999, rang_repartition=2)
    _refus(conn, "UPDATE factures_reparties SET scellee = 1 WHERE id_facture = 'F-SOMME'", (), 'somme des parts')

    _entete(conn, 'F-UNE', total=72000)
    _part(conn, 'U1', 'F-UNE', montant=72000)
    _refus(conn, "UPDATE factures_reparties SET scellee = 1 WHERE id_facture = 'F-UNE'", (), 'au moins deux parts')

    _entete(conn, 'F-CAT')
    _part(conn, 'C1', 'F-CAT', montant=72000)
    _part(conn, 'C2', 'F-CAT', 'SOC-SAU', 'B-SAU', 48000, rang_repartition=2, categorie='Assurance')
    _refus(conn, "UPDATE factures_reparties SET scellee = 1 WHERE id_facture = 'F-CAT'", (), 'autre catégorie')

    _entete(conn, 'F-DATE')
    _part(conn, 'T1', 'F-DATE', montant=72000)
    _part(conn, 'T2', 'F-DATE', 'SOC-SAU', 'B-SAU', 48000, rang_repartition=2, date='2026-03-16')
    _refus(conn, "UPDATE factures_reparties SET scellee = 1 WHERE id_facture = 'F-DATE'", (), 'date de paiement')
    assert conn.execute("SELECT COUNT(*) FROM factures_reparties WHERE scellee = 1").fetchone()[0] == 0

    _facture_ouverte(conn, 'F-OK')
    _sceller(conn, 'F-OK')
    assert conn.execute("SELECT scellee FROM factures_reparties WHERE id_facture = 'F-OK'").fetchone()[0] == 1

def test_v_a5f_t7_la_part_nulle_du_payeur_a_sa_propre_categorie(tmp_path):
    """Documentation retirée de la version publique."""
    conn = _migree(tmp_path)
    _entete(conn, 'F-NULLE', payeuse='SOC-TAM', total=100000)
    _part(conn, 'N1', 'F-NULLE', 'SOC-SAU', 'B-SAU', 100000, rang_repartition=1)
    _part(conn, 'N0', 'F-NULLE', 'SOC-TAM', '', 0, rang_repartition=0, categorie='Avance pour compte d\'autrui (non déductible)')
    _sceller(conn, 'F-NULLE')
    assert conn.execute("SELECT scellee FROM factures_reparties WHERE id_facture = 'F-NULLE'").fetchone()[0] == 1

def test_v_a5g_t8_un_entete_ne_nait_ni_scelle_ni_archive(tmp_path):
    conn = _migree(tmp_path)
    for colonne in ('scellee', 'archive'):
        _refus(conn, f"INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, "
                     f"id_societe_payeuse, cle, {colonne}) VALUES ('F-X', ?, ?, 100, 'SOC-TAM', 'montants', 1)",
               (DATE, CAT), 'naît ni scellée ni archivée')
    assert _compte(conn, 'factures_reparties') == 0
    _entete(conn, 'F-OK')
    assert _compte(conn, 'factures_reparties') == 1
