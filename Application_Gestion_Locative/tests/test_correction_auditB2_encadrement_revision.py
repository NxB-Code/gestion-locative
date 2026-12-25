"""Documentation retirée de la version publique."""
import uuid
import sqlite3

def _preparer_bien_locataire(db_path, *, id_bien, id_loc, loyer_reference,
                             loyer_reference_majore, trimestre_ref=''):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) "
        "VALUES ('soc_enc', 'SCI Encadrement')"
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, type_lot, regime_location,
             loyer_hc_base, charges_base, surface_m2, archive,
             zone_tendue, loyer_reference, loyer_reference_majore, complement_loyer)
        VALUES (?, 'soc_enc', '1 rue Encadrement, 75020 Paris', 'Appartement', 'Vide',
                75000, 5000, 40.0, 0,
                1, ?, ?, 0)
        """,
        (id_bien, loyer_reference, loyer_reference_majore),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, statut_locataire,
             loyer_hc_bail, loyer_hc_indexe, trimestre_irl_ref)
        VALUES (?, 'Durand Encadrement', ?,
                '2024-02-01', 'Actif',
                75000, 75000, ?)
        """,
        (id_loc, id_bien, trimestre_ref),
    )
    conn.commit()
    conn.close()

def _loyer_indexe(db_path, id_loc):
    conn = sqlite3.connect(db_path)
    val = conn.execute(
        "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?", (id_loc,)
    ).fetchone()[0]
    conn.close()
    return val

def test_revision_manuelle_depassement_bloque_sans_confirmation(db_test, app_test):
    """Documentation retirée de la version publique."""
    _preparer_bien_locataire(db_test, id_bien='bien_enc1', id_loc='loc_enc1',
                             loyer_reference=70000, loyer_reference_majore=80000)

    reponse = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
        'id_locataire': 'loc_enc1',
        'nouveau_loyer': '850.00',
        'soumission_revision': 'a' * 32,
        'date_revision': '2026-06-11',
    })
    assert reponse.status_code == 200
    texte = reponse.get_data(as_text=True)
    assert 'dépasse le plafond' in texte
    assert '850.00' in texte and '800.00' in texte and '50.00' in texte
    assert '85000.00' not in texte
    assert _loyer_indexe(db_test, 'loc_enc1') == 75000

def test_revision_manuelle_depassement_applique_avec_confirmation(db_test, app_test):
    """Documentation retirée de la version publique."""
    _preparer_bien_locataire(db_test, id_bien='bien_enc2', id_loc='loc_enc2',
                             loyer_reference=70000, loyer_reference_majore=80000)

    reponse = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
        'id_locataire': 'loc_enc2',
        'nouveau_loyer': '850.00',
        'soumission_revision': 'a' * 32,
        'date_revision': '2026-06-11',
        'confirme_depassement': '1',
    })
    assert reponse.status_code == 302
    assert _loyer_indexe(db_test, 'loc_enc2') == 85000

def test_revision_manuelle_sous_plafond_passe_sans_friction(db_test, app_test):
    """Documentation retirée de la version publique."""
    _preparer_bien_locataire(db_test, id_bien='bien_enc3', id_loc='loc_enc3',
                             loyer_reference=70000, loyer_reference_majore=80000)

    reponse = app_test.post('/revision/manuelle', data={'soumission_revision': uuid.uuid4().hex, 
        'id_locataire': 'loc_enc3',
        'nouveau_loyer': '790.00',
        'soumission_revision': 'b' * 32,
        'date_revision': '2026-06-11',
    })
    assert reponse.status_code == 302
    assert _loyer_indexe(db_test, 'loc_enc3') == 79000

def test_zone_tendue_sans_reference_pose_le_drapeau(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM indices_irl")
    conn.executemany(
        "INSERT INTO indices_irl (cle, type_indice, trimestre, annee, valeur) "
        "VALUES (?, 'IRL', ?, ?, ?)",
        [("IRL-T3-2024", "T3", 2024, 142.06),
         ("IRL-T3-2025", "T3", 2025, 146.80)],
    )
    conn.commit()
    conn.close()

    _preparer_bien_locataire(db_test, id_bien='bien_sans_ref', id_loc='loc_sans_ref',
                             loyer_reference=0, loyer_reference_majore=0,
                             trimestre_ref='T3-2024')
    _preparer_bien_locataire(db_test, id_bien='bien_avec_ref', id_loc='loc_avec_ref',
                             loyer_reference=70000, loyer_reference_majore=80000,
                             trimestre_ref='T3-2024')

    from db.loyers import get_revision_locataires
    par_id = {r['id_locataire']: r for r in get_revision_locataires()}

    sans_ref = par_id['loc_sans_ref']
    assert sans_ref['nouveau_loyer'] is None
    assert 'clause' in sans_ref['irl_motif']
    assert sans_ref['encadrement_non_controle'] is True

    avec_ref = par_id['loc_avec_ref']
    assert avec_ref['encadrement_non_controle'] is False
