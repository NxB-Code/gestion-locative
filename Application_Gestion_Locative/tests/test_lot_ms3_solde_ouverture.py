"""Documentation retirée de la version publique."""

import sqlite3

import pytest

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

def _seed_locataire(db_path, id_bien, id_locataire, nom, solde_ouverture=0,
                     id_societe="soc_ms3", loyer=70000, charges=6000):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI MS-3 Test', 0)", (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '1 rue MS-3', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles, solde_ouverture)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   ?, ?, 70000, ?, ?, ?)""",
        (id_locataire, nom, id_bien, loyer, charges, loyer, charges, solde_ouverture),
    )
    conn.commit()
    conn.close()

def _get_flux(db_path, id_locataire, mois):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM flux_financiers WHERE id_locataire=? AND mois_facturation=?",
        (id_locataire, mois),
    ).fetchone()
    conn.close()
    return dict(row) if row else None

def _get_solde_report(db_path, id_locataire):
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT solde_report FROM locataires WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()
    conn.close()
    return row[0]

def test_migration_solde_ouverture_idempotente(db_test):
    """Documentation retirée de la version publique."""
    import database
    database.init_db()

    conn = sqlite3.connect(db_test)
    cols = {r[1]: r[2] for r in conn.execute("PRAGMA table_info(locataires)").fetchall()}
    conn.close()

    assert 'solde_ouverture' in cols
    assert cols['solde_ouverture'] == 'INTEGER'

def test_generer_flux_ouverture_zero_comportement_identique(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "BIEN-MS3-ZERO", "LOC-MS3-ZERO", "Zéro", solde_ouverture=0)

    nb_crees, nb_existants, nb_bail_expire = generer_flux_mensuels("2026-01")
    assert nb_crees == 1

    flux = _get_flux(db_test, "LOC-MS3-ZERO", "2026-01")
    assert flux['total_appele'] == 76000
    assert flux['solde_comptable'] == 76000
    assert "Report" not in flux['notes_paiement']

def test_generer_flux_ouverture_positive_majore_premier_flux(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "BIEN-MS3-POS", "LOC-MS3-POS", "Positif",
                     solde_ouverture=30000)

    generer_flux_mensuels("2026-01")

    flux = _get_flux(db_test, "LOC-MS3-POS", "2026-01")
    assert flux['total_appele'] == 76000 + 30000
    assert flux['solde_comptable'] == 106000
    assert "Report impayé +300.00 € du solde d'ouverture" in flux['notes_paiement']

def test_generer_flux_ouverture_negative_minore_premier_flux(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "BIEN-MS3-NEG", "LOC-MS3-NEG", "Négatif",
                     solde_ouverture=-20000)

    generer_flux_mensuels("2026-01")

    flux = _get_flux(db_test, "LOC-MS3-NEG", "2026-01")
    assert flux['total_appele'] == 76000 - 20000
    assert flux['solde_comptable'] == 56000
    assert "Report trop-perçu -200.00 € du solde d'ouverture" in flux['notes_paiement']

def test_generer_flux_ouverture_negative_extreme_respecte_plancher(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "BIEN-MS3-EXTR", "LOC-MS3-EXTR", "Extrême",
                     solde_ouverture=-100000)

    generer_flux_mensuels("2026-01")

    flux = _get_flux(db_test, "LOC-MS3-EXTR", "2026-01")
    assert flux['total_appele'] == 0
    assert flux['solde_comptable'] == -24000

def test_ouverture_puis_paiement_partiel_puis_m2_pas_de_double_comptage(db_test):
    """Documentation retirée de la version publique."""
    id_loc = "LOC-MS3-CHAINE"
    _seed_locataire(db_test, "BIEN-MS3-CHAINE", id_loc, "Chaîne",
                     solde_ouverture=30000)

    generer_flux_mensuels("2026-01")
    flux_m1 = _get_flux(db_test, id_loc, "2026-01")
    assert flux_m1['total_appele'] == 106000
    assert "Report impayé +300.00 € du solde d'ouverture" in flux_m1['notes_paiement']

    ajouter_paiement_detail(flux_m1['id_transaction'], "2026-01-15", 50000)

    flux_m1_apres = _get_flux(db_test, id_loc, "2026-01")
    assert flux_m1_apres['total_encaisse_reel'] == 50000

    assert flux_m1_apres['solde_comptable'] == 56000

    assert _get_solde_report(db_test, id_loc) == 56000

    generer_flux_mensuels("2026-02")
    flux_m2 = _get_flux(db_test, id_loc, "2026-02")
    assert flux_m2['total_appele'] == 76000 + 56000
    assert flux_m2['solde_comptable'] == 132000
    assert "d'ouverture" not in flux_m2['notes_paiement']
    assert "Report impayé +560.00 € du 2026-01" in flux_m2['notes_paiement']

def _seed_bien_pour_locataire_form(db_test, id_bien='BIEN-MS3-FORM'):
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('soc_ms3_form', 'SCI MS-3 Form', 0)"
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, regime_location,
                loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
           VALUES (?, 'soc_ms3_form', '1 rue MS-3 Form', 'Vide',
                   70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()
    return id_bien

_CHAMPS_MONTANTS_OMISSIBLES_MS3 = (
    'loyer_hc_bail', 'charges_bail', 'depot_garantie', 'solde_report',
    'solde_ouverture', 'charges_actuelles',
)

@pytest.mark.parametrize('champ_omis', _CHAMPS_MONTANTS_OMISSIBLES_MS3)
def test_locataires_ajouter_champ_montant_omis_ne_plante_pas_avec_solde_ouverture(
    app_test, db_test, champ_omis
):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien_pour_locataire_form(db_test)
    data = {
        'id_locataire': f'LOC-MS3-{champ_omis.upper()[:8]}',
        'id_bien_affecte': id_bien,
        'identite_complete': 'Locataire MS-3',
        'email_contact': 'pas-un-email',
        'statut_locataire': 'Actif',
        'type_charges': 'Provision',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'depot_garantie': '700',
        'solde_report': '0',
        'solde_ouverture': '300',
        'charges_actuelles': '650',
        'nb_mois_dg': '1',
    }
    del data[champ_omis]

    resp = app_test.post('/locataires/ajouter', data=data, follow_redirects=True)

    assert resp.status_code == 200
    html = resp.data.decode('utf-8', errors='replace')
    assert "Format d&#39;email invalide" in html or "Format d'email invalide" in html

def test_locataires_ajouter_solde_ouverture_enregistre_en_centimes(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien_pour_locataire_form(db_test, id_bien='BIEN-MS3-RT')
    resp = app_test.post('/locataires/ajouter', data={
        'id_locataire': 'LOC-MS3-RT',
        'id_bien_affecte': id_bien,
        'identite_complete': 'Locataire Round-Trip',
        'statut_locataire': 'Actif',
        'type_charges': 'Provision',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'solde_ouverture': '-150.00',
        'nb_mois_dg': '1',
    }, follow_redirects=False)

    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT solde_ouverture FROM locataires WHERE id_locataire=?",
        ('LOC-MS3-RT',),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == -15000

def _post_flux_manuel(app_test, id_transaction, mois, id_locataire):
    return app_test.post('/flux/ajouter', data={
        'id_transaction': id_transaction,
        'mois_facturation': mois,
        'id_locataire': id_locataire,
        'loyer_hc_appele': '700', 'charges_appelees': '60',
        'total_encaisse_reel': '0', 'date_encaissement': '',
        'type_document': 'Quittance', 'notes_paiement': '',
    }, follow_redirects=True)

def test_flux_ajouter_manuel_applique_report_ouverture_premier_flux(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'BIEN-MS3-MAN', 'LOC-MS3-MANUEL', 'Durand Manuel',
                    solde_ouverture=30000)
    resp = _post_flux_manuel(app_test, 'FLUX-MS3-MANUEL-1', '2026-01', 'LOC-MS3-MANUEL')
    assert resp.status_code == 200
    flux = _get_flux(db_test, 'LOC-MS3-MANUEL', '2026-01')
    assert flux is not None

    assert flux['total_appele'] == 76000 + 30000
    assert flux['report_mois_precedent'] == 30000
    assert "du solde d'ouverture" in (flux['notes_paiement'] or '')

    resp2 = _post_flux_manuel(app_test, 'FLUX-MS3-MANUEL-2', '2026-02', 'LOC-MS3-MANUEL')
    assert resp2.status_code == 200
    flux2 = _get_flux(db_test, 'LOC-MS3-MANUEL', '2026-02')
    assert flux2 is not None

    assert flux2['report_mois_precedent'] == 30000 + 76000
    assert flux2['total_appele'] == 76000 + 30000 + 76000
    assert "du solde d'ouverture" not in (flux2['notes_paiement'] or '')

def test_flux_ajouter_manuel_temoin_sans_ouverture_inchange(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'BIEN-MS3-MAN0', 'LOC-MS3-MANUEL-0', 'Durand Témoin',
                    solde_ouverture=0)
    resp = _post_flux_manuel(app_test, 'FLUX-MS3-MANUEL-T', '2026-01', 'LOC-MS3-MANUEL-0')
    assert resp.status_code == 200
    flux = _get_flux(db_test, 'LOC-MS3-MANUEL-0', '2026-01')
    assert flux is not None
    assert flux['total_appele'] == 76000
    assert flux['report_mois_precedent'] == 0
    assert "du solde d'ouverture" not in (flux['notes_paiement'] or '')

def test_generer_desordre_ouverture_appliquee_une_seule_fois(db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'BIEN-MS3-DESORD', 'LOC-MS3-DESORDRE', 'Durand Désordre',
                    solde_ouverture=30000)
    generer_flux_mensuels('2026-03')
    flux_mars = _get_flux(db_test, 'LOC-MS3-DESORDRE', '2026-03')
    assert flux_mars is not None
    assert flux_mars['total_appele'] == 76000 + 30000
    assert "du solde d'ouverture" in (flux_mars['notes_paiement'] or '')

    generer_flux_mensuels('2026-01')
    flux_janv = _get_flux(db_test, 'LOC-MS3-DESORDRE', '2026-01')
    assert flux_janv is not None

    assert flux_janv['total_appele'] == 76000 + 30000
    assert flux_janv['report_mois_precedent'] == 30000
    assert "du solde d'ouverture" in (flux_janv['notes_paiement'] or '')
    flux_mars = _get_flux(db_test, 'LOC-MS3-DESORDRE', '2026-03')
    assert flux_mars['report_mois_precedent'] == 30000 + 76000
    assert flux_mars['total_appele'] == 76000 + 30000 + 76000
    conn = sqlite3.connect(db_test)
    solde_report = conn.execute("SELECT solde_report FROM locataires WHERE id_locataire='LOC-MS3-DESORDRE'").fetchone()[0]
    conn.close()
    assert solde_report == 30000 + 2 * 76000

def test_flux_ajouter_flux_archive_ne_bloque_pas_ouverture(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, 'BIEN-MS3-ARCH', 'LOC-MS3-ARCHIVE', 'Durand Archive',
                    solde_ouverture=20000)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance,
                notes_paiement, archive)
           VALUES ('FLUX-MS3-ARCH-OLD', '2026-01', 'LOC-MS3-ARCHIVE',
                   70000, 6000, 76000, 0, '', 76000,
                   'En attente', 'Quittance', '', '', 1)""")
    conn.commit()
    conn.close()

    resp = _post_flux_manuel(app_test, 'FLUX-MS3-ARCH-NEW', '2026-02', 'LOC-MS3-ARCHIVE')
    assert resp.status_code == 200
    flux = _get_flux(db_test, 'LOC-MS3-ARCHIVE', '2026-02')
    assert flux is not None
    assert flux['total_appele'] == 76000 + 20000
    assert "du solde d'ouverture" in (flux['notes_paiement'] or '')
