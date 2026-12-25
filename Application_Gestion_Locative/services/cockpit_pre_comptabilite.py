"""Documentation retirée de la version publique."""
from __future__ import annotations

from db.core import fetchall, fetchone
from db.plancher import annee_plancher
from db.rapprochement_loyers import loyers_confirmes_par_un_virement
from services.comptes_exercices import lire_socle_entite
from services.regles_pre_comptabilite import annoter_mouvements_avec_suggestions

try:
    from services.alimentation_pre_comptabilite import diagnostiquer_alimentation_bancaire as _diagnostiquer_alimentation_bancaire
except Exception:  # pragma: no cover - integration defensive tant que P6.03a arrive par etapes
    _diagnostiquer_alimentation_bancaire = None

def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    try:
        return dict(row)
    except Exception:
        return row

def _safe_int(value) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0

def _periode_exercice(socle: dict | None, annee: int, id_exercice: str | None = None) -> dict:
    exercices = list((socle or {}).get("exercices") or [])
    if id_exercice:
        for exercice in exercices:
            e = _row_to_dict(exercice) or {}
            if e.get("id_exercice") == id_exercice:
                return e
    for exercice in exercices:
        e = _row_to_dict(exercice) or {}
        if (e.get("date_debut") or "") <= f"{annee}-12-31" and (e.get("date_fin") or "") >= f"{annee}-01-01":
            return e
    return {}

def _accord_nombre(n, singulier: str, pluriel: str) -> str:
    """Documentation retirée de la version publique."""
    n = _safe_int(n)
    return (singulier if n < 2 else pluriel).format(n=n)

def _fetch_scalar(sql: str, params: tuple = ()) -> int:
    try:
        row = fetchone(sql, params)
    except Exception:
        row = None
    if not row:
        return 0
    try:
        return _safe_int(row[0])
    except Exception:
        d = _row_to_dict(row) or {}
        return _safe_int(next(iter(d.values()), 0))

def _statut_flux_case() -> str:
    return (
        "(COALESCE(f.rapproche, 0) = 1 OR EXISTS ("
        " SELECT 1 FROM rapprochements r"
        " WHERE (r.type_flux IN ('flux_financier', 'flux_loyer') AND r.id_flux = f.id_transaction)"
        "    OR (r.type_origine = 'flux_loyer_attendu' AND r.id_origine = f.id_transaction)"
        "))"
    )

def _compteurs_flux(id_societe: str, annee: int) -> dict:
    annee_str = f"{annee:04d}"
    sql_base = """
        FROM flux_financiers f
        LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
        LEFT JOIN biens b ON loc.id_bien_affecte = b.id_bien
        WHERE b.id_societe = ?
          AND substr(f.mois_facturation, 1, 4) = ?
          AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
          AND (f.archive = 0 OR f.archive IS NULL)
    """
    params = (id_societe, annee_str, annee_plancher())
    total = _fetch_scalar("SELECT COUNT(*) " + sql_base, params)
    encaisses = _fetch_scalar(
        "SELECT COUNT(*) " + sql_base + " AND COALESCE(f.total_encaisse_reel, 0) > 0",
        params,
    )

    a_rapprocher = [r["id_transaction"] for r in fetchall(
        "SELECT f.id_transaction " + sql_base + f" AND COALESCE(f.total_encaisse_reel, 0) > 0 AND NOT {_statut_flux_case()}",
        params,
    )]
    non_rapproches = len(a_rapprocher) - len(loyers_confirmes_par_un_virement(a_rapprocher))
    montant_encaisse = _fetch_scalar(
        "SELECT COALESCE(SUM(f.total_encaisse_reel), 0) " + sql_base,
        params,
    )
    return {
        "total": total,
        "encaisses": encaisses,
        "rapproches": max(0, encaisses - non_rapproches),
        "non_rapproches": non_rapproches,
        "montant_encaisse_centimes": montant_encaisse,
    }

def _mouvements_prioritaires(id_societe: str, annee: int, limite: int = 10) -> list[dict]:
    annee_str = f"{annee:04d}"
    try:
        rows = fetchall(
            f"""
            SELECT f.id_transaction, f.mois_facturation, f.total_appele,
                   f.total_encaisse_reel, f.statut_paiement,
                   loc.identite_complete AS locataire_nom,
                   b.id_bien, b.adresse_complete AS bien_adresse
            FROM flux_financiers f
            LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
            LEFT JOIN biens b ON loc.id_bien_affecte = b.id_bien
            WHERE b.id_societe = ?
              AND substr(f.mois_facturation, 1, 4) = ?
              AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
              AND COALESCE(f.total_encaisse_reel, 0) > 0
              AND (f.archive = 0 OR f.archive IS NULL)
              AND NOT {_statut_flux_case()}
            ORDER BY f.mois_facturation, f.id_transaction
            """,
            (id_societe, annee_str, annee_plancher()),
        ) or []
    except Exception:
        rows = []
    lignes = [_row_to_dict(r) or {} for r in rows]
    confirmes = loyers_confirmes_par_un_virement(d.get("id_transaction") for d in lignes)
    lignes = [d for d in lignes if d.get("id_transaction") not in confirmes][:int(limite)]
    return [
        {
            "id_transaction": d.get("id_transaction") or "",
            "mois_facturation": d.get("mois_facturation") or "",
            "locataire": (d.get("locataire_nom") or "").strip(),
            "id_bien": d.get("id_bien") or "",
            "bien": (d.get("bien_adresse") or "").strip(),
            "total_appele": _safe_int(d.get("total_appele")),
            "total_encaisse_reel": _safe_int(d.get("total_encaisse_reel")),
            "statut_paiement": d.get("statut_paiement") or "",
        }
        for d in lignes
    ]

def _compteurs_documents(id_societe: str, annee: int) -> dict:
    total = _fetch_scalar(
        """
        SELECT COUNT(DISTINCT id_document)
        FROM (
            SELECT d.id_document
            FROM documents d
            LEFT JOIN biens b ON d.type_entite = 'bien' AND d.id_entite = b.id_bien
            LEFT JOIN locataires loc ON d.type_entite = 'locataire' AND d.id_entite = loc.id_locataire
            LEFT JOIN biens bloc ON loc.id_bien_affecte = bloc.id_bien
            WHERE COALESCE(d.archive, 0) = 0
              AND (b.id_societe = ? OR bloc.id_societe = ? OR (d.type_entite = 'societe' AND d.id_entite = ?))
              AND (
                    d.annee_document = ?
                 OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
              )
            UNION
            SELECT d.id_document
            FROM documents d
            JOIN document_biens db ON db.id_document = d.id_document
            JOIN biens b ON b.id_bien = db.id_bien
            WHERE COALESCE(d.archive, 0) = 0
              AND b.id_societe = ?
              AND (
                    d.annee_document = ?
                 OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
              )
        ) x
        """,
        (id_societe, id_societe, id_societe, annee, f"{annee:04d}", id_societe, annee, f"{annee:04d}"),
    )
    avec_montant = _fetch_scalar(
        """
        SELECT COUNT(DISTINCT id_document)
        FROM (
            SELECT d.id_document
            FROM documents d
            LEFT JOIN biens b ON d.type_entite = 'bien' AND d.id_entite = b.id_bien
            LEFT JOIN locataires loc ON d.type_entite = 'locataire' AND d.id_entite = loc.id_locataire
            LEFT JOIN biens bloc ON loc.id_bien_affecte = bloc.id_bien
            WHERE COALESCE(d.archive, 0) = 0
              AND COALESCE(d.montant_cents, 0) > 0
              AND (b.id_societe = ? OR bloc.id_societe = ? OR (d.type_entite = 'societe' AND d.id_entite = ?))
              AND (
                    d.annee_document = ?
                 OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
              )
            UNION
            SELECT d.id_document
            FROM documents d
            JOIN document_biens db ON db.id_document = d.id_document
            JOIN biens b ON b.id_bien = db.id_bien
            WHERE COALESCE(d.archive, 0) = 0
              AND COALESCE(d.montant_cents, 0) > 0
              AND b.id_societe = ?
              AND (
                    d.annee_document = ?
                 OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
              )
        ) x
        """,
        (id_societe, id_societe, id_societe, annee, f"{annee:04d}", id_societe, annee, f"{annee:04d}"),
    )
    return {"total": total, "avec_montant": avec_montant}

def _documents_sans_mouvement(id_societe: str, annee: int, limite: int = 10) -> list[dict]:
    try:
        rows = fetchall(
            """
            SELECT DISTINCT d.id_document, d.type_document, d.nom_fichier,
                   d.date_emission, d.montant_cents, d.statut,
                   COALESCE(b.id_bien, bloc.id_bien, bnn.id_bien, '') AS id_bien
            FROM documents d
            LEFT JOIN biens b ON d.type_entite = 'bien' AND d.id_entite = b.id_bien
            LEFT JOIN locataires loc ON d.type_entite = 'locataire' AND d.id_entite = loc.id_locataire
            LEFT JOIN biens bloc ON loc.id_bien_affecte = bloc.id_bien
            LEFT JOIN document_biens db ON db.id_document = d.id_document
            LEFT JOIN biens bnn ON bnn.id_bien = db.id_bien
            WHERE COALESCE(d.archive, 0) = 0
              AND COALESCE(d.montant_cents, 0) > 0
              AND (b.id_societe = ? OR bloc.id_societe = ? OR bnn.id_societe = ? OR (d.type_entite = 'societe' AND d.id_entite = ?))
              AND (
                    d.annee_document = ?
                 OR (COALESCE(d.annee_document, 0) = 0 AND substr(COALESCE(d.date_emission, ''), 1, 4) = ?)
              )
              AND NOT EXISTS (
                  SELECT 1 FROM rapprochements r
                  WHERE r.type_origine = 'document'
                    AND r.id_origine = d.id_document
              )
            ORDER BY COALESCE(d.date_emission, '') DESC, d.id_document
            LIMIT ?
            """,
            (id_societe, id_societe, id_societe, id_societe, annee, f"{annee:04d}", int(limite)),
        ) or []
    except Exception:
        rows = []
    return [
        {
            "id_document": d.get("id_document") or "",
            "type_document": d.get("type_document") or "",
            "libelle": (d.get("nom_fichier") or d.get("id_document") or "").strip(),
            "date_emission": d.get("date_emission") or "",
            "montant_centimes": _safe_int(d.get("montant_cents")),
            "statut": d.get("statut") or "",
            "id_bien": d.get("id_bien") or "",
        }
        for d in (_row_to_dict(r) or {} for r in rows)
    ]

def _compteurs_depenses(id_societe: str, annee: int) -> dict:
    params = (id_societe, f"{annee:04d}", annee_plancher())
    sql_base = """
        FROM depenses d
        WHERE d.id_societe = ?
          AND substr(d.date_depense, 1, 4) = ?
          AND CAST(substr(d.date_depense, 1, 4) AS INTEGER) >= ?
          AND (d.archive = 0 OR d.archive IS NULL)
    """
    return {
        "total": _fetch_scalar("SELECT COUNT(*) " + sql_base, params),
        "montant_centimes": _fetch_scalar("SELECT COALESCE(SUM(d.montant), 0) " + sql_base, params),
    }

def _compteurs_regularisations(id_societe: str, annee: int) -> dict:
    params = (id_societe, annee_plancher(), annee)
    sql_base = """
        FROM regularisations_charges r
        LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire
        LEFT JOIN biens b ON loc.id_bien_affecte = b.id_bien
        WHERE b.id_societe = ?
          AND r.annee >= ?
          AND r.annee = ?
          AND (r.archive = 0 OR r.archive IS NULL)
    """
    total = _fetch_scalar("SELECT COUNT(*) " + sql_base, params)
    a_rapprocher = _fetch_scalar(
        "SELECT COUNT(*) "
        + sql_base
        + " AND COALESCE(r.statut_rapprochement, 'non_rapproche') NOT IN ('rapproche_total', 'ignore')",
        params,
    )
    return {"total": total, "a_rapprocher": a_rapprocher}

def _compteurs_releve_bancaire(id_societe: str, annee: int) -> dict:
    params = (id_societe, f"{annee:04d}")
    sql_base = """
        FROM releve_bancaire rb
        WHERE COALESCE(rb.id_societe, '') = ?
          AND substr(COALESCE(rb.date_operation, ''), 1, 4) = ?
    """
    total = _fetch_scalar("SELECT COUNT(*) " + sql_base, params)
    rapproches = _fetch_scalar(
        "SELECT COUNT(*) " + sql_base + " AND rb.statut LIKE 'Rapproch%'",
        params,
    )
    return {
        "total": total,
        "rapproches": rapproches,
        "non_rapproches": max(0, total - rapproches),
        "statut": "hors_scope",
        "note": "Information indicative : ces lignes ne sont pas encore rattachées à un compte bancaire de la société.",
    }

def _colonnes_table(nom_table: str) -> set[str]:
    try:
        rows = fetchall(f"PRAGMA table_info({nom_table})") or []
    except Exception:
        rows = []
    colonnes = set()
    for row in rows:
        d = _row_to_dict(row) or {}
        nom = d.get("name")
        if not nom:
            try:
                nom = row[1]
            except Exception:
                nom = ""
        if nom:
            colonnes.add(str(nom))
    return colonnes

def _normaliser_mouvement_alimentation(item: dict) -> dict:
    d = _row_to_dict(item) or {}
    motifs = d.get("motifs") or d.get("anomalies") or []
    if isinstance(motifs, str):
        motifs = [motifs]
    statut = d.get("statut") or ("a_verifier" if motifs else "pret")
    return {
        "id_ligne": d.get("id_ligne") or d.get("id_mouvement") or d.get("id") or "",
        "date_operation": d.get("date_operation") or d.get("date") or "",
        "libelle": (d.get("libelle") or d.get("description") or "").strip(),
        "montant_centimes": _safe_int(d.get("montant_centimes", d.get("montant"))),
        "id_compte": d.get("id_compte") or "",
        "id_exercice": d.get("id_exercice") or "",
        "statut": statut if statut in {"pret", "a_verifier", "manquant", "a_arbitrer"} else "a_verifier",
        "motifs": [str(m) for m in motifs if m],
    }

def _normaliser_alimentation(raw: dict | None, disponible: bool = True) -> dict:
    raw = _row_to_dict(raw) or {}
    compteurs = _row_to_dict(raw.get("compteurs")) or raw
    mouvements = raw.get("mouvements_a_verifier") or raw.get("mouvements_prioritaires") or []
    sans_compte = _safe_int(compteurs.get("sans_compte"))
    sans_exercice = _safe_int(compteurs.get("sans_exercice"))
    incoherences = _safe_int(compteurs.get("incoherences"))
    return {
        "disponible": disponible,
        "total_mouvements": _safe_int(compteurs.get("total_mouvements", compteurs.get("total"))),
        "rattaches_compte_exercice": _safe_int(
            compteurs.get("rattaches_compte_exercice", compteurs.get("rattaches"))
        ),
        "rattaches_compte": _safe_int(compteurs.get("rattaches_compte")),
        "rattaches_exercice": _safe_int(compteurs.get("rattaches_exercice")),
        "sans_compte": sans_compte,
        "sans_exercice": sans_exercice,
        "incoherences": incoherences,
        "a_verifier": sans_compte + sans_exercice + incoherences,
        "mouvements_a_verifier": [
            _normaliser_mouvement_alimentation(m) for m in mouvements
        ],
    }

def _diagnostic_alimentation_fallback(
    id_societe: str,
    annee: int,
    id_exercice: str | None = None,
    limite: int = 10,
) -> dict:
    colonnes = _colonnes_table("releve_bancaire")
    if not {"id_compte", "id_exercice"}.issubset(colonnes):
        releve = _compteurs_releve_bancaire(id_societe, annee)
        return _normaliser_alimentation({"total_mouvements": releve["total"]}, disponible=False)

    condition_periode = "substr(COALESCE(rb.date_operation, ''), 1, 4) = ?"
    params_periode: tuple = (f"{annee:04d}",)
    if id_exercice:
        exercice = fetchone(
            """
            SELECT date_debut, date_fin
            FROM exercices_comptables
            WHERE id_exercice = ? AND id_societe = ?
            """,
            (id_exercice, id_societe),
        )
        exercice = _row_to_dict(exercice) or {}
        if exercice:
            condition_periode = (
                "COALESCE(rb.date_operation, '') >= ? "
                "AND COALESCE(rb.date_operation, '') <= ?"
            )
            params_periode = (exercice.get("date_debut") or "", exercice.get("date_fin") or "")

    try:
        rows = fetchall(
            f"""
            SELECT rb.id_ligne, rb.date_operation, rb.libelle, rb.montant,
                   COALESCE(rb.id_compte, '') AS id_compte,
                   COALESCE(rb.id_exercice, '') AS id_exercice,
                   cb.id_societe AS compte_societe,
                   ec.id_societe AS exercice_societe,
                   ec.date_debut AS exercice_debut,
                   ec.date_fin AS exercice_fin
            FROM releve_bancaire rb
            LEFT JOIN comptes_bancaires cb ON cb.id_compte = rb.id_compte
            LEFT JOIN exercices_comptables ec ON ec.id_exercice = rb.id_exercice
            WHERE COALESCE(rb.id_societe, '') = ?
              AND {condition_periode}
            ORDER BY COALESCE(rb.date_operation, ''), rb.id_ligne
            """,
            (id_societe, *params_periode),
        ) or []
    except Exception:
        rows = []

    total = rattaches_compte = rattaches_exercice = rattaches_complets = 0
    sans_compte = sans_exercice = incoherences = 0
    mouvements_a_verifier = []
    for row in rows:
        d = _row_to_dict(row) or {}
        total += 1
        motifs = []
        id_compte = d.get("id_compte") or ""
        id_exercice = d.get("id_exercice") or ""
        if id_compte:
            rattaches_compte += 1
            if d.get("compte_societe") != id_societe:
                motifs.append("compte_hors_entite")
        else:
            sans_compte += 1
            motifs.append("sans_compte")
        if id_exercice:
            rattaches_exercice += 1
            if d.get("exercice_societe") != id_societe:
                motifs.append("exercice_hors_entite")
            elif not ((d.get("exercice_debut") or "") <= (d.get("date_operation") or "") <= (d.get("exercice_fin") or "")):
                motifs.append("date_hors_exercice")
        else:
            sans_exercice += 1
            motifs.append("sans_exercice")
        if any(m not in {"sans_compte", "sans_exercice"} for m in motifs):
            incoherences += 1
        if not motifs and id_compte and id_exercice:
            rattaches_complets += 1
        if motifs and len(mouvements_a_verifier) < int(limite):
            mouvements_a_verifier.append({
                "id_ligne": d.get("id_ligne"),
                "date_operation": d.get("date_operation"),
                "libelle": d.get("libelle"),
                "montant": d.get("montant"),
                "id_compte": id_compte,
                "id_exercice": id_exercice,
                "statut": "a_verifier",
                "motifs": motifs,
            })

    return _normaliser_alimentation({
        "total_mouvements": total,
        "rattaches_compte_exercice": rattaches_complets,
        "rattaches_compte": rattaches_compte,
        "rattaches_exercice": rattaches_exercice,
        "sans_compte": sans_compte,
        "sans_exercice": sans_exercice,
        "incoherences": incoherences,
        "mouvements_a_verifier": mouvements_a_verifier,
    })

def _diagnostic_alimentation_bancaire(
    id_societe: str,
    annee: int,
    id_exercice: str | None = None,
) -> dict:
    if _diagnostiquer_alimentation_bancaire:
        try:
            return _normaliser_alimentation(_diagnostiquer_alimentation_bancaire(id_societe, annee, id_exercice))
        except TypeError:
            try:
                return _normaliser_alimentation(
                    _diagnostiquer_alimentation_bancaire(
                        id_societe=id_societe,
                        annee=annee,
                        id_exercice=id_exercice,
                    )
                )
            except Exception:
                import logging as _log_12d  # noqa: PLC0415
                _log_12d.error("Exception avalee silencieusement (services/cockpit_pre_comptabilite.py:_diagnostic_alimentation_bancaire) — dette 12d", exc_info=True)
                pass
        except Exception:
            import logging as _log_12d  # noqa: PLC0415
            _log_12d.error("Exception avalee silencieusement (services/cockpit_pre_comptabilite.py:_diagnostic_alimentation_bancaire) — dette 12d", exc_info=True)
            pass
    return _diagnostic_alimentation_fallback(id_societe, annee, id_exercice)

def _construire_actions(socle: dict | None, exercice: dict, compteurs: dict) -> list[dict]:
    actions = []
    comptes = list((socle or {}).get("comptes") or [])
    exercices = list((socle or {}).get("exercices") or [])
    if not comptes:
        actions.append({
            "statut": "manquant",
            "titre": "Compte bancaire manquant",
            "detail": "Ajoutez au moins un compte bancaire dans Comptes et exercices.",
            "url_key": "socle",
        })
    elif not any(_safe_int((_row_to_dict(c) or {}).get("actif")) == 1 for c in comptes):
        actions.append({
            "statut": "a_verifier",
            "titre": "Aucun compte bancaire actif",
            "detail": "Les comptes existent, mais aucun n'est actif pour cette société.",
            "url_key": "socle",
        })
    if not exercices:
        actions.append({
            "statut": "manquant",
            "titre": "Exercice comptable manquant",
            "detail": "Créez l'exercice comptable dans Comptes et exercices.",
            "url_key": "socle",
        })
    elif not exercice:
        actions.append({
            "statut": "manquant",
            "titre": "Aucun exercice ne couvre l'année choisie",
            "detail": "Choisissez ou créez un exercice qui couvre cette période.",
            "url_key": "socle",
        })
    elif (exercice.get("statut") or "") == "a_verifier":
        actions.append({
            "statut": "a_arbitrer",
            "titre": "Exercice à vérifier",
            "detail": (
                "L'exercice choisi est encore « à vérifier » : passez-le à « ouvert » "
                "avec « Mettre à jour » dans Comptes et exercices."
            ),
            "url_key": "socle",
        })
    if compteurs["flux"]["non_rapproches"] > 0:
        actions.append({
            "statut": "a_verifier",
            "titre": "Loyers encaissés non rapprochés",

            "detail": _accord_nombre(
                compteurs["flux"]["non_rapproches"],
                "{n} loyer encaissé reste à rapprocher.",
                "{n} loyers encaissés restent à rapprocher.",
            ),
            "url_key": "rapprochements",
        })
    if compteurs["regularisations"]["a_rapprocher"] > 0:
        actions.append({
            "statut": "a_verifier",
            "titre": "Régularisations à rapprocher",
            "detail": _accord_nombre(
                compteurs["regularisations"]["a_rapprocher"],
                "{n} régularisation reste à contrôler.",
                "{n} régularisations restent à contrôler.",
            ),
            "url_key": "alertes",
        })
    if compteurs["alimentation_bancaire"]["a_verifier"] > 0:
        actions.append({
            "statut": "a_verifier",
            "titre": "Mouvements bancaires à rattacher",
            "detail": (
                f"{compteurs['alimentation_bancaire']['sans_compte']} sans compte, "
                f"{compteurs['alimentation_bancaire']['sans_exercice']} sans exercice."
            ),
            "url_key": "alimentation",
        })
    if compteurs["documents"]["total"] == 0:
        actions.append({
            "statut": "manquant",
            "titre": "Aucun justificatif",
            "detail": "Aucun document n'est rattaché à cette société pour l'année choisie.",
            "url_key": "documents",
        })
    if not actions:
        actions.append({
            "statut": "pret",
            "titre": "Rien de prioritaire",
            "detail": "Les contrôles disponibles ne signalent aucun manque prioritaire.",
            "url_key": "",
        })
    return actions

def _statut_global(actions: list[dict]) -> str:
    statuts = {a.get("statut") for a in actions}
    if "manquant" in statuts:
        return "manquant"
    if "a_arbitrer" in statuts:
        return "a_arbitrer"
    if "a_verifier" in statuts:
        return "a_verifier"
    return "pret"

def construire_cockpit_entite(
    id_societe: str,
    annee: int,
    id_exercice: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    if annee is None or annee < annee_plancher():
        annee = annee_plancher()

    socle = lire_socle_entite(id_societe)
    exercice = _periode_exercice(socle, annee, id_exercice)
    compteurs = {
        "flux": _compteurs_flux(id_societe, annee),
        "documents": _compteurs_documents(id_societe, annee),
        "depenses": _compteurs_depenses(id_societe, annee),
        "regularisations": _compteurs_regularisations(id_societe, annee),
        "releve_bancaire": _compteurs_releve_bancaire(id_societe, annee),
        "alimentation_bancaire": _diagnostic_alimentation_bancaire(id_societe, annee, id_exercice),
    }
    actions = _construire_actions(socle, exercice, compteurs)
    mouvements_alimentation, suggestions_regles = annoter_mouvements_avec_suggestions(
        id_societe,
        compteurs["alimentation_bancaire"]["mouvements_a_verifier"],
    )
    return {
        "id_societe": id_societe,
        "annee": annee,
        "socle": socle,
        "exercice": exercice,
        "compteurs": compteurs,
        "statut_global": _statut_global(actions),
        "actions": actions,
        "mouvements_prioritaires": _mouvements_prioritaires(id_societe, annee),
        "mouvements_alimentation_a_verifier": mouvements_alimentation,
        "suggestions_regles": suggestions_regles,
        "documents_sans_mouvement": _documents_sans_mouvement(id_societe, annee),
        "notes_controle": [
            "Cette page ne passe aucune écriture comptable ni fiscale.",

        ],
    }
