"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import datetime

from db.core import fetchall, fetchone, get_db_context

def _safe_int(value) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

def _date_iso_valide(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return False
    return True

def _periode_depuis_annee(annee: int | str | None) -> tuple[str, str]:
    annee_int = _safe_int(annee) or datetime.now().year
    return f"{annee_int:04d}-01-01", f"{annee_int:04d}-12-31"

def _lire_compte(id_societe: str, id_compte: str) -> dict | None:
    if not id_societe or not id_compte:
        return None
    return fetchone(
        """
        SELECT id_compte, id_societe, libelle, actif, archive
        FROM comptes_bancaires
        WHERE id_compte = ?
        """,
        (id_compte,),
    )

def _lire_exercice(id_societe: str, id_exercice: str) -> dict | None:
    if not id_societe or not id_exercice:
        return None
    return fetchone(
        """
        SELECT id_exercice, id_societe, date_debut, date_fin, libelle, statut, archive
        FROM exercices_comptables
        WHERE id_exercice = ?
        """,
        (id_exercice,),
    )

def _periode_diagnostic(
    id_societe: str,
    annee: int | str | None,
    id_exercice: str | None,
) -> tuple[str, str, dict | None]:
    if id_exercice:
        exercice = _lire_exercice(id_societe, id_exercice)
        if exercice and exercice.get("id_societe") == id_societe:
            return exercice.get("date_debut") or "", exercice.get("date_fin") or "", exercice
        debut, fin = _periode_depuis_annee(annee)
        return debut, fin, exercice
    debut, fin = _periode_depuis_annee(annee)
    return debut, fin, None

def _compteurs_vides() -> dict:
    return {
        "total": 0,
        "total_mouvements": 0,
        "rattaches": 0,
        "rattaches_compte_exercice": 0,
        "rattaches_compte": 0,
        "rattaches_exercice": 0,
        "sans_compte": 0,
        "sans_exercice": 0,
        "incoherences": 0,
    }

def _diagnostic_vide(id_societe: str, id_exercice: str | None = None) -> dict:
    return {
        "id_societe": id_societe or "",
        "periode": {"debut": "", "fin": "", "id_exercice": id_exercice or ""},
        "compteurs": _compteurs_vides(),
        "montant_total_centimes": 0,
        "lignes_a_controler": [],
        "mouvements_a_verifier": [],
    }

def diagnostiquer_releves_bancaires(
    id_societe: str,
    annee: int | str | None = None,
    id_exercice: str | None = None,
    limite: int = 10,
) -> dict:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return _diagnostic_vide("", id_exercice)

    debut, fin, exercice = _periode_diagnostic(id_societe, annee, id_exercice)
    rows = fetchall(
        """
        SELECT rb.id_ligne, rb.date_operation, rb.libelle, rb.montant, rb.sens,
               rb.id_societe,
               COALESCE(rb.id_compte, '') AS id_compte,
               COALESCE(rb.id_exercice, '') AS id_exercice,
               rb.statut,
               cb.id_societe AS compte_societe,
               COALESCE(cb.archive, 0) AS compte_archive,
               ec.id_societe AS exercice_societe,
               ec.date_debut AS exercice_debut,
               ec.date_fin AS exercice_fin,
               COALESCE(ec.archive, 0) AS exercice_archive
        FROM releve_bancaire rb
        LEFT JOIN comptes_bancaires cb ON cb.id_compte = rb.id_compte
        LEFT JOIN exercices_comptables ec ON ec.id_exercice = rb.id_exercice
        WHERE COALESCE(rb.id_societe, '') = ?
          AND COALESCE(rb.date_operation, '') >= ?
          AND COALESCE(rb.date_operation, '') <= ?
        ORDER BY rb.date_operation, rb.id_ligne
        """,
        (id_societe, debut, fin),
    ) or []

    compteurs = _compteurs_vides()
    lignes_a_controler: list[dict] = []
    montant_total = 0
    limite = max(0, _safe_int(limite))

    for row in rows:
        id_compte = (row.get("id_compte") or "").strip()
        id_exercice_row = (row.get("id_exercice") or "").strip()
        date_operation = row.get("date_operation") or ""
        motifs: list[str] = []

        compteurs["total"] += 1
        compteurs["total_mouvements"] += 1
        montant_centimes = _safe_int(row.get("montant"))
        montant_total += montant_centimes

        if id_compte:
            compteurs["rattaches_compte"] += 1
            if not row.get("compte_societe"):
                motifs.append("compte_introuvable")
            elif row.get("compte_societe") != id_societe:
                motifs.append("compte_hors_entite")
            elif _safe_int(row.get("compte_archive")) == 1:
                motifs.append("compte_archive")
        else:
            compteurs["sans_compte"] += 1
            motifs.append("sans_compte")

        if id_exercice_row:
            compteurs["rattaches_exercice"] += 1
            if not row.get("exercice_societe"):
                motifs.append("exercice_introuvable")
            elif row.get("exercice_societe") != id_societe:
                motifs.append("exercice_hors_entite")
            elif _safe_int(row.get("exercice_archive")) == 1:
                motifs.append("exercice_archive")
            else:
                debut_exercice = row.get("exercice_debut") or ""
                fin_exercice = row.get("exercice_fin") or ""
                if not _date_iso_valide(date_operation):
                    motifs.append("date_operation_non_iso")
                elif date_operation < debut_exercice or date_operation > fin_exercice:
                    motifs.append("date_hors_exercice")
        else:
            compteurs["sans_exercice"] += 1
            motifs.append("sans_exercice")

        if any(m not in {"sans_compte", "sans_exercice"} for m in motifs):
            compteurs["incoherences"] += 1
        if not motifs and id_compte and id_exercice_row:
            compteurs["rattaches"] += 1
            compteurs["rattaches_compte_exercice"] += 1
        if motifs and len(lignes_a_controler) < limite:
            lignes_a_controler.append(
                {
                    "id_ligne": row.get("id_ligne") or "",
                    "date_operation": date_operation,
                    "libelle": row.get("libelle") or "",
                    "montant_centimes": montant_centimes,
                    "id_compte": id_compte,
                    "id_exercice": id_exercice_row,
                    "sans_compte": "sans_compte" in motifs,
                    "sans_exercice": "sans_exercice" in motifs,
                    "statut": "a_verifier",
                    "motifs": motifs,
                }
            )

    return {
        "id_societe": id_societe,
        "periode": {
            "debut": debut,
            "fin": fin,
            "id_exercice": (exercice or {}).get("id_exercice") or id_exercice or "",
        },
        "compteurs": compteurs,
        "montant_total_centimes": montant_total,
        "lignes_a_controler": lignes_a_controler,
        "mouvements_a_verifier": lignes_a_controler,
    }

def diagnostiquer_alimentation_bancaire(
    id_societe: str,
    annee: int | str | None = None,
    id_exercice: str | None = None,
    limite: int = 10,
) -> dict:
    """Documentation retirée de la version publique."""
    return diagnostiquer_releves_bancaires(id_societe, annee, id_exercice, limite)

def controler_rattachement_releve_candidat(
    id_societe: str,
    id_ligne: str,
    id_compte: str,
    id_exercice: str,
) -> dict:
    """Documentation retirée de la version publique."""
    erreurs: list[str] = []
    releve = fetchone(
        """
        SELECT id_ligne, id_societe, date_operation, montant, id_compte, id_exercice
        FROM releve_bancaire
        WHERE id_ligne = ?
        """,
        (id_ligne,),
    )
    compte = _lire_compte(id_societe, id_compte)
    exercice = _lire_exercice(id_societe, id_exercice)

    if not id_societe:
        erreurs.append("société non précisée")
    if not releve:
        erreurs.append("ligne de relevé introuvable")
    elif releve.get("id_societe") != id_societe:
        erreurs.append("ligne de relevé d'une autre société")

    if not compte:
        erreurs.append("compte bancaire introuvable")
    elif compte.get("id_societe") != id_societe:
        erreurs.append("compte bancaire d'une autre société")
    elif _safe_int(compte.get("archive")) == 1:
        erreurs.append("compte bancaire archivé")

    if not exercice:
        erreurs.append("exercice comptable introuvable")
    elif exercice.get("id_societe") != id_societe:
        erreurs.append("exercice comptable d'une autre société")
    elif _safe_int(exercice.get("archive")) == 1:
        erreurs.append("exercice comptable archivé")

    date_operation = (releve or {}).get("date_operation") or ""
    if releve and not _date_iso_valide(date_operation):
        erreurs.append("date de l'opération illisible")
    if releve and exercice and exercice.get("id_societe") == id_societe:
        debut = exercice.get("date_debut") or ""
        fin = exercice.get("date_fin") or ""
        if _date_iso_valide(date_operation) and (date_operation < debut or date_operation > fin):
            erreurs.append("date de l'opération hors de l'exercice choisi")

    return {
        "ok": not erreurs,
        "erreurs": erreurs,
        "id_societe": id_societe,
        "id_ligne": id_ligne,
        "id_compte": id_compte,
        "id_exercice": id_exercice,
        "montant_centimes": _safe_int((releve or {}).get("montant")),
    }

def rattacher_releve_bancaire_controle(
    id_societe: str,
    id_ligne: str,
    id_compte: str,
    id_exercice: str,
) -> dict:
    """Documentation retirée de la version publique."""
    resultat = controler_rattachement_releve_candidat(
        id_societe,
        id_ligne,
        id_compte,
        id_exercice,
    )
    if not resultat.get("ok"):
        resultat["modifie"] = False
        return resultat

    with get_db_context(commit=True) as conn:
        cur = conn.execute(
            """
            UPDATE releve_bancaire
            SET id_compte = ?, id_exercice = ?
            WHERE id_ligne = ? AND id_societe = ?
            """,
            (id_compte, id_exercice, id_ligne, id_societe),
        )
        if cur.rowcount != 1:
            raise ValueError("rattachement bancaire non applique")

    resultat["modifie"] = True
    return resultat
