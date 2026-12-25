"""Documentation retirée de la version publique."""
import sqlite3

import pytest

ANNEE_TEST = 2019
ID_SOCIETE = "SOC-CONV"
ID_BIEN = "BIEN-CONV"
ID_LOCATAIRE = "LOC-CONV"

def _seed_base(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, ?, 0)",
        (ID_SOCIETE, "SCI Conversions Test"),
    )
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, statut_bien, archive)
           VALUES (?, ?, '9 rue des Conversions', 70000, 6000, 45.0, 'Loué', 0)""",
        (ID_BIEN, ID_SOCIETE),
    )
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, solde_report, charges_actuelles)
           VALUES (?, 'Conv Testeur', ?, ?, '', 'Actif', 70000, 6000, 70000,
                   70000, 0, 6000)""",
        (ID_LOCATAIRE, ID_BIEN, f"{ANNEE_TEST}-01-01"),
    )
    conn.commit()
    conn.close()

def _seed_flux_trimestre(db_path, annee=ANNEE_TEST, mois=("01", "02", "03")):
    conn = sqlite3.connect(db_path)
    for i, m in enumerate(mois):
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement)
               VALUES (?, ?, ?, 70000, 6000, 76000, 76000, 'Soldé')""",
            (f"TX-CONV-{i:02d}", f"{annee}-{m}", ID_LOCATAIRE),
        )
    conn.commit()
    conn.close()

def _seed_syndic(db_path, id_syndic="SYN-CONV"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO syndics (id_syndic, nom, statut) VALUES (?, ?, 'Actif')",
        (id_syndic, "Syndic Conversions Test"),
    )
    conn.commit()
    conn.close()

def _count(db_path, table, where="1=1", params=()):
    conn = sqlite3.connect(db_path)
    n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params).fetchone()[0]
    conn.close()
    return n

def test_f1_gestionnaires_page_non_numerique_ne_plante_pas(app_test):
    reponse = app_test.get("/gestionnaires?page=abc")
    assert reponse.status_code == 200, (
        "GET /gestionnaires?page=abc doit répondre 200 — page non numérique "
        "doit retomber sur la page 1, pas planter sur int('abc')."
    )

def test_f1_gestionnaires_page_zero_ou_negative_non_regression(app_test):
    """Documentation retirée de la version publique."""
    for page in ("0", "-1"):
        reponse = app_test.get(f"/gestionnaires?page={page}")
        assert reponse.status_code == 200

def test_f2_syndics_page_non_numerique_ne_plante_pas(app_test):
    reponse = app_test.get("/syndics?page=abc")
    assert reponse.status_code == 200, (
        "GET /syndics?page=abc doit répondre 200 — même défaut que F1."
    )

def test_f2_syndics_page_zero_ou_negative_non_regression(app_test):
    for page in ("0", "-1"):
        reponse = app_test.get(f"/syndics?page={page}")
        assert reponse.status_code == 200

def test_f3_regularisation_liste_annee_illisible_branche_simple(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.get("/regularisation?annee=abcd")
    assert reponse.status_code == 200, (
        "GET /regularisation?annee=abcd doit répondre 200 (branche get_regularisations)."
    )

def test_f3_regularisation_liste_annee_illisible_branche_syndic(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_syndic(db_test, "SYN-CONV")
    reponse = app_test.get("/regularisation?annee=abcd&id_syndic=SYN-CONV")
    assert reponse.status_code == 200, (
        "GET /regularisation?annee=abcd&id_syndic=<id> doit répondre 200 "
        "(branche get_regularisations_etendues, l'AUTRE branche du if)."
    )

def test_f4_quittance_trimestrielle_trimestre_illisible_rend_404(app_test, db_test):
    _seed_base(db_test)
    reponse = app_test.get(f"/quittances/trimestrielle/{ID_LOCATAIRE}?trimestre=T1")
    assert reponse.status_code == 404, (
        "trimestre=T1 doit produire un 404 (repli sur 0, hors bornes 1-4, "
        "abort(404) déjà présent) — jamais un 500 ni une quittance du mauvais trimestre."
    )

def test_f4_quittance_trimestrielle_pdf_trimestre_illisible_rend_404(app_test, db_test):
    _seed_base(db_test)
    reponse = app_test.get(f"/quittances/trimestrielle/{ID_LOCATAIRE}/pdf?trimestre=T1")
    assert reponse.status_code == 404, (
        "Même défaut, variante PDF. Nécessite un moteur PDF installé (xhtml2pdf "
        "confirmé présent dans cet environnement) pour atteindre la ligne fautive "
        "— sinon la route redirige avant de l'atteindre."
    )

def test_f4_quittance_trimestrielle_sans_parametre_non_regression(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    _seed_flux_trimestre(db_test)
    reponse = app_test.get(f"/quittances/trimestrielle/{ID_LOCATAIRE}?annee={ANNEE_TEST}")
    assert reponse.status_code == 200

    html = reponse.get_data(as_text=True)
    assert " du 1T19" in html
    assert "Du 1er janvier au 31 mars 2019" in html

def test_f5_guide_post_annee_illisible_ne_plante_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post("/regularisation/guide", data={"annee": "abc"})
    assert reponse.status_code == 200, (
        "POST /regularisation/guide avec annee=abc doit répondre 200 — "
        "safe_int replie sur l'année déjà validée (jamais 0, qui casserait "
        "la clé d'écriture id_reg)."
    )

def test_f6_guide_post_ca_illisible_ne_plante_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "abc",
            f"cr_{ID_LOCATAIRE}": "60.00",
        },
    )
    assert reponse.status_code == 200, (
        "ca_<id>=abc doit répondre 200 — _centimes_appelees ne lève pas."
    )

    assert _count(
        db_test, "regularisations_charges",
        "id_locataire=?", (ID_LOCATAIRE,)
    ) == 0, "un montant appelé illisible ne doit RIEN enregistrer."

def test_f7a_guide_post_cr_format_francais_ne_plante_pas_et_stocke_centimes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "6000",
            f"cr_{ID_LOCATAIRE}": "1350,50",
        },
    )
    assert reponse.status_code == 200, (
        "cr_<id>=1350,50 (format français) doit répondre 200 — le garde "
        "(ligne ~1019) doit tolérer le même format que l'enregistrement "
        "(ligne ~1072)."
    )
    assert _count(
        db_test, "regularisations_charges",
        "id_locataire=? AND charges_reelles=135050", (ID_LOCATAIRE,)
    ) == 1, "la saisie « 1350,50 » doit être enregistrée à 135050 centimes."

def test_f7b_guide_post_cr_0_004_desormais_bloque(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_base(db_test)
    reponse = app_test.post(
        "/regularisation/guide",
        data={
            "id_locataire": [ID_LOCATAIRE],
            f"ca_{ID_LOCATAIRE}": "6000",
            f"cr_{ID_LOCATAIRE}": "0.004",
        },
    )
    assert reponse.status_code == 200
    assert _count(
        db_test, "regularisations_charges", "id_locataire=?", (ID_LOCATAIRE,)
    ) == 0, (
        "0,004 € appelé avec charges_appelees > 0 et non confirmé doit être "
        "BLOQUÉ : aucune ligne ne doit être créée en base."
    )
    corps = reponse.get_data(as_text=True)

    assert "inexploitable" in corps.lower(), (
        "le message de refus explicite doit être visible."
    )

def _seed_edl(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO etats_lieux
               (id_locataire, id_bien, type_edl, date_edl, statut)
           VALUES (?, ?, 'Entree', ?, 'Brouillon')""",
        (ID_LOCATAIRE, ID_BIEN, f"{ANNEE_TEST}-01-01"),
    )
    conn.commit()
    id_edl = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return id_edl

def test_f8_edl_nb_cles_illisible_ne_plante_pas(app_test, db_test):
    _seed_base(db_test)
    id_edl = _seed_edl(db_test)
    reponse = app_test.post(
        f"/edl/{id_edl}",
        data={"nb_cles": "abc", "compteur_eau": "", "compteur_elec": "", "compteur_gaz": "", "observations": ""},
    )
    assert reponse.status_code in (200, 302), (
        "POST /edl/<id> avec nb_cles=abc ne doit pas planter (int('abc') "
        "lève actuellement)."
    )
    assert _count(db_test, "etats_lieux", "id_edl=? AND nb_jeux_cles=0", (id_edl,)) == 1, (
        "nb_jeux_cles doit valoir 0 (repli safe_int), pas planter."
    )

def test_f9_biens_ajouter_taux_tva_illisible_refuse_sans_planter_ni_rien_enregistrer(app_test, db_test):
    """Documentation retirée de la version publique."""
    from html import unescape
    from db.tva_loyers import MESSAGE_TAUX_SAISI_INVALIDE
    _seed_base(db_test)
    reponse = app_test.post(
        "/biens/ajouter",
        data={
            "id_bien": "BIEN-TVA-AJOUT",
            "id_societe": ID_SOCIETE,
            "adresse_numero_rue": "1 rue TVA",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "taux_tva": "abc",
        },
        follow_redirects=True,
    )
    assert reponse.status_code == 200, (
        "POST /biens/ajouter avec taux_tva=abc doit répondre 200 (refus propre, pas d'erreur 500)."
    )
    assert MESSAGE_TAUX_SAISI_INVALIDE in unescape(reponse.get_data(as_text=True)), (
        "le message accordé « Taux de TVA invalide… Rien n'a été enregistré. » doit être affiché."
    )
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT taux_tva FROM biens WHERE id_bien=?", ("BIEN-TVA-AJOUT",)
    ).fetchone()
    conn.close()
    assert row is None, "le bien ne doit PAS être créé : taux illisible refusé, rien enregistré."

def test_f9_biens_modifier_taux_tva_illisible_refuse_sans_planter_ni_rien_enregistrer(app_test, db_test):
    """Documentation retirée de la version publique."""
    from html import unescape
    from db.tva_loyers import MESSAGE_TAUX_SAISI_INVALIDE
    _seed_base(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, adresse_numero_rue,
             adresse_code_postal, adresse_ville, type_lot, regime_location,
             surface_m2, loyer_hc_base, charges_base, archive, zone_tendue, taux_tva)
           VALUES ('BIEN-TVA-MOD', ?, '2 rue TVA, 75020 Paris', '2 rue TVA',
                   '75020', 'Paris', 'Appartement', 'Vide', 30.0, 0, 0, 0, 0, 10.0)""",
        (ID_SOCIETE,),
    )
    conn.commit()
    conn.close()

    reponse = app_test.post(
        "/biens/BIEN-TVA-MOD/modifier",
        data={
            "id_societe": ID_SOCIETE,
            "adresse_numero_rue": "2 rue TVA",
            "adresse_code_postal": "75020",
            "adresse_ville": "Paris",
            "type_lot": "Appartement",
            "regime_location": "Vide",
            "statut_bien": "Loué",
            "indice_revision": "IRL",
            "taux_tva": "abc",
        },
        follow_redirects=True,
    )
    assert reponse.status_code == 200, (
        "POST /biens/<id>/modifier avec taux_tva=abc doit répondre 200 (refus propre, pas d'erreur 500)."
    )
    assert MESSAGE_TAUX_SAISI_INVALIDE in unescape(reponse.get_data(as_text=True)), (
        "le message accordé « Taux de TVA invalide… Rien n'a été enregistré. » doit être affiché."
    )
    conn = sqlite3.connect(db_test)
    row = conn.execute(
        "SELECT taux_tva FROM biens WHERE id_bien='BIEN-TVA-MOD'"
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 10.0, "le taux d'origine (10.0) doit être conservé : taux illisible refusé, rien enregistré."
