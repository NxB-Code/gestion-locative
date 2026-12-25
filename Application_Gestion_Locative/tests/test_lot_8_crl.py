"""Documentation retirée de la version publique."""
import sqlite3

from db.fiscal import get_crl_societe

ANNEE = 2026

def _inserer_societe(conn, id_societe, regime="IS"):
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal) "
        "VALUES (?, ?, ?)",
        (id_societe, f"Société {id_societe}", regime),
    )

def _inserer_bien(conn, id_bien, id_societe, adresse, annee_construction, taux_tva=0):
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2,
                annee_construction, taux_tva, archive)
           VALUES (?, ?, ?, 50.0, ?, ?, 0)""",
        (id_bien, id_societe, adresse, annee_construction, taux_tva),
    )

def _inserer_locataire(conn, id_locataire, id_bien, loyer_hc_bail):
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, statut_locataire, loyer_hc_bail)
           VALUES (?, ?, ?, '2020-01-01', 'Actif', ?)""",
        (id_locataire, f"Locataire {id_locataire}", id_bien, loyer_hc_bail),
    )

def _inserer_flux_annee(conn, id_bien, id_locataire, loyer_mensuel_hc,
                         annee=ANNEE, nb_mois=12):
    """Documentation retirée de la version publique."""
    for mois in range(1, nb_mois + 1):
        id_transaction = f"FLX-{id_bien}-{annee}-{mois:02d}"
        mois_facturation = f"{annee}-{mois:02d}"
        conn.execute(
            """INSERT OR IGNORE INTO flux_financiers
                   (id_transaction, mois_facturation, id_locataire,
                    loyer_hc_appele, charges_appelees, total_appele,
                    total_encaisse_reel, statut_paiement, archive)
               VALUES (?, ?, ?, ?, 0, ?, ?, 'Soldé', 0)""",
            (id_transaction, mois_facturation, id_locataire,
             loyer_mensuel_hc, loyer_mensuel_hc, loyer_mensuel_hc),
        )

def _seed_bien_avec_loyers(conn, id_bien, id_societe, annee_construction,
                            loyer_mensuel_hc, adresse=None, taux_tva=0, nb_mois=12):
    """Documentation retirée de la version publique."""
    adresse = adresse or f"Adresse {id_bien}"
    _inserer_bien(conn, id_bien, id_societe, adresse, annee_construction, taux_tva)
    id_locataire = f"LOC-{id_bien}"
    _inserer_locataire(conn, id_locataire, id_bien, loyer_mensuel_hc)
    _inserer_flux_annee(conn, id_bien, id_locataire, loyer_mensuel_hc, nb_mois=nb_mois)

def test_bien_eligible_15_ans_crl_25_pct_au_centime(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-A', regime='IS')

    _seed_bien_avec_loyers(conn, 'BIEN-A', 'SOC-A',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=20837)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-A', ANNEE)

    assert resultat['applicable'] is True
    assert resultat['regime_fiscal'] == 'IS'
    assert len(resultat['lignes']) == 1
    ligne = resultat['lignes'][0]
    assiette_attendue = 20837 * 12
    crl_attendue = round(assiette_attendue * 0.025)
    assert ligne['id_bien'] == 'BIEN-A'
    assert ligne['age_ans'] == 20
    assert ligne['assiette'] == assiette_attendue
    assert ligne['crl'] == crl_attendue
    assert resultat['total_assiette'] == assiette_attendue
    assert resultat['total_crl'] == crl_attendue
    assert resultat['biens_non_eligibles'] == []
    assert resultat['biens_a_renseigner'] == []

def test_bien_exactement_15_ans_est_borderline_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-A15', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-A15', 'SOC-A15',
                            annee_construction=ANNEE - 15, loyer_mensuel_hc=100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-A15', ANNEE)

    assert resultat['lignes'] == []
    assert resultat['total_crl'] == 0
    assert resultat['total_assiette'] == 0

    assert len(resultat['biens_non_eligibles']) == 1
    non_elig = resultat['biens_non_eligibles'][0]
    assert non_elig['id_bien'] == 'BIEN-A15'
    assert 'vérifi' in non_elig['motif']
    assert any('Adresse BIEN-A15' in a for a in resultat['avertissements'])

def test_bien_16_ans_est_eligible(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-A16', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-A16', 'SOC-A16',
                            annee_construction=ANNEE - 16, loyer_mensuel_hc=100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-A16', ANNEE)

    assert len(resultat['lignes']) == 1
    assert resultat['lignes'][0]['age_ans'] == 16
    assert resultat['lignes'][0]['id_bien'] == 'BIEN-A16'
    assert resultat['biens_non_eligibles'] == []
    assert resultat['total_crl'] == round(1200000 * 0.025)

def test_bien_moins_15_ans_exclu_avec_motif(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-B', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-B', 'SOC-B',
                            annee_construction=ANNEE - 10, loyer_mensuel_hc=100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-B', ANNEE)

    assert resultat['lignes'] == []
    assert len(resultat['biens_non_eligibles']) == 1
    non_elig = resultat['biens_non_eligibles'][0]
    assert non_elig['id_bien'] == 'BIEN-B'
    assert 'moins de 15 ans' in non_elig['motif']
    assert resultat['total_crl'] == 0
    assert resultat['total_assiette'] == 0

def test_annee_construction_manquante_signalee_jamais_comptee(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-C', regime='IS')

    _seed_bien_avec_loyers(conn, 'BIEN-C1', 'SOC-C', annee_construction=None,
                            loyer_mensuel_hc=100000, adresse='1 rue Manquante')

    _seed_bien_avec_loyers(conn, 'BIEN-C2', 'SOC-C', annee_construction=0,
                            loyer_mensuel_hc=100000, adresse='2 rue Manquante')
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-C', ANNEE)

    assert resultat['lignes'] == []
    assert resultat['biens_non_eligibles'] == []
    ids_a_renseigner = {b['id_bien'] for b in resultat['biens_a_renseigner']}
    assert ids_a_renseigner == {'BIEN-C1', 'BIEN-C2'}
    assert resultat['total_crl'] == 0
    assert resultat['total_assiette'] == 0

    texte = " ".join(resultat['avertissements'])
    assert '1 rue Manquante' in texte
    assert '2 rue Manquante' in texte

def test_seuil_1830_euros_exclusion_et_inclusion(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-D', regime='IS')

    _seed_bien_avec_loyers(conn, 'BIEN-SEUIL', 'SOC-D',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=15250)

    _seed_bien_avec_loyers(conn, 'BIEN-AU-DESSUS', 'SOC-D',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=15251)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-D', ANNEE)

    ids_lignes = {l['id_bien'] for l in resultat['lignes']}
    ids_non_elig = {b['id_bien'] for b in resultat['biens_non_eligibles']}
    assert ids_lignes == {'BIEN-AU-DESSUS'}
    assert ids_non_elig == {'BIEN-SEUIL'}
    motif_seuil = next(
        b['motif'] for b in resultat['biens_non_eligibles'] if b['id_bien'] == 'BIEN-SEUIL'
    )
    assert '1830' in motif_seuil

def test_bien_soumis_tva_via_taux_tva_fiche_bien_exclu(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-E', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-TVA', 'SOC-E', annee_construction=ANNEE - 20,
                            loyer_mensuel_hc=100000, taux_tva=20.0)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-E', ANNEE)

    assert resultat['lignes'] == []
    assert len(resultat['biens_non_eligibles']) == 1
    assert 'TVA' in resultat['biens_non_eligibles'][0]['motif']

def test_bien_soumis_tva_via_bail_commercial_exclu(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-F', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-BAIL-TVA', 'SOC-F', annee_construction=ANNEE - 20,
                            loyer_mensuel_hc=100000)

    conn.execute(
        """INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux)
           VALUES (?, 1, 'Nouveau', 'Signé', 20.0)""",
        ('LOC-BIEN-BAIL-TVA',),
    )
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-F', ANNEE)

    assert resultat['lignes'] == []
    assert len(resultat['biens_non_eligibles']) == 1
    assert 'TVA' in resultat['biens_non_eligibles'][0]['motif']

def test_bail_tva_locataire_sorti_n_exonere_plus_le_bien(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-PERP', regime='IS')
    _inserer_bien(conn, 'BIEN-PERP', 'SOC-PERP', 'Bien reloue', ANNEE - 20)

    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire, loyer_hc_bail, archive) "
        "VALUES ('L1-PERP', 'Ancien commercial', 'BIEN-PERP', 'Sorti', 100000, 0)")
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('L1-PERP', 1, 'Nouveau', 'Signé', 20.0)")

    _inserer_locataire(conn, 'L2-PERP', 'BIEN-PERP', 100000)
    _inserer_flux_annee(conn, 'BIEN-PERP', 'L2-PERP', 100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-PERP', ANNEE)

    ids_lignes = {l['id_bien'] for l in resultat['lignes']}
    assert 'BIEN-PERP' in ids_lignes, "le bail TVA d'un locataire sorti ne doit pas exonerer"
    assert resultat['total_crl'] == round(1200000 * 0.025)

def test_bail_tva_statut_sans_accent_exonere_le_bien(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-ACC', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-ACC', 'SOC-ACC',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-ACC', 1, 'Nouveau', 'Signe', 20.0)")
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-ACC', ANNEE)

    assert resultat['lignes'] == []
    assert len(resultat['biens_non_eligibles']) == 1
    assert 'TVA' in resultat['biens_non_eligibles'][0]['motif']

def test_societe_ir_hors_champ_aucun_bloc(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-IR', regime='IR')
    _seed_bien_avec_loyers(conn, 'BIEN-IR', 'SOC-IR',
                            annee_construction=ANNEE - 30, loyer_mensuel_hc=100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-IR', ANNEE)

    assert resultat['applicable'] is False
    assert resultat['lignes'] == []
    assert resultat['biens_non_eligibles'] == []
    assert resultat['biens_a_renseigner'] == []
    assert resultat['total_crl'] == 0
    assert resultat['total_assiette'] == 0

def test_societe_introuvable_ne_leve_pas_et_signale(db_test):
    resultat = get_crl_societe('SOC-INEXISTANTE', ANNEE)

    assert resultat['applicable'] is False
    assert resultat['total_crl'] == 0
    assert any('introuvable' in a for a in resultat['avertissements'])

def test_totaux_multi_biens_eligibles(db_test):
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-G', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-G1', 'SOC-G',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)

    _seed_bien_avec_loyers(conn, 'BIEN-G2', 'SOC-G',
                            annee_construction=ANNEE - 16, loyer_mensuel_hc=50000)

    _seed_bien_avec_loyers(conn, 'BIEN-G3', 'SOC-G',
                            annee_construction=ANNEE - 5, loyer_mensuel_hc=80000)

    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-G', ANNEE)

    assert len(resultat['lignes']) == 2
    assert len(resultat['biens_non_eligibles']) == 1
    assert resultat['total_assiette'] == 1200000 + 600000
    assert resultat['total_crl'] == 30000 + 15000

def test_route_fiscal_transmet_crl_pour_is_et_rien_pour_ir(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from flask import Flask
    from routes import fiscal

    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-ROUTE-IS', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-ROUTE', 'SOC-ROUTE-IS',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)
    _inserer_societe(conn, 'SOC-ROUTE-IR', regime='IR')
    conn.commit()
    conn.close()

    app = Flask(__name__)
    app.secret_key = 'cle-test-lot8'
    app.register_blueprint(fiscal.bp)
    captured = {}

    def fake_render_template(template_name, **kwargs):
        captured['template'] = template_name
        captured['kwargs'] = kwargs
        return ''

    monkeypatch.setattr(fiscal, 'render_template', fake_render_template)

    with app.test_request_context(f"/fiscal?societe=SOC-ROUTE-IS&annee={ANNEE}"):
        fiscal.fiscal_synthese()
    assert captured['template'] == 'fiscal_synthese.html'
    crl_is = captured['kwargs']['crl']
    assert crl_is is not None
    assert crl_is['applicable'] is True
    assert crl_is['total_crl'] > 0

    with app.test_request_context(f"/fiscal?societe=SOC-ROUTE-IR&annee={ANNEE}"):
        fiscal.fiscal_synthese()
    assert captured['kwargs']['crl'] is None

def test_bail_brouillon_tva_sur_bien_compte_avertissement_nominatif(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-BRO', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-BRO', 'SOC-BRO',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-BRO', 1, 'Nouveau', 'Brouillon', 20.0)")
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-BRO', ANNEE)

    assert {l['id_bien'] for l in resultat['lignes']} == {'BIEN-BRO'}
    assert resultat['total_crl'] == round(1200000 * 0.025)

    averts_brouillon = [a for a in resultat['avertissements']
                        if 'Brouillon' in a and 'Adresse BIEN-BRO' in a]
    assert len(averts_brouillon) == 1

def test_bail_brouillon_tva_locataire_sorti_sans_bruit(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-BRO2', regime='IS')
    _inserer_bien(conn, 'BIEN-BRO2', 'SOC-BRO2', 'Adresse BIEN-BRO2', ANNEE - 20)
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
        "statut_locataire, loyer_hc_bail, archive) "
        "VALUES ('L1-BRO2', 'Ancien locataire', 'BIEN-BRO2', 'Sorti', 100000, 0)")
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('L1-BRO2', 1, 'Nouveau', 'Brouillon', 20.0)")
    _inserer_locataire(conn, 'L2-BRO2', 'BIEN-BRO2', 100000)
    _inserer_flux_annee(conn, 'BIEN-BRO2', 'L2-BRO2', 100000)
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-BRO2', ANNEE)

    assert {l['id_bien'] for l in resultat['lignes']} == {'BIEN-BRO2'}
    assert not [a for a in resultat['avertissements'] if 'Brouillon' in a]

def test_bail_brouillon_tva_supplante_par_bail_signe_reste_silencieux(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-BRO3', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-BRO3', 'SOC-BRO3',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-BRO3', 1, 'Nouveau', 'Brouillon', 20.0)")
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-BRO3', 2, 'Renouvellement', 'Signé', 0)")
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-BRO3', ANNEE)

    assert {l['id_bien'] for l in resultat['lignes']} == {'BIEN-BRO3'}
    assert not [a for a in resultat['avertissements'] if 'Brouillon' in a]

def test_bail_brouillon_tva_plus_recent_que_le_signe_avertit(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    _inserer_societe(conn, 'SOC-BRO4', regime='IS')
    _seed_bien_avec_loyers(conn, 'BIEN-BRO4', 'SOC-BRO4',
                            annee_construction=ANNEE - 20, loyer_mensuel_hc=100000)
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-BRO4', 1, 'Nouveau', 'Signé', 0)")
    conn.execute(
        "INSERT INTO baux (id_locataire, version, type_bail, statut, tva_taux) "
        "VALUES ('LOC-BIEN-BRO4', 2, 'Avenant', 'Brouillon', 20.0)")
    conn.commit()
    conn.close()

    resultat = get_crl_societe('SOC-BRO4', ANNEE)

    assert {l['id_bien'] for l in resultat['lignes']} == {'BIEN-BRO4'}
    averts = [a for a in resultat['avertissements']
              if 'Brouillon' in a and 'Adresse BIEN-BRO4' in a]
    assert len(averts) == 1
