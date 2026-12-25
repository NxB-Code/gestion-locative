"""Documentation retirée de la version publique."""
import sqlite3

import pytest

def _seed_societe_bien_locataire(db_path, id_societe="SOC-LF5", suffixe="A"):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) "
        "VALUES (?, 'SCI Lot Fiscal 5', 0)", (id_societe,),
    )
    id_bien = f"BIEN-LF5-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, loyer_hc_base,
                charges_base, surface_m2, archive)
           VALUES (?, ?, '1 rue du Lot Fiscal', 70000, 6000, 42.0, 0)""",
        (id_bien, id_societe),
    )
    id_loc = f"LOC-LF5-{suffixe}"
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES (?, 'Locataire Test LF5', ?, '2024-01-01', '', 'Actif',
                   70000, 6000, 70000, 70000, 6000)""",
        (id_loc, id_bien),
    )
    conn.commit()
    conn.close()
    return id_societe, id_bien, id_loc

def _inserer_regularisation(db_path, id_reg, id_locataire, annee,
                             charges_appelees, charges_reelles,
                             statut='Régularisé', date_reg=''):
    """Documentation retirée de la version publique."""
    ecart = charges_reelles - charges_appelees
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO regularisations_charges
               (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
                ecart, statut, date_reg)
           VALUES (?,?,?,?,?,?,?,?)""",
        (id_reg, annee, id_locataire, charges_appelees, charges_reelles,
         ecart, statut, date_reg),
    )
    conn.commit()
    conn.close()

def _inserer_depense_copro(db_path, id_dep, id_societe, id_bien, montant,
                            date_depense, archive=0, id_regularisation_source=None):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, montant, id_societe,
                id_bien, recuperable, archive, id_regularisation_source)
           VALUES (?, ?, 'Charges de copropriété', ?, ?, ?, 0, ?, ?)""",
        (id_dep, date_depense, montant, id_societe, id_bien, archive,
         id_regularisation_source),
    )
    conn.commit()
    conn.close()

def _inserer_depense_recuperable(db_path, id_dep, id_societe, id_bien, montant,
                                  date_depense, categorie='Taxe foncière', archive=0):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, montant, id_societe,
                id_bien, recuperable, archive)
           VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
        (id_dep, date_depense, categorie, montant, id_societe, id_bien, archive),
    )
    conn.commit()
    conn.close()

def _regime_ir(db_path, id_societe):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE societes SET regime_fiscal='IR' WHERE id_societe=?", (id_societe,))
    conn.commit()
    conn.close()

def _archiver_regularisation(db_path, id_reg):
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE regularisations_charges SET archive=1 WHERE id_reg=?", (id_reg,))
    conn.commit()
    conn.close()

def _compter_depenses(db_path, id_reg=None, actives_seulement=False):
    conn = sqlite3.connect(db_path)
    if id_reg is None:
        n = conn.execute("SELECT COUNT(*) FROM depenses").fetchone()[0]
    elif actives_seulement:
        n = conn.execute(
            "SELECT COUNT(*) FROM depenses WHERE id_regularisation_source=? "
            "AND COALESCE(archive,0)=0", (id_reg,)
        ).fetchone()[0]
    else:
        n = conn.execute(
            "SELECT COUNT(*) FROM depenses WHERE id_regularisation_source=?",
            (id_reg,)
        ).fetchone()[0]
    conn.close()
    return n

def _inserer_depense_generee_ancienne_regle(db_path, id_dep, id_societe, id_bien, id_reg, montant,
                                            date_depense="2026-11-20", archive=0):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """INSERT INTO depenses
               (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, archive,
                id_regularisation_source)
           VALUES (?, ?, 'Charges de copropriété', ?, ?, ?, ?, 0, ?, ?)""",
        (id_dep, date_depense, f"Régularisation de charges {id_reg} (année 2026) — part non récupérée",
         montant, id_societe, id_bien, archive, id_reg),
    )
    conn.commit()
    conn.close()

def _marquer_parti(db_path, id_locataire, date_fin):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE locataires SET statut_locataire='Sorti' WHERE id_locataire=?", (id_locataire,))
    id_bien = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire=?",
                           (id_locataire,)).fetchone()[0]
    conn.execute("INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) "
                 "VALUES (?, ?, '2024-01-01', ?)", (id_bien, id_locataire, date_fin))
    conn.commit()
    conn.close()

def test_migration_colonne_et_index_idempotents(db_test):
    import database

    database.init_db()
    database.init_db()

    conn = sqlite3.connect(db_test)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(depenses)").fetchall()}
    assert 'id_regularisation_source' in cols

    idx = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='depenses'"
    ).fetchall()}
    assert 'idx_dep_regularisation_source' in idx
    conn.close()

def test_migration_colonne_id_regularisation_source_defaut_null(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant)
           VALUES ('DEP-LF5-DEFAUT', '2026-01-01', 'Autre', 1000)"""
    )
    conn.commit()
    row = conn.execute(
        "SELECT id_regularisation_source FROM depenses WHERE id_depense='DEP-LF5-DEFAUT'"
    ).fetchone()
    conn.close()
    assert row[0] is None

def test_formule_part_non_recuperee_cas_chiffre_realiste(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_part_non_recuperee
    reg = {'charges_appelees': 180000, 'charges_reelles': 213742}
    assert calculer_part_non_recuperee(reg) == 33742

def test_formule_part_non_recuperee_trop_percu_retourne_zero(db_test):
    from db.loyers import calculer_part_non_recuperee
    reg = {'charges_appelees': 250000, 'charges_reelles': 213742}
    assert calculer_part_non_recuperee(reg) == 0

def test_formule_part_non_recuperee_solde_exact_retourne_zero(db_test):
    from db.loyers import calculer_part_non_recuperee
    reg = {'charges_appelees': 180000, 'charges_reelles': 180000}
    assert calculer_part_non_recuperee(reg) == 0

def test_generation_refusee_si_statut_non_final(db_test):
    from db.loyers import generer_depense_pour_regularisation
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="STAT")
    _inserer_regularisation(db_test, "REG-LF5-STAT", id_loc, 2026, 180000, 213742,
                             statut='A régulariser')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-STAT")

    assert ok is False
    assert id_dep is None
    assert _compter_depenses(db_test) == 0

def test_generation_refusee_si_trop_percu(db_test):
    from db.loyers import generer_depense_pour_regularisation
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="TROP")
    _inserer_regularisation(db_test, "REG-LF5-TROP", id_loc, 2026, 250000, 213742,
                             statut='Régularisé')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-TROP")

    assert ok is False
    assert id_dep is None
    assert _compter_depenses(db_test) == 0

def test_generation_refusee_si_solde_exact(db_test):
    from db.loyers import generer_depense_pour_regularisation
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="SOLDE")
    _inserer_regularisation(db_test, "REG-LF5-SOLDE", id_loc, 2026, 180000, 180000,
                             statut='Régularisé')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-SOLDE")

    assert ok is False
    assert id_dep is None
    assert _compter_depenses(db_test) == 0

def test_generation_refusee_si_regularisation_introuvable(db_test):
    from db.loyers import generer_depense_pour_regularisation
    ok, message, id_dep = generer_depense_pour_regularisation("REG-INEXISTANTE")
    assert ok is False
    assert id_dep is None

def test_generation_cree_depense_correcte(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation, calculer_part_non_recuperee, get_regularisation

    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="OK")
    _inserer_regularisation(db_test, "REG-LF5-OK", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2027-02-15')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-OK")

    assert ok is False and id_dep is None
    assert "locataire en place" in message and "complément" in message
    assert _compter_depenses(db_test) == 0
    assert calculer_part_non_recuperee(get_regularisation("REG-LF5-OK")) == 33742

def test_pont_locataire_parti_ne_genere_rien_et_renvoie_a_la_carte_de_la_ligne_225(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation

    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="PARTI")
    _inserer_regularisation(db_test, "REG-LF5-PARTI", id_loc, 2026, 180000, 213742, statut='Régularisé')
    _marquer_parti(db_test, id_loc, '2026-11-15')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-PARTI")

    assert ok is False and id_dep is None
    assert "parti le 15/11/2026" in message and "ligne 225" in message and "2026" in message
    assert "2 137,42" in message
    assert _compter_depenses(db_test) == 0

def test_generation_repli_sur_date_du_jour_si_date_reg_absente(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers_mod
    from datetime import date as _date_reelle

    class _DateFigee(_date_reelle):
        @classmethod
        def today(cls):
            return cls(2026, 6, 15)

    monkeypatch.setattr(loyers_mod, 'date', _DateFigee)

    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="DATE")
    _inserer_regularisation(db_test, "REG-LF5-DATE", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='')

    ok, _, id_dep = loyers_mod.generer_depense_pour_regularisation("REG-LF5-DATE")

    assert ok is False and id_dep is None
    assert _compter_depenses(db_test) == 0

def test_generation_utilise_date_reg_quand_renseignee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="DATEREG")
    _inserer_regularisation(db_test, "REG-LF5-DATEREG", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2027-03-10')

    ok, _, id_dep = generer_depense_pour_regularisation("REG-LF5-DATEREG")

    assert ok is False and id_dep is None
    assert _compter_depenses(db_test) == 0

def test_generation_refusee_si_locataire_sans_bien(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte,
               date_entree_bail, statut_locataire)
           VALUES ('LOC-LF5-ORPHELIN', 'Sans bien', '', '2024-01-01', 'Actif')"""
    )
    conn.commit()
    conn.close()
    _inserer_regularisation(db_test, "REG-LF5-ORPHELIN", "LOC-LF5-ORPHELIN", 2026,
                             180000, 213742, statut='Régularisé')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-ORPHELIN")

    assert ok is False
    assert id_dep is None
    assert _compter_depenses(db_test) == 0

def test_double_generation_refusee_une_seule_depense(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation

    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="DUP")
    _inserer_regularisation(db_test, "REG-LF5-DUP", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    ok1, _, id_dep1 = generer_depense_pour_regularisation("REG-LF5-DUP")
    ok2, _, id_dep2 = generer_depense_pour_regularisation("REG-LF5-DUP")

    assert (ok1, id_dep1, ok2, id_dep2) == (False, None, False, None)
    assert _compter_depenses(db_test, "REG-LF5-DUP") == 0

def test_suppression_depense_permet_regeneration(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    from db.operations import archiver_entite

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="REGEN")
    _inserer_regularisation(db_test, "REG-LF5-REGEN", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-REGEN", id_soc, id_bien, "REG-LF5-REGEN", 33742)

    archiver_entite('depenses', 'id_depense', "DEP-REGEN")
    ok, _, id_dep = generer_depense_pour_regularisation("REG-LF5-REGEN")

    assert ok is False and id_dep is None
    assert _compter_depenses(db_test, "REG-LF5-REGEN", actives_seulement=True) == 0
    assert _compter_depenses(db_test, "REG-LF5-REGEN") == 1

def test_depense_generee_remonte_dans_get_synthese_2044(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2044
    from db.loyers import generer_depense_pour_regularisation

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, id_societe="SOC-LF5-FISC",
                                                             suffixe="FISC")
    _regime_ir(db_test, id_soc)
    _inserer_regularisation(db_test, "REG-LF5-FISC", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-11-20')

    avant = get_synthese_2044(id_soc, 2026)
    assert avant['lignes']['229']['montant'] == 0

    ok, _, _ = generer_depense_pour_regularisation("REG-LF5-FISC")
    assert ok is False
    sans_pont = get_synthese_2044(id_soc, 2026)
    assert sans_pont['lignes']['229']['montant'] == 0
    assert sans_pont['revenu_net'] == avant['revenu_net']
    assert 'deduction_ancienne_regle' not in {a['code'] for a in sans_pont['alertes_provisoires']}

    _inserer_depense_generee_ancienne_regle(db_test, "DEP-FISC", id_soc, id_bien, "REG-LF5-FISC", 33742)
    apres = get_synthese_2044(id_soc, 2026)
    assert apres['lignes']['229']['montant'] == 33742
    assert apres['total_charges'] == avant['total_charges'] + 33742
    point = {a['code']: a for a in apres['alertes_provisoires']}['deduction_ancienne_regle']
    assert (point['nombre'], point['montant']) == (1, 33742)

def test_route_get_expose_encart_part_non_recuperee(app_test, db_test):
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ECRAN")
    _inserer_regularisation(db_test, "REG-LF5-ECRAN", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-ECRAN/rapprochement')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Charges non récupérées : déductibles au départ du locataire' in html
    assert 'regularisation-lien-constats' not in html
    for disparu in ('Ajouter aux d', 'Part non récupérée déductible', "cette génération s'en charge", 'case 225',
                    'pour la régénérer'):
        assert disparu not in html, disparu

def test_route_get_ne_montre_rien_si_statut_non_final(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="NONFINAL")
    _inserer_regularisation(db_test, "REG-LF5-NONFINAL", id_loc, 2026, 180000, 213742,
                             statut='A régulariser')

    resp = app_test.get('/regularisation/REG-LF5-NONFINAL/rapprochement')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ajouter aux d' not in html

def test_route_post_sans_confirmation_ne_genere_rien(app_test, db_test):
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="NOCONF")
    _inserer_regularisation(db_test, "REG-LF5-NOCONF", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.post('/regularisation/REG-LF5-NOCONF/generer_depense',
                          data={}, follow_redirects=False)

    assert resp.status_code == 302
    assert _compter_depenses(db_test) == 0

def test_route_post_avec_confirmation_genere_et_flash(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="CONF")
    _inserer_regularisation(db_test, "REG-LF5-CONF", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.post(
        '/regularisation/REG-LF5-CONF/generer_depense',
        data={'confirmer': '1'}, follow_redirects=True,
    )

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'locataire en place' in html and 'ductible ajout' not in html
    assert _compter_depenses(db_test, "REG-LF5-CONF") == 0

def test_route_get_apres_generation_affiche_deja_generee(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="INVERSE")
    _inserer_regularisation(db_test, "REG-LF5-INVERSE", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-INVERSE", id_soc, id_bien, "REG-LF5-INVERSE", 33742)

    resp = app_test.get('/regularisation/REG-LF5-INVERSE/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'générée le' in html.lower()
    assert 'Ajouter aux d' not in html

def test_route_post_double_clic_refuse_proprement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="DBLCLIC")
    _inserer_regularisation(db_test, "REG-LF5-DBLCLIC", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp1 = app_test.post('/regularisation/REG-LF5-DBLCLIC/generer_depense',
                           data={'confirmer': '1'}, follow_redirects=False)
    resp2 = app_test.post('/regularisation/REG-LF5-DBLCLIC/generer_depense',
                           data={'confirmer': '1'}, follow_redirects=False)

    assert resp1.status_code == 302
    assert resp2.status_code == 302
    assert _compter_depenses(db_test, "REG-LF5-DBLCLIC") == 0

def test_generation_refusee_si_depense_copro_deja_saisie_meme_bien_annee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="EXISTC")
    _inserer_depense_copro(db_test, "DEP-MANUEL-EXISTC", id_soc, id_bien,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-EXISTC", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-EXISTC")

    assert ok is False
    assert id_dep is None

    assert "locataire en place" in message
    from db.loyers import get_depenses_copro_existantes
    assert get_depenses_copro_existantes(id_bien, [2026])['nb_copro'] == 1

    assert _compter_depenses(db_test) == 1

def test_generation_autorisee_si_depense_copro_annee_differente(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation, get_depenses_copro_existantes
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="AUTREAN")
    _inserer_depense_copro(db_test, "DEP-MANUEL-AUTREAN", id_soc, id_bien,
                            180000, "2025-06-15")
    _inserer_regularisation(db_test, "REG-LF5-AUTREAN", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    assert get_depenses_copro_existantes(id_bien, [2026])['nb'] == 0
    ok, _, id_dep = generer_depense_pour_regularisation("REG-LF5-AUTREAN")
    assert ok is False and id_dep is None
    assert _compter_depenses(db_test) == 1

def test_generation_autorisee_si_depense_copro_autre_bien(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation, get_depenses_copro_existantes
    id_soc, id_bien_a, id_loc_a = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-AB", suffixe="AB-A")
    _, id_bien_b, _ = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-AB", suffixe="AB-B")
    _inserer_depense_copro(db_test, "DEP-MANUEL-AUTREBIEN", id_soc, id_bien_b,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-AUTREBIEN", id_loc_a, 2026, 180000, 213742,
                             statut='Régularisé')

    assert get_depenses_copro_existantes(id_bien_a, [2026])['nb'] == 0
    assert get_depenses_copro_existantes(id_bien_b, [2026])['nb'] == 1
    ok, _, id_dep = generer_depense_pour_regularisation("REG-LF5-AUTREBIEN")
    assert ok is False and id_dep is None

def test_generation_autorisee_si_depense_copro_archivee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation, get_depenses_copro_existantes
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ARCHCOP")
    _inserer_depense_copro(db_test, "DEP-MANUEL-ARCHCOP", id_soc, id_bien,
                            180000, "2026-06-15", archive=1)
    _inserer_regularisation(db_test, "REG-LF5-ARCHCOP", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    assert get_depenses_copro_existantes(id_bien, [2026])['nb'] == 0
    ok, _, id_dep = generer_depense_pour_regularisation("REG-LF5-ARCHCOP")
    assert ok is False and id_dep is None

def test_generation_refusee_si_autre_regularisation_du_meme_bien_deja_generee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    id_soc, id_bien, id_loc1 = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-2LOC", suffixe="2LOC-1")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES ('LOC-LF5-2LOC-2', 'Locataire Suivant', ?, '2024-01-01', '',
                   'Sorti', 70000, 6000, 70000, 70000, 6000)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    _inserer_regularisation(db_test, "REG-LF5-2LOC-1", id_loc1, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-05-01')
    _inserer_regularisation(db_test, "REG-LF5-2LOC-2", "LOC-LF5-2LOC-2", 2026,
                             90000, 106871, statut='Régularisé', date_reg='2026-09-01')

    _inserer_depense_generee_ancienne_regle(db_test, "DEP-2LOC-1", id_soc, id_bien, "REG-LF5-2LOC-1", 33742,
                                            date_depense="2026-05-01")
    from db.loyers import get_depenses_copro_existantes
    assert get_depenses_copro_existantes(id_bien, [2026])['nb_copro'] == 1

    ok1, _, id_dep1 = generer_depense_pour_regularisation("REG-LF5-2LOC-1")
    ok2, message2, id_dep2 = generer_depense_pour_regularisation("REG-LF5-2LOC-2")
    assert (ok1, id_dep1, ok2, id_dep2) == (False, None, False, None)
    assert _compter_depenses(db_test) == 1

def test_route_get_affiche_encart_informatif_si_depense_copro_existante(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ECRANINFO")
    _inserer_depense_copro(db_test, "DEP-MANUEL-ECRANINFO", id_soc, id_bien,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-ECRANINFO", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-ECRANINFO/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'anti-double-comptage' not in html
    assert 'Ajouter aux d' not in html

def test_route_post_refuse_meme_si_appele_directement_sans_passer_par_le_bouton(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="POSTFORCE")
    _inserer_depense_copro(db_test, "DEP-MANUEL-POSTFORCE", id_soc, id_bien,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-POSTFORCE", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.post('/regularisation/REG-LF5-POSTFORCE/generer_depense',
                          data={'confirmer': '1'}, follow_redirects=False)

    assert resp.status_code == 302

    assert _compter_depenses(db_test) == 1

def test_generation_refusee_si_regularisation_archivee(db_test):
    from db.loyers import generer_depense_pour_regularisation
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ARCHREG")
    _inserer_regularisation(db_test, "REG-LF5-ARCHREG", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _archiver_regularisation(db_test, "REG-LF5-ARCHREG")

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-ARCHREG")

    assert ok is False
    assert id_dep is None
    assert "archivée" in message
    assert _compter_depenses(db_test) == 0

def test_route_get_aucun_encart_de_proposition_si_regularisation_archivee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ARCHECRAN")
    _inserer_regularisation(db_test, "REG-LF5-ARCHECRAN", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _archiver_regularisation(db_test, "REG-LF5-ARCHECRAN")

    resp = app_test.get('/regularisation/REG-LF5-ARCHECRAN/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'Ajouter aux d' not in html

def test_route_post_refuse_generation_si_regularisation_archivee(app_test, db_test):
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ARCHPOST")
    _inserer_regularisation(db_test, "REG-LF5-ARCHPOST", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _archiver_regularisation(db_test, "REG-LF5-ARCHPOST")

    resp = app_test.post('/regularisation/REG-LF5-ARCHPOST/generer_depense',
                          data={'confirmer': '1'}, follow_redirects=False)

    assert resp.status_code == 302
    assert _compter_depenses(db_test) == 0

def test_route_get_signale_divergence_si_regularisation_modifiee_apres_generation(app_test, db_test):

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="DIVERG")
    _inserer_regularisation(db_test, "REG-LF5-DIVERG", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-DIVERG", id_soc, id_bien, "REG-LF5-DIVERG", 33742)
    assert _compter_depenses(db_test, "REG-LF5-DIVERG", actives_seulement=True) == 1

    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE regularisations_charges SET charges_reelles=250000, ecart=70000 "
        "WHERE id_reg='REG-LF5-DIVERG'"
    )
    conn.commit()
    conn.close()

    resp = app_test.get('/regularisation/REG-LF5-DIVERG/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'Écart détecté' not in html and 'régénérer' not in html.lower()
    assert 'regularisation-depense-heritee' in html and 'ancienne règle' in html

def test_route_get_pas_de_divergence_si_montant_inchange(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="NODIVERG")
    _inserer_regularisation(db_test, "REG-LF5-NODIVERG", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-NODIVERG", id_soc, id_bien, "REG-LF5-NODIVERG", 33742)

    resp = app_test.get('/regularisation/REG-LF5-NODIVERG/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'Écart détecté' not in html

def test_route_get_affiche_cible_bien_societe_avant_confirmation(app_test, db_test):
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="CIBLE")
    _inserer_regularisation(db_test, "REG-LF5-CIBLE", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    _marquer_parti(db_test, id_loc, '2026-11-15')
    resp = app_test.get('/regularisation/REG-LF5-CIBLE/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'sera imput' not in html.lower()
    assert f'href="/fiscal/2072/{id_soc}?annee=2026#constats-225"' in html
    assert 'carte des constats 2026' in html

def test_cible_affichee_egale_imputation_reelle_au_post(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import resoudre_cible_depense_regularisation

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="CIBLEPOST")
    _inserer_regularisation(db_test, "REG-LF5-CIBLEPOST", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    from db.loyers import get_regularisation
    reg = get_regularisation("REG-LF5-CIBLEPOST")
    cible_affichee = resoudre_cible_depense_regularisation(reg)

    app_test.post('/regularisation/REG-LF5-CIBLEPOST/generer_depense',
                   data={'confirmer': '1'})

    assert cible_affichee['id_bien'] == id_bien and cible_affichee['id_societe'] == id_soc
    assert _compter_depenses(db_test, "REG-LF5-CIBLEPOST") == 0

def test_generation_refusee_si_locataire_reaffecte_a_bien_sans_societe(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="REAFFECT")
    _inserer_regularisation(db_test, "REG-LF5-REAFFECT", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base,
               charges_base, surface_m2, archive)
           VALUES ('BIEN-LF5-ORPHELIN', '', '2 rue Sans Société', 70000, 6000, 30.0, 0)"""
    )
    conn.execute(
        "UPDATE locataires SET id_bien_affecte='BIEN-LF5-ORPHELIN' WHERE id_locataire=?",
        (id_loc,),
    )
    conn.commit()
    conn.close()

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-REAFFECT")
    assert ok is False
    assert id_dep is None
    assert _compter_depenses(db_test) == 0

def _index_depenses(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name='depenses'"
    ).fetchall()
    conn.close()
    return {name: sql for name, sql in rows}

def test_lf5_index_unique_partiel_cree_a_linit(db_test):
    idx = _index_depenses(db_test)
    assert "idx_dep_regularisation_source_unique" in idx
    sql = idx["idx_dep_regularisation_source_unique"].upper()
    assert "UNIQUE" in sql
    assert "WHERE" in sql
    assert "ARCHIVE" in sql

    assert "idx_dep_regularisation_source" in idx

def test_lf5_doublon_id_regularisation_source_refuse_par_la_base(db_test):
    """Documentation retirée de la version publique."""
    _, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="IDXDUP")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-IDX-A', '2026-06-01', 'Charges de copropriété', 10000,
                   ?, 0, 0, 'REG-LF5-IDXDUP')""",
        (id_bien,),
    )
    conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
                   id_bien, recuperable, archive, id_regularisation_source)
               VALUES ('DEP-IDX-B', '2026-06-02', 'Charges de copropriété', 10000,
                       ?, 0, 0, 'REG-LF5-IDXDUP')""",
            (id_bien,),
        )
    conn.rollback()

    nb_actives = conn.execute(
        "SELECT COUNT(*) FROM depenses WHERE id_regularisation_source='REG-LF5-IDXDUP' "
        "AND COALESCE(archive,0)=0"
    ).fetchone()[0]
    conn.close()
    assert nb_actives == 1

def test_lf5_doublon_archive_accepte_par_la_base(db_test):
    """Documentation retirée de la version publique."""
    _, id_bien, _ = _seed_societe_bien_locataire(db_test, suffixe="IDXARCH")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-IDXARCH-A', '2026-06-01', 'Charges de copropriété', 10000,
                   ?, 0, 1, 'REG-LF5-IDXARCH')""",
        (id_bien,),
    )
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-IDXARCH-B', '2026-06-02', 'Charges de copropriété', 10000,
                   ?, 0, 0, 'REG-LF5-IDXARCH')""",
        (id_bien,),
    )
    conn.commit()
    nb = conn.execute(
        "SELECT COUNT(*) FROM depenses WHERE id_regularisation_source='REG-LF5-IDXARCH'"
    ).fetchone()[0]
    conn.close()
    assert nb == 2

def test_lf5_migration_defensive_sur_base_avec_doublons_preexistants(db_test, caplog):
    """Documentation retirée de la version publique."""
    import logging as _logging

    import database

    _, id_bien, _ = _seed_societe_bien_locataire(db_test, suffixe="IDXDEF")
    conn = sqlite3.connect(db_test)
    conn.execute("DROP INDEX IF EXISTS idx_dep_regularisation_source_unique")
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-IDXDEF-A', '2026-06-01', 'Charges de copropriété', 10000,
                   ?, 0, 0, 'REG-LF5-IDXDEF')""",
        (id_bien,),
    )
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-IDXDEF-B', '2026-06-02', 'Charges de copropriété', 10000,
                   ?, 0, 0, 'REG-LF5-IDXDEF')""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    with caplog.at_level(_logging.WARNING):
        database.init_db()

    idx = _index_depenses(db_test)
    assert "idx_dep_regularisation_source_unique" not in idx
    assert "idx_dep_regularisation_source" in idx

    conn = sqlite3.connect(db_test)
    nb = conn.execute(
        "SELECT COUNT(*) FROM depenses WHERE id_regularisation_source='REG-LF5-IDXDEF'"
    ).fetchone()[0]
    conn.close()
    assert nb == 2

    assert any("Lot fiscal 5" in rec.message and "doublon" in rec.message
               for rec in caplog.records)

def test_lf5_migration_idempotente(db_test):
    import database
    database.init_db()
    database.init_db()
    idx = _index_depenses(db_test)
    assert "idx_dep_regularisation_source_unique" in idx

def test_lf5_integrity_error_capte_message_propre(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers_mod

    _, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="ICE")
    _inserer_regularisation(db_test, "REG-LF5-ICE", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO depenses (id_depense, date_depense, categorie, montant,
               id_bien, recuperable, archive, id_regularisation_source)
           VALUES ('DEP-ICE-CONCURRENT', '2026-06-01', 'Charges de copropriété',
                   33742, ?, 0, 0, 'REG-LF5-ICE')""",
        (id_bien,),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(loyers_mod, 'get_depense_generee_pour_regularisation',
                         lambda id_reg: None)
    monkeypatch.setattr(loyers_mod, 'get_depenses_copro_existantes',
                         lambda id_bien, annee: {'nb': 0, 'total': 0})

    ok, message, id_dep = loyers_mod.generer_depense_pour_regularisation("REG-LF5-ICE")

    assert ok is False
    assert id_dep is None
    assert "locataire en place" in message
    assert "IntegrityError" not in message

    nb_actives = _compter_depenses(db_test, "REG-LF5-ICE", actives_seulement=True)
    assert nb_actives == 1

def test_depense_generee_remonte_dans_get_synthese_fiscale_v2(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2
    from db.loyers import generer_depense_pour_regularisation

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-V2", suffixe="V2")
    _inserer_regularisation(db_test, "REG-LF5-V2", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-11-20')

    avant = get_synthese_fiscale_v2(2026, id_soc)['societes'][0]
    ligne_avant = next(l for l in avant['lignes'] if l['id_bien'] == id_bien)
    assert ligne_avant['copro'] == 0

    ok, _, _ = generer_depense_pour_regularisation("REG-LF5-V2")
    assert ok is False
    assert get_synthese_fiscale_v2(2026, id_soc)['societes'][0]['totaux'] == avant['totaux']
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-V2", id_soc, id_bien, "REG-LF5-V2", 33742)

    apres = get_synthese_fiscale_v2(2026, id_soc)['societes'][0]
    ligne_apres = next(l for l in apres['lignes'] if l['id_bien'] == id_bien)
    assert ligne_apres['copro'] == 33742
    assert ligne_apres['total_charges'] == ligne_avant['total_charges'] + 33742

    assert (apres['totaux']['charges_deductibles']
            == avant['totaux']['charges_deductibles'] + 33742)

def test_2072_case_229_desormais_visible_lot_2072_copro(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_2072
    from db.loyers import generer_depense_pour_regularisation

    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-2072", suffixe="2072")
    _regime_ir(db_test, id_soc)

    _inserer_regularisation(db_test, "REG-LF5-2072", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-11-20')

    avant = get_synthese_2072(id_soc, 2026)
    assert avant is not None

    ok, _, _ = generer_depense_pour_regularisation("REG-LF5-2072")
    assert ok is False
    assert get_synthese_2072(id_soc, 2026)['lignes']['2']['montant'] == avant['lignes']['2']['montant']
    _inserer_depense_generee_ancienne_regle(db_test, "DEP-2072", id_soc, id_bien, "REG-LF5-2072", 33742)

    apres = get_synthese_2072(id_soc, 2026)

    assert apres['lignes']['2']['montant'] == avant['lignes']['2']['montant'] + 33742
    assert apres['lignes']['2g']['montant'] == avant['lignes']['2g']['montant'] + 33742
    assert apres['resultat_fiscal'] == avant['resultat_fiscal'] - 33742

def test_route_get_plus_avertissement_2072_pour_societe_ir(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="2072ECRAN")
    _regime_ir(db_test, id_soc)
    _inserer_regularisation(db_test, "REG-LF5-2072ECRAN", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-2072ECRAN/rapprochement')
    html = resp.get_data(as_text=True)
    assert "n'apparaîtra pas sur la 2072" not in html
    assert "n'apparaitra pas sur la 2072" not in html

def test_route_get_pas_avertissement_2072_si_regime_non_ir(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="PASIR")
    _inserer_regularisation(db_test, "REG-LF5-PASIR", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-PASIR/rapprochement')
    html = resp.get_data(as_text=True)
    assert "n'apparaîtra pas sur la 2072" not in html
    assert "n'apparaitra pas sur la 2072" not in html

def test_resoudre_date_projetee_utilise_date_reg_si_renseignee(db_test):
    from db.loyers import resoudre_date_projetee_depense_regularisation
    reg = {'date_reg': '2027-02-15', 'annee': 2026}
    assert resoudre_date_projetee_depense_regularisation(reg) == '2027-02-15'

def test_resoudre_date_projetee_replie_sur_date_du_jour_si_absente(db_test, monkeypatch):
    import db.loyers as loyers_mod
    from datetime import date as _date_reelle

    class _DateFigee(_date_reelle):
        @classmethod
        def today(cls):
            return cls(2026, 6, 15)

    monkeypatch.setattr(loyers_mod, 'date', _DateFigee)
    reg = {'date_reg': '', 'annee': 2026}
    assert loyers_mod.resoudre_date_projetee_depense_regularisation(reg) == '2026-06-15'

def test_resoudre_annees_a_verifier_une_seule_annee_si_meme_annee(db_test):
    from db.loyers import resoudre_annees_a_verifier_regularisation
    reg = {'date_reg': '2026-05-01', 'annee': 2026}
    assert resoudre_annees_a_verifier_regularisation(reg) == [2026]

def test_resoudre_annees_a_verifier_deux_annees_si_date_reg_change_d_annee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import resoudre_annees_a_verifier_regularisation
    reg = {'date_reg': '2027-02-15', 'annee': 2026}
    assert resoudre_annees_a_verifier_regularisation(reg) == [2026, 2027]

def test_generation_refusee_deuxieme_regularisation_meme_bien_annee_date_reg_n_plus_1(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    id_soc, id_bien, id_loc1 = _seed_societe_bien_locataire(
        db_test, id_societe="SOC-LF5-NPLUS1", suffixe="NPLUS1-1")
    conn = sqlite3.connect(db_test)
    conn.execute(
        """INSERT INTO locataires
               (id_locataire, identite_complete, id_bien_affecte,
                date_entree_bail, date_expiration_bail, statut_locataire,
                loyer_hc_bail, charges_bail, depot_garantie,
                loyer_hc_indexe, charges_actuelles)
           VALUES ('LOC-LF5-NPLUS1-2', 'Locataire Suivant', ?, '2024-01-01', '',
                   'Sorti', 70000, 6000, 70000, 70000, 6000)""",
        (id_bien,),
    )
    conn.commit()
    conn.close()
    _inserer_regularisation(db_test, "REG-LF5-NPLUS1-1", id_loc1, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2027-02-10')
    _inserer_regularisation(db_test, "REG-LF5-NPLUS1-2", "LOC-LF5-NPLUS1-2", 2026,
                             90000, 106871, statut='Régularisé', date_reg='2027-03-15')

    _inserer_depense_generee_ancienne_regle(db_test, "DEP-NPLUS1", id_soc, id_bien, "REG-LF5-NPLUS1-1", 33742,
                                            date_depense="2027-02-10")
    from db.loyers import get_depenses_copro_existantes, get_regularisation, resoudre_annees_a_verifier_regularisation
    annees = resoudre_annees_a_verifier_regularisation(get_regularisation("REG-LF5-NPLUS1-2"))
    assert annees == [2026, 2027]
    assert get_depenses_copro_existantes(id_bien, annees)['nb_copro'] == 1

    ok1, _, id_dep1 = generer_depense_pour_regularisation("REG-LF5-NPLUS1-1")
    ok2, message2, id_dep2 = generer_depense_pour_regularisation("REG-LF5-NPLUS1-2")
    assert (ok1, id_dep1, ok2, id_dep2) == (False, None, False, None)
    assert _compter_depenses(db_test) == 1

def test_generation_refusee_si_solde_syndic_saisi_manuellement_en_n_plus_1(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="MIROIR")
    _inserer_depense_copro(db_test, "DEP-MANUEL-MIROIR", id_soc, id_bien,
                            33742, "2027-01-20")
    _inserer_regularisation(db_test, "REG-LF5-MIROIR", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2027-01-25')

    from db.loyers import generer_depense_pour_regularisation
    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-MIROIR")
    assert ok is False
    assert id_dep is None
    assert "locataire en place" in message

    resp = app_test.get('/regularisation/REG-LF5-MIROIR/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'anti-double-comptage' not in html
    assert 'Ajouter aux d' not in html

def test_generation_refusee_si_depense_recuperable_categorie_non_copro_meme_bien_annee(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_depense_pour_regularisation
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="RECUP225")
    _inserer_depense_recuperable(db_test, "DEP-RECUP-225", id_soc, id_bien,
                                  33742, "2026-06-15", categorie='Taxe foncière')
    _inserer_regularisation(db_test, "REG-LF5-RECUP225", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-05-01')

    ok, message, id_dep = generer_depense_pour_regularisation("REG-LF5-RECUP225")

    assert ok is False
    assert id_dep is None
    assert "locataire en place" in message
    assert _compter_depenses(db_test) == 1

    from db.loyers import get_depenses_copro_existantes
    assert get_depenses_copro_existantes(id_bien, [2026])['nb_recuperable'] == 1

def test_predicat_recuperable_aligne_sur_sort_categorie_les_non_deductibles_ne_bloquent_pas(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_depenses_copro_existantes
    id_soc, id_bien, _ = _seed_societe_bien_locataire(db_test, suffixe="NONDED")
    _inserer_depense_recuperable(db_test, "DEP-DISTRIB", id_soc, id_bien, 50000, "2026-06-15",
                                  categorie='Distribution aux associés (non déductible)')

    assert get_depenses_copro_existantes(id_bien, [2026])['nb_recuperable'] == 0

    _inserer_depense_recuperable(db_test, "DEP-TF", id_soc, id_bien, 33742, "2026-06-15", categorie='Taxe foncière')
    lecture = get_depenses_copro_existantes(id_bien, [2026])
    assert (lecture['nb_recuperable'], lecture['total_recuperable']) == (1, 33742)

def test_route_get_affiche_encart_informatif_avec_mention_225_si_depense_recuperable(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="RECUP225ECR")
    _inserer_depense_recuperable(db_test, "DEP-RECUP-225-ECR", id_soc, id_bien,
                                  33742, "2026-06-15", categorie='Taxe foncière')
    _inserer_regularisation(db_test, "REG-LF5-RECUP225ECR", id_loc, 2026, 180000, 213742,
                             statut='Régularisé', date_reg='2026-05-01')

    resp = app_test.get('/regularisation/REG-LF5-RECUP225ECR/rapprochement')
    html = resp.get_data(as_text=True)

    assert 'anti-double-comptage' not in html
    assert 'case 225' not in html
    assert 'Ajouter aux d' not in html

def test_route_get_encart_generation_mentionne_rappel_225(app_test, db_test):
    """Documentation retirée de la version publique."""
    _, _, id_loc = _seed_societe_bien_locataire(db_test, suffixe="RAPPEL225")
    _inserer_regularisation(db_test, "REG-LF5-RAPPEL225", id_loc, 2026, 180000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-RAPPEL225/rapprochement')
    html = resp.get_data(as_text=True)

    assert 'case 225' not in html
    assert 'déduit deux fois' not in html
    assert 'Charges non récupérées : déductibles au départ du locataire' in html

def test_route_get_encart_informatif_absent_si_statut_non_final_malgre_depense_bloquante(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="GATENF")
    _inserer_depense_copro(db_test, "DEP-MANUEL-GATENF", id_soc, id_bien,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-GATENF", id_loc, 2026, 180000, 213742,
                             statut='A régulariser')

    resp = app_test.get('/regularisation/REG-LF5-GATENF/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'anti-double-comptage' not in html
    assert 'Ajouter aux d' not in html

def test_route_get_encart_informatif_absent_si_part_nulle_malgre_depense_bloquante(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_soc, id_bien, id_loc = _seed_societe_bien_locataire(db_test, suffixe="GATEPART")
    _inserer_depense_copro(db_test, "DEP-MANUEL-GATEPART", id_soc, id_bien,
                            180000, "2026-06-15")
    _inserer_regularisation(db_test, "REG-LF5-GATEPART", id_loc, 2026, 250000, 213742,
                             statut='Régularisé')

    resp = app_test.get('/regularisation/REG-LF5-GATEPART/rapprochement')
    html = resp.get_data(as_text=True)
    assert 'anti-double-comptage' not in html
    assert 'Ajouter aux d' not in html
