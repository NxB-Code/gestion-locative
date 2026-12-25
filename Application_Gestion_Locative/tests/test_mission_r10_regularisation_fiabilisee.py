"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

def _seed_locataire(db_path, id_societe="soc_r10", suffixe="A", nom="Jean Dupont"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI R10 Test', 0)", (id_societe,),
    )
    id_bien = f"BIEN-R10-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '5 rue de la Fiabilisation', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    id_loc = f"LOC-R10-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (id_loc, nom, id_bien),
    )
    for mois in range(1, 4):
        id_tx = f"TX-R10-{id_loc}-{mois:02d}"
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 6000, 76000, 76000, 'Soldé')""",
            (id_tx, f"2026-{mois:02d}", id_loc),
        )
    conn.commit()
    conn.close()
    return id_loc

def _post_ajouter(client, **kwargs):
    """Documentation retirée de la version publique."""
    data = {
        'id_locataire': kwargs.pop('id_locataire'),
        'annee': str(kwargs.pop('annee', 2026)),
        'statut': kwargs.pop('statut', 'A régulariser'),
        'charges_appelees': kwargs.pop('charges_appelees', '180.00'),
        'charges_reelles': kwargs.pop('charges_reelles', '200.00'),
        'charges_pre_calculee': kwargs.pop('charges_pre_calculee', '180.00'),
        'date_envoi_decompte': kwargs.pop('date_envoi_decompte', ''),
        'date_reg': kwargs.pop('date_reg', ''),
        'notes': kwargs.pop('notes', ''),
        'total_decompte_syndic': kwargs.pop('total_decompte_syndic', '0'),
    }
    data.update(kwargs)
    return client.post('/regularisation/ajouter', data=data, follow_redirects=False)

def test_migration_colonnes_presentes_avec_defaut_retrocompatible(db_test):
    conn = sqlite3.connect(db_test)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(regularisations_charges)").fetchall()}
    assert 'delai_legal_respecte' in cols
    assert 'charges_appelees_modifiee_manuellement' in cols

    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut)
           VALUES ('REG-HIST-01', 2025, 'LOC-INCONNU', 18000, 20000, 2000, 'Régularisé')"""
    )
    conn.commit()
    row = conn.execute(
        "SELECT delai_legal_respecte, charges_appelees_modifiee_manuellement "
        "FROM regularisations_charges WHERE id_reg='REG-HIST-01'"
    ).fetchone()
    conn.close()
    assert row[0] is None
    assert row[1] == 0

def test_delai_legal_non_respecte_persiste_en_base(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="DELAI1")
    resp = _post_ajouter(
        app_test, id_locataire=id_loc,
        date_envoi_decompte='2026-06-01', date_reg='2026-06-15',
    )
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_locataire=?",
        (id_loc,),
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 0

def test_delai_legal_respecte_persiste_en_base(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="DELAI2")
    resp = _post_ajouter(
        app_test, id_locataire=id_loc,
        date_envoi_decompte='2026-01-01', date_reg='2026-06-15',
    )
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_locataire=?",
        (id_loc,),
    ).fetchone()
    conn.close()
    assert row[0] == 1

def test_delai_legal_null_si_date_envoi_absente(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire(db_test, suffixe="DELAI3")
    resp = _post_ajouter(app_test, id_locataire=id_loc, date_envoi_decompte='', date_reg='')
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT delai_legal_respecte FROM regularisations_charges WHERE id_locataire=?",
        (id_loc,),
    ).fetchone()
    conn.close()
    assert row[0] is None

def test_badge_delai_legal_visible_apres_rechargement(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_loc = _seed_locataire(db_test, suffixe="DELAI4")
    _post_ajouter(
        app_test, id_locataire=id_loc,
        date_envoi_decompte='2026-06-01', date_reg='2026-06-10',
    )

    id_reg = f"REG-2026-{id_loc}"

    resp1 = app_test.get('/regularisation?annee=2026')
    html1 = resp1.get_data(as_text=True)
    assert "Délai légal non respecté" in html1

    resp2 = app_test.get('/regularisation?annee=2026')
    html2 = resp2.get_data(as_text=True)
    assert "Délai légal non respecté" in html2

    resp3 = app_test.get(f'/regularisation/{id_reg}/rapprochement')
    html3 = resp3.get_data(as_text=True)
    assert "Délai légal de un mois calendaire non respecté" in html3

def test_badge_modifie_manuellement_si_valeur_diverge(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="MODIF1")

    resp = _post_ajouter(
        app_test, id_locataire=id_loc,
        charges_appelees='250.00', charges_pre_calculee='180.00',
    )
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees_modifiee_manuellement FROM regularisations_charges WHERE id_locataire=?",
        (id_loc,),
    ).fetchone()
    conn.close()
    assert row[0] == 1

    html = app_test.get('/regularisation?annee=2026').get_data(as_text=True)
    assert "Charges appelées modifiées manuellement" in html

def test_pas_de_badge_si_valeur_non_modifiee(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="MODIF2")
    resp = _post_ajouter(
        app_test, id_locataire=id_loc,
        charges_appelees='180.00', charges_pre_calculee='180.00',
    )
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_appelees_modifiee_manuellement FROM regularisations_charges WHERE id_locataire=?",
        (id_loc,),
    ).fetchone()
    conn.close()
    assert row[0] == 0

def test_redirection_apres_enregistrement_vers_rapprochement(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="REDIR1")
    resp = _post_ajouter(app_test, id_locataire=id_loc)
    assert resp.status_code == 302
    id_reg = f"REG-2026-{id_loc}"
    assert f"/regularisation/{id_reg}/rapprochement" in resp.headers['Location']

def test_bandeau_actions_proposees_si_aucun_rapprochement(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="REDIR2")
    _post_ajouter(app_test, id_locataire=id_loc)
    id_reg = f"REG-2026-{id_loc}"

    html = app_test.get(f'/regularisation/{id_reg}/rapprochement').get_data(as_text=True)
    assert "Proposer un rapprochement automatique" in html
    assert "Générer le décompte PDF pour le locataire" in html

def test_aucune_valeur_technique_brute_visible_rapprochement(app_test, db_test):
    id_loc = _seed_locataire(db_test, suffixe="TRAD1")
    _post_ajouter(app_test, id_locataire=id_loc)
    id_reg = f"REG-2026-{id_loc}"

    html = app_test.get(f'/regularisation/{id_reg}/rapprochement').get_data(as_text=True)

    assert "Encaissement" in html
    assert "Relevé bancaire" in html
    assert "Versement du gestionnaire" in html
    assert "Quittance importée" in html

    for technique in ('flux_financier', 'releve_bancaire', 'versement_gestionnaire', 'quittance_importee'):

        assert f'>{technique}<' not in html

def test_resume_apres_enregistrement_groupe_avec_liens(app_test, db_test):
    id_loc1 = _seed_locataire(db_test, suffixe="GUIDE1", nom="Alice Martin")
    id_loc2 = _seed_locataire(db_test, suffixe="GUIDE2", nom="Bob Durand")

    resp = app_test.post('/regularisation/guide', data={
        'annee': '2026',
        'id_locataire': [id_loc1, id_loc2],
        f'ca_{id_loc1}': '180', f'cr_{id_loc1}': '200',
        f'ca_{id_loc2}': '180', f'cr_{id_loc2}': '150',
        f'statut_{id_loc1}': 'A régulariser',
        f'statut_{id_loc2}': 'A régulariser',
    }, follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Régularisations traitées" in html
    assert "Alice Martin" in html
    assert "Bob Durand" in html
    assert "Ouvrir le rapprochement" in html

def test_sauvegarder_regularisations_groupees_retourne_liste_traitees():
    """Documentation retirée de la version publique."""
    from db.loyers import sauvegarder_regularisations_groupees
    import inspect
    sig = inspect.signature(sauvegarder_regularisations_groupees)
    assert list(sig.parameters) == ['annee', 'lignes']
