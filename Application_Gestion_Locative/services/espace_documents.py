"""Documentation retirée de la version publique."""
from __future__ import annotations

from collections import defaultdict
from pathlib import PurePath

from flask import url_for

from database import fetchall, fetchone, get_documents
from db.recherche import _normaliser_texte
from services.navigation_unifiee import nav_url
from services.refus_metier import RefusMetier

_EXTENSIONS_IMAGE = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}

def _lignes_par_identifiant(sql: str, identifiants: set[str], cle: str) -> dict:
    if not identifiants:
        return {}
    placeholders = ",".join("?" for _ in identifiants)
    lignes = fetchall(sql.format(placeholders=placeholders), tuple(sorted(identifiants)))
    return {str(ligne[cle]): ligne for ligne in lignes}

def _relations_nn(documents: list[dict]) -> tuple[dict[str, list], dict[str, list]]:
    ids = {
        str(document.get("id_document") or "")
        for document in documents
        if document.get("id_document") and not document.get("source_dl")
    }
    if not ids:
        return {}, {}
    placeholders = ",".join("?" for _ in ids)
    params = tuple(sorted(ids))
    biens = fetchall(
        f"""SELECT db.id_document, b.id_bien, b.adresse_complete,
                   b.id_societe, s.nom_societe
              FROM document_biens db
              JOIN biens b ON b.id_bien=db.id_bien
              LEFT JOIN societes s ON s.id_societe=b.id_societe
             WHERE db.id_document IN ({placeholders})
               AND COALESCE(b.archive,0)=0
             ORDER BY b.id_societe,b.id_bien""",
        params,
    )
    locataires = fetchall(
        f"""SELECT dl.id_document, l.id_locataire, l.identite_complete,
                   l.id_bien_affecte, b.id_societe, s.nom_societe
              FROM document_locataires dl
              JOIN locataires l ON l.id_locataire=dl.id_locataire
              LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte
              LEFT JOIN societes s ON s.id_societe=b.id_societe
             WHERE dl.id_document IN ({placeholders})
               AND COALESCE(l.archive,0)=0
             ORDER BY l.id_locataire""",
        params,
    )
    par_bien: dict[str, list] = defaultdict(list)
    par_locataire: dict[str, list] = defaultdict(list)
    for ligne in biens:
        par_bien[str(ligne["id_document"])].append(ligne)
    for ligne in locataires:
        par_locataire[str(ligne["id_document"])].append(ligne)
    return dict(par_bien), dict(par_locataire)

def _indexes_relations_directes(documents: list[dict]) -> tuple[dict, dict, dict]:
    ids_biens = {
        str(d.get("id_entite")) for d in documents
        if d.get("type_entite") in ("bien", "assurance", "regularisation")
        and d.get("id_entite")
    }
    ids_locataires = {
        str(d.get("id_entite")) for d in documents
        if d.get("type_entite") == "locataire" and d.get("id_entite")
    }
    ids_societes = {
        str(d.get("id_entite")) for d in documents
        if d.get("type_entite") == "societe" and d.get("id_entite")
    }
    biens = _lignes_par_identifiant(
        """SELECT b.id_bien,b.adresse_complete,b.id_societe,s.nom_societe
             FROM biens b LEFT JOIN societes s ON s.id_societe=b.id_societe
            WHERE b.id_bien IN ({placeholders})""",
        ids_biens,
        "id_bien",
    )
    locataires = _lignes_par_identifiant(
        """SELECT l.id_locataire,l.identite_complete,l.id_bien_affecte,
                  b.id_societe,s.nom_societe
             FROM locataires l
             LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte
             LEFT JOIN societes s ON s.id_societe=b.id_societe
            WHERE l.id_locataire IN ({placeholders})""",
        ids_locataires,
        "id_locataire",
    )
    societes = _lignes_par_identifiant(
        """SELECT id_societe,nom_societe FROM societes
            WHERE id_societe IN ({placeholders})""",
        ids_societes,
        "id_societe",
    )
    return biens, locataires, societes

def _url_bien(ligne) -> str:
    return nav_url(
        "parametres.portefeuille_bien",
        id_bien=ligne["id_bien"],
        id_societe=ligne.get("id_societe") or "",
    )

def _url_locataire(ligne) -> str:
    return nav_url(
        "parametres.portefeuille_locataire",
        id_locataire=ligne["id_locataire"],
        id_societe=ligne.get("id_societe") or "",
    )

def _ajouter_relation(relations: list[dict], libelle: str, url: str = "") -> None:
    relation = {"libelle": str(libelle or "").strip(), "url": url or ""}
    if not relation["libelle"]:
        return
    if not any(
        existante["libelle"] == relation["libelle"]
        and existante["url"] == relation["url"]
        for existante in relations
    ):
        relations.append(relation)

def _rattachements_document(
    document: dict,
    relations_biens: dict[str, list],
    relations_locataires: dict[str, list],
    biens_directs: dict,
    locataires_directs: dict,
    societes_directes: dict,
) -> list[dict]:
    cle = str(document.get("id_document") or "")
    rattachements: list[dict] = []
    for bien in relations_biens.get(cle, []):
        _ajouter_relation(
            rattachements,
            f"{bien.get('nom_societe') or bien.get('id_societe') or 'Société non renseignée'} · "
            f"{bien.get('adresse_complete') or bien['id_bien']}",
            _url_bien(bien),
        )
    for locataire in relations_locataires.get(cle, []):
        _ajouter_relation(
            rattachements,
            f"{locataire.get('identite_complete') or locataire['id_locataire']} · "
            f"{locataire.get('nom_societe') or locataire.get('id_societe') or 'Société non renseignée'}",
            _url_locataire(locataire),
        )

    type_entite = (document.get("type_entite") or "").strip()
    id_entite = str(document.get("id_entite") or "").strip()
    if type_entite in ("bien", "assurance", "regularisation") and id_entite:
        bien = biens_directs.get(id_entite)
        if bien:
            _ajouter_relation(
                rattachements,
                f"{bien.get('nom_societe') or bien.get('id_societe') or 'Société non renseignée'} · "
                f"{bien.get('adresse_complete') or bien['id_bien']}",
                _url_bien(bien),
            )
    elif type_entite == "locataire" and id_entite:
        locataire = locataires_directs.get(id_entite)
        if locataire:
            _ajouter_relation(
                rattachements,
                f"{locataire.get('identite_complete') or locataire['id_locataire']} · "
                f"{locataire.get('nom_societe') or locataire.get('id_societe') or 'Société non renseignée'}",
                _url_locataire(locataire),
            )
    elif type_entite == "societe" and id_entite:
        societe = societes_directes.get(id_entite)
        if societe:
            _ajouter_relation(
                rattachements,
                societe.get("nom_societe") or societe["id_societe"],
                nav_url("parametres.portefeuille_visuel", id_societe=id_entite),
            )
    elif id_entite:
        _ajouter_relation(
            rattachements,
            document.get("libelle_entite") or f"{type_entite or 'Entité'} · {id_entite}",
        )
    return rattachements

def _acces_fichier(document: dict) -> tuple[str | None, str | None, str | None, str | None]:
    cle = str(document.get("id_document") or "")
    chemin_absolu = str(document.get("chemin_fichier_absolu") or "").strip()
    chemin_relatif = str(document.get("chemin_fichier") or "").strip()
    extension = ""
    for source_fichier in (
        chemin_absolu,
        chemin_relatif,
        document.get("nom_fichier") or "",
    ):
        extension = PurePath(str(source_fichier)).suffix.lower()
        if extension:
            break
    apercu_type = "pdf" if extension == ".pdf" else (
        "image" if extension in _EXTENSIONS_IMAGE else None)
    if chemin_absolu:
        apercu_url = (
            url_for("documents.documents_apercu_niveau3", id_document=cle)
            if apercu_type else None
        )
        telecharger_url = url_for(
            "documents.documents_telecharger_niveau3", id_document=cle)
    elif chemin_relatif:
        acces = url_for("documents.documents_telecharger", id_document=cle)
        apercu_url = acces if apercu_type else None
        telecharger_url = acces
    else:
        return None, None, None, "Aucun fichier disponible pour cette pièce."
    indisponible = (
        None if apercu_type
        else "Aperçu intégré indisponible pour ce format ; ouvrez le fichier."
    )
    return apercu_url, apercu_type, telecharger_url, indisponible

def construire_bibliotheque(
    id_societe: str = "", selection: str = "", recherche: str = ""
) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    selection = (selection or "").strip()
    recherche = (recherche or "").strip()
    if id_societe and not fetchone(
        "SELECT 1 AS ok FROM societes WHERE id_societe=?", (id_societe,)
    ):
        raise RefusMetier("La société demandée n'existe pas.")

    lignes = [dict(document) for document in get_documents(
        id_societe=id_societe or None,
        inclure_archives=False,
    )]
    relations_biens, relations_locataires = _relations_nn(lignes)
    biens_directs, locataires_directs, societes_directes = (
        _indexes_relations_directes(lignes)
    )
    documents = []
    for ligne in lignes:
        cle = str(ligne.get("id_document") or "")
        rattachements = _rattachements_document(
            ligne,
            relations_biens,
            relations_locataires,
            biens_directs,
            locataires_directs,
            societes_directes,
        )
        apercu_url, apercu_type, telecharger_url, indisponible = _acces_fichier(ligne)
        titre = (
            ligne.get("nom_affiche")
            or ligne.get("nom_fichier")
            or ligne.get("type_document")
            or cle
        )
        date_document = str(
            ligne.get("date_emission")
            or ligne.get("date_ajout_affichee")
            or ""
        )
        if date_document == "0000-00-00":
            date_document = ""
        documents.append({
            "cle": cle,
            "titre": str(titre),
            "type_document": str(ligne.get("type_document") or "Type non renseigné"),
            "date": date_document,
            "statut": str(ligne.get("statut") or ""),
            "rattachements": rattachements,
            "apercu_url": apercu_url,
            "apercu_type": apercu_type,
            "telecharger_url": telecharger_url,
            "indisponible": indisponible,
        })

    par_cle = {document["cle"]: document for document in documents}
    if selection and selection not in par_cle:
        raise RefusMetier("La pièce sélectionnée est absente ou hors du périmètre demandé.")

    if recherche:
        mots = _normaliser_texte(recherche).split()
        documents = [
            document for document in documents
            for texte in [_normaliser_texte(" ".join([
                document["titre"],
                document["type_document"],
                document["date"],
                *(rattachement["libelle"] for rattachement in document["rattachements"]),
            ]))]
            if all(mot in texte for mot in mots)
        ]
    if selection and not any(document["cle"] == selection for document in documents):
        raise RefusMetier("La pièce sélectionnée ne correspond pas à la recherche demandée.")
    selection_document = (
        next((document for document in documents if document["cle"] == selection), None)
        if selection
        else (documents[0] if documents else None)
    )
    return {"documents": documents, "selection": selection_document}
