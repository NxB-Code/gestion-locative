"""Documentation retirée de la version publique."""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional

from db.plancher import annee_plancher

SEVERITE_VERT = "vert"
SEVERITE_ORANGE = "orange"
SEVERITE_ROUGE = "rouge"

_RANG_SEVERITE = {SEVERITE_VERT: 0, SEVERITE_ORANGE: 1, SEVERITE_ROUGE: 2}

def _max_severite(sev_a: str, sev_b: str) -> str:
    """Documentation retirée de la version publique."""
    if _RANG_SEVERITE.get(sev_b, 0) > _RANG_SEVERITE.get(sev_a, 0):
        return sev_b
    return sev_a

def _severite_globale(verdicts: List[str]) -> str:
    """Documentation retirée de la version publique."""
    courant = SEVERITE_VERT
    for v in verdicts:
        courant = _max_severite(courant, v)
    return courant

USAGES_NECESSITANT_DPE = {
    "habitation_nu",
    "habitation_meuble",
    "commercial",
    "professionnel",
}

USAGES_SANS_LOCATAIRE_REQUIS = {
    "parking",
}

STATUTS_BIEN_OCCUPE = {"Loué", "Loue", "loué", "loue"}

STATUTS_LOCATAIRE_ACTIF = {"Actif", "actif"}

STATUT_BASCULE_LOGICIEL_REFERENCE = "logiciel reference"
STATUT_BASCULE_CONTROLE_PONCTUEL = "controle manuel ponctuel"
STATUT_BASCULE_DOUBLE_SUIVI = STATUT_BASCULE_CONTROLE_PONCTUEL
STATUT_BASCULE_A_VERIFIER = "a verifier"

STATUT_REPRISE_A_PREPARER = "a preparer"
STATUT_REPRISE_PRET_SAISIE = "pret pour saisie manuelle"
STATUT_REPRISE_A_QUALIFIER = "direct a qualifier"
STATUT_REPRISE_DOUBLE_SUIVI = STATUT_REPRISE_A_QUALIFIER
STATUT_REPRISE_EXPLOITABLE = "direct logiciel exploitable"

STATUTS_REPRISE_DIRECT = [
    STATUT_REPRISE_A_PREPARER,
    STATUT_REPRISE_PRET_SAISIE,
    STATUT_REPRISE_DOUBLE_SUIVI,
    STATUT_REPRISE_EXPLOITABLE,
]

_MODE_SUIVI_COMPLET = "suivi_complet"
_MODE_SUIVI_LOCATIF_LIMITE = "suivi_locatif_limite"
_MODE_SUIVI_BANCAIRE = "suivi_bancaire"
_MODE_SUIVI_PATRIMONIAL = "suivi_patrimonial_veille"

_ALERTES_PATRIMONIALES = {
    "documents",
    "conformite",
    "travaux",
    "juridique",
    "contrats_fournisseurs",
}
_SIGNAUX_LOCATIFS_DETAILLES = {
    "bail",
    "locataire",
    "loyer",
    "relance",
    "quittance",
    "quittance_importee",
    "dg",
    "document_locataire",
    "assurance_locataire",
    "gli",
    "decompte_charges",
    "indice_revision_bail",
    "flux_loyer",
    "regularisation_charges",
    "gestion_deleguee",
}
_SIGNAUX_COMPTA_FISCALE_PROFONDE = {
    "fiscalite_profonde",
    "comptabilite_profonde",
    "pre_comptabilite",
    "rapprochement_bancaire",
    "regularisation_charges",
    "paiement_tiers",
    "ecart_montant",
    "socle_comptable",
}

SIGNAL_ASSUJETTISSEMENT_TVA = "assujettissement_tva"

def _normaliser_mode_suivi_sans_erreur(mode_suivi: Any) -> str:
    try:
        from db.core import normaliser_mode_suivi

        return normaliser_mode_suivi(mode_suivi)
    except Exception:
        return _MODE_SUIVI_COMPLET

def _cle_signal(valeur: Any) -> str:
    texte = unicodedata.normalize("NFD", str(valeur or ""))
    texte = texte.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", texte).strip()

def alerte_pertinente_pour_mode_suivi(
    mode_suivi: Any,
    categorie: str,
    type_signal: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    mode = _normaliser_mode_suivi_sans_erreur(mode_suivi)
    if mode == _MODE_SUIVI_COMPLET:
        return True

    categorie = (categorie or "").strip()
    type_signal = (type_signal or "").strip()

    if mode == _MODE_SUIVI_LOCATIF_LIMITE:
        if categorie == "fiscal" or type_signal in _SIGNAUX_COMPTA_FISCALE_PROFONDE:
            return False
        return True

    if mode == _MODE_SUIVI_BANCAIRE:

        return type_signal in {"banque", "socle_bancaire", "rapprochement_bancaire", SIGNAL_ASSUJETTISSEMENT_TVA}

    if mode == _MODE_SUIVI_PATRIMONIAL:
        if type_signal in _SIGNAUX_LOCATIFS_DETAILLES:
            return False
        return categorie in _ALERTES_PATRIMONIALES

    return True

def _type_signal_action(source: str, module: str, titre: str, detail: str = "") -> str:
    texte = _cle_signal(" ".join([source, module, titre, detail]))

    if "compte bancaire" in texte or "socle bancaire" in texte:
        return "socle_bancaire"
    if module == "pre_comptabilite" or source == "pre_comptabilite":
        return "pre_comptabilite"
    if module == "gestion_deleguee":
        if "quittance" in texte:
            return "quittance_importee"
        return "gestion_deleguee"
    if "relance" in texte or "loyer non encaisse" in texte or "impaye" in texte:
        return "relance"
    if "bail" in texte:
        return "bail"
    if "locataire" in texte:
        return "locataire"
    if "quittance" in texte:
        return "quittance"
    if "regularisation" in texte:
        return "regularisation_charges"
    if "paiement tiers" in texte:
        return "paiement_tiers"
    if "ecart" in texte:
        return "ecart_montant"
    if "rapproche" in texte or "bancaire" in texte:
        return "rapprochement_bancaire"
    if module == "comptabilite" or source == "comptabilite":
        return "comptabilite_profonde"
    if module == "fiscal" or "fiscal" in texte or "tva" in texte:
        return "fiscalite_profonde"
    return ""

def action_pertinente_pour_mode_suivi(
    mode_suivi: Any,
    *,
    source: str = "",
    module: str = "",
    titre: str = "",
    detail: str = "",
    type_signal_declare: str = "",
    categorie_declaree: str = "",
) -> bool:
    """Documentation retirée de la version publique."""
    categorie = module if module in {
        "loyers", "baux", "dg", "documents", "conformite",
        "fiscal", "travaux", "juridique", "operations",
    } else ""
    if (type_signal_declare or "").strip():
        return alerte_pertinente_pour_mode_suivi(mode_suivi, categorie_declaree or categorie, type_signal_declare)
    type_signal = _type_signal_action(source, module, titre, detail)
    return alerte_pertinente_pour_mode_suivi(mode_suivi, categorie, type_signal)

def modules_couverture_pour_mode_suivi(mode_suivi: Any) -> set[str] | None:
    """Documentation retirée de la version publique."""
    mode = _normaliser_mode_suivi_sans_erreur(mode_suivi)
    if mode == _MODE_SUIVI_COMPLET:
        return None
    if mode == _MODE_SUIVI_LOCATIF_LIMITE:
        return {
            "patrimoine",
            "baux",
            "locataires",
            "documents",
            "flux",
            "banque",
            "gestion_deleguee",
        }
    if mode == _MODE_SUIVI_BANCAIRE:
        return {"patrimoine", "banque"}
    if mode == _MODE_SUIVI_PATRIMONIAL:
        return {"patrimoine", "documents"}
    return None

def determiner_statut_reprise_direct(
    *,
    mode_direct: bool,
    nb_points_a_preparer: int,
    nb_points_a_verifier: int = 0,
    validation_bailleur: bool = False,
    premier_cycle_direct_valide: bool = False,
) -> str:
    """Documentation retirée de la version publique."""
    if nb_points_a_preparer > 0:
        return STATUT_REPRISE_A_PREPARER
    if (
        mode_direct
        and nb_points_a_verifier == 0
        and validation_bailleur
        and premier_cycle_direct_valide
    ):
        return STATUT_REPRISE_EXPLOITABLE
    if mode_direct:
        return STATUT_REPRISE_DOUBLE_SUIVI
    return STATUT_REPRISE_PRET_SAISIE

def _est_montant_saisi(valeur: Any) -> bool:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return False
    try:
        return float(valeur) > 0
    except (TypeError, ValueError):
        return False

def _texte_non_vide(valeur: Any) -> bool:
    """Documentation retirée de la version publique."""
    if valeur is None:
        return False
    return bool(str(valeur).strip())

def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    if row is None:
        return {}
    return {k: row[k] for k in row.keys()}

def diagnostiquer_societe(
    conn: sqlite3.Connection,
    societe: Dict[str, Any],
) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    id_societe = societe.get("id_societe")
    nom = societe.get("nom_societe") or id_societe or "?"
    forme = (societe.get("forme_juridique") or "").strip()
    regime_2026 = (societe.get("regime_fiscal_2026") or "").strip()
    siren = (societe.get("siren") or "").strip()

    constats: List[Dict[str, str]] = []
    actions: List[Dict[str, str]] = []

    if not regime_2026:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": "Régime fiscal 2026 non renseigné",
        })
        actions.append({
            "severite": SEVERITE_ROUGE,
            "libelle": f"Renseigner le régime fiscal 2026 de {nom}",
            "endpoint": "societes.societes_modifier",
            "params": {"id_societe": id_societe},
        })

    if not forme:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Forme juridique non renseignee",
        })

    forme_lower = forme.lower()
    est_sci = "sci" in forme_lower
    est_nom_propre = "nom propre" in forme_lower or "personne physique" in forme_lower

    if est_sci and not siren:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "SIREN absent pour une SCI (necessaire 2072 / 2065)",
        })
        actions.append({
            "severite": SEVERITE_ORANGE,
            "libelle": f"Saisir le SIREN de {nom}",
            "endpoint": "societes.societes_modifier",
            "params": {"id_societe": id_societe},
        })

    nb_associes = conn.execute(
        "SELECT COUNT(*) FROM associes "
        "WHERE id_societe = ? AND COALESCE(date_sortie, '') = ''",
        (id_societe,),
    ).fetchone()[0]

    regime_lower = regime_2026.lower()
    sci_ir = est_sci and ("2072" in regime_lower or "ir" == regime_lower or regime_lower.endswith("-ir"))
    sci_is = est_sci and ("2065" in regime_lower or "is" == regime_lower or regime_lower.endswith("-is"))

    if (sci_ir or sci_is) and nb_associes == 0:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": "Aucun associe enregistre (necessaire 2072 / 2065)",
        })
        actions.append({
            "severite": SEVERITE_ROUGE,
            "libelle": f"Ajouter les associes de {nom}",
            "endpoint": "societes.societes_modifier",
            "params": {"id_societe": id_societe},
        })

    assujetti_tva = bool(societe.get("assujetti_tva"))
    num_tva = (societe.get("num_tva") or "").strip()
    if assujetti_tva and not num_tva:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Societe assujettie TVA sans numero de TVA renseigne",
        })

    est_bic = ("bic" in regime_lower) or ("lmnp" in regime_lower) or ("lmp" in regime_lower)
    if est_bic:
        nb_amort = conn.execute(
            "SELECT COUNT(*) FROM amortissements a "
            "JOIN biens b ON b.id_bien = a.id_bien "
            "WHERE b.id_societe = ?",
            (id_societe,),
        ).fetchone()[0]
        if nb_amort == 0:
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Aucun amortissement BIC enregistre (necessaire LMNP / LMP)",
            })
            actions.append({
                "severite": SEVERITE_ORANGE,
                "libelle": f"Ajouter au moins un amortissement BIC pour {nom}",
                "endpoint": None,
                "params": {},
            })

    severite = _severite_globale([c["severite"] for c in constats])

    return {
        "id_societe": id_societe,
        "nom_societe": nom,
        "forme_juridique": forme,
        "regime_fiscal_2026": regime_2026,
        "assujetti_tva": assujetti_tva,
        "siren": siren,
        "nb_associes": nb_associes,
        "severite": severite,
        "constats": constats,
        "actions": actions,
    }

def diagnostiquer_bien(
    conn: sqlite3.Connection,
    bien: Dict[str, Any],
    societes_par_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""
    societes_par_id = societes_par_id or {}
    id_bien = bien.get("id_bien")
    id_societe = bien.get("id_societe")
    nom_societe = (
        societes_par_id.get(id_societe, {}).get("nom_societe")
        if id_societe else None
    )

    constats: List[Dict[str, str]] = []
    actions: List[Dict[str, str]] = []

    usage = (bien.get("usage_bien") or "").strip()
    regime_loc = (bien.get("regime_location") or "").strip()
    statut_bien = (bien.get("statut_bien") or "").strip()
    gestion_deleguee = bool(bien.get("gestion_deleguee"))
    dispense_locataire_actif = bool(bien.get("dispense_locataire_actif"))
    occupe = statut_bien in STATUTS_BIEN_OCCUPE

    if not id_societe:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": "Bien non rattache a une societe",
        })
        actions.append({
            "severite": SEVERITE_ROUGE,
            "libelle": f"Rattacher le bien {id_bien} a une societe",
            "endpoint": "biens.biens_modifier",
            "params": {"id_bien": id_bien},
        })

    if not _texte_non_vide(bien.get("adresse_complete")):
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Adresse complete absente",
        })
        actions.append({
            "severite": SEVERITE_ORANGE,
            "libelle": f"Saisir l'adresse complete du bien {id_bien}",
            "endpoint": "biens.biens_modifier",
            "params": {"id_bien": id_bien},
        })

    if not usage:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": "Usage du bien non defini (habitation_nu / meuble / commercial / parking)",
        })
        actions.append({
            "severite": SEVERITE_ROUGE,
            "libelle": f"Definir l'usage du bien {id_bien}",
            "endpoint": "biens.biens_modifier",
            "params": {"id_bien": id_bien},
        })

    if usage and usage not in USAGES_SANS_LOCATAIRE_REQUIS and not regime_loc:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Regime de location non defini",
        })

    surface = bien.get("surface_m2")
    if usage in {"habitation_nu", "habitation_meuble", "commercial", "professionnel"}:
        if surface is None or float(surface or 0) <= 0:
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Surface en m2 absente ou nulle",
            })
            actions.append({
                "severite": SEVERITE_ORANGE,
                "libelle": f"Saisir la surface du bien {id_bien}",
                "endpoint": "biens.biens_modifier",
                "params": {"id_bien": id_bien},
            })

    loyer_base = bien.get("loyer_hc_base")
    if occupe and not gestion_deleguee and not _est_montant_saisi(loyer_base):
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Loyer de base nul pour un bien declare loue",
        })
        actions.append({
            "severite": SEVERITE_ORANGE,
            "libelle": f"Verifier le loyer de base du bien {id_bien}",
            "endpoint": "biens.biens_modifier",
            "params": {"id_bien": id_bien},
        })

    if (bool(bien.get("zone_tendue")) and
            usage in {"habitation_nu", "habitation_meuble"}):
        if not _est_montant_saisi(bien.get("loyer_reference")):
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Bien en zone tendue sans loyer de reference saisi",
            })

    if usage in USAGES_NECESSITANT_DPE:
        dpe_classe = (bien.get("dpe_classe") or "").strip()
        nb_doc_dpe = conn.execute(
            "SELECT COUNT(*) FROM documents d "
            "JOIN document_biens db ON db.id_document = d.id_document "
            "WHERE db.id_bien = ? "
            "  AND LOWER(COALESCE(d.type_document,'')) LIKE 'dpe%' "
            "  AND LOWER(COALESCE(d.type_document,'')) NOT LIKE '%copropriete%' "
            "  AND COALESCE(d.archive, 0) = 0",
            (id_bien,),
        ).fetchone()[0]
        if not dpe_classe and nb_doc_dpe == 0:
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "DPE absent (ni classe saisie, ni document rattache)",
            })
            actions.append({
                "severite": SEVERITE_ORANGE,
                "libelle": f"Rattacher un DPE au bien {id_bien}",
                "endpoint": "biens.biens_modifier",
                "params": {"id_bien": id_bien},
            })

    if usage:
        obligations = conn.execute(
            "SELECT type_document, commentaire FROM documents_obligatoires_par_usage "
            "WHERE usage_bien = ? AND COALESCE(obligatoire, 0) = 1",
            (usage,),
        ).fetchall()
        for ob in obligations:
            type_doc = ob["type_document"]

            if type_doc and type_doc.startswith("diagnostic_dpe"):
                continue
            nb_doc = conn.execute(
                "SELECT COUNT(*) FROM documents d "
                "JOIN document_biens db ON db.id_document = d.id_document "
                "WHERE db.id_bien = ? "
                "  AND LOWER(COALESCE(d.type_document,'')) = LOWER(?) "
                "  AND COALESCE(d.archive, 0) = 0",
                (id_bien, type_doc),
            ).fetchone()[0]
            if nb_doc == 0:
                constats.append({
                    "severite": SEVERITE_ORANGE,
                    "message": f"Document obligatoire manquant : {type_doc}",
                })

    locataire_actif = None
    locataire_possible = usage not in USAGES_SANS_LOCATAIRE_REQUIS
    locataire_requis = locataire_possible and not dispense_locataire_actif
    if locataire_possible:
        ligne_loc = conn.execute(
            "SELECT * FROM locataires "
            "WHERE id_bien_affecte = ? "
            "  AND COALESCE(archive, 0) = 0 "
            "  AND statut_locataire IN ('Actif', 'actif') "
            "LIMIT 1",
            (id_bien,),
        ).fetchone()
        if ligne_loc:
            locataire_actif = _row_to_dict(ligne_loc)

        if occupe and locataire_requis and not locataire_actif:
            params_guidage = {
                "origine": "saisie-guidee",
                "retour": "/parametres/saisie-guidee",
                "focus_bien": id_bien,
                "action_code": "rattacher_locataire_actif",
                "q": id_bien,
                "statut": "Actif",
            }
            if bien.get("id_societe"):
                params_guidage["id_societe"] = bien.get("id_societe")
            constats.append({
                "severite": SEVERITE_ROUGE,
                "message": "Bien declare loue mais aucun locataire actif rattache",
            })
            actions.append({
                "severite": SEVERITE_ROUGE,
                "libelle": f"Rattacher un locataire actif au bien {id_bien}",
                "endpoint": "locataires.locataires_liste",
                "params": params_guidage,
            })

    if locataire_actif:
        if not locataire_actif.get("date_entree_bail"):
            constats.append({
                "severite": SEVERITE_ROUGE,
                "message": "Locataire actif sans date d'entree de bail",
            })
            actions.append({
                "severite": SEVERITE_ROUGE,
                "libelle": "Saisir la date d'entree de bail",
                "endpoint": "locataires.locataires_modifier",
                "params": {"id_locataire": locataire_actif.get("id_locataire")},
            })
        if not locataire_actif.get("date_expiration_bail"):
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Locataire actif sans date d'expiration de bail",
            })

        nb_baux = conn.execute(

            "SELECT COUNT(*) FROM baux WHERE id_locataire = ? AND statut IN ('Signé', 'Actif', 'Importé', 'En cours')",
            (locataire_actif.get("id_locataire"),),
        ).fetchone()[0]
        if nb_baux == 0:
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Aucun bail 'En cours' pour le locataire actif",
            })
            actions.append({
                "severite": SEVERITE_ORANGE,
                "libelle": "Generer ou importer le bail du locataire actif",
                "endpoint": "locataires.locataires_modifier",
                "params": {"id_locataire": locataire_actif.get("id_locataire")},
            })

    if locataire_actif and not gestion_deleguee:
        annee_depart = annee_plancher(conn)
        nb_loyers = conn.execute(
            "SELECT COUNT(*) FROM flux_financiers WHERE id_locataire = ? AND COALESCE(archive, 0) = 0",
            (locataire_actif.get("id_locataire"),),
        ).fetchone()[0]
        if nb_loyers == 0:
            constats.append({
                "severite": SEVERITE_ROUGE,
                "message": "Aucun loyer créé pour le locataire actif (gestion directe)",
            })
            actions.append({
                "severite": SEVERITE_ROUGE,
                "libelle": "Créer les loyers du mois",
                "endpoint": "flux.flux_liste",
                "params": {},
            })

        nb_flux_anciens = conn.execute(
            "SELECT COUNT(*) FROM flux_financiers "
            "WHERE id_locataire = ? "
            "  AND COALESCE(archive, 0) = 0 "
            "  AND substr(COALESCE(mois_facturation,''), 1, 4) != '' "
            "  AND CAST(substr(COALESCE(mois_facturation,''), 1, 4) AS INTEGER) < ?",
            (locataire_actif.get("id_locataire"), annee_depart),
        ).fetchone()[0]
        if nb_flux_anciens > 0:
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": f"{nb_flux_anciens} flux anterieur(s) au {annee_depart}/01 (DEC-018)",
            })

    if gestion_deleguee and occupe:
        nb_versements = conn.execute(
            "SELECT COUNT(*) FROM versements_gestionnaire WHERE id_bien = ?",
            (id_bien,),
        ).fetchone()[0]
        nb_quittances_imp = conn.execute(
            "SELECT COUNT(*) FROM quittances_importees WHERE id_bien = ?",
            (id_bien,),
        ).fetchone()[0]
        if nb_versements == 0 and nb_quittances_imp == 0:
            constats.append({
                "severite": SEVERITE_ROUGE,
                "message": "Bien en gestion deleguee sans versement gestionnaire ni quittance importee",
            })
            actions.append({
                "severite": SEVERITE_ROUGE,
                "libelle": f"Saisir un versement gestionnaire ou importer une quittance pour {id_bien}",
                "endpoint": "flux.quittances_liste",
                "params": {},
            })

        if not _texte_non_vide(bien.get("gestionnaire_nom")):
            constats.append({
                "severite": SEVERITE_ORANGE,
                "message": "Gestion deleguee activee mais nom du gestionnaire non saisi",
            })

    if usage == "commercial" and locataire_actif:

        ligne_bail_actif = conn.execute(
            "SELECT indice_revision_applicable, periodicite_loyer "
            "FROM baux "
            "WHERE id_locataire = ? "
            "  AND statut IN ('Signé', 'Actif', 'Importé', 'En cours') "
            "ORDER BY version DESC, date_debut DESC "
            "LIMIT 1",
            (locataire_actif.get("id_locataire"),),
        ).fetchone()
        if ligne_bail_actif:
            indice = (ligne_bail_actif["indice_revision_applicable"] or "").strip()
            if not indice:
                constats.append({
                    "severite": SEVERITE_ORANGE,
                    "message": "Bail commercial sans indice de revision (ICC / ILAT / ILC)",
                })

    nb_doc_total = conn.execute(
        "SELECT COUNT(*) FROM document_biens WHERE id_bien = ?",
        (id_bien,),
    ).fetchone()[0]
    if nb_doc_total == 0:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": "Aucun document rattache au bien",
        })

    severite = _severite_globale([c["severite"] for c in constats])

    return {
        "id_bien": id_bien,
        "id_societe": id_societe,
        "nom_societe": nom_societe,
        "adresse_complete": bien.get("adresse_complete"),
        "type_lot": bien.get("type_lot"),
        "usage_bien": usage,
        "regime_location": regime_loc,
        "statut_bien": statut_bien,
        "occupe": occupe,
        "gestion_deleguee": gestion_deleguee,
        "dispense_locataire_actif": dispense_locataire_actif,
        "loyer_hc_base": bien.get("loyer_hc_base"),
        "surface_m2": bien.get("surface_m2"),
        "dpe_classe": bien.get("dpe_classe"),
        "id_locataire_actif": (locataire_actif or {}).get("id_locataire"),
        "severite": severite,
        "constats": constats,
        "actions": actions,
    }

def diagnostiquer_orphelins(conn: sqlite3.Connection) -> List[Dict[str, str]]:
    """Documentation retirée de la version publique."""
    constats: List[Dict[str, str]] = []

    nb_biens_orphelins = conn.execute(
        "SELECT COUNT(*) FROM biens "
        "WHERE COALESCE(archive, 0) = 0 "
        "  AND (id_societe IS NULL OR TRIM(id_societe) = '')"
    ).fetchone()[0]
    if nb_biens_orphelins > 0:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": f"{nb_biens_orphelins} bien(s) non rattache(s) a une societe",
        })

    nb_loc_orphelins = conn.execute(
        "SELECT COUNT(*) FROM locataires "
        "WHERE COALESCE(archive, 0) = 0 "
        "  AND statut_locataire IN ('Actif', 'actif') "
        "  AND (id_bien_affecte IS NULL OR TRIM(id_bien_affecte) = '')"
    ).fetchone()[0]
    if nb_loc_orphelins > 0:
        constats.append({
            "severite": SEVERITE_ROUGE,
            "message": f"{nb_loc_orphelins} locataire(s) actif(s) sans bien rattache",
        })

    nb_flux_orphelins = conn.execute(
        "SELECT COUNT(*) FROM flux_financiers "
        "WHERE COALESCE(archive, 0) = 0 "
        "  AND (id_locataire IS NULL OR TRIM(id_locataire) = '')"
    ).fetchone()[0]
    if nb_flux_orphelins > 0:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": f"{nb_flux_orphelins} flux financier(s) sans locataire rattache",
        })

    nb_doc_orphelins = conn.execute(
        "SELECT COUNT(*) FROM documents d "
        "WHERE COALESCE(d.archive, 0) = 0 "
        "  AND (d.id_entite IS NULL OR TRIM(d.id_entite) = '') "
        "  AND NOT EXISTS (SELECT 1 FROM document_biens db WHERE db.id_document = d.id_document) "
        "  AND NOT EXISTS (SELECT 1 FROM document_locataires dl WHERE dl.id_document = d.id_document)"
    ).fetchone()[0]
    if nb_doc_orphelins > 0:
        constats.append({
            "severite": SEVERITE_ORANGE,
            "message": f"{nb_doc_orphelins} document(s) non rattache(s) a un bien ou locataire",
        })

    return constats

def collecter_statistiques(conn: sqlite3.Connection) -> Dict[str, int]:
    """Documentation retirée de la version publique."""
    def _scalar(sql: str, params: tuple = ()) -> int:
        return conn.execute(sql, params).fetchone()[0] or 0

    return {
        "nb_societes": _scalar(
            "SELECT COUNT(*) FROM societes WHERE COALESCE(archive,0)=0"
        ),
        "nb_biens": _scalar(
            "SELECT COUNT(*) FROM biens WHERE COALESCE(archive,0)=0"
        ),
        "nb_biens_occupes": _scalar(
            "SELECT COUNT(*) FROM biens "
            "WHERE COALESCE(archive,0)=0 AND statut_bien IN ('Loué','Loue','loué','loue')"
        ),
        "nb_locataires_actifs": _scalar(
            "SELECT COUNT(*) FROM locataires "
            "WHERE COALESCE(archive,0)=0 AND statut_locataire IN ('Actif','actif')"
        ),
        "nb_baux_actifs": _scalar(

            "SELECT COUNT(*) FROM baux b JOIN locataires l ON l.id_locataire = b.id_locataire "
            "WHERE b.statut IN ('Signé', 'Actif', 'Importé', 'En cours') "
            "AND COALESCE(l.archive,0)=0 AND l.statut_locataire IN ('Actif','actif')"
        ),
        "nb_flux_2026": _scalar(
            "SELECT COUNT(*) FROM flux_financiers "
            "WHERE COALESCE(archive,0)=0 "
            "AND substr(COALESCE(mois_facturation,''),1,4)=?",
            (str(annee_plancher(conn)),),
        ),
        "nb_versements_gestionnaire": _scalar(
            "SELECT COUNT(*) FROM versements_gestionnaire"
        ),
        "nb_quittances_importees": _scalar(
            "SELECT COUNT(*) FROM quittances_importees"
        ),
        "nb_associes": _scalar(
            "SELECT COUNT(*) FROM associes "
            "WHERE COALESCE(date_sortie,'')=''"
        ),
        "nb_amortissements": _scalar(
            "SELECT COUNT(*) FROM amortissements"
        ),
        "nb_documents": _scalar(
            "SELECT COUNT(*) FROM documents WHERE COALESCE(archive,0)=0"
        ),
    }

def construire_diagnostic_bascule(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Documentation retirée de la version publique."""

    rows_societes = conn.execute(
        "SELECT * FROM societes WHERE COALESCE(archive,0)=0 ORDER BY nom_societe"
    ).fetchall()
    societes_dicts = [_row_to_dict(r) for r in rows_societes]
    societes_par_id = {s["id_societe"]: s for s in societes_dicts}

    rows_biens = conn.execute(
        "SELECT * FROM biens WHERE COALESCE(archive,0)=0 ORDER BY id_bien"
    ).fetchall()
    biens_dicts = [_row_to_dict(r) for r in rows_biens]

    diag_societes = [diagnostiquer_societe(conn, s) for s in societes_dicts]

    diag_biens = [
        diagnostiquer_bien(conn, b, societes_par_id) for b in biens_dicts
    ]

    constats_orphelins = diagnostiquer_orphelins(conn)

    stats = collecter_statistiques(conn)

    severites = (
        [s["severite"] for s in diag_societes]
        + [b["severite"] for b in diag_biens]
        + [c["severite"] for c in constats_orphelins]
    )
    score_global = _severite_globale(severites) if severites else SEVERITE_VERT

    toutes_actions: List[Dict[str, Any]] = []
    for s in diag_societes:
        for a in s["actions"]:
            toutes_actions.append({
                **a,
                "contexte": s["nom_societe"],
                "id_societe": s.get("id_societe"),
            })
    for b in diag_biens:
        for a in b["actions"]:
            toutes_actions.append({
                **a,
                "contexte": f"Bien {b['id_bien']}"
                + (f" ({b['nom_societe']})" if b.get("nom_societe") else ""),
                "id_societe": b.get("id_societe"),
            })

    actions_rouges = [a for a in toutes_actions if a["severite"] == SEVERITE_ROUGE]
    actions_oranges = [a for a in toutes_actions if a["severite"] == SEVERITE_ORANGE]
    actions_prioritaires = actions_rouges + actions_oranges

    compteurs = {SEVERITE_VERT: 0, SEVERITE_ORANGE: 0, SEVERITE_ROUGE: 0}
    for b in diag_biens:
        compteurs[b["severite"]] += 1

    biens_par_societe: Dict[str, List[Dict[str, Any]]] = {}
    for b in diag_biens:
        biens_par_societe.setdefault(b.get("id_societe") or "_orphelins", []).append(b)

    return {
        "score_global": score_global,
        "stats_globales": stats,
        "societes": diag_societes,
        "biens": diag_biens,
        "biens_par_societe": biens_par_societe,
        "orphelins": constats_orphelins,
        "actions_prioritaires": actions_prioritaires,
        "compteurs_severite_biens": compteurs,
        "annee_bascule": annee_plancher(conn),

        "depart": "societe" if not societes_dicts else ("bien" if not biens_dicts else None),
    }
