"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import date as _date
import os
import unicodedata
from urllib.parse import urlencode
from typing import Any

from db.core import fetchall, fetchone
from services.validite_dpe import choisir_dpe, est_dpe_individuel

STATUTS = ("present", "deductible", "manquant", "a_verifier", "a_demander_plus_tard")
STATUTS_PREUVE = ("present", "manquant", "incertain", "non_evaluable")

_META_STATUTS_PREUVE = {
    "present": {"libelle": "Present", "classe": "success"},
    "manquant": {"libelle": "Manquant", "classe": "danger"},
    "incertain": {"libelle": "Incertain", "classe": "warning"},
    "non_evaluable": {"libelle": "Non evaluable", "classe": "secondary"},
}

_ORDRE_STATUTS = {
    "manquant": 0,
    "a_verifier": 1,
    "a_demander_plus_tard": 2,
    "present": 3,
    "deductible": 3,
}

_TYPES_DOCUMENTS_PAR_CODE = {
    "bail_signe": "Contrat de bail",
    "edl_entree": "Etat des lieux entree",
    "assurance_locataire": "Attestation assurance MRH",
    "dpe_individuel": "Diagnostic DPE",
    "dpe_copropriete": "DPE copropriete",
    "ddt_diagnostics": "Diagnostics",
    "surface": "Surface Boutin",
    "assurance_pno": "Assurance PNO",
}

_ANCHRES_FICHE_LOCATAIRE = {
    "assurance_locataire": "section-assurance",
    "encadrement_loyer": "section-finances",
}

def construire_dossier_legal_minimum(
    id_locataire: str,
    aujourd_hui: _date | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if aujourd_hui is None:
        aujourd_hui = _date.today()

    locataire = fetchone(
        """SELECT l.*, b.adresse_complete, b.id_societe, b.zone_tendue,
                  b.surface_m2, b.loyer_hc_base, b.loyer_reference,
                  b.loyer_reference_majore, b.complement_loyer,
                  b.dpe_classe, b.regime_location
             FROM locataires l
             LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
            WHERE l.id_locataire = ?""",
        (id_locataire,),
    )
    if not locataire:
        return {
            "locataire": None,
            "bien": None,
            "baux": [],
            "items": [],
            "score": _score([]),
            "date_evaluation": aujourd_hui.isoformat(),
        }

    id_bien = (locataire.get("id_bien_affecte") or "").strip()
    bien = _charger_bien(id_bien) if id_bien else None
    baux = _charger_baux(id_locataire)
    documents = _charger_documents(id_locataire, id_bien)

    ses_pieces = [d for d in documents if not _piece_d_un_autre_locataire(d, id_locataire)]

    items = [
        _evaluer_bail_signe(baux, ses_pieces),
        _evaluer_edl_entree(ses_pieces),
        _evaluer_assurance_locataire(locataire, ses_pieces, aujourd_hui),
        _evaluer_dpe_individuel(documents, aujourd_hui),
        _evaluer_dpe_copro_indice(documents),
        _evaluer_diagnostics(documents),
        _evaluer_surface(bien, documents),
        _evaluer_zone_tendue(bien),
        _evaluer_encadrement(locataire, bien),
        _evaluer_pno(bien, documents),
    ]
    items = _ordonner_items(_ajouter_actions(items, locataire, bien))

    return {
        "locataire": _locataire_public(locataire),
        "bien": bien,
        "baux": baux,
        "items": items,
        "score": _score(items),
        "statuts": STATUTS,
        "date_evaluation": aujourd_hui.isoformat(),
    }

def _piece_d_un_autre_locataire(doc: dict[str, Any], id_locataire: str) -> bool:
    """Documentation retirée de la version publique."""
    return (not _a_source_locataire([doc]) and doc.get('type_entite') == 'locataire'
            and (doc.get('id_entite') or id_locataire) != id_locataire)

def _charger_bien(id_bien: str) -> dict[str, Any] | None:
    return fetchone(
        """SELECT id_bien, id_societe, adresse_complete, surface_m2, zone_tendue,
                  loyer_hc_base, loyer_reference, loyer_reference_majore,
                  complement_loyer, dpe_classe, regime_location,
                  assurance_annuelle
             FROM biens
            WHERE id_bien = ?""",
        (id_bien,),
    )

def _charger_baux(id_locataire: str) -> list[dict[str, Any]]:
    return fetchall(
        """SELECT id_bail, id_locataire, version, statut, date_signature,
                  date_debut, date_fin, chemin_fichier
             FROM baux
            WHERE id_locataire = ?
            ORDER BY version DESC, id_bail DESC""",
        (id_locataire,),
    )

def _charger_documents(id_locataire: str, id_bien: str) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []

    docs.extend(fetchall(
        """SELECT d.*, 'locataire_nn' AS origine_lien
             FROM documents d
             JOIN document_locataires dl ON dl.id_document = d.id_document
            WHERE dl.id_locataire = ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archive')""",
        (id_locataire,),
    ))
    docs.extend(fetchall(
        """SELECT d.*, 'locataire_legacy' AS origine_lien
             FROM documents d
            WHERE d.type_entite = 'locataire'
              AND d.id_entite = ?
              AND COALESCE(d.archive, 0) = 0
              AND (d.statut IS NULL OR d.statut != 'Archive')""",
        (id_locataire,),
    ))
    docs.extend(fetchall(
        """SELECT 'DL-' || CAST(dl.id_document AS TEXT) AS id_document,
                  'locataire' AS type_entite,
                  dl.id_locataire AS id_entite,
                  dl.categorie AS type_document,
                  dl.nom_fichier,
                  SUBSTR(dl.date_ajout, 1, 10) AS date_emission,
                  NULL AS date_expiration,
                  'Valide' AS statut,
                  dl.notes,
                  dl.chemin_fichier,
                  dl.nom_fichier AS nom_affiche,
                  dl.archive,
                  dl.date_archive,
                  'documents_locataire' AS origine_lien
             FROM documents_locataire dl
            WHERE dl.id_locataire = ?
              AND COALESCE(dl.archive, 0) = 0""",
        (id_locataire,),
    ))

    if id_bien:
        docs.extend(fetchall(
            """SELECT d.*, 'bien_nn' AS origine_lien
                 FROM documents d
                 JOIN document_biens db ON db.id_document = d.id_document
                WHERE db.id_bien = ?
                  AND COALESCE(d.archive, 0) = 0
                  AND (d.statut IS NULL OR d.statut != 'Archive')""",
            (id_bien,),
        ))
        docs.extend(fetchall(
            """SELECT d.*, 'bien_legacy' AS origine_lien
                 FROM documents d
                WHERE d.type_entite = 'bien'
                  AND d.id_entite = ?
                  AND COALESCE(d.archive, 0) = 0
                  AND (d.statut IS NULL OR d.statut != 'Archive')""",
            (id_bien,),
        ))
        docs.extend(fetchall(
            """SELECT d.*, 'assurance_bien' AS origine_lien
                 FROM documents d
                WHERE d.type_entite = 'assurance'
                  AND d.id_entite = ?
                  AND COALESCE(d.archive, 0) = 0
                  AND (d.statut IS NULL OR d.statut != 'Archive')""",
            (id_bien,),
        ))

    vus: dict[str, dict[str, Any]] = {}
    uniques: list[dict[str, Any]] = []
    for doc in docs:
        element = dict(doc)
        cle = str(element.get("id_document") or "")
        lien_bien = element.get('origine_lien') in ('bien_nn', 'bien_legacy')
        lien_bien_nn = element.get('origine_lien') == 'bien_nn'
        if cle and cle in vus:
            vus[cle]['lien_bien_prouve'] |= lien_bien
            vus[cle]['lien_bien_nn'] |= lien_bien_nn
        elif cle:
            element['lien_bien_prouve'] = lien_bien
            element['lien_bien_nn'] = lien_bien_nn
            vus[cle] = element
            uniques.append(element)
    return uniques

def _locataire_public(locataire: dict[str, Any]) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    return {
        "id_locataire": locataire.get("id_locataire"),
        "id_bien_affecte": locataire.get("id_bien_affecte"),
        "statut_locataire": locataire.get("statut_locataire"),
        "date_entree_bail": locataire.get("date_entree_bail"),
        "date_expiration_bail": locataire.get("date_expiration_bail"),
        "loyer_hc_bail": locataire.get("loyer_hc_bail") or 0,
        "loyer_hc_indexe": locataire.get("loyer_hc_indexe") or 0,
    }

def _evaluer_bail_signe(baux: list[dict[str, Any]],
                        documents: list[dict[str, Any]]) -> dict[str, Any]:
    bail_avec_fichier = next((b for b in baux if (b.get("chemin_fichier") or "").strip()), None)
    if bail_avec_fichier:
        return _item("bail_signe", "Bail signe", "present",
                     "Fichier de bail trouve dans la table baux.",
                     sources=[_source_bail(bail_avec_fichier)])

    docs = _docs_par_mots(documents, ["bail", "contrat de bail"])
    if docs:
        statut = "present" if _a_source_directe(docs) else "deductible"
        return _item("bail_signe", "Bail signe", statut,
                     "Document de bail trouve dans les documents lies.",
                     sources=_sources_docs(docs))

    bail_signe_sans_fichier = next((b for b in baux if _norm(b.get("statut")).startswith("sign")), None)
    if bail_signe_sans_fichier:
        return _item("bail_signe", "Bail signe", "a_verifier",
                     "Bail marque signe, mais aucun fichier probant n'est lie.",
                     sources=[_source_bail(bail_signe_sans_fichier)])

    return _item("bail_signe", "Bail signe", "manquant",
                 "Aucun fichier de bail ni document de bail trouve.")

def _evaluer_edl_entree(documents: list[dict[str, Any]]) -> dict[str, Any]:
    docs = _docs_par_mots(documents, ["etat des lieux entree", "edl entree"])
    if not docs:
        return _item("edl_entree", "Etat des lieux d'entree", "manquant",
                     "Aucune preuve d'etat des lieux d'entree trouvee.")
    statut = "present" if _a_source_directe(docs) else "deductible"
    return _item("edl_entree", "Etat des lieux d'entree", statut,
                 "Document d'etat des lieux d'entree trouve.",
                 sources=_sources_docs(docs))

def _evaluer_assurance_locataire(locataire: dict[str, Any],
                                 documents: list[dict[str, Any]],
                                 aujourd_hui: _date) -> dict[str, Any]:
    docs = _docs_par_mots(documents, ["assurance mrh", "attestation assurance", "assurance habitation", "mrh"])
    date_fin = _date_fin_assurance(locataire, docs)
    a_champs = any([
        (locataire.get("assurance_nom") or "").strip(),
        (locataire.get("assurance_numero_contrat") or "").strip(),
        locataire.get("assurance_attestation_ok"),
        date_fin,
    ])

    if date_fin:
        jours = (date_fin - aujourd_hui).days
        if jours <= 30:
            return _item(
                "assurance_locataire",
                "Assurance locataire / MRH",
                "a_demander_plus_tard",
                "Attestation a renouveler ou a controler a echeance proche.",
                sources=_sources_docs(docs),
                details={"date_fin": date_fin.isoformat(), "jours_restants": jours},
            )

    if docs:
        doc_probant = any(_doc_probant_assurance(d) for d in docs)
        attestation_ok = bool(locataire.get("assurance_attestation_ok")) or doc_probant
        if attestation_ok and date_fin:
            return _item("assurance_locataire", "Assurance locataire / MRH", "present",
                         "Attestation d'assurance valide et echeance renseignee.",
                         sources=_sources_docs(docs),
                         details={"date_fin": date_fin.isoformat()})
        statut = "present" if attestation_ok and _a_source_locataire(docs) else "a_verifier"
        return _item("assurance_locataire", "Assurance locataire / MRH", statut,
                     "Attestation ou document d'assurance trouve, validite a confirmer.",
                     sources=_sources_docs(docs),
                     details={"date_fin": date_fin.isoformat() if date_fin else ""})

    if a_champs:
        return _item("assurance_locataire", "Assurance locataire / MRH", "a_verifier",
                     "Champs assurance renseignes, mais attestation probante non trouvee.",
                     details={"date_fin": date_fin.isoformat() if date_fin else ""})

    return _item("assurance_locataire", "Assurance locataire / MRH", "manquant",
                 "Aucun champ ni document d'assurance locataire exploitable.")

def _evaluer_dpe_individuel(documents: list[dict[str, Any]],
                           aujourd_hui: _date | None = None) -> dict[str, Any]:
    if aujourd_hui is None:
        aujourd_hui = _date.today()
    docs = [d for d in documents
            if est_dpe_individuel(d)
            and (d.get('lien_bien_prouve')
                 or (d.get('origine_lien') or '') in ('bien_nn', 'bien_legacy'))]
    if not docs:
        return _item("dpe_individuel", "DPE individuel", "manquant",
                     "Aucun DPE individuel lie au bien trouve.")
    document, validite = choisir_dpe(docs, aujourd_hui)
    source_directe = document.get('lien_bien_nn') or _a_source_directe([document])
    statut = ("present" if source_directe else "deductible") if validite['statut'] == 'valide' else "a_verifier"
    nom = (_nom_source_affichable(document.get('nom_affiche'))
           or _nom_source_affichable(document.get('nom_fichier'))
           or document.get('id_document'))
    return _item("dpe_individuel", "DPE individuel", statut,
                 f"Pièce retenue : {nom}. DPE {validite['statut']}. {validite['motif']}",
                 sources=_sources_docs([document]),
                 details={'validite_dpe': validite['statut']})

def _evaluer_dpe_copro_indice(documents: list[dict[str, Any]]) -> dict[str, Any]:
    docs = [d for d in documents if _est_dpe_copro(d)]
    if not docs:
        return _item("dpe_copropriete", "DPE copropriete (indice)", "a_demander_plus_tard",
                     "Aucun indice DPE copropriete a rapprocher.",
                     statut_preuve="non_evaluable",
                     raison_preuve="Indice collectif non requis pour valider le dossier locataire.")
    return _item("dpe_copropriete", "DPE copropriete (indice)", "a_verifier",
                 "Indice collectif trouve : il ne valide pas le DPE individuel.",
                 sources=_sources_docs(docs))

def _evaluer_diagnostics(documents: list[dict[str, Any]]) -> dict[str, Any]:
    docs = [d for d in documents if _est_diagnostic_hors_dpe(d)]
    if not docs:
        return _item("ddt_diagnostics", "DDT / diagnostics", "manquant",
                     "Aucun diagnostic hors DPE trouve.")
    if any(_est_diagnostic_generique(d) for d in docs):
        statut = "a_verifier"
        justification = "Diagnostics generiques trouves : type ou portee a confirmer."
    else:
        statut = "present" if _a_source_directe(docs) else "deductible"
        justification = "Diagnostics obligatoires structures trouves."
    return _item("ddt_diagnostics", "DDT / diagnostics", statut, justification,
                 sources=_sources_docs(docs))

def _evaluer_surface(bien: dict[str, Any] | None,
                     documents: list[dict[str, Any]]) -> dict[str, Any]:
    if not bien:
        return _item("surface", "Surface", "a_verifier",
                     "Aucun bien affecte : surface impossible a evaluer.",
                     statut_preuve="non_evaluable")
    surface = (bien or {}).get("surface_m2") or 0
    if surface and float(surface) > 0:
        return _item("surface", "Surface", "present",
                     "Surface renseignee sur la fiche bien.",
                     details={"surface_m2": surface})
    docs = _docs_par_mots(documents, ["surface", "boutin"])
    if docs:
        return _item("surface", "Surface", "deductible",
                     "Surface deductible depuis un document lie.",
                     sources=_sources_docs(docs))
    return _item("surface", "Surface", "manquant",
                 "Surface non renseignee et aucun document de surface trouve.")

def _evaluer_zone_tendue(bien: dict[str, Any] | None) -> dict[str, Any]:
    if not bien:
        return _item("zone_tendue", "Zone tendue", "a_verifier",
                     "Aucun bien affecte : zone tendue impossible a evaluer.",
                     statut_preuve="non_evaluable")
    zone = bool(bien.get("zone_tendue"))
    return _item("zone_tendue", "Zone tendue", "present",
                 "Information zone tendue lue sur la fiche bien.",
                 details={"zone_tendue": zone})

def _evaluer_encadrement(locataire: dict[str, Any],
                         bien: dict[str, Any] | None) -> dict[str, Any]:
    if not bien:
        return _item("encadrement_loyer", "Encadrement du loyer", "a_verifier",
                     "Aucun bien affecte : encadrement impossible a evaluer.",
                     statut_preuve="non_evaluable")

    zone = bool(bien.get("zone_tendue"))
    loyer_reference = int(bien.get("loyer_reference") or 0)
    loyer_reference_majore = int(bien.get("loyer_reference_majore") or 0)
    complement = int(bien.get("complement_loyer") or 0)
    if not zone:
        return _item("encadrement_loyer", "Encadrement du loyer", "a_demander_plus_tard",
                     "Bien hors zone tendue selon la fiche bien.",
                     statut_preuve="non_evaluable")
    if loyer_reference <= 0:
        return _item("encadrement_loyer", "Encadrement du loyer", "a_verifier",
                     "Zone tendue renseignee, mais reference de loyer absente.")

    loyer_compare = _premier_montant_positif([
        bien.get("loyer_hc_base"),
        locataire.get("loyer_hc_indexe"),
        locataire.get("loyer_hc_bail"),
    ])
    if loyer_compare <= 0:
        return _item("encadrement_loyer", "Encadrement du loyer", "a_verifier",
                     "Reference presente, mais loyer a comparer absent.")

    plafond = (loyer_reference_majore or int(round(loyer_reference * 1.2))) + complement
    depassement = max(0, loyer_compare - plafond)
    statut = "present" if depassement == 0 else "a_verifier"
    return _item(
        "encadrement_loyer",
        "Encadrement du loyer",
        statut,
        "Comparaison faite avec le loyer du bien ou, a defaut, du bail/locataire.",
        details={
            "loyer_compare": loyer_compare,
            "loyer_max_legal": plafond,
            "depassement": depassement,
            "conforme": depassement == 0,
        },
    )

def _evaluer_pno(bien: dict[str, Any] | None,
                 documents: list[dict[str, Any]]) -> dict[str, Any]:
    docs = _docs_par_mots(documents, ["pno", "proprietaire non occupant", "assurance pno"])
    if docs:
        statut = "a_verifier" if any(d.get("origine_lien") == "assurance_bien" for d in docs) else (
            "present" if _a_source_directe(docs) else "deductible"
        )
        return _item("assurance_pno", "Assurance PNO", statut,
                     "Document PNO trouve, mapping assurance a controler si incertain.",
                     sources=_sources_docs(docs))
    if bien and int(bien.get("assurance_annuelle") or 0) > 0:
        return _item("assurance_pno", "Assurance PNO", "a_verifier",
                     "Montant assurance bien renseigne, mais document PNO non trouve.")
    return _item("assurance_pno", "Assurance PNO", "manquant",
                 "Aucun document PNO trouve.")

def _item(code: str, libelle: str, statut: str, justification: str,
          sources: list[dict[str, Any]] | None = None,
          details: dict[str, Any] | None = None,
          statut_preuve: str | None = None,
          raison_preuve: str | None = None) -> dict[str, Any]:
    statut_preuve_final = statut_preuve or _statut_preuve_depuis_statut(statut)
    meta = _META_STATUTS_PREUVE.get(statut_preuve_final, _META_STATUTS_PREUVE["incertain"])
    return {
        "code": code,
        "libelle": libelle,
        "statut": statut if statut in STATUTS else "a_verifier",
        "justification": justification,
        "sources": sources or [],
        "details": details or {},
        "statut_preuve": statut_preuve_final,
        "libelle_statut_preuve": meta["libelle"],
        "classe_preuve": meta["classe"],
        "raison_preuve": raison_preuve or _raison_preuve(statut_preuve_final, justification),
    }

def _statut_preuve_depuis_statut(statut: str) -> str:
    if statut == "present":
        return "present"
    if statut == "manquant":
        return "manquant"
    if statut in ("deductible", "a_verifier", "a_demander_plus_tard"):
        return "incertain"
    return "incertain"

def _raison_preuve(statut_preuve: str, justification: str) -> str:
    if statut_preuve == "present":
        return justification or "Piece presente avec preuve directe."
    if statut_preuve == "manquant":
        return justification or "Piece attendue non trouvee."
    if statut_preuve == "non_evaluable":
        return justification or "Piece non evaluable dans le contexte courant."
    return justification or "Piece ou information a qualifier avant validation."

def _ordonner_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (_ORDRE_STATUTS.get(item.get("statut"), 9), item.get("_ordre_initial", 0)),
    )

def _ajouter_actions(items: list[dict[str, Any]],
                     locataire: dict[str, Any],
                     bien: dict[str, Any] | None) -> list[dict[str, Any]]:
    id_locataire = (locataire.get("id_locataire") or "").strip()
    id_bien = ((bien or {}).get("id_bien") or locataire.get("id_bien_affecte") or "").strip()
    retour = f"/locataires/{id_locataire}/dossier-legal" if id_locataire else "/documents"
    for ordre, item in enumerate(items):
        item["_ordre_initial"] = ordre
        item["actions"] = _actions_pour_item(item, id_locataire, id_bien, retour)
    return items

def _actions_pour_item(item: dict[str, Any],
                       id_locataire: str,
                       id_bien: str,
                       retour: str) -> list[dict[str, str]]:
    code = item.get("code") or ""
    statut = item.get("statut") or ""
    actions: list[dict[str, str]] = []
    if statut == "manquant":
        if code in ("surface", "zone_tendue", "encadrement_loyer") and id_bien:
            actions.append(_action("Corriger la fiche", f"/biens/{id_bien}/modifier", "warning", "bi-pencil-square"))
        if code not in ("zone_tendue", "encadrement_loyer"):
            actions.append(_action(
                "Ajouter le document",
                _url_import_document(code, id_locataire, id_bien, retour),
                "primary",
                "bi-plus-circle",
            ))
    elif statut == "a_verifier":
        if item.get("sources"):
            actions.append(_action(
                "Marquer comme verifie",
                _url_fiche_locataire(id_locataire, _ANCHRES_FICHE_LOCATAIRE.get(code)),
                "warning",
                "bi-check2-circle",
            ))
        else:
            actions.append(_action(
                "Corriger la fiche",
                _url_correction_fiche(code, id_locataire, id_bien),
                "warning",
                "bi-pencil-square",
            ))
    elif statut == "a_demander_plus_tard":
        actions.append(_action(
            "Ajouter le document",
            _url_import_document(code, id_locataire, id_bien, retour),
            "secondary",
            "bi-calendar-plus",
        ))
    elif statut == "deductible":
        actions.append(_action(
            "Associer un document existant",
            _url_documents_liste(code, id_locataire, id_bien),
            "info",
            "bi-link-45deg",
        ))
    return actions

def _action(label: str, url: str, style: str, icon: str) -> dict[str, str]:
    return {"label": label, "url": url, "style": style, "icon": icon}

def _url_import_document(code: str, id_locataire: str, id_bien: str, retour: str) -> str:
    params = {
        "origine": "locataire",
        "id_entite": id_locataire,
        "locataire": id_locataire,
        "type_document": _TYPES_DOCUMENTS_PAR_CODE.get(code, ""),
    }
    if id_bien:
        params["bien"] = id_bien
    if retour:
        params["retour"] = retour
    return "/documents/importer?" + urlencode({k: v for k, v in params.items() if v})

def _url_documents_liste(code: str, id_locataire: str, id_bien: str) -> str:
    params = {"type": "locataire", "entite": id_locataire}
    if code in ("dpe_individuel", "dpe_copropriete", "ddt_diagnostics", "surface", "assurance_pno") and id_bien:
        params = {"type": "bien", "entite": id_bien}
    return "/documents?" + urlencode({k: v for k, v in params.items() if v})

def _url_fiche_locataire(id_locataire: str, anchor: str | None = None) -> str:
    url = f"/locataires/{id_locataire}/modifier" if id_locataire else "/locataires"
    return f"{url}#{anchor}" if anchor else url

def _url_correction_fiche(code: str, id_locataire: str, id_bien: str) -> str:
    if code in ("surface", "zone_tendue", "encadrement_loyer", "assurance_pno") and id_bien:
        return f"/biens/{id_bien}/modifier"
    return _url_fiche_locataire(id_locataire, _ANCHRES_FICHE_LOCATAIRE.get(code))

def _source_bail(bail: dict[str, Any]) -> dict[str, Any]:
    nom = _nom_source_affichable(bail.get("chemin_fichier")) or f"bail #{bail.get('id_bail')}"
    return {
        "origine": "Bail enregistre",
        "id": bail.get("id_bail"),
        "type": "bail",
        "nom": nom,
    }

def _sources_docs(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "origine": _origine_lien_metier(d.get("origine_lien")),
            "id": d.get("id_document"),
            "type": d.get("type_document") or "",
            "nom": (
                _nom_source_affichable(d.get("nom_affiche"))
                or _nom_source_affichable(d.get("nom_fichier"))
                or d.get("id_document")
            ),
        }
        for d in documents[:5]
    ]

def _date_fin_assurance(locataire: dict[str, Any],
                        documents: list[dict[str, Any]]) -> _date | None:
    dates = [
        _parse_date(locataire.get("assurance_date_fin")),
        *(_parse_date(d.get("date_expiration")) for d in documents),
        _parse_date(locataire.get("date_attestation_assurance")),
    ]
    return next((d for d in dates if d), None)

def _doc_probant_assurance(doc: dict[str, Any]) -> bool:
    statut = _norm(doc.get("statut"))
    return statut in ("valide", "valid", "verifie", "verifiee", "signe", "signee")

def _origine_lien_metier(origine: Any) -> str:
    libelles = {
        "locataire_nn": "Dossier locataire",
        "locataire_legacy": "Dossier locataire historique",
        "documents_locataire": "Ancien dossier locataire",
        "bien_nn": "Dossier bien",
        "bien_legacy": "Dossier bien historique",
        "assurance_bien": "Dossier assurance du bien",
    }
    return libelles.get(str(origine or ""), "Document lie")

def _nom_source_affichable(valeur: Any) -> str:
    if not valeur:
        return ""
    texte = str(valeur).strip()
    if not texte:
        return ""
    return os.path.basename(texte.replace("\\", os.sep))

def _score(items: list[dict[str, Any]]) -> dict[str, int]:
    total = len(items)
    ok = sum(1 for i in items if i.get("statut_preuve") == "present")
    incertains = sum(1 for i in items if i.get("statut_preuve") == "incertain")
    non_evaluables = sum(1 for i in items if i.get("statut_preuve") == "non_evaluable")
    manquants = sum(1 for i in items if i.get("statut_preuve") == "manquant")
    evaluables = ok + incertains + manquants
    return {
        "total": total,
        "ok": ok,
        "alertes": incertains + non_evaluables,
        "incertains": incertains,
        "non_evaluables": non_evaluables,
        "manquants": manquants,
        "pourcentage": round(ok / evaluables * 100) if evaluables else 0,
    }

def _docs_par_mots(documents: list[dict[str, Any]], mots: list[str]) -> list[dict[str, Any]]:
    mots_norm = [_norm(m) for m in mots]
    return [
        d for d in documents
        if any(mot in _texte_doc(d) for mot in mots_norm)
    ]

def _texte_doc(doc: dict[str, Any]) -> str:
    return " ".join([
        _norm(doc.get("type_document")),
        _norm(doc.get("nom_affiche")),
        _norm(doc.get("nom_fichier")),
        _norm(doc.get("notes")),
    ])

def _norm(valeur: Any) -> str:
    texte = "" if valeur is None else str(valeur)
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode("ascii")
    return " ".join(texte.lower().replace("_", " ").replace("-", " ").split())

def _a_source_directe(documents: list[dict[str, Any]]) -> bool:
    return any((d.get("origine_lien") or "") in ("locataire_nn", "bien_nn") for d in documents)

def _a_source_locataire(documents: list[dict[str, Any]]) -> bool:
    return any(
        (d.get("origine_lien") or "") in ("locataire_nn", "locataire_legacy", "documents_locataire")
        for d in documents
    )

def _est_dpe_individuel(doc: dict[str, Any]) -> bool:
    texte = _texte_doc(doc)
    return ("dpe" in texte or "performance energetique" in texte) and not _est_dpe_copro(doc)

def _est_dpe_copro(doc: dict[str, Any]) -> bool:
    texte = _texte_doc(doc)
    return ("dpe" in texte or "performance energetique" in texte) and (
        "copro" in texte or "collectif" in texte or "immeuble" in texte
    )

def _est_diagnostic_hors_dpe(doc: dict[str, Any]) -> bool:
    texte = _texte_doc(doc)
    if _est_dpe_individuel(doc) or _est_dpe_copro(doc):
        return False
    mots = [
        "diagnostic", "ddt", "amiante", "plomb", "electricite", "gaz",
        "erp", "risques", "boutin", "surface", "termites", "spanc",
        "document technique",
    ]
    return any(mot in texte for mot in mots)

def _est_diagnostic_generique(doc: dict[str, Any]) -> bool:
    typ = _norm(doc.get("type_document"))
    return typ in ("diagnostic", "diagnostics", "document technique", "autre", "ddt")

def _parse_date(valeur: Any) -> _date | None:
    if not valeur:
        return None
    try:
        return _date.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None

def _premier_montant_positif(valeurs: list[Any]) -> int:
    for valeur in valeurs:
        try:
            montant = int(valeur or 0)
        except (TypeError, ValueError):
            montant = 0
        if montant > 0:
            return montant
    return 0
