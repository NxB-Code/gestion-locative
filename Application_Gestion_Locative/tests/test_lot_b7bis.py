"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from tests.test_cp10_cloture_mensuelle_directe import _seed_cp10
from tests.test_correction_ag11_ag12 import _restitution, _socle

RACINE = Path(__file__).resolve().parent.parent

def _texte_pdf(data):
    return " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)

def _texte_html(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("\xa0", " ")

def _ligne(texte_page, nom):
    """Documentation retirée de la version publique."""
    debut = texte_page.find(nom)
    assert debut >= 0, nom
    fin = texte_page.find("</tr>", debut)
    return _texte_html(texte_page[debut:fin if fin >= 0 else len(texte_page)])

def _gabarit(nom):
    return (RACINE / "templates" / nom).read_text(encoding="utf-8")

FRAGMENTS_CONSIGNE = ("à vérifier", "Vérifiez les justificatifs", "Majoration de retard à vérifier")

def test_gabarit_lettre_sans_consigne_interne():
    contenu = _gabarit("dg_lettre_restitution.html")
    for fragment in FRAGMENTS_CONSIGNE:
        assert fragment not in contenu

@pytest.mark.parametrize("cas", ("dans_les_delais", "retard_incertain", "retard_en_cours"))
def test_lettre_apercu_et_pdf_sans_consigne_interne(db_test, app_test, cas):
    _socle(db_test)
    if cas == "dans_les_delais":

        _restitution(db_test, 80000, 80000, date_restitution="2026-01-20")
    elif cas == "retard_incertain":
        _restitution(db_test, 80000, 80000, date_restitution="2026-04-10")
    else:
        _restitution(db_test, 80000, 80000, date_restitution="2026-02-05", statut="En cours")
    lettre = app_test.get("/dg/loc_ag_A/lettre")
    pdf = app_test.get("/dg/loc_ag_A/lettre/pdf")
    assert (lettre.status_code, pdf.status_code) == (200, 200)
    html, texte = lettre.get_data(as_text=True), _texte_pdf(pdf.data)
    for fragment in FRAGMENTS_CONSIGNE:
        assert fragment not in html
        assert fragment not in texte
    assert "Majoration" not in html

@pytest.mark.parametrize("aujourdhui, visible", (
    (date(2026, 6, 14), False),
    (date(2026, 6, 15), False),
    (date(2026, 6, 16), True),
))
def test_consigne_interne_seulement_si_retard_reel(db_test, app_test, monkeypatch, aujourdhui, visible):
    import routes.locatif.dg as dg

    class DateFixe(date):
        @classmethod
        def today(cls):
            return cls(aujourdhui.year, aujourdhui.month, aujourdhui.day)

    monkeypatch.setattr(dg, "date", DateFixe)
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, "
                 "date_remise_cles, depot_initial, montant_dg, deductions, montant_restitue, statut) "
                 "VALUES ('r_b7', 'loc_ag_A', '2026-06-01', '2026-05-15', 80000, 80000, 80000, 0, 'En cours')")
    conn.commit()
    conn.close()
    liste = app_test.get("/dg").get_data(as_text=True)

    assert liste.count("Majoration à vérifier") == (2 if visible else 0)

@pytest.mark.parametrize("rest, attendu", (
    ({"deductions": 80000, "presence_degradations": 1}, "aucun"),
    ({"deductions": 80000, "presence_degradations": 0}, "a_verifier"),
    ({"deductions": 79999, "presence_degradations": 1}, "du"),
    ({"retenue_degradations": 80000}, "aucun"),
    ({"retenue_degradations": 79999}, "du"),
    ({"retenue_nettoyage": 50000, "retenue_autres": 30000}, "aucun"),
    ({"retenue_loyers": 80000}, "a_verifier"),
), ids=("edl_totale_case_cochee", "edl_totale_sans_case", "edl_partielle_case_cochee",
        "ventile_degradations_total", "ventile_degradations_moins1", "ventile_nettoyage_autres",
        "loyers_sans_dette_prouvee"))
def test_qualification_retenue_totale_justifiee_par_edl(db_test, rest, attendu):
    from routes.locatif.dg import _qualifier_solde_dg_a_echeance
    ligne = {"montant_dg": 80000, "depot_initial": 80000, "deductions": 0, "retenue_loyers": 0,
             "retenue_degradations": 0, "retenue_nettoyage": 0, "retenue_autres": 0,
             "presence_degradations": 0}
    ligne.update(rest)

    assert _qualifier_solde_dg_a_echeance("loc_inconnu", ligne, 80000, date(2026, 2, 10)) == attendu

def test_alerte_sans_fin_retenue_totale_edl_en_cours(db_test, app_test):
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, "
                 "date_remise_cles, depot_initial, montant_dg, deductions, montant_restitue, "
                 "statut, presence_degradations) VALUES "
                 "('r_b7_edl', 'loc_ag_A', '2026-02-05', '2026-01-10', 80000, 80000, 80000, 0, "
                 "'En cours', 1)")
    conn.commit()
    conn.close()
    liste = app_test.get("/dg").get_data(as_text=True)
    assert "Locataire Fictif A" in liste
    blocs = [m.group(0) for m in re.finditer(r"<(tr|li)\b.*?</\1>", liste, re.S)
             if "Locataire Fictif A" in m.group(0)]
    assert blocs
    for bloc in blocs:
        assert "à vérifier" not in bloc and "Pénalité" not in bloc

@pytest.mark.parametrize("chemin", ("/dg/loc_ag_A/lettre", "/dg/loc_ag_A/lettre/pdf"))
def test_qualification_qui_leve_est_bloquee_par_la_garde_r02(db_test, app_test, monkeypatch, chemin):

    import db.depot_garantie as depot_garantie

    def _leve(*args, **kwargs):
        raise RuntimeError("donnee corrompue simulee")

    monkeypatch.setattr(depot_garantie, "_qualifier_solde_dg_a_echeance", _leve)
    _socle(db_test)
    _restitution(db_test, 80000, 0)
    refus = app_test.get(chemin)
    assert refus.status_code == 302
    assert "blocage_penalite=1" in refus.headers["Location"]
    confirme = app_test.get(chemin + "?confirmer_sans_penalite=1")
    assert confirme.status_code == 200

def test_liste_dg_survit_a_une_qualification_qui_leve(db_test, app_test, monkeypatch):

    import db.depot_garantie as depot_garantie

    def _leve(*args, **kwargs):
        raise RuntimeError("donnee corrompue simulee")

    monkeypatch.setattr(depot_garantie, "_qualifier_solde_dg_a_echeance", _leve)
    _socle(db_test)
    _restitution(db_test, 80000, 0, statut="En cours")
    assert app_test.get("/dg").status_code == 200

@pytest.mark.parametrize("indexe, attendu", (
    (84000, 84000),
    (78000, 78000),
    (0, 80000),
    (None, 80000),
), ids=("indexe_hausse", "indexe_baisse", "indexe_zero", "indexe_null"))
def test_assiette_majoration_loyer_en_vigueur(db_test, indexe, attendu):
    from db.loyers import _get_loyer_hc_locataire
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET loyer_hc_indexe=? WHERE id_locataire='loc_ag_A'", (indexe,))
    conn.commit()
    conn.close()
    assert _get_loyer_hc_locataire("loc_ag_A") == attendu

def test_lettre_majoration_sur_loyer_indexe(db_test, app_test):
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET loyer_hc_indexe=84000 WHERE id_locataire='loc_ag_A'")
    conn.commit()
    conn.close()

    _restitution(db_test, 80000, 0, date_restitution="2026-04-10")
    html = _texte_html(app_test.get("/dg/loc_ag_A/lettre").get_data(as_text=True))
    assert "168,00" in html
    assert "160,00" not in html

@pytest.mark.parametrize("cles, restitution, attendu", (

    (date(2025, 12, 31), date(2026, 1, 31), 0),
    (date(2025, 12, 31), date(2026, 2, 1), 8000),
    (date(2025, 12, 31), date(2026, 3, 30), 16000),
    (date(2025, 12, 31), date(2026, 3, 31), 16000),
    (date(2025, 12, 31), date(2026, 4, 1), 24000),

    (date(2026, 1, 31), date(2026, 3, 29), 8000),
    (date(2026, 1, 31), date(2026, 3, 31), 8000),

    (date(2026, 1, 10), date(2026, 2, 10), 0),
    (date(2026, 1, 10), date(2026, 2, 11), 8000),
    (date(2026, 1, 10), date(2026, 3, 10), 8000),
    (date(2026, 1, 10), date(2026, 3, 11), 16000),
), ids=("limite31_jour_limite", "limite31_lendemain", "limite31_30mars", "limite31_31mars",
        "limite31_1avril", "cles3101_29mars", "cles3101_31mars",
        "limite1002_jour_limite", "limite1002_lendemain", "limite1002_10mars", "limite1002_11mars"))
def test_decompte_mois_de_retard_sur_date_limite_plus_n_mois(cles, restitution, attendu):
    from db.loyers import calculer_penalite_dg
    assert calculer_penalite_dg(cles, restitution, 80000, True) == attendu

def test_penalite_edl_non_conforme_deux_mois():
    from db.loyers import calculer_penalite_dg

    assert calculer_penalite_dg(date(2026, 1, 31), date(2026, 3, 31), 80000, False) == 0
    assert calculer_penalite_dg(date(2026, 1, 31), date(2026, 4, 1), 80000, False) == 8000

def test_docstring_penalite_note_exception_adresse():
    from db.loyers import calculer_penalite_dg
    assert "adresse" in calculer_penalite_dg.__doc__ and "al. 5" in calculer_penalite_dg.__doc__

@pytest.mark.parametrize("statut, appele, encaisse, attendu", (
    ("Soldé", 80000, 80000, "Soldé"),
    ("Soldé", 80000, 79999, "Partiel"),
    ("Soldé", 80000, 79998, "Partiel"),
    ("Soldé", 80000, 80001, "Soldé"),
    ("Soldé", 80000, 0, "Partiel"),
    ("Partiel", 80000, 79999, "Partiel"),
    ("Impayé", 80000, 0, "Impayé"),
    ("Trop-perçu", 80000, 80001, "Trop-perçu"),
    ("Soldé", None, None, "Soldé"),
), ids=("exact", "reste1", "reste2", "credit1", "rien_encaisse", "partiel", "impaye", "trop_percu", "sans_montants"))
def test_statut_affiche_flux_regle_unique(statut, appele, encaisse, attendu):
    from db.loyers import statut_affiche_flux
    flux = {"statut_paiement": statut, "total_appele": appele, "total_encaisse_reel": encaisse}
    assert statut_affiche_flux(flux) == attendu

def test_statut_affiche_flux_accepte_une_ligne_sqlite(db_test):
    from db.loyers import statut_affiche_flux
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    ligne = conn.execute("SELECT 'Soldé' AS statut_paiement, 80000 AS total_appele, "
                         "79999 AS total_encaisse_reel").fetchone()
    conn.close()
    assert statut_affiche_flux(ligne) == "Partiel"

def test_sql_statut_affiche_flux_est_le_miroir_de_la_fonction(db_test):
    from db.loyers import sql_statut_affiche_flux, statut_affiche_flux
    conn = sqlite3.connect(db_test)
    cas = [("Soldé", 80000, e) for e in (79998, 79999, 80000, 80001)] + [
        ("Partiel", 80000, 79999), ("Impayé", 80000, 0)]
    for statut, appele, encaisse in cas:
        sql = sql_statut_affiche_flux("f")
        valeur = conn.execute(
            f"SELECT {sql} FROM (SELECT ? AS statut_paiement, ? AS total_appele, "
            "? AS total_encaisse_reel) f", (statut, appele, encaisse)).fetchone()[0]
        assert valeur == statut_affiche_flux(
            {"statut_paiement": statut, "total_appele": appele, "total_encaisse_reel": encaisse})
    conn.close()

def _semer_ligne_soldee_historique(db_path, encaisse=79999):
    """Documentation retirée de la version publique."""
    _seed_cp10(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE flux_financiers SET total_encaisse_reel=?, solde_comptable=?, rapproche=0 "
                 "WHERE id_transaction='flux_cp10_direct'", (encaisse, 80000 - encaisse))
    conn.execute("UPDATE flux_paiements_details SET montant_paye=? "
                 "WHERE id_transaction='flux_cp10_direct'", (encaisse,))
    conn.commit()
    conn.close()

def test_cloture_ligne_historique_soldee_affiche_partiel(db_test, app_test):
    _semer_ligne_soldee_historique(db_test)
    html = app_test.get("/rapports/cloture-mensuelle?mois=2026-03&societe=soc_cp10").get_data(as_text=True)
    ligne = _ligne(html, "Loc Direct")
    assert "flux_cp10_direct Partiel" in ligne
    assert "Soldé" not in ligne
    assert "0,01 € dû" in ligne
    assert "Reste du (mois courant ou arriere)" in ligne

@pytest.mark.parametrize("encaisse, dit_du, dit_credit", (
    (79998, "0,02 € dû", False),
    (79999, "0,01 € dû", False),
    (80000, False, False),
    (80001, False, "crédit 0,01 €"),
    (80002, False, "crédit 0,02 €"),
), ids=("reste2", "reste1", "exact", "credit1", "credit2"))
def test_cloture_rendu_html_exact_au_centime(db_test, app_test, encaisse, dit_du, dit_credit):
    _semer_ligne_soldee_historique(db_test, encaisse)
    html = app_test.get("/rapports/cloture-mensuelle?mois=2026-03&societe=soc_cp10").get_data(as_text=True)
    ligne = _ligne(html, "Loc Direct")
    assert (dit_du in ligne) if dit_du else (" dû" not in ligne)
    assert (dit_credit in ligne) if dit_credit else ("crédit" not in ligne)

def test_gabarit_cloture_sans_seuil_de_tolerance():
    contenu = _gabarit("cloture_mensuelle_directe.html")
    assert "ligne.solde > 0" in contenu and "ligne.solde < 0" in contenu
    assert "ligne.solde > 2" not in contenu and "ligne.solde < -2" not in contenu
    assert "SEUIL_TOLERANCE_PAIEMENT" not in contenu

ECRANS_STATUT = (

    ("flux_liste", "/flux?mois_debut=2026-03&mois_fin=2026-03", "tr", "flux_cp10_direct"),
    ("cloture", "/rapports/cloture-mensuelle?mois=2026-03&societe=soc_cp10", "tr", "flux_cp10_direct"),
    ("rapport_mensuel_pdf", "/rapports/mensuel?mois=2026-03&societe=soc_cp10", "pdf", "Loc Direct"),

    ("tableau_de_bord", "/aujourdhui", "tr", "Loc Direct"),
    ("fiche_locataire", "/locataires/loc_cp10_direct/modifier", "tr", "2026-03"),
    ("quittances", "/quittances", "tr", "flux_cp10_direct"),
    ("quittance_apercu", "/quittances/flux_cp10_direct", "statut", "Statut"),
    ("paiement_du_flux", "/flux/flux_cp10_direct/paiement", "statut", "Statut"),
)

def _segments_a_lire(brut, mode, ancre):
    if mode == "pdf":
        texte = _texte_pdf(brut)
        debut = texte.find(ancre)
        assert debut >= 0, ancre
        return [texte[debut:debut + 160]]
    if mode == "statut":
        texte = _texte_html(brut)
        return [texte[m.start():m.start() + 40] for m in re.finditer(ancre, texte)]
    lignes = re.findall(r"<tr.*?</tr>", brut, re.S)
    return [_texte_html(l) for l in lignes if ancre in l]

@pytest.mark.parametrize("url, mode, ancre", [(e[1], e[2], e[3]) for e in ECRANS_STATUT],
                         ids=[e[0] for e in ECRANS_STATUT])
def test_aucun_ecran_n_affiche_solde_pour_une_ligne_avec_reste_du(db_test, app_test, monkeypatch, url, mode, ancre):
    """Documentation retirée de la version publique."""
    _semer_ligne_soldee_historique(db_test)
    reponse = app_test.get(url)
    assert reponse.status_code == 200
    brut = reponse.data if mode == "pdf" else reponse.get_data(as_text=True)
    segments = _segments_a_lire(brut, mode, ancre)
    assert segments, (url, ancre)
    for segment in segments:
        assert "Partiel" in segment, segment
        assert "Soldé" not in segment, segment

def test_ecran_flux_contextuel_statut_affiche(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer_ligne_soldee_historique(db_test)
    from db.loyers import statut_affiche_flux
    import app as application

    assert "statut_cache_flux" not in application.app.jinja_env.filters
    assert statut_affiche_flux({"statut_paiement": "Soldé", "total_appele": 80000, "total_encaisse_reel": 79999}) == "Partiel"

    assert "f.vignette_flux" in _gabarit("flux_table_contextuel.html")
    assert "statut_affiche_flux" not in _gabarit("flux_table_contextuel.html")
    assert "statut_cache_flux" not in _gabarit("flux_table_contextuel.html")

def test_filtres_flux_sur_le_statut_affiche(db_test):
    from db.entites import get_flux, get_flux_synthese
    _semer_ligne_soldee_historique(db_test)
    partiels = [f["id_transaction"] for f in get_flux(statut="Partiel")]
    soldes = [f["id_transaction"] for f in get_flux(statut="Soldé")]
    assert "flux_cp10_direct" in partiels
    assert "flux_cp10_direct" not in soldes
    assert get_flux_synthese(id_societe="soc_cp10", mois_debut="2026-03", mois_fin="2026-03")["nb_impayes"] == 2

def test_filtre_flux_une_ligne_exacte_reste_soldee(db_test):
    from db.entites import get_flux, get_flux_synthese
    _semer_ligne_soldee_historique(db_test, 80000)
    assert "flux_cp10_direct" in [f["id_transaction"] for f in get_flux(statut="Soldé")]
    assert "flux_cp10_direct" not in [f["id_transaction"] for f in get_flux(statut="Partiel")]
    assert get_flux_synthese(id_societe="soc_cp10", mois_debut="2026-03", mois_fin="2026-03")["nb_impayes"] == 1

@pytest.mark.parametrize("total_chaine, encaisse, code_quittance", (
    (80001, 80000, "quittance"),
    (80000, 80000, "quittance"),
    (79999, 79999, "recu_partiel"),
    (79998, 79999, "recu_partiel"),
), ids=("report_debit_1", "exact", "report_credit_1_paye", "credit"))
def test_cloture_et_ecran_quittances_qualifient_pareil(db_test, total_chaine, encaisse, code_quittance):
    """Documentation retirée de la version publique."""
    from db.loyers import get_quittances_unifiees
    from services.cloture_mensuelle_directe import construire_cloture_mensuelle_locatif_direct
    _seed_cp10(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET total_appele=?, total_encaisse_reel=?, "
                 "report_mois_precedent=?, solde_comptable=?, rapproche=0, statut_paiement='Partiel' "
                 "WHERE id_transaction='flux_cp10_direct'",
                 (total_chaine, encaisse, total_chaine - 80000, total_chaine - encaisse))
    conn.commit()
    conn.close()
    vue = construire_cloture_mensuelle_locatif_direct("2026-03", id_societe="soc_cp10")
    ligne = next(l for l in vue["lignes"] if l["id_locataire"] == "loc_cp10_direct")
    quittance = next(q for q in get_quittances_unifiees(id_societe="soc_cp10")
                     if q["id_ref"] == "flux_cp10_direct")
    assert quittance["type_document_paiement"] == code_quittance
    assert ligne["document_paiement"]["code"] == code_quittance

def test_cloture_docstring_dit_la_base_retenue():
    from services.cloture_mensuelle_directe import _construire_ligne
    assert "ventilation" in _construire_ligne.__doc__ and "quittances" in _construire_ligne.__doc__

def _semer_flux_abandon(db_path, reste=1, mois="2026-03", id_flux="flux_ab", rapproche=0,
                        loyer=70000, charges=10000, archive=0, report=0, encaisse=None):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    existe = conn.execute("SELECT 1 FROM locataires WHERE id_locataire='loc_ab'").fetchone()
    if not existe:
        conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_ab', 'SCI Abandon')")
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2) "
                     "VALUES ('bien_ab', 'soc_ab', '5 rue Abandon', 40)")
        conn.execute("INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, "
                     "statut_locataire, date_entree_bail, date_expiration_bail, loyer_hc_bail, "
                     "loyer_hc_indexe, charges_bail, charges_actuelles, solde_ouverture, archive) "
                     "VALUES ('loc_ab', 'bien_ab', 'Zorglub Abandon', 'Actif', '2025-01-01', "
                     "'2027-12-31', 70000, 70000, 10000, 10000, 0, 0)")
    total = loyer + charges + report
    paye = total - reste if encaisse is None else encaisse
    statut = "Partiel" if total - paye > 0 else "Soldé"
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                 "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
                 "date_encaissement, solde_comptable, statut_paiement, type_document, "
                 "numero_quittance, archive, rapproche, report_mois_precedent) "
                 "VALUES (?, ?, 'loc_ab', ?, ?, ?, ?, '2026-03-05', ?, ?, 'Quittance', ?, ?, ?, ?)",
                 (id_flux, mois, loyer, charges, max(0, total), paye, total - paye, statut,
                  f"Q-{id_flux}", archive, rapproche, report))
    if paye:
        conn.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, "
                     "montant_paye, mode_paiement, reference_paiement) "
                     "VALUES (?, '2026-03-05', ?, 'Virement', 'REF-AB')", (id_flux, paye))

    conn.execute("UPDATE locataires SET solde_report = (SELECT COALESCE(SUM(loyer_hc_appele + "
                 "charges_appelees - total_encaisse_reel), 0) FROM flux_financiers "
                 "WHERE id_locataire='loc_ab' AND archive=0) WHERE id_locataire='loc_ab'")
    conn.commit()
    conn.close()

def _etat(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    flux = [dict(r) for r in conn.execute("SELECT * FROM flux_financiers ORDER BY id_transaction")]
    details = [dict(r) for r in conn.execute("SELECT * FROM flux_paiements_details ORDER BY id")] \
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='flux_paiements_details'").fetchone() else []
    journal = [dict(r) for r in conn.execute("SELECT * FROM journal_audit ORDER BY id_action")]
    conn.close()
    return flux, details, journal

def _flashs(client):
    with client.session_transaction() as session:
        return [m for _, m in session.get("_flashes", [])]

@pytest.mark.parametrize("reste", (99, 100))
def test_abandon_accepte_jusqu_a_un_euro_et_ne_reduit_pas_le_loyer_appele(db_test, app_test, reste, monkeypatch):
    _semer_flux_abandon(db_test, reste)
    flux0, details0, journal0 = _etat(db_test)
    monkeypatch.setattr("db.revision_irl.aujourdhui", lambda: date(2026, 4, 15))
    reponse = app_test.post("/flux/flux_ab/abandonner_reste")
    assert reponse.status_code == 302
    flux1, details1, journal1 = _etat(db_test)
    ligne = flux1[0]
    assert ligne["loyer_hc_appele"] == 70000
    assert ligne["remise_base"] == reste and ligne["remise_taxe"] == 0 and ligne["date_remise"] == "2026-04-15"
    assert ligne["charges_appelees"] == 10000
    assert ligne["total_appele"] == 80000 - reste
    assert ligne["total_encaisse_reel"] == flux0[0]["total_encaisse_reel"]
    assert ligne["solde_comptable"] == 0 and ligne["statut_paiement"] == "Soldé"
    assert details1 == details0
    assert sum(d["montant_paye"] for d in details1) == ligne["total_encaisse_reel"]
    nouveaux = journal1[len(journal0):]

    assert [(n["type_action"], n["entite_id"]) for n in nouveaux] == [
        ("remise_loyer", "flux_ab"), ("recalage_chaine", "flux_ab")]
    audit = nouveaux[0]
    assert audit["type_action"] == "remise_loyer" and audit["entite_type"] == "flux_financiers"
    assert audit["entite_id"] == "flux_ab"
    assert f"loyer_hc_appele=70000" in audit["detail_avant"] and f"solde_comptable={reste}" in audit["detail_avant"]
    assert "remise_base=0" in audit["detail_avant"] and "remise_taxe=0" in audit["detail_avant"]
    assert (f"loyer_hc_appele=70000" in audit["detail_apres"] and f"remise_base={reste}" in audit["detail_apres"]
            and "remise_taxe=0" in audit["detail_apres"] and "date_remise=2026-04-15" in audit["detail_apres"]
            and "solde_comptable=0" in audit["detail_apres"])
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT solde_report FROM locataires WHERE id_locataire='loc_ab'").fetchone()[0] == 0
    conn.close()
    assert any("soldé par une remise accordée le" in m for m in _flashs(app_test))

@pytest.mark.parametrize("reste", (1, 100))
def test_abandon_solde_report_du_locataire_recalcule(db_test, app_test, reste):
    _semer_flux_abandon(db_test, reste)
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT solde_report FROM locataires WHERE id_locataire='loc_ab'").fetchone()[0] == reste
    conn.close()
    app_test.post("/flux/flux_ab/abandonner_reste")
    conn = sqlite3.connect(db_test)
    assert conn.execute("SELECT solde_report FROM locataires WHERE id_locataire='loc_ab'").fetchone()[0] == 0
    conn.close()

def test_abandon_la_quittance_devient_une_quittance(db_test, app_test):
    from db.loyers import get_quittances_unifiees
    _semer_flux_abandon(db_test, 1)
    avant = next(q for q in get_quittances_unifiees(id_societe="soc_ab") if q["id_ref"] == "flux_ab")
    assert avant["type_document_paiement"] == "recu_partiel"
    app_test.post("/flux/flux_ab/abandonner_reste")
    apres = next(q for q in get_quittances_unifiees(id_societe="soc_ab") if q["id_ref"] == "flux_ab")
    assert apres["type_document_paiement"] == "quittance"
    assert apres["statut_affiche"] == "Soldé"

def test_abandon_refuse_au_dela_d_un_euro_avant_tout_effet(db_test, app_test):
    _semer_flux_abandon(db_test, 101)
    avant = _etat(db_test)
    reponse = app_test.post("/flux/flux_ab/abandonner_reste")
    assert reponse.status_code == 302
    assert _etat(db_test) == avant
    message = " ".join(_flashs(app_test))
    assert "dépasse 1,00 €" in message and "Relancez" in message

@pytest.mark.parametrize("cas, fragment", (
    ("deja_solde", "Aucun reste dû"),
    ("rapproche", "Annuler le rapprochement"),
    ("archive", "archivé"),
    ("loyer_trop_petit", "Modifier"),
    ("report_suivant", "2026-04"),
))
def test_abandon_refus_nomme_le_geste_et_n_ecrit_rien(db_test, app_test, cas, fragment):
    if cas == "deja_solde":
        _semer_flux_abandon(db_test, 0)
    elif cas == "rapproche":
        _semer_flux_abandon(db_test, 1, rapproche=1)
    elif cas == "archive":
        _semer_flux_abandon(db_test, 1, archive=1)
    elif cas == "loyer_trop_petit":
        _semer_flux_abandon(db_test, 1, loyer=0, charges=80000)

    else:
        _semer_flux_abandon(db_test, 1)
        _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux="flux_ab_suivant", report=1)
    avant = _etat(db_test)
    app_test.post("/flux/flux_ab/abandonner_reste")
    assert _etat(db_test) == avant
    assert fragment in " ".join(_flashs(app_test))

def test_abandon_flux_suivant_sans_report_est_accepte(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux="flux_ab_suivant", report=0)
    app_test.post("/flux/flux_ab/abandonner_reste")
    flux, _, journal = _etat(db_test)
    assert next(f for f in flux if f["id_transaction"] == "flux_ab")["statut_paiement"] == "Soldé"

    assert [(j["type_action"], j["entite_id"]) for j in journal] == [
        ("remise_loyer", "flux_ab"), ("recalage_chaine", "flux_ab")]

def test_abandon_deuxieme_soumission_refusee_sans_deuxieme_effet(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    app_test.post("/flux/flux_ab/abandonner_reste")
    apres_premier = _etat(db_test)
    app_test.post("/flux/flux_ab/abandonner_reste")
    assert _etat(db_test) == apres_premier
    assert "Aucun reste dû" in " ".join(_flashs(app_test))

def test_abandon_get_interdit_et_flux_inconnu(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    avant = _etat(db_test)
    assert app_test.get("/flux/flux_ab/abandonner_reste").status_code == 405
    assert app_test.post("/flux/flux_inexistant/abandonner_reste").status_code == 404
    assert _etat(db_test) == avant

def test_abandon_transaction_unique_journal_en_panne_annule_tout(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    conn = sqlite3.connect(db_test)
    conn.execute("DROP TABLE journal_audit")
    conn.commit()
    conn.close()
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    avant = [dict(r) for r in conn.execute("SELECT * FROM flux_financiers")]
    conn.close()
    app_test.post("/flux/flux_ab/abandonner_reste")
    conn = sqlite3.connect(db_test)
    conn.row_factory = sqlite3.Row
    apres = [dict(r) for r in conn.execute("SELECT * FROM flux_financiers")]
    conn.close()
    assert apres == avant

def test_abandon_ne_gonfle_pas_les_recettes_encaissees(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    conn = sqlite3.connect(db_test)
    avant = conn.execute("SELECT COALESCE(SUM(total_encaisse_reel),0), "
                         "(SELECT COALESCE(SUM(montant_paye),0) FROM flux_paiements_details) "
                         "FROM flux_financiers").fetchone()
    conn.close()
    app_test.post("/flux/flux_ab/abandonner_reste")
    conn = sqlite3.connect(db_test)
    apres = conn.execute("SELECT COALESCE(SUM(total_encaisse_reel),0), "
                         "(SELECT COALESCE(SUM(montant_paye),0) FROM flux_paiements_details) "
                         "FROM flux_financiers").fetchone()
    conn.close()
    assert apres == avant

@pytest.mark.parametrize("reste, bouton", ((1, True), (100, True), (101, False), (0, False)))
def test_geste_propose_sur_la_ligne_selon_le_reste(db_test, app_test, reste, bouton):
    _semer_flux_abandon(db_test, reste)
    html = app_test.get("/flux?locataire=loc_ab").get_data(as_text=True)
    assert ("/flux/flux_ab/abandonner_reste" in html) is bouton
    if bouton:
        assert "Solder par une remise" in _texte_html(html)
        formulaire = html[html.find("/flux/flux_ab/abandonner_reste"):][:700]
        assert 'name="csrf_token"' in formulaire and 'method="post"' in html[:html.find("/flux/flux_ab/abandonner_reste")][-200:]

def test_geste_non_propose_si_le_mois_suivant_porte_le_report(db_test, app_test):
    _semer_flux_abandon(db_test, 1)
    _semer_flux_abandon(db_test, 0, mois="2026-04", id_flux="flux_ab_suivant", report=1, encaisse=80001)
    html = app_test.get("/flux?locataire=loc_ab").get_data(as_text=True)
    assert "/flux/flux_ab/abandonner_reste" not in html

def test_geste_non_propose_sur_un_flux_rapproche(db_test, app_test):
    _semer_flux_abandon(db_test, 1, rapproche=1)
    html = app_test.get("/flux?locataire=loc_ab").get_data(as_text=True)
    assert "/flux/flux_ab/abandonner_reste" not in html

def test_seuil_abandon_est_un_euro():
    from db.loyers import SEUIL_ABANDON_CREANCE_CENTIMES
    assert SEUIL_ABANDON_CREANCE_CENTIMES == 100

@pytest.mark.parametrize("encaisse, alerte", ((79999, False), (80000, False), (80001, True), (80002, True)),
                         ids=("reste1", "exact", "credit1", "credit2"))
def test_cloture_alerte_trop_percu_exacte_au_centime(db_test, encaisse, alerte):
    """Documentation retirée de la version publique."""
    from services.cloture_mensuelle_directe import construire_cloture_mensuelle_locatif_direct
    _semer_ligne_soldee_historique(db_test, encaisse)
    vue = construire_cloture_mensuelle_locatif_direct("2026-03", id_societe="soc_cp10")
    ligne = next(l for l in vue["lignes"] if l["id_locataire"] == "loc_cp10_direct")
    assert any("Trop-percu" in a for a in ligne["alertes"]) is alerte

@pytest.mark.parametrize("encaisse, surplus", ((79999, 0), (80000, 0), (80001, 1), (80002, 2)),
                         ids=("reste1", "exact", "credit1", "credit2"))
def test_surplus_de_quittance_au_centime(encaisse, surplus):
    """Documentation retirée de la version publique."""
    from db.loyers import qualifier_document_paiement
    assert qualifier_document_paiement(80000, encaisse)["surplus"] == surplus

def _flux_impaye(db_path, id_flux, mois, montant, id_locataire="loc_ag_A"):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                 "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, "
                 "solde_comptable, statut_paiement, archive) "
                 "VALUES (?, ?, ?, ?, 0, ?, 0, ?, 'Impayé', 0)",
                 (id_flux, mois, id_locataire, montant, montant, montant))
    conn.commit()
    conn.close()

def _ligne_restitution(**surcharges):
    ligne = {"montant_dg": 80000, "depot_initial": 80000, "deductions": 0, "retenue_loyers": 0,
             "retenue_degradations": 0, "retenue_nettoyage": 0, "retenue_autres": 0,
             "presence_degradations": 0}
    ligne.update(surcharges)
    return ligne

@pytest.mark.parametrize("rest, dette, attendu", (
    ({"retenue_loyers": 80000}, 80000, "aucun"),
    ({"retenue_loyers": 80001}, 80001, "aucun"),
    ({"retenue_loyers": 80000}, 79999, "a_verifier"),
    ({"retenue_loyers": 79999, "deductions": 80000}, 80000, "a_verifier"),
    ({"retenue_loyers": 79999}, 80000, "du"),
), ids=("frontieres_exactes", "au_dessus", "dette_moins1", "ventile_moins1", "retenue_moins1"))
def test_qualification_retenue_loyers_exige_retenue_et_dette_couvrant_le_depot(db_test, rest, dette, attendu):
    """Documentation retirée de la version publique."""
    from routes.locatif.dg import _qualifier_solde_dg_a_echeance
    _socle(db_test)
    _flux_impaye(db_test, "flux_dette", "2025-12", dette)
    assert _qualifier_solde_dg_a_echeance(
        "loc_ag_A", _ligne_restitution(**rest), 80000, date(2026, 2, 10)) == attendu

def test_retenue_loyers_prouvee_aucune_alerte_sur_l_ecran_interne(db_test, app_test):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    _flux_impaye(db_test, "flux_dette", "2025-12", 80000)
    _restitution(db_test, 80000, 80000, statut="En cours", retenue_loyers=80000, date_restitution="2026-02-05")
    liste = app_test.get("/dg").get_data(as_text=True)
    blocs = [m.group(0) for m in re.finditer(r"<(tr|li)\b.*?</\1>", liste, re.S)
             if "Locataire Fictif A" in m.group(0)]
    assert blocs
    for bloc in blocs:
        assert "à vérifier" not in bloc and "Pénalité" not in bloc

@pytest.mark.parametrize("mois_second_flux, attendu", (
    ("2026-01", "aucun"),
    ("2026-02", "a_verifier"),
    ("2026-03", "a_verifier"),
), ids=("avant_la_limite", "mois_de_la_limite", "apres_la_limite"))
def test_dette_bornee_au_mois_de_la_date_limite(db_test, mois_second_flux, attendu):
    """Documentation retirée de la version publique."""
    from routes.locatif.dg import _qualifier_solde_dg_a_echeance
    _socle(db_test)
    _flux_impaye(db_test, "flux_dette_1", "2025-12", 50000)
    _flux_impaye(db_test, "flux_dette_2", mois_second_flux, 50000)
    assert _qualifier_solde_dg_a_echeance(
        "loc_ag_A", _ligne_restitution(retenue_loyers=80000), 80000, date(2026, 2, 10)) == attendu

def test_depot_retenu_pour_la_garde_est_le_plus_grand_des_trois(db_test):
    """Documentation retirée de la version publique."""
    from routes.locatif.dg import _qualifier_solde_dg_a_echeance
    ligne = _ligne_restitution(deductions=50000, presence_degradations=1)

    assert _qualifier_solde_dg_a_echeance("loc_ag_A", ligne, 50000, date(2026, 2, 10)) == "du"

    assert _qualifier_solde_dg_a_echeance(
        "loc_ag_A", dict(ligne, montant_dg=0, depot_initial=0), 50000, date(2026, 2, 10)) == "aucun"

@pytest.mark.parametrize("date_reg, attendu", (
    ("2026-10-31", "01/11/2026"),
    ("2026-11-01", "01/11/2026"),
    ("2026-11-02", "02/11/2026"),
    ("2026-12-15", "15/12/2026"),
), ids=("prevue_moins1", "prevue_egale", "prevue_plus1", "prevue_lointaine"))
def test_notice_date_exigible_est_le_max_du_minimum_et_de_la_date_prevue(db_test, app_test, date_reg, attendu):
    """Documentation retirée de la version publique."""
    _socle(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO regularisations_charges (id_reg, annee, id_locataire, "
                 "charges_appelees, charges_reelles, ecart, statut, date_reg, "
                 "date_envoi_decompte) VALUES ('reg_b7', 2026, 'loc_ag_A', "
                 "18000, 20000, 2000, 'A régulariser', ?, '2026-10-01')", (date_reg,))
    conn.commit()
    conn.close()
    html = app_test.get('/regularisation/reg_b7/notice').get_data(as_text=True)
    assert f"au plus tôt le {attendu}" in " ".join(html.split())

def test_fiche_locataire_compte_la_ligne_historique_soldee_comme_impayee(db_test):
    from db.entites import get_solde_locataire
    _semer_ligne_soldee_historique(db_test, 79999)
    solde = get_solde_locataire("loc_cp10_direct")
    assert solde["nb_impayes"] == 1
    assert [f["id_transaction"] for f in solde["flux_impayes"]] == ["flux_cp10_direct"]
    assert [f["reste_loyer"] for f in solde["flux_impayes"]] == [1]

def test_fiche_locataire_ligne_soldee_exacte_n_est_pas_impayee(db_test):
    from db.entites import get_solde_locataire
    _semer_ligne_soldee_historique(db_test, 80000)
    assert get_solde_locataire("loc_cp10_direct")["nb_impayes"] == 0

@pytest.mark.parametrize("encaisse, nb_soldes, nb_impayes", ((79999, 0, 1), (80000, 1, 0)),
                         ids=("reste1", "exact"))
def test_rapport_mensuel_compteurs_sur_le_statut_affiche(db_test, encaisse, nb_soldes, nb_impayes):
    from db.operations import get_donnees_rapport_mensuel
    _semer_ligne_soldee_historique(db_test, encaisse)
    donnees = get_donnees_rapport_mensuel("2026-03", "soc_cp10")
    assert (donnees["nb_soldes"], donnees["nb_impayes_mois"]) == (nb_soldes, nb_impayes + 1)

@pytest.mark.parametrize("encaisse, statut", ((79999, "Partiel"), (80000, "Soldé")), ids=("reste1", "exact"))
def test_recherche_globale_statut_du_flux_affiche(db_test, encaisse, statut):
    from db.recherche import recherche_globale
    _semer_ligne_soldee_historique(db_test, encaisse)
    resultats = recherche_globale("flux_cp10_direct")
    items = [i for i in resultats["items"] if i.get("type") == "flux"]
    assert items and all(i["statut"] == statut for i in items)

@pytest.mark.parametrize("encaisse, a_jour", ((84999, False), (85000, True), (85001, True)),
                         ids=("reste1", "exact", "credit1"))
def test_carte_patrimoine_flux_a_jour_sur_le_statut_affiche(db_test, monkeypatch, encaisse, a_jour):
    import database
    import db.core as db_core
    from services.cartographie_patrimoine import construire_cartographie_patrimoine
    from tests.test_mission_cartographie_patrimoine_metier import _seed_patrimoine
    monkeypatch.setattr(db_core, "DB_PATH", db_test)
    monkeypatch.setattr(database, "DB_PATH", db_test)
    _seed_patrimoine(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE flux_financiers SET loyer_hc_appele=85000, total_encaisse_reel=? "
                 "WHERE id_transaction='flux_carto'", (encaisse,))
    conn.commit()
    conn.close()
    graph = construire_cartographie_patrimoine(id_societe="soc_carto")
    societe = next(s for s in graph["societes"] if s["id_societe"] == "soc_carto")
    bien = next(b for b in societe["biens"] if b["id_bien"] == "bien_carto")
    assert bien["locataire_actif"]["flux_a_jour"] is a_jour
