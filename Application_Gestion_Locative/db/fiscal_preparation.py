"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
from datetime import date
from urllib.parse import quote

from db.core import fetchall, fetchone, get_db_context
from db.fiscal.creances import recettes_dues, total_societe
from db.fiscal.exercice import bornes_exercice
from db.plancher import mois_plancher
from db.fiscal import (
    get_synthese_2044,
    get_associes,
    calculer_amortissements,
)
from db.fiscal.par_regime import TEXTE_REGIMES_CONTRADICTOIRES, regimes_contradictoires
from db.fiscal.refs_2072 import get_synthese_2072, points_provisoires_2072
from db.fiscal._commun import depenses_rattachees, euros_fr
from db.fiscal.amortissements import texte_dotation_non_calculee
from db.fiscal.encaissements import encaisse_societe

logger = logging.getLogger(__name__)

REGIMES_2026_CONNUS = frozenset({
    "2072-IR",
    "2065-IS",
    "LMNP-BIC",
    "mixte-BIC-2044",
})

MENTION_PREPARATION = (
    "Preparation fiscale -- a verifier avec expert-comptable. "
    "Ne remplace pas la declaration officielle."
)

LIBELLES_STATUT = {
    "prete":       {"label": "Prete",        "couleur": "success", "ordre": 0},
    "a_verifier":  {"label": "A verifier",   "couleur": "warning", "ordre": 1},
    "a_completer": {"label": "A completer",  "couleur": "warning", "ordre": 2},
    "non_prete":   {"label": "Non prete",    "couleur": "danger",  "ordre": 3},
}

CODE_LMNP_AUCUNE_RECETTE = "lmnp_aucune_recette"
REGIMES_LMNP_LMP = frozenset({"LMNP-BIC", "LMNP", "LMP"})
MESSAGE_LMNP_AUCUNE_RECETTE = "Aucune recette n'est comptée pour l'{exercice} : vérifiez les loyers appelés."
LIBELLE_LIEN_LMNP_AUCUNE_RECETTE = "Générer les loyers"

TEXTE_DEPENSES_HT_TTC = "Montants hors taxe quand la TVA est déductible, toutes taxes comprises sinon."

CODE_POINT_DEPENSES_A_CLASSER = "depenses_a_classer"
TEXTE_DEPENSES_A_CLASSER_UNE = ("1 dépense à classer ({montant}) ne figure sur aucune ligne : "
                                "ouvrez Dépenses et choisissez sa catégorie.")
TEXTE_DEPENSES_A_CLASSER_PLUSIEURS = ("{n} dépenses à classer ({montant}) ne figurent sur aucune ligne : "
                                      "ouvrez Dépenses et choisissez leur catégorie.")
LIBELLE_LIEN_DEPENSES_A_CLASSER = "Classer les dépenses"

CODE_POINT_RETENUES_A_CLASSER = "retenues_a_classer"
TEXTE_RETENUES_A_CLASSER_UNE = ("1 versement avec retenue à classer ({montant}) ne figure sur aucune ligne : "
                                "ouvrez la 2072 et classez sa retenue.")
TEXTE_RETENUES_A_CLASSER_PLUSIEURS = ("{n} versements avec retenue à classer ({montant}) ne figurent sur aucune ligne : "
                                      "ouvrez la 2072 et classez leurs retenues.")
LIBELLE_LIEN_RETENUES_A_CLASSER = "Voir la 2072"
LIBELLE_LIEN_EMPRUNT = "Ouvrir les emprunts"

def _points_hors_alertes_2072(synthese, id_societe, annee):
    """Documentation retirée de la version publique."""
    points = []
    a_classer = synthese.get("depenses_a_classer") or {}
    categories = a_classer.get("categories") or []
    nb = int(a_classer.get("nb_depenses") or 0)
    if nb > 0:
        montant = sum(int(c.get("montant") or 0) for c in categories if not c.get("versements"))
        modele = TEXTE_DEPENSES_A_CLASSER_UNE if nb == 1 else TEXTE_DEPENSES_A_CLASSER_PLUSIEURS
        points.append({
            "code": CODE_POINT_DEPENSES_A_CLASSER, "nombre": nb, "montant": montant,
            "message": modele.format(n=nb, montant=euros_fr(montant)),
            "lien": f"/depenses?id_societe={quote(str(id_societe), safe='')}&annee={int(annee)}",
            "libelle_lien": LIBELLE_LIEN_DEPENSES_A_CLASSER,
        })
    nb_retenues = int(a_classer.get("nb_retenues") or 0)
    if nb_retenues > 0:
        montant = sum(int(c.get("montant") or 0) for c in categories if c.get("versements"))
        modele = TEXTE_RETENUES_A_CLASSER_UNE if nb_retenues == 1 else TEXTE_RETENUES_A_CLASSER_PLUSIEURS
        points.append({
            "code": CODE_POINT_RETENUES_A_CLASSER, "nombre": nb_retenues, "montant": montant,
            "message": modele.format(n=nb_retenues, montant=euros_fr(montant)),
            "lien": f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={int(annee)}",
            "libelle_lien": LIBELLE_LIEN_RETENUES_A_CLASSER,
        })
    for alerte in synthese.get("alertes_emprunt") or []:
        points.append({
            "code": alerte.get("code") or "", "nombre": alerte.get("nombre", 0), "montant": alerte.get("montant", 0),
            "message": alerte.get("message") or "", "lien": alerte.get("lien") or "", "libelle_lien": LIBELLE_LIEN_EMPRUNT,
        })
    forme = synthese.get("point_forme")
    if forme:
        points.append({
            "code": forme["code"], "nombre": 1, "montant": 0, "message": forme["message"],
            "lien": forme["lien"], "libelle_lien": forme["libelle_lien"],
        })
    return points

def regime_effectif(soc):
    """Documentation retirée de la version publique."""
    if soc is None:
        return ""
    d = _row_to_dict(soc) or {}
    r2026 = (d.get("regime_fiscal_2026") or "").strip()
    if r2026:
        return r2026
    return (d.get("regime_fiscal") or "").strip()

def _row_to_dict(row):
    """Documentation retirée de la version publique."""
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return dict(row)

def _est_societe(regime):
    """Documentation retirée de la version publique."""
    return regime in {"2072-IR", "2065-IS"}

def _est_lmnp(regime):
    """Documentation retirée de la version publique."""
    return regime == "LMNP-BIC"

def _est_mixte(regime):
    """Documentation retirée de la version publique."""
    return regime == "mixte-BIC-2044"

def _collecter_biens(id_societe):
    """Documentation retirée de la version publique."""
    rows = fetchall(
        """
        SELECT id_bien, adresse_complete, usage_bien, taux_tva,
               valeur_achat, valeur_terrain, valeur_bati, valeur_mobilier
        FROM biens
        WHERE id_societe = ?
          AND (archive = 0 OR archive IS NULL)
        ORDER BY id_bien
        """,
        (id_societe,),
    )
    return [dict(r) for r in rows]

def _collecter_associes(id_societe):
    """Documentation retirée de la version publique."""
    return [a for a in get_associes(id_societe) if (a.get("statut") or "Actif") == "Actif"]

def _exercice_de_la_societe_is(id_societe, annee):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return bornes_exercice(conn, id_societe, annee)

def _collecter_loyers_encaisses(id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    from db.tva_saisie import loyers_sans_tva_calculee, loyers_tva_comprise

    r = (encaisse_societe(id_societe, *bornes, par_flux=True) if bornes
         else encaisse_societe(id_societe, int(annee), par_flux=True))
    with get_db_context() as conn:
        sans_tva_calculee = loyers_sans_tva_calculee(conn, r["par_flux"])
        tva_comprise = loyers_tva_comprise(conn, r["par_flux"])
    return {
        "ttc": r["ttc"], "loyer": r["loyer"], "provisions": r["provisions"], "tva": r["tva"],
        "sans_date": r["temoins"]["sans_date"],
        "a_confirmer": r["temoins"]["a_confirmer"],
        "sans_tva_calculee": sans_tva_calculee,
        "tva_comprise": tva_comprise,
    }

def _periode_dite(annee, pour_exercice):
    """Documentation retirée de la version publique."""
    return "de l'exercice" if pour_exercice else str(annee)

def _alertes_encaissements(annee, encaisse, pour_exercice=False):
    """Documentation retirée de la version publique."""
    alertes = []
    periode = _periode_dite(annee, pour_exercice)
    comprise = " TVA comprise" if encaisse["tva"] else ""
    sans_date = encaisse["sans_date"]
    if sans_date["nb"]:
        alertes.append(
            f"Loyers encaisses {periode} : {sans_date['nb']} loyer(s) compte(s) au mois facture "
            f"faute de date de paiement ({euros_fr(sans_date['montant'])}{comprise})."
        )
    a_confirmer = encaisse["a_confirmer"]
    if a_confirmer["nb"]:
        alertes.append(
            f"Loyers encaisses {periode} : {a_confirmer['nb']} loyer(s) compte(s) au mois facture "
            f"faute de preuve de paiement ({euros_fr(a_confirmer['montant'])}{comprise}) : "
            "date de paiement a confirmer."
        )
    sans_tva = encaisse["sans_tva_calculee"]
    if sans_tva["nb"]:
        alertes.append(
            f"Loyers encaisses {periode} : TVA non calculee sur {sans_tva['nb']} loyer(s) "
            f"({euros_fr(sans_tva['montant'])}). La TVA payee par le locataire, s'il y en a, est comptee dans les loyers."
        )
    tva_comprise = encaisse["tva_comprise"]
    if tva_comprise["nb"]:
        alertes.append(
            f"Loyers encaisses {periode} : {tva_comprise['nb']} loyer(s) saisi(s) TVA comprise "
            f"({euros_fr(tva_comprise['montant'])}). Leur TVA est comptee dans les loyers."
        )
    return alertes

def _collecter_depenses_par_categorie(id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    if bornes:
        groupes = {}
        with get_db_context() as conn:
            for d in depenses_rattachees(conn, id_societe, bornes[0], bornes[1]):
                cle = d["categorie"] or ""
                groupes[cle] = groupes.get(cle, 0) + int(d["part"] or 0)
        return [{"categorie": cle, "recuperable": 0, "total": groupes[cle]} for cle in sorted(groupes)]
    rows = fetchall(
        """
        SELECT COALESCE(categorie, '') AS categorie,
               COALESCE(recuperable, 0) AS recuperable,
               SUM(montant) AS total
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND archive = 0
        GROUP BY categorie, recuperable
        ORDER BY categorie
        """,
        (id_societe, str(annee)),
    )
    return [dict(r) for r in rows]

def _total_depenses(par_cat):
    """Documentation retirée de la version publique."""
    return sum(int(c["total"] or 0) for c in par_cat)

def _dotations_amortissements(biens, annee, bornes=None):
    """Documentation retirée de la version publique."""
    total, messages, en_echec = 0, [], []
    for b in biens:
        try:
            a = calculer_amortissements(b["id_bien"], annee, bornes=bornes)
            total += int(a.get("total_dotation") or 0)
        except Exception:
            logger.warning("Dotation non calculee pour le bien %s (annee %s)", b.get("id_bien"), annee, exc_info=True)
            messages.append(texte_dotation_non_calculee(b.get("adresse_complete") or b.get("id_bien")))
            en_echec.append(b.get("id_bien") or "")
    return total, messages, en_echec

def _total_amortissements(biens, annee, bornes=None):
    """Documentation retirée de la version publique."""
    return _dotations_amortissements(biens, annee, bornes)[0]

def _evaluer_statut(soc, regime, biens, associes, depenses_par_cat,
                    total_amort, loyers, annee, points_provisoires=None, dotations_non_calculees=None):
    """Documentation retirée de la version publique."""
    manques = []
    alertes = []

    details = []
    statut_courant = "prete"

    def _escalade(nouveau):
        nonlocal statut_courant
        if LIBELLES_STATUT[nouveau]["ordre"] > LIBELLES_STATUT[statut_courant]["ordre"]:
            statut_courant = nouveau

    nb_biens = len(biens)
    nb_associes = len(associes)
    siren = (soc.get("siren") or "").strip()
    assujetti_tva = int(soc.get("assujetti_tva") or 0)

    if not regime:
        manques.append("Regime fiscal 2026 non renseigne.")
        details.append({"code": "regime_absent", "gravite": "a_verifier"})
        _escalade("a_completer")

    elif regime not in REGIMES_2026_CONNUS:
        alertes.append(f"Regime '{regime}' non standard -- a clarifier.")
        details.append({"code": "regime_non_standard", "gravite": "a_verifier",
                        "regime": regime})
        _escalade("a_verifier")

    if _est_mixte(regime):
        alertes.append(
            "Regime mixte -- a clarifier (BIC + 2044). "
            "Affichage par defaut sur le volet 2044."
        )
        details.append({"code": "regime_mixte", "gravite": "a_verifier"})
        _escalade("a_verifier")

    if regimes_contradictoires(soc):
        manques.append(TEXTE_REGIMES_CONTRADICTOIRES)
        details.append({"code": "regimes_contradictoires", "gravite": "a_verifier"})
        _escalade("a_verifier")

    if _est_societe(regime) and nb_biens == 0:
        manques.append("Aucun bien rattache a la societe.")
        details.append({"code": "sans_bien", "gravite": "bloquant"})
        _escalade("non_prete")

    if _est_societe(regime) and nb_associes == 0:
        manques.append("Aucun associe actif declare (obligatoire pour SCI).")
        details.append({"code": "sans_associe", "gravite": "bloquant"})
        _escalade("non_prete")

    if _est_societe(regime) and not siren:
        manques.append("SIREN non renseigne (obligatoire pour societe).")
        details.append({"code": "sans_siren", "gravite": "bloquant"})
        _escalade("non_prete")

    if _est_lmnp(regime) and total_amort == 0 and nb_biens > 0:
        manques.append(
            "Aucun amortissement calcule (LMNP au reel : amortissements obligatoires)."
        )
        details.append({"code": "lmnp_sans_amortissement", "gravite": "a_verifier",
                        "id_bien": (biens[0].get("id_bien") or "") if biens else ""})
        _escalade("a_completer")

    if dotations_non_calculees:
        nombre = len(dotations_non_calculees)
        manques.append(
            "Dotation d'amortissement non calculée pour "
            + ("1 bien" if nombre == 1 else f"{nombre} biens") + " : à renseigner."
        )
        details.append({"code": "dotation_non_calculee", "gravite": "a_verifier", "nombre": nombre,
                        "id_bien": dotations_non_calculees[0] or ""})
        _escalade("a_completer")

    if regime == "2065-IS" and assujetti_tva == 1 and nb_biens > 0:
        from db.fiscal.tva_etat_bien import ETAT_A_RENSEIGNER as _ETAT_A_RENSEIGNER, etat_tva_bien as _etat_tva_bien
        from db.tva_nature_loyer import nature_loyer_tva as _nature_loyer_tva
        biens_commerciaux = [
            b for b in biens
            if (b.get("usage_bien") or "").strip() == "commercial"
        ]
        if biens_commerciaux:
            biens_sans_taux = [
                b for b in biens_commerciaux
                if not b.get("taux_tva")

                and _etat_tva_bien(True, b.get("taux_tva"), b.get("usage_bien"), 0,
                                   _nature_loyer_tva(b.get("id_bien"), soc.get("id_societe")), False)[0] == _ETAT_A_RENSEIGNER
            ]
            if biens_sans_taux:
                manques.append(
                    f"{len(biens_sans_taux)} bien(s) commercial(aux) sans taux_tva "
                    "(SCI IS assujettie TVA)."
                )
                details.append({"code": "tva_sans_taux", "gravite": "a_verifier",
                                "nombre": len(biens_sans_taux),
                                "id_bien": biens_sans_taux[0].get("id_bien") or ""})
                _escalade("a_completer")
        else:

            alertes.append(
                "Societe assujettie TVA mais aucun bien commercial : "
                "parametre TVA a verifier."
            )
            details.append({"code": "tva_sans_bien_commercial", "gravite": "a_verifier"})
            _escalade("a_verifier")

    total_dep = _total_depenses(depenses_par_cat)
    if nb_biens > 0 and total_dep == 0:
        manques.append(
            f"Aucune depense {_periode_dite(annee, regime == '2065-IS')} saisie alors que des biens existent."
        )
        details.append({"code": "sans_depense", "gravite": "a_verifier"})
        _escalade("a_completer")

    for point in points_provisoires or []:

        if point["code"] == "parts_associes_incoherentes" and _est_societe(regime) and nb_associes == 0:
            continue
        alertes.append(point["message"])
        details.append({

            "code": point["code"], "gravite": "information" if point.get("information") else "a_verifier",
            "nombre": point.get("nombre", 0), "montant": point.get("montant", 0),
            "id_travaux": point.get("id_travaux", ""),

            "id_depense": point.get("id_depense", ""),
            "categorie": point.get("categorie", ""),

            "biens": point.get("biens", []),

            "message": point.get("message", ""), "lien": point.get("lien", ""), "libelle_lien": point.get("libelle_lien", ""),
        })
        if not point.get("information"):
            _escalade("a_verifier")

    return {
        "statut":  statut_courant,
        "manques": manques,
        "alertes": alertes,
        "details": details,
    }

def _point_aucune_recette(id_societe, annee):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        exercice = bornes_exercice(conn, id_societe, annee)
        appele = total_societe(recettes_dues(conn, id_societe, exercice["debut_flux"], exercice["fin"]))["total"]
        mois = max(exercice["debut_flux"][:7], mois_plancher(conn))
    if appele > 0:
        return None
    return {
        "code": CODE_LMNP_AUCUNE_RECETTE, "nombre": 0, "montant": 0,
        "message": MESSAGE_LMNP_AUCUNE_RECETTE.format(exercice=exercice["libelle"].lower()),
        "lien": f"/flux/generer?mois={mois}", "libelle_lien": LIBELLE_LIEN_LMNP_AUCUNE_RECETTE,
    }

def get_preparation_fiscale(id_societe, annee=None, resultat=None):
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = date.today().year - 1
    annee = int(annee)

    soc_row = fetchone("SELECT * FROM societes WHERE id_societe=?", (id_societe,))
    if soc_row is None:
        return None
    soc = dict(soc_row)

    regime = regime_effectif(soc)
    if (soc.get("regime_fiscal_2026") or "").strip():
        regime_source = "2026"
    elif (soc.get("regime_fiscal") or "").strip():
        regime_source = "historique"
    else:
        regime_source = "absent"

    exercice = _exercice_de_la_societe_is(id_societe, annee) if regime == "2065-IS" else None
    bornes = (exercice["debut"], exercice["fin"]) if exercice else None

    biens = _collecter_biens(id_societe)
    associes = _collecter_associes(id_societe)
    encaisse = _collecter_loyers_encaisses(id_societe, annee, bornes)
    loyers = encaisse["loyer"] + encaisse["provisions"]
    depenses = _collecter_depenses_par_categorie(id_societe, annee, bornes)
    amort, dotations_non_calculees, biens_dotation_en_echec = _dotations_amortissements(biens, annee, bornes) if (
        _est_lmnp(regime) or regime == "2065-IS"
    ) else (0, [], [])

    points_provisoires = []
    if regime == "2072-IR":

        synthese = get_synthese_2072(id_societe, annee, resultat=resultat)
        points_provisoires = (points_provisoires_2072(id_societe, annee, resultat=resultat, synthese=synthese)
                              if synthese is not None else None)
        if points_provisoires is None:
            points_provisoires = (get_synthese_2044(id_societe, annee, resultat=resultat) or {}).get("alertes_provisoires") or []
        else:
            points_provisoires = points_provisoires + _points_hors_alertes_2072(synthese, id_societe, annee)
    elif regime in REGIMES_LMNP_LMP and biens:
        point = _point_aucune_recette(id_societe, annee)
        points_provisoires = [point] if point else []
    elif exercice and exercice.get("point"):

        points_provisoires = [exercice["point"]]

    diag = _evaluer_statut(
        soc, regime, biens, associes, depenses, amort, loyers, annee,
        points_provisoires=points_provisoires,
        dotations_non_calculees=biens_dotation_en_echec,
    )
    diag["alertes"] = (list(diag["alertes"]) + _alertes_encaissements(annee, encaisse, pour_exercice=exercice is not None)
                       + dotations_non_calculees)

    from db.factures_reparties import alertes_preparation as _alertes_factures_reparties
    diag["alertes"] = diag["alertes"] + _alertes_factures_reparties(id_societe, annee, bornes=bornes)

    if regime == "2072-IR":
        lien = "2072"
    elif regime == "2065-IS":
        lien = "2065"
    elif regime == "LMNP-BIC":
        lien = "BIC"
    elif regime == "mixte-BIC-2044":

        lien = "2044"
    else:
        lien = ""

    dossier = {
        "societe":          soc,
        "annee":            annee,
        "regime":           regime,
        "regime_source":    regime_source,
        "statut":           diag["statut"],
        "statut_libelle":   LIBELLES_STATUT[diag["statut"]],
        "manques":          diag["manques"],
        "alertes":          diag["alertes"],
        "details_manques":  diag["details"],
        "mention":          MENTION_PREPARATION,
        "nb_biens":         len(biens),
        "nb_associes":      len(associes),
        "biens":            biens,
        "associes":         associes,
        "loyers_encaisses": loyers,
        "tva_encaissee":    encaisse["tva"],
        "loyers_encaisses_sans_date": encaisse["sans_date"],
        "loyers_encaisses_a_confirmer": encaisse["a_confirmer"],
        "loyers_sans_tva_calculee": encaisse["sans_tva_calculee"],
        "loyers_tva_comprise": encaisse["tva_comprise"],
        "depenses":        depenses,
        "depenses_total":   _total_depenses(depenses),
        "amortissements":   amort,
        "lien_formulaire":  lien,
    }
    if exercice:
        dossier["exercice"] = exercice
        dossier["mention_depenses"] = TEXTE_DEPENSES_HT_TTC
    if dotations_non_calculees:
        dossier["amortissements_a_renseigner"] = True
    return dossier

def get_preparation_toutes_societes(annee=None, calculs_ir=None):
    """Documentation retirée de la version publique."""
    if annee is None:
        annee = date.today().year - 1
    annee = int(annee)

    rows = fetchall(
        """
        SELECT id_societe FROM societes
        WHERE (archive = 0 OR archive IS NULL)
        ORDER BY nom_societe
        """,
    )
    dossiers = []
    for r in rows:
        d = get_preparation_fiscale(r["id_societe"], annee, resultat=(calculs_ir or {}).get(r["id_societe"]))
        if d is not None:
            dossiers.append(d)

    dossiers.sort(key=lambda d: (
        -LIBELLES_STATUT[d["statut"]]["ordre"],
        (d["societe"].get("nom_societe") or "").lower(),
    ))
    return dossiers

def _format_centimes(valeur):
    """Documentation retirée de la version publique."""
    return f"{(int(valeur or 0) / 100):.2f}"

def construire_export_csv(id_societe, annee=None):
    """Documentation retirée de la version publique."""
    dossier = get_preparation_fiscale(id_societe, annee)
    if dossier is None:
        return None

    lignes = []
    soc = dossier["societe"]

    lignes.append("Section;Cle;Valeur")
    lignes.append(f"Entete;Societe;{soc.get('nom_societe', '')}")
    lignes.append(f"Entete;SIREN;{soc.get('siren', '') or ''}")
    lignes.append(f"Entete;Annee;{dossier['annee']}")
    exercice = dossier.get("exercice")
    sur_la_periode = "sur l'exercice" if exercice else f"en {dossier['annee']}"
    de_la_periode = "de l'exercice" if exercice else str(dossier["annee"])
    if exercice:

        lignes.append(f"Entete;Exercice;{exercice['libelle']}")
    lignes.append(f"Entete;Regime;{dossier['regime'] or 'non renseigne'}")
    lignes.append(f"Entete;Statut;{dossier['statut_libelle']['label']}")
    lignes.append(f"Entete;Mention;{MENTION_PREPARATION}")
    if dossier.get("mention_depenses"):
        lignes.append(f"Entete;Depenses;{dossier['mention_depenses']}")
    for m in dossier["manques"]:
        lignes.append(f"Entete;Manque;{m}")
    for a in dossier["alertes"]:
        lignes.append(f"Entete;Alerte;{a}")

    lignes.append("")
    lignes.append("Loyers;Type;Montant_centimes;Montant_euros")
    lignes.append(
        f"Loyers;Encaisses {sur_la_periode} (loyers et provisions, date de paiement);"
        f"{int(dossier['loyers_encaisses'])};"
        f"{_format_centimes(dossier['loyers_encaisses'])}"
    )
    if dossier["tva_encaissee"]:
        lignes.append(
            f"Loyers;TVA encaissee {sur_la_periode} (en plus des loyers et provisions, date de paiement);"
            f"{int(dossier['tva_encaissee'])};"
            f"{_format_centimes(dossier['tva_encaissee'])}"
        )
    comprise = ", TVA comprise" if dossier["tva_encaissee"] else ""
    sans_date = dossier["loyers_encaisses_sans_date"]
    if sans_date["nb"]:
        lignes.append(
            f"Loyers;Dont comptes au mois facture faute de date{comprise};"
            f"{int(sans_date['montant'])};{_format_centimes(sans_date['montant'])}"
        )
    a_confirmer = dossier["loyers_encaisses_a_confirmer"]
    if a_confirmer["nb"]:
        lignes.append(
            f"Loyers;Dont comptes au mois facture a confirmer{comprise} (preuve de paiement absente);"
            f"{int(a_confirmer['montant'])};{_format_centimes(a_confirmer['montant'])}"
        )

    lignes.append("")
    lignes.append("Depenses;Categorie;Recuperable;Montant_centimes;Montant_euros")
    for d in dossier["depenses"]:
        cat = (d["categorie"] or "(non categorisee)").replace(";", ",")
        recup = "oui" if int(d["recuperable"] or 0) == 1 else "non"
        lignes.append(
            f"Depenses;{cat};{recup};"
            f"{int(d['total'] or 0)};{_format_centimes(d['total'])}"
        )
    if not dossier["depenses"]:
        lignes.append("Depenses;(aucune);;0;0.00")

    lignes.append("")
    lignes.append("Biens;ID;Adresse;Usage;Valeur_achat_euros")
    for b in dossier["biens"]:
        adresse = (b.get("adresse_complete") or "").replace(";", ",")
        usage = (b.get("usage_bien") or "").replace(";", ",")
        lignes.append(
            f"Biens;{b['id_bien']};{adresse};{usage};"
            f"{_format_centimes(b.get('valeur_achat'))}"
        )
    if not dossier["biens"]:
        lignes.append("Biens;(aucun);;;0.00")

    if dossier["regime"] == "2072-IR":
        lignes.append("")
        lignes.append("Associes;ID;Nom;Qualite;Nb_parts;Pourcentage")
        for a in dossier["associes"]:
            nom = (a.get("nom_complet") or "").replace(";", ",")
            qual = (a.get("qualite") or "").replace(";", ",")
            lignes.append(
                f"Associes;{a.get('id_associe', '')};{nom};{qual};"
                f"{int(a.get('nb_parts') or 0)};"
                f"{a.get('pourcentage') or 0}"
            )
        if not dossier["associes"]:
            lignes.append("Associes;(aucun);;;0;0")

    if dossier["regime"] in ("LMNP-BIC", "2065-IS"):
        lignes.append("")
        lignes.append("Amortissements;Type;Montant_centimes;Montant_euros")
        if dossier.get("amortissements_a_renseigner"):
            lignes.append(f"Amortissements;Dotation totale {de_la_periode};a renseigner;a renseigner")
        else:
            lignes.append(
                f"Amortissements;Dotation totale {de_la_periode};"
                f"{int(dossier['amortissements'])};"
                f"{_format_centimes(dossier['amortissements'])}"
            )

    return "\r\n".join(lignes) + "\r\n"
