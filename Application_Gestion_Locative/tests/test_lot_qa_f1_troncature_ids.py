"""Documentation retirée de la version publique."""
import sqlite3

from db.loyers import generer_flux_mensuels

def _seed_locataire(db_path, id_bien, id_locataire, nom, id_societe="soc_qaf1"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI QA-F1 Test', 0)", (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '1 rue QA-F1', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, ?, ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (id_locataire, nom, id_bien),
    )
    conn.commit()
    conn.close()

def test_generer_flux_meme_prefixe_8_chars_cree_les_deux(db_test):
    """Documentation retirée de la version publique."""
    id1 = "TESTLOC1-ALPHA"
    id2 = "TESTLOC1-BETA"
    assert id1[:8] == id2[:8] == "TESTLOC1"

    _seed_locataire(db_test, "BIEN-QAF1-A", id1, "Locataire Alpha")
    _seed_locataire(db_test, "BIEN-QAF1-B", id2, "Locataire Beta")

    nb_crees, nb_existants, nb_bail_expire = generer_flux_mensuels("2026-08")
    assert nb_crees == 2
    assert nb_existants == 0
    assert nb_bail_expire == 0

    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT id_locataire, id_transaction FROM flux_financiers "
        "WHERE mois_facturation='2026-08' ORDER BY id_locataire"
    ).fetchall()
    conn.close()

    assert len(rows) == 2
    par_locataire = {r[0]: r[1] for r in rows}
    assert par_locataire[id1] == f"Q-2026-08-{id1}"
    assert par_locataire[id2] == f"Q-2026-08-{id2}"
    assert par_locataire[id1] != par_locataire[id2]

def test_generer_flux_conflit_residuel_ne_perd_pas_le_lot(db_test):
    """Documentation retirée de la version publique."""
    id1 = "CONFLIT-UN"
    id2 = "CONFLIT-DEUX"
    id3 = "CONFLIT-TROIS"
    for i, id_loc in enumerate((id1, id2, id3), start=1):
        _seed_locataire(db_test, f"BIEN-QAF1-C{i}", id_loc, f"Locataire {i}")

    mois = "2026-09"

    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement)
           VALUES (?, ?, 'AUTRE-LOC-FAKE', 70000, 6000, 76000, 0, 'En attente')""",
        (f"Q-{mois}-{id2}", mois),
    )
    conn.commit()
    conn.close()

    nb_crees, nb_existants, nb_bail_expire, ignores = generer_flux_mensuels(
        mois, avec_detail=True
    )

    assert nb_crees == 2
    assert len(ignores) == 1
    assert ignores[0]['id_locataire'] == id2
    assert ignores[0]['identite_complete'] == "Locataire 2"

    conn = sqlite3.connect(db_test)
    ids_crees = {
        r[0] for r in conn.execute(
            "SELECT id_locataire FROM flux_financiers "
            "WHERE mois_facturation=? AND id_locataire IN (?,?,?)",
            (mois, id1, id2, id3),
        ).fetchall()
    }
    conn.close()
    assert ids_crees == {id1, id3}

def _post_regularisation(client, **kwargs):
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

def test_regularisation_meme_prefixe_pas_de_croisement(app_test, db_test):
    """Documentation retirée de la version publique."""
    id1 = "PREFIX8X-UN"
    id2 = "PREFIX8X-DEUX"
    assert id1[:8] == id2[:8] == "PREFIX8X"

    _seed_locataire(db_test, "BIEN-QAF1-REG-A", id1, "Régul Un")
    _seed_locataire(db_test, "BIEN-QAF1-REG-B", id2, "Régul Deux")

    resp1 = _post_regularisation(
        app_test, id_locataire=id1, charges_appelees='180.00', charges_reelles='200.00'
    )
    assert resp1.status_code == 302

    resp2 = _post_regularisation(
        app_test, id_locataire=id2, charges_appelees='150.00', charges_reelles='170.00'
    )

    assert resp2.status_code == 302

    conn = sqlite3.connect(db_test)
    rows = conn.execute(
        "SELECT id_reg, id_locataire, charges_reelles FROM regularisations_charges "
        "WHERE id_locataire IN (?,?) ORDER BY id_locataire",
        (id1, id2),
    ).fetchall()
    conn.close()

    assert len(rows) == 2
    par_locataire = {r[1]: (r[0], r[2]) for r in rows}
    assert par_locataire[id1][0] == f"REG-2026-{id1}"
    assert par_locataire[id2][0] == f"REG-2026-{id2}"
    assert par_locataire[id1][0] != par_locataire[id2][0]
    assert par_locataire[id1][1] == 20000
    assert par_locataire[id2][1] == 17000

def test_regularisation_doublon_authentique_nomme_le_bon_locataire(app_test, db_test):
    """Documentation retirée de la version publique."""
    id1 = "PREFIX8Y-UN"
    _seed_locataire(db_test, "BIEN-QAF1-REG-C", id1, "Régul Solo")

    resp1 = _post_regularisation(
        app_test, id_locataire=id1, charges_appelees='180.00', charges_reelles='200.00'
    )
    assert resp1.status_code == 302

    resp2 = _post_regularisation(
        app_test, id_locataire=id1, charges_appelees='180.00', charges_reelles='999.00'
    )
    assert resp2.status_code == 200
    html2 = resp2.get_data(as_text=True)
    assert "existe déjà" in html2
    assert "un autre" not in html2.lower()

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT charges_reelles FROM regularisations_charges WHERE id_locataire=?",
        (id1,),
    ).fetchone()
    conn.close()
    assert row[0] == 20000

def test_regularisation_refus_ecrasement_croise(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_moi = "CROISE-MOI"
    id_autre = "CROISE-AUTRE-PROPRIETAIRE"
    _seed_locataire(db_test, "BIEN-QAF1-REG-D", id_moi, "Locataire Moi")
    _seed_locataire(db_test, "BIEN-QAF1-REG-E", id_autre, "Locataire Autre Proprietaire")

    id_reg_collision = f"REG-2026-{id_moi}"
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut)
           VALUES (?, 2026, ?, 15000, 16000, 1000, 'A régulariser')""",
        (id_reg_collision, id_autre),
    )
    conn.commit()
    conn.close()

    resp = _post_regularisation(
        app_test, id_locataire=id_moi, annee=2026,
        charges_appelees='180.00', charges_reelles='999.00',
        confirmer_ecrasement='1',
    )
    assert resp.status_code == 302

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT id_locataire, charges_reelles FROM regularisations_charges WHERE id_reg=?",
        (id_reg_collision,),
    ).fetchone()
    conn.close()

    assert row[0] == id_autre
    assert row[1] == 16000

def test_flux_ajouter_numero_quittance_non_tronque(app_test, db_test):
    """Documentation retirée de la version publique."""
    id1, id2 = 'QAF1-NUMQ-ALPHA', 'QAF1-NUMQ-BETA'
    assert id1[:8] == id2[:8]
    _seed_locataire(db_test, 'BIEN-NUMQ-1', id1, 'Martin NumQ Alpha')
    _seed_locataire(db_test, 'BIEN-NUMQ-2', id2, 'Martin NumQ Beta')
    for i, id_loc in enumerate([id1, id2], start=1):
        resp = app_test.post('/flux/ajouter', data={
            'id_transaction': 'FLUX-NUMQ-%d' % i,
            'mois_facturation': '2026-03',
            'id_locataire': id_loc,
            'loyer_hc_appele': '700', 'charges_appelees': '0',
            'total_encaisse_reel': '0', 'date_encaissement': '',
            'type_document': 'Quittance', 'notes_paiement': '',
        }, follow_redirects=True)
        assert resp.status_code == 200
    conn = sqlite3.connect(db_test)
    nums = [r[0] for r in conn.execute(
        "SELECT numero_quittance FROM flux_financiers "
        "WHERE id_transaction IN ('FLUX-NUMQ-1','FLUX-NUMQ-2') "
        "ORDER BY id_transaction").fetchall()]
    conn.close()
    assert len(nums) == 2
    assert nums[0] != nums[1]
    assert nums[0].endswith(id1) and nums[1].endswith(id2)
