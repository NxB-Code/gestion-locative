"""Documentation retirée de la version publique."""

from __future__ import annotations

import os
import sqlite3
import sys
import io

_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

def _insert_societe(conn: sqlite3.Connection, id_societe: str) -> None:
    conn.execute(
        "INSERT INTO societes (id_societe, nom_societe, archive) VALUES (?, ?, 0)",
        (id_societe, f"Soc {id_societe}"),
    )

def _insert_bien(conn: sqlite3.Connection, id_bien: str, id_societe: str) -> None:
    conn.execute(
        """
        INSERT INTO biens
            (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, archive)
        VALUES (?, ?, ?, 50, 70000, 0)
        """,
        (id_bien, id_societe, f"{id_bien} adresse"),
    )

def _insert_locataire(conn: sqlite3.Connection, id_locataire: str, id_bien: str) -> None:
    conn.execute(
        """
        INSERT INTO locataires
            (id_locataire, identite_complete, id_bien_affecte, statut_locataire)
        VALUES (?, ?, ?, 'Actif')
        """,
        (id_locataire, f"Loc {id_locataire}", id_bien),
    )

def _insert_flux(conn: sqlite3.Connection, id_transaction: str, id_locataire: str, mois: str) -> None:
    conn.execute(
        """
        INSERT INTO flux_financiers
            (id_transaction, mois_facturation, id_locataire, total_appele,
             total_encaisse_reel, statut_paiement, archive, rapproche)
        VALUES (?, ?, ?, 10000, 0, 'En attente', 0, 0)
        """,
        (id_transaction, mois, id_locataire),
    )

def _insert_releve(
    conn: sqlite3.Connection,
    id_ligne: str,
    id_societe: str,
    date_operation: str,
    montant: int,
    reference_banque: str = '',
) -> None:
    conn.execute(
        """
        INSERT INTO releve_bancaire
            (id_ligne, id_societe, date_operation, libelle, montant, sens,
             statut, reference_banque, id_transaction, id_transaction_matched)
        VALUES (?, ?, ?, 'LIB TEST', ?, 'debit', 'Non rapproche', ?, '', '')
        """,
        (id_ligne, id_societe, date_operation, montant, reference_banque),
    )

def test_c1_creer_rapprochement_refuse_inter_entite(db_test):
    from db.rapprochement_regularisation import creer_rapprochement_generique

    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        _insert_bien(conn, "BIEN_A", "SOC_A")
        conn.execute(
            """
            INSERT INTO depenses
                (id_depense, id_societe, id_bien, date_depense, libelle, montant, reference, archive)
            VALUES ('DEP_A', 'SOC_A', 'BIEN_A', '2026-03-10', 'AF', 10000, 'REF-AF', 0)
            """
        )
        _insert_releve(conn, "RB_B", "SOC_B", "2026-03-10", -10000, reference_banque="REF-AF")
        conn.commit()
    finally:
        conn.close()

    try:
        creer_rapprochement_generique(
            type_origine='appel_fonds_syndic',
            id_origine='DEP_A',
            type_flux='releve_bancaire',
            id_flux='RB_B',
            montant_centimes=10000,
        )
        assert False, "Un rapprochement inter-entite doit etre refuse"
    except ValueError as exc:

        assert "relèvent de sociétés différentes" in str(exc)

def test_c2_propositions_limitees_a_entite_origine(db_test):
    from services.rapprochement_propositions import proposer_pour_origine

    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        _insert_bien(conn, "BIEN_A", "SOC_A")
        conn.execute(
            """
            INSERT INTO depenses
                (id_depense, id_societe, id_bien, date_depense, libelle, montant, reference, archive)
            VALUES ('DEP_A', 'SOC_A', 'BIEN_A', '2026-03-10', 'AF', 10000, 'REF-AF', 0)
            """
        )
        _insert_releve(conn, "RB_A", "SOC_A", "2026-03-11", -10000, reference_banque="REF-AF")
        _insert_releve(conn, "RB_B", "SOC_B", "2026-03-11", -10000, reference_banque="REF-AF")
        conn.commit()
    finally:
        conn.close()

    candidats = proposer_pour_origine('appel_fonds_syndic', 'DEP_A')
    ids_flux = {c['id_flux'] for c in candidats}
    assert "RB_A" in ids_flux
    assert "RB_B" not in ids_flux

def test_c3_document_sans_entite_resolue_en_a_verifier(db_test):
    from services.rapprochement_propositions import diagnostiquer_origine_rapprochement

    conn = sqlite3.connect(db_test)
    try:
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier, date_emission)
            VALUES ('DOC_ORPHAN', 'locataire', '', 'autre', 'doc.pdf', '2026-03-01')
            """
        )
        conn.commit()
    finally:
        conn.close()

    diag = diagnostiquer_origine_rapprochement('document', 'DOC_ORPHAN')
    assert diag['ok'] is False
    assert diag['statut'] == 'a_verifier'

def test_c4_matcher_refuse_inter_entite(db_test, app_test):
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn, "SOC_A")
        _insert_societe(conn, "SOC_B")
        _insert_bien(conn, "BIEN_A", "SOC_A")
        _insert_bien(conn, "BIEN_B", "SOC_B")
        _insert_locataire(conn, "LOC_A", "BIEN_A")
        _insert_locataire(conn, "LOC_B", "BIEN_B")
        _insert_flux(conn, "TRX_B", "LOC_B", "2026-03")
        _insert_releve(conn, "RB_A", "SOC_A", "2026-03-05", 10000)
        conn.commit()
    finally:
        conn.close()

    resp = app_test.post("/rapprochement/RB_A/matcher", data={"id_transaction": "TRX_B"})
    assert resp.status_code in (302, 303)

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        rb = conn.execute(
            "SELECT COALESCE(id_transaction, '') AS id_transaction FROM releve_bancaire WHERE id_ligne='RB_A'"
        ).fetchone()
        fl = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction='TRX_B'"
        ).fetchone()
    finally:
        conn.close()

    assert rb["id_transaction"] == ''
    assert int(fl["rapproche"] or 0) == 0

def test_c4_matcher_refuse_hors_periode(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        _insert_societe(conn, "SOC_A")
        _insert_bien(conn, "BIEN_A", "SOC_A")
        _insert_locataire(conn, "LOC_A", "BIEN_A")
        _insert_flux(conn, "TRX_A", "LOC_A", "2026-04")
        conn.execute("UPDATE flux_financiers SET loyer_hc_appele = 10000, charges_appelees = 0 WHERE id_transaction='TRX_A'")
        _insert_releve(conn, "RB_A", "SOC_A", "2026-03-05", 10000)
        conn.commit()
    finally:
        conn.close()

    resp = app_test.post("/rapprochement/RB_A/matcher", data={"id_transaction": "TRX_A"})
    assert resp.status_code in (302, 303)

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        rb = conn.execute(
            "SELECT COALESCE(id_transaction, '') AS id_transaction FROM releve_bancaire WHERE id_ligne='RB_A'"
        ).fetchone()
        fl = conn.execute(
            "SELECT rapproche FROM flux_financiers WHERE id_transaction='TRX_A'"
        ).fetchone()
        paiements = conn.execute(
            "SELECT date_paiement, montant_paye FROM flux_paiements_details WHERE id_transaction='TRX_A'"
        ).fetchall()
    finally:
        conn.close()

    assert rb["id_transaction"] == 'TRX_A'
    assert int(fl["rapproche"] or 0) == 1
    assert [tuple(p) for p in paiements] == [('2026-03-05', 10000)]

def test_c6_upload_csv_rejette_lignes_ambigues_avec_message_explicite(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date;Libelle;Montant\n"
        ";Sans date;10,00\n"
        "2026-03-02;Sans montant;\n"
        "03/03/2026;Ligne valide;15,00\n"
    )
    resp = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve.csv"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code in (302, 303)

    with app_test.session_transaction() as sess:
        flashes = sess.get("_flashes") or []
    msg = " ".join(message for _, message in flashes)
    categories = {category for category, _ in flashes}

    assert "warning" in categories
    assert "à vérifier" in msg
    assert "récapitulatif" in msg

    from database import get_rapport_import

    id_import = resp.headers["Location"].rstrip("/").rsplit("/", 1)[-1]
    rapport = get_rapport_import(id_import)
    rejets_txt = " ".join(rapport["rejets"])
    assert "Ligne 2" in rejets_txt
    assert "Ligne 3" in rejets_txt

    conn = sqlite3.connect(db_test)
    try:
        nb_releves = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE id_societe = 'SOC_A'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert nb_releves == 1

def test_c6_upload_csv_debit_credit_invalide_rejete_et_ligne_valide_importee(db_test, app_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_A")
        conn.commit()
    finally:
        conn.close()

    csv_body = (
        "Date;Libelle;Debit;Credit;Reference\n"
        "03/03/2026;Ligne invalide;abc;;REF-DC-BAD\n"
        "04/03/2026;Ligne valide;;20,00;REF-DC-OK\n"
    )
    resp = app_test.post(
        "/rapprochement/upload",
        data={
            "id_societe": "SOC_A",
            "fichier": (io.BytesIO(csv_body.encode("utf-8")), "releve_dc.csv"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code in (302, 303)

    with app_test.session_transaction() as sess:
        flashes = sess.get("_flashes") or []
    msg = " ".join(message for _, message in flashes)

    assert "à vérifier" in msg
    assert "erreur inattendue" not in msg

    from database import get_rapport_import

    id_import = resp.headers["Location"].rstrip("/").rsplit("/", 1)[-1]
    rapport = get_rapport_import(id_import)
    rejets_txt = " ".join(rapport["rejets"])
    assert "Ligne 2: montant absent ou invalide — à vérifier." in rejets_txt

    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    try:
        releves = conn.execute(
            """
            SELECT libelle, montant, reference_banque
            FROM releve_bancaire
            WHERE id_societe = 'SOC_A'
            ORDER BY date_operation
            """
        ).fetchall()
    finally:
        conn.close()

    assert len(releves) == 1
    assert releves[0]["libelle"] == "Ligne valide"
    assert int(releves[0]["montant"]) == 2000
    assert releves[0]["reference_banque"] == "REF-DC-OK"

def test_c8_alertes_erreur_affiche_a_verifier_sans_faux_vert(app_test, monkeypatch):
    import services.comptabilite_alertes as compta_alertes

    def _boom(*args, **kwargs):
        raise RuntimeError("erreur_forcee_test")

    monkeypatch.setattr(compta_alertes, "loyers_non_encaisses", _boom)

    rv = app_test.get("/comptabilite/alertes?annee=2026")
    assert rv.status_code == 200

    contenu = rv.data.decode("utf-8")
    assert "à vérifier" in contenu
    assert "erreur technique lors du calcul des alertes" in contenu.lower()
    assert "Aucune alerte" not in contenu
