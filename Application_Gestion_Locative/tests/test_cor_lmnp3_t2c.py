"""Documentation retirée de la version publique."""
import html
import json
import re
import sqlite3
from pathlib import Path

import pytest

from services import cockpit_pre_comptabilite as cockpit_service
from services.cockpit_pre_comptabilite import _accord_nombre, _construire_actions, construire_cockpit_entite
from services.regles_pre_comptabilite import creer_regle_depuis_releve_rattache
from tests.test_mission_p6_02b_cockpit_pre_comptabilite import _insert_bien_locataire, _insert_flux
from tests.test_mission_p6_05_regles_pre_comptabilite import _connect, _insert_releve, _seed_socle

MONTANT = "1\xa0234,56\xa0€"
GABARIT = Path(__file__).resolve().parent.parent / "templates" / "comptabilite_cockpit.html"
SERVICE = Path(__file__).resolve().parent.parent / "services" / "cockpit_pre_comptabilite.py"

ANCIENS = [
    r"\bA verifier\b", r"\ba verifier\b", r"\bA arbitrer\b", r"\bPret\b", r"Hors perimetre", r"\bparametre\b",
    r"\bregles?\b", r"\bRegularisations?\b", r"\bregularisations?\b", r"\bReleves\b", r"\bDepenses\b",
    r"Synthese", r"\bPeriode\b", r"\bLibelle\b", r"\bRegime\b", r"\bAnnee\b", r"\bDetail\b", r"\bEntite\b",
    r"\bentites?\b", r"\bEncaisse\b", r"\bencaisses\b", r"\brapproches\b", r"\brapprochees\b", r"\brattache\(s\)",
    r"incoherence", r"Memoriser", r"Mot-cle", r"\barchivee\b", r"\becritures?\b", r"Avance /", r"\bdetecte\b",
    r"Consequence", r"\bmetier\b", r"Statut cockpit", r"\bFlux locatifs\b", r"\bFlux encaisses\b",
]

def _texte_visible(page):

    page = re.sub(r"<(script|style|template)\b.*?</\1>", " ", page, flags=re.S)
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()

def _sans_ancien(texte):
    trouves = [m for m in ANCIENS if re.search(m, texte)]
    assert not trouves, trouves

def _actions(comptes=(), exercices=(), exercice=None, flux=0, regul=0, a_verifier=0, sans_compte=0, sans_exercice=0, docs=1):
    compteurs = {
        "flux": {"non_rapproches": flux},
        "regularisations": {"a_rapprocher": regul},
        "alimentation_bancaire": {"a_verifier": a_verifier, "sans_compte": sans_compte, "sans_exercice": sans_exercice},
        "documents": {"total": docs},
    }
    socle = {"comptes": list(comptes), "exercices": list(exercices)}
    return _construire_actions(socle, exercice or {}, compteurs)

def _une(actions):
    assert len(actions) == 1, actions
    return actions[0]

EX_OK = {"id_exercice": "EX", "statut": "ouvert"}
COMPTE_ACTIF = {"id_compte": "C", "actif": 1}

def test_a_compte_bancaire_manquant():
    a = _une(_actions(exercices=[EX_OK], exercice=EX_OK))
    assert a["titre"] == "Compte bancaire manquant"
    assert a["detail"] == "Ajoutez au moins un compte bancaire dans Comptes et exercices."
    assert a["statut"] == "manquant"

def test_b_aucun_compte_actif():
    a = _une(_actions(comptes=[{"id_compte": "C", "actif": 0}], exercices=[EX_OK], exercice=EX_OK))
    assert a["titre"] == "Aucun compte bancaire actif"
    assert a["detail"] == "Les comptes existent, mais aucun n'est actif pour cette société."

def test_c_exercice_manquant():
    a = _une(_actions(comptes=[COMPTE_ACTIF]))
    assert a["titre"] == "Exercice comptable manquant"
    assert a["detail"] == "Créez l'exercice comptable dans Comptes et exercices."

def test_d_aucun_exercice_ne_couvre_l_annee():
    a = _une(_actions(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice={}))
    assert a["titre"] == "Aucun exercice ne couvre l'année choisie"
    assert a["detail"] == "Choisissez ou créez un exercice qui couvre cette période."

def test_e_exercice_a_verifier():
    ex = {"id_exercice": "EX", "statut": "a_verifier"}
    a = _une(_actions(comptes=[COMPTE_ACTIF], exercices=[ex], exercice=ex))
    assert a["titre"] == "Exercice à vérifier"
    assert a["detail"] == ("L'exercice choisi est encore « à vérifier » : passez-le à « ouvert » "
                           "avec « Mettre à jour » dans Comptes et exercices.")

def test_f_loyers_encaisses_non_rapproches_singulier_et_pluriel():
    base = dict(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice=EX_OK)
    a = _une(_actions(flux=1, **base))
    assert a["titre"] == "Loyers encaissés non rapprochés"
    assert a["detail"] == "1 loyer encaissé reste à rapprocher."
    assert _une(_actions(flux=2, **base))["detail"] == "2 loyers encaissés restent à rapprocher."

def test_g_regularisations_singulier_et_pluriel():
    base = dict(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice=EX_OK)
    a = _une(_actions(regul=1, **base))
    assert a["titre"] == "Régularisations à rapprocher"
    assert a["detail"] == "1 régularisation reste à contrôler."
    assert _une(_actions(regul=2, **base))["detail"] == "2 régularisations restent à contrôler."

def test_h_mouvements_bancaires_a_rattacher():
    a = _une(_actions(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice=EX_OK,
                      a_verifier=3, sans_compte=2, sans_exercice=1))
    assert a["titre"] == "Mouvements bancaires à rattacher"
    assert a["detail"] == "2 sans compte, 1 sans exercice."

def test_i_aucun_justificatif():
    a = _une(_actions(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice=EX_OK, docs=0))
    assert a["titre"] == "Aucun justificatif"
    assert a["detail"] == "Aucun document n'est rattaché à cette société pour l'année choisie."

def test_j_rien_de_prioritaire():
    a = _une(_actions(comptes=[COMPTE_ACTIF], exercices=[EX_OK], exercice=EX_OK))
    assert a["titre"] == "Rien de prioritaire"
    assert a["detail"] == "Les contrôles disponibles ne signalent aucun manque prioritaire."
    assert a["statut"] == "pret"

def test_k_accord_au_singulier_a_0_et_1_pluriel_des_2():
    un, plusieurs = "{n} loyer reste.", "{n} loyers restent."
    assert _accord_nombre(0, un, plusieurs) == "0 loyer reste."
    assert _accord_nombre(1, un, plusieurs) == "1 loyer reste."
    assert _accord_nombre(2, un, plusieurs) == "2 loyers restent."

def test_l_notes_du_cockpit(db_test):
    _seed_socle(db_test)
    cockpit = construire_cockpit_entite("SOC_A", 2026)
    assert cockpit["notes_controle"] == ["Cette page ne passe aucune écriture comptable ni fiscale."]
    assert cockpit["compteurs"]["releve_bancaire"]["note"] == (
        "Information indicative : ces lignes ne sont pas encore rattachées à un compte bancaire de la société.")
    assert "type_flux" not in str(cockpit["notes_controle"])

def _seed_page(db_test):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        _insert_bien_locataire(conn, "SOC_A", "BIEN_T2C", "LOC_T2C")
        _insert_flux(conn, "FLX_T2C", "LOC_T2C", "2026-02", 123456)
        conn.execute(
            """
            INSERT INTO documents
                (id_document, type_entite, id_entite, type_document, nom_fichier,
                 date_emission, annee_document, montant_cents, archive)
            VALUES ('DOC_T2C', 'bien', 'BIEN_T2C', 'appel_de_fonds', 'justificatif.pdf',
                    '2026-02-10', 2026, 123456, 0)
            """
        )
        _insert_releve(conn, "RB_SOURCE", "SOC_A", libelle="PRELEVEMENT ASSURANCE AXA JANVIER", montant=123456,
                       sens="credit", id_compte="BANK_A", id_exercice="EX_A_2026", date_operation="2026-01-10")
        _insert_releve(conn, "RB_NEXT", "SOC_A", libelle="PRELEVEMENT ASSURANCE AXA FEVRIER", montant=123456,
                       sens="credit", date_operation="2026-02-10")
        conn.commit()
    finally:
        conn.close()
    assert creer_regle_depuis_releve_rattache("SOC_A", "RB_SOURCE", "BANK_A", "ASSURANCE AXA")["ok"]

def _page(app_test, url="/comptabilite/cockpit/SOC_A?annee=2026"):
    reponse = app_test.get(url)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def test_m_page_pleine_textes_montants_et_confirmation(app_test, db_test):
    _seed_page(db_test)
    page = _page(app_test)
    visible = _texte_visible(page)

    assert "État : À vérifier" in visible
    assert "a verifier" not in visible.lower() and "a_verifier" not in visible

    for texte in ("Consultation ponctuelle", "À ouvrir pour relire ou classer les mouvements ; "
                  "ce n'est pas un passage obligatoire chaque mois.", "Société", "Année", "Détail",
                  "Exercice en cours : Exercice EX_A_2026", "Loyers encaissés", "Synthèse", "Dépenses",
                  "Régularisations", "Relevés bancaires", "Paiements à vérifier", "Encaissé", "Libellé", "Période", "Régime",
                  "Loyers encaissés non rapprochés", "1 loyer encaissé reste à rapprocher.",
                  "Cette page ne passe aucune écriture comptable ni fiscale.",
                  "Information indicative : ces lignes ne sont pas encore rattachées à un compte bancaire de la société.",
                  "Mémoriser comme règle", "Mouvements bancaires à rattacher",
                  "1 à vérifier", "0 rapproché / 1 à traiter",
                  "1 sans compte / 1 sans exercice /", "0 incohérence",
                  "Compte à renseigner, Exercice à renseigner"):
        assert texte in visible, texte
    assert 'placeholder="Mot-clé du libellé"' in page

    assert f"{MONTANT} encaissés à ce jour" in visible
    tableau = re.search(r'data-testid="compta-cockpit-alimentation-table".*?</table>', page, flags=re.S).group(0)
    assert f'<td class="text-end ui-amount">{MONTANT}</td>' in tableau
    for testid in ("compta-cockpit-mouvements-table", "compta-cockpit-justificatifs-table"):
        section = re.search(rf'data-testid="{testid}".*?</table>', page, flags=re.S).group(0)
        assert f'<td class="text-end ui-amount">{MONTANT}</td>' in section, testid

    for interdit in ("socle", "Socle", "P6", "entite", "entité", "metier", "type_flux", "EUR"):
        assert interdit not in visible, (interdit, re.findall(rf".{{30}}{re.escape(interdit)}.{{30}}", visible))
    assert "cockpit" not in visible.lower()
    _sans_ancien(visible)

def test_n_confirmation_javascript_date_et_montant_sans_valeur_brute(app_test, db_test):
    _seed_page(db_test)
    page = _page(app_test)
    trouve = re.search(r'confirm\((".*?")\)\) \{ return false', page)
    assert trouve, "confirmation introuvable"
    message = json.loads(trouve.group(1))
    assert message == (
        "Appliquer cette suggestion ?\n\n"
        f"Le mouvement du 10/02/2026 ({MONTANT}) sera rattaché au compte Compte BANK_A "
        "et à l'exercice Exercice EX_A_2026. Il sortira des mouvements à vérifier et sera classé selon la règle proposée.\n\n"
        "Confirmez seulement après avoir vérifié le libellé et le montant.")
    assert "RB_NEXT" not in message

    assert re.search(r'confirm\(\{', page) is None
    assert "Consequence" not in page and "Ce qui va etre modifie" not in page

def test_o_confirmation_sans_date_ni_valeur_dangereuse(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _seed_page(db_test)
    conn = _connect(db_test)
    try:
        conn.execute("UPDATE comptes_bancaires SET libelle = ? WHERE id_compte = 'BANK_A'", ("Compte \"x\"'); alert(1);//",))
        conn.commit()
    finally:
        conn.close()
    page = _page(app_test)
    trouve = re.search(r'confirm\((".*?")\)\) \{ return false', page)
    assert trouve
    message = json.loads(trouve.group(1))
    assert "Compte \"x\"'); alert(1);//" in message

    assert "\\u0027); alert(1);//" in trouve.group(1)
    assert "'); alert(1);//" not in trouve.group(1)

def test_p_accords_dans_le_gabarit_a_0_1_et_2(app_test, db_test, monkeypatch):
    _seed_socle(db_test)

    def faux(total, rattaches, sans_compte, sans_exercice, incoherences):
        def diagnostic(id_societe, annee, id_exercice=None):
            return {"compteurs": {"total_mouvements": total, "rattaches_compte_exercice": rattaches,
                                  "sans_compte": sans_compte, "sans_exercice": sans_exercice,
                                  "incoherences": incoherences},
                    "mouvements_a_verifier": []}
        return diagnostic

    attendu = {
        0: "0 mouvement, 0 rattaché",
        1: "1 mouvement, 1 rattaché",
        2: "2 mouvements, 2 rattachés",
    }
    for n, texte in attendu.items():
        monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", faux(n, n, 0, 0, n))
        visible = _texte_visible(_page(app_test))
        assert texte in visible, (n, texte)
        assert f"{n} incohérence" + ("s" if n >= 2 else "") in visible
        assert (f"{n} incohérences" in visible) == (n >= 2)

def test_q_libelles_de_statut_et_de_motif_rendus(app_test, db_test, monkeypatch):
    _seed_socle(db_test)
    conn = _connect(db_test)
    try:
        conn.execute("UPDATE exercices_comptables SET statut = 'a_verifier' WHERE id_exercice = 'EX_A_2026'")
        conn.commit()
    finally:
        conn.close()
    motifs = ["sans_compte", "sans_exercice", "compte_hors_entite", "compte_introuvable", "compte_archive",
              "exercice_hors_entite", "exercice_introuvable", "exercice_archive", "date_hors_exercice",
              "date_operation_non_iso", "inconnu"]

    def diagnostic(id_societe, annee, id_exercice=None):
        return {"compteurs": {"total_mouvements": 1, "rattaches_compte_exercice": 0, "sans_compte": 1,
                              "sans_exercice": 1, "incoherences": 1},
                "mouvements_a_verifier": [{"id_ligne": "RB_MOTIFS", "date_operation": "2026-02-12",
                                           "libelle": "Test", "montant_centimes": 5000, "statut": "a_verifier",
                                           "motifs": motifs}]}

    monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", diagnostic)
    visible = _texte_visible(_page(app_test))
    assert ("Compte à renseigner, Exercice à renseigner, Compte d'une autre société, Compte introuvable, "
            "Compte archivé, Exercice d'une autre société, Exercice introuvable, Exercice archivé, "
            "Date hors exercice, Date à vérifier, À vérifier") in visible

    assert "À arbitrer" in visible
    assert "Exercice à vérifier" in visible
    assert "Manquant" in visible or "Prêt" in visible
    _sans_ancien(visible)
    gabarit = GABARIT.read_text(encoding="utf-8")
    assert "'hors_scope': 'Hors périmètre'" in gabarit and "'pret': 'Prêt'" in gabarit
    assert "'manquant': 'Manquant'" in gabarit

def test_r_page_sans_societe_ni_exercice_textes_vides(app_test, db_test):
    conn = sqlite3.connect(db_test)
    try:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES ('SOC_VIDE', 'Société vide', 'SCI', 'IR', 0)")
        conn.commit()
    finally:
        conn.close()
    page = _page(app_test, "/comptabilite/cockpit/SOC_VIDE?annee=2026")
    visible = _texte_visible(page)
    for texte in ("Aucun compte bancaire, actif ou archivé, pour cette société.",
                  "Aucun exercice comptable pour cette société et cette année.",
                  "Aucun exercice pour l'année",
                  "Aucun mouvement prioritaire à traiter pour cette société et cette année.",
                  "Aucun mouvement bancaire à rattacher pour cette société et cette année.",
                  "Aucun justificatif avec montant n'attend de rapprochement.",
                  "Compte bancaire manquant", "Ajoutez au moins un compte bancaire dans Comptes et exercices.",
                  "Exercice comptable manquant", "Créez l'exercice comptable dans Comptes et exercices.",
                  "Aucun justificatif", "Aucun document n'est rattaché à cette société pour l'année choisie.",
                  "État : Manquant", "Exercice : tous"):
        assert texte in visible, texte
    assert "Aucun justificatif avec montant ne reste" not in visible
    for interdit in ("socle", "Socle", "P6", "entite", "entité", "metier", "type_flux", "EUR"):
        assert interdit not in visible, interdit
    _sans_ancien(visible)

def test_s_hub_sans_societe_choisie(app_test, db_test):
    visible = _texte_visible(_page(app_test, "/comptabilite/cockpit"))
    assert "Aucune société active." in visible
    assert "Aucune entite active." not in visible

def test_t_gabarit_et_service_sans_insecable_brute_ni_ancien_formateur():
    gabarit = GABARIT.read_text(encoding="utf-8")
    assert "fmt_eur" not in gabarit
    assert "Entite introuvable" not in gabarit
    assert "Société introuvable ou archivée." in gabarit
    service = SERVICE.read_text(encoding="utf-8")
    assert "\xa0" not in service
    assert "\xa0" not in gabarit
    assert "P6.02a" not in service.split("def _construire_actions", 1)[1].split("def _statut_global", 1)[0]

@pytest.mark.parametrize("n,attendu", [(0, "0 incohérence"), (1, "1 incohérence"), (2, "2 incohérences")])
def test_u_accord_du_gabarit_par_nombre(app_test, db_test, monkeypatch, n, attendu):
    _seed_socle(db_test)
    monkeypatch.setattr(cockpit_service, "_diagnostiquer_alimentation_bancaire", lambda *a, **k: {
        "compteurs": {"total_mouvements": 0, "rattaches_compte_exercice": 0, "sans_compte": 0,
                      "sans_exercice": 0, "incoherences": n},
        "mouvements_a_verifier": []})
    assert attendu in _texte_visible(_page(app_test))

def test_v_aucune_forme_entre_parentheses_dans_la_page_pleine(app_test, db_test):
    """Documentation retirée de la version publique."""
    _seed_page(db_test)
    visible = _texte_visible(_page(app_test))
    assert "(s)" not in visible, re.findall(r".{30}\(s\).{10}", visible)
    gabarit = GABARIT.read_text(encoding="utf-8")
    for forme in ("ligne(s)", "facturée(s)", "suggestion(s)", "arbitrage(s)"):
        assert forme not in gabarit, forme
