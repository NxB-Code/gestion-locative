"""Documentation retirée de la version publique."""
import html as _html_lib
import re
import sqlite3

LOYER_HC = 60000
CHARGES = 18000
TOTAL = LOYER_HC + CHARGES

def _texte(html):
    """Documentation retirée de la version publique."""
    sans_titre = re.sub(r"<title>.*?</title>", "", html, flags=re.S)
    sans_en_ligne = re.sub(r"</?(?:strong|em|b|i|span)(?:\s[^>]*)?>", "", sans_titre)
    return _html_lib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sans_en_ligne))).strip()

def _seed(db_path, id_loc, entree="2026-01-01", fin="2026-12-31"):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('soc_7c3b1', 'SCI Sept C Trois B Un')")
    conn.execute(
        """INSERT OR IGNORE INTO biens
               (id_bien, id_societe, adresse_complete, surface_m2, loyer_hc_base, charges_base, type_lot, mode_suivi_override)
           VALUES (?, 'soc_7c3b1', '1 rue Sept C Trois', 42.0, ?, ?, 'Appartement', '')""",
        (f"bien_{id_loc}", LOYER_HC, CHARGES))
    conn.execute(
        """INSERT OR IGNORE INTO locataires
               (id_locataire, id_bien_affecte, identite_complete, email_contact,
                consentement_email, periodicite_quittance, statut_locataire,
                date_entree_bail, date_expiration_bail, renouvellement_tacite, loyer_hc_bail,
                charges_bail, depot_garantie, loyer_hc_indexe)
           VALUES (?, ?, ?, 'c3@example.test', 1, 'Mensuelle', 'Actif', ?, ?, 0, ?, ?, ?, ?)""",
        (id_loc, f"bien_{id_loc}", f"Locataire {id_loc}", entree, fin, LOYER_HC, CHARGES, LOYER_HC, LOYER_HC))
    conn.commit()
    conn.close()

def _flux(db_path, id_loc, mois, numero):
    from db.loyers import calculer_solde_comptable
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    conn.execute(
        """INSERT INTO flux_financiers
               (id_transaction, mois_facturation, id_locataire,
                loyer_hc_appele, charges_appelees, total_appele,
                total_encaisse_reel, date_encaissement, solde_comptable,
                statut_paiement, type_document, numero_quittance, archive)
           VALUES (?, ?, ?, ?, ?, ?, ?, '2026-04-05', ?, 'Soldé', 'Quittance', ?, 0)""",
        (f"flx_{id_loc}_{mois}", mois, id_loc, LOYER_HC, CHARGES, TOTAL, TOTAL,
         calculer_solde_comptable(TOTAL, TOTAL), numero))
    conn.commit()
    conn.close()

def _page(client, url):
    r = client.get(url)
    assert r.status_code == 200
    return r.get_data(as_text=True)

def test_apercu_numerote_mois_en_lettres(db_test, app_test):
    _seed(db_test, "b1_num")
    _flux(db_test, "b1_num", "2026-03", "Q-2026-03-b1_num")
    texte = _texte(_page(app_test, "/quittances/flx_b1_num_2026-03"))

    assert re.search(r"N° Q-2026-03-\S+ — mars 2026", texte)
    assert "Détail du paiement — mars 2026" in texte
    assert "— 2026-03" not in texte
    assert "— Mars 2026" not in texte

def test_apercu_sans_numero_le_mois_ouvre_la_ligne(db_test, app_test):
    _seed(db_test, "b1_sans")
    _flux(db_test, "b1_sans", "2026-03", None)
    html = _page(app_test, "/quittances/flx_b1_sans_2026-03")
    assert re.search(r'<div class="num">\s*Mars 2026\s*</div>', html)
    texte = _texte(html)
    assert "Détail du paiement — mars 2026" in texte
    assert "2026-03" not in texte

def test_apercu_mois_en_elision(db_test, app_test):
    _seed(db_test, "b1_avr")
    _flux(db_test, "b1_avr", "2026-04", "Q-2026-04-b1_avr")
    texte = _texte(_page(app_test, "/quittances/flx_b1_avr_2026-04"))
    assert "Détail du paiement — avril 2026" in texte
    assert re.search(r"N° Q-2026-04-\S+ — avril 2026", texte)
    assert "— 2026-04" not in texte

def test_intervalle_un_seul_mois_et_temoin():
    from db.quittances_presentation import intervalle_mois_texte
    assert intervalle_mois_texte("Mars 2026", "Mars 2026") == "mars 2026"
    assert intervalle_mois_texte("Avril 2026", "Avril 2026") == "avril 2026"
    assert intervalle_mois_texte("Janvier 2026", "Décembre 2026") == "de janvier 2026 à décembre 2026"
    assert intervalle_mois_texte("Avril 2026", "Juin 2026") == "d'avril 2026 à juin 2026"

def test_annuelle_imprimee_d_un_seul_mois(db_test, app_test):
    _seed(db_test, "b1_dec", entree="2026-12-01", fin="2026-12-31")
    _flux(db_test, "b1_dec", "2026-12", "9")
    texte = _texte(_page(app_test, "/quittances/annuelle/b1_dec?annee=2026"))
    assert "Année 2026 — décembre 2026" in texte
    assert "à décembre 2026" not in texte
