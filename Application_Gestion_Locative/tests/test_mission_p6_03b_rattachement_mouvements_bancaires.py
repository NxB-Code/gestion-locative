import sqlite3

from services.alimentation_pre_comptabilite import rattacher_releve_bancaire_controle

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

def _insert_compte(conn, id_compte, id_societe, archive=0):
    conn.execute(
        """
        INSERT INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque,
             reference_interne, compte_comptable, journal, actif, archive)
        VALUES (?, ?, ?, 'Banque Test', 'FR76 **** 0000', ?, '512100', 'BQ', 1, ?)
        """,
        (id_compte, id_societe, f"Compte {id_compte}", f"REF-{id_compte}", archive),
    )

def _insert_exercice(conn, id_exercice, id_societe, debut, fin, archive=0, statut="ouvert"):
    conn.execute(
        """
        INSERT INTO exercices_comptables
            (id_exercice, id_societe, date_debut, date_fin, libelle,
             statut, regime_fiscal, archive)
        VALUES (?, ?, ?, ?, ?, ?, '2072-IR', ?)
        """,
        (id_exercice, id_societe, debut, fin, f"Exercice {id_exercice}", statut, archive),
    )

def _insert_releve(conn, id_ligne, id_societe, date_operation="2026-05-10", montant=12345):
    conn.execute(
        """
        INSERT INTO releve_bancaire
            (id_ligne, id_societe, date_operation, libelle, montant, sens,
             id_compte, id_exercice, statut, id_transaction, id_transaction_matched)
        VALUES (?, ?, ?, ?, ?, 'credit', '', '', 'Rapproche', ?, ?)
        """,
        (
            id_ligne,
            id_societe,
            date_operation,
            f"Ligne {id_ligne}",
            montant,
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
        _insert_compte(conn, "BANK_A_ARCH", "SOC_A", archive=1)
        _insert_compte(conn, "BANK_B", "SOC_B")
        _insert_exercice(conn, "EX_A_2026", "SOC_A", "2026-01-01", "2026-12-31")
        _insert_exercice(conn, "EX_A_ARCH", "SOC_A", "2026-01-01", "2026-12-31", archive=1)
        _insert_exercice(conn, "EX_B_2026", "SOC_B", "2026-01-01", "2026-12-31")
        conn.commit()
    finally:
        conn.close()

def _get_releve(db_path, id_ligne):
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT id_ligne, id_societe, date_operation, montant, sens, statut,
                   id_compte, id_exercice, id_transaction, id_transaction_matched
            FROM releve_bancaire
            WHERE id_ligne = ?
            """,
            (id_ligne,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def test_service_rattachement_nominal_modifie_uniquement_compte_et_exercice(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_OK", "SOC_A")
        conn.commit()
    finally:
        conn.close()
    avant = _get_releve(db_test, "RB_OK")

    resultat = rattacher_releve_bancaire_controle("SOC_A", "RB_OK", "BANK_A", "EX_A_2026")

    apres = _get_releve(db_test, "RB_OK")
    assert resultat["ok"] is True
    assert resultat["modifie"] is True
    assert apres["id_compte"] == "BANK_A"
    assert apres["id_exercice"] == "EX_A_2026"
    for champ in ("montant", "sens", "date_operation", "statut", "id_transaction", "id_transaction_matched"):
        assert apres[champ] == avant[champ]

def test_service_refuse_compte_et_exercice_hors_entite_sans_ecriture(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_CROSS", "SOC_A")
        conn.commit()
    finally:
        conn.close()

    resultat = rattacher_releve_bancaire_controle("SOC_A", "RB_CROSS", "BANK_B", "EX_B_2026")

    assert resultat["ok"] is False
    assert resultat["modifie"] is False
    assert "compte bancaire d'une autre société" in resultat["erreurs"]
    assert "exercice comptable d'une autre société" in resultat["erreurs"]
    assert _get_releve(db_test, "RB_CROSS")["id_compte"] == ""
    assert _get_releve(db_test, "RB_CROSS")["id_exercice"] == ""

def test_service_refuse_date_hors_exercice_sans_ecriture(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_HORS_DATE", "SOC_A", date_operation="2027-01-01")
        conn.commit()
    finally:
        conn.close()

    resultat = rattacher_releve_bancaire_controle("SOC_A", "RB_HORS_DATE", "BANK_A", "EX_A_2026")

    assert resultat["ok"] is False
    assert "date de l'opération hors de l'exercice choisi" in resultat["erreurs"]
    assert _get_releve(db_test, "RB_HORS_DATE")["id_compte"] == ""
    assert _get_releve(db_test, "RB_HORS_DATE")["id_exercice"] == ""

def test_service_refuse_compte_ou_exercice_archive_sans_ecriture(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_ARCH", "SOC_A")
        conn.commit()
    finally:
        conn.close()

    resultat = rattacher_releve_bancaire_controle("SOC_A", "RB_ARCH", "BANK_A_ARCH", "EX_A_ARCH")

    assert resultat["ok"] is False
    assert "compte bancaire archivé" in resultat["erreurs"]
    assert "exercice comptable archivé" in resultat["erreurs"]
    assert _get_releve(db_test, "RB_ARCH")["id_compte"] == ""
    assert _get_releve(db_test, "RB_ARCH")["id_exercice"] == ""

def test_service_refuse_ligne_autre_societe_sans_ecriture(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_B", "SOC_B")
        conn.commit()
    finally:
        conn.close()

    resultat = rattacher_releve_bancaire_controle("SOC_A", "RB_B", "BANK_A", "EX_A_2026")

    assert resultat["ok"] is False
    assert "ligne de relevé d'une autre société" in resultat["erreurs"]
    assert _get_releve(db_test, "RB_B")["id_compte"] == ""
    assert _get_releve(db_test, "RB_B")["id_exercice"] == ""

def test_route_get_cockpit_affiche_options_filtrees_par_entite(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_UI", "SOC_A")
        _insert_releve(conn, "RB_UI_B", "SOC_B")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/cockpit/SOC_A?annee=2026&id_exercice=EX_A_2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'action="/comptabilite/cockpit/SOC_A/releve/RB_UI/rattacher"' in body
    assert 'name="csrf_token"' in body
    assert 'name="id_compte"' in body
    assert 'value="BANK_A"' in body
    assert 'value="EX_A_2026"' in body
    assert "BANK_B" not in body
    assert "EX_B_2026" not in body
    assert "BANK_A_ARCH" not in body
    assert "EX_A_ARCH" not in body
    assert "RB_UI_B" not in body

def test_route_get_cockpit_exercice_2025_seul_ne_rend_pas_formulaire_2026(app_test, db_test):
    conn = _connect(db_test)
    try:
        _insert_societe(conn, "SOC_2025_ONLY", "Societe 2025 seule")
        _insert_compte(conn, "BANK_2025_ONLY", "SOC_2025_ONLY")
        _insert_exercice(conn, "EX_2025_ONLY", "SOC_2025_ONLY", "2025-01-01", "2025-12-31")
        _insert_releve(conn, "RB_2026_NO_EX", "SOC_2025_ONLY")
        conn.commit()
    finally:
        conn.close()

    response = app_test.get("/comptabilite/cockpit/SOC_2025_ONLY?annee=2026")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "exercice couvrant 2026" in body
    assert 'name="id_compte"' not in body
    assert 'name="id_exercice_rattachement"' not in body
    assert 'value="EX_2025_ONLY"' not in body

def test_route_post_rattachement_nominal_preserve_filtres_et_champs_sensibles(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_POST", "SOC_A", montant=98765)
        conn.commit()
    finally:
        conn.close()
    avant = _get_releve(db_test, "RB_POST")

    response = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_POST/rattacher",
        data={
            "annee": "2026",
            "filtre_id_exercice": "EX_A_2026",
            "id_compte": "BANK_A",
            "id_exercice_rattachement": "EX_A_2026",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(
        "/comptabilite/cockpit/SOC_A?annee=2026&id_exercice=EX_A_2026"
    )
    apres = _get_releve(db_test, "RB_POST")
    assert apres["id_compte"] == "BANK_A"
    assert apres["id_exercice"] == "EX_A_2026"
    for champ in ("montant", "sens", "date_operation", "statut", "id_transaction", "id_transaction_matched"):
        assert apres[champ] == avant[champ]

def test_route_post_rattachement_invalide_refuse_sans_ecriture(app_test, db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_releve(conn, "RB_POST_BAD", "SOC_A")
        conn.commit()
    finally:
        conn.close()

    response = app_test.post(
        "/comptabilite/cockpit/SOC_A/releve/RB_POST_BAD/rattacher",
        data={
            "annee": "2026",
            "id_compte": "BANK_B",
            "id_exercice_rattachement": "EX_B_2026",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "Rattachement refusé" in response.get_data(as_text=True)
    assert _get_releve(db_test, "RB_POST_BAD")["id_compte"] == ""
    assert _get_releve(db_test, "RB_POST_BAD")["id_exercice"] == ""
