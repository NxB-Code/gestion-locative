"""Documentation retirée de la version publique."""
import html
import io
import re
import sqlite3
from pathlib import Path

import pytest

import services.preparation_fiscale_assistee as pfa
from services.preparation_fiscale_assistee import (
    LIBELLES_QUALITE_FISCALE,
    _construire_controle_qualite_fiscale,
    _qualite_preuve_depense,
)

ANNEE = 2026
SOC = "S_T2A"
EX_OUVERT = {"id_exercice": "EX-T2A", "statut": "ouvert"}
MOTS_INTERDITS = ("P5", "P6", "socle", "Socle", "cockpit", "readiness", "EUR", "SP08", "DEP-T2A-SECRET")
VIDE_DEPENSES = {"total": 0, "erreur": "", "top_prioritaires": [], "impact_total_centimes": 0, "liste_partielle": False}
VIDE_DOCUMENTS = {"manquants": 0, "incertains": 0, "evaluables": 0, "biens_controles": 0, "biens_ignores_mode_suivi": 0,
                  "erreur": "", "lignes": [], "liste_partielle": False}

def _dossier(statut="prete"):
    return {"societe": {"id_societe": SOC}, "annee": ANNEE, "statut": statut}

def _controle(monkeypatch, preuves=None, dossier=None, erreur="", depenses=None, documents=None):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(pfa, "_depenses_sans_bien", lambda *a, **k: dict(depenses or VIDE_DEPENSES))
    monkeypatch.setattr(pfa, "_documents_obligatoires_manquants", lambda *a, **k: dict(documents or VIDE_DOCUMENTS))
    base = {"exercice": EX_OUVERT, "comptes_total": 1}
    base.update(preuves or {})
    return _construire_controle_qualite_fiscale(dossier or _dossier(), None, base, erreur)

def _point(controle, code):
    points = [p for p in controle["points"] if p["code"] == code]
    assert len(points) == 1, (code, [p["code"] for p in controle["points"]])
    return points[0]

def _depense_prioritaire(**champs):
    ligne = {"id_depense": "DEP-T2A-SECRET", "date_depense": "2026-03-07", "libelle": "Remplacement chaudière",
             "fournisseur": "Chauffage Durand", "montant_centimes": -123456,
             "qualite_preuve": {"code": "forte", "label": "un bien est proposé, presque sûr"}}
    ligne.update(champs)
    return ligne

def test_a_donnees_de_la_societe_bloquant_et_a_verifier(monkeypatch, db_test):
    c = _controle(monkeypatch, dossier=_dossier("non_prete") | {"manques": ["x"]})
    p = _point(c, "socle_fiscal_p5")
    assert p["titre"] == "Données de la société incomplètes"
    assert p["detail"] == ("Des données indispensables de la société manquent : "
                           "la consultation reste possible, sans avis automatique.")
    c = _controle(monkeypatch, dossier=_dossier("a_completer") | {"alertes": ["x"]})
    p = _point(c, "socle_fiscal_p5")
    assert p["titre"] == "Données de la société à vérifier"
    assert p["detail"] == "Des manques ou des alertes restent à voir avant toute déclaration."

def test_b_controle_des_pieces_indisponible(monkeypatch, db_test):
    p = _point(_controle(monkeypatch, erreur="boum"), "cockpit_indisponible")
    assert p["titre"] == "Contrôle des pièces indisponible"
    assert p["detail"] == ("Les contrôles de pièces n'ont pas pu être chargés : rechargez la page ; "
                           "si le message revient, vérifiez à la main avant de déclarer.")

def test_c_exercice_manquant_et_a_verifier(monkeypatch, db_test):
    c = _controle(monkeypatch, preuves={"exercice": {}})
    assert _point(c, "exercice_manquant")["titre"] == "Exercice comptable manquant"
    chemin = pfa.chemin_comptes_exercices()
    c = _controle(monkeypatch, preuves={"exercice": {"id_exercice": "EX", "statut": "a_verifier"}})
    p = _point(c, "exercice_a_arbitrer")
    assert p["titre"] == "Exercice à vérifier"
    assert p["detail"] == (f"L'exercice est encore « à vérifier » : passez-le à « ouvert » "
                           f"avec « Mettre à jour » depuis {chemin}.")
    assert chemin == "Finances › Comptabilité › Clôture, lien « Comptes et exercices »"

def test_d_compte_bancaire_manquant(monkeypatch, db_test):
    p = _point(_controle(monkeypatch, preuves={"comptes_total": 0}), "compte_bancaire_manquant")
    assert p["titre"] == "Compte bancaire manquant"
    assert p["detail"] == "Aucun compte bancaire actif n'est rattaché à la société."

@pytest.mark.parametrize("incoherences, fin", [(1, "1 incohérence"), (2, "2 incohérences")])
def test_e_mouvements_bancaires_a_rattacher(monkeypatch, db_test, incoherences, fin):
    mouvements = {"a_verifier": 5, "sans_compte": 3, "sans_exercice": 1, "incoherences": incoherences}
    p = _point(_controle(monkeypatch, preuves={"mouvements_bancaires": mouvements}), "mouvements_bancaires_a_rattacher")
    assert p["titre"] == "Mouvements bancaires à rattacher"
    assert p["detail"] == f"3 sans compte, 1 sans exercice, {fin}."

@pytest.mark.parametrize("cle, code, titre, n, detail", [
    ("releve_bancaire", "releve_bancaire_non_rapproche", "Relevé bancaire non rapproché", 1,
     "1 ligne bancaire reste non rapprochée."),
    ("releve_bancaire", "releve_bancaire_non_rapproche", "Relevé bancaire non rapproché", 4,
     "4 lignes bancaires restent non rapprochées."),
    ("flux_locatifs", "flux_non_rapproches", "Loyers encaissés non rapprochés", 1,
     "1 loyer encaissé à rapprocher de la banque."),
    ("flux_locatifs", "flux_non_rapproches", "Loyers encaissés non rapprochés", 6,
     "6 loyers encaissés à rapprocher de la banque."),
])
def test_f_banque_et_loyers_singulier_et_pluriel(monkeypatch, db_test, cle, code, titre, n, detail):
    p = _point(_controle(monkeypatch, preuves={cle: {"non_rapproches": n}}), code)
    assert (p["titre"], p["detail"]) == (titre, detail)

@pytest.mark.parametrize("cle, champ, code, titre, n, detail", [
    ("justificatifs", "sans_mouvement", "justificatifs_sans_mouvement", "Justificatifs sans mouvement", 1,
     "1 justificatif avec montant n'est rapproché d'aucun mouvement bancaire."),
    ("justificatifs", "sans_mouvement", "justificatifs_sans_mouvement", "Justificatifs sans mouvement", 3,
     "3 justificatifs avec montant ne sont rapprochés d'aucun mouvement bancaire."),
    ("regularisations", "a_rapprocher", "regularisations_a_rapprocher", "Régularisations à rapprocher", 1,
     "1 régularisation reste à contrôler."),
    ("regularisations", "a_rapprocher", "regularisations_a_rapprocher", "Régularisations à rapprocher", 2,
     "2 régularisations restent à contrôler."),
])
def test_g_justificatifs_et_regularisations_singulier_et_pluriel(monkeypatch, db_test, cle, champ, code, titre, n, detail):
    p = _point(_controle(monkeypatch, preuves={cle: {champ: n}}), code)
    assert (p["titre"], p["detail"]) == (titre, detail)

@pytest.mark.parametrize("champ, code, titre, n, detail", [
    ("manquants", "documents_manquants", "Documents manquants", 1,
     "1 pièce obligatoire n'est pas prouvée par les documents rattachés."),
    ("manquants", "documents_manquants", "Documents manquants", 2,
     "2 pièces obligatoires ne sont pas prouvées par les documents rattachés."),
    ("incertains", "documents_a_verifier", "Documents à vérifier", 1,
     "1 pièce existe mais reste incertaine."),
    ("incertains", "documents_a_verifier", "Documents à vérifier", 5,
     "5 pièces existent mais restent incertaines."),
])
def test_h_documents_singulier_et_pluriel(monkeypatch, db_test, champ, code, titre, n, detail):
    c = _controle(monkeypatch, documents=VIDE_DOCUMENTS | {champ: n})
    p = _point(c, code)
    assert (p["titre"], p["detail"]) == (titre, detail)

def test_i_documents_indisponibles_reprend_l_erreur_accentuee(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(pfa, "construire_checklist_bien", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    dossier = {"societe": {"id_societe": SOC}, "annee": ANNEE, "biens": [{"id_bien": "B1"}]}
    monkeypatch.setattr(pfa, "_index_modes_suivi_biens", lambda d: {})
    assert pfa._documents_obligatoires_manquants(dossier)["erreur"] == "Contrôle des documents obligatoires indisponible."
    c = _controle(monkeypatch, documents=VIDE_DOCUMENTS | {"erreur": "Contrôle des documents obligatoires indisponible."})
    p = _point(c, "documents_obligatoires_indisponibles")
    assert p["titre"] == "Documents manquants non contrôlés"
    assert p["detail"] == "Contrôle des documents obligatoires indisponible."

def test_j_depenses_sans_bien_indisponible_reprend_l_erreur_accentuee(db_test, monkeypatch):
    def echec(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(pfa, "fetchall", echec)
    assert pfa._depenses_sans_bien(SOC, ANNEE)["erreur"] == "Contrôle des dépenses sans bien indisponible."
    c = _controle(monkeypatch, depenses=VIDE_DEPENSES | {"erreur": "Contrôle des dépenses sans bien indisponible."})
    p = _point(c, "depenses_sans_bien_indisponible")
    assert p["titre"] == "Dépenses sans bien non contrôlées"
    assert p["detail"] == "Contrôle des dépenses sans bien indisponible."

def test_k_mode_suivi_reduit(monkeypatch, db_test):
    monkeypatch.setattr(pfa, "_controle_visible", lambda *a, **k: False)
    dossier = {"societe": {"id_societe": SOC, "mode_suivi_defaut": "suivi_patrimonial_veille"}, "annee": ANNEE, "statut": "prete"}
    c = _controle(monkeypatch, dossier=dossier)
    p = _point(c, "mode_suivi_reduit")
    assert p["titre"] == "Contrôle limité par le mode de suivi"
    assert p["detail"] == ("Avec ce mode de suivi, les contrôles détaillés ne sont pas faits : "
                           "aucune conclusion fiscale automatique.")

def test_l_aucune_reserve_prioritaire_et_statut_pret_rendu(monkeypatch, db_test, app_test):
    c = _controle(monkeypatch)
    assert c["statut"] == "pret"
    p = _point(c, "reserve_prioritaire_absente")
    assert p["titre"] == "Aucune réserve prioritaire"
    assert p["detail"] == "Ces contrôles ne remplacent pas votre vérification avant déclaration."
    assert p["action_label"] == "Voir la préparation fiscale"
    assert c["statut_libelle"] == LIBELLES_QUALITE_FISCALE["pret"]
    assert LIBELLES_QUALITE_FISCALE["pret"]["label"] == "prêt"
    assert LIBELLES_QUALITE_FISCALE["a_verifier"]["label"] == "à vérifier"
    assert LIBELLES_QUALITE_FISCALE["bloquant"]["label"] == "bloquant"
    assert set(LIBELLES_QUALITE_FISCALE) == {"pret", "a_verifier", "bloquant"}

def _detail_depenses(monkeypatch, top):
    depenses = VIDE_DEPENSES | {"total": 2, "impact_total_centimes": 123456, "top_prioritaires": top}
    return _point(_controle(monkeypatch, depenses=depenses), "depenses_sans_bien")

def test_m_depenses_sans_bien_detail_en_entier_sans_identifiant(monkeypatch, db_test):
    p = _detail_depenses(monkeypatch, [_depense_prioritaire()])
    assert p["titre"] == "Dépenses sans bien"
    assert p["detail"] == ("Ces dépenses ne sont affectées à aucun bien. "
                           "À traiter d'abord : 07/03/2026 Remplacement chaudière (1\xa0234,56\xa0€) : "
                           "un bien est proposé, presque sûr.")
    assert "DEP-T2A-SECRET" not in p["detail"] and "EUR" not in p["detail"]

def test_n_depenses_sans_bien_sans_libelle_prend_le_fournisseur_et_sans_priorite(monkeypatch, db_test):
    p = _detail_depenses(monkeypatch, [_depense_prioritaire(libelle="  ", montant_centimes=1250)])
    assert p["detail"] == ("Ces dépenses ne sont affectées à aucun bien. "
                           "À traiter d'abord : 07/03/2026 Chauffage Durand (12,50\xa0€) : "
                           "un bien est proposé, presque sûr.")
    p = _detail_depenses(monkeypatch, [])
    assert p["detail"] == "Ces dépenses ne sont affectées à aucun bien."

@pytest.mark.parametrize("statut, score, code, label", [
    ("pret", 90, "forte", "un bien est proposé, presque sûr"),
    ("pret", 50, "moyenne", "un bien est proposé, à confirmer"),
    ("a_verifier", 75, "moyenne", "un bien est proposé, à confirmer"),
    ("a_verifier", 10, "faible", "aucun bien sûr à proposer"),
])
def test_o_qualite_de_la_depense_par_valeur(statut, score, code, label):
    q = _qualite_preuve_depense({"statut": statut, "score": score})
    assert (q["code"], q["label"]) == (code, label)
    assert q["ordre"] == pfa.ORDRE_QUALITE_PREUVE[code]

def test_p_qualite_absente_repli_dans_le_detail(monkeypatch, db_test):
    assert _qualite_preuve_depense(None)["label"] == "aucun bien sûr à proposer"
    top = _depense_prioritaire()
    del top["qualite_preuve"]
    p = _detail_depenses(monkeypatch, [top])
    assert p["detail"].endswith("(1\xa0234,56\xa0€) : aucun bien sûr à proposer.")

def test_q_aucun_mot_interne_ni_identifiant(monkeypatch, db_test):
    preuves = {
        "exercice": {}, "comptes_total": 0,
        "mouvements_bancaires": {"a_verifier": 5, "sans_compte": 3, "sans_exercice": 1, "incoherences": 1},
        "releve_bancaire": {"non_rapproches": 2}, "flux_locatifs": {"non_rapproches": 1},
        "justificatifs": {"sans_mouvement": 2}, "regularisations": {"a_rapprocher": 1},
    }
    depenses = VIDE_DEPENSES | {"total": 2, "top_prioritaires": [_depense_prioritaire()]}
    controles = [
        _controle(monkeypatch, preuves=preuves, dossier=_dossier("non_prete") | {"manques": ["x"]}, erreur="boum",
                  depenses=depenses, documents=VIDE_DOCUMENTS | {"manquants": 2}),
        _controle(monkeypatch, preuves={"exercice": {"id_exercice": "E", "statut": "a_verifier"}},
                  dossier=_dossier("a_completer"), depenses=VIDE_DEPENSES | {"erreur": "Contrôle des dépenses sans bien indisponible."},
                  documents=VIDE_DOCUMENTS | {"incertains": 1}),
        _controle(monkeypatch, documents=VIDE_DOCUMENTS | {"erreur": "Contrôle des documents obligatoires indisponible."}),
        _controle(monkeypatch),
    ]
    textes = [(p["code"], p["titre"], p["detail"]) for c in controles for p in c["points"]]
    assert len({code for code, _, _ in textes}) >= 14
    for code, titre, detail in textes:
        for mot in MOTS_INTERDITS:
            assert mot not in titre and mot not in detail, (code, mot)
        for texte in (titre, detail):
            assert "(s)" not in texte and not re.search(r"\b(a verifier|preuve|ecran)\b", texte), (code, texte)

def _bandeau(app_test, controle):
    with app_test.application.test_request_context("/fiscal"):
        from flask import render_template
        rendu = render_template("_bandeau_fiscal_qualite.html", statut_qualite=controle, nom_vue="synthèse",
                                annee=ANNEE, soc={"nom_societe": "SCI Test"}, id_societe=SOC)
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", rendu))).strip()

def test_r_bandeau_rendu_deux_causes_principales_differentes(monkeypatch, db_test, app_test):
    bloquant = _controle(monkeypatch, preuves={"comptes_total": 0})
    texte = _bandeau(app_test, bloquant)
    assert ("Dossier SCI Test 2026 : bloquant — 1 point à corriger avant déclaration "
            "Cause principale : Compte bancaire manquant — Aucun compte bancaire actif n'est rattaché à la société.") in texte

    a_verifier = _controle(monkeypatch, preuves={"justificatifs": {"sans_mouvement": 2}})
    texte = _bandeau(app_test, a_verifier)
    assert ("Dossier SCI Test 2026 : à vérifier — 1 point à corriger avant déclaration "
            "Cause principale : Justificatifs sans mouvement — 2 justificatifs avec montant ne sont rapprochés "
            "d'aucun mouvement bancaire.") in texte

    prets = _bandeau(app_test, _controle(monkeypatch))
    assert "Dossier SCI Test 2026 : prêt — aucune réserve détectée" in prets
    assert "a verifier" not in texte and "pret " not in prets

def test_s_bandeau_depenses_sans_bien_en_entier(monkeypatch, db_test, app_test):
    depenses = VIDE_DEPENSES | {"total": 1, "top_prioritaires": [_depense_prioritaire()]}
    texte = _bandeau(app_test, _controle(monkeypatch, depenses=depenses))
    assert ("Cause principale : Dépenses sans bien — Ces dépenses ne sont affectées à aucun bien. "
            "À traiter d'abord : 07/03/2026 Remplacement chaudière (1\xa0234,56\xa0€) : un bien est proposé, presque sûr.") in texte
    assert "DEP-T2A-SECRET" not in texte

def test_t_excel_ligne_de_reserve_avec_le_libelle_du_statut(app_test, db_test):
    openpyxl = pytest.importorskip("openpyxl")
    from tests.test_lot_rg01_export_fiscal_ir import _seed_ir_divergent

    _seed_ir_divergent(db_test, id_societe="T2A-XLS", suffixe="t2axls")
    controle = pfa.get_preparation_fiscale_assistee("T2A-XLS", ANNEE)["preuves_p6"]["controle_qualite_fiscale"]
    assert controle["statut"] != "pret"
    libelle = LIBELLES_QUALITE_FISCALE[controle["statut"]]["label"]
    assert libelle in ("à vérifier", "bloquant")

    reponse = app_test.get(f"/fiscal/export/T2A-XLS?annee={ANNEE}")
    assert reponse.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(reponse.data)).active
    lignes = [str(ws.cell(row=r, column=1).value) for r in range(3, ws.max_row + 1)]
    reserve = f"⚠ Réserve sur le dossier ({libelle}) : voir les points ci-dessous avant toute déclaration."
    assert reserve in lignes

    for cause in controle["causes_principales"][:3]:
        debut = f"⚠ {cause['titre']} - {cause['detail']}"
        assert any(ligne.startswith(debut) for ligne in lignes), debut
    assert not any("Reserve qualite" in ligne for ligne in lignes)

def _texte_visible(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()

def test_u_cockpit_rendu_sans_mot_socle_et_nouveaux_libelles(app_test, db_test):
    from tests.test_mission_p6_02b_cockpit_pre_comptabilite import (
        _insert_bien_locataire, _insert_flux, _insert_societe)
    from tests.test_mission_p6_03a_alimentation_pre_comptabilite import _insert_releve
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_T2A", "Societe T2A")
        _insert_bien_locataire(conn, "SOC_T2A", "BIEN_T2A", "LOC_T2A")
        _insert_flux(conn, "FLX_T2A", "LOC_T2A", "2026-02", 80000)
        _insert_releve(conn, "RB_T2A", "SOC_T2A", "2026-03-05", 50000)
        conn.commit()
    finally:
        conn.close()
    page = app_test.get("/comptabilite/cockpit/SOC_T2A?annee=2026").get_data(as_text=True)
    visible = _texte_visible(page)
    assert "Comptes et exercices" in visible
    assert "cette société n'a pas encore de compte bancaire actif ni d'exercice couvrant 2026." in visible
    assert "Ouvrir Comptes et exercices" in visible

    assert "RB_T2A" in visible
    assert ("Rattachement indisponible tant que la société n'a pas de compte bancaire actif ni d'exercice couvrant 2026."
            in visible)
    gabarit = (Path(__file__).resolve().parent.parent / "templates" / "comptabilite_cockpit.html").read_text(encoding="utf-8")
    assert "dans le socle" not in gabarit and "Ouvrir le socle" not in gabarit and "socle bancaire" not in gabarit
    assert "Ouvrir le socle" not in visible and "Socle bancaire et exercices" not in visible

    assert "socle" not in visible.lower(), re.findall(r".{40}socle.{40}", visible, flags=re.I)

ATTENTE = "Le rattachement bancaire est en attente : cette société n'a pas encore "
SOUS_LIGNE = "Rattachement indisponible tant que la société n'a pas "

@pytest.mark.parametrize("compte, exercice, annee, attendu_bandeau, attendu_sous_ligne", [
    (False, None, 2026, "de compte bancaire actif ni d'exercice couvrant 2026.",
     "de compte bancaire actif ni d'exercice couvrant 2026."),
    (False, 2026, 2026, "de compte bancaire actif.", "de compte bancaire actif."),
    (True, None, 2026, "d'exercice couvrant 2026.", "d'exercice couvrant 2026."),

    (False, 2025, 2026, "de compte bancaire actif ni d'exercice couvrant 2026.",
     "de compte bancaire actif ni d'exercice couvrant 2026."),

    (False, None, 2027, "de compte bancaire actif ni d'exercice couvrant 2027.",
     "de compte bancaire actif ni d'exercice couvrant 2027."),
    (True, 2026, 2027, "d'exercice couvrant 2027.", "d'exercice couvrant 2027."),

    (True, 2026, 2026, None, None),
], ids=["ni_compte_ni_exercice", "compte_seul_manque", "exercice_seul_manque", "exercice_2025_seul",
        "ni_compte_ni_exercice_2027", "exercice_seul_manque_2027", "temoin_compte_et_exercice"])
def test_u2_cockpit_dit_seulement_ce_qui_manque(app_test, db_test, compte, exercice, annee, attendu_bandeau,
                                                attendu_sous_ligne):
    """Documentation retirée de la version publique."""
    from tests.test_mission_p6_02b_cockpit_pre_comptabilite import (
        _insert_bien_locataire, _insert_flux, _insert_societe)
    from tests.test_mission_p6_03a_alimentation_pre_comptabilite import _insert_releve
    conn = sqlite3.connect(db_test)
    try:
        _insert_societe(conn, "SOC_T2A", "Societe T2A")
        _insert_bien_locataire(conn, "SOC_T2A", "BIEN_T2A", "LOC_T2A")
        _insert_flux(conn, "FLX_T2A", "LOC_T2A", f"{annee}-02", 80000)
        _insert_releve(conn, "RB_T2A", "SOC_T2A", f"{annee}-03-05", 50000)
        if compte:
            conn.execute("INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, actif, archive) "
                         "VALUES ('CPT_T2A', 'SOC_T2A', 'Compte courant', 1, 0)")
        if exercice:
            conn.execute("INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, statut, archive) "
                         "VALUES ('EX_T2A', 'SOC_T2A', ?, ?, 'ouvert', 0)", (f"{exercice}-01-01", f"{exercice}-12-31"))
        conn.commit()
    finally:
        conn.close()
    visible = _texte_visible(app_test.get(f"/comptabilite/cockpit/SOC_T2A?annee={annee}").get_data(as_text=True))
    assert "RB_T2A" in visible
    phrases = re.findall(re.escape(ATTENTE) + r"[^.]*\.", visible)
    assert phrases == ([ATTENTE + attendu_bandeau] if attendu_bandeau else []), phrases
    sous_ligne = re.findall(re.escape(SOUS_LIGNE) + r"[^.]*\.", visible)
    assert sous_ligne == ([SOUS_LIGNE + attendu_sous_ligne] if attendu_sous_ligne else []), sous_ligne
