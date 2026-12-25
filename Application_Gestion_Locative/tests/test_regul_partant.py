"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3
from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader

from tests.test_arborescence_modifications_g import Formulaires

ANNEE = 2027
LOC, BIEN, SOC = "LOC_PAR", "BIEN_PAR", "SOC_PAR"
ID_REG = f"REG-{ANNEE}-{LOC}"
DEPART = "Départ le 10/05/2027 ; loyer et charges dus jusqu'au 01/07/2027."

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _locataire(db, *, statut="Sorti", depart="2027-05-10", conge="", conge_bailleur="", entree="2024-01-01",
               expiration="2032-12-31", type_lot="Appartement", regime="Vide", sejours=None, mois=range(1, 8),
               **autres):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, adresse_siege, regime_fiscal, archive) "
             "VALUES (?, 'SCI Fictive Partant', '2 rue Fictive', 'IR', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, archive) "
             "VALUES (?, ?, '1 rue Fictive', ?, ?, 40.0, 0)", (BIEN, SOC, type_lot, regime))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, type_charges, renouvellement_tacite, date_conge_locataire, "
             "date_conge_bailleur, loyer_hc_bail, charges_bail, charges_actuelles, depot_garantie, archive) "
             "VALUES (?, 'PARTANT FICTIF', ?, ?, ?, ?, 'Provision', 1, ?, ?, 70000, 12000, 12000, 70000, 0)",
         (LOC, BIEN, entree, expiration, statut, conge, conge_bailleur))
    if sejours is None:
        sejours = ((entree, depart),) if depart else ()
    for debut, fin in sejours:
        _sql(db, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) "
                 "VALUES (?, ?, ?, ?)", (BIEN, LOC, debut, fin))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES ('DEP-PAR', '2027-03-01', 'Entretien', 'Charge fictive', 120000, ?, ?, 1, 0)",
         (SOC, BIEN))
    for m in mois:
        montant = autres.get(f"m{m:02d}", 12000)
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) "
                 "VALUES (?, ?, ?, 70000, ?, ?, ?, 'Soldé')",
             (f"TX-{LOC}-{m:02d}", f"{ANNEE}-{m:02d}", LOC, montant, 70000 + montant, 70000 + montant))

def _calcul():
    from db.loyers import calculer_charges_reelles
    lu = calculer_charges_reelles(LOC, ANNEE)
    return lu["charges_appelees"], lu["total"], lu["ecart"]

def _page(app_test, url):
    reponse = app_test.get(url)
    assert reponse.status_code == 200, url
    return reponse.get_data(as_text=True)

def _adresse(app_test):
    return app_test.get(f"/regularisation/charges_auto?locataire={LOC}&annee={ANNEE}").get_json()

def _ligne_guide(app_test):
    """Documentation retirée de la version publique."""
    page = _page(app_test, f"/regularisation/guide?annee={ANNEE}")
    trouve = re.search(r'name="ca_%s" value="(-?\d+)"' % LOC, page)
    return int(trouve.group(1)) if trouve else None

def _saisie(app_test):
    """Documentation retirée de la version publique."""
    page = _page(app_test, f"/regularisation/ajouter?locataire={LOC}&annee={ANNEE}")
    principal = next(f for f in Formulaires(page).forms if "charges_reelles" in f["champs"])
    return round(float(dict(principal["data"])["charges_appelees"]) * 100)

def _partout(app_test, appelees, mois_et_montants):
    """Documentation retirée de la version publique."""
    reponse = _adresse(app_test)
    assert reponse["charges_appelees"] == appelees
    assert [(d["mois_facturation"], d["charges_appelees"]) for d in reponse["detail"]] == mois_et_montants
    assert _saisie(app_test) == appelees
    assert _ligne_guide(app_test) == appelees

def _dossier(db, appelees, reelles, statut="A régulariser", envoi=""):
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut, date_envoi_decompte, charges_appelees_modifiee_manuellement, archive) "
             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)",
         (ID_REG, ANNEE, LOC, appelees, reelles, reelles - appelees, statut, envoi))

def _plat(texte):
    """Documentation retirée de la version publique."""
    return re.sub(r"\s+", "", texte)

def _notice(app_test):
    page = _page(app_test, f"/regularisation/{ID_REG}/notice")
    brut = re.sub(r"<(style|script)\b.*?</\1>", " ", page, flags=re.S)
    texte = _plat(html_lib.unescape(re.sub(r"<[^>]+>", " ", brut)))
    assert _plat("Modalités de règlement") in texte
    return texte

def _decompte(app_test):
    reponse = app_test.get(f"/regularisation/{ID_REG}/decompte/pdf")
    assert reponse.status_code == 200 and reponse.mimetype == "application/pdf"
    texte = _plat(" ".join(p.extract_text() or "" for p in PdfReader(BytesIO(reponse.data)).pages))
    assert _plat("Document émis le") in texte
    return texte

def _mois(*couples):
    return [(f"{ANNEE}-{m:02d}", montant) for m, montant in couples]

ENTIERS = _mois(*[(m, 12000) for m in range(1, 5)])
JUSQU_AU_10_MAI = ENTIERS + _mois((5, 3871))

def test_p1_conge_du_locataire_provisions_et_charges_jusqu_a_la_fin_du_preavis(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    assert _calcul() == (72387, 59832, -12555)
    _partout(app_test, 72387, _mois(*[(m, 12000) for m in range(1, 7)], (7, 387)))

def test_p1_notice_et_decompte_disent_la_meme_periode(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 59832)
    notice, decompte = _notice(app_test), _decompte(app_test)
    for texte in (notice, decompte):
        assert _plat("du 01/01/2027 au 01/07/2027") in texte
        assert _plat(DEPART) in texte
        assert "723,87" in texte and "598,32" in texte and "125,55" in texte
        assert _plat("En totalité, période couverte") in texte and _plat("période d'occupation") not in texte
    assert _plat("Période couverte : du 01/01/2027 au 01/07/2027, soit 182 jours sur 365.") in notice
    assert _plat("occupation du") not in notice
    assert _plat("Période couverte du 01/01/2027 au 01/07/2027") in decompte

@pytest.mark.parametrize("annee,depart,conge,attendu", [
    (2027, "2027-05-10", "2027-04-01", DEPART),
    (2026, "2027-05-10", "2027-04-01", None),
    (2027, "2026-12-20", "2026-12-10",
     "Départ le 20/12/2026 ; loyer et charges dus jusqu'au 10/03/2027."),
    (2028, "2027-05-10", "2027-04-01", None),
], ids=["dans_l_annee", "parti_plus_tard", "preavis_sur_l_annee", "fini_avant"])
def test_la_phrase_du_depart_selon_l_annee(db_test, app_test, annee, depart, conge, attendu):
    """Documentation retirée de la version publique."""
    from db.loyers import periode_du_sorti
    _locataire(db_test, depart=depart, conge=conge)
    assert periode_du_sorti(LOC, annee)[1] == attendu

def test_p1_message_de_la_sortie(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, statut="Actif", depart="", conge="2027-04-01")
    jour_de_sortie = "2027-05-10"
    reponse = app_test.post(f"/locataires/{LOC}/sortie", follow_redirects=True, data={
        "date_sortie": jour_de_sortie, "remise_cles": jour_de_sortie, "dg_montant": "700.00", "dg_loyers": "0",
        "dg_degradations": "0", "dg_nettoyage": "0", "dg_autres": "0", "statut_dg": "En cours", "notes_edl": "RAS",
        "exception_edl_sortie": "on", "exception_edl_note": "EDL papier fictif signé."})
    assert reponse.status_code == 200
    visible = re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", reponse.get_data(as_text=True))))
    assert "Sortie enregistrée" in visible
    assert "Régularisation nécessaire : 125.55 € de trop-perçu à rembourser au locataire." in visible

def test_p4_sans_conge_le_mois_du_depart_au_prorata(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    assert _calcul() == (51871, 42744, -9127)
    _partout(app_test, 51871, JUSQU_AU_10_MAI)
    _dossier(db_test, 51871, 42744)
    notice, decompte = _notice(app_test), _decompte(app_test)
    assert _plat("Période couverte : du 01/01/2027 au 10/05/2027, soit 130 jours sur 365.") in notice
    for texte in (notice, decompte):
        assert "518,71" in texte and "91,27" in texte
        assert _plat("dus jusqu'au") not in texte

@pytest.mark.parametrize("cree,appelees", [(3871, 51871), (0, 48000), (2000, 50000)],
                         ids=["deja_au_prorata", "aucun_loyer_du", "cree_en_dessous"])
def test_p5_un_loyer_deja_cree_n_est_pas_reduit_deux_fois(db_test, app_test, cree, appelees):
    """Documentation retirée de la version publique."""
    _locataire(db_test, mois=range(1, 6), m05=cree)
    assert _calcul()[0] == appelees
    assert _adresse(app_test)["charges_appelees"] == appelees

def test_p7_local_commercial_le_conge_n_ajoute_pas_de_preavis(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, type_lot="Local commercial", regime="Commercial 3-6-9", conge="2027-04-01")
    assert _calcul() == (51871, 42744, -9127)
    _partout(app_test, 51871, JUSQU_AU_10_MAI)

def test_p6_seul_le_dernier_sejour_va_jusqu_a_la_fin_du_preavis(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree="2027-06-01", depart="2027-09-15", conge="2027-08-01",
               sejours=(("2027-01-01", "2027-03-31"), ("2027-06-01", "2027-09-15")),
               mois=(1, 2, 3, 6, 7, 8, 9, 10, 11))
    from db.loyers import calculer_prorata_temporis, periode_du_sorti
    assert periode_du_sorti(LOC, ANNEE)[0] == "du 01/01/2027 au 31/03/2027 et du 01/06/2027 au 01/11/2027"
    assert calculer_prorata_temporis(LOC, ANNEE) == 0.6685
    assert _calcul() == (96400, 80220, -16180)
    _partout(app_test, 96400, _mois(*[(m, 12000) for m in (1, 2, 3, 6, 7, 8, 9, 10)], (11, 400)))

def test_p8_locataire_en_place_rien_ne_change(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, statut="Actif", depart="", mois=range(1, 13))
    assert _calcul() == (144000, 120000, -24000)
    _partout(app_test, 144000, _mois(*[(m, 12000) for m in range(1, 13)]))

def test_depart_non_note_comportement_d_avant(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, depart="", expiration="", conge="2027-04-01")
    assert _adresse(app_test)["charges_appelees"] == 84000
    _dossier(db_test, 84000, 120000)
    for texte in (_notice(app_test), _decompte(app_test)):
        assert _plat("dus jusqu'au") not in texte and _plat("Départ le") not in texte

def test_dossier_deja_enregistre_garde_ses_montants(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 84000, 42744, statut="Régularisé")
    _page(app_test, f"/regularisation/ajouter?locataire={LOC}&annee={ANNEE}")
    _page(app_test, f"/regularisation/{ID_REG}/notice")
    assert _sql(db_test, "SELECT charges_appelees, charges_reelles, ecart FROM regularisations_charges") == [
        (84000, 42744, -41256)]

def test_p1_dossier_enregistre_avant_la_regle_s_imprime_comme_avant(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 84000, 42744, envoi="2027-08-01")
    notice, decompte = _notice(app_test), _decompte(app_test)
    assert _plat("Période couverte : du 01/01/2027 au 10/05/2027, soit 130 jours sur 365.") in notice
    assert _plat("Les charges du logement sont comptées pour cette période : 35,62 %.") in notice
    assert _plat("ne donne pas son total") not in notice
    assert "Entretien" in notice and "840,00" in notice and _plat("montant global") not in notice
    assert _plat("Période couverte du 01/01/2027 au 10/05/2027") in decompte
    for texte in (notice, decompte):
        assert "427,44" in texte
        assert "01/07/2027" not in texte and _plat("Départ le") not in texte

def test_p1_dossier_neuf_deja_envoye_garde_la_regle_nouvelle(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 59832, envoi="2027-08-01")
    notice, decompte = _notice(app_test), _decompte(app_test)
    assert _plat("pour cette période : 49,86 %.") in notice and "598,32" in notice
    for texte in (notice, decompte):
        assert _plat(DEPART) in texte and _plat("du 01/01/2027 au 01/07/2027") in texte

def test_p1_montant_saisi_a_la_main_suit_la_regle_nouvelle(db_test, app_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge="2027-04-01")
    _dossier(db_test, 72387, 50000, envoi="2027-08-01")
    notice, decompte = _notice(app_test), _decompte(app_test)
    assert _plat("Détail par poste non disponible") in notice
    for texte in (notice, decompte):
        assert "500,00" in texte and _plat(DEPART) in texte
