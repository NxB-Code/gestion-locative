"""Documentation retirée de la version publique."""
import io
import re
import sqlite3
from datetime import date, timedelta

import pytest

from helpers import montant_fr

LOC = "loc_cbc"

@pytest.fixture
def base(db_test, app_test):
    """Documentation retirée de la version publique."""
    fin = (date.today() + timedelta(days=60)).isoformat()
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_cbc', 'SCI CBC', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive, regime_location) "
                 "VALUES ('bien_cbc', 'soc_cbc', 'Adresse fictive A', 40.0, 0, 'Vide')")
    conn.execute(
        "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
        "date_expiration_bail, statut_locataire, archive, loyer_hc_bail, loyer_hc_indexe, charges_bail) "
        "VALUES (?, 'L. CBC', 'bien_cbc', '2024-01-01', ?, 'Actif', 0, 70000, 75000, 5000)", (LOC, fin))
    conn.execute("INSERT INTO baux (id_locataire, version, type_bail, statut, date_debut, date_fin, loyer_hc_bail, "
                 "charges_bail, regime_location) VALUES (?, 1, 'Nouveau', 'Signé', '2024-01-01', ?, 70000, 5000, 'Vide')",
                 (LOC, fin))
    conn.commit()
    conn.close()
    return db_test

def _texte(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("\xa0", " ").replace("\u202f", " ")

@pytest.mark.parametrize("page", ["bail/echeance", "acte-reconduction-tacite"])
def test_la_page_dit_le_loyer_appele(base, app_test, page):
    reponse = app_test.get(f"/locataire/{LOC}/{page}")
    assert reponse.status_code == 200, reponse.status_code
    texte = _texte(reponse.get_data(as_text=True))
    attendu = montant_fr(75000).replace("\xa0", " ").replace("\u202f", " ")
    assert "Loyer HC " + attendu in texte
    assert montant_fr(70000).replace("\xa0", " ").replace("\u202f", " ") not in texte

def test_le_courrier_de_revision_reprend_la_revision_pas_le_renouvellement(base, app_test):
    from routes.locatif.revisions import _donnees_lettre_irl
    conn = sqlite3.connect(base)
    for jour, ancien, nouveau, indice in (("2025-01-01", 70000, 75000, "IRL"),
                                          ("2025-07-01", 75000, 80000, "Renouvellement")):
        conn.execute("INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, "
                     "indice) VALUES (?, ?, ?, ?, ?)", (LOC, jour, ancien, nouveau, indice))
    conn.commit()
    conn.close()
    with app_test.application.test_request_context("/"):
        lettre = _donnees_lettre_irl(LOC)
    assert (lettre["indice"], lettre["ancien_loyer"], lettre["nouveau_loyer"]) == ("IRL", 70000, 75000)

def test_le_courrier_dit_le_loyer_appele(base, app_test):
    from docx import Document
    reponse = app_test.post(f"/locataire/{LOC}/acte-reconduction-tacite/telecharger", data={})
    assert reponse.status_code == 200, reponse.status_code
    texte = " ".join(p.text for p in Document(io.BytesIO(reponse.data)).paragraphs)
    assert "750,00\u00a0€" in texte and "700,00" not in texte and "700.00" not in texte
