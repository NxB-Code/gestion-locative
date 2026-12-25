"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

def _seed_societe(conn, id_societe='soc_r04', nom='SCI R04 Test', regime='IR'):
    conn.execute(
        """INSERT OR IGNORE INTO societes
               (id_societe, nom_societe, regime_fiscal, archive)
           VALUES (?, ?, ?, 0)""",
        (id_societe, nom, regime),
    )

def _seed_bien(conn, id_bien, id_societe):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, archive)
           VALUES (?, ?, ?, 70000, 6000, 40.0, 0)""",
        (id_bien, id_societe, f"1 rue {id_bien}"),
    )

def _seed_locataire(conn, id_locataire, id_bien, statut='Actif',
                     loyer_hc_bail=70000, charges_bail=6000, depot_garantie=70000):
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles, email_contact)
           VALUES (?, 'Martin Durand', ?, '2025-01-01', '2028-12-31', ?,
                   ?, ?, ?, ?, 0, ?, 'martin.durand@example.test')""",
        (id_locataire, id_bien, statut, loyer_hc_bail, charges_bail,
         depot_garantie, loyer_hc_bail, charges_bail),
    )

def _seed_2072(conn, pct_associe1, pct_associe2=None, annee=2025):
    _seed_societe(conn, 'soc_2072', 'SCI 2072 Test', 'IR')

    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    _seed_bien(conn, 'bien_2072', 'soc_2072')
    conn.execute(
        """INSERT OR IGNORE INTO associes
               (id_associe, id_societe, nom_complet, pourcentage, statut)
           VALUES ('assoc_1', 'soc_2072', 'Associe Un', ?, 'Actif')""",
        (pct_associe1,),
    )
    if pct_associe2 is not None:
        conn.execute(
            """INSERT OR IGNORE INTO associes
                   (id_associe, id_societe, nom_complet, pourcentage, statut)
               VALUES ('assoc_2', 'soc_2072', 'Associe Deux', ?, 'Actif')""",
            (pct_associe2,),
        )

    conn.execute(
        """INSERT OR IGNORE INTO flux_financiers
               (id_transaction, id_locataire, mois_facturation,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, statut_paiement, archive)
           VALUES ('flux_2072', NULL, ?, 70000, 6000, 76000, 76000, 'Payé', 0)""",
        (f"{annee}-06",),
    )

def test_acte1_bouton_attestation_desactive_si_parts_incoherentes(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_2072(conn, pct_associe1=60)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/soc_2072?annee=2025')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Corriger la répartition' in html
    assert 'fiscal/2072/soc_2072/attestation/assoc_1' not in html

def test_acte1_bouton_attestation_actif_si_parts_100(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_2072(conn, pct_associe1=60, pct_associe2=40)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/soc_2072?annee=2025')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Corriger la répartition' not in html
    assert 'fiscal/2072/soc_2072/attestation/assoc_1' in html
    assert 'fiscal/2072/soc_2072/attestation/assoc_2' in html

def test_acte1_acces_direct_url_attestation_bloque_si_parts_incoherentes(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_2072(conn, pct_associe1=60)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/soc_2072/attestation/assoc_1?annee=2025', follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'incohérente' in html or 'ATTESTATION DE QUOTE-PART' not in html

def test_acte1_acces_direct_url_attestation_ok_si_parts_100(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_2072(conn, pct_associe1=60, pct_associe2=40)
    conn.commit()
    conn.close()

    resp = app_test.get('/fiscal/2072/soc_2072/attestation/assoc_1?annee=2025')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'ATTESTATION DE QUOTE-PART' in html
    assert 'répartition des parts incohérente' not in html

def test_acte2_modal_confirmation_present_dans_le_formulaire(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_dg')
    _seed_bien(conn, 'bien_dg', 'soc_dg')
    _seed_locataire(conn, 'loc_dg', 'bien_dg')
    conn.commit()
    conn.close()

    resp = app_test.get('/dg/loc_dg')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'modalConfirmerRestitutionDG' in html
    assert 'confirmation_restitution_dg' in html

def test_acte2_controles_serveur_existants_preserves_montant_superieur_au_dg(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_dg2')
    _seed_bien(conn, 'bien_dg2', 'soc_dg2')
    _seed_locataire(conn, 'loc_dg2', 'bien_dg2', depot_garantie=70000)
    conn.commit()
    conn.close()

    resp = app_test.post('/dg/loc_dg2', data={
        'montant_dg': '700.00',
        'deductions': '0',
        'date_restitution': '2026-07-02',
        'statut': 'En cours',
        'date_remise_cles': '2026-06-01',
    })

    assert resp.status_code in (200, 302)

def test_acte2_controle_serveur_date_remise_cles_obligatoire_preserve(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_dg3')
    _seed_bien(conn, 'bien_dg3', 'soc_dg3')
    _seed_locataire(conn, 'loc_dg3', 'bien_dg3')
    conn.commit()
    conn.close()

    resp = app_test.post('/dg/loc_dg3', data={
        'montant_dg': '700.00',
        'deductions': '0',
        'date_restitution': '2026-07-02',
        'statut': 'Restitué',
        'date_remise_cles': '',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'date de remise des clés est obligatoire' in html

def _seed_locataire_avec_bail(conn, id_locataire, id_bien, statut_bail='Signé',
                               loyer_hc_bail=70000, charges_bail=6000):
    _seed_locataire(conn, id_locataire, id_bien, loyer_hc_bail=loyer_hc_bail, charges_bail=charges_bail)
    conn.execute(
        """INSERT INTO baux (id_locataire, version, type_bail, statut,
                              date_debut, date_fin, loyer_hc_bail, charges_bail)
           VALUES (?, 1, 'Nouveau', ?, '2025-01-01', '2028-12-31', ?, ?)""",
        (id_locataire, statut_bail, loyer_hc_bail, charges_bail),
    )

def _payload_locataire_modif(id_bien, loyer_hc_bail, charges_bail, **extra):
    data = {
        'identite_complete': 'Martin Durand',
        'id_bien_affecte': id_bien,
        'date_entree_bail': '2025-01-01',
        'date_expiration_bail': '2028-12-31',
        'loyer_hc_bail': loyer_hc_bail,
        'charges_bail': charges_bail,
        'nb_mois_dg': '1',
        'modifier_depot_garantie': '1',
        'type_charges': 'Provision',
        'statut_locataire': 'Actif',
        'renouvellement_tacite': '1',
    }
    data.update(extra)
    return data

def _confirmer_dg_locataire(client, url, payload, montant_attendu):
    """Documentation retirée de la version publique."""
    response = client.post(url, data=payload, follow_redirects=False)
    assert response.status_code == 200
    confirmation = BeautifulSoup(response.get_data(as_text=True), "html.parser").select_one("[data-confirmation-dg]")
    assert confirmation is not None and confirmation["data-dg-apres"] == str(montant_attendu)
    jeton = confirmation.select_one('input[name="confirmation_dg_jeton"]')["value"]
    assert jeton
    response = client.post(
        url,
        data={**payload, "confirmer_changement_dg": "1", "confirmation_dg_jeton": jeton},
        follow_redirects=False,
    )
    assert response.status_code == 302
    return client.get(response.headers["Location"], follow_redirects=True)

def test_acte3_journal_distinct_si_confirmation_bail_signe(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_bail')
    _seed_bien(conn, 'bien_bail', 'soc_bail')
    _seed_locataire_avec_bail(conn, 'loc_bail', 'bien_bail', 'Signé', 70000, 6000)
    conn.commit()
    conn.close()

    payload = _payload_locataire_modif('bien_bail', '800.00', '60.00',
                                        confirmation_bail_signe='1')
    resp = _confirmer_dg_locataire(app_test, '/locataires/loc_bail/modifier', payload, 80000)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    bail = conn.execute(
        "SELECT loyer_hc_bail, charges_bail, statut FROM baux WHERE id_locataire=?",
        ('loc_bail',),
    ).fetchone()
    journal = conn.execute(
        "SELECT * FROM journal_audit WHERE entite_type='bail' AND entite_id=?",
        ('loc_bail',),
    ).fetchall()
    conn.close()

    assert bail['loyer_hc_bail'] == 80000
    assert bail['charges_bail'] == 6000
    assert len(journal) == 1
    assert 'Signé/Importé' in journal[0]['description']

def test_acte3_pas_de_journal_distinct_sans_flag_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_bail2')
    _seed_bien(conn, 'bien_bail2', 'soc_bail2')
    _seed_locataire_avec_bail(conn, 'loc_bail2', 'bien_bail2', 'Signé', 70000, 6000)
    conn.commit()
    conn.close()

    payload = _payload_locataire_modif('bien_bail2', '900.00', '6.00')
    resp = _confirmer_dg_locataire(app_test, '/locataires/loc_bail2/modifier', payload, 90000)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    bail = conn.execute(
        "SELECT loyer_hc_bail FROM baux WHERE id_locataire=?", ('loc_bail2',),
    ).fetchone()
    journal_bail = conn.execute(
        "SELECT * FROM journal_audit WHERE entite_type='bail' AND entite_id=?",
        ('loc_bail2',),
    ).fetchall()
    conn.close()

    assert bail['loyer_hc_bail'] == 90000
    assert len(journal_bail) == 0

def test_acte3_variable_bail_signe_ou_importe_exposee_au_template(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_bail3')
    _seed_bien(conn, 'bien_bail3', 'soc_bail3')
    _seed_locataire_avec_bail(conn, 'loc_bail3', 'bien_bail3', 'Signé', 70000, 6000)
    conn.commit()
    conn.close()

    resp = app_test.get('/locataires/loc_bail3/modifier')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'modalConfirmerBailSigne' in html
    assert 'confirmationBailSigne' in html

def test_acte3_pas_de_modal_si_bail_brouillon(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_bail4')
    _seed_bien(conn, 'bien_bail4', 'soc_bail4')
    _seed_locataire_avec_bail(conn, 'loc_bail4', 'bien_bail4', 'Brouillon', 70000, 6000)
    conn.commit()
    conn.close()

    resp = app_test.get('/locataires/loc_bail4/modifier')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'modalConfirmerBailSigne' not in html

def _creer_edl(app_test, db_test, id_bien='bien_edl', id_locataire='loc_edl'):
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_edl')
    _seed_bien(conn, id_bien, 'soc_edl')
    _seed_locataire(conn, id_locataire, id_bien)
    conn.commit()
    conn.close()

    resp = app_test.post(f'/bien/{id_bien}/edl/nouveau', data={
        'id_locataire': id_locataire,
        'date_edl': '2026-07-02',
        'realise_par': 'Le bailleur',
        'type_edl': 'Entree',
        'document_edl': (__import__('io').BytesIO(b'%PDF-1.4 test'), 'edl.pdf'),
    }, content_type='multipart/form-data', follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    edl = conn.execute(
        "SELECT id_edl FROM etats_lieux WHERE id_locataire=? ORDER BY id_edl DESC LIMIT 1",
        (id_locataire,),
    ).fetchone()
    conn.close()
    return edl['id_edl']

def test_acte4_validation_bloquee_avec_page_intermediaire_si_elements_manquants(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_edl = _creer_edl(app_test, db_test, 'bien_edl1', 'loc_edl1')

    resp = app_test.post(f'/edl/{id_edl}/valider', follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Valider quand même' in html
    assert 'non renseigné' in html.lower() or 'Non renseigné' in html

    conn = sqlite3.connect(db_test)
    statut = conn.execute("SELECT statut FROM etats_lieux WHERE id_edl=?", (id_edl,)).fetchone()[0]
    conn.close()
    assert statut == 'Brouillon'

def test_acte4_validation_forcee_valide_effectivement(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_edl = _creer_edl(app_test, db_test, 'bien_edl2', 'loc_edl2')

    resp = app_test.post(f'/edl/{id_edl}/valider', data={'force': '1'}, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    statut = conn.execute("SELECT statut FROM etats_lieux WHERE id_edl=?", (id_edl,)).fetchone()[0]
    conn.close()
    assert statut == 'Validé'

def test_acte4_validation_directe_si_tous_elements_renseignes(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_edl = _creer_edl(app_test, db_test, 'bien_edl3', 'loc_edl3')

    conn = sqlite3.connect(db_test)
    ids_elements = [r[0] for r in conn.execute(
        "SELECT e.id_element FROM edl_elements e JOIN edl_pieces p ON e.id_piece=p.id_piece WHERE p.id_edl=?",
        (id_edl,),
    ).fetchall()]
    conn.close()
    assert ids_elements, "Les pièces types doivent avoir été pré-remplies à la création"

    data = {f'etat_{eid}': 'Bon' for eid in ids_elements}
    resp = app_test.post(f'/edl/{id_edl}', data=data, follow_redirects=True)
    assert resp.status_code == 200

    resp = app_test.post(f'/edl/{id_edl}/valider', follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Valider quand même' not in html

    conn = sqlite3.connect(db_test)
    statut = conn.execute("SELECT statut FROM etats_lieux WHERE id_edl=?", (id_edl,)).fetchone()[0]
    conn.close()
    assert statut == 'Validé'

def test_acte5_ajout_travaux_defaut_200_si_taux_absent(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_trv')
    _seed_bien(conn, 'bien_trv1', 'soc_trv')
    conn.commit()
    conn.close()

    resp = app_test.post('/travaux/ajouter', data={
        'id_bien': 'bien_trv1',
        'description': 'Chaudière',
        'montant_ht': '1000.00',
        'montant_ttc': '1200.00',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT taux_tva, montant_ht, montant_ttc FROM travaux WHERE description='Chaudière'"
    ).fetchone()
    conn.close()
    assert row[0] == 200
    assert row[1] == 100000
    assert row[2] == 120000

def test_acte5_ajout_travaux_taux_reduit_persiste(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_trv2')
    _seed_bien(conn, 'bien_trv2', 'soc_trv2')
    conn.commit()
    conn.close()

    resp = app_test.post('/travaux/ajouter', data={
        'id_bien': 'bien_trv2',
        'description': 'Isolation combles',
        'montant_ht': '1000.00',
        'montant_ttc': '1055.00',
        'taux_tva': '55',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT taux_tva FROM travaux WHERE description='Isolation combles'"
    ).fetchone()
    conn.close()
    assert row[0] == 55

def test_acte5_taux_invalide_refuse_a_la_creation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_trv3')
    _seed_bien(conn, 'bien_trv3', 'soc_trv3')
    conn.commit()
    conn.close()

    resp = app_test.post('/travaux/ajouter', data={
        'id_bien': 'bien_trv3',
        'description': 'Travaux Taux Invalide',
        'montant_ht': '1000.00',
        'montant_ttc': '1200.00',
        'taux_tva': '999',
    }, follow_redirects=True)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    from html import unescape
    assert "« Taux de TVA » : la valeur « 999 » n'est pas proposée. Choisissez parmi : « 20 % (taux normal) »" in unescape(html), \
        "le refus doit nommer le champ, la valeur refusée et dire quoi choisir"
    assert 'Travaux Taux Invalide' in html, "le formulaire est réaffiché rempli"

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT taux_tva FROM travaux WHERE description='Travaux Taux Invalide'"
    ).fetchone()
    conn.close()
    assert row is None, "un taux inconnu est refusé : aucun travail n'est créé (plus de repli silencieux sur 200)"

def _ouvrir_contentieux(conn, id_locataire, id_bien, montant_actuel):
    _seed_locataire(conn, id_locataire, id_bien)
    conn.execute(
        """INSERT INTO contentieux (id_locataire, statut, montant_initial, montant_actuel)
           VALUES (?, 'Ouvert', ?, ?)""",
        (id_locataire, montant_actuel, montant_actuel),
    )

def test_acte6_motif_obligatoire_bloque_si_absent(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx1')
    _seed_bien(conn, 'bien_ctx1', 'soc_ctx1')
    _ouvrir_contentieux(conn, 'loc_ctx1', 'bien_ctx1', montant_actuel=0)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx1/clore', data={}, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'motif de clôture est obligatoire' in html

    conn = sqlite3.connect(db_test)
    statut = conn.execute(
        "SELECT statut FROM contentieux WHERE id_locataire=?", ('loc_ctx1',)
    ).fetchone()[0]
    conn.close()
    assert statut == 'Ouvert'

def test_acte6_solde_du_bloque_motif_non_autorise(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx2')
    _seed_bien(conn, 'bien_ctx2', 'soc_ctx2')
    _ouvrir_contentieux(conn, 'loc_ctx2', 'bien_ctx2', montant_actuel=85000)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx2/clore', data={
        'motif_cloture': 'Soldé',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Solde restant dû' in html

    conn = sqlite3.connect(db_test)
    statut = conn.execute(
        "SELECT statut FROM contentieux WHERE id_locataire=?", ('loc_ctx2',)
    ).fetchone()[0]
    conn.close()
    assert statut == 'Ouvert'

def test_acte6_abandon_creance_avec_solde_exige_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx3')
    _seed_bien(conn, 'bien_ctx3', 'soc_ctx3')
    _ouvrir_contentieux(conn, 'loc_ctx3', 'bien_ctx3', montant_actuel=85000)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx3/clore', data={
        'motif_cloture': 'Abandon de créance',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'Confirmation manquante' in html

    conn = sqlite3.connect(db_test)
    statut = conn.execute(
        "SELECT statut FROM contentieux WHERE id_locataire=?", ('loc_ctx3',)
    ).fetchone()[0]
    conn.close()
    assert statut == 'Ouvert'

def test_acte6_abandon_creance_confirme_cloture_effectivement(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx4')
    _seed_bien(conn, 'bien_ctx4', 'soc_ctx4')
    _ouvrir_contentieux(conn, 'loc_ctx4', 'bien_ctx4', montant_actuel=85000)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx4/clore', data={
        'motif_cloture': 'Abandon de créance',
        'confirmation_abandon_creance': '1',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT statut, motif_cloture FROM contentieux WHERE id_locataire=?", ('loc_ctx4',)
    ).fetchone()
    conn.close()
    assert row[0] == 'Clos'
    assert row[1] == 'Abandon de créance'

def test_acte6_solde_nul_cloture_directe_sans_blocage_supplementaire(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx5')
    _seed_bien(conn, 'bien_ctx5', 'soc_ctx5')
    _ouvrir_contentieux(conn, 'loc_ctx5', 'bien_ctx5', montant_actuel=0)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx5/clore', data={
        'motif_cloture': 'Soldé',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT statut, motif_cloture FROM contentieux WHERE id_locataire=?", ('loc_ctx5',)
    ).fetchone()
    conn.close()
    assert row[0] == 'Clos'
    assert row[1] == 'Soldé'

def test_acte6_erreur_saisie_autorise_cloture_avec_solde_sans_confirmation_supplementaire(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_ctx6')
    _seed_bien(conn, 'bien_ctx6', 'soc_ctx6')
    _ouvrir_contentieux(conn, 'loc_ctx6', 'bien_ctx6', montant_actuel=45000)
    conn.commit()
    conn.close()

    resp = app_test.post('/contentieux/loc_ctx6/clore', data={
        'motif_cloture': 'Erreur de saisie',
    }, follow_redirects=True)
    assert resp.status_code == 200

    conn = sqlite3.connect(db_test)
    statut = conn.execute(
        "SELECT statut FROM contentieux WHERE id_locataire=?", ('loc_ctx6',)
    ).fetchone()[0]
    conn.close()
    assert statut == 'Clos'

def test_acte7_modal_confirmation_present_pour_chaque_exercice(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_socle')
    conn.execute(
        """INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, compte_comptable, actif, archive)
           VALUES ('cpt_socle', 'soc_socle', 'Compte principal', '512000', 1, 0)"""
    )
    conn.execute(
        """INSERT INTO exercices_comptables
               (id_exercice, id_societe, libelle, date_debut, date_fin, statut, regime_fiscal, archive)
           VALUES ('exo_2026', 'soc_socle', 'Exercice 2026', '2026-01-01', '2026-12-31', 'ouvert', 'IR', 0)"""
    )
    conn.commit()
    conn.close()

    resp = app_test.get('/comptabilite/socle?id_societe=soc_socle')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'modalConfirmerExercice' in html
    assert 'exercice-form' in html
    assert 'data-libelle="Exercice 2026"' in html

def _seed_journal_ancien(conn, nb=3, jours=400):
    for i in range(nb):
        conn.execute(
            """INSERT INTO journal_audit (type_action, entite_type, entite_id, description, date_action)
               VALUES ('creation', 'locataire', ?, 'Ancien', datetime('now', ? || ' days', 'localtime'))""",
            (f'loc_ancien_{i}', f'-{jours}'),
        )

def test_acte8_apercu_json_renvoie_le_bon_nombre(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_journal_ancien(conn, nb=3, jours=400)
    conn.commit()
    conn.close()

    resp = app_test.get('/journal/purger/apercu?nb_jours=365')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['ok'] is True
    assert data['nb_entrees'] == 3

    conn = sqlite3.connect(db_test)
    total = conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    conn.close()
    assert total == 3

def test_acte8_purge_bloquee_sans_case_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_journal_ancien(conn, nb=2, jours=400)
    conn.commit()
    conn.close()

    resp = app_test.post('/journal/purger', data={'nb_jours': '365'}, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'case de confirmation' in html

    conn = sqlite3.connect(db_test)
    total = conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    conn.close()
    assert total == 2

def test_acte8_purge_effective_avec_case_confirmation(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _seed_journal_ancien(conn, nb=2, jours=400)
    conn.commit()
    conn.close()

    resp = app_test.post('/journal/purger', data={
        'nb_jours': '365',
        'confirmation_purge_journal': '1',
    }, follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'supprimée' in html

    conn = sqlite3.connect(db_test)
    total = conn.execute("SELECT COUNT(*) FROM journal_audit").fetchone()[0]
    conn.close()
    assert total == 0

def test_acte8_case_a_cocher_presente_dans_le_template(app_test, db_test):
    """Documentation retirée de la version publique."""
    resp = app_test.get('/journal')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'confirmationPurgeJournal' in html
    assert 'id="btnPurgerJournal"' in html
    assert 'disabled' in html
