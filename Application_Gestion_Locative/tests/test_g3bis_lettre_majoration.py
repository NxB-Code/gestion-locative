"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta

import pytest
from dateutil.relativedelta import relativedelta

from tests.test_g3_majoration_dg import (
    _annuler_le_mois, _cles_relatives_s6, _inserer_rest, _semer, _semer_s6_ecrans, _texte_html, _texte_pdf,
)

def _norm(texte):
    return re.sub(r"\s+", " ", texte.replace("\xa0", " "))

def _lettres(app_test, id_loc, monkeypatch=None):
    """Documentation retirée de la version publique."""
    import pdf_service
    vus = []
    vrai = pdf_service.generer_qr_authenticite

    def _espion(donnees, cle, base):
        vus.append(dict(donnees))
        return vrai(donnees, cle, base)

    pdf_service.generer_qr_authenticite = _espion
    try:
        apercu = app_test.get(f"/dg/{id_loc}/lettre")
        pdf = app_test.get(f"/dg/{id_loc}/lettre/pdf")
    finally:
        pdf_service.generer_qr_authenticite = vrai
    assert (apercu.status_code, pdf.status_code) == (200, 200)
    assert vus, "le PDF doit encoder un QR"
    return (_norm(_texte_html(apercu.get_data(as_text=True))),
            _norm(_texte_pdf(pdf.data)), vus[-1])

def _semer_l1(db_test):
    """Documentation retirée de la version publique."""
    id_loc = _semer(db_test)
    _inserer_rest(db_test, id_loc, "2026-07-15", restitution="2026-09-20",
                  statut="Restitué", loyers=30000)
    return id_loc

def test_l1_la_lettre_porte_et_ajoute_la_majoration(db_test, app_test):
    id_loc = _semer_l1(db_test)
    apercu, pdf, qr = _lettres(app_test, id_loc)
    for texte in (apercu, pdf):
        assert "Montant net à vous restituer 400,00 €" in texte
        assert "+ 140,00 €" in texte
        assert "Majoration légale de retard (article 22 de la loi n° 89-462" in texte
        assert "Montant total à vous restituer 540,00 €" in texte
        assert "un mois à compter de la remise des clés (15/07/2026)" in texte
        assert "loyer mensuel en principal (700,00 €)" in texte
        assert "soit 2 périodes : 140,00 €" in texte
        for banni in ("pourrait", "alinéa", "arrêtée au", "840,00", "80,00 €"):
            assert banni not in texte

    assert qr["montant_restitue"] == 540.0

def test_l1_le_total_est_la_somme_net_plus_majoration(db_test, app_test):
    """Documentation retirée de la version publique."""
    id_loc = _semer_l1(db_test)
    apercu, pdf, _ = _lettres(app_test, id_loc)
    for texte in (apercu, pdf):
        assert re.search(r"Montant total à vous restituer 540,00 €", texte)
        assert not re.search(r"Montant total à vous restituer 400,00", texte)

def test_l2_dossier_en_cours_majoration_arretee_a_aujourdhui(db_test, app_test):
    from db.depot_garantie import calculer_majoration_dg
    id_loc = _semer_s6_ecrans(db_test)
    _annuler_le_mois(db_test, id_loc, _cles_relatives_s6())
    apercu, pdf, qr = _lettres(app_test, id_loc)
    attendu = calculer_majoration_dg(
        id_loc, {"montant_dg": 70000, "depot_initial": 70000, "deductions": 0,
                 "retenue_loyers": 0, "retenue_degradations": 0, "retenue_nettoyage": 0,
                 "retenue_autres": 0, "presence_degradations": 0, "statut": "En cours",
                 "date_remise_cles": _cles_relatives_s6().isoformat(), "date_restitution": "",
                 "montant_restitue": 70000},
        70000, date.today())
    assert attendu["majoration"] == 14200
    aujourdhui = date.today().strftime("%d/%m/%Y")
    for texte in (apercu, pdf):
        assert f"Majoration arrêtée au {aujourdhui} ; elle court jusqu'à la restitution effective." in texte
        assert "+ 142,00 €" in texte and "soit 2 périodes : 142,00 €" in texte
        assert "Montant total à vous restituer 842,00 €" in texte
    assert qr["montant_restitue"] == 842.0

def test_l3_edl_non_conforme_deux_mois(db_test, app_test):
    id_loc = _semer(db_test)
    cles = date.today() - relativedelta(months=3) - timedelta(days=10)
    _inserer_rest(db_test, id_loc, cles.isoformat(), statut="En cours", degradations=1)
    _annuler_le_mois(db_test, id_loc, cles)
    apercu, pdf, _ = _lettres(app_test, id_loc)
    for texte in (apercu, pdf):
        assert "délai légal de deux mois à compter de la remise des clés" in texte
        assert "délai légal de un mois" not in texte
        assert "soit 2 périodes : 140,00 €" in texte

def test_l4_dans_le_delai_aucune_majoration_lettre_inchangee(db_test, app_test):
    id_loc = _semer(db_test)
    _inserer_rest(db_test, id_loc, "2026-07-15", restitution="2026-08-10",
                  statut="Restitué", loyers=30000)
    apercu, pdf, qr = _lettres(app_test, id_loc)
    for texte in (apercu, pdf):
        assert "Montant net à vous restituer 400,00 €" in texte
        for absent in ("Majoration légale", "Montant total à vous restituer", "majoré",
                       "période", "arrêtée au", "pourrait"):
            assert absent not in texte
    assert qr["montant_restitue"] == 400.0

def test_l4_depot_entierement_retenu_aucune_majoration(db_test, app_test):
    """Documentation retirée de la version publique."""
    id_loc = _semer(db_test)
    _inserer_rest(db_test, id_loc, "2026-07-15", restitution="2026-09-20",
                  statut="Restitué", loyers=70000)
    apercu, pdf, qr = _lettres(app_test, id_loc)
    for texte in (apercu, pdf):
        assert "Majoration légale" not in texte and "majoré" not in texte
    assert qr["montant_restitue"] == 0.0

def test_gabarit_sans_ancienne_redaction():
    from pathlib import Path
    contenu = (Path(__file__).resolve().parent.parent / "templates"
               / "dg_lettre_restitution.html").read_text(encoding="utf-8")
    assert "pourrait" not in contenu and "alinéa" not in contenu
