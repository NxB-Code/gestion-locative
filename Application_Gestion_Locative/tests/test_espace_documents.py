"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

@pytest.fixture
def bibliotheque(app_test, db_test):
    with sqlite3.connect(db_test) as db:
        for identifiant, nom in (("DOC-S1", "SCI Documents 1"), ("DOC-S2", "SCI Documents 2"), ("DOC-S3", "SCI Vide")):
            db.execute(
                "INSERT INTO societes(id_societe,nom_societe,archive) VALUES (?,?,0)",
                (identifiant, nom),
            )
        for identifiant, societe in (("DOC-B1", "DOC-S1"), ("DOC-B2", "DOC-S2")):
            db.execute(
                "INSERT INTO biens(id_bien,id_societe,adresse_complete,surface_m2,archive) "
                "VALUES (?,?,?,40,0)",
                (identifiant, societe, f"Adresse {identifiant}"),
            )
        for identifiant, bien in (("DOC-L1", "DOC-B1"), ("DOC-L2", "DOC-B2")):
            db.execute(
                "INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,"
                "statut_locataire,date_entree_bail,archive) VALUES (?,?,?,'Actif','2026-01-01',0)",
                (identifiant, bien, f"Locataire {identifiant}"),
            )

        documents = [
            ("D-B1", "bien", "DOC-B1", "Facture", "facture.pdf", "2026-09-08", "uploads/facture.pdf", ""),
            ("D-L1", "locataire", "DOC-L1", "Reçu", "recu.txt", "2026-09-07", "uploads/recu.txt", ""),
            ("D-PARTAGE", "document", "general", "Photo", "partage.jpg", "2026-09-06", "uploads/partage.jpg", ""),
            ("D-S2", "bien", "DOC-B2", "Bail", "bail.pdf", "2026-09-05", "uploads/bail.pdf", ""),
            ("D-ABS", "bien", "DOC-B1", "DPE", "dpe.png", "2026-09-04", "", "C:/fictif/dpe.png"),
            ("D-SANS", "bien", "DOC-B1", "Note", "sans-fichier", "", "", ""),
        ]
        for ligne in documents:
            db.execute(
                """INSERT INTO documents(
                       id_document,type_entite,id_entite,type_document,nom_fichier,
                       nom_affiche,date_emission,statut,archive,chemin_fichier,
                       chemin_fichier_absolu)
                   VALUES (?,?,?,?,?, ?,?,'Valide',0,?,?)""",
                (ligne[0], ligne[1], ligne[2], ligne[3], ligne[4], ligne[4], ligne[5], ligne[6], ligne[7]),
            )
        db.execute(
            "INSERT INTO document_biens(id_document,id_bien) VALUES ('D-PARTAGE','DOC-B1')"
        )
        db.execute(
            "UPDATE documents SET nom_affiche='Illustration fictive partagée' "
            "WHERE id_document='D-PARTAGE'"
        )
        db.execute(
            "INSERT INTO document_biens(id_document,id_bien) VALUES ('D-PARTAGE','DOC-B2')"
        )
        db.execute(
            "INSERT INTO document_locataires(id_document,id_locataire) VALUES ('D-PARTAGE','DOC-L1')"
        )
        db.execute(
            """INSERT INTO documents(
                   id_document,type_entite,id_entite,type_document,nom_fichier,
                   date_emission,statut,archive)
               VALUES ('D-ARCH','bien','DOC-B1','Archive','archive.pdf','2026-09-09','Valide',1)"""
        )
        db.execute(
            """INSERT INTO documents(
                   id_document,type_entite,id_entite,type_document,nom_fichier,
                   date_emission,statut,archive)
               VALUES ('D-STATARCH','bien','DOC-B1','Archive','statut.pdf','2026-09-09','Archive',0)"""
        )
        db.execute(
            """INSERT INTO documents_locataire(
                   id_locataire,categorie,nom_fichier,chemin_fichier,date_ajout,archive)
               VALUES ('DOC-L1','Identité','identite.png','docs_locataire/identite.png','2026-09-02',0)"""
        )
    return app_test, db_test

def _construire(client, **parametres):
    from services.espace_documents import construire_bibliotheque

    query = urlencode({cle: valeur for cle, valeur in {
        "id_societe": parametres.get("id_societe", ""),
        "selection": parametres.get("selection", ""),
        "q": parametres.get("recherche", ""),
    }.items() if valeur})
    chemin = "/espace/documents" + ("?" + query if query else "")
    with client.application.test_request_context(chemin):
        return construire_bibliotheque(**parametres)

def _par_cle(resultat):
    return {document["cle"]: document for document in resultat["documents"]}

def test_bibliotheque_globale_reunit_direct_nn_et_dl_sans_archives(bibliotheque):
    client, _ = bibliotheque
    resultat = _construire(client)
    documents = _par_cle(resultat)

    assert {"D-B1", "D-L1", "D-PARTAGE", "D-S2", "D-ABS", "D-SANS"} <= set(documents)
    assert any(cle.startswith("DL-") for cle in documents)
    assert "D-ARCH" not in documents
    assert "D-STATARCH" not in documents
    assert resultat["selection"] == resultat["documents"][0]

def test_filtre_societe_est_reel_et_document_partage_reste_multi_rattache(bibliotheque):
    client, _ = bibliotheque
    s1 = _par_cle(_construire(client, id_societe="DOC-S1"))
    s2 = _par_cle(_construire(client, id_societe="DOC-S2"))

    assert "D-B1" in s1 and "D-L1" in s1 and "D-S2" not in s1
    assert any(cle.startswith("DL-") for cle in s1)
    assert "D-S2" in s2 and "D-B1" not in s2
    assert "D-PARTAGE" in s1 and "D-PARTAGE" in s2

    rattachements = s1["D-PARTAGE"]["rattachements"]
    libelles = " ".join(rattachement["libelle"] for rattachement in rattachements)
    assert "SCI Documents 1" in libelles
    assert "SCI Documents 2" in libelles
    assert "Locataire DOC-L1" in libelles

def test_selection_hors_perimetre_absente_ou_masquee_par_recherche_est_refusee(bibliotheque):
    client, _ = bibliotheque
    with pytest.raises(ValueError, match="hors du périmètre"):
        _construire(client, id_societe="DOC-S1", selection="D-S2")
    with pytest.raises(ValueError, match="absente"):
        _construire(client, selection="D-INCONNU")
    with pytest.raises(ValueError, match="recherche"):
        _construire(client, selection="D-B1", recherche="diagnostic énergétique")
    with pytest.raises(ValueError, match="société"):
        _construire(client, id_societe="SOCIETE-INCONNUE")

def test_recherche_porte_sur_piece_type_et_rattachement(bibliotheque):
    client, _ = bibliotheque
    assert [d["cle"] for d in _construire(client, recherche="facture")["documents"]] == ["D-B1"]
    assert {d["cle"] for d in _construire(client, recherche="Locataire DOC-L1")["documents"]} == {"D-PARTAGE", "D-L1", "DL-1"}
    assert _construire(client, id_societe="DOC-S3", recherche="rien") == {
        "documents": [], "selection": None,
    }

def test_apercus_reutilisent_uniquement_les_routes_existantes(bibliotheque):
    client, _ = bibliotheque
    documents = _par_cle(_construire(client))

    assert documents["D-B1"]["apercu_type"] == "pdf"
    assert urlsplit(documents["D-B1"]["apercu_url"]).path == "/documents/D-B1/telecharger"
    assert documents["D-PARTAGE"]["apercu_type"] == "image"
    assert documents["D-PARTAGE"]["titre"] == "Illustration fictive partagée"
    assert urlsplit(documents["D-PARTAGE"]["apercu_url"]).path == "/documents/D-PARTAGE/telecharger"

    assert documents["D-L1"]["apercu_url"] is None
    assert documents["D-L1"]["telecharger_url"]
    assert "indisponible" in documents["D-L1"]["indisponible"]

    assert urlsplit(documents["D-ABS"]["apercu_url"]).path == "/documents/D-ABS/apercu"
    assert urlsplit(documents["D-ABS"]["telecharger_url"]).path == "/documents/D-ABS/telecharger_niveau3"
    assert documents["D-SANS"]["apercu_url"] is None
    assert documents["D-SANS"]["telecharger_url"] is None
    assert "Aucun fichier" in documents["D-SANS"]["indisponible"]
    assert documents["D-SANS"]["date"] == ""

    dl = next(document for document in documents.values() if document["cle"].startswith("DL-"))
    assert dl["apercu_type"] == "image"
    assert urlsplit(dl["apercu_url"]).path.endswith("/telecharger")

def test_liens_rattachement_pointent_vers_les_dossiers_reels(bibliotheque):
    client, _ = bibliotheque
    partage = _par_cle(_construire(
        client,
        id_societe="DOC-S1",
        selection="D-PARTAGE",
        recherche="Photo",
    ))["D-PARTAGE"]
    urls = [
        urlsplit(rattachement["url"])
        for rattachement in partage["rattachements"]
        if rattachement["url"]
    ]
    chemins = {url.path for url in urls}
    assert "/portefeuille/biens/DOC-B1" in chemins
    assert "/portefeuille/biens/DOC-B2" in chemins
    assert "/portefeuille/locataires/DOC-L1" in chemins
    for url in urls:
        assert parse_qs(url.query).get("id_societe") in (["DOC-S1"], ["DOC-S2"])
        jeton = parse_qs(url.query).get("nav_retour")
        assert jeton
        from services.navigation_unifiee import lire_retour
        with client.application.test_request_context("/espace/documents"):
            assert lire_retour(jeton[0]) == (
                "/espace/documents?id_societe=DOC-S1&selection=D-PARTAGE&q=Photo"
            )

def test_construction_est_strictement_en_lecture(bibliotheque):
    client, db_path = bibliotheque
    with sqlite3.connect(db_path) as db:
        avant = "\n".join(db.iterdump())
    _construire(client, id_societe="DOC-S1", selection="D-PARTAGE")
    with sqlite3.connect(db_path) as db:
        apres = "\n".join(db.iterdump())
    assert apres == avant
