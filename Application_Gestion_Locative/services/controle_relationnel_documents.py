"""Documentation retirée de la version publique."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import os
import unicodedata
from typing import Any

from db.core import BASE_DIR, UPLOAD_DIR, fetchall, fetchone
from db.documents import (
    get_documents_orphelins_bien_pour_locataire,
    get_documents_orphelins_locataire_pour_bien,
)

TYPES_LOCATAIRE = {
    "bail",
    "quittance_loyer",
    "etat_des_lieux_entree",
    "etat_des_lieux_sortie",
    "caution",
    "courrier_contentieux",
    "assurance_locataire",
    "attestation_assurance",
}

def construire_controle_relationnel_locataire(id_locataire: str) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    locataire = fetchone(
        """SELECT id_locataire, id_bien_affecte, statut_locataire,
                  date_entree_bail, date_expiration_bail
             FROM locataires
            WHERE id_locataire = ?""",
        (id_locataire,),
    )
    if not locataire:
        return _controle_vide()

    id_bien = (locataire.get("id_bien_affecte") or "").strip()
    bien = _charger_bien(id_bien) if id_bien else None

    direct_locataire = _docs_nn_locataire(id_locataire)
    direct_bien = _docs_nn_bien(id_bien) if id_bien else []
    legacy = _docs_legacy(id_locataire, id_bien)
    baux = _charger_baux(id_locataire)

    ids_loc = _ids(direct_locataire)
    ids_bien = _ids(direct_bien)

    indirect_locataire_par_bien = [
        _avec_deduction(d, "Document lie au bien courant, non lie directement au locataire.")
        for d in direct_bien
        if d["id_document"] not in ids_loc
    ]
    indirect_bien_par_locataire = [
        _avec_deduction(d, "Document lie au locataire courant, non lie directement au bien.")
        for d in direct_locataire
        if d["id_document"] not in ids_bien
    ]

    orphelins = _orphelins_utiles(id_locataire, id_bien, direct_locataire, direct_bien, legacy)
    tous_docs = _dedoublonner_docs(direct_locataire + direct_bien + legacy + orphelins)
    bail_metier = _rapprocher_bail_metier(baux, tous_docs)
    incoherences = _detecter_incoherences(id_locataire, id_bien, tous_docs, baux, bail_metier)

    groupes = [
        _groupe("direct_locataire", "Lies directement au locataire", direct_locataire),
        _groupe("direct_bien", "Lies directement au bien", direct_bien),
        _groupe("indirect_locataire_par_bien", "Indirects via le bien", indirect_locataire_par_bien),
        _groupe("indirect_bien_par_locataire", "Indirects via le locataire", indirect_bien_par_locataire),
        _groupe("legacy", "Legacy", legacy),
        _groupe("orphelins_utiles", "Orphelins utiles", orphelins),
    ]

    return {
        "locataire": dict(locataire),
        "bien": bien,
        "bail_metier": bail_metier,
        "groupes": groupes,
        "incoherences": incoherences,
        "stats": {
            "documents": len(tous_docs),
            "groupes_non_vides": sum(1 for g in groupes if g["items"]),
            "incoherences": len(incoherences),
            "baux": len(baux),
        },
    }

def _controle_vide() -> dict[str, Any]:
    return {
        "locataire": None,
        "bien": None,
        "bail_metier": {"baux": [], "documents_bail": [], "correspondances": []},
        "groupes": [],
        "incoherences": [],
        "stats": {"documents": 0, "groupes_non_vides": 0, "incoherences": 0, "baux": 0},
    }

def _charger_bien(id_bien: str) -> dict[str, Any] | None:
    return fetchone(
        """SELECT id_bien, adresse_complete, id_societe, regime_location
             FROM biens
            WHERE id_bien = ?""",
        (id_bien,),
    )

def _charger_baux(id_locataire: str) -> list[dict[str, Any]]:
    return fetchall(
        """SELECT id_bail, id_locataire, version, statut, date_signature,
                  date_debut, date_fin, chemin_fichier, genere_app
             FROM baux
            WHERE id_locataire = ?
            ORDER BY version DESC, id_bail DESC""",
        (id_locataire,),
    )

def _docs_nn_locataire(id_locataire: str) -> list[dict[str, Any]]:
    rows = fetchall(
        """SELECT d.*, 'document_locataires' AS origine_relation,
                  'direct' AS portee_relation,
                  GROUP_CONCAT(DISTINCT db.id_bien) AS biens_lies,
                  GROUP_CONCAT(DISTINCT dl2.id_locataire) AS locataires_lies,
                  GROUP_CONCAT(DISTINCT l2.id_bien_affecte) AS biens_des_locataires_lies
             FROM documents d
             JOIN document_locataires dl ON dl.id_document = d.id_document
             LEFT JOIN document_biens db ON db.id_document = d.id_document
             LEFT JOIN document_locataires dl2 ON dl2.id_document = d.id_document
             LEFT JOIN locataires l2 ON l2.id_locataire = dl2.id_locataire
            WHERE dl.id_locataire = ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archive')
            GROUP BY d.id_document
            ORDER BY d.date_emission DESC, d.id_document""",
        (id_locataire,),
    )
    return [_doc(row, "direct_locataire", "Liaison N-N document_locataires.") for row in rows]

def _docs_nn_bien(id_bien: str) -> list[dict[str, Any]]:
    rows = fetchall(
        """SELECT d.*, db.type_lien, 'document_biens' AS origine_relation,
                  'direct' AS portee_relation,
                  GROUP_CONCAT(DISTINCT db2.id_bien) AS biens_lies,
                  GROUP_CONCAT(DISTINCT dl.id_locataire) AS locataires_lies,
                  GROUP_CONCAT(DISTINCT l.id_bien_affecte) AS biens_des_locataires_lies
             FROM documents d
             JOIN document_biens db ON db.id_document = d.id_document
             LEFT JOIN document_biens db2 ON db2.id_document = d.id_document
             LEFT JOIN document_locataires dl ON dl.id_document = d.id_document
             LEFT JOIN locataires l ON l.id_locataire = dl.id_locataire
            WHERE db.id_bien = ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archive')
            GROUP BY d.id_document
            ORDER BY d.date_emission DESC, d.id_document""",
        (id_bien,),
    )
    return [_doc(row, "direct_bien", "Liaison N-N document_biens.") for row in rows]

def _docs_legacy(id_locataire: str, id_bien: str) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    rows_loc = fetchall(
        """SELECT d.*, 'documents.type_entite=locataire' AS origine_relation,
                  GROUP_CONCAT(DISTINCT db.id_bien) AS biens_lies,
                  GROUP_CONCAT(DISTINCT dl.id_locataire) AS locataires_lies,
                  GROUP_CONCAT(DISTINCT l.id_bien_affecte) AS biens_des_locataires_lies
             FROM documents d
             LEFT JOIN document_biens db ON db.id_document = d.id_document
             LEFT JOIN document_locataires dl ON dl.id_document = d.id_document
             LEFT JOIN locataires l ON l.id_locataire = dl.id_locataire
            WHERE d.type_entite = 'locataire'
              AND d.id_entite = ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archive')
            GROUP BY d.id_document
            ORDER BY d.date_emission DESC, d.id_document""",
        (id_locataire,),
    )
    docs.extend(_doc(row, "legacy_locataire", "Ancien rattachement type_entite/id_entite locataire.") for row in rows_loc)

    if id_bien:
        rows_bien = fetchall(
            """SELECT d.*, 'documents.type_entite=bien' AS origine_relation,
                      GROUP_CONCAT(DISTINCT db.id_bien) AS biens_lies,
                      GROUP_CONCAT(DISTINCT dl.id_locataire) AS locataires_lies,
                      GROUP_CONCAT(DISTINCT l.id_bien_affecte) AS biens_des_locataires_lies
                 FROM documents d
                 LEFT JOIN document_biens db ON db.id_document = d.id_document
                 LEFT JOIN document_locataires dl ON dl.id_document = d.id_document
                 LEFT JOIN locataires l ON l.id_locataire = dl.id_locataire
                WHERE d.type_entite = 'bien'
                  AND d.id_entite = ?
                  AND COALESCE(d.archive, 0) = 0
                  AND (d.statut IS NULL OR d.statut != 'Archive')
                GROUP BY d.id_document
                ORDER BY d.date_emission DESC, d.id_document""",
            (id_bien,),
        )
        docs.extend(_doc(row, "legacy_bien", "Ancien rattachement type_entite/id_entite bien.") for row in rows_bien)

    rows_dl = fetchall(
        """SELECT 'DL-' || CAST(dl.id_document AS TEXT) AS id_document,
                  'locataire' AS type_entite,
                  dl.id_locataire AS id_entite,
                  dl.categorie AS type_document,
                  dl.nom_fichier,
                  dl.nom_fichier AS nom_affiche,
                  SUBSTR(dl.date_ajout, 1, 10) AS date_emission,
                  NULL AS date_expiration,
                  'Valide' AS statut,
                  dl.notes,
                  dl.chemin_fichier,
                  NULL AS chemin_fichier_absolu,
                  NULL AS hash_md5,
                  NULL AS niveau_exploitation,
                  NULL AS annee_document,
                  NULL AS montant_cents,
                  NULL AS numero_piece,
                  NULL AS date_indexation,
                  dl.archive,
                  dl.date_archive,
                  'documents_locataire' AS origine_relation
             FROM documents_locataire dl
            WHERE dl.id_locataire = ?
              AND COALESCE(dl.archive, 0) = 0
            ORDER BY dl.date_ajout DESC, dl.id_document""",
        (id_locataire,),
    )
    docs.extend(_doc(row, "legacy_documents_locataire", "Ancienne table documents_locataire.") for row in rows_dl)
    return _dedoublonner_docs(docs)

def _orphelins_utiles(
    id_locataire: str,
    id_bien: str,
    direct_locataire: list[dict[str, Any]],
    direct_bien: list[dict[str, Any]],
    legacy: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    docs.extend(
        _doc(row, "orphelin_locataire", "Lie au bien, sans liaison locataire.")
        for row in (get_documents_orphelins_bien_pour_locataire(id_locataire) or [])
    )
    if id_bien:
        docs.extend(
            _doc(row, "orphelin_locataire", "Lie au bien, sans liaison locataire.")
            for row in (get_documents_orphelins_locataire_pour_bien(id_bien) or [])
        )

    ids_bien = _ids(direct_bien)
    for doc in direct_locataire + legacy:
        if doc["id_document"].startswith("DL-"):
            continue
        if doc["id_document"] not in ids_bien and _type_locataire(doc):
            docs.append(_avec_deduction(doc, "Document locataire utile pouvant completer le lien au bien.", "orphelin_bien"))

    return _dedoublonner_docs(docs)

def _rapprocher_bail_metier(baux: list[dict[str, Any]], docs: list[dict[str, Any]]) -> dict[str, Any]:
    docs_bail = [d for d in docs if _est_bail_document(d)]
    correspondances = []
    for bail in baux:
        chemin_bail = (bail.get("chemin_fichier") or "").strip()
        if not chemin_bail:
            continue
        for doc in docs_bail:
            if _chemins_compatibles(chemin_bail, doc):
                correspondances.append({
                    "id_bail": bail.get("id_bail"),
                    "id_document": doc.get("id_document"),
                    "raison": "Nom ou chemin de fichier compatible.",
                })
    return {
        "baux": baux,
        "documents_bail": docs_bail,
        "correspondances": correspondances,
    }

def _detecter_incoherences(
    id_locataire: str,
    id_bien: str,
    docs: list[dict[str, Any]],
    baux: list[dict[str, Any]],
    bail_metier: dict[str, Any],
) -> list[dict[str, Any]]:
    incoherences: list[dict[str, Any]] = []

    for doc in docs:
        doc_id = doc["id_document"]
        biens_lies = _split_ids(doc.get("biens_lies"))
        locataires_lies = _split_ids(doc.get("locataires_lies"))

        if doc.get("groupe") in ("direct_locataire", "legacy_locataire") and id_bien:
            autres_biens = [b for b in biens_lies if b != id_bien]
            if autres_biens and id_bien not in biens_lies:
                incoherences.append(_inc(
                    "locataire_autre_bien",
                    "Document lie au locataire mais rattache a un autre bien.",
                    doc,
                    f"Biens lies: {', '.join(autres_biens)}.",
                ))

        if doc.get("groupe") in ("direct_bien", "legacy_bien"):
            locs_incoherents = _locataires_document_hors_bien(doc_id, id_locataire, id_bien)
            if locs_incoherents:
                incoherences.append(_inc(
                    "bien_autre_locataire",
                    "Document lie au bien mais rattache a un locataire d'un autre bien.",
                    doc,
                    f"Locataires lies: {', '.join(locs_incoherents)}.",
                ))

        if doc.get("type_entite") == "locataire" and doc.get("id_entite") == id_locataire:
            if locataires_lies and id_locataire not in locataires_lies:
                incoherences.append(_inc(
                    "legacy_locataire_contredit_nn",
                    "Legacy locataire contredit les liaisons N-N.",
                    doc,
                    "Le type_entite vise le locataire courant, mais la liaison N-N vise un autre locataire.",
                ))

        if id_bien and doc.get("type_entite") == "bien" and doc.get("id_entite") == id_bien:
            if biens_lies and id_bien not in biens_lies:
                incoherences.append(_inc(
                    "legacy_bien_contredit_nn",
                    "Legacy bien contredit les liaisons N-N.",
                    doc,
                    "Le type_entite vise le bien courant, mais la liaison N-N vise un autre bien.",
                ))

        if _chemin_absent(doc):
            incoherences.append(_inc(
                "fichier_document_absent",
                "Chemin fichier document absent ou fichier physique introuvable.",
                doc,
                "Controler le chemin avant de considerer le document exploitable.",
            ))

    docs_bail_ids = {d["id_document"] for d in bail_metier["documents_bail"]}
    docs_bail_matches = {c["id_document"] for c in bail_metier["correspondances"]}
    baux_matches = {c["id_bail"] for c in bail_metier["correspondances"]}

    for bail in baux:
        if (bail.get("chemin_fichier") or "").strip():
            if bail.get("id_bail") not in baux_matches:
                incoherences.append(_inc_bail(
                    "bail_fichier_sans_document_correspondant",
                    "Bail metier avec fichier, sans document bail correspondant.",
                    bail,
                    "Rapprocher manuellement le document bail existant ou verifier le chemin.",
                ))
            if _chemin_bail_absent(bail):
                incoherences.append(_inc_bail(
                    "fichier_bail_absent",
                    "Chemin fichier bail absent physiquement.",
                    bail,
                    "Verifier le fichier reference par baux.chemin_fichier.",
                ))

    if not baux and docs_bail_ids:
        for doc in bail_metier["documents_bail"]:
            incoherences.append(_inc(
                "document_bail_sans_ligne_baux",
                "Document bail trouve sans ligne baux correspondante.",
                doc,
                "Ouvrir la fiche locataire ou le document bail pour controler le dossier.",
            ))

    for doc in docs:
        if _est_bail_document(doc) and doc["id_document"] not in docs_bail_matches and baux:
            incoherences.append(_inc(
                "document_bail_non_rapproche",
                "Document bail non rapproche du bail metier.",
                doc,
                "Verifier le nom ou le chemin du fichier.",
            ))

    incoherences.extend(_detecter_doublons_probables(docs))
    return _dedoublonner_incoherences(incoherences)

def _detecter_doublons_probables(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    par_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
    par_nom: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for doc in docs:
        h = (doc.get("hash_md5") or "").strip()
        if h:
            par_hash[h].append(doc)
        nom = _norm_nom(doc.get("nom_affiche") or doc.get("nom_fichier"))
        if nom:
            par_nom[nom].append(doc)

    incoherences: list[dict[str, Any]] = []
    for h, doublons in par_hash.items():
        ids = sorted({d["id_document"] for d in doublons})
        if len(ids) > 1:
            incoherences.append(_inc(
                "doublon_hash",
                "Doublon probable par hash.",
                doublons[0],
                f"Documents concernes: {', '.join(ids)}.",
            ))
    for nom, doublons in par_nom.items():
        ids = sorted({d["id_document"] for d in doublons})
        if len(ids) > 1:
            incoherences.append(_inc(
                "doublon_nom",
                "Doublon probable par nom stable.",
                doublons[0],
                f"Documents concernes: {', '.join(ids)}.",
            ))
    return incoherences

def _doc(row: dict[str, Any], groupe: str, justification: str) -> dict[str, Any]:
    d = dict(row)
    d["groupe"] = groupe
    d["justification_relation"] = justification
    d["tags_relation"] = _tags(groupe, d)
    d["actions_relation"] = _actions(d)
    return d

def _avec_deduction(doc: dict[str, Any], justification: str, groupe: str | None = None) -> dict[str, Any]:
    d = dict(doc)
    if groupe:
        d["groupe"] = groupe
    d["justification_relation"] = justification
    tags = set(d.get("tags_relation") or [])
    tags.add("deductible")
    d["tags_relation"] = sorted(tags)
    d["actions_relation"] = _actions(d)
    return d

def _actions(doc: dict[str, Any]) -> list[str]:
    if str(doc.get("id_document") or "").startswith("DL-"):
        return ["ouvrir_fiche_locataire"]
    actions = ["modifier_document"]
    if doc.get("groupe") in ("direct_bien", "indirect_locataire_par_bien", "orphelin_locataire"):
        actions.append("rattacher_locataire")
    if doc.get("groupe") in ("direct_locataire", "indirect_bien_par_locataire", "orphelin_bien", "legacy_locataire"):
        actions.append("rattacher_bien_via_document")
    return actions

def _tags(groupe: str, doc: dict[str, Any]) -> list[str]:
    tags = []
    if groupe.startswith("direct"):
        tags.append("direct")
    if groupe.startswith("legacy"):
        tags.append("legacy")
    if groupe.startswith("orphelin"):
        tags.append("orphelin")
    if (doc.get("type_lien") or "") == "multi-biens":
        tags.append("multi-biens")
    return tags

def _groupe(code: str, titre: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "code": code,
        "titre": titre,
        "items": items,
        "count": len(items),
    }

def _ids(docs: list[dict[str, Any]]) -> set[str]:
    return {str(d.get("id_document") or "") for d in docs}

def _split_ids(valeur: Any) -> list[str]:
    if not valeur:
        return []
    return [v for v in str(valeur).split(",") if v]

def _dedoublonner_docs(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vus: set[str] = set()
    uniques: list[dict[str, Any]] = []
    for doc in docs:
        doc_id = str(doc.get("id_document") or "")
        cle = doc_id or f"{doc.get('groupe')}:{doc.get('nom_fichier')}"
        if cle in vus:
            continue
        vus.add(cle)
        uniques.append(doc)
    return uniques

def _dedoublonner_incoherences(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vus: set[tuple[str, str]] = set()
    uniques: list[dict[str, Any]] = []
    for item in items:
        cle = (item["code"], str(item.get("id_document") or item.get("id_bail") or ""))
        if cle in vus:
            continue
        vus.add(cle)
        uniques.append(item)
    return uniques

def _type_locataire(doc: dict[str, Any]) -> bool:
    texte = " ".join([
        _norm(doc.get("type_document")),
        _norm(doc.get("nom_affiche")),
        _norm(doc.get("nom_fichier")),
    ])
    return any(_norm(t) in texte for t in TYPES_LOCATAIRE)

def _est_bail_document(doc: dict[str, Any]) -> bool:
    texte = " ".join([
        _norm(doc.get("type_document")),
        _norm(doc.get("nom_affiche")),
        _norm(doc.get("nom_fichier")),
    ])
    return "bail" in texte or "contrat de location" in texte

def _chemins_compatibles(chemin_bail: str, doc: dict[str, Any]) -> bool:
    base_bail = _norm_nom(Path(chemin_bail).name)
    candidats = [
        doc.get("chemin_fichier"),
        doc.get("chemin_fichier_absolu"),
        doc.get("nom_fichier"),
        doc.get("nom_affiche"),
    ]
    for candidat in candidats:
        base_doc = _norm_nom(Path(str(candidat or "")).name)
        if base_bail and base_doc and (base_bail == base_doc or base_bail in base_doc or base_doc in base_bail):
            return True
    return False

def _chemin_absent(doc: dict[str, Any]) -> bool:
    chemin_abs = (doc.get("chemin_fichier_absolu") or "").strip()
    chemin = (doc.get("chemin_fichier") or "").strip()
    if not chemin_abs and not chemin:
        return True
    return not (_chemin_existe(chemin_abs) or _chemin_existe(chemin))

def _chemin_bail_absent(bail: dict[str, Any]) -> bool:
    chemin = (bail.get("chemin_fichier") or "").strip()
    if not chemin:
        return True
    return not _chemin_existe(chemin)

def _chemin_existe(chemin: str) -> bool:
    chemin = (chemin or "").strip()
    if not chemin:
        return False
    if os.path.isabs(chemin):

        from routes.documents import _reloger_chemin_piece
        return os.path.exists(_reloger_chemin_piece(chemin))
    for racine in (BASE_DIR, UPLOAD_DIR):
        if _chemin_relatif_existe_sous(racine, chemin):
            return True
    return False

def _chemin_relatif_existe_sous(racine: str, chemin: str) -> bool:
    try:
        racine_resolue = Path(racine).resolve()
        candidat = (racine_resolue / chemin).resolve()
        candidat.relative_to(racine_resolue)
    except (OSError, ValueError):
        return False
    return candidat.exists()

def _locataires_document_hors_bien(doc_id: str, id_locataire: str, id_bien: str) -> list[str]:
    if not id_bien or str(doc_id).startswith("DL-"):
        return []
    rows = fetchall(
        """SELECT dl.id_locataire, l.id_bien_affecte
             FROM document_locataires dl
             LEFT JOIN locataires l ON l.id_locataire = dl.id_locataire
            WHERE dl.id_document = ?
              AND dl.id_locataire != ?
              AND COALESCE(l.id_bien_affecte, '') != ''
              AND l.id_bien_affecte != ?
            ORDER BY dl.id_locataire""",
        (doc_id, id_locataire, id_bien),
    )
    return [str(row["id_locataire"]) for row in rows]

def _inc(code: str, message: str, doc: dict[str, Any], detail: str) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "detail": detail,
        "id_document": doc.get("id_document"),
        "document": doc,
        "actions_relation": _actions(doc),
    }

def _inc_bail(code: str, message: str, bail: dict[str, Any], detail: str) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "detail": detail,
        "id_bail": bail.get("id_bail"),
        "bail": bail,
        "actions_relation": ["ouvrir_fiche_locataire"],
    }

def _norm(valeur: Any) -> str:
    texte = "" if valeur is None else str(valeur)
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode("ascii")
    return " ".join(texte.lower().replace("_", " ").replace("-", " ").split())

def _norm_nom(valeur: Any) -> str:
    texte = _norm(valeur)
    for suffixe in (".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx"):
        if texte.endswith(suffixe[1:]):
            texte = texte[: -len(suffixe[1:])].strip()
    return texte
