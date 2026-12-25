"""Documentation retirée de la version publique."""
import re
import sqlite3
from io import BytesIO

import pytest

from db.loyers import calculer_solde_comptable, get_quittance_trimestrielle

LOYER_HC = 60000
CHARGES = 18000
TOTAL = LOYER_HC + CHARGES

def _seed_locataire(db_path, id_loc, date_entree='2026-01-01'):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_g2', 'SCI G2')")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base)
           VALUES (?, 'soc_g2', '1 rue G2', 42.0, ?, ?)""",
        (f"bien_{id_loc}", LOYER_HC, CHARGES))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'g2@example.test', 1, 'Trimestrielle', 'Actif',
                   ?, '2026-12-31', ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", date_entree,
         LOYER_HC, CHARGES, LOYER_HC, LOYER_HC))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, encaisse, statut, archive=0):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-04-05', ?, ?, 'Quittance', ?, ?)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, LOYER_HC, CHARGES, TOTAL, encaisse,
         calculer_solde_comptable(TOTAL, encaisse), statut, f"Q-{mois}-{id_loc}", archive))
    conn.commit()
    conn.close()

@pytest.fixture
def semis(db_test):
    for loc in ("g2_q1", "g2_q2", "g2_q3", "g2_q4", "g2_q5", "g2_q6", "g2_q7", "g2_q8",
                "g2_a1", "g2_a2", "g2_a3"):
        _seed_locataire(db_test, loc)

    _flux(db_test, "g2_q1", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "g2_q1", "2026-06", TOTAL, "Soldé")

    _flux(db_test, "g2_q2", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "g2_q2", "2026-05", 46800, "Partiel")
    _flux(db_test, "g2_q2", "2026-06", TOTAL, "Soldé")

    for m in ("2026-04", "2026-05", "2026-06"):
        _flux(db_test, "g2_q3", m, TOTAL, "Soldé")

    _flux(db_test, "g2_q4", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "g2_q4", "2026-05", TOTAL, "Soldé", archive=1)
    _flux(db_test, "g2_q4", "2026-06", TOTAL, "Soldé")

    _flux(db_test, "g2_q6", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "g2_q6", "2026-05", 0, "En attente")
    _flux(db_test, "g2_q6", "2026-06", 0, "En attente")

    for m in ("2026-04", "2026-05", "2026-06"):
        _flux(db_test, "g2_q7", m, 0, "En attente")

    _flux(db_test, "g2_q8", "2026-04", TOTAL, "Soldé")
    _flux(db_test, "g2_q8", "2026-05", TOTAL, "Soldé")
    _flux(db_test, "g2_q8", "2026-06", 0, "En attente")

    for k in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12):
        _flux(db_test, "g2_a1", f"2026-{k:02d}", TOTAL, "Soldé")
    _flux(db_test, "g2_a1", "2026-04", 0, "En attente")

    for k in range(1, 13):
        _flux(db_test, "g2_a2", f"2026-{k:02d}", TOTAL, "Soldé")

    for k in range(1, 13):
        _flux(db_test, "g2_a3", f"2026-{k:02d}", 0, "En attente")

    for loc, entree in (("g2_a4", "2026-07-15"), ("g2_t9", "2026-05-10"),
                        ("g2_a5", ""), ("g2_a5x", "xx"),
                        ("g2_a6", "2026-07-15"), ("g2_a7", "2026-07-15")):
        _seed_locataire(db_test, loc, date_entree=entree)

    for k in range(7, 13):
        _flux(db_test, "g2_a4", f"2026-{k:02d}", TOTAL, "Soldé")

    for m in ("2026-05", "2026-06"):
        _flux(db_test, "g2_t9", m, TOTAL, "Soldé")

    for loc in ("g2_a5", "g2_a5x"):
        for k in range(7, 13):
            _flux(db_test, loc, f"2026-{k:02d}", TOTAL, "Soldé")

    for k in range(6, 13):
        _flux(db_test, "g2_a6", f"2026-{k:02d}", TOTAL, "Soldé")

    for k in range(8, 13):
        _flux(db_test, "g2_a7", f"2026-{k:02d}", TOTAL, "Soldé")
    return db_test

def _texte(html):

    import html as _html_lib
    return _html_lib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))).strip()

def _phrase_certification(html):
    """Documentation retirée de la version publique."""

    m = re.search(r'<p [^>]*id="certification-mois"[^>]*>(.*?)</p>', html, re.S)
    assert m, "la phrase de certification est absente"
    return _texte(m.group(1))

def _page(client, id_loc, annuelle=False):
    url = (f"/quittances/annuelle/{id_loc}?annee=2026" if annuelle
           else f"/quittances/trimestrielle/{id_loc}?annee=2026&trimestre=2")
    r = client.get(url)
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _refus_incomplet(client, monkeypatch, id_loc, mois=None):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF")
    for suite in ("", "/pdf"):
        r = client.get(f"/quittances/trimestrielle/{id_loc}{suite}?annee=2026&trimestre=2", follow_redirects=True)
        assert r.status_code == 200 and len(r.history) == 1 and r.mimetype == "text/html"
        page = r.get_data(as_text=True)
        assert (f"Aucun document pour ce trimestre : aucun loyer pour {mois}." if mois else
                "Aucun loyer pour ce trimestre : vérifiez le trimestre et l'année choisis.") in _texte(page)
        assert "certifie avoir reçu" not in page
    assert prises == []

def _pdf_refuse(client, monkeypatch, id_loc, annuelle=False):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF")
    url = (f"/quittances/annuelle/{id_loc}/pdf?annee=2026" if annuelle
           else f"/quittances/trimestrielle/{id_loc}/pdf?annee=2026&trimestre=2")
    r = client.get(url)
    assert r.status_code == 302 and r.mimetype != "application/pdf"
    assert prises == []

def _pdf(client, monkeypatch, id_loc, annuelle=False):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    reel = pdf_service.html_vers_pdf
    moteur_reel = pdf_service.get_pdf_engine()

    def _espion(html):
        prises.append(html)
        if moteur_reel:
            return reel(html)
        return b"%PDF-1.4\n% G2"

    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: moteur_reel or "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", _espion)
    url = (f"/quittances/annuelle/{id_loc}/pdf?annee=2026" if annuelle
           else f"/quittances/trimestrielle/{id_loc}/pdf?annee=2026&trimestre=2")
    r = client.get(url)
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert len(prises) == 1
    texte = None
    if moteur_reel:
        from pypdf import PdfReader
        texte = _texte(" ".join(p.extract_text() or "" for p in PdfReader(BytesIO(r.data)).pages))
    return prises[0], texte

def test_donnees_q1_mois_cites_dans_l_ordre_et_mois_sans_loyer(semis):
    loc, data = get_quittance_trimestrielle("g2_q1", 2026, 2)
    assert loc is not None

    assert data["mois_labels"] == ["Avril 2026", "Juin 2026"]
    assert data["mois_sans_loyer"] == ["Mai 2026"]
    assert data["label"] == "2T26 (avril à juin 2026)"

def test_donnees_q3_temoin_aucun_mois_sans_loyer(semis):
    _, data = get_quittance_trimestrielle("g2_q3", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["mois_sans_loyer"] == []

def test_v1_v2_q1_trimestre_incomplet_aucun_document_mai_nomme(semis, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _refus_incomplet(app_test, monkeypatch, "g2_q1", "mai 2026")

def test_v6_ordre_du_trimestre_dans_la_phrase(semis, app_test):
    phrase = _phrase_certification(_page(app_test, "g2_q3"))
    assert phrase.index("avril") < phrase.index("mai") < phrase.index("juin")
    assert "avril, mai et juin 2026" in phrase

def test_v2_apercu_et_pdf_passent_par_le_meme_gabarit(semis, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    apercu = _page(app_test, "g2_q3")
    html_pdf, texte = _pdf(app_test, monkeypatch, "g2_q3")
    assert _phrase_certification(apercu) == _phrase_certification(html_pdf)
    if texte is not None:
        assert "avril, mai et juin 2026" in texte

def test_v3_q2_mois_partiel_cite_et_document_partiel(semis, app_test, monkeypatch):
    _, data = get_quittance_trimestrielle("g2_q2", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["mois_sans_loyer"] == []
    assert data["total"]["document_paiement"]["code"] == "recu_partiel"
    html = _page(app_test, "g2_q2")
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_q2")
    for h in (html, html_pdf):

        assert "certifie avoir reçu" not in h and 'id="certification-mois"' not in h
        t = _texte(h)
        assert "Reçu de paiement partiel du 2T26" in t
        assert "Ce document est un reçu de paiement partiel" in t
        assert "Mois d'avril" in t and "Mois de mai" in t and "Mois de juin" in t
        assert "Aucun paiement reçu pour" not in t
        assert "Ce document ne porte pas sur" not in h

def test_v4_q3_temoin_trois_mois_sans_ligne_aucun_loyer(semis, app_test, monkeypatch):
    html = _page(app_test, "g2_q3")
    assert "avril, mai et juin 2026" in _phrase_certification(html)
    assert "Ce document ne porte pas sur" not in html

    assert "Quittance de loyer du 2T26" in _texte(html)
    assert "Du 1er avril au 30 juin 2026" in _texte(html)
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_q3")
    assert "Ce document ne porte pas sur" not in html_pdf

def test_v5_q4_mois_archive_non_cite_et_signale(semis, app_test, monkeypatch):
    _, data = get_quittance_trimestrielle("g2_q4", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Juin 2026"]
    assert data["mois_sans_loyer"] == ["Mai 2026"]
    _refus_incomplet(app_test, monkeypatch, "g2_q4", "mai 2026")

def test_q5_aucun_flux_aucun_document(semis, app_test, monkeypatch):
    loc, data = get_quittance_trimestrielle("g2_q5", 2026, 2)
    assert loc is not None
    assert data["mois_labels"] == []
    assert data["mois_sans_loyer"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    _refus_incomplet(app_test, monkeypatch, "g2_q5")

def test_donnees_q6_mois_en_attente_signale_sans_paiement(semis):
    _, data = get_quittance_trimestrielle("g2_q6", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026"]
    assert data["mois_sans_paiement"] == ["Mai 2026", "Juin 2026"]
    assert data["mois_sans_loyer"] == []
    assert data["mois_avec_flux"] == ["Avril 2026", "Mai 2026", "Juin 2026"]

def test_v7_q6_mois_en_attente_non_certifies_apercu_et_pdf(semis, app_test, monkeypatch):
    html = _page(app_test, "g2_q6")
    html_pdf, texte = _pdf(app_test, monkeypatch, "g2_q6")
    for h in (html, html_pdf):

        assert "certifie avoir reçu" not in h and 'id="certification-mois"' not in h
        assert re.search(r'<p id="mois-sans-paiement"[^>]*>\s*Aucun paiement reçu pour : mai 2026, juin 2026\.\s*</p>', h)
        assert "Ce document ne porte pas sur" not in h

        t = _texte(h)
        assert "Reçu de paiement partiel du 2T26" in t and "Mois d'avril" in t
        assert "Du 1er avril au 30 juin 2026" in t
    if texte is not None:
        assert "certifie avoir reçu" not in texte
        assert "Aucun paiement reçu pour" in texte
        assert "mai 2026" in texte.split("Aucun paiement reçu pour", 1)[1]

def test_q8_bornes_de_l_entete_sur_les_mois_qui_ont_un_flux(semis, app_test):
    html = _page(app_test, "g2_q8")
    t = _texte(html)

    assert "certifie avoir reçu" not in html
    assert "Mois d'avril" in t and "Mois de mai" in t
    assert "Aucun paiement reçu pour : juin 2026." in t

    assert "Reçu de paiement partiel du 2T26" in t and "Du 1er avril au 30 juin 2026" in t

def test_v8_q7_tout_en_attente_aucune_phrase_de_certification(semis, app_test, monkeypatch):
    _, data = get_quittance_trimestrielle("g2_q7", 2026, 2)
    assert data["mois_labels"] == []
    assert data["mois_sans_paiement"] == ["Avril 2026", "Mai 2026", "Juin 2026"]

    assert data["total"]["document_paiement"]["code"] == "aucun"
    assert data["total"]["statut"] == "En attente"
    html = _page(app_test, "g2_q7")
    _pdf_refuse(app_test, monkeypatch, "g2_q7")
    for h in (html,):
        assert "certifie avoir reçu" not in h
        assert 'id="certification-mois"' not in h

        assert "Aucun paiement reçu pour : avril 2026, mai 2026, juin 2026." in _texte(h)
        assert "AUCUN DOCUMENT A EMETTRE" in h

def test_donnees_a1_annuelle_mois_en_attente_et_sans_flux(semis):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a1", 2026)

    attendus = ["Janvier 2026", "Février 2026", "Mars 2026", "Avril 2026", "Juin 2026", "Juillet 2026",
                "Août 2026", "Septembre 2026", "Octobre 2026", "Novembre 2026"]
    assert data["mois_labels"] == attendus
    assert data["mois_sans_paiement"] == ["Décembre 2026"]
    assert data["mois_sans_loyer"] == ["Mai 2026"]
    assert data["mois_avec_flux"][0] == "Janvier 2026" and data["mois_avec_flux"][-1] == "Décembre 2026"
    assert len(data["mois_avec_flux"]) == 11

def test_a1_annuelle_apercu_et_pdf_imputation_et_mois_hors_document(semis, app_test, monkeypatch):
    html = _page(app_test, "g2_a1", annuelle=True)
    html_pdf, texte = _pdf(app_test, monkeypatch, "g2_a1", annuelle=True)
    for h in (html, html_pdf):
        phrase = _phrase_certification(h)
        assert "mai 2026" not in phrase and "décembre 2026" not in phrase
        assert "mars 2026, avril 2026, juin 2026" in phrase
        assert re.search(r'<p id="mois-sans-paiement"[^>]*>\s*Non réglé : décembre 2026\.\s*</p>', h)
        assert re.search(r'<p id="mois-sans-loyer"[^>]*>\s*Ce document ne porte pas sur : mai 2026\.\s*</p>', h)
        assert "Année 2026 — de janvier 2026 à décembre 2026" in _texte(h)
        assert "REÇU DE PAIEMENTS PARTIELS" in h
    if texte is not None:
        certifie = texte.split("pour les mois de", 1)[1].split("Non r", 1)[0]
        assert "mai 2026" not in certifie and "décembre 2026" not in certifie
        assert "mars 2026, avril 2026, juin 2026" in certifie
        assert "Non r" in texte

def test_a3_annuelle_tout_en_attente_aucune_phrase_bornes_sur_les_flux(semis, app_test, monkeypatch):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a3", 2026)
    assert data["mois_labels"] == []
    assert len(data["mois_sans_paiement"]) == 12
    assert data["total"]["document_paiement"]["code"] == "aucun"
    html = _page(app_test, "g2_a3", annuelle=True)
    _pdf_refuse(app_test, monkeypatch, "g2_a3", annuelle=True)
    for h in (html,):
        assert 'id="certification-mois"' not in h
        assert "certifie avoir reçu" not in h
        assert "Année 2026 — de janvier 2026 à décembre 2026" in _texte(h)
        assert "Non réglé : janvier 2026, février 2026" in _texte(h)
        assert "Ce document ne porte pas sur" not in h

def test_a2_annuelle_temoin_douze_mois_sans_ligne(semis, app_test, monkeypatch):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a2", 2026)
    assert len(data["mois_labels"]) == 12
    assert data["mois_sans_paiement"] == [] and data["mois_sans_loyer"] == []
    html = _page(app_test, "g2_a2", annuelle=True)
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_a2", annuelle=True)
    for h in (html, html_pdf):
        assert "janvier 2026, février 2026" in _phrase_certification(h)
        assert "novembre 2026, décembre 2026" in _phrase_certification(h)
        assert "Non réglé" not in h and "Ce document ne porte pas sur" not in h

def test_a4_annuelle_entree_en_juillet_aucune_ligne_aucun_loyer(semis, app_test, monkeypatch):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a4", 2026)
    assert data["mois_sans_loyer"] == []
    html = _page(app_test, "g2_a4", annuelle=True)
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_a4", annuelle=True)
    for h in (html, html_pdf):
        assert "Ce document ne porte pas sur" not in h
        assert "Année 2026 — de juillet 2026 à décembre 2026" in _texte(h)

def test_t9_trimestrielle_entree_en_mai_avril_hors_bail(semis, app_test, monkeypatch):
    _, data = get_quittance_trimestrielle("g2_t9", 2026, 2)
    assert data["mois_sans_loyer"] == []
    assert data["mois_labels"] == ["Mai 2026", "Juin 2026"]
    html = _page(app_test, "g2_t9")
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_t9")
    for h in (html, html_pdf):
        assert "Ce document ne porte pas sur" not in h

        assert "Mois d'avril hors bail" in _texte(h)
        assert re.search(r'<tr class="hors-bail"><td><em>Mois d(?:\'|&#39;)avril</em></td><td class="montant"><em>hors bail</em></td></tr>', h)
        assert " du 2T26" in _texte(h) and "Du 1er avril au 30 juin 2026" in _texte(h)

@pytest.mark.parametrize("id_loc", ["g2_a5", "g2_a5x"])
def test_a5_date_d_entree_vide_ou_illisible_repli_tous_les_mois(semis, app_test, id_loc):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle(id_loc, 2026)
    assert data["mois_sans_loyer"] == ["Janvier 2026", "Février 2026", "Mars 2026",
                                       "Avril 2026", "Mai 2026", "Juin 2026"]
    html = _page(app_test, id_loc, annuelle=True)
    assert "Ce document ne porte pas sur : janvier 2026, février 2026, mars 2026, avril 2026, mai 2026, juin 2026." in _texte(html)

def test_a6_flux_avant_l_entree_reste_cite(semis, app_test):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a6", 2026)
    assert data["mois_labels"][0] == "Juin 2026"
    assert data["mois_avec_flux"][0] == "Juin 2026"
    assert data["mois_sans_loyer"] == []
    html = _page(app_test, "g2_a6", annuelle=True)
    assert "juin 2026, juillet 2026" in _phrase_certification(html)
    assert "Ce document ne porte pas sur" not in html

def test_a7_le_mois_d_entree_sans_flux_est_liste(semis, app_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("g2_a7", 2026)
    assert data["mois_sans_loyer"] == ["Juillet 2026"]
    html = _page(app_test, "g2_a7", annuelle=True)
    assert "Ce document ne porte pas sur : juillet 2026." in _texte(html)
    assert "janvier 2026" not in _texte(html).split("Ce document ne porte pas sur", 1)[1][:60]

def test_a8_date_d_entree_au_format_d_affichage_jj_mm_aaaa(db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_annuelle
    for loc, entree, attendu in (("g2_fr", "15/07/2026", 0), ("g2_iso", "2026-07-15", 0),
                                 ("g2_isoh", "2026-07-15 00:00:00", 0),
                                 ("g2_vide", None, 6), ("g2_xx", "xx", 6)):
        _seed_locataire(db_test, loc, date_entree=entree)
        for k in range(7, 13):
            _flux(db_test, loc, f"2026-{k:02d}", TOTAL, "Soldé")
        _, data = get_quittance_annuelle(loc, 2026)
        assert len(data["mois_sans_loyer"]) == attendu, loc

def _flux_brut(db_path, idt, id_loc, mois, appele, encaisse, statut, loyer=LOYER_HC, charges=CHARGES):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-04-05', ?, ?, 'Quittance', ?, 0)""",
        (idt, mois, id_loc, loyer, charges, appele, encaisse,
         calculer_solde_comptable(appele, encaisse), statut, f"Q-{idt}"))
    conn.commit()
    conn.close()

def _flux_chaine(id_loc, mois):
    from db.core import fetchall
    return fetchall("SELECT * FROM flux_financiers WHERE id_locataire=? AND mois_facturation=?",
                    (id_loc, mois))[0]

def _payer(id_loc, mois, montant, jour="05"):
    from db.loyers import ajouter_paiement_detail
    f = _flux_chaine(id_loc, mois)
    ajouter_paiement_detail(f["id_transaction"], f"{mois}-{jour}", montant, "Virement", "", "",
                            autoriser_trop_percu=True)

def _verifier_quittance_entiere(db_test, app_test, monkeypatch, id_loc, annuelle=False, trimestre=True):
    """Documentation retirée de la version publique."""
    html = _page(app_test, id_loc, annuelle=annuelle)
    html_pdf, texte = _pdf(app_test, monkeypatch, id_loc, annuelle=annuelle)
    assert _phrase_certification(html) == _phrase_certification(html_pdf)
    for h in (html, html_pdf):
        assert 'id="mois-sans-paiement"' not in h
        assert 'id="arriere-impute"' not in h
        if annuelle:
            assert "<h1>QUITTANCE DE LOYER" in h
            assert "REÇU DE PAIEMENTS PARTIELS" not in h
        else:

            assert "Quittance de loyer du 2T26" in _texte(h)
            assert "Reçu de paiement partiel" not in h
    if texte is not None:
        if annuelle:
            assert "QUITTANCE DE LOYER" in texte and "REÇU DE PAIEMENTS" not in texte
            assert "Non r" not in texte
        else:
            assert "Quittance de loyer du 2T26" in texte and "Reçu de paiement partiel" not in texte
            assert "Aucun paiement reçu pour" not in texte
    return html

def test_c1_paiement_d_avance_chaine_reelle_les_trois_mois_cites(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    _seed_locataire(db_test, "g2_c1")
    generer_flux_mensuels("2026-04")
    _payer("g2_c1", "2026-04", 2 * TOTAL)
    generer_flux_mensuels("2026-05")
    generer_flux_mensuels("2026-06")
    _payer("g2_c1", "2026-06", _flux_chaine("g2_c1", "2026-06")["total_appele"])
    _, data = get_quittance_trimestrielle("g2_c1", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]

    assert data["mois_sans_paiement"] == [] and data["total"]["reste_loyer"] == 0
    assert data["total"]["statut"] == "Soldé"
    assert data["total"]["document_paiement"]["titre"] == "QUITTANCE DE LOYER"
    assert data["total"]["document_paiement"]["credit"] == 0
    _verifier_quittance_entiere(db_test, app_test, monkeypatch, "g2_c1")

def test_c4_credit_anterieur_au_trimestre_avril_appele_zero(db_test, app_test, monkeypatch):
    _seed_locataire(db_test, "g2_c4")
    _flux_brut(db_test, "g2_c4_03", "g2_c4", "2026-03", TOTAL, 2 * TOTAL, "Trop-perçu")
    _flux_brut(db_test, "g2_c4_04", "g2_c4", "2026-04", 0, 0, "Soldé")
    _flux(db_test, "g2_c4", "2026-05", TOTAL, "Soldé")
    _flux(db_test, "g2_c4", "2026-06", TOTAL, "Soldé")
    _, data = get_quittance_trimestrielle("g2_c4", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]

    assert data["total"]["paye"] == 3 * TOTAL and data["total"]["encaisse"] == 2 * TOTAL
    assert data["total"]["statut"] == "Soldé"
    _verifier_quittance_entiere(db_test, app_test, monkeypatch, "g2_c4")

def test_c6_arriere_paye_le_mois_suivant_chaine_reelle(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    _seed_locataire(db_test, "g2_c6")
    generer_flux_mensuels("2026-04")
    generer_flux_mensuels("2026-05")
    _payer("g2_c6", "2026-05", _flux_chaine("g2_c6", "2026-05")["total_appele"])
    generer_flux_mensuels("2026-06")
    _payer("g2_c6", "2026-06", _flux_chaine("g2_c6", "2026-06")["total_appele"])
    _, data = get_quittance_trimestrielle("g2_c6", 2026, 2)

    assert data["total"]["appele"] == data["total"]["encaisse"] == 3 * TOTAL == 234000
    assert data["total"]["document_paiement"]["solde_compte"] == 0
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["total"]["statut"] == "Soldé"
    assert data["total"]["document_paiement"]["code"] == "quittance"
    _verifier_quittance_entiere(db_test, app_test, monkeypatch, "g2_c6")

def test_c7_annuelle_credit_de_decembre_precedent(db_test, app_test, monkeypatch):
    from db.loyers import get_quittance_annuelle
    _seed_locataire(db_test, "g2_c7")
    _flux_brut(db_test, "g2_c7_12", "g2_c7", "2025-12", TOTAL, 2 * TOTAL, "Trop-perçu")
    _flux_brut(db_test, "g2_c7_01", "g2_c7", "2026-01", 0, 0, "Soldé")
    for k in range(2, 13):
        _flux(db_test, "g2_c7", f"2026-{k:02d}", TOTAL, "Soldé")
    _, data = get_quittance_annuelle("g2_c7", 2026)
    assert "Janvier 2026" in data["mois_labels"] and len(data["mois_labels"]) == 12
    assert data["mois_sans_paiement"] == []
    assert data["total"]["statut"] == "Soldé"
    _verifier_quittance_entiere(db_test, app_test, monkeypatch, "g2_c7", annuelle=True)

def test_c8_arriere_entrant_juin_non_regle_recu_partiel(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_c8")
    _flux_brut(db_test, "g2_c8_03", "g2_c8", "2026-03", TOTAL, 0, "Impayé")
    for m, appele in (("2026-04", 2 * TOTAL), ("2026-05", 2 * TOTAL), ("2026-06", 2 * TOTAL)):
        _flux_brut(db_test, f"g2_c8_{m[-2:]}", "g2_c8", m, appele, TOTAL, "Partiel")
    _, data = get_quittance_trimestrielle("g2_c8", 2026, 2)

    assert data["mois_labels"] == ["Avril 2026", "Mai 2026"]
    assert data["mois_sans_paiement"] == ["Juin 2026"]
    assert data["total"]["reste_loyer"] == TOTAL
    assert data["total"]["statut"] == "Partiel" and data["total"]["document_paiement"]["solde_compte"] == TOTAL
    assert data["total"]["document_paiement"]["code"] == "recu_partiel"
    html = _page(app_test, "g2_c8")
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_c8")
    for h in (html, html_pdf):

        t = _texte(h)
        assert "certifie avoir reçu" not in h and 'id="certification-mois"' not in h
        assert "Mois d'avril" in t and "Mois de mai" in t
        assert "Aucun paiement reçu pour : juin 2026." in t
        assert "Reçu de paiement partiel du 2T26" in t

def test_c10_mois_sans_rien_a_payer_est_cite(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_c10")
    _flux(db_test, "g2_c10", "2026-04", TOTAL, "Soldé")
    _flux_brut(db_test, "g2_c10_05", "g2_c10", "2026-05", 0, 0, "Soldé", loyer=0, charges=0)
    _flux(db_test, "g2_c10", "2026-06", TOTAL, "Soldé")
    _, data = get_quittance_trimestrielle("g2_c10", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["mois_sans_paiement"] == []

def test_c11_trop_percu_reel_statut_et_surplus(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_c11")
    _flux_brut(db_test, "g2_c11_04", "g2_c11", "2026-04", TOTAL, 2 * TOTAL, "Trop-perçu")
    _flux(db_test, "g2_c11", "2026-05", TOTAL, "Soldé")
    _flux(db_test, "g2_c11", "2026-06", TOTAL, "Soldé")
    _, data = get_quittance_trimestrielle("g2_c11", 2026, 2)

    assert data["total"]["document_paiement"]["solde_compte"] == -TOTAL
    assert data["total"]["statut"] == "Trop-perçu"
    assert data["total"]["document_paiement"]["code"] == "quittance"
    assert data["total"]["document_paiement"]["credit"] == TOTAL

    t = _texte(_page(app_test, "g2_c11"))
    assert "0,00 € 2 340,00 € 2 340,00 € 3 120,00 € −780,00 €" in t
    assert "Solde de votre compte" not in t and "en votre faveur" not in t and "Trop-perçu" not in t

def test_c9_arriere_entrant_trois_mois_payes_tous_cites_recu_partiel(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_c9")
    _flux_brut(db_test, "g2_c9_03", "g2_c9", "2026-03", 30000, 0, "Impayé", loyer=30000, charges=0)
    for m in ("2026-04", "2026-05", "2026-06"):
        _flux_brut(db_test, f"g2_c9_{m[-2:]}", "g2_c9", m, TOTAL + 30000, TOTAL, "Partiel")
    _, data = get_quittance_trimestrielle("g2_c9", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["mois_sans_paiement"] == []

    assert data["total"]["reste_loyer"] == 30000
    assert data["total"]["document_paiement"]["solde_compte"] == 30000
    assert data["total"]["document_paiement"]["code"] == "recu_partiel"
    html = _page(app_test, "g2_c9")
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_c9")
    for h in (html, html_pdf):

        t = _texte(h)
        assert "certifie avoir reçu" not in h and 'id="certification-mois"' not in h
        assert "Mois d'avril" in t and "Mois de mai" in t and "Mois de juin" in t
        assert 'id="mois-sans-paiement"' not in h
        assert "Reçu de paiement partiel du 2T26" in t

        assert ("Versements enregistrés sur la période : 2 340,00 €, dont 300,00 € affectés à des dettes plus anciennes ou au crédit de votre compte "
                "(art. 1342-10 du Code civil).") in _texte(h)

def _lignes(h):
    return {i: bool(re.search(rf'<p id="{i}"', h))
            for i in ("arriere-impute", "mois-sans-paiement", "mois-sans-loyer")}

def test_e1_credit_couvre_le_trimestre_rien_encaisse_quittance_soldee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    _seed_locataire(db_test, "g2_e1")
    generer_flux_mensuels("2026-03")
    _payer("g2_e1", "2026-03", 4 * TOTAL)
    for m in ("2026-04", "2026-05", "2026-06"):
        generer_flux_mensuels(m)
    _, data = get_quittance_trimestrielle("g2_e1", 2026, 2)
    assert data["total"]["encaisse"] == 0
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]

    assert data["total"]["paye"] == 3 * TOTAL
    assert data["total"]["statut"] == "Soldé"
    assert data["total"]["document_paiement"]["code"] == "quittance"
    _verifier_quittance_entiere(db_test, app_test, monkeypatch, "g2_e1")

def test_e2_credit_d_un_seul_mois_rien_encaisse_recu_partiel(db_test, app_test, monkeypatch):
    from db.loyers import generer_flux_mensuels
    _seed_locataire(db_test, "g2_e2")
    generer_flux_mensuels("2026-03")
    _payer("g2_e2", "2026-03", 2 * TOTAL)
    for m in ("2026-04", "2026-05", "2026-06"):
        generer_flux_mensuels(m)
    _, data = get_quittance_trimestrielle("g2_e2", 2026, 2)
    assert data["mois_labels"] == ["Avril 2026"]
    assert data["mois_sans_paiement"] == ["Mai 2026", "Juin 2026"]
    assert data["total"]["statut"] == "Partiel"
    assert data["total"]["document_paiement"]["code"] == "recu_partiel"
    html = _page(app_test, "g2_e2")
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_e2")
    for h in (html, html_pdf):

        t = _texte(h)
        assert "certifie avoir reçu" not in h and 'id="certification-mois"' not in h
        assert "Mois d'avril" in t
        assert "Aucun paiement reçu pour : mai 2026, juin 2026." in t
        assert "Reçu de paiement partiel du 2T26" in t

def test_e3_mois_a_du_negatif_avoir_superieur_au_loyer(db_test, app_test):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_e3")
    _flux_brut(db_test, "g2_e3_04", "g2_e3", "2026-04", TOTAL, TOTAL - 10000, "Partiel")
    _flux_brut(db_test, "g2_e3_05", "g2_e3", "2026-05", 0, 0, "Soldé", loyer=0, charges=-10000)
    _flux_brut(db_test, "g2_e3_06", "g2_e3", "2026-06", TOTAL, TOTAL, "Soldé")
    _, data = get_quittance_trimestrielle("g2_e3", 2026, 2)

    assert data["total"]["document_paiement"]["solde_compte"] == 0
    assert data["total"]["reste_loyer"] == 0
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["total"]["statut"] == "Soldé"
    assert data["total"]["document_paiement"]["code"] == "quittance"
    assert "Quittance de loyer du 2T26" in _texte(_page(app_test, "g2_e3"))

def test_e4_arriere_restant_du_jamais_de_quittance(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_locataire(db_test, "g2_e4")
    _flux_brut(db_test, "g2_e4_03", "g2_e4", "2026-03", TOTAL, TOTAL - 50000, "Partiel")
    _flux_brut(db_test, "g2_e4_04", "g2_e4", "2026-04", 0, 10000, "Trop-perçu", loyer=0, charges=0)
    _flux_brut(db_test, "g2_e4_05", "g2_e4", "2026-05", 0, 0, "Soldé", loyer=0, charges=0)
    _flux_brut(db_test, "g2_e4_06", "g2_e4", "2026-06", 0, 0, "Soldé", loyer=0, charges=0)
    _, data = get_quittance_trimestrielle("g2_e4", 2026, 2)

    doc = data["total"]["document_paiement"]
    assert doc["solde_compte"] == 40000 and doc["paye"] == 0 and doc["encaisse_rattache"] == 10000
    assert data["total"]["statut"] == "En attente"
    assert doc["code"] == "aucun"
    html = _page(app_test, "g2_e4")
    assert "AUCUN DOCUMENT A EMETTRE" in html
    assert "<h1>QUITTANCE DE LOYER" not in html
    assert ("Versements enregistrés sur la période : 100,00 €, dont 100,00 € affectés à des dettes plus anciennes ou au crédit de votre compte "
            "(art. 1342-10 du Code civil).") in _texte(html)
    _pdf_refuse(app_test, monkeypatch, "g2_e4")

def test_e5_arriere_impute_dit_sur_le_document(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import generer_flux_mensuels
    _seed_locataire(db_test, "g2_e5")
    generer_flux_mensuels("2026-03")
    for m in ("2026-04", "2026-05", "2026-06"):
        generer_flux_mensuels(m)
        _payer("g2_e5", m, TOTAL)
    _, data = get_quittance_trimestrielle("g2_e5", 2026, 2)

    assert data["total"]["encaisse"] == 3 * TOTAL and data["total"]["paye"] == 2 * TOTAL
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026"]
    assert data["mois_sans_paiement"] == ["Juin 2026"]
    html = _page(app_test, "g2_e5")
    html_pdf, texte = _pdf(app_test, monkeypatch, "g2_e5")
    for h in (html, html_pdf):

        assert ("Versements enregistrés sur la période : 2 340,00 €, dont 780,00 € affectés à des dettes plus anciennes ou au crédit de votre compte "
                "(art. 1342-10 du Code civil).") in _texte(h)
        assert "Aucun paiement reçu pour : juin 2026." in _texte(h)

        assert h.index('id="mois-sans-paiement"') < h.index('id="imputation-1342-10"')
    if texte is not None:
        assert "1342-10" in texte

def test_e5_annuelle_ligne_d_arriere_dans_le_gabarit_annuel(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittance_annuelle
    _seed_locataire(db_test, "g2_e5a", date_entree="2025-01-01")
    _flux_brut(db_test, "g2_e5a_2025_12", "g2_e5a", "2025-12", TOTAL, 0, "Impayé")
    for k in range(1, 13):
        _flux_brut(db_test, f"g2_e5a_{k:02d}", "g2_e5a", f"2026-{k:02d}", 2 * TOTAL, TOTAL, "Partiel")
    _, data = get_quittance_annuelle("g2_e5a", 2026)

    assert data["total"]["encaisse"] == 12 * TOTAL and data["total"]["paye"] == 11 * TOTAL
    html = _page(app_test, "g2_e5a", annuelle=True)
    html_pdf, _ = _pdf(app_test, monkeypatch, "g2_e5a", annuelle=True)
    for h in (html, html_pdf):
        assert ("Versements enregistrés sur la période : 9 360,00 €, dont 780,00 € affectés à des dettes plus anciennes ou au crédit de votre compte "
                "(art. 1342-10 du Code civil).") in _texte(h)
        assert "Non réglé : décembre 2026." in _texte(h)
