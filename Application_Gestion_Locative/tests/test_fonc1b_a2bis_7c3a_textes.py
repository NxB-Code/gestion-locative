"""Documentation retirée de la version publique."""
import html as _html_lib
import re
import sqlite3

import pytest

LOYER_HC = 60000
CHARGES = 18000
TOTAL = LOYER_HC + CHARGES

PIED_COMMERCIAL = "Bail commercial — Quittance délivrée gratuitement."
PIED_APERCU_COMMERCIAL = "Bail commercial — Document généré automatiquement. Quittance délivrée gratuitement."
PIED_ANNUELLE_HABITATION = "Conformément à l'article 21 de la loi n°89-462 du 6 juillet 1989 — Quittance annuelle délivrée gratuitement sur demande."
PAS_FACTURE = "Ce document ne vaut pas facture."

def _texte(html):
    """Documentation retirée de la version publique."""
    sans_en_ligne = re.sub(r"</?(?:strong|em|b|i|span)(?:\s[^>]*)?>", "", html)
    return _html_lib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sans_en_ligne))).strip()

def _seed(db_path, id_loc, type_lot, forme=None, societe="soc_7c3a", entree="2026-01-01", fin="2026-12-31"):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, ?)", (societe, f"SCI Sept C Trois {societe}"))
    if forme is not None:
        conn.execute("UPDATE societes SET forme_juridique = ?, capital_social = 100000 WHERE id_societe = ?", (forme, societe))
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base, type_lot, mode_suivi_override)
           VALUES (?, ?, '1 rue Sept C Trois', 42.0, ?, ?, ?, '')""",
        (f"bien_{id_loc}", societe, LOYER_HC, CHARGES, type_lot))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, renouvellement_tacite, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'c3@example.test', 1, 'Trimestrielle', 'Actif', ?, ?, 0, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", entree, fin, LOYER_HC, CHARGES, LOYER_HC, LOYER_HC))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, encaisse, statut):
    from db.loyers import calculer_solde_comptable
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-04-05', ?, ?, 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, LOYER_HC, CHARGES, TOTAL, encaisse,
         calculer_solde_comptable(TOTAL, encaisse), statut, f"Q-{mois}-{id_loc}"))
    conn.commit()
    conn.close()

def _html_pdf(client, monkeypatch, url):
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, "get_pdf_engine", lambda: "fake")
    monkeypatch.setattr(pdf_service, "html_vers_pdf", lambda html: prises.append(html) or b"%PDF-1.4\n% 7c3a")
    r = client.get(url)
    assert r.status_code == 200 and len(prises) == 1
    return prises[0]

def _page(client, url):
    r = client.get(url)
    assert r.status_code == 200
    return r.get_data(as_text=True)

def _borner_a_avril(db_path, id_loc):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE locataires SET date_expiration_bail='2026-04-30', renouvellement_tacite=0 WHERE id_locataire=?",
                 (id_loc,))
    conn.commit()
    conn.close()

@pytest.fixture
def semis(db_test):
    """Documentation retirée de la version publique."""
    for type_lot, nom in (("Appartement", "hab"), ("Local commercial", "com")):
        for est_recu in (False, True):
            loc = f"c3_{nom}_{'r' if est_recu else 'q'}"
            _seed(db_test, loc, type_lot)
            _flux(db_test, loc, "2026-04", 46800 if est_recu else TOTAL, "Partiel" if est_recu else "Soldé")
            _borner_a_avril(db_test, loc)
            ann = f"c3a_{nom}_{'r' if est_recu else 'q'}"
            _seed(db_test, ann, type_lot, entree="2026-04-01", fin="2026-04-30" if est_recu else "2026-06-30")
            if est_recu:
                _flux(db_test, ann, "2026-04", 46800, "Partiel")
            else:
                for mois in ("2026-04", "2026-05", "2026-06"):
                    _flux(db_test, ann, mois, TOTAL, "Soldé")
    return db_test

def _documents(client, monkeypatch, nom, est_recu):
    """Documentation retirée de la version publique."""
    q = 'r' if est_recu else 'q'
    loc = f"c3_{nom}_{q}"
    ann = f"c3a_{nom}_{q}"
    return {
        "mensuelle_pdf": _texte(_html_pdf(client, monkeypatch, f"/quittances/flx_{loc}_2026-04/pdf")),
        "mensuelle_apercu": _texte(_page(client, f"/quittances/flx_{loc}_2026-04")),
        "trimestrielle_apercu": _texte(_page(client, f"/quittances/trimestrielle/{loc}?annee=2026&trimestre=2")),
        "trimestrielle_pdf": _texte(_html_pdf(client, monkeypatch, f"/quittances/trimestrielle/{loc}/pdf?annee=2026&trimestre=2")),
        "annuelle": _texte(_page(client, f"/quittances/annuelle/{ann}?annee=2026")),
    }

def test_pied_commercial_quittance_tous_documents(semis, app_test, monkeypatch):
    docs = _documents(app_test, monkeypatch, "com", False)
    for nom in ("mensuelle_pdf", "trimestrielle_apercu", "trimestrielle_pdf", "annuelle"):
        assert PIED_COMMERCIAL in docs[nom], nom
    assert PIED_APERCU_COMMERCIAL in docs["mensuelle_apercu"]
    for nom, texte in docs.items():
        assert "L145-1" not in texte, nom
        assert "Code de commerce" not in texte, nom
        assert "sur demande" not in texte, nom
        assert "89-462" not in texte, nom

def test_annuelle_habitation_garde_l_article_21(semis, app_test, monkeypatch):
    texte = _documents(app_test, monkeypatch, "hab", False)["annuelle"]
    assert PIED_ANNUELLE_HABITATION in texte
    assert "Bail commercial" not in texte

@pytest.mark.parametrize("est_recu", [False, True])
def test_ne_vaut_pas_facture_sur_tout_document_commercial(semis, app_test, monkeypatch, est_recu):
    for nom, texte in _documents(app_test, monkeypatch, "com", est_recu).items():
        assert texte.count(PAS_FACTURE) == 1, f"{nom} (reçu={est_recu})"

@pytest.mark.parametrize("est_recu", [False, True])
def test_ne_vaut_pas_facture_jamais_sur_l_habitation(semis, app_test, monkeypatch, est_recu):
    for nom, texte in _documents(app_test, monkeypatch, "hab", est_recu).items():
        assert "ne vaut pas facture" not in texte, f"{nom} (reçu={est_recu})"

def test_reçus_commerciaux_gardent_leur_texte_propre(semis, app_test, monkeypatch):
    docs = _documents(app_test, monkeypatch, "com", True)
    assert "Reçu délivré pour un paiement partiel." in docs["mensuelle_pdf"]
    assert "Reçu délivré pour un paiement partiel." in docs["trimestrielle_pdf"]
    assert "Reçu de paiements partiels — Ce document atteste uniquement les sommes reçues" in docs["annuelle"]
    assert "Bail commercial — Quittance délivrée gratuitement." not in docs["annuelle"]

@pytest.mark.parametrize("saisie,attendu", [
    ("SCI", "Société civile immobilière"),
    ("sci", "Société civile immobilière"),
    ("S C I", "Société civile immobilière"),
    ("  Sci ", "Société civile immobilière"),
    ("SARL", "SARL"),
    ("SCI familiale", "SCI familiale"),
    ("Société civile immobilière", "Société civile immobilière"),
    ("", ""),
    (None, None),
])
def test_forme_en_toutes_lettres_fonction(saisie, attendu):
    from db.quittances_presentation import forme_en_toutes_lettres
    assert forme_en_toutes_lettres(saisie) == attendu

@pytest.mark.parametrize("saisie,imprimee", [
    ("SCI", "Société civile immobilière"),
    ("sci", "Société civile immobilière"),
    ("S C I", "Société civile immobilière"),
    ("SARL", "SARL"),
    ("SCI familiale", "SCI familiale"),
])
def test_forme_en_toutes_lettres_document_imprime(db_test, app_test, monkeypatch, saisie, imprimee):
    societe = "soc_forme_" + re.sub(r"\W", "", saisie).lower()
    _seed(db_test, "c3_" + societe, "Appartement", forme=saisie, societe=societe)
    _flux(db_test, "c3_" + societe, "2026-04", TOTAL, "Soldé")
    texte = _texte(_html_pdf(app_test, monkeypatch, f"/quittances/flx_c3_{societe}_2026-04/pdf"))
    mention = f"SCI Sept C Trois {societe} – {imprimee} – Capital social"
    assert mention in texte
    if saisie != imprimee:
        assert f"– {saisie} –" not in texte

def test_intervalle_mois_texte_elision_et_minuscule():
    from db.quittances_presentation import intervalle_mois_texte
    assert intervalle_mois_texte("Janvier 2026", "Décembre 2026") == "de janvier 2026 à décembre 2026"
    assert intervalle_mois_texte("Avril 2026", "Juin 2026") == "d'avril 2026 à juin 2026"
    assert intervalle_mois_texte("Août 2026", "Octobre 2026") == "d'août 2026 à octobre 2026"
    assert intervalle_mois_texte("Octobre 2026", "Décembre 2026") == "d'octobre 2026 à décembre 2026"
    assert intervalle_mois_texte("Mars 2026", "Avril 2026") == "de mars 2026 à avril 2026"

def test_annuelle_en_tete_et_certification_en_minuscule_avec_elision(semis, app_test):
    from db.loyers import get_quittance_annuelle
    _, data = get_quittance_annuelle("c3a_hab_q", 2026)
    assert data["mois_labels"] == ["Avril 2026", "Mai 2026", "Juin 2026"]
    assert data["mois_avec_flux"][0] == "Avril 2026" and data["mois_avec_flux"][-1] == "Juin 2026"
    texte = _texte(_page(app_test, "/quittances/annuelle/c3a_hab_q?annee=2026"))
    assert "Année 2026 — d'avril 2026 à juin 2026" in texte
    assert "pour les mois d'avril 2026, mai 2026, juin 2026." in texte
    assert "mois de avril" not in texte
    assert "du Avril" not in texte and "mois de Avril" not in texte

def test_annuelle_de_janvier_a_decembre_et_non_regle_en_minuscule(db_test, app_test):
    from db.loyers import get_quittance_annuelle
    _seed(db_test, "c3_jan", "Appartement")
    _flux(db_test, "c3_jan", "2026-01", TOTAL, "Soldé")
    _flux(db_test, "c3_jan", "2026-12", 0, "Impayé")
    _, data = get_quittance_annuelle("c3_jan", 2026)
    assert data["mois_sans_paiement"] == ["Décembre 2026"]
    texte = _texte(_page(app_test, "/quittances/annuelle/c3_jan?annee=2026"))
    assert "Année 2026 — de janvier 2026 à décembre 2026" in texte
    assert "Non réglé : décembre 2026." in texte
    assert "pour les mois de janvier 2026." in texte
    assert "Non réglé : Décembre" not in texte and "mois de Janvier" not in texte and "du Janvier" not in texte

@pytest.mark.parametrize("texte_mois,attendu", [
    ("avril 2026", "d'"), ("Avril 2026", "d'"), ("août 2026", "d'"), ("Août 2026, septembre 2026", "d'"),
    ("octobre, novembre et décembre 2026", "d'"), ("  octobre 2026", "d'"),
    ("janvier 2026", "de "), ("février et mars 2026", "de "), ("mars 2026", "de "), ("mai, juin 2026", "de "),
    ("juin 2026", "de "), ("juillet 2026", "de "), ("septembre 2026", "de "), ("novembre 2026", "de "),
    ("décembre 2026", "de "), ("", "de "),
])
def test_liaison_premier_mois_fonction(texte_mois, attendu):
    from db.quittances_presentation import liaison_premier_mois
    assert liaison_premier_mois(texte_mois) == attendu

def test_liaison_premier_mois_seul_le_premier_mois_compte():
    from db.quittances_presentation import liaison_premier_mois
    assert liaison_premier_mois("mars, avril et mai 2026") == "de "
    assert liaison_premier_mois("avril, mai et juin 2026") == "d'"

def test_texte_n_ajoute_aucune_espace_avant_la_ponctuation():
    assert _texte("<p>pour les mois d'<strong>avril 2026</strong>.</p>") == "pour les mois d'avril 2026."
    assert _texte("<p>mois <b>mai</b>, juin</p><p>suite</p>") == "mois mai, juin suite"

def test_trimestrielle_certification_elision_avril_mai_juin_apercu_et_pdf(semis, app_test, monkeypatch):
    url = "/quittances/trimestrielle/c3a_hab_q?annee=2026&trimestre=2"
    apercu = _texte(_page(app_test, url))
    pdf = _texte(_html_pdf(app_test, monkeypatch, url.replace("c3a_hab_q", "c3a_hab_q/pdf", 1)))
    for nom, texte in (("aperçu", apercu), ("pdf", pdf)):
        assert "pour les mois d'avril, mai et juin 2026." in texte, nom
        assert "mois de avril" not in texte, nom

def test_trimestrielle_certification_sans_elision_janvier_a_mars_apercu_et_pdf(db_test, app_test, monkeypatch):
    _seed(db_test, "c3_t1", "Appartement")
    for mois in ("2026-01", "2026-02", "2026-03"):
        _flux(db_test, "c3_t1", mois, TOTAL, "Soldé")
    url = "/quittances/trimestrielle/c3_t1?annee=2026&trimestre=1"
    apercu = _texte(_page(app_test, url))
    pdf = _texte(_html_pdf(app_test, monkeypatch, url.replace("c3_t1", "c3_t1/pdf", 1)))
    for nom, texte in (("aperçu", apercu), ("pdf", pdf)):
        assert "pour les mois de janvier, février et mars 2026." in texte, nom
        assert "mois d'janvier" not in texte, nom

def test_annuelle_certification_sans_elision_mars_a_mai_et_avec_elision_aout(db_test, app_test):
    _seed(db_test, "c3_mar", "Appartement", entree="2026-03-01", fin="2026-05-31")
    for mois in ("2026-03", "2026-04", "2026-05"):
        _flux(db_test, "c3_mar", mois, TOTAL, "Soldé")
    _seed(db_test, "c3_aou", "Appartement", entree="2026-08-01", fin="2026-09-30")
    for mois in ("2026-08", "2026-09"):
        _flux(db_test, "c3_aou", mois, TOTAL, "Soldé")
    mars = _texte(_page(app_test, "/quittances/annuelle/c3_mar?annee=2026"))
    aout = _texte(_page(app_test, "/quittances/annuelle/c3_aou?annee=2026"))
    assert "pour les mois de mars 2026, avril 2026, mai 2026." in mars
    assert "pour les mois d'août 2026, septembre 2026." in aout
