"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from db.plancher import annee_plancher
from services.controle_bascule import (
    STATUT_BASCULE_A_VERIFIER,
    STATUT_BASCULE_DOUBLE_SUIVI,
    STATUT_BASCULE_LOGICIEL_REFERENCE,
    construire_diagnostic_bascule,
    modules_couverture_pour_mode_suivi,
)

STATUT_PROUVE = "prouve"
STATUT_A_VERIFIER = "a_verifier"
STATUT_MANQUANT = "manquant"
STATUTS_COUVERTURE = (STATUT_PROUVE, STATUT_A_VERIFIER, STATUT_MANQUANT)

_STATUTS_FINANCE_DOUBLE_SUIVI = {
    "flux",
    "banque",
    "comptabilite",
    "fiscalite",
    "gestion_deleguee",
}

def _row_to_dict(row: Any) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return row
    return dict(row)

def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        try:
            return int(float(value or 0))
        except (TypeError, ValueError):
            return 0

def _texte(valeur: Any) -> str:
    return (str(valeur).strip() if valeur is not None else "")

def _table_existe(conn, nom_table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (nom_table,),
    ).fetchone()
    return row is not None

def _colonnes(conn, nom_table: str) -> set[str]:
    if not _table_existe(conn, nom_table):
        return set()
    return {row[1] for row in conn.execute(f"PRAGMA table_info({nom_table})").fetchall()}

def _a_colonne(conn, nom_table: str, nom_colonne: str) -> bool:
    return nom_colonne in _colonnes(conn, nom_table)

def _scalar(conn, sql: str, params: tuple = ()) -> int:
    try:
        row = conn.execute(sql, params).fetchone()
    except Exception:
        return 0
    if row is None:
        return 0
    return _safe_int(row[0])

def _fetchall(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    except Exception:
        return []

def _actif_where(conn, alias: str, table: str) -> str:
    if _a_colonne(conn, table, "archive"):
        return f"(COALESCE({alias}.archive, 0) = 0)"
    return "1=1"

def _module(code: str, titre: str, icone: str, explication: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "code": code,
        "titre": titre,
        "icone": icone,
        "explication": explication,
        "fonction_disponible": True,
        "compteurs": {statut: 0 for statut in STATUTS_COUVERTURE},
        "signaux": [],
        "actions": actions,
        "statut_dominant": STATUT_PROUVE,
    }

def _signal_pivot(module: dict[str, Any]) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    priorite = {STATUT_MANQUANT: 0, STATUT_A_VERIFIER: 1, STATUT_PROUVE: 2}
    signaux = module.get("signaux") or []
    if not signaux:
        return {}
    signaux_tries = sorted(
        signaux,
        key=lambda s: (
            priorite.get(s.get("statut"), 9),
            -_safe_int(s.get("valeur")),
            s.get("libelle") or "",
        ),
    )
    return signaux_tries[0]

def _statut_confiance_module(module: dict[str, Any]) -> str:
    code = module.get("code") or ""
    if code in _STATUTS_FINANCE_DOUBLE_SUIVI:
        return STATUT_BASCULE_DOUBLE_SUIVI
    if module.get("statut_dominant") == STATUT_PROUVE:
        return STATUT_BASCULE_LOGICIEL_REFERENCE
    return STATUT_BASCULE_A_VERIFIER

def _prochaine_action_module(module: dict[str, Any], statut_confiance: str) -> str:
    premier_bouton = ""
    if module.get("actions"):
        premier_bouton = (module["actions"][0].get("label") or "").strip()

    if statut_confiance == STATUT_BASCULE_LOGICIEL_REFERENCE:
        if premier_bouton:
            return f"Conserver le suivi courant et recontroler periodiquement via {premier_bouton}."
        return "Conserver le suivi courant et recontroler periodiquement."
    if statut_confiance == STATUT_BASCULE_DOUBLE_SUIVI:
        if premier_bouton:
            return f"Maintenir un controle manuel ponctuel et controler le module {premier_bouton}."
        return "Maintenir un controle manuel ponctuel sur ce perimetre."
    if premier_bouton:
        return f"Traiter les signaux manquants/a verifier en priorite via {premier_bouton}."
    return "Traiter les signaux manquants/a verifier sur ce perimetre."

def _ajouter_signal(
    module: dict[str, Any],
    statut: str,
    libelle: str,
    valeur: int,
    detail: str,
    preuve: str,
) -> None:
    statut = statut if statut in STATUTS_COUVERTURE else STATUT_A_VERIFIER
    valeur_int = max(0, _safe_int(valeur))
    module["compteurs"][statut] += valeur_int
    module["signaux"].append({
        "statut": statut,
        "libelle": libelle,
        "valeur": valeur_int,
        "detail": detail,
        "preuve": preuve,
    })

def _finaliser_module(module: dict[str, Any]) -> dict[str, Any]:
    compteurs = module["compteurs"]
    if compteurs[STATUT_MANQUANT] > 0:
        module["statut_dominant"] = STATUT_MANQUANT
    elif compteurs[STATUT_A_VERIFIER] > 0:
        module["statut_dominant"] = STATUT_A_VERIFIER
    else:
        module["statut_dominant"] = STATUT_PROUVE

    statut_confiance = _statut_confiance_module(module)
    pivot = _signal_pivot(module)
    module["statut_confiance"] = statut_confiance
    module["preuve_principale"] = (
        (pivot.get("libelle") or "Signal principal non disponible")
        + (f" - {pivot.get('detail')}" if pivot.get("detail") else "")
    )
    module["derniere_verification"] = (
        "Verification calculee a chaque ouverture du cockpit couverture "
        "reelle (lecture seule)."
    )
    module["prochaine_action"] = _prochaine_action_module(module, statut_confiance)
    return module

def _baux_actifs_par_locataire(conn) -> dict[str, int]:
    rows = _fetchall(
        conn,
        """
        SELECT id_locataire, COUNT(*) AS nb
        FROM baux
        WHERE statut = 'En cours'
        GROUP BY id_locataire
        """,
    )
    return {r.get("id_locataire"): _safe_int(r.get("nb")) for r in rows}

def _module_patrimoine(conn, diag: dict[str, Any]) -> dict[str, Any]:
    module = _module(
        "patrimoine",
        "Patrimoine",
        "bi-houses",
        "Biens et societes saisis, avec rattachement et champs structurants.",
        [
            {"label": "Biens", "endpoint": "biens.biens_liste", "params": {}},
            {"label": "Cartographie", "endpoint": "parametres.cartographie_patrimoine", "params": {}},
            {"label": "Controle bascule", "endpoint": "parametres.controle_bascule", "params": {}},
        ],
    )
    biens = diag.get("biens") or []
    societes = diag.get("societes") or []

    biens_manquants = 0
    biens_a_verifier = 0
    for bien in biens:
        constats = bien.get("constats") or []
        messages = " | ".join((c.get("message") or "").lower() for c in constats)
        if not bien.get("id_societe") or "non rattache" in messages or "usage du bien non defini" in messages:
            biens_manquants += 1
        elif any(c.get("severite") == "orange" for c in constats):
            biens_a_verifier += 1
    biens_prouves = max(0, len(biens) - biens_manquants - biens_a_verifier)

    societes_prouvees = sum(1 for s in societes if s.get("id_societe") and s.get("nom_societe"))
    _ajouter_signal(module, STATUT_PROUVE, "Societes identifiees", societes_prouvees, "Societes actives avec identifiant et nom.", "societes")
    _ajouter_signal(module, STATUT_PROUVE, "Biens exploitables", biens_prouves, "Biens rattaches sans anomalie patrimoine bloquante detectee.", "biens + controle_bascule")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Biens partiels", biens_a_verifier, "Biens presents mais avec champs a verifier : surface, regime, DPE, loyer ou documents.", "controle_bascule")
    _ajouter_signal(module, STATUT_MANQUANT, "Biens non exploitables", biens_manquants, "Biens sans rattachement societe ou sans usage structurant.", "controle_bascule")
    if not societes:
        _ajouter_signal(module, STATUT_MANQUANT, "Societe absente", 1, "Aucune societe active n'est visible dans la base.", "societes")
    return _finaliser_module(module)

def _module_baux(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "baux",
        "Baux",
        "bi-file-earmark-text",
        "Existence des baux applicatifs et dates minimales pour les locataires actifs.",
        [
            {"label": "Baux", "endpoint": "baux.baux_global", "params": {}},
            {"label": "Locataires", "endpoint": "locataires.locataires_liste", "params": {}},
            {"label": "Documents", "endpoint": "documents.documents_liste", "params": {"type_document": "bail"}},
        ],
    )
    locs = _fetchall(
        conn,
        f"""
        SELECT id_locataire, identite_complete, id_bien_affecte,
               date_entree_bail, date_expiration_bail, statut_locataire
        FROM locataires l
        WHERE {_actif_where(conn, "l", "locataires")}
          AND statut_locataire IN ('Actif', 'actif')
        """,
    )
    baux_par_locataire = _baux_actifs_par_locataire(conn)
    colonnes_baux = _colonnes(conn, "baux")
    colonne_signature_disponible = "date_signature" in colonnes_baux
    colonnes_preuve_fichier = [
        nom_colonne
        for nom_colonne in (
            "chemin_fichier",
            "fichier_pdf_chemin",
            "fichier_pdf_nom_affiche",
            "nom_fichier",
        )
        if nom_colonne in colonnes_baux
    ]
    preuves_documentaires_disponibles = (
        colonne_signature_disponible or bool(colonnes_preuve_fichier)
    )
    nb_baux_total = _scalar(conn, "SELECT COUNT(*) FROM baux")

    prouves = 0
    a_verifier = 0
    manquants = 0
    for loc in locs:
        a_bail = baux_par_locataire.get(loc.get("id_locataire"), 0) > 0
        if not a_bail or not _texte(loc.get("date_entree_bail")):
            manquants += 1
        elif not _texte(loc.get("date_expiration_bail")):
            a_verifier += 1
        else:

            preuve_documentaire = False
            if preuves_documentaires_disponibles:
                colonnes_sql = []
                if colonne_signature_disponible:
                    colonnes_sql.append("date_signature")
                colonnes_sql.extend(colonnes_preuve_fichier)
                bail_courant = conn.execute(
                    "SELECT " + ", ".join(colonnes_sql) + " FROM baux "
                    "WHERE id_locataire = ? AND statut = 'En cours' "
                    "ORDER BY version DESC LIMIT 1",
                    (loc.get("id_locataire"),),
                ).fetchone()
                if bail_courant is None:
                    preuve_documentaire = False
                else:
                    signature_ok = (
                        colonne_signature_disponible
                        and bool(_texte(bail_courant["date_signature"]))
                    )
                    fichier_ok = any(
                        _texte(bail_courant[nom_colonne])
                        for nom_colonne in colonnes_preuve_fichier
                    )
                    preuve_documentaire = bool(signature_ok or fichier_ok)

            if preuve_documentaire:
                prouves += 1
            else:
                a_verifier += 1

    _ajouter_signal(
        module,
        STATUT_PROUVE,
        "Baux courants prouves",
        prouves,
        "Locataires actifs avec bail en cours, dates minimales et preuve signature/fichier quand disponible.",
        "locataires + baux",
    )
    _ajouter_signal(
        module,
        STATUT_A_VERIFIER,
        "Baux applicatifs a verifier",
        a_verifier,
        "Baux presents mais date de fin absente ou preuve documentaire/signature non constatee.",
        "locataires + baux",
    )
    _ajouter_signal(module, STATUT_MANQUANT, "Baux manquants", manquants, "Locataires actifs sans bail en cours ou sans date d'entree.", "locataires + baux")
    if nb_baux_total == 0 and locs:
        _ajouter_signal(module, STATUT_MANQUANT, "Table baux vide", 1, f"Aucun bail applicatif n'est disponible pour les locataires actifs {annee}.", "baux")
    return _finaliser_module(module)

def _module_locataires(conn) -> dict[str, Any]:
    module = _module(
        "locataires",
        "Locataires",
        "bi-people",
        "Locataires actifs rattaches aux biens avec donnees de bail et montants.",
        [
            {"label": "Locataires", "endpoint": "locataires.locataires_liste", "params": {}},
            {"label": "Saisie guidee", "endpoint": "parametres.saisie_guidee", "params": {}},
        ],
    )
    locs = _fetchall(
        conn,
        f"""
        SELECT id_locataire, identite_complete, id_bien_affecte,
               email_contact, telephone, date_entree_bail,
               loyer_hc_bail, charges_bail, depot_garantie, statut_locataire
        FROM locataires l
        WHERE {_actif_where(conn, "l", "locataires")}
          AND statut_locataire IN ('Actif', 'actif')
        """,
    )
    prouves = 0
    a_verifier = 0
    manquants = 0
    for loc in locs:
        if not _texte(loc.get("identite_complete")) or not _texte(loc.get("id_bien_affecte")) or not _texte(loc.get("date_entree_bail")):
            manquants += 1
        elif _safe_int(loc.get("loyer_hc_bail")) <= 0 or (_safe_int(loc.get("charges_bail")) == 0 and _safe_int(loc.get("depot_garantie")) == 0):
            a_verifier += 1
        elif not _texte(loc.get("email_contact")) and not _texte(loc.get("telephone")):
            a_verifier += 1
        else:
            prouves += 1

    _ajouter_signal(module, STATUT_PROUVE, "Locataires exploitables", prouves, "Identite, bien, date d'entree et montants principaux disponibles.", "locataires")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Locataires partiels", a_verifier, "Contact ou montant a verifier avant usage operationnel.", "locataires")
    _ajouter_signal(module, STATUT_MANQUANT, "Locataires incomplets", manquants, "Identite, bien rattache ou date d'entree absente.", "locataires")
    if not locs:
        _ajouter_signal(module, STATUT_A_VERIFIER, "Aucun locataire actif", 1, "La fonction existe, mais aucun locataire actif n'est visible.", "locataires")
    return _finaliser_module(module)

def _module_documents(conn, diag: dict[str, Any]) -> dict[str, Any]:
    module = _module(
        "documents",
        "Documents",
        "bi-file-earmark-check",
        "Pieces rattachees aux biens ou locataires, avec types et dates utiles.",
        [
            {"label": "Documents", "endpoint": "documents.documents_liste", "params": {}},
            {"label": "Importer", "endpoint": "documents.documents_importer_formulaire", "params": {}},
            {"label": "Controle bascule", "endpoint": "parametres.controle_bascule", "params": {}},
        ],
    )
    docs = _fetchall(
        conn,
        f"""
        SELECT d.id_document, d.type_entite, d.id_entite, d.type_document,
               d.date_emission, d.date_expiration, d.statut,
               EXISTS(SELECT 1 FROM document_biens db WHERE db.id_document = d.id_document) AS lie_bien,
               EXISTS(SELECT 1 FROM document_locataires dl WHERE dl.id_document = d.id_document) AS lie_locataire
        FROM documents d
        WHERE {_actif_where(conn, "d", "documents")}
        """,
    )
    prouves = 0
    a_verifier = 0
    for doc in docs:
        rattache = bool(doc.get("lie_bien")) or bool(doc.get("lie_locataire")) or bool(_texte(doc.get("id_entite")))
        if rattache and _texte(doc.get("type_document")):
            prouves += 1
        else:
            a_verifier += 1
    obligatoires_manquants = 0
    for bien in diag.get("biens") or []:
        for constat in bien.get("constats") or []:
            msg = (constat.get("message") or "").lower()
            if "document obligatoire manquant" in msg or "dpe absent" in msg or "aucun document rattache" in msg:
                obligatoires_manquants += 1
    _ajouter_signal(module, STATUT_PROUVE, "Documents rattaches", prouves, "Documents avec type et rattachement exploitable.", "documents + liaisons")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Documents a qualifier", a_verifier, "Documents sans type ou sans rattachement robuste.", "documents")
    _ajouter_signal(module, STATUT_MANQUANT, "Pieces attendues manquantes", obligatoires_manquants, "Constats issus du controle de bascule : obligations par usage, DPE ou absence de document.", "controle_bascule")
    if not docs:
        _ajouter_signal(module, STATUT_MANQUANT, "Aucun document actif", 1, "La base ne contient aucun document non archive.", "documents")
    return _finaliser_module(module)

def _module_flux(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "flux",
        "Flux",
        "bi-cash-stack",
        "Appels de loyers et encaissements rattaches aux locataires.",
        [
            {"label": "Flux", "endpoint": "flux.flux_liste", "params": {}},
            {"label": "Generer loyers", "endpoint": "flux.flux_generer", "params": {}},
            {"label": "Alertes compta", "endpoint": "comptabilite.alertes", "params": {"annee": annee}},
        ],
    )
    flux = _fetchall(
        conn,
        f"""
        SELECT f.id_transaction, f.id_locataire, f.mois_facturation,
               f.total_appele, f.total_encaisse_reel, f.statut_paiement,
               f.rapproche
        FROM flux_financiers f
        WHERE {_actif_where(conn, "f", "flux_financiers")}
          AND substr(COALESCE(f.mois_facturation, ''), 1, 4) = ?
        """,
        (str(annee),),
    )
    locataires_directs = _scalar(
        conn,
        f"""
        SELECT COUNT(*)
        FROM locataires l
        LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE {_actif_where(conn, "l", "locataires")}
          AND l.statut_locataire IN ('Actif', 'actif')
          AND COALESCE(b.gestion_deleguee, 0) = 0
        """,
    )
    locataires_avec_flux = _scalar(
        conn,
        f"""
        SELECT COUNT(DISTINCT f.id_locataire)
        FROM flux_financiers f
        WHERE {_actif_where(conn, "f", "flux_financiers")}
          AND substr(COALESCE(f.mois_facturation, ''), 1, 4) = ?
          AND COALESCE(f.id_locataire, '') != ''
        """,
        (str(annee),),
    )
    manquants = max(0, locataires_directs - locataires_avec_flux)
    prouves = 0
    a_verifier = 0
    for ligne in flux:
        if not _texte(ligne.get("id_locataire")) or _safe_int(ligne.get("total_appele")) <= 0:
            a_verifier += 1
        elif _safe_int(ligne.get("total_encaisse_reel")) > 0 or any(
            mot in (ligne.get("statut_paiement") or "").lower()
            for mot in ("sold", "encaiss")
        ):
            prouves += 1
        else:
            a_verifier += 1
    _ajouter_signal(module, STATUT_PROUVE, f"Flux {annee} prouves", prouves, "Flux rattaches avec montant appele et encaissement ou statut paye.", "flux_financiers")
    _ajouter_signal(module, STATUT_A_VERIFIER, f"Flux {annee} a verifier", a_verifier, "Flux sans locataire, sans montant appele ou encore non encaisses.", "flux_financiers")
    _ajouter_signal(module, STATUT_MANQUANT, f"Locataires sans flux {annee}", manquants, "Locataires actifs en gestion directe sans flux annuel detecte.", "locataires + flux_financiers")
    return _finaliser_module(module)

def _module_banque(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "banque",
        "Banque",
        "bi-bank2",
        "Releves bancaires, comptes et rapprochements visibles pour controler les encaissements.",
        [
            {"label": "Releves", "endpoint": "rapprochement.rapprochement", "params": {}},
            {"label": "Rapprochements", "endpoint": "comptabilite.rapprochements_liste", "params": {"annee": annee}},
            {"label": "Socle bancaire", "endpoint": "comptabilite.socle_comptes_exercices", "params": {}},
        ],
    )
    releves = _fetchall(
        conn,
        """
        SELECT id_ligne, date_operation, montant, statut, id_transaction_matched,
               id_societe, id_compte, id_exercice
        FROM releve_bancaire
        WHERE substr(COALESCE(date_operation, ''), 1, 4) = ?
        """,
        (str(annee),),
    )
    prouves = 0
    a_verifier = 0
    for ligne in releves:
        statut = (ligne.get("statut") or "").lower()
        rapproche = bool(_texte(ligne.get("id_transaction_matched"))) or "rapproch" in statut
        socle_ok = bool(_texte(ligne.get("id_societe"))) and bool(_texte(ligne.get("id_compte"))) and bool(_texte(ligne.get("id_exercice")))
        if rapproche and socle_ok:
            prouves += 1
        else:
            a_verifier += 1
    societes = _fetchall(conn, f"SELECT id_societe FROM societes s WHERE {_actif_where(conn, 's', 'societes')}")
    societes_sans_compte = 0
    for societe in societes:
        nb_comptes = _scalar(
            conn,
            """
            SELECT COUNT(*) FROM comptes_bancaires
            WHERE id_societe = ?
              AND COALESCE(actif, 1) = 1
              AND COALESCE(archive, 0) = 0
            """,
            (societe.get("id_societe"),),
        )
        if nb_comptes == 0:
            societes_sans_compte += 1
    _ajouter_signal(module, STATUT_PROUVE, f"Lignes bancaires rapprochees {annee}", prouves, "Lignes rapprochees avec societe, compte et exercice.", "releve_bancaire + comptes/exercices")
    _ajouter_signal(module, STATUT_A_VERIFIER, f"Lignes bancaires a verifier {annee}", a_verifier, "Lignes non rapprochees ou sans socle bancaire complet.", "releve_bancaire")
    _ajouter_signal(module, STATUT_MANQUANT, "Entites sans compte actif", societes_sans_compte, "Societes actives sans compte bancaire actif.", "comptes_bancaires")
    if not releves:
        _ajouter_signal(module, STATUT_A_VERIFIER, f"Aucun releve {annee}", 1, "Aucune ligne bancaire n'est presente pour l'annee filtree.", "releve_bancaire")
    return _finaliser_module(module)

def _module_comptabilite(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "comptabilite",
        "Comptabilite",
        "bi-pie-chart",
        "Socle comptable, categories, depenses et rapprochements disponibles sans ecriture.",
        [
            {"label": "Tableau compta", "endpoint": "comptabilite.dashboard", "params": {"annee": annee}},
            {"label": "Vue par entite", "endpoint": "comptabilite.vue_entite_hub", "params": {"annee": annee}},
            {"label": "Categories", "endpoint": "comptabilite.categories_comptables_lecture", "params": {}},
        ],
    )
    categories = _scalar(conn, "SELECT COUNT(*) FROM categories_comptables WHERE COALESCE(actif, 1) = 1")
    code_categorie_expr = "code_categorie" if _a_colonne(conn, "depenses", "code_categorie") else "'' AS code_categorie"
    depenses = _fetchall(
        conn,
        f"""
        SELECT id_depense, date_depense, montant, categorie, {code_categorie_expr}, rapproche
        FROM depenses
        WHERE substr(COALESCE(date_depense, ''), 1, 4) = ?
        """,
        (str(annee),),
    )
    depenses_prouvees = 0
    depenses_a_verifier = 0
    for depense in depenses:
        categorie = _texte(depense.get("code_categorie")) or _texte(depense.get("categorie"))
        if categorie and _safe_int(depense.get("montant")) != 0:
            depenses_prouvees += 1
        else:
            depenses_a_verifier += 1
    rapprochements_a_verifier = _scalar(
        conn,
        """
        SELECT COUNT(*) FROM rapprochements
        WHERE statut IN ('rapprochement_propose', 'rapproche_partiel', 'ecart_a_verifier')
        """,
    )
    exercices_annee = _scalar(
        conn,
        """
        SELECT COUNT(*) FROM exercices_comptables
        WHERE COALESCE(archive, 0) = 0
          AND date_debut <= ?
          AND date_fin >= ?
        """,
        (f"{annee}-12-31", f"{annee}-01-01"),
    )
    _ajouter_signal(module, STATUT_PROUVE, "Categories comptables actives", categories, "Referentiel comptable disponible.", "categories_comptables")
    _ajouter_signal(module, STATUT_PROUVE, f"Depenses qualifiees {annee}", depenses_prouvees, "Depenses avec montant et categorie.", "depenses")
    _ajouter_signal(module, STATUT_A_VERIFIER, f"Depenses a qualifier {annee}", depenses_a_verifier, "Depenses sans categorie robuste ou montant nul.", "depenses")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Rapprochements en attente", rapprochements_a_verifier, "Rapprochements proposes, partiels ou en ecart.", "rapprochements")
    if exercices_annee == 0:
        _ajouter_signal(module, STATUT_MANQUANT, f"Exercice {annee} absent", 1, "Aucun exercice comptable ne couvre l'annee filtree.", "exercices_comptables")
    return _finaliser_module(module)

def _module_fiscalite(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "fiscalite",
        "Fiscalite",
        "bi-journal-text",
        "Preparation fiscale uniquement : regimes, associes et amortissements presents, sans decision automatique.",
        [
            {"label": "Hub fiscal", "endpoint": "fiscal.fiscal_hub", "params": {}},
            {"label": "Preparation", "endpoint": "fiscal.fiscal_preparation", "params": {"annee": annee}},
            {"label": "Societes", "endpoint": "societes.societes_liste", "params": {}},
        ],
    )
    societes = _fetchall(
        conn,
        f"""
        SELECT id_societe, nom_societe, forme_juridique,
               regime_fiscal, regime_fiscal_2026
        FROM societes s
        WHERE {_actif_where(conn, "s", "societes")}
        """,
    )
    regime_prouve = 0
    regime_a_verifier = 0
    regime_manquant = 0
    associes_manquants = 0
    amortissements_a_verifier = 0
    for societe in societes:
        regime_2026 = _texte(societe.get("regime_fiscal_2026"))
        regime_legacy = _texte(societe.get("regime_fiscal"))
        if regime_2026:
            regime_prouve += 1
        elif regime_legacy:
            regime_a_verifier += 1
        else:
            regime_manquant += 1
        forme = _texte(societe.get("forme_juridique")).lower()
        regime = (regime_2026 or regime_legacy).lower()
        if "sci" in forme and ("2072" in regime or "2065" in regime or regime.endswith("-ir") or regime.endswith("-is")):
            nb_associes = _scalar(
                conn,
                "SELECT COUNT(*) FROM associes WHERE id_societe = ? AND COALESCE(date_sortie, '') = ''",
                (societe.get("id_societe"),),
            )
            if nb_associes == 0:
                associes_manquants += 1
        if "bic" in regime or "lmnp" in regime or "lmp" in regime:
            nb_amort = _scalar(
                conn,
                """
                SELECT COUNT(*)
                FROM amortissements a
                JOIN biens b ON b.id_bien = a.id_bien
                WHERE b.id_societe = ?
                """,
                (societe.get("id_societe"),),
            )
            if nb_amort == 0:
                amortissements_a_verifier += 1
    _ajouter_signal(module, STATUT_PROUVE, "Regimes fiscaux 2026 renseignes", regime_prouve, "Regime fiscal 2026 present sur la societe.", "societes.regime_fiscal_2026")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Regimes fiscaux historiques", regime_a_verifier, "Seul le champ historique est renseigne : a confirmer pour 2026.", "societes.regime_fiscal")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Amortissements a verifier", amortissements_a_verifier, "Regime BIC/LMNP/LMP sans amortissement rattache observe.", "amortissements")
    _ajouter_signal(module, STATUT_MANQUANT, "Regimes fiscaux absents", regime_manquant, "Aucun regime fiscal exploitable saisi.", "societes")
    _ajouter_signal(module, STATUT_MANQUANT, "Associes SCI absents", associes_manquants, "SCI declaree sans associe actif observe.", "associes")
    module["note_limite"] = "Preparation fiscale seulement : aucun choix de regime ni conclusion declarative n'est automatise."
    return _finaliser_module(module)

def _module_gestion_deleguee(conn, annee: int) -> dict[str, Any]:
    module = _module(
        "gestion_deleguee",
        "Gestion deleguee",
        "bi-person-badge",
        "Biens delegues, gestionnaires, versements et quittances importees.",
        [
            {"label": "Gestionnaires", "endpoint": "gestionnaires.gestionnaires_liste", "params": {}},
            {"label": "Flux", "endpoint": "flux.flux_liste", "params": {}},
            {"label": "Cockpit compta", "endpoint": "comptabilite.cockpit_pre_comptabilite_hub", "params": {"annee": annee}},
        ],
    )
    biens = _fetchall(
        conn,
        f"""
        SELECT id_bien, adresse_complete, gestion_deleguee,
               gestionnaire_nom
        FROM biens b
        WHERE {_actif_where(conn, "b", "biens")}
          AND COALESCE(gestion_deleguee, 0) = 1
        """,
    )
    gestionnaires_ref = _scalar(conn, "SELECT COUNT(*) FROM gestionnaires WHERE COALESCE(statut, 'Actif') = 'Actif'")
    prouves = 0
    a_verifier = 0
    manquants = 0
    for bien in biens:
        nb_versements = _scalar(
            conn,
            """
            SELECT COUNT(*) FROM versements_gestionnaire
            WHERE id_bien = ?
              AND substr(COALESCE(date_versement, ''), 1, 4) = ?
            """,
            (bien.get("id_bien"), str(annee)),
        )
        nb_quittances = _scalar(
            conn,
            """
            SELECT COUNT(*) FROM quittances_importees
            WHERE id_bien = ?
              AND substr(COALESCE(mois_couvert, ''), 1, 4) = ?
            """,
            (bien.get("id_bien"), str(annee)),
        )
        if nb_versements == 0 and nb_quittances == 0:
            manquants += 1
        elif not _texte(bien.get("gestionnaire_nom")) and gestionnaires_ref == 0:
            a_verifier += 1
        else:
            prouves += 1
    _ajouter_signal(module, STATUT_PROUVE, f"Biens delegues suivis {annee}", prouves, "Bien delegue avec gestionnaire ou flux/quittance observe.", "biens + versements/quittances")
    _ajouter_signal(module, STATUT_PROUVE, "Gestionnaires actifs", gestionnaires_ref, "Referentiel gestionnaires actif.", "gestionnaires")
    _ajouter_signal(module, STATUT_A_VERIFIER, "Biens delegues partiels", a_verifier, "Flux present mais gestionnaire a consolider.", "biens.gestionnaire_nom + gestionnaires")
    _ajouter_signal(module, STATUT_MANQUANT, f"Biens delegues sans preuve {annee}", manquants, "Aucun versement gestionnaire ni quittance importee sur l'annee.", "versements_gestionnaire + quittances_importees")
    if not biens:
        _ajouter_signal(module, STATUT_A_VERIFIER, "Perimetre delegue non declare", 1, "Aucun bien en gestion deleguee : verifier si ce module est hors scope ou non saisi.", "biens.gestion_deleguee")
    return _finaliser_module(module)

def _totaux(modules: list[dict[str, Any]]) -> dict[str, int]:
    total = {statut: 0 for statut in STATUTS_COUVERTURE}
    for module in modules:
        for statut in STATUTS_COUVERTURE:
            total[statut] += _safe_int((module.get("compteurs") or {}).get(statut))
    total["total"] = sum(total.values())
    return total

def _mode_suivi_reference(conn, id_societe: str | None = None, mode_suivi: Any = None) -> str:
    def _valeur(row: Any, cle: str) -> Any:
        if row is None:
            return None
        try:
            return row[cle]
        except Exception:
            return row[0]

    if mode_suivi:
        try:
            from db.core import normaliser_mode_suivi

            return normaliser_mode_suivi(mode_suivi)
        except Exception:
            return "suivi_complet"

    if id_societe:
        row = conn.execute(
            "SELECT mode_suivi_defaut FROM societes WHERE id_societe = ?",
            (id_societe,),
        ).fetchone()
        if row:
            try:
                from db.core import normaliser_mode_suivi

                return normaliser_mode_suivi(_valeur(row, "mode_suivi_defaut"))
            except Exception:
                return "suivi_complet"

    rows = conn.execute(
        "SELECT DISTINCT COALESCE(mode_suivi_defaut, 'suivi_complet') AS mode_suivi "
        "FROM societes WHERE COALESCE(archive,0)=0"
    ).fetchall()
    modes = {_valeur(r, "mode_suivi") for r in rows if _valeur(r, "mode_suivi")}
    if len(modes) == 1:
        try:
            from db.core import normaliser_mode_suivi

            return normaliser_mode_suivi(next(iter(modes)))
        except Exception:
            return "suivi_complet"
    return "suivi_complet"

def construire_cockpit_couverture_reelle(
    conn,
    annee: int | None = None,
    id_societe: str | None = None,
    mode_suivi: Any = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    plancher = annee_plancher(conn)
    annee_reference = _safe_int(annee) or max(plancher, date.today().year)
    if annee_reference < plancher:
        annee_reference = plancher

    mode_suivi_ref = _mode_suivi_reference(conn, id_societe=id_societe, mode_suivi=mode_suivi)
    diag_bascule = construire_diagnostic_bascule(conn)
    modules = [
        _module_patrimoine(conn, diag_bascule),
        _module_baux(conn, annee_reference),
        _module_locataires(conn),
        _module_documents(conn, diag_bascule),
        _module_flux(conn, annee_reference),
        _module_banque(conn, annee_reference),
        _module_comptabilite(conn, annee_reference),
        _module_fiscalite(conn, annee_reference),
        _module_gestion_deleguee(conn, annee_reference),
    ]
    modules_autorises = modules_couverture_pour_mode_suivi(mode_suivi_ref)
    if modules_autorises is not None:
        modules = [m for m in modules if m.get("code") in modules_autorises]
    totaux = _totaux(modules)
    if totaux[STATUT_MANQUANT] > 0:
        statut_global = STATUT_MANQUANT
    elif totaux[STATUT_A_VERIFIER] > 0:
        statut_global = STATUT_A_VERIFIER
    else:
        statut_global = STATUT_PROUVE

    if diag_bascule.get("depart"):
        statut_global = STATUT_MANQUANT

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    return {
        "generated_at": generated_at,
        "annee_reference": annee_reference,
        "mode_suivi": mode_suivi_ref,
        "modules_reduits_par_mode": modules_autorises is not None,
        "statut_global": statut_global,
        "totaux": totaux,
        "modules": modules,
        "source_bascule_score": None if diag_bascule.get("depart") else diag_bascule.get("score_global"),
        "limites": [
            "Lecture seule : le cockpit n'ecrit pas dans la base et ne corrige aucune donnee.",
            "Les compteurs additionnent les enregistrements ou points de preuve controles ; ils ne valent pas audit fiscal.",
            "Fiscalite : preparation uniquement, sans choix automatique de regime ni conclusion declarative.",
            "Une fonction peut etre disponible meme si les donnees du module restent a verifier ou manquantes.",
        ],
    }
