"""Documentation retirée de la version publique."""
import io
import re
import sqlite3

import pytest

DATE_SAISIE = "2023-03-15"
DATE_ENTREE = "2026-01-01"
DATE_FIN = "2027-01-01"
URL = "/locataire/LOC-A-C2/baux/telecharger-ephemere"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

def _semer(db_path):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique,"
            " adresse_siege, representant_legal, siret) VALUES"
            " ('SCI-AC2', 'SCI Ac2', 'IR', 'SCI', '1 rue des Tests', 'Mme Test', '12345678901234')"
        )
        conn.execute(
            "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location,"
            " surface_m2, loyer_hc_base, charges_base, statut_bien, archive, zone_tendue)"
            " VALUES ('BIEN-AC2', 'SCI-AC2', '1 rue des Tests', 'Appartement', 'Vide',"
            " 42, 80000, 5000, 'Occupé', 0, 0)"
        )
        conn.execute(
            "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete,"
            " date_entree_bail, date_expiration_bail, loyer_hc_bail, charges_bail,"
            " depot_garantie, nb_mois_dg, loyer_hc_indexe, type_charges, statut_locataire)"
            " VALUES ('LOC-A-C2', 'BIEN-AC2', 'Alice Martin', ?, ?, 80000, 5000,"
            " 80000, 1, 80000, 'Provision', 'Actif')",
            (DATE_ENTREE, DATE_FIN),
        )
        conn.commit()
    finally:
        conn.close()

def _compte(db_path, table):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()

def _formulaire_de_la_date(html):
    """Documentation retirée de la version publique."""
    for bloc in re.findall(r"<form\b.*?</form>", html, flags=re.S):
        if 'name="date_conclusion"' not in bloc:
            continue
        ouverture = re.match(r"<form\b([^>]*)>", bloc).group(1)
        methode = re.search(r'method="(\w+)"', ouverture)
        action = re.search(r'action="([^"]*)"', ouverture)
        caches = dict(re.findall(
            r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', bloc))
        return ((methode.group(1) if methode else "get").lower(),
                action.group(1) if action else "", caches)
    raise AssertionError("aucun formulaire ne demande date_conclusion : " + html[:300])

def _texte_docx(donnees):
    from docx import Document
    return "\n".join(p.text for p in Document(io.BytesIO(donnees)).paragraphs)

@pytest.fixture
def parcours(db_test, app_test, monkeypatch):
    from routes import baux
    _semer(db_test)
    from datetime import date, timedelta

    def _dpe_valide_a_l_acte(_id, date_acte):

        veille = (date.fromisoformat(date_acte) - timedelta(days=1)).isoformat()
        return {"id_document": "DPE-A", "type_document": "diagnostic_dpe", "notes": "D",
                "date_emission": veille, "date_expiration": "", "nom_fichier": "dpe.pdf"}

    monkeypatch.setattr(baux, "_dpe_du_bien", _dpe_valide_a_l_acte)
    return app_test

def test_parcours_complet_date_saisie_pilote_le_document(parcours, db_test):
    avant = {t: _compte(db_test, t) for t in ("baux", "documents_locataire")}

    r1 = parcours.post(URL, data={"date_debut": DATE_ENTREE, "date_fin": DATE_FIN})
    assert r1.status_code == 200
    assert "html" in r1.mimetype
    methode, action, caches = _formulaire_de_la_date(r1.get_data(as_text=True))

    assert methode == "post"
    assert action in ("", URL)
    assert caches["date_debut"] == DATE_ENTREE
    assert caches["date_fin"] == DATE_FIN

    assert 'name="date_conclusion"' in r1.get_data(as_text=True)
    assert "date_conclusion" not in caches

    r2 = parcours.post(action or URL, data={**caches, "date_conclusion": DATE_SAISIE})
    assert r2.status_code == 200
    assert r2.mimetype == MIME_DOCX
    texte = _texte_docx(r2.get_data())

    assert "deux mois après un commandement de payer" in texte

    assert "six semaines après un commandement de payer" not in texte

    assert {t: _compte(db_test, t) for t in avant} == avant

def test_la_date_saisie_apres_la_loi_donne_six_semaines(parcours, db_test):
    """Documentation retirée de la version publique."""
    r = parcours.post(URL, data={"date_debut": DATE_ENTREE, "date_fin": DATE_FIN,
                                 "date_conclusion": "2023-07-29"})
    assert r.status_code == 200 and r.mimetype == MIME_DOCX
    texte = _texte_docx(r.get_data())
    assert "six semaines après un commandement de payer" in texte
    assert "deux mois après un commandement de payer" not in texte

def test_sans_date_de_conclusion_aucun_document_n_est_rendu(parcours, db_test):
    """Documentation retirée de la version publique."""
    r = parcours.post(URL, data={"date_debut": DATE_ENTREE, "date_fin": DATE_FIN})
    assert r.mimetype != MIME_DOCX
    assert _compte(db_test, "baux") == 0
