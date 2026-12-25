"""Documentation retirée de la version publique."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

from dateutil.relativedelta import relativedelta

from db.choix_formulaire import STATUT_BIEN_FAMILLE
from db.core import fetchall
from db.loyers import get_montants_appel_locataire
from db.ventilation_loyers import (
    lecteur_du_mois_exigible, sommes_dues, sql_flux_vivant, statut_du_flux, ventiler_chaine_locataire,
)
from db.gestion_deleguee import get_totaux_versements_gestionnaire_annee

from db.fournisseurs import get_contrats_actifs_pour_carte

OCCUPATION_OCCUPE = "occupe"
OCCUPATION_VACANT = "vacant"
OCCUPATION_ANOMALIE = "anomalie"
OCCUPATION_FAMILLE = "famille"

_STATUTS_FLUX_SOLDES = {"Soldé", "Encaissé", "Trop-perçu"}

def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0

def _texte(value: Any) -> str:
    return str(value).strip() if value is not None else ""

def _regime_societe(row: dict[str, Any]) -> str:
    """Documentation retirée de la version publique."""
    return _texte(row.get("regime_fiscal_2026")) or _texte(row.get("regime_fiscal"))

def _normaliser_adresse(adresse: str) -> str:
    """Documentation retirée de la version publique."""
    return re.sub(r"\s+", " ", adresse).strip().casefold()

def _normaliser_nom_personne(nom: str) -> str:
    """Documentation retirée de la version publique."""
    sans_accents = unicodedata.normalize("NFD", nom)
    sans_accents = "".join(c for c in sans_accents if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sans_accents).strip().casefold()

def _slug_cle_detenteur(cle_normalisee: str) -> str:
    """Documentation retirée de la version publique."""
    slug = re.sub(r"[^a-z0-9]+", "-", cle_normalisee)
    return slug.strip("-")

def _nom_affichage_bien(bien_row: dict[str, Any]) -> str:
    """Documentation retirée de la version publique."""
    id_bien = _texte(bien_row.get("id_bien"))
    if id_bien:
        return id_bien
    type_lot = _texte(bien_row.get("type_lot"))
    numero_lot = _texte(bien_row.get("numero_lot"))
    repli = " ".join(part for part in (type_lot, numero_lot) if part)
    return repli or id_bien

def _dernier_occupant_sorti_par_bien(conn_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Documentation retirée de la version publique."""
    meilleur: dict[str, dict[str, Any]] = {}
    for row in conn_rows:
        id_bien = _texte(row.get("id_bien_affecte"))
        if not id_bien:
            continue
        cle_tri = _texte(row.get("date_expiration_bail")) or _texte(row.get("date_entree_bail"))
        courant = meilleur.get(id_bien)
        if courant is None:
            meilleur[id_bien] = row
            continue
        cle_courante = _texte(courant.get("date_expiration_bail")) or _texte(courant.get("date_entree_bail"))
        if cle_tri >= cle_courante:
            meilleur[id_bien] = row
    return meilleur

def _construire_societes(
    *,
    annee_reference: int,
    warnings: list[str],
) -> list[dict[str, Any]]:
    societes_rows = fetchall(
        "SELECT id_societe, nom_societe, regime_fiscal, regime_fiscal_2026 "
        "FROM societes WHERE COALESCE(archive,0) = 0 ORDER BY nom_societe"
    )

    biens_rows = fetchall(
        """
        SELECT id_bien, id_societe, adresse_complete, type_lot, statut_bien,
               numero_lot, surface_m2, gestion_deleguee, gestionnaire_nom
        FROM biens
        WHERE COALESCE(archive,0) = 0
          AND COALESCE(id_societe,'') != ''
        ORDER BY adresse_complete
        """
    )
    biens_sans_societe = fetchall(
        "SELECT COUNT(*) AS nb FROM biens "
        "WHERE COALESCE(archive,0) = 0 AND COALESCE(id_societe,'') = ''"
    )
    if biens_sans_societe and _safe_int(biens_sans_societe[0].get("nb")) > 0:
        warnings.append(
            f"{_safe_int(biens_sans_societe[0].get('nb'))} bien(s) sans societe rattachee "
            "ne peuvent pas etre affiches dans la vue par societe."
        )

    biens_societe_archivee = fetchall(
        """
        SELECT b.id_bien, b.adresse_complete
        FROM biens b
        WHERE COALESCE(b.archive,0) = 0
          AND COALESCE(b.id_societe,'') != ''
          AND b.id_societe NOT IN (SELECT id_societe FROM societes WHERE COALESCE(archive,0) = 0)
        ORDER BY b.adresse_complete
        """
    )
    if biens_societe_archivee:
        liste = ", ".join(
            _texte(row.get("adresse_complete")) or _texte(row.get("id_bien"))
            for row in biens_societe_archivee
        )
        warnings.append(
            f"{len(biens_societe_archivee)} bien(s) actif(s) rattache(s) a une societe archivee : "
            f"absents de la vue par societe — {liste}."
        )

    locataires_actifs_rows = fetchall(
        """
        SELECT id_locataire, id_bien_affecte, identite_complete, date_entree_bail,
               date_expiration_bail, loyer_hc_bail, charges_bail, depot_garantie,
               loyer_hc_indexe, charges_actuelles
        FROM locataires
        WHERE COALESCE(archive,0) = 0 AND statut_locataire = 'Actif'
        ORDER BY date_entree_bail DESC, id_locataire
        """
    )
    locataires_actifs_par_bien: dict[str, list[dict[str, Any]]] = {}
    for row in locataires_actifs_rows:
        id_bien = _texte(row.get("id_bien_affecte"))
        if not id_bien:
            continue
        locataires_actifs_par_bien.setdefault(id_bien, []).append(row)

    locataires_sortis_rows = fetchall(
        """
        SELECT id_locataire, id_bien_affecte, identite_complete, date_entree_bail,
               date_expiration_bail
        FROM locataires
        WHERE COALESCE(archive,0) = 0 AND statut_locataire = 'Sorti'
        """
    )
    dernier_sorti_par_bien = _dernier_occupant_sorti_par_bien(locataires_sortis_rows)

    annee_str = str(annee_reference)
    flux_annee_rows = fetchall(
        f"""
        SELECT f.id_transaction, f.id_locataire, f.mois_facturation, f.archive
        FROM flux_financiers f
        WHERE substr(COALESCE(f.mois_facturation,''),1,4) = ?
          AND {sql_flux_vivant('f')}
        ORDER BY f.id_locataire, f.mois_facturation DESC
        """,
        (annee_str,),
    )
    dernier_flux_par_locataire: dict[str, dict[str, Any]] = {}
    for row in flux_annee_rows:
        id_loc = _texte(row.get("id_locataire"))
        if not id_loc or id_loc in dernier_flux_par_locataire:
            continue
        dernier_flux_par_locataire[id_loc] = row

    nb_flux_par_bien: dict[str, int] = {}
    for row in fetchall(
        f"""
        SELECT l.id_bien_affecte AS id_bien, COUNT(*) AS nb
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        WHERE {sql_flux_vivant('f')}
        GROUP BY l.id_bien_affecte
        """
    ):
        nb_flux_par_bien[_texte(row.get("id_bien"))] = _safe_int(row.get("nb"))

    nb_documents_par_bien: dict[str, int] = {}
    for row in fetchall(
        """
        SELECT db.id_bien AS id_bien, COUNT(*) AS nb
        FROM document_biens db
        JOIN documents d ON d.id_document = db.id_document
        WHERE COALESCE(d.archive,0) = 0
        GROUP BY db.id_bien
        """
    ):
        nb_documents_par_bien[_texte(row.get("id_bien"))] = _safe_int(row.get("nb"))

    nb_documents_par_locataire: dict[str, int] = {}
    for row in fetchall(
        """
        SELECT dl.id_locataire AS id_locataire, COUNT(*) AS nb
        FROM document_locataires dl
        JOIN documents d ON d.id_document = dl.id_document
        WHERE COALESCE(d.archive,0) = 0
        GROUP BY dl.id_locataire
        """
    ):
        nb_documents_par_locataire[_texte(row.get("id_locataire"))] = _safe_int(row.get("nb"))

    loyers_directs_par_societe: dict[str, int] = {}
    impayes_par_societe: dict[str, int] = {}
    for row in fetchall(
        f"""
        SELECT b.id_societe AS id_societe,
               COALESCE(SUM(f.total_encaisse_reel),0) AS loyers_encaisses
        FROM biens b
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        JOIN flux_financiers f ON f.id_locataire = l.id_locataire
        WHERE substr(COALESCE(f.mois_facturation,''),1,4) = ?
          AND COALESCE(b.archive,0) = 0
          AND COALESCE(b.gestion_deleguee,0) = 0
          AND {sql_flux_vivant('f')}
        GROUP BY b.id_societe
        """,
        (annee_str,),
    ):
        loyers_directs_par_societe[_texte(row.get("id_societe"))] = _safe_int(row.get("loyers_encaisses"))

    mois_exigible = lecteur_du_mois_exigible()
    for row in fetchall(
        """
        SELECT b.id_societe AS id_societe, l.id_locataire AS id_locataire
        FROM biens b
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        WHERE COALESCE(b.archive,0) = 0
          AND COALESCE(b.gestion_deleguee,0) = 0
        """
    ):
        ventilation = ventiler_chaine_locataire(row.get("id_locataire"))
        if ventilation is None:
            continue
        dus = sommes_dues(ventilation, mois_exigible(row.get("id_locataire")))["mois_loyer"]
        id_soc = _texte(row.get("id_societe"))
        impayes_par_societe[id_soc] = (impayes_par_societe.get(id_soc, 0)
                                       + len({m.mois for m in dus if m.mois.startswith(annee_str)}))

    biens_par_societe: dict[str, list[dict[str, Any]]] = {}
    for row in biens_rows:
        biens_par_societe.setdefault(_texte(row.get("id_societe")), []).append(row)

    societes: list[dict[str, Any]] = []
    for soc in societes_rows:
        id_soc = _texte(soc.get("id_societe"))
        biens_out: list[dict[str, Any]] = []

        groupes_adresse_par_cle: dict[str, dict[str, Any]] = {}
        ordre_cles_adresse: list[str] = []
        for bien in biens_par_societe.get(id_soc, []):
            id_bien = _texte(bien.get("id_bien"))
            dossiers_actifs = locataires_actifs_par_bien.get(id_bien, [])
            statut_bien = _texte(bien.get("statut_bien"))

            if dossiers_actifs:
                statut_occupation = OCCUPATION_OCCUPE
            elif statut_bien == "Loué":
                statut_occupation = OCCUPATION_ANOMALIE
            elif statut_bien == STATUT_BIEN_FAMILLE:
                statut_occupation = OCCUPATION_FAMILLE
            else:
                statut_occupation = OCCUPATION_VACANT

            locataires_payload = []
            for locataire_actif in dossiers_actifs:
                id_loc = _texte(locataire_actif.get("id_locataire"))
                dernier_flux = dernier_flux_par_locataire.get(id_loc)
                flux_a_jour = bool(
                    dernier_flux and statut_du_flux(dernier_flux) in _STATUTS_FLUX_SOLDES
                )
                loyer_en_cours, charges_en_cours = get_montants_appel_locataire(locataire_actif)
                locataires_payload.append({
                    "id_locataire": id_loc,
                    "identite_complete": _texte(locataire_actif.get("identite_complete")) or id_loc,
                    "date_entree_bail": _texte(locataire_actif.get("date_entree_bail")),
                    "date_expiration_bail": _texte(locataire_actif.get("date_expiration_bail")),
                    "loyer_hc_cents": loyer_en_cours,
                    "charges_cents": charges_en_cours,
                    "loyer_cc_cents": loyer_en_cours + charges_en_cours,
                    "depot_garantie_cents": _safe_int(locataire_actif.get("depot_garantie")),
                    "flux_a_jour": flux_a_jour,
                    "nb_documents": nb_documents_par_locataire.get(id_loc, 0),
                })

            dernier_occupant_payload = None
            if not dossiers_actifs:
                sorti = dernier_sorti_par_bien.get(id_bien)
                if sorti:
                    dernier_occupant_payload = {
                        "identite_complete": _texte(sorti.get("identite_complete")) or _texte(sorti.get("id_locataire")),
                        "sorti_le": _texte(sorti.get("date_expiration_bail")) or _texte(sorti.get("date_entree_bail")),
                    }

            adresse_brute = _texte(bien.get("adresse_complete"))
            bien_payload = {
                "id_bien": id_bien,
                "nom_bien": _nom_affichage_bien(bien),
                "adresse_complete": adresse_brute or id_bien,
                "type_lot": _texte(bien.get("type_lot")),
                "statut_bien": statut_bien,
                "surface_m2": bien.get("surface_m2") or 0,
                "statut_occupation": statut_occupation,
                "gestion_deleguee": bool(_safe_int(bien.get("gestion_deleguee"))),
                "gestionnaire_nom": _texte(bien.get("gestionnaire_nom")),
                "nb_documents": nb_documents_par_bien.get(id_bien, 0),
                "nb_flux": nb_flux_par_bien.get(id_bien, 0),

                "locataire_actif": locataires_payload[0] if len(locataires_payload) == 1 else None,
                "locataires_actifs": locataires_payload,
                "dernier_occupant_sorti": dernier_occupant_payload,
            }
            biens_out.append(bien_payload)

            cle_adresse = _normaliser_adresse(adresse_brute)
            groupe = groupes_adresse_par_cle.get(cle_adresse)
            if groupe is None:
                groupe = {
                    "adresse": adresse_brute or "Adresse non renseignée",
                    "cle": cle_adresse,
                    "biens": [],
                }
                groupes_adresse_par_cle[cle_adresse] = groupe
                ordre_cles_adresse.append(cle_adresse)
            groupe["biens"].append(bien_payload)

        for groupe in groupes_adresse_par_cle.values():
            groupe["biens"].sort(key=lambda b: b["nom_bien"])
            if groupe["cle"]:
                brute = _texte(groupe["biens"][0].get("adresse_complete"))
                groupe["adresse"] = " ".join(brute.split()) or groupe["adresse"]
        cles_avec_adresse = sorted(cle for cle in ordre_cles_adresse if cle)
        groupes_adresse = [groupes_adresse_par_cle[cle] for cle in cles_avec_adresse]
        if "" in groupes_adresse_par_cle:
            groupes_adresse.append(groupes_adresse_par_cle[""])

        dates_echeance_bail = [
            locataire["date_expiration_bail"]
            for bien in biens_out
            for locataire in bien["locataires_actifs"]
            if locataire.get("date_expiration_bail")
        ]
        prochaine_echeance_bail = min(dates_echeance_bail) if dates_echeance_bail else ""

        societes.append({
            "id_societe": id_soc,
            "nom_societe": _texte(soc.get("nom_societe")) or id_soc,
            "regime": _regime_societe(soc),
            "annee_reference": annee_reference,
            "loyers_directs_encaisses_cents": loyers_directs_par_societe.get(id_soc, 0),
            "net_gestion_deleguee_cents": _safe_int(
                get_totaux_versements_gestionnaire_annee(id_soc, annee_reference).get("total_net_recu")
            ),
            "nb_impayes_annee": impayes_par_societe.get(id_soc, 0),
            "prochaine_echeance_bail": prochaine_echeance_bail,
            "biens": biens_out,
            "groupes_adresse": groupes_adresse,
        })

    return societes

def _construire_intermediaires(*, warnings: list[str]) -> dict[str, Any]:
    biens_rows = fetchall(
        """
        SELECT id_bien, id_societe, adresse_complete, gestion_deleguee, gestionnaire_nom
        FROM biens
        WHERE COALESCE(archive,0) = 0
        """
    )
    biens_par_id = {_texte(row.get("id_bien")): row for row in biens_rows}

    gestionnaires_rows = fetchall(
        """
        SELECT g.id_gestionnaire, g.nom, g.contact_principal, g.telephone,
               g.email, g.portail_url,
               b.id_bien, b.adresse_complete, b.id_societe,
               bg.date_debut_mandat, bg.date_fin_mandat, bg.type_mandat
        FROM bien_gestionnaires bg
        JOIN gestionnaires g ON g.id_gestionnaire = bg.id_gestionnaire
        JOIN biens b ON b.id_bien = bg.id_bien
        WHERE COALESCE(bg.date_fin_mandat,'') = ''
          AND COALESCE(b.archive,0) = 0
        ORDER BY g.nom, b.adresse_complete
        """
    )
    gestionnaires: dict[str, dict[str, Any]] = {}
    biens_avec_gestionnaire: set[str] = set()
    for row in gestionnaires_rows:
        id_g = _texte(row.get("id_gestionnaire"))
        id_bien = _texte(row.get("id_bien"))
        biens_avec_gestionnaire.add(id_bien)
        entree = gestionnaires.setdefault(id_g, {
            "id_gestionnaire": id_g,
            "nom": _texte(row.get("nom")) or id_g,
            "contact_principal": _texte(row.get("contact_principal")),
            "telephone": _texte(row.get("telephone")),
            "email": _texte(row.get("email")),
            "portail_url": _texte(row.get("portail_url")),
            "biens": [],
        })
        entree["biens"].append({
            "id_bien": id_bien,

            "nom_bien": id_bien,
            "adresse_complete": _texte(row.get("adresse_complete")) or id_bien,
            "date_debut_mandat": _texte(row.get("date_debut_mandat")),
            "type_mandat": _texte(row.get("type_mandat")),
        })

    syndics_rows = fetchall(
        """
        SELECT s.id_syndic, s.nom, s.contact_principal, s.telephone,
               s.email, s.portail_url,
               b.id_bien, b.adresse_complete, b.id_societe,
               bs.date_debut, bs.date_fin
        FROM bien_syndics bs
        JOIN syndics s ON s.id_syndic = bs.id_syndic
        JOIN biens b ON b.id_bien = bs.id_bien
        WHERE COALESCE(bs.date_fin,'') = ''
          AND COALESCE(b.archive,0) = 0
        ORDER BY s.nom, b.adresse_complete
        """
    )
    syndics: dict[str, dict[str, Any]] = {}
    biens_avec_syndic: set[str] = set()
    for row in syndics_rows:
        id_s = _texte(row.get("id_syndic"))
        id_bien = _texte(row.get("id_bien"))
        biens_avec_syndic.add(id_bien)
        entree = syndics.setdefault(id_s, {
            "id_syndic": id_s,
            "nom": _texte(row.get("nom")) or id_s,
            "contact_principal": _texte(row.get("contact_principal")),
            "telephone": _texte(row.get("telephone")),
            "email": _texte(row.get("email")),
            "portail_url": _texte(row.get("portail_url")),
            "biens": [],
        })
        entree["biens"].append({
            "id_bien": id_bien,
            "nom_bien": id_bien,
            "adresse_complete": _texte(row.get("adresse_complete")) or id_bien,
            "date_debut_mandat": _texte(row.get("date_debut")),
            "type_mandat": "",
        })

    biens_geres = biens_avec_gestionnaire | biens_avec_syndic
    biens_directs: list[dict[str, Any]] = []
    groupes_sans_mandat: dict[str, dict[str, Any]] = {}
    for id_bien, row in biens_par_id.items():
        if id_bien in biens_geres:
            continue
        bien_payload = {
            "id_bien": id_bien,
            "nom_bien": id_bien,
            "adresse_complete": _texte(row.get("adresse_complete")) or id_bien,
            "id_societe": _texte(row.get("id_societe")),
        }
        if _safe_int(row.get("gestion_deleguee")):
            nom_gestionnaire = _texte(row.get("gestionnaire_nom")) or "Gestionnaire non renseigné"
            groupe = groupes_sans_mandat.setdefault(
                nom_gestionnaire, {"gestionnaire_nom": nom_gestionnaire, "biens": []}
            )
            groupe["biens"].append(bien_payload)
        else:
            biens_directs.append(bien_payload)
    biens_directs.sort(key=lambda item: item["adresse_complete"])
    for groupe in groupes_sans_mandat.values():
        groupe["biens"].sort(key=lambda item: item["adresse_complete"])
    groupes_sans_mandat_out = sorted(
        groupes_sans_mandat.values(), key=lambda item: item["gestionnaire_nom"]
    )
    nb_biens_sans_mandat = sum(len(groupe["biens"]) for groupe in groupes_sans_mandat_out)

    fournisseurs: dict[str, dict[str, Any]] = {}
    for row in get_contrats_actifs_pour_carte():
        id_f = _texte(row.get("id_fournisseur"))
        entree = fournisseurs.setdefault(id_f, {
            "id_fournisseur": id_f,
            "nom": _texte(row.get("fournisseur_nom")) or id_f,
            "famille": _texte(row.get("fournisseur_famille")) or "Autre",
            "contact_principal": _texte(row.get("contact_principal")),
            "telephone": _texte(row.get("telephone")),
            "email": _texte(row.get("email")),
            "portail_url": _texte(row.get("portail_url")),
            "rattachements": [],
        })
        id_bien_rat = _texte(row.get("id_bien"))
        id_societe_rat = _texte(row.get("id_societe"))
        if id_bien_rat:
            type_rat, id_rat, nom_rat = "bien", id_bien_rat, (_texte(row.get("bien_nom")) or id_bien_rat)
        elif id_societe_rat:
            type_rat, id_rat, nom_rat = "societe", id_societe_rat, (_texte(row.get("societe_nom")) or id_societe_rat)
        else:

            continue
        entree["rattachements"].append({
            "type": type_rat,
            "id": id_rat,
            "nom": nom_rat,
            "objet": _texte(row.get("objet")),
            "date_echeance": _texte(row.get("date_echeance")),
        })
    fournisseurs_out = sorted(fournisseurs.values(), key=lambda item: item["nom"])

    return {
        "gestionnaires": sorted(gestionnaires.values(), key=lambda item: item["nom"]),
        "syndics": sorted(syndics.values(), key=lambda item: item["nom"]),
        "fournisseurs": fournisseurs_out,
        "gestion_directe": {
            "nb_biens": len(biens_directs),
            "biens": biens_directs,
        },
        "gestion_deleguee_sans_mandat": {
            "titre": "Gestion déléguée — mandat non référencé",
            "nb_biens": nb_biens_sans_mandat,
            "groupes": groupes_sans_mandat_out,
        },
    }

def _construire_detenteurs(*, warnings: list[str]) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    societes_rows = fetchall(
        "SELECT id_societe, nom_societe, forme_juridique, regime_fiscal, regime_fiscal_2026 "
        "FROM societes WHERE COALESCE(archive,0) = 0 ORDER BY nom_societe"
    )
    societes_par_id = {_texte(row.get("id_societe")): row for row in societes_rows}

    biens_rows = fetchall(
        """
        SELECT id_bien, id_societe, adresse_complete, gestion_deleguee, gestionnaire_nom
        FROM biens
        WHERE COALESCE(archive,0) = 0
        """
    )
    biens_par_societe: dict[str, list[dict[str, Any]]] = {}
    for row in biens_rows:
        id_soc = _texte(row.get("id_societe"))
        biens_par_societe.setdefault(id_soc, []).append({
            "id_bien": _texte(row.get("id_bien")),
            "nom_bien": _texte(row.get("id_bien")),
            "adresse_complete": _texte(row.get("adresse_complete")) or _texte(row.get("id_bien")),
            "id_societe": id_soc,
        })
    for liste in biens_par_societe.values():
        liste.sort(key=lambda b: b["adresse_complete"])

    from db.fiscal import get_associes

    lecture_associes_indisponible = False
    try:
        associes_rows = [
            row for row in get_associes() if _texte(row.get("statut")) == "Actif"
        ]
    except Exception:  # noqa: BLE001 — degradation, jamais fatal pour le reste de la carte
        lecture_associes_indisponible = True
        associes_rows = []
        warnings.append(
            "Lecture des associes indisponible : la vue « Par detenteur » est affichee sans personnes."
        )

    personnes_par_cle: dict[str, dict[str, Any]] = {}
    ordre_cles_personnes: list[str] = []
    ids_societes_avec_associe_actif: set[str] = set()

    for row in associes_rows:
        id_soc = _texte(row.get("id_societe"))
        societe = societes_par_id.get(id_soc)
        if societe is None:

            continue
        nom_brut = _texte(row.get("nom_complet"))
        cle_normalisee = _normaliser_nom_personne(nom_brut)
        if not cle_normalisee:
            continue

        ids_societes_avec_associe_actif.add(id_soc)
        entree = personnes_par_cle.get(cle_normalisee)
        if entree is None:
            entree = {
                "cle": _slug_cle_detenteur(cle_normalisee),
                "nom": nom_brut,
                "societes": [],
            }
            personnes_par_cle[cle_normalisee] = entree
            ordre_cles_personnes.append(cle_normalisee)
        entree["societes"].append({
            "id_societe": id_soc,
            "nom_societe": _texte(societe.get("nom_societe")) or id_soc,
            "regime": _regime_societe(societe),
            "pourcentage": float(row.get("pourcentage") or 0),
            "qualite": _texte(row.get("qualite")) or "Associé",
            "nb_parts": _safe_int(row.get("nb_parts")),
            "biens": biens_par_societe.get(id_soc, []),
        })

    personnes: list[dict[str, Any]] = []
    for cle_normalisee in ordre_cles_personnes:
        entree = personnes_par_cle[cle_normalisee]
        entree["societes"].sort(key=lambda s: (-s["pourcentage"], s["nom_societe"]))
        entree["nb_societes"] = len(entree["societes"])
        entree["nb_biens"] = sum(len(s["biens"]) for s in entree["societes"])
        personnes.append(entree)
    personnes.sort(key=lambda p: p["nom"].casefold())

    entites_sans_detenteur = []
    for soc in societes_rows:
        id_soc = _texte(soc.get("id_societe"))
        forme = _texte(soc.get("forme_juridique"))
        nom_propre = " ".join(forme.split()).casefold() == "nom propre"
        if id_soc in ids_societes_avec_associe_actif:
            if nom_propre:
                warnings.append(f"{_texte(soc.get('nom_societe')) or id_soc} : forme déclarée Nom propre et associés renseignés ; vérifiez ces informations dans la fiche. Aucune donnée n'a été modifiée.")
            continue
        entites_sans_detenteur.append({
            "id_societe": id_soc,
            "nom_societe": _texte(soc.get("nom_societe")) or id_soc,
            "regime": _regime_societe(soc),
            "forme_juridique": forme,
            "detention_affichage": (
                "indisponible" if lecture_associes_indisponible else
                "nom_propre" if nom_propre else "a_renseigner"
            ),
            "biens": biens_par_societe.get(id_soc, []),
        })
    entites_sans_detenteur.sort(key=lambda e: e["nom_societe"])

    return {
        "personnes": personnes,

        "sans_detenteur": {"entites": entites_sans_detenteur},
    }

def _serie_encaissements_biens_directs() -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    maintenant = datetime.now()
    mois_reference = [
        (maintenant - relativedelta(months=decalage)).strftime("%Y-%m")
        for decalage in range(11, -1, -1)
    ]
    index_mois = {mois: i for i, mois in enumerate(mois_reference)}
    rows = fetchall(
        f"""
        SELECT b.id_bien AS id_bien, f.id_transaction, f.id_locataire, f.mois_facturation, f.archive,
               f.total_encaisse_reel AS encaisse
        FROM biens b
        JOIN locataires l ON l.id_bien_affecte = b.id_bien
        JOIN flux_financiers f ON f.id_locataire = l.id_locataire
        WHERE f.mois_facturation >= ?
          AND {sql_flux_vivant('f')}
          AND COALESCE(b.archive,0) = 0
          AND COALESCE(b.gestion_deleguee,0) = 0
        """,
        (mois_reference[0],),
    )
    encaissements: dict[str, list[int]] = {}
    for row in rows:
        id_bien = _texte(row.get("id_bien"))
        idx = index_mois.get(_texte(row.get("mois_facturation")))
        if not id_bien or idx is None:
            continue
        if statut_du_flux(row) not in _STATUTS_FLUX_SOLDES:
            continue
        serie = encaissements.setdefault(id_bien, [0] * 12)
        serie[idx] += _safe_int(row.get("encaisse"))
    return {"encaissements_par_bien": encaissements, "mois": mois_reference}

def _resoudre_lien_action(action: dict[str, Any]) -> str:
    """Documentation retirée de la version publique."""
    lien = _texte(action.get("lien"))
    if lien:
        return lien
    endpoint = _texte(action.get("endpoint"))
    if not endpoint:
        return ""
    try:
        from flask import url_for

        return url_for(endpoint, **(action.get("params") or {}))
    except Exception:  # noqa: BLE001 — degradation volontaire, cf. docstring
        return ""

def _action_affichage(action: dict[str, Any]) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    return {
        "id": action.get("id"),
        "titre": _texte(action.get("titre")),
        "priorite": _texte(action.get("priorite")) or "P2",
        "priorite_label": _texte(action.get("priorite_label")),
        "module_label": _texte(action.get("module_label")),
        "entite_label": _texte(action.get("entite_label")),
        "detail": _texte(action.get("detail")),
        "lien": _resoudre_lien_action(action),
    }

def _annoter_pastilles_carte(societes: list[dict[str, Any]], actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    from services.a_traiter import couleur_pastille, grouper_actions_par_noeud

    groupement = grouper_actions_par_noeud(actions)
    societes_par_id = {soc["id_societe"]: soc for soc in societes}
    biens_connus: dict[str, dict[str, Any]] = {}
    for societe in societes:
        for bien in societe["biens"]:
            biens_connus[bien["id_bien"]] = bien

    hors_perimetre_brutes: list[dict[str, Any]] = list(groupement["non_localisables"])
    actions_directes_par_societe: dict[str, list[dict[str, Any]]] = {
        id_soc: list(lst) for id_soc, lst in groupement["par_societe"].items()
    }

    for id_bien, actions_bien in groupement["par_bien"].items():
        bien = biens_connus.get(id_bien)
        if bien is None:
            for action in actions_bien:
                id_soc_action = _texte(action.get("id_societe"))
                if id_soc_action and id_soc_action in societes_par_id:
                    actions_directes_par_societe.setdefault(id_soc_action, []).append(action)
                else:
                    hors_perimetre_brutes.append(action)
            continue
        bien["nb_actions"] = len(actions_bien)
        bien["couleur_pastille"] = couleur_pastille(actions_bien)
        bien["actions"] = [_action_affichage(a) for a in actions_bien]

    for bien in biens_connus.values():
        bien.setdefault("nb_actions", 0)
        bien.setdefault("couleur_pastille", None)
        bien.setdefault("actions", [])

    for id_soc_action in list(actions_directes_par_societe.keys()):
        if id_soc_action not in societes_par_id:
            hors_perimetre_brutes.extend(actions_directes_par_societe.pop(id_soc_action))

    for societe in societes:
        id_soc = societe["id_societe"]
        actions_directes_brutes = actions_directes_par_societe.get(id_soc, [])
        actions_directes = [_action_affichage(a) for a in actions_directes_brutes]
        actions_biens = [a for bien in societe["biens"] for a in bien["actions"]]
        societe["actions_directes"] = actions_directes
        societe["actions"] = actions_biens + actions_directes
        societe["nb_actions"] = len(societe["actions"])
        societe["couleur_pastille"] = couleur_pastille(societe["actions"])

        for groupe in societe["groupes_adresse"]:
            actions_groupe = [a for bien in groupe["biens"] for a in bien["actions"]]
            groupe["nb_actions"] = len(actions_groupe)
            groupe["couleur_pastille"] = couleur_pastille(actions_groupe)

    hors_perimetre_actions = [_action_affichage(a) for a in hors_perimetre_brutes]
    return {
        "nb_actions": len(hors_perimetre_actions),
        "couleur_pastille": couleur_pastille(hors_perimetre_actions),
        "actions": hors_perimetre_actions,
    }

_MODES_SUIVI_LOCATIFS = ("suivi_complet", "suivi_locatif_limite")

def _reduire_au_perimetre_locatif(societes: list[dict[str, Any]]) -> None:
    """Documentation retirée de la version publique."""
    from db.core import normaliser_mode_suivi

    overrides = {
        _texte(row.get("id_bien")): _texte(row.get("mode_suivi_override"))
        for row in fetchall("SELECT id_bien, mode_suivi_override FROM biens")
    }
    defauts = {
        _texte(row.get("id_societe")): _texte(row.get("mode_suivi_defaut"))
        for row in fetchall("SELECT id_societe, mode_suivi_defaut FROM societes")
    }

    for societe in societes:
        defaut_societe = defauts.get(societe["id_societe"], "")

        def _est_locatif(bien: dict[str, Any]) -> bool:
            mode = overrides.get(bien["id_bien"]) or defaut_societe
            return normaliser_mode_suivi(mode) in _MODES_SUIVI_LOCATIFS

        nb_avant = len(societe["biens"])
        societe["biens"] = [b for b in societe["biens"] if _est_locatif(b)]

        societe["nb_biens_hors_suivi"] = nb_avant - len(societe["biens"])
        for groupe in societe["groupes_adresse"]:
            groupe["biens"] = [b for b in groupe["biens"] if _est_locatif(b)]
        societe["groupes_adresse"] = [g for g in societe["groupes_adresse"] if g["biens"]]

def construire_cartographie_patrimoine(
    *,
    id_societe: str | None = None,
    actions: list[dict[str, Any]] | None = None,
    seulement_perimetre_locatif: bool = False,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    warnings: list[str] = []
    annee_reference = datetime.now().year

    societes = _construire_societes(annee_reference=annee_reference, warnings=warnings)
    if seulement_perimetre_locatif:

        _reduire_au_perimetre_locatif(societes)

    for societe in societes:
        societe.setdefault("nb_biens_hors_suivi", 0)
    intermediaires = _construire_intermediaires(warnings=warnings)
    detenteurs = _construire_detenteurs(warnings=warnings)

    series_a3 = _serie_encaissements_biens_directs()

    scope_societe = (id_societe or "").strip()
    if scope_societe and not any(soc["id_societe"] == scope_societe for soc in societes):
        warnings.append(f"Societe cible '{scope_societe}' introuvable dans la base courante.")
        scope_societe = ""

    nb_biens = sum(len(soc["biens"]) for soc in societes)
    nb_occupes = sum(
        1 for soc in societes for bien in soc["biens"] if bien["statut_occupation"] == OCCUPATION_OCCUPE
    )
    nb_vacants = sum(
        1 for soc in societes for bien in soc["biens"] if bien["statut_occupation"] == OCCUPATION_VACANT
    )
    nb_famille = sum(
        1 for soc in societes for bien in soc["biens"] if bien["statut_occupation"] == OCCUPATION_FAMILLE
    )
    nb_anomalies = sum(
        1 for soc in societes for bien in soc["biens"] if bien["statut_occupation"] == OCCUPATION_ANOMALIE
    )

    total_encaisse_cents = sum(
        soc["loyers_directs_encaisses_cents"] + soc["net_gestion_deleguee_cents"] for soc in societes
    )
    nb_impayes = sum(soc["nb_impayes_annee"] for soc in societes)

    if actions is None:
        try:
            from services.a_traiter import construire_actions_a_traiter, filtrer_actions

            actions = filtrer_actions(
                construire_actions_a_traiter(id_societe=None, annee=annee_reference),
                annee=str(annee_reference),
            )
        except Exception:  # noqa: BLE001 — pastilles degradees, jamais la carte entiere
            actions = []
            warnings.append(
                "Calcul des actions indisponible : la carte est affichee sans pastilles de notification."
            )
    try:
        hors_perimetre = _annoter_pastilles_carte(societes, actions)
    except Exception:  # noqa: BLE001 — idem : degradation, jamais fatal
        hors_perimetre = {"nb_actions": 0, "couleur_pastille": None, "actions": []}
        warnings.append(
            "Agregation des pastilles de notification indisponible pour cette carte."
        )

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "annee_reference": annee_reference,
        "scope": {"id_societe": scope_societe},
        "synthese": {
            "nb_societes": len(societes),
            "nb_biens": nb_biens,
            "nb_occupes": nb_occupes,
            "nb_vacants": nb_vacants,
            "nb_famille": nb_famille,
            "nb_anomalies": nb_anomalies,
            "total_encaisse_cents": total_encaisse_cents,
            "nb_impayes": nb_impayes,
        },
        "societes": societes,
        "intermediaires": intermediaires,
        "detenteurs": detenteurs,
        "series_a3": series_a3,
        "hors_perimetre": hors_perimetre,
        "warnings": warnings,
    }
