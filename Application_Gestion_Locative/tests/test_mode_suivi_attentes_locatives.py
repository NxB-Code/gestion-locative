import sqlite3

from db.loyers import (
    get_avis_envoi_mois,
    get_echeances,
    get_impayes,
    get_quittances_envoi_mois,
    get_quittances_unifiees,
)
from services.cloture_mensuelle_directe import construire_cloture_mensuelle_locatif_direct
from services.comptabilite_alertes import flux_non_rapproches, loyers_non_encaisses
from services.preparation_fiscale_assistee import (
    construire_export_csv_assistee,
    get_preparation_fiscale_assistee,
)

MODES = {
    "complete": "suivi_complet",
    "limite": "suivi_locatif_limite",
    "bank": "suivi_bancaire",
    "patrimoine": "suivi_patrimonial_veille",
}

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def _seed_societe_mode(conn, suffix, mode_suivi):
    id_societe = f"soc_{suffix}"
    id_bien = f"bien_{suffix}"
    id_locataire = f"loc_{suffix}"
    conn.execute(
        """
        INSERT INTO societes (
            id_societe, nom_societe, siren, forme_juridique,
            regime_fiscal, regime_fiscal_2026, mode_suivi_defaut, archive
        ) VALUES (?, ?, ?, 'SCI', 'IR', '2072-IR', ?, 0)
        """,
        (id_societe, f"SCI {suffix}", f"SIREN-{suffix}", mode_suivi),
    )
    conn.execute(
        """
        INSERT INTO biens (
            id_bien, id_societe, adresse_complete, usage_bien,
            type_lot, regime_location, statut_bien, surface_m2,
            loyer_hc_base, charges_base, valeur_achat, archive, gestion_deleguee
        ) VALUES (?, ?, ?, 'habitation_nu', 'Appartement', 'Vide', 'Occupe',
                  40, 70000, 10000, 20000000, 0, 0)
        """,
        (id_bien, id_societe, f"{suffix} rue Test"),
    )
    conn.execute(
        """
        INSERT INTO locataires (
            id_locataire, id_bien_affecte, identite_complete, email_contact,
            date_entree_bail, date_expiration_bail, statut_locataire,
            loyer_hc_bail, charges_bail, loyer_hc_indexe,
            charges_actuelles, archive
        ) VALUES (?, ?, ?, ?, '2026-01-01', '2026-06-30', 'Actif',
                  70000, 10000, 70000, 10000, 0)
        """,
        (id_locataire, id_bien, f"Loc {suffix}", f"{suffix}@example.test"),
    )
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, archive,
            rapproche
        ) VALUES (?, '2026-03', ?, 70000, 10000, 80000, 80000,
                  '2026-03-05', 0, 'Soldé', 'Quittance', ?, 0, 0)
        """,
        (f"flux_paid_{suffix}", id_locataire, f"Q-{suffix}"),
    )
    conn.execute(
        """
        INSERT INTO flux_financiers (
            id_transaction, mois_facturation, id_locataire,
            loyer_hc_appele, charges_appelees, total_appele,
            total_encaisse_reel, date_encaissement, solde_comptable,
            statut_paiement, type_document, numero_quittance, archive,
            rapproche
        ) VALUES (?, '2026-01', ?, 70000, 10000, 80000, 0,
                  '', 80000, 'En attente', 'Quittance', ?, 0, 0)
        """,
        (f"flux_due_{suffix}", id_locataire, f"QD-{suffix}"),
    )
    conn.execute(
        """
        INSERT INTO documents (
            id_document, type_entite, id_entite, type_document, nom_fichier,
            date_emission, date_expiration, statut, archive
        ) VALUES (?, 'bien', ?, 'dpe', ?, '2026-01-01', '2026-05-20', 'Valide', 0)
        """,
        (f"doc_{suffix}", id_bien, f"doc_{suffix}.pdf"),
    )
    conn.execute(
        """
        INSERT INTO travaux (
            id_travaux, id_bien, date_debut, date_fin, description,
            montant_ttc, statut
        ) VALUES (?, ?, '2026-05-01', '2026-05-20', ?, 120000, 'En cours')
        """,
        (f"trav_{suffix}", id_bien, f"Travaux {suffix}"),
    )
    return {"societe": id_societe, "bien": id_bien, "locataire": id_locataire}

def _seed_modes(db_path):
    conn = _connect(db_path)
    try:
        refs = {
            suffix: _seed_societe_mode(conn, suffix, mode)
            for suffix, mode in MODES.items()
        }
        conn.commit()
        return refs
    finally:
        conn.close()

def _ids(rows, key):
    return {row[key] for row in rows}

def test_avis_quittances_relances_excluent_bancaire_et_patrimonial(db_test):
    refs = _seed_modes(db_test)

    avis = _ids(get_avis_envoi_mois("2026-03"), "id_locataire")
    quittances_mois = _ids(get_quittances_envoi_mois("2026-03"), "id_transaction")
    quittances = _ids(
        [q for q in get_quittances_unifiees() if q["source"] == "generee"],
        "id_ref",
    )
    impayes = _ids(get_impayes(), "id_locataire")

    assert avis == {refs["complete"]["locataire"], refs["limite"]["locataire"]}

    assert quittances_mois == set()
    quittances_janvier = _ids(get_quittances_envoi_mois("2026-01"), "id_transaction")
    assert quittances_janvier == {"flux_due_complete", "flux_due_limite"}
    assert {"flux_due_complete", "flux_due_limite"}.issubset(quittances)
    assert not {"flux_paid_complete", "flux_paid_limite"} & quittances
    assert "flux_paid_bank" not in quittances and "flux_due_bank" not in quittances
    assert "flux_paid_patrimoine" not in quittances and "flux_due_patrimoine" not in quittances
    assert impayes == {refs["complete"]["locataire"], refs["limite"]["locataire"]}

def test_echeances_separent_locatif_bancaire_et_patrimonial(db_test):
    _seed_modes(db_test)

    echeances = get_echeances()
    par_societe = {}
    for echeance in echeances:
        par_societe.setdefault(echeance["id_societe"], set()).add(echeance["type_echeance"])

    assert {"flux", "bail", "document", "travaux"}.issubset(par_societe["soc_complete"])
    assert {"flux", "bail", "document", "travaux"}.issubset(par_societe["soc_limite"])
    assert par_societe.get("soc_bank", set()) == set()
    assert par_societe["soc_patrimoine"] == {"document", "travaux"}

def test_cp10_ne_construit_pas_de_lignes_locatives_bancaires_ou_patrimoniales(db_test):
    refs = _seed_modes(db_test)

    vue = construire_cloture_mensuelle_locatif_direct("2026-03")
    ids = {ligne["id_locataire"] for ligne in vue["lignes"]}

    assert ids == {refs["complete"]["locataire"], refs["limite"]["locataire"]}

def test_comptabilite_garde_banque_sans_exigence_locative(db_test):
    refs = _seed_modes(db_test)

    loyers = _ids(loyers_non_encaisses(annee=2026, limite_jours=0), "id_locataire")
    flux = _ids(flux_non_rapproches(annee=2026), "id_flux")

    assert loyers == {refs["complete"]["locataire"], refs["limite"]["locataire"]}
    assert flux == {"flux_paid_complete", "flux_paid_bank"}

def _seed_fiscal_mode(db_path, suffix, mode_suivi):
    conn = _connect(db_path)
    try:
        refs = _seed_societe_mode(conn, suffix, mode_suivi)
        conn.execute(
            """
            INSERT INTO associes (
                id_associe, id_societe, nom_complet, qualite,
                nb_parts, pourcentage, statut
            ) VALUES (?, ?, ?, 'Associe', 100, 100.0, 'Actif')
            """,
            (f"ass_{suffix}", refs["societe"], f"Associe {suffix}"),
        )
        conn.execute(
            """
            INSERT INTO depenses (
                id_depense, id_societe, id_bien, date_depense, montant,
                categorie, recuperable, archive
            ) VALUES (?, ?, ?, '2026-03-15', 120000, 'Taxe fonciere', 0, 0)
            """,
            (f"dep_{suffix}", refs["societe"], refs["bien"]),
        )
        conn.execute(
            """
            INSERT INTO comptes_bancaires (
                id_compte, id_societe, libelle, banque, iban_masque,
                reference_interne, compte_comptable, journal, actif, archive
            ) VALUES (?, ?, ?, 'Banque Test', 'FR76 **** 0000', ?, '512100', 'BQ', 1, 0)
            """,
            (
                f"bank_{suffix}",
                refs["societe"],
                f"Compte {suffix}",
                f"REF-{suffix}",
            ),
        )
        conn.execute(
            """
            INSERT INTO exercices_comptables (
                id_exercice, id_societe, date_debut, date_fin, libelle,
                statut, regime_fiscal, archive
            ) VALUES (?, ?, '2026-01-01', '2026-12-31', ?, 'ouvert', '2072-IR', 0)
            """,
            (f"ex_{suffix}_2026", refs["societe"], f"Exercice {suffix}"),
        )
        conn.execute(
            """
            INSERT INTO releve_bancaire (
                id_ligne, id_societe, date_operation, libelle, montant, sens,
                id_compte, id_exercice, statut
            ) VALUES (?, ?, '2026-04-10', ?, 99000, 'credit', ?, ?, 'Non rapproche')
            """,
            (
                f"rb_{suffix}",
                refs["societe"],
                f"Ligne {suffix}",
                f"bank_{suffix}",
                f"ex_{suffix}_2026",
            ),
        )
        conn.commit()
    finally:
        conn.close()

def test_fiscalite_assistee_masque_p6_profond_en_locatif_limite(db_test):
    _seed_fiscal_mode(db_test, "fisc_limite", "suivi_locatif_limite")

    dossier = get_preparation_fiscale_assistee("soc_fisc_limite", 2026)
    preuves = dossier["preuves_p6"]
    controle = preuves["controle_qualite_fiscale"]
    export = construire_export_csv_assistee("soc_fisc_limite", 2026)

    assert preuves["mode_suivi"] == "suivi_locatif_limite"
    assert preuves["releve_bancaire"]["non_rapproches"] == 0
    assert preuves["flux_locatifs"]["non_rapproches"] == 0
    assert preuves["regularisations"]["a_rapprocher"] == 0
    codes = {p["code"] for p in controle["points"]}
    assert not {
        "releve_bancaire_non_rapproche",
        "flux_non_rapproches",
        "regularisations_a_rapprocher",
        "depenses_sans_bien",
    } & codes
    assert "Releves bancaires non rapproches" not in export
    assert "Flux encaisses non rapproches" not in export

def test_fiscalite_assistee_bancaire_garde_rapprochements_sans_documents_fiscaux(db_test):
    _seed_fiscal_mode(db_test, "fisc_bank", "suivi_bancaire")

    dossier = get_preparation_fiscale_assistee("soc_fisc_bank", 2026)
    preuves = dossier["preuves_p6"]
    points = {p["code"] for p in preuves["controle_qualite_fiscale"]["points"]}

    assert preuves["mode_suivi"] == "suivi_bancaire"
    assert preuves["releve_bancaire"]["non_rapproches"] == 1
    assert "releve_bancaire_non_rapproche" in points
    assert "documents_manquants" not in points
