import sqlite3

from services.cockpit_pre_comptabilite import construire_cockpit_entite
from services.regles_pre_comptabilite import (
    appliquer_suggestion_releve,
    creer_regle_depuis_releve_rattache,
    normaliser_mot_cle,
    trouver_suggestion_pour_ligne,
)

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def _insert_societe(conn, id_societe, nom):
    conn.execute(
        """
        INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)
        VALUES (?, ?, 'SCI', 'IR', 0)
        """,
        (id_societe, nom),
    )

def _insert_compte(conn, id_compte, id_societe, archive=0, actif=1):
    conn.execute(
        """
        INSERT INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque,
             reference_interne, compte_comptable, journal, actif, archive)
        VALUES (?, ?, ?, 'Banque Test', 'FR76 **** 0000', ?, '512100', 'BQ', ?, ?)
        """,
        (id_compte, id_societe, f"Compte {id_compte}", f"REF-{id_compte}", actif, archive),
    )

def _insert_exercice(conn, id_exercice, id_societe, debut="2026-01-01", fin="2026-12-31"):
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle,
             statut, regime_fiscal, archive)
        VALUES (?, ?, ?, ?, ?, 'ouvert', '2072-IR', 0)
        """,
        (id_exercice, id_societe, debut, fin, f"Exercice {id_exercice}"),
    )

def _insert_releve(
    conn,
    id_ligne,
    id_societe,
    libelle="PRELEVEMENT ASSURANCE AXA",
    montant=-4500,
    date_operation="2026-02-10",
    sens="debit",
    id_compte="",
    id_exercice="",
    statut="Non rapproche",
):
    conn.execute(
        """
        INSERT INTO releve_bancaire
            (id_ligne, id_societe, date_operation, libelle, montant, sens,
             id_compte, id_exercice, statut, id_transaction, id_transaction_matched)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            id_ligne,
            id_societe,
            date_operation,
            libelle,
            montant,
            sens,
            id_compte,
            id_exercice,
            statut,
            f"TRX-{id_ligne}",
            f"MATCH-{id_ligne}",
        ),
    )

def _seed_socle(db_path):
    conn = _connect(db_path)
    try:
        _insert_societe(conn, "SOC_A", "Societe A")
        _insert_societe(conn, "SOC_B", "Societe B")
        _insert_compte(conn, "BANK_A", "SOC_A")
        _insert_compte(conn, "BANK_A_ALT", "SOC_A")
        _insert_compte(conn, "BANK_A_ARCH", "SOC_A", archive=1)
        _insert_compte(conn, "BANK_B", "SOC_B")
        _insert_exercice(conn, "EX_A_2026", "SOC_A")
        _insert_exercice(conn, "EX_B_2026", "SOC_B")
        conn.commit()
    finally:
        conn.close()

def _get_releve(db_path, id_ligne):
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT id_ligne, id_societe, date_operation, libelle, montant, sens,
                   id_compte, id_exercice, statut
            FROM releve_bancaire
            WHERE id_ligne = ?
            """,
            (id_ligne,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def _get_regles(db_path):
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id_regle, id_societe, mot_cle_normalise, sens, id_compte, actif, nb_usages
            FROM regles_pre_comptabilite
            ORDER BY id_compte, id_regle
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

def test_schema_regles_pre_compta_cree_table_et_index_unique(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        colonnes = {r["name"] for r in conn.execute("PRAGMA table_info(regles_pre_comptabilite)")}
        index = {r["name"] for r in conn.execute("PRAGMA index_list(regles_pre_comptabilite)")}
        _insert_releve(conn, "RB_SCHEMA", "SOC_A", id_compte="BANK_A", id_exercice="EX_A_2026")
        conn.commit()
    finally:
        conn.close()

    assert {"id_societe", "mot_cle_normalise", "sens", "id_compte", "actif"}.issubset(colonnes)
    assert "idx_regles_pre_compta_uniques_actives" in index
    assert normaliser_mot_cle("Prelevement ASSURANCE AXA!") == "prelevement assurance axa"

    premier = creer_regle_depuis_releve_rattache("SOC_A", "RB_SCHEMA", "BANK_A", "ASSURANCE AXA")
    doublon = creer_regle_depuis_releve_rattache("SOC_A", "RB_SCHEMA", "BANK_A", "assurance axa")

    assert premier["ok"] is True
    assert premier["cree"] is True
    assert doublon["ok"] is True
    assert doublon["cree"] is False
    assert len(_get_regles(db_test)) == 1

def test_memorisation_refuse_mot_cle_trop_court_sans_creer_regle(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_SHORT",
            "SOC_A",
            libelle="EDF",
            montant=-1200,
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        conn.commit()
    finally:
        conn.close()

    resultat = creer_regle_depuis_releve_rattache("SOC_A", "RB_SHORT", "BANK_A", "EDF")

    assert resultat["ok"] is False
    assert "mot-cle trop court" in resultat["erreurs"]
    assert _get_regles(db_test) == []

def test_route_memorise_explicitement_puis_suggere_sans_auto_appliquer(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_SOURCE", "SOC_A", libelle="PRELEVEMENT ASSURANCE AXA JANVIER")
        conn.commit()
    finally:
        conn.close()

    response = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_SOURCE/rattacher",
        data={
            "annee": "2026",
            "id_compte": "BANK_A",
            "id_exercice_rattachement": "EX_A_2026",
            "memoriser_regle": "1",
            "mot_cle_regle": "ASSURANCE AXA",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    regles = _get_regles(db_test)
    assert len(regles) == 1
    assert regles[0]["mot_cle_normalise"] == "assurance axa"
    assert regles[0]["id_compte"] == "BANK_A"

    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_NEXT", "SOC_A", libelle="PRELEVEMENT ASSURANCE AXA FEVRIER")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Suggestion" in body
    assert "Compte BANK_A / Exercice EX_A_2026" in body
    assert "/comptabilite/cockpit/SOC_A/releve/RB_NEXT/suggestion/appliquer" in body
    assert 'name="confirmation_metier" value=""' in body
    assert "Il sortira des mouvements" in body
    assert _get_releve(db_test, "RB_NEXT")["id_compte"] == ""
    assert _get_releve(db_test, "RB_NEXT")["id_exercice"] == ""

def test_post_application_suggestion_reutilise_controle_et_preserve_statut(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_RULE",
            "SOC_A",
            libelle="PRELEVEMENT ASSURANCE AXA JANVIER",
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        _insert_releve(conn, "RB_APPLY", "SOC_A", libelle="PRELEVEMENT ASSURANCE AXA MARS")
        conn.commit()
    finally:
        conn.close()
    regle = creer_regle_depuis_releve_rattache("SOC_A", "RB_RULE", "BANK_A", "ASSURANCE AXA")["regle"]
    avant = _get_releve(db_test, "RB_APPLY")

    refus = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_APPLY/suggestion/appliquer",
        data={
            "annee": "2026",
            "id_regle": regle["id_regle"],
        },
        follow_redirects=False,
    )

    assert refus.status_code == 302
    assert _get_releve(db_test, "RB_APPLY") == avant
    assert _get_regles(db_test)[0]["nb_usages"] == 0

    response = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_APPLY/suggestion/appliquer",
        data={
            "annee": "2026",
            "id_regle": regle["id_regle"],
            "confirmation_metier": "1",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    apres = _get_releve(db_test, "RB_APPLY")
    assert apres["id_compte"] == "BANK_A"
    assert apres["id_exercice"] == "EX_A_2026"
    assert apres["statut"] == avant["statut"]
    assert _get_regles(db_test)[0]["nb_usages"] == 1

def test_post_application_suggestion_refuse_ligne_deja_rattachee(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_RULE_GUARD",
            "SOC_A",
            libelle="PRELEVEMENT ASSURANCE AXA JANVIER",
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        _insert_releve(
            conn,
            "RB_ALREADY_LINKED",
            "SOC_A",
            libelle="PRELEVEMENT ASSURANCE AXA AVRIL",
            id_compte="BANK_A_ALT",
            id_exercice="EX_A_2026",
        )
        conn.commit()
    finally:
        conn.close()
    regle = creer_regle_depuis_releve_rattache(
        "SOC_A",
        "RB_RULE_GUARD",
        "BANK_A",
        "ASSURANCE AXA",
    )["regle"]

    response = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_ALREADY_LINKED/suggestion/appliquer",
        data={
            "annee": "2026",
            "id_regle": regle["id_regle"],
            "confirmation_metier": "1",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    apres = _get_releve(db_test, "RB_ALREADY_LINKED")
    assert apres["id_compte"] == "BANK_A_ALT"
    assert apres["id_exercice"] == "EX_A_2026"
    assert _get_regles(db_test)[0]["nb_usages"] == 0

    resultat = appliquer_suggestion_releve("SOC_A", "RB_ALREADY_LINKED", regle["id_regle"])
    assert resultat["ok"] is False
    assert resultat["modifie"] is False
    assert "releve bancaire deja rattache" in resultat["erreurs"]

def test_conflit_plusieurs_regles_est_visible_et_non_applicable(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_CONFLIT_A",
            "SOC_A",
            libelle="VIREMENT SYNDIC TEST A",
            montant=-1000,
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        _insert_releve(
            conn,
            "RB_CONFLIT_B",
            "SOC_A",
            libelle="VIREMENT SYNDIC TEST B",
            montant=-1000,
            id_compte="BANK_A_ALT",
            id_exercice="EX_A_2026",
        )
        _insert_releve(conn, "RB_CONFLIT", "SOC_A", libelle="VIREMENT SYNDIC TEST AVRIL", montant=-1000)
        conn.commit()
    finally:
        conn.close()
    regle_a = creer_regle_depuis_releve_rattache("SOC_A", "RB_CONFLIT_A", "BANK_A", "SYNDIC TEST")["regle"]
    creer_regle_depuis_releve_rattache("SOC_A", "RB_CONFLIT_B", "BANK_A_ALT", "SYNDIC TEST")

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026")
    body = response.get_data(as_text=True)

    assert "À arbitrer" in body
    assert "/releve/RB_CONFLIT/suggestion/appliquer" not in body

    resultat = appliquer_suggestion_releve("SOC_A", "RB_CONFLIT", regle_a["id_regle"])

    assert resultat["ok"] is False
    assert "plusieurs regles correspondent" in resultat["erreurs"]
    assert _get_releve(db_test, "RB_CONFLIT")["id_compte"] == ""

def test_suggestions_isolees_par_entite(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_A_RULE",
            "SOC_A",
            libelle="PRELEVEMENT ASSURANCE AXA",
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        _insert_releve(conn, "RB_B_NEXT", "SOC_B", libelle="PRELEVEMENT ASSURANCE AXA")
        conn.commit()
    finally:
        conn.close()
    creer_regle_depuis_releve_rattache("SOC_A", "RB_A_RULE", "BANK_A", "ASSURANCE AXA")

    cockpit_b = construire_cockpit_entite("SOC_B", 2026)
    mouvement_b = cockpit_b["mouvements_alimentation_a_verifier"][0]

    assert mouvement_b["id_ligne"] == "RB_B_NEXT"
    assert mouvement_b["suggestion_regle"]["statut"] == "aucune"
    assert "BANK_A" not in str(cockpit_b)

def test_suggestion_compte_archive_non_applicable_sans_ecriture(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(
            conn,
            "RB_ARCH_RULE",
            "SOC_A",
            libelle="FRAIS BANQUE ARCHIVE",
            montant=-900,
            id_compte="BANK_A",
            id_exercice="EX_A_2026",
        )
        _insert_releve(conn, "RB_ARCH_NEXT", "SOC_A", libelle="FRAIS BANQUE ARCHIVE MAI", montant=-900)
        conn.commit()
    finally:
        conn.close()
    creer_regle_depuis_releve_rattache("SOC_A", "RB_ARCH_RULE", "BANK_A", "BANQUE ARCHIVE")
    conn = _connect(db_test)
    try:
        conn.execute("UPDATE comptes_bancaires SET archive = 1 WHERE id_compte = 'BANK_A'")
        conn.commit()
    finally:
        conn.close()

    suggestion = trouver_suggestion_pour_ligne("SOC_A", _get_releve(db_test, "RB_ARCH_NEXT"))
    resultat = appliquer_suggestion_releve("SOC_A", "RB_ARCH_NEXT", suggestion.get("id_regle"))

    assert suggestion["statut"] == "a_verifier"
    assert "compte bancaire archivé" in suggestion["erreurs"]
    assert resultat["ok"] is False
    assert _get_releve(db_test, "RB_ARCH_NEXT")["id_compte"] == ""
