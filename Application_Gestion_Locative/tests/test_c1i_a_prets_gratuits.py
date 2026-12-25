"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.biens_prets_gratuits import (
    MIGRATION_ID, PretInvalide, enregistrer_pret, lire_prets_gratuits, migrer_biens_prets_gratuits, retirer_pret,
)

SOC = 'SOC-PG'
AUTRE = 'SOC-AUTRE'
ANNEE = 2025






@pytest.fixture
def conn(db_test):
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    for id_soc in (SOC, AUTRE):
        c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) "
                  "VALUES (?, ?, 'IR', 0, '123456789')", (id_soc, 'SCI ' + id_soc))
        c.execute("INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
                  "VALUES (?, ?, 'Associé ' || ?, 100.0, 'Actif')", ('ASSO-' + id_soc, id_soc, id_soc))
    for id_bien, id_soc in (('BIEN-A', SOC), ('BIEN-B', SOC), ('BIEN-X', AUTRE)):
        c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) "
                  "VALUES (?, ?, ?, 'Loué', 45.0, 0)", (id_bien, id_soc, 'Adresse ' + id_bien))
    c.commit()
    yield c
    c.close()


def _lignes(conn):
    return conn.execute("SELECT COUNT(*) FROM biens_prets_gratuits").fetchone()[0]


def _pret(conn, debut, fin='', id_bien='BIEN-A', occupant='Témoin', archive=0):
    """Documentation retirée de la version publique."""
    conn.execute("INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant, archive) "
                 "VALUES (?, ?, ?, ?, ?)", (id_bien, debut, fin, occupant, archive))
    conn.commit()


def _lire(conn, annee=ANNEE, soc=SOC):
    return lire_prets_gratuits(conn, soc, annee)






def test_migration_inscrite_au_registre_apres_les_precedentes_et_non_tolerante():
    from db.schema import MIGRATIONS_VERSIONNEES
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]

    assert MIGRATION_ID == '20261023_biens_prets_gratuits' and len(ids) == len(set(ids))
    assert ids.index('20261022_constats_charges_non_recuperees') < ids.index(MIGRATION_ID)

    assert [i for i in ids if i[:8] <= '20261023'][-1] == MIGRATION_ID
    assert [m for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID][0][2] is False


def test_migration_appliquee_deux_fois_ne_change_rien_et_la_table_reste_vide(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'ancienne.db'))
    conn.execute("CREATE TABLE biens (id_bien TEXT PRIMARY KEY)")

    migrer_biens_prets_gratuits(conn)
    apres_une = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
    migrer_biens_prets_gratuits(conn)
    apres_deux = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()

    assert apres_une == apres_deux
    assert conn.execute("SELECT COUNT(*) FROM biens_prets_gratuits").fetchone()[0] == 0
    colonnes = [r[1] for r in conn.execute("PRAGMA table_info(biens_prets_gratuits)")]
    assert colonnes == ['id_pret', 'id_bien', 'date_debut', 'date_fin', 'occupant', 'id_associe', 'notes',
                        'date_saisie', 'archive', 'date_archive']
    index = [r[1] for r in conn.execute("PRAGMA index_list(biens_prets_gratuits)")]
    assert 'idx_biens_prets_gratuits_bien' in index
    assert [r[2] for r in conn.execute("PRAGMA index_info(idx_biens_prets_gratuits_bien)")] == ['id_bien', 'archive']
    conn.close()


def test_migration_rejouee_garde_les_periodes_deja_saisies(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'ancienne.db'))
    conn.execute("CREATE TABLE biens (id_bien TEXT PRIMARY KEY)")
    migrer_biens_prets_gratuits(conn)
    conn.execute("INSERT INTO biens_prets_gratuits (id_bien, date_debut, occupant) VALUES ('B', '2016-09-05', 'Témoin')")

    migrer_biens_prets_gratuits(conn)

    assert conn.execute("SELECT id_bien, date_debut, date_fin, occupant, archive FROM biens_prets_gratuits"
                        ).fetchall() == [('B', '2016-09-05', '', 'Témoin', 0)]
    conn.close()


def test_une_base_neuve_a_la_table_vide_et_la_migration_est_tracee(db_test):
    c = sqlite3.connect(db_test)
    try:
        assert c.execute("SELECT name FROM sqlite_master WHERE name='biens_prets_gratuits'").fetchall()
        assert c.execute("SELECT id FROM schema_migrations WHERE id='20261023_biens_prets_gratuits'").fetchall()
        assert c.execute("SELECT COUNT(*) FROM biens_prets_gratuits").fetchone()[0] == 0
    finally:
        c.close()






def test_aucun_pret_aucun_bien_lu(conn):
    assert _lire(conn) == {}


def test_bornes_debut_le_01_01_est_une_annee_entiere(conn):
    _pret(conn, '2025-01-01')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['jours_annee'], lu['annee_entiere']) == (365, 365, True)
    assert lu['occupant'] == 'Témoin' and lu['id_associe'] is None


def test_bornes_debut_le_02_01_n_est_pas_une_annee_entiere(conn):
    _pret(conn, '2025-01-02')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['jours_annee'], lu['annee_entiere']) == (364, 365, False)


def test_bornes_une_periode_qui_finit_le_31_12_de_l_annee_precedente_ne_compte_pas(conn):
    _pret(conn, '2020-03-01', '2024-12-31')

    assert _lire(conn, 2025) == {}
    lu_2024 = _lire(conn, 2024)['BIEN-A']
    assert (lu_2024['jours'], lu_2024['annee_entiere']) == (366, True)


def test_bornes_une_periode_qui_finit_le_01_01_compte_un_seul_jour(conn):
    _pret(conn, '2020-03-01', '2025-01-01')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['annee_entiere']) == (1, False)


def test_bornes_une_periode_qui_finit_le_31_12_de_l_annee_couvre_l_annee(conn):
    _pret(conn, '2016-09-05', '2025-12-31')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['annee_entiere']) == (365, True)
    assert _lire(conn, 2026) == {}


def test_bornes_une_periode_qui_commence_le_31_12_compte_un_seul_jour(conn):
    _pret(conn, '2025-12-31')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['annee_entiere']) == (1, False)
    assert _lire(conn, 2024) == {}


def test_une_periode_qui_commence_le_01_01_de_l_annee_suivante_ne_compte_pas(conn):
    _pret(conn, '2026-01-01')

    assert _lire(conn, 2025) == {}


def test_date_fin_vide_vaut_en_cours(conn):
    _pret(conn, '2016-09-05', '')

    for annee in (2016, 2025, 2031):
        assert _lire(conn, annee)['BIEN-A']['annee_entiere'] is (annee > 2016)
    assert _lire(conn, 2015) == {}
    assert _lire(conn, 2016)['BIEN-A']['jours'] == 118


def test_date_fin_nulle_vaut_aussi_en_cours(conn):
    conn.execute("INSERT INTO biens_prets_gratuits (id_bien, date_debut, date_fin, occupant) "
                 "VALUES ('BIEN-A', '2016-09-05', NULL, 'Témoin')")
    conn.commit()

    assert _lire(conn)['BIEN-A']['annee_entiere'] is True


def test_deux_periodes_contigues_font_une_annee_entiere(conn):
    _pret(conn, '2025-01-01', '2025-06-30', occupant='Témoin')
    _pret(conn, '2025-07-01', '2025-12-31', occupant='Voisin')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['annee_entiere']) == (365, True)
    assert [p['date_debut'] for p in lu['periodes']] == ['2025-01-01', '2025-07-01']
    assert lu['occupant'] == 'Voisin'


def test_deux_periodes_separees_d_un_jour_ne_font_pas_une_annee_entiere(conn):
    _pret(conn, '2025-01-01', '2025-06-30')
    _pret(conn, '2025-07-02', '')
    lu = _lire(conn)['BIEN-A']

    assert (lu['jours'], lu['annee_entiere']) == (364, False)


def test_une_periode_archivee_est_ignoree(conn):
    _pret(conn, '2016-09-05', archive=1)

    assert _lire(conn) == {}


def test_un_bien_d_une_autre_societe_est_ignore(conn):
    _pret(conn, '2016-09-05', id_bien='BIEN-X')

    assert _lire(conn, soc=SOC) == {}
    assert set(_lire(conn, soc=AUTRE)) == {'BIEN-X'}


def test_un_bien_archive_garde_son_pret(conn):

    _pret(conn, '2016-09-05', id_bien='BIEN-B')
    conn.execute("UPDATE biens SET archive = 1 WHERE id_bien = 'BIEN-B'")
    conn.commit()

    lu = _lire(conn)
    assert set(lu) == {'BIEN-B'} and (lu['BIEN-B']['jours'], lu['BIEN-B']['annee_entiere']) == (365, True)


def test_annee_bissextile_366_jours(conn):
    _pret(conn, '2024-01-01')
    _pret(conn, '2024-02-01', id_bien='BIEN-B')
    lu = _lire(conn, 2024)

    assert (lu['BIEN-A']['jours'], lu['BIEN-A']['jours_annee'], lu['BIEN-A']['annee_entiere']) == (366, 366, True)
    assert (lu['BIEN-B']['jours'], lu['BIEN-B']['annee_entiere']) == (335, False)
    assert _lire(conn, 2025)['BIEN-A']['jours_annee'] == 365


def test_plusieurs_biens_sont_lus_chacun_a_part(conn):
    _pret(conn, '2016-09-05', id_bien='BIEN-A')
    _pret(conn, '2025-07-01', id_bien='BIEN-B', occupant='Associée')

    lu = _lire(conn)
    assert set(lu) == {'BIEN-A', 'BIEN-B'}
    assert (lu['BIEN-A']['annee_entiere'], lu['BIEN-B']['annee_entiere']) == (True, False)
    assert lu['BIEN-B']['jours'] == 184


def test_le_statut_du_bien_n_entre_pas_dans_le_lecteur(conn):
    """Documentation retirée de la version publique."""
    conn.execute("UPDATE biens SET statut_bien = 'Vacant' WHERE id_bien = 'BIEN-B'")
    _pret(conn, '2016-09-05', id_bien='BIEN-A')
    conn.execute("UPDATE biens SET statut_bien = 'Loué' WHERE id_bien = 'BIEN-A'")
    conn.commit()

    assert set(_lire(conn)) == {'BIEN-A'}


def test_le_lecteur_marche_aussi_avec_une_connexion_sans_row_factory(db_test):
    c = sqlite3.connect(db_test)
    try:
        c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) "
                  "VALUES (?, 'SCI', 'IR', 0, '123456789')", (SOC,))
        c.execute("INSERT INTO biens (id_bien, id_societe, surface_m2, archive) VALUES ('BIEN-A', ?, 45.0, 0)", (SOC,))
        id_pret = enregistrer_pret(c, 'BIEN-A', '2025-01-01', '', 'Témoin')
        c.commit()

        lu = lire_prets_gratuits(c, SOC, 2025)['BIEN-A']
        assert lu['annee_entiere'] is True and lu['periodes'][0]['id_pret'] == id_pret
    finally:
        c.close()






def test_enregistrer_pret_ecrit_une_ligne_lisible_par_le_lecteur(conn):
    id_pret = enregistrer_pret(conn, 'BIEN-A', '2016-09-05', '', '  Témoin  ', id_associe='ASSO-' + SOC,
                               notes=' logement prêté ')
    conn.commit()

    ligne = conn.execute("SELECT * FROM biens_prets_gratuits WHERE id_pret = ?", (id_pret,)).fetchone()
    assert (ligne['id_bien'], ligne['date_debut'], ligne['date_fin'], ligne['occupant'], ligne['id_associe'],
            ligne['notes'], ligne['archive']) == ('BIEN-A', '2016-09-05', '', 'Témoin', 'ASSO-SOC-PG', 'logement prêté', 0)
    assert ligne['date_saisie']
    lu = _lire(conn)['BIEN-A']
    assert lu['annee_entiere'] is True and lu['id_associe'] == 'ASSO-SOC-PG'


def test_enregistrer_pret_sans_associe_laisse_la_colonne_vide(conn):
    for vide in (None, ''):
        id_pret = enregistrer_pret(conn, 'BIEN-A' if vide is None else 'BIEN-B', '2025-01-01', '', 'Tiers', vide)
        assert conn.execute("SELECT id_associe FROM biens_prets_gratuits WHERE id_pret = ?",
                            (id_pret,)).fetchone()[0] is None






def _refus(conn, *args, **kwargs):
    """Documentation retirée de la version publique."""
    avant = _lignes(conn)
    with pytest.raises(PretInvalide) as exc:
        enregistrer_pret(conn, *args, **kwargs)
    conn.commit()
    assert _lignes(conn) == avant
    message = str(exc.value)
    assert message and message[0].isupper() and message.endswith(('.', ')'))
    assert any(mot in message.lower() for mot in ('corrigez', 'saisissez', 'indiquez', 'choisissez', 'retirez',
                                                 'désarchivez'))
    return message


def test_refus_date_debut_vide(conn):
    assert 'début' in _refus(conn, 'BIEN-A', '', '', 'Témoin')


def test_refus_date_debut_pas_une_date_reelle(conn):
    assert 'début' in _refus(conn, 'BIEN-A', '2025-02-30', '', 'Témoin')


def test_refus_date_debut_au_format_jour_mois_annee(conn):
    assert 'début' in _refus(conn, 'BIEN-A', '05/09/2016', '', 'Témoin')


def test_refus_date_debut_iso_compacte(conn):
    assert 'début' in _refus(conn, 'BIEN-A', '20160905', '', 'Témoin')


def test_refus_date_fin_pas_une_date_reelle(conn):
    assert 'fin' in _refus(conn, 'BIEN-A', '2025-01-01', '2025-13-01', 'Témoin')


def test_refus_date_fin_avant_la_date_debut(conn):
    message = _refus(conn, 'BIEN-A', '2025-06-01', '2025-05-31', 'Témoin')
    assert '31/05/2025' in message and '01/06/2025' in message


def test_date_fin_egale_au_debut_est_acceptee(conn):
    assert enregistrer_pret(conn, 'BIEN-A', '2025-06-01', '2025-06-01', 'Témoin') > 0


def test_refus_occupant_vide(conn):
    assert 'occupant' in _refus(conn, 'BIEN-A', '2025-01-01', '', '').lower()


def test_refus_occupant_fait_d_espaces(conn):
    assert 'occupant' in _refus(conn, 'BIEN-A', '2025-01-01', '', '   ').lower()


def test_refus_bien_inexistant(conn):
    assert "n'existe pas" in _refus(conn, 'BIEN-FANTOME', '2025-01-01', '', 'Témoin')


def test_refus_bien_archive(conn):
    conn.execute("UPDATE biens SET archive = 1 WHERE id_bien = 'BIEN-B'")
    conn.commit()

    assert 'archivé' in _refus(conn, 'BIEN-B', '2025-01-01', '', 'Témoin')


def test_refus_chevauchement_avec_une_periode_en_cours(conn):
    _pret(conn, '2016-09-05', '')

    message = _refus(conn, 'BIEN-A', '2025-03-01', '2025-04-30', 'Voisin')
    assert 'chevauche' in message and '05/09/2016' in message


def test_refus_chevauchement_nouvelle_periode_sans_fin_qui_englobe_l_ancienne(conn):
    _pret(conn, '2025-03-01', '2025-04-30')

    assert 'chevauche' in _refus(conn, 'BIEN-A', '2024-01-01', '', 'Voisin')


def test_refus_chevauchement_partiel_par_la_fin(conn):
    _pret(conn, '2025-03-01', '2025-04-30')

    assert 'chevauche' in _refus(conn, 'BIEN-A', '2025-01-01', '2025-03-01', 'Voisin')


def test_refus_associe_inconnu(conn):
    assert 'associé' in _refus(conn, 'BIEN-A', '2025-01-01', '', 'Témoin', id_associe='ASSO-INCONNU')


def test_refus_associe_d_une_autre_societe(conn):
    message = _refus(conn, 'BIEN-A', '2025-01-01', '', 'Témoin', id_associe='ASSO-' + AUTRE)
    assert "n'appartient pas à la société" in message






def test_chevauchement_frontiere_fin_le_jour_J_et_debut_le_jour_J_est_refuse(conn):
    _pret(conn, '2025-01-01', '2025-06-30')

    assert 'chevauche' in _refus(conn, 'BIEN-A', '2025-06-30', '2025-12-31', 'Voisin')


def test_chevauchement_frontiere_debut_le_jour_J_plus_1_est_accepte(conn):
    _pret(conn, '2025-01-01', '2025-06-30')

    id_pret = enregistrer_pret(conn, 'BIEN-A', '2025-07-01', '2025-12-31', 'Voisin')
    conn.commit()

    assert id_pret > 0 and _lignes(conn) == 2
    lu = _lire(conn)['BIEN-A']
    assert (lu['jours'], lu['annee_entiere']) == (365, True)


def test_chevauchement_frontiere_nouvelle_periode_qui_finit_le_jour_du_debut_existant_est_refusee(conn):
    _pret(conn, '2025-07-01', '2025-12-31')

    assert 'chevauche' in _refus(conn, 'BIEN-A', '2025-01-01', '2025-07-01', 'Voisin')


def test_chevauchement_frontiere_nouvelle_periode_qui_finit_la_veille_est_acceptee(conn):
    _pret(conn, '2025-07-01', '2025-12-31')

    assert enregistrer_pret(conn, 'BIEN-A', '2025-01-01', '2025-06-30', 'Voisin') > 0


def test_une_periode_d_un_autre_bien_ne_bloque_pas(conn):
    _pret(conn, '2016-09-05', '', id_bien='BIEN-B')

    assert enregistrer_pret(conn, 'BIEN-A', '2025-01-01', '', 'Témoin') > 0


def test_une_periode_retiree_ne_bloque_plus(conn):
    _pret(conn, '2016-09-05', '', archive=1)

    assert enregistrer_pret(conn, 'BIEN-A', '2025-01-01', '', 'Témoin') > 0






def test_retirer_pret_archive_sans_supprimer(conn):
    id_pret = enregistrer_pret(conn, 'BIEN-A', '2016-09-05', '', 'Témoin')
    conn.commit()

    assert retirer_pret(conn, id_pret) == 'BIEN-A'
    conn.commit()

    ligne = conn.execute("SELECT archive, date_archive FROM biens_prets_gratuits WHERE id_pret = ?",
                         (id_pret,)).fetchone()
    assert ligne['archive'] == 1 and ligne['date_archive']
    assert _lignes(conn) == 1
    assert _lire(conn) == {}


def test_retirer_pret_inconnu_ou_deja_retire_est_refuse(conn):
    with pytest.raises(PretInvalide) as exc:
        retirer_pret(conn, 999)
    assert "n'existe pas" in str(exc.value)

    id_pret = enregistrer_pret(conn, 'BIEN-A', '2016-09-05', '', 'Témoin')
    retirer_pret(conn, id_pret)
    with pytest.raises(PretInvalide):
        retirer_pret(conn, id_pret)
