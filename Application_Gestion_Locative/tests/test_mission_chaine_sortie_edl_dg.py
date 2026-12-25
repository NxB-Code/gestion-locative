import io
import sqlite3

import pytest

def _seed_locataire_sortie(db_path, id_locataire="LOC-SORTIE-A", id_bien="BIEN-SORTIE-A"):
    conn = sqlite3.connect(db_path)
    conn.execute("""
        INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive)
        VALUES ('soc_sortie', 'SCI Sortie Test', 0)
    """)
    conn.execute("""
        INSERT OR IGNORE INTO biens
            (id_bien, id_societe, adresse_complete, loyer_hc_base,
             charges_base, surface_m2, statut_bien, archive)
        VALUES (?, 'soc_sortie', '12 rue Sortie Test', 80000,
                5000, 45.0, 'Loué', 0)
    """, (id_bien,))
    conn.execute("""
        INSERT OR IGNORE INTO locataires
            (id_locataire, identite_complete, id_bien_affecte,
             date_entree_bail, date_expiration_bail, statut_locataire,
             loyer_hc_bail, charges_bail, depot_garantie,
             loyer_hc_indexe, charges_actuelles)
        VALUES (?, 'Alice Sortie', ?, '2025-01-01', '',
                'Actif', 80000, 5000, 80000, 80000, 5000)
    """, (id_locataire, id_bien))
    conn.commit()
    conn.close()
    return id_locataire, id_bien

def _post_sortie(client, id_locataire, extra=None):
    data = {
        "date_sortie": "2026-05-02",
        "dg_montant": "0",
        "dg_loyers": "0",
        "dg_degradations": "0",
        "dg_nettoyage": "0",
        "dg_autres": "0",
        "statut_dg": "En cours",
        "remise_cles": "2026-05-02",
        "notes_edl": "RAS",
    }
    if extra:
        data.update(extra)
    return client.post(f"/locataires/{id_locataire}/sortie", data=data)

def test_sortie_sans_edl_valide_exige_exception_note(app_test, db_test, monkeypatch):
    id_locataire, _id_bien = _seed_locataire_sortie(db_test)
    monkeypatch.setattr(
        "db.loyers.calculer_charges_reelles",
        lambda *_args, **_kwargs: {"ecart": 0},
    )

    response = _post_sortie(app_test, id_locataire)

    assert response.status_code == 200
    assert "EDL de sortie absent ou non valide" in response.get_data(as_text=True)
    conn = sqlite3.connect(db_test)
    statut = conn.execute(
        "SELECT statut_locataire FROM locataires WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()[0]
    nb_rest = conn.execute(
        "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()[0]
    conn.close()
    assert statut == "Actif"
    assert nb_rest == 0

def test_sortie_sans_edl_valide_accepte_exception_note_obligatoire(app_test, db_test, monkeypatch):
    id_locataire, _id_bien = _seed_locataire_sortie(db_test, "LOC-SORTIE-B", "BIEN-SORTIE-B")
    monkeypatch.setattr(
        "db.loyers.calculer_charges_reelles",
        lambda *_args, **_kwargs: {"ecart": 0},
    )

    response = _post_sortie(app_test, id_locataire, {
        "exception_edl_sortie": "on",
        "exception_edl_note": "EDL papier signe, numerisation en attente.",
    })

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    loc = conn.execute(
        "SELECT statut_locataire FROM locataires WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()
    rest = conn.execute(
        "SELECT notes FROM restitutions_dg WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()
    conn.close()
    assert loc["statut_locataire"] == "Sorti"
    assert "Exception EDL sortie" in rest["notes"]
    assert "numerisation en attente" in rest["notes"]

def test_page_sortie_affiche_statut_edl_liens_et_comparaison(app_test, db_test):
    id_locataire, id_bien = _seed_locataire_sortie(db_test, "LOC-SORTIE-C", "BIEN-SORTIE-C")
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT INTO etats_lieux
            (id_locataire, id_bien, type_edl, date_edl, statut,
             document_chemin, document_nom_affiche)
        VALUES (?, ?, 'Entree', '2025-01-01', 'Validé',
                'edl/entree.pdf', 'entree.pdf')
    """, (id_locataire, id_bien))
    conn.execute("""
        INSERT INTO etats_lieux
            (id_locataire, id_bien, type_edl, date_edl, statut,
             document_chemin, document_nom_affiche)
        VALUES (?, ?, 'Sortie', '2026-05-02', 'Signé',
                'edl/sortie.pdf', 'sortie.pdf')
    """, (id_locataire, id_bien))
    conn.commit()
    conn.close()

    response = app_test.get(f"/locataires/{id_locataire}/sortie")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Statut EDL sortie" in html
    assert "Signé" in html
    assert f"/bien/{id_bien}/edl/nouveau" in html
    assert f"/bien/{id_bien}/edl" in html
    assert f"/edl/comparer/{id_locataire}/{id_bien}" in html

    assert f"/dg/{id_locataire}" not in html
    assert _post_sortie(app_test, id_locataire).status_code == 302
    html = app_test.get(f"/locataires/{id_locataire}/sortie").get_data(as_text=True)
    assert f'href="/dg/{id_locataire}' in html

def test_sortie_edl_valide_dg_positif_renseigne_depot_initial(app_test, db_test, monkeypatch):
    id_locataire, id_bien = _seed_locataire_sortie(db_test, "LOC-SORTIE-D", "BIEN-SORTIE-D")
    conn = sqlite3.connect(db_test)
    conn.execute("""
        INSERT INTO etats_lieux
            (id_locataire, id_bien, type_edl, date_edl, statut,
             document_chemin, document_nom_affiche)
        VALUES (?, ?, 'Sortie', '2026-05-02', 'Signé',
                'edl/sortie.pdf', 'sortie.pdf')
    """, (id_locataire, id_bien))
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        "db.loyers.calculer_charges_reelles",
        lambda *_args, **_kwargs: {"ecart": 0},
    )

    response = _post_sortie(app_test, id_locataire, {"dg_montant": "800.00"})

    assert response.status_code == 302
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    loc = conn.execute(
        "SELECT statut_locataire FROM locataires WHERE id_locataire=?",
        (id_locataire,),
    ).fetchone()
    rest = conn.execute(
        """SELECT depot_initial, montant_dg, montant_restitue
           FROM restitutions_dg WHERE id_locataire=?""",
        (id_locataire,),
    ).fetchone()
    conn.close()
    assert loc["statut_locataire"] == "Sorti"
    assert rest["depot_initial"] == 80000
    assert rest["montant_dg"] == 80000
    assert rest["montant_restitue"] == 80000
    assert rest["montant_restitue"] <= rest["depot_initial"]

def test_conges_liste_avec_conge_en_cours_rend_200(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_locataire, _id_bien = _seed_locataire_sortie(db_test, "LOC-CONGE-A", "BIEN-CONGE-A")
    conn = sqlite3.connect(db_test)
    conn.execute(
        "UPDATE locataires SET date_conge_locataire=? WHERE id_locataire=?",
        ("2026-06-01", id_locataire),
    )
    conn.commit()
    conn.close()

    response = app_test.get("/conges")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Alice Sortie" in html

def test_dg_restitution_apercu_affiche_depot_reel_meme_si_montant_dg_absent(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_locataire, _id_bien = _seed_locataire_sortie(db_test, "LOC-DG-APERCU", "BIEN-DG-APERCU")

    depot_reel_centimes = 123456
    conn = sqlite3.connect(db_test)

    conn.execute(
        """INSERT INTO restitutions_dg
               (id_restitution, id_locataire, date_restitution,
                depot_initial, montant_dg, montant_restitue, statut)
           VALUES (?, ?, ?, ?, 0, ?, 'Restitué')""",
        ("DG-APERCU-TEST", id_locataire, "2026-06-01",
         depot_reel_centimes, depot_reel_centimes),
    )
    conn.commit()
    conn.close()

    resp_apercu = app_test.get(f"/dg/{id_locataire}/apercu")
    html = resp_apercu.get_data(as_text=True)

    assert resp_apercu.status_code == 200
    assert "1 234,56 €" in html
    assert "0,00 €" not in html

    import pdf_service
    if not pdf_service.get_pdf_engine():
        pytest.skip("Aucun moteur PDF installe")

    resp_pdf = app_test.get(f"/dg/{id_locataire}/pdf")
    assert resp_pdf.status_code == 200

    try:
        import fitz
    except ImportError:
        pytest.skip("pymupdf indisponible pour extraire le texte du PDF")

    doc = fitz.open(stream=io.BytesIO(resp_pdf.data), filetype="pdf")
    texte_pdf = "\n".join(page.get_text() for page in doc)
    doc.close()

    assert ("1 234,56" in texte_pdf) or ("1 234,56" in texte_pdf)
    assert "0,00" not in texte_pdf
