"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from validators import ValidationError, valider_locataire

def _seed_societe_bien(db_path, id_societe, id_bien, adresse_complete):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Test QA-F3', 0)", (id_societe,),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, regime_location,
                loyer_hc_base, charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, ?, 'Vide', 70000, 6000, 42.0, 'Loué', 0)""",
        (id_bien, id_societe, adresse_complete),
    )
    conn.commit()
    conn.close()

def _seed_locataire_impaye(db_path, id_locataire, id_bien, montant_du_centimes=50000):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles, email_contact)
           VALUES (?, ?, ?, '2024-01-01', '2026-12-31', 'Actif',
                   70000, 6000, 70000, 70000, 0, 6000, 'test@example.com')""",
        (id_locataire, f'Locataire {id_locataire}', id_bien),
    )
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel,
                statut_paiement, archive)
           VALUES (?, '2026-01', ?, ?, 0, ?, 0, 'Impayé', 0)""",
        (f"flux_{id_locataire}", id_locataire, montant_du_centimes, montant_du_centimes),
    )
    conn.commit()
    conn.close()

def test_travaux_ajouter_avec_bien_adresse_null_repond_200(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe_bien(db_test, 'soc_qaf3_trv', 'BIEN-QAF3-NULL-TRV', None)

    resp = app_test.get('/travaux/ajouter')
    assert resp.status_code == 200
    assert b'BIEN-QAF3-NULL-TRV' in resp.data

def test_relances_liste_avec_bien_adresse_null_repond_200(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_societe_bien(db_test, 'soc_qaf3_rel', 'BIEN-QAF3-NULL-REL', None)
    _seed_locataire_impaye(db_test, 'LOC-QAF3-REL', 'BIEN-QAF3-NULL-REL')

    resp = app_test.get('/relances')
    assert resp.status_code == 200
    assert 'Locataire LOC-QAF3-REL'.encode('utf-8') in resp.data

def _seed_bien_pour_locataire(db_test, id_bien='BIEN-QAF3-LOC'):
    _seed_societe_bien(db_test, 'soc_qaf3_loc', id_bien, '1 rue QA-F3')
    return id_bien

_CHAMPS_MONTANTS_OMISSIBLES = (
    'loyer_hc_bail', 'charges_bail', 'depot_garantie', 'solde_report', 'charges_actuelles',
)

@pytest.mark.parametrize('champ_omis', _CHAMPS_MONTANTS_OMISSIBLES)
def test_locataires_ajouter_champ_montant_omis_ne_plante_pas(app_test, db_test, champ_omis):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien_pour_locataire(db_test)
    data = {
        'id_locataire': f'LOC-QAF3-{champ_omis.upper()[:8]}',
        'id_bien_affecte': id_bien,
        'identite_complete': 'Locataire QA-F3',
        'email_contact': 'pas-un-email',
        'statut_locataire': 'Actif',
        'type_charges': 'Provision',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'depot_garantie': '700',
        'solde_report': '0',
        'charges_actuelles': '650',
        'nb_mois_dg': '1',
    }
    del data[champ_omis]

    resp = app_test.post('/locataires/ajouter', data=data, follow_redirects=True)

    assert resp.status_code == 200
    assert "Format d&#39;email invalide" in resp.data.decode('utf-8', errors='replace') \
        or "Format d'email invalide" in resp.data.decode('utf-8', errors='replace')

def test_locataires_ajouter_charges_actuelles_string_non_vide_ne_plante_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_bien = _seed_bien_pour_locataire(db_test, id_bien='BIEN-QAF3-LOC2')
    data = {
        'id_locataire': 'LOC-QAF3-CHACT',
        'id_bien_affecte': id_bien,
        'identite_complete': 'Locataire QA-F3 bis',
        'email_contact': 'toujours-pas-un-email',
        'statut_locataire': 'Actif',
        'type_charges': 'Provision',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'charges_actuelles': '150.00',
        'nb_mois_dg': '1',
    }
    resp = app_test.post('/locataires/ajouter', data=data, follow_redirects=True)
    assert resp.status_code == 200

def test_valider_locataire_date_entree_seule_invalide_rejetee():
    """Documentation retirée de la version publique."""
    form = {
        'identite_complete': 'Jean Test',
        'id_locataire': 'LOC-F006-1',
        'id_bien_affecte': 'BIEN-X',
        'date_entree_bail': '2026-31-12',
        'date_expiration_bail': '',
    }
    with pytest.raises(ValidationError) as exc_info:
        valider_locataire(form, mode='creation')
    assert any('invalide' in e.lower() for e in exc_info.value.erreurs)

def test_valider_locataire_date_expiration_seule_invalide_rejetee():
    """Documentation retirée de la version publique."""
    form = {
        'identite_complete': 'Jean Test',
        'id_locataire': 'LOC-F006-2',
        'id_bien_affecte': 'BIEN-X',
        'date_entree_bail': '',
        'date_expiration_bail': '2026-31-12',
    }
    with pytest.raises(ValidationError) as exc_info:
        valider_locataire(form, mode='creation')
    assert any('invalide' in e.lower() for e in exc_info.value.erreurs)

def test_valider_locataire_deux_dates_valides_coherence_toujours_verifiee():
    """Documentation retirée de la version publique."""
    form = {
        'identite_complete': 'Jean Test',
        'id_locataire': 'LOC-F006-3',
        'id_bien_affecte': 'BIEN-X',
        'date_entree_bail': '2026-06-01',
        'date_expiration_bail': '2026-01-01',
    }
    with pytest.raises(ValidationError) as exc_info:
        valider_locataire(form, mode='creation')
    assert any('postérieure' in e for e in exc_info.value.erreurs)

def test_locataires_ajouter_identite_257_chars_tronquee_a_200(app_test, db_test):
    id_bien = _seed_bien_pour_locataire(db_test, id_bien='BIEN-QAF3-TRUNC')
    identite_longue = 'A' * 257

    resp = app_test.post('/locataires/ajouter', data={
        'id_locataire': 'LOC-QAF3-TRUNC',
        'id_bien_affecte': id_bien,
        'identite_complete': identite_longue,
        'statut_locataire': 'Actif',
        'type_charges': 'Provision',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'nb_mois_dg': '1',
    }, follow_redirects=False)

    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT identite_complete FROM locataires WHERE id_locataire=?",
        ('LOC-QAF3-TRUNC',),
    ).fetchone()
    conn.close()
    assert row is not None
    assert len(row[0]) == 200
    assert row[0] == 'A' * 200

def test_locataires_modifier_identite_257_chars_tronquee_a_200(app_test, db_test):
    id_bien = _seed_bien_pour_locataire(db_test, id_bien='BIEN-QAF3-TRUNC-MOD')
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg,
                loyer_hc_indexe)
           VALUES ('LOC-QAF3-TRUNC-MOD', 'Nom initial', ?,
                   '2026-01-01', '2029-01-01', 'Actif',
                   70000, 6000, 70000, 1, 70000)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    identite_longue = 'B' * 257
    resp = app_test.post('/locataires/LOC-QAF3-TRUNC-MOD/modifier', data={
        'id_bien_affecte': id_bien,
        'identite_complete': identite_longue,
        'date_entree_bail': '2026-01-01',
        'date_expiration_bail': '2029-01-01',
        'statut_locataire': 'Actif',
        'loyer_hc_bail': '700',
        'charges_bail': '60',
        'nb_mois_dg': '1',
    }, follow_redirects=False)

    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT identite_complete FROM locataires WHERE id_locataire=?",
        ('LOC-QAF3-TRUNC-MOD',),
    ).fetchone()
    conn.close()
    assert row is not None
    assert len(row[0]) == 200
    assert row[0] == 'B' * 200

def test_biens_ajouter_adresse_longue_tronquee_a_500(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) "
        "VALUES ('SOC-QAF3-BIEN', 'SCI Test QA-F3 Bien', 0)"
    )
    conn.commit()
    conn.close()

    numero_rue_long = 'C' * 600
    resp = app_test.post('/biens/ajouter', data={
        'id_bien': 'BIEN-QAF3-ADRLONG',
        'id_societe': 'SOC-QAF3-BIEN',
        'adresse_numero_rue': numero_rue_long,
        'type_lot': 'Appartement', 'regime_location': 'Vide', 'statut_bien': 'Loué',
    }, follow_redirects=False)

    assert resp.status_code == 302
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT adresse_complete FROM biens WHERE id_bien=?",
        ('BIEN-QAF3-ADRLONG',),
    ).fetchone()
    conn.close()
    assert row is not None
    assert len(row[0]) == 500
    assert row[0] == 'C' * 500

def test_bail_renouveler_id_bail_precedent_non_numerique_ne_plante_pas(app_test, db_test):
    id_bien = _seed_bien_pour_locataire(db_test, id_bien='BIEN-QAF3-BAIL')
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie, nb_mois_dg,
                loyer_hc_indexe)
           VALUES ('LOC-QAF3-BAIL', 'Locataire Bail', ?,
                   '2026-01-01', '2029-01-01', 'Actif',
                   70000, 6000, 70000, 1, 70000)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    resp = app_test.post(
        '/locataire/LOC-QAF3-BAIL/bail/renouveler',
        data={
            'id_bail_precedent': 'abc',
            'motif_renouvellement': 'Tacite',
            'date_debut': '2029-01-01',
            'date_fin': '2032-01-01',
            'loyer_hc_bail': '700',
            'charges_bail': '60',
            'depot_garantie_bail': '700',
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
