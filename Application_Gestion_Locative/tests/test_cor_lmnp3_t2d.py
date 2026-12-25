"""Documentation retirée de la version publique."""
import html
import re
import sqlite3

from services.alimentation_pre_comptabilite import rattacher_releve_bancaire_controle
from services.regles_pre_comptabilite import appliquer_suggestion_releve, creer_regle_depuis_releve_rattache

URL = "/comptabilite/cockpit/SOC_A/releve/{ligne}/{action}"
ENTETE_UNIFIEE = {"X-Navigation-Unifiee": "1"}

MOT_AUTRE_SOCIETE_LIGNE = "ligne de relevé d'une autre société"
MOT_AUTRE_SOCIETE_COMPTE = "compte bancaire d'une autre société"

INTERDITS = [
    re.compile(r"entite", re.I),
    re.compile(r"metier", re.I),
    re.compile(r"\bISO\b"),
    re.compile(r"id_societe", re.I),
    re.compile(r"memorise", re.I),
    re.compile(r"appliquee", re.I),
    re.compile(r"\brefuse\b", re.I),
]

def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def _seed(db_path):
    conn = _connect(db_path)
    try:
        for id_societe, nom in (("SOC_A", "Societe A"), ("SOC_B", "Societe B")):
            conn.execute(
                "INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive)"
                " VALUES (?, ?, 'SCI', 'IR', 0)",
                (id_societe, nom),
            )
        for id_compte, id_societe, archive in (
            ("BANK_A", "SOC_A", 0),
            ("BANK_A_ARCH", "SOC_A", 1),
            ("BANK_B", "SOC_B", 0),
        ):
            conn.execute(
                "INSERT INTO comptes_bancaires (id_compte, id_societe, libelle, banque, iban_masque,"
                " reference_interne, compte_comptable, journal, actif, archive)"
                " VALUES (?, ?, ?, 'Banque Test', 'FR76 **** 0000', ?, '512100', 'BQ', 1, ?)",
                (id_compte, id_societe, f"Compte {id_compte}", f"REF-{id_compte}", archive),
            )
        for id_exercice, id_societe, archive in (
            ("EX_A_2026", "SOC_A", 0),
            ("EX_A_ARCH", "SOC_A", 1),
            ("EX_B_2026", "SOC_B", 0),
        ):
            conn.execute(
                "INSERT INTO exercices_comptables (id_exercice, id_societe, date_debut, date_fin, libelle,"
                " statut, regime_fiscal, archive) VALUES (?, ?, '2026-01-01', '2026-12-31', ?, 'ouvert', '2072-IR', ?)",
                (id_exercice, id_societe, f"Exercice {id_exercice}", archive),
            )
        conn.commit()
    finally:
        conn.close()

def _releve(db_path, id_ligne, id_societe="SOC_A", libelle="PRELEVEMENT ASSURANCE AXA", date="2026-02-10",
            id_compte="", id_exercice=""):
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, sens,"
            " id_compte, id_exercice, statut, id_transaction, id_transaction_matched)"
            " VALUES (?, ?, ?, ?, -4500, 'debit', ?, ?, 'Non rapproche', ?, ?)",
            (id_ligne, id_societe, date, libelle, id_compte, id_exercice, f"TRX-{id_ligne}", f"MATCH-{id_ligne}"),
        )
        conn.commit()
    finally:
        conn.close()

def _regle_pour_suggestion(db_path):
    """Documentation retirée de la version publique."""
    _releve(db_path, "RB_SRC", libelle="PRELEVEMENT ASSURANCE AXA JANVIER", id_compte="BANK_A", id_exercice="EX_A_2026")
    regle = creer_regle_depuis_releve_rattache("SOC_A", "RB_SRC", "BANK_A", "ASSURANCE AXA")["regle"]
    return regle["id_regle"]

def _messages_affiches(response):
    """Documentation retirée de la version publique."""
    corps = response.get_data(as_text=True)
    alertes = re.findall(r'<div class="alert alert-[a-z]+ alert-dismissible fade show mb-3" role="alert">(.*?)<button', corps, re.S)
    return " | ".join(" ".join(html.unescape(a).split()) for a in alertes)

def _sans_interdits(texte):
    for motif in INTERDITS:
        assert not motif.search(texte), (motif.pattern, texte)

def _poster_rattacher(app_test, ligne, id_compte, id_exercice, **extra):
    data = {"annee": "2026", "id_compte": id_compte, "id_exercice_rattachement": id_exercice}
    data.update(extra)
    return app_test.post(URL.format(ligne=ligne, action="rattacher"), data=data, follow_redirects=True)

def _poster_suggestion(app_test, ligne, id_regle, confirme=True, **options):
    data = {"annee": "2026", "id_regle": id_regle}
    if confirme:
        data["confirmation_metier"] = "1"
    return app_test.post(URL.format(ligne=ligne, action="suggestion/appliquer"), data=data, **options)

def test_a_rattachement_reussi_message_accentue(app_test, db_test):
    _seed(db_test)
    _releve(db_test, "RB_1")
    texte = _messages_affiches(_poster_rattacher(app_test, "RB_1", "BANK_A", "EX_A_2026"))
    assert "Mouvement bancaire rattaché au compte et à l'exercice." in texte
    _sans_interdits(texte)

def test_a_regle_enregistree_puis_deja_existante(app_test, db_test):
    _seed(db_test)
    _releve(db_test, "RB_1", libelle="PRELEVEMENT ASSURANCE AXA JANVIER")
    _releve(db_test, "RB_2", libelle="PRELEVEMENT ASSURANCE AXA FEVRIER")
    options = {"memoriser_regle": "1", "mot_cle_regle": "ASSURANCE AXA"}
    premier = _messages_affiches(_poster_rattacher(app_test, "RB_1", "BANK_A", "EX_A_2026", **options))
    assert "Règle de suggestion enregistrée : elle sera proposée pour les mouvements semblables." in premier
    second = _messages_affiches(_poster_rattacher(app_test, "RB_2", "BANK_A", "EX_A_2026", **options))
    assert "Cette règle de suggestion existe déjà." in second
    _sans_interdits(premier)
    _sans_interdits(second)

def test_a_regle_non_enregistree(app_test, db_test):
    _seed(db_test)
    _releve(db_test, "RB_1")
    texte = _messages_affiches(
        _poster_rattacher(app_test, "RB_1", "BANK_A", "EX_A_2026", memoriser_regle="1", mot_cle_regle="A")
    )
    assert "Règle non enregistrée : mot-cle trop court." in texte
    assert "Mouvement bancaire rattaché au compte et à l'exercice." in texte
    _sans_interdits(texte)

def test_a_rattachement_refuse_message_complet_et_navigation_unifiee(app_test, db_test):
    _seed(db_test)
    _releve(db_test, "RB_1")
    attendu = f"{MOT_AUTRE_SOCIETE_COMPTE}; exercice comptable d'une autre société"
    texte = _messages_affiches(_poster_rattacher(app_test, "RB_1", "BANK_B", "EX_B_2026"))
    assert f"Rattachement refusé : {attendu}." in texte
    _sans_interdits(texte)

    reponse = app_test.post(
        URL.format(ligne="RB_1", action="rattacher"),
        data={"annee": "2026", "id_compte": "BANK_B", "id_exercice_rattachement": "EX_B_2026"},
        headers=ENTETE_UNIFIEE,
    )
    assert reponse.status_code == 422
    assert reponse.get_json()["messages"] == [attendu]

def test_a_rattachement_refuse_repli_sans_motif(app_test, db_test, monkeypatch):
    import routes.comptabilite as module

    _seed(db_test)
    monkeypatch.setattr(module, "rattacher_releve_bancaire_controle", lambda *a: {"ok": False, "erreurs": []})
    texte = _messages_affiches(_poster_rattacher(app_test, "RB_1", "BANK_A", "EX_A_2026"))
    assert "Rattachement refusé : rattachement refusé." in texte
    _sans_interdits(texte)

def test_a_regle_refusee_repli_sans_motif(app_test, db_test, monkeypatch):
    import routes.comptabilite as module

    _seed(db_test)
    _releve(db_test, "RB_1")
    monkeypatch.setattr(module, "creer_regle_depuis_releve_rattache", lambda *a, **k: {"ok": False, "erreurs": []})
    texte = _messages_affiches(
        _poster_rattacher(app_test, "RB_1", "BANK_A", "EX_A_2026", memoriser_regle="1", mot_cle_regle="ASSURANCE")
    )
    assert "Règle non enregistrée : règle refusée." in texte
    _sans_interdits(texte)

def test_a_suggestion_sans_confirmation_trois_formes(app_test, db_test):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_NEXT", libelle="PRELEVEMENT ASSURANCE AXA MARS")
    attendu = "Suggestion non appliquée : confirmez-la d'abord ; elle rattache et classe le mouvement bancaire."

    classique = _poster_suggestion(app_test, "RB_NEXT", id_regle, confirme=False, follow_redirects=True)
    assert attendu in _messages_affiches(classique)
    _sans_interdits(_messages_affiches(classique))

    carte = app_test.post(
        URL.format(ligne="RB_NEXT", action="suggestion/appliquer"),
        data={"annee": "2026", "id_regle": id_regle, "carte_interne": "1"},
    )
    assert carte.status_code == 422
    assert carte.get_json()["carte_refus"]["message"] == attendu

    unifiee = app_test.post(
        URL.format(ligne="RB_NEXT", action="suggestion/appliquer"),
        data={"annee": "2026", "id_regle": id_regle},
        headers=ENTETE_UNIFIEE,
    )
    assert unifiee.status_code == 422
    assert unifiee.get_json()["messages"] == [attendu]

def test_a_suggestion_appliquee(app_test, db_test):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_NEXT", libelle="PRELEVEMENT ASSURANCE AXA MARS")
    texte = _messages_affiches(_poster_suggestion(app_test, "RB_NEXT", id_regle, follow_redirects=True))
    assert "Suggestion appliquée." in texte
    assert "après confirmation" not in texte
    _sans_interdits(texte)

def test_a_suggestion_refusee_message_complet_et_repli(app_test, db_test, monkeypatch):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_B", id_societe="SOC_B")
    texte = _messages_affiches(_poster_suggestion(app_test, "RB_B", id_regle, follow_redirects=True))
    assert f"Suggestion refusée : {MOT_AUTRE_SOCIETE_LIGNE}." in texte
    _sans_interdits(texte)

    unifiee = app_test.post(
        URL.format(ligne="RB_B", action="suggestion/appliquer"),
        data={"annee": "2026", "id_regle": id_regle, "confirmation_metier": "1"},
        headers=ENTETE_UNIFIEE,
    )
    assert unifiee.status_code == 422
    assert unifiee.get_json()["messages"] == [MOT_AUTRE_SOCIETE_LIGNE]

    import routes.comptabilite as module

    monkeypatch.setattr(module, "appliquer_suggestion_releve", lambda *a: {"ok": False, "erreurs": []})
    repli = _messages_affiches(_poster_suggestion(app_test, "RB_B", id_regle, follow_redirects=True))
    assert "Suggestion refusée : suggestion refusée." in repli

def _erreurs(id_societe, id_ligne, id_compte, id_exercice):
    resultat = rattacher_releve_bancaire_controle(id_societe, id_ligne, id_compte, id_exercice)
    assert resultat["ok"] is False
    return resultat["erreurs"]

def test_b_motifs_complets(db_test):
    _seed(db_test)
    _releve(db_test, "RB_A")
    _releve(db_test, "RB_B", id_societe="SOC_B")
    _releve(db_test, "RB_DATE_KO", date="10/02/2026")
    _releve(db_test, "RB_HORS", date="2025-02-10")

    assert _erreurs("", "RB_A", "BANK_A", "EX_A_2026") == [
        "société non précisée",
        "ligne de relevé d'une autre société",
        "compte bancaire introuvable",
        "exercice comptable introuvable",
    ]
    assert _erreurs("SOC_A", "RB_ABSENT", "BANK_A", "EX_A_2026") == ["ligne de relevé introuvable"]
    assert _erreurs("SOC_A", "RB_B", "BANK_A", "EX_A_2026") == ["ligne de relevé d'une autre société"]
    assert _erreurs("SOC_A", "RB_A", "BANK_ABSENT", "EX_A_2026") == ["compte bancaire introuvable"]
    assert _erreurs("SOC_A", "RB_A", "BANK_B", "EX_A_2026") == ["compte bancaire d'une autre société"]
    assert _erreurs("SOC_A", "RB_A", "BANK_A_ARCH", "EX_A_2026") == ["compte bancaire archivé"]
    assert _erreurs("SOC_A", "RB_A", "BANK_A", "EX_ABSENT") == ["exercice comptable introuvable"]
    assert _erreurs("SOC_A", "RB_A", "BANK_A", "EX_B_2026") == ["exercice comptable d'une autre société"]
    assert _erreurs("SOC_A", "RB_A", "BANK_A", "EX_A_ARCH") == ["exercice comptable archivé"]
    assert _erreurs("SOC_A", "RB_DATE_KO", "BANK_A", "EX_A_2026") == ["date de l'opération illisible"]
    assert _erreurs("SOC_A", "RB_HORS", "BANK_A", "EX_A_2026") == ["date de l'opération hors de l'exercice choisi"]

def test_b_motifs_sans_mot_interne(db_test):
    _seed(db_test)
    _releve(db_test, "RB_A")
    _releve(db_test, "RB_B", id_societe="SOC_B")
    _releve(db_test, "RB_DATE_KO", date="10/02/2026")
    cas = [
        ("", "RB_A", "BANK_A", "EX_A_2026"),
        ("SOC_A", "RB_ABSENT", "BANK_ABSENT", "EX_ABSENT"),
        ("SOC_A", "RB_B", "BANK_B", "EX_B_2026"),
        ("SOC_A", "RB_A", "BANK_A_ARCH", "EX_A_ARCH"),
        ("SOC_A", "RB_DATE_KO", "BANK_A", "EX_A_2026"),
    ]
    for arguments in cas:
        for motif in _erreurs(*arguments):
            _sans_interdits(motif)

def test_c_ligne_autre_societe_meme_texte_par_les_deux_routes(app_test, db_test):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_B", id_societe="SOC_B")

    par_rattacher = _messages_affiches(_poster_rattacher(app_test, "RB_B", "BANK_A", "EX_A_2026"))
    par_suggestion = _messages_affiches(_poster_suggestion(app_test, "RB_B", id_regle, follow_redirects=True))

    assert f"Rattachement refusé : {MOT_AUTRE_SOCIETE_LIGNE}." in par_rattacher
    assert f"Suggestion refusée : {MOT_AUTRE_SOCIETE_LIGNE}." in par_suggestion

def test_c_compte_autre_societe_meme_texte_par_les_deux_routes(app_test, db_test):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_NEXT", libelle="PRELEVEMENT ASSURANCE AXA MARS")

    conn = _connect(db_test)
    try:
        conn.execute("UPDATE regles_pre_comptabilite SET id_compte = 'BANK_B' WHERE id_regle = ?", (id_regle,))
        conn.commit()
    finally:
        conn.close()

    par_rattacher = _messages_affiches(_poster_rattacher(app_test, "RB_NEXT", "BANK_B", "EX_A_2026"))
    par_suggestion = _messages_affiches(_poster_suggestion(app_test, "RB_NEXT", id_regle, follow_redirects=True))

    assert f"Rattachement refusé : {MOT_AUTRE_SOCIETE_COMPTE}." in par_rattacher
    assert f"Suggestion refusée : {MOT_AUTRE_SOCIETE_COMPTE}." in par_suggestion

def test_c_service_suggestion_et_rattachement_donnent_le_meme_motif(db_test):
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    _releve(db_test, "RB_B", id_societe="SOC_B")
    assert appliquer_suggestion_releve("SOC_A", "RB_B", id_regle)["erreurs"] == _erreurs("SOC_A", "RB_B", "BANK_A", "EX_A_2026")
    assert appliquer_suggestion_releve("SOC_A", "RB_ABSENT", id_regle)["erreurs"] == _erreurs(
        "SOC_A", "RB_ABSENT", "BANK_A", "EX_A_2026"
    )

def test_c_compte_archive_et_societe_absente_meme_texte_dans_les_deux_services(db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    id_regle = _regle_pour_suggestion(db_test)
    archive = "compte bancaire archivé"
    assert archive in _erreurs("SOC_A", "RB_SRC", "BANK_A_ARCH", "EX_A_2026")
    _releve(db_test, "RB_ARCH", libelle="PRELEVEMENT ASSURANCE AXA AVRIL", id_compte="BANK_A_ARCH", id_exercice="EX_A_2026")
    assert archive in creer_regle_depuis_releve_rattache("SOC_A", "RB_ARCH", "BANK_A_ARCH", "ASSURANCE AXA")["erreurs"]
    conn = _connect(db_test)
    try:
        conn.execute("UPDATE comptes_bancaires SET archive = 1 WHERE id_compte = 'BANK_A'")
        conn.commit()
    finally:
        conn.close()
    _releve(db_test, "RB_SUIV", libelle="PRELEVEMENT ASSURANCE AXA MAI")
    assert archive in appliquer_suggestion_releve("SOC_A", "RB_SUIV", id_regle)["erreurs"]
    absente = "société non précisée"
    assert absente in _erreurs("", "RB_SRC", "BANK_A", "EX_A_2026")
    assert absente in creer_regle_depuis_releve_rattache("", "RB_SRC", "BANK_A", "ASSURANCE AXA")["erreurs"]
    for erreur in (creer_regle_depuis_releve_rattache("", "RB_SRC", "BANK_A", "ASSURANCE AXA")["erreurs"]
                   + appliquer_suggestion_releve("SOC_A", "RB_SUIV", id_regle)["erreurs"]):
        assert "archive" not in erreur.replace("archivé", "") and "id_societe" not in erreur, erreur
