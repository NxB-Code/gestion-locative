"""Documentation retirée de la version publique."""
from __future__ import annotations

import logging
from urllib.parse import quote

from services.comptes_exercices import (
    exercice_creable,
    libelle_bouton_creer_exercice,
    message_trop_lointain,
)

CODES_A_FAIRE = frozenset({
    "creer_exercice", "initialiser_socle", "valider_exercice",
    "rattacher_mouvements", "rapprocher_releve", "associer_loyers",
    "associer_justificatif", "rapprocher_regularisation",
    "rattacher_depenses", "saisir_depense", "ajouter_pieces", "verifier_pieces",
    "regime", "regime_mixte", "siren", "associes", "mode_suivi", "tva", "taux_tva",
    "rattacher_bien", "amortissement", "date_paiement", "reintegration_copro", "part_teom",
    "constat_225", "deduction_ancienne", "part_fonds_travaux",
})

def _q(valeur) -> str:
    return quote(str(valeur if valeur is not None else ""), safe="")

def _safe_int(valeur) -> int:
    try:
        return int(valeur)
    except (TypeError, ValueError):
        try:
            return int(float(valeur))
        except (TypeError, ValueError):
            return 0

def _url(chemin: str, parametres=(), a_faire: str = "", ancre: str = "") -> str:
    """Documentation retirée de la version publique."""
    morceaux = [f"{cle}={_q(val)}" for cle, val in parametres if val not in (None, "")]
    if a_faire:
        morceaux.append(f"a_faire={_q(a_faire)}")
    url = chemin + (("?" + "&".join(morceaux)) if morceaux else "")
    return url + (f"#{ancre}" if ancre else "")

def pluriel(nombre: int, singulier: str, pluriel_: str) -> str:
    """Documentation retirée de la version publique."""
    n = _safe_int(nombre)
    return f"{n} {singulier if n == 1 else pluriel_}"

def montant_fr(centimes) -> str:
    """Documentation retirée de la version publique."""
    valeur = abs(_safe_int(centimes)) / 100
    texte = f"{valeur:,.2f}".replace(",", " ").replace(".", ",")
    return f"{texte}\u00a0€"

def slug_ancre(id_societe) -> str:
    """Documentation retirée de la version publique."""
    brut = "".join(c if (c.isalnum() or c in "-_") else "-" for c in str(id_societe or ""))
    return brut or "societe"

def _geste(bouton: str = "", url: str = "", a_faire: str = "") -> dict:
    return {"bouton": bouton, "url": url, "a_faire": a_faire}

def situation_exercice_manquant(id_societe, annee) -> dict:
    """Documentation retirée de la version publique."""
    annee_int = _safe_int(annee)
    id_societe = (id_societe or "").strip()
    comptable = {
        "cas": "comptable", "annee_bouton": None, "a_faire": f"voyez {annee_int} avec votre comptable.",
        "message": (
            f"Aucun exercice comptable ne couvre {annee_int} ; le logiciel ne crée que l'exercice qui suit le "
            f"dernier : demandez à votre comptable la balance de {annee_int}."
        ),
    }
    if not id_societe:
        return comptable
    try:
        creable = exercice_creable(id_societe)
    except Exception:
        logging.exception("exercice manquant : l'exercice à créer de %s n'a pas pu être calculé", id_societe)
        return comptable
    refus = creable["refus"]
    if refus and refus["code"] == "societe":
        return {"cas": "refus", "annee_bouton": None, "message": refus["message"], "a_faire": refus["message"]}
    if annee_int < creable["annee"]:
        return comptable
    if refus:
        message = message_trop_lointain(annee_int) if refus["code"] == "trop_lointain" else refus["message"]
        return {"cas": "refus", "annee_bouton": None, "message": message, "a_faire": message}
    cas = "creer" if annee_int == creable["annee"] else "creer_avant"
    return {"cas": cas, "annee_bouton": creable["annee"], "message": "", "a_faire": ""}

def geste_point(code: str, id_societe: str, annee, contexte: dict | None = None) -> dict:
    """Documentation retirée de la version publique."""
    ctx = contexte or {}
    id_societe = (id_societe or "").strip()
    annee_int = _safe_int(annee)
    soc = _q(id_societe)

    if code == "socle_fiscal_p5":
        return _geste(
            "Compléter les données de base",
            _url("/fiscal/preparation", [("annee", annee_int)],
                 ancre=f"fiche-{slug_ancre(id_societe)}") if id_societe else "",
        )
    if code == "mode_suivi_reduit":
        return _geste(
            "Choisir le suivi complet",
            _url(f"/societes/{soc}/modifier", [], "mode_suivi", "mode_suivi_defaut")
            if id_societe else "",
        )
    if code == "reserve_prioritaire_absente":
        return _geste()

    if code == "cockpit_indisponible":
        return _geste(a_faire=(
            "recharger cette page ; si le message revient, noter l'heure et "
            "signaler le problème avant de poursuivre."))

    if code == "exercice_manquant":
        situation = situation_exercice_manquant(id_societe, annee_int)
        if situation["cas"] in ("creer", "creer_avant"):
            return _geste(
                libelle_bouton_creer_exercice(situation["annee_bouton"]),
                _url("/comptabilite/socle", [("id_societe", id_societe)], "creer_exercice"),
            )
        return _geste(a_faire=situation["a_faire"])
    if code == "exercice_a_arbitrer":
        exercice = ctx.get("exercice") or {}
        return _geste(
            f"Valider l'exercice {annee_int}",
            _url("/comptabilite/socle",
                 [("id_societe", id_societe), ("id", exercice.get("id_exercice") or "")],
                 "valider_exercice") if id_societe else "",
        )
    if code == "compte_bancaire_manquant":
        return _geste(
            "Ajouter un compte bancaire",
            _url("/comptabilite/socle", [("id_societe", id_societe)], "initialiser_socle")
            if id_societe else "",
        )

    if code == "mouvements_bancaires_a_rattacher":
        return _geste(
            "Rattacher les mouvements",
            _url(f"/comptabilite/cockpit/{soc}", [("annee", annee_int or "")],
                 "rattacher_mouvements") if id_societe else "",
        )
    if code == "releve_bancaire_non_rapproche":
        return _geste(
            "Rapprocher les lignes",
            _url("/rapprochement", [("id_societe", id_societe)], "rapprocher_releve")
            if id_societe else "",
        )
    if code == "flux_non_rapproches":
        return _geste(
            "Associer les loyers",
            _url("/comptabilite/rapprochements",
                 [("id_societe", id_societe), ("annee", annee_int or "")],
                 "associer_loyers") if id_societe else "",
        )
    if code == "justificatifs_sans_mouvement":
        id_doc = ctx.get("premier_justificatif") or ""
        if id_doc:
            return _geste(
                "Associer le justificatif",
                _url(f"/rapprochement/document/{_q(id_doc)}", [], "associer_justificatif"),
            )
        return _geste(a_faire=(
            "ouvrir chaque justificatif avec un montant et l'associer au paiement "
            "bancaire correspondant."))
    if code == "regularisations_a_rapprocher":
        id_reg = ctx.get("premiere_regularisation") or ""
        if id_reg:
            return _geste(
                "Rapprocher la régularisation",
                _url(f"/rapprochement/regularisation/{_q(id_reg)}", [],
                     "rapprocher_regularisation"),
            )
        return _geste(a_faire=(
            "ouvrir chaque régularisation de charges de l'année et la rapprocher "
            "du paiement correspondant."))

    if code in ("depenses_sans_bien", "depenses_sans_bien_indisponible"):
        return _geste(
            "Rattacher les dépenses",
            _url("/depenses",
                 [("sans_bien", 1), ("id_societe", id_societe), ("annee", annee_int or "")],
                 "rattacher_depenses") if id_societe else "",
        )

    if code == "documents_manquants":
        id_bien = ctx.get("bien_documents_manquants") or ""
        if id_bien:
            return _geste(
                "Ajouter les pièces",
                _url(f"/biens/{_q(id_bien)}/checklist-documents", [], "ajouter_pieces"),
            )
        return _geste(a_faire=(
            "ouvrir la fiche de chaque bien, onglet pièces à fournir, et ajouter "
            "les documents manquants."))
    if code == "documents_a_verifier":
        id_bien = ctx.get("bien_documents_incertains") or ""
        if id_bien:
            return _geste(
                "Vérifier les pièces",
                _url(f"/biens/{_q(id_bien)}/checklist-documents", [], "verifier_pieces"),
            )
        return _geste(a_faire=(
            "ouvrir la fiche de chaque bien, onglet pièces à fournir, et confirmer "
            "les documents signalés incertains."))
    if code == "documents_obligatoires_indisponibles":
        return _geste(a_faire=(
            "ouvrir la fiche de chaque bien, onglet pièces à fournir, et vérifier "
            "à la main qu'il ne manque aucun document."))

    return _geste(a_faire=(
        "ouvrir la page concernée de la comptabilité et vérifier ce point à la main."))

def phrase_point(code: str, compteur, contexte: dict | None = None, annee=None) -> str:
    """Documentation retirée de la version publique."""
    ctx = contexte or {}
    n = _safe_int(compteur)
    annee_int = _safe_int(annee)
    if code == "cockpit_indisponible":
        return "Les contrôles de pièces n'ont pas pu être chargés"
    if code == "exercice_manquant":
        return f"Aucun exercice comptable {annee_int}"
    if code == "exercice_a_arbitrer":
        exercice = ctx.get("exercice") or {}
        nom = exercice.get("libelle") or exercice.get("id_exercice") or str(annee_int)
        return f"L'exercice « {nom} » n'est pas encore validé"
    if code == "compte_bancaire_manquant":
        return "Aucun compte bancaire actif"
    if code == "mouvements_bancaires_a_rattacher":
        mvt = ctx.get("mouvements") or {}
        morceaux = [
            f"{_safe_int(mvt.get('sans_compte'))} sans compte",
            f"{_safe_int(mvt.get('sans_exercice'))} sans exercice",
        ]
        if _safe_int(mvt.get("incoherences")) > 0:
            morceaux.append(f"{_safe_int(mvt.get('incoherences'))} incohérent(s)")
        return "Mouvements bancaires à rattacher : " + ", ".join(morceaux)
    if code == "releve_bancaire_non_rapproche":
        return pluriel(n, "ligne bancaire non rapprochée", "lignes bancaires non rapprochées")
    if code == "flux_non_rapproches":
        return pluriel(n, "loyer encaissé sans ligne bancaire correspondante",
                       "loyers encaissés sans ligne bancaire correspondante")
    if code == "justificatifs_sans_mouvement":
        return pluriel(n, "justificatif avec montant sans paiement associé",
                       "justificatifs avec montant sans paiement associé")
    if code == "regularisations_a_rapprocher":
        return pluriel(n, "régularisation de charges à rapprocher",
                       "régularisations de charges à rapprocher")
    if code == "depenses_sans_bien":
        base = pluriel(n, "dépense sans bien", "dépenses sans bien")
        impact = _safe_int(ctx.get("impact_centimes"))
        return f"{base} ({montant_fr(impact)})" if impact else base
    if code == "depenses_sans_bien_indisponible":
        return "Les dépenses sans bien n'ont pas pu être contrôlées"
    if code == "documents_manquants":
        return pluriel(n, "pièce obligatoire manquante", "pièces obligatoires manquantes")
    if code == "documents_a_verifier":
        return pluriel(n, "pièce à confirmer", "pièces à confirmer")
    if code == "documents_obligatoires_indisponibles":
        return "Les pièces obligatoires n'ont pas pu être contrôlées"
    if code == "mode_suivi_reduit":
        return "Contrôles détaillés masqués par le mode de suivi de la société"
    if code == "socle_fiscal_p5":
        return "Données de base à compléter"
    return "Point à vérifier"

def geste_donnee_base(detail: dict, id_societe: str, annee) -> dict:
    """Documentation retirée de la version publique."""
    code = (detail or {}).get("code") or ""
    id_societe = (id_societe or "").strip()
    soc = _q(id_societe)
    modifier = f"/societes/{soc}/modifier"
    if not id_societe:
        return _geste(a_faire="ouvrir la fiche de la société et compléter ce point.")
    if code in ("regime_absent", "regime_non_standard", "regimes_contradictoires"):
        return _geste("Choisir le régime", _url(modifier, [], "regime"))
    if code == "regime_mixte":
        return _geste("Voir le régime", _url(modifier, [], "regime_mixte"),
                      a_faire="vérifier avec votre comptable ; le logiciel présente la 2044 par défaut.")
    if code == "sans_bien":
        return _geste("Rattacher un bien", _url("/biens", [], "rattacher_bien"))
    if code == "sans_associe":
        return _geste("Ajouter un associé", _url(modifier, [], "associes", "associes"))
    if code == "sans_siren":
        return _geste("Saisir le SIREN", _url(modifier, [], "siren", "siren"))
    if code in ("lmnp_sans_amortissement", "dotation_non_calculee"):
        id_bien = detail.get("id_bien") or ""
        if id_bien:
            return _geste("Calculer l'amortissement",
                          _url(f"/biens/{_q(id_bien)}/amortissement", [], "amortissement"))
        return _geste(a_faire="rattacher un bien à la société avant de calculer son amortissement.")
    if code == "tva_sans_taux":
        id_bien = detail.get("id_bien") or ""
        if id_bien:
            return _geste("Renseigner la TVA",
                          _url(f"/biens/{_q(id_bien)}/modifier", [], "taux_tva", "taux_tva"))
        return _geste(a_faire="renseigner le taux de TVA de chaque bien commercial.")
    if code == "tva_sans_bien_commercial":
        return _geste("Revoir la TVA", _url(modifier, [], "tva", "assujetti_tva"))
    if code == "sans_depense":
        return _geste("Saisir une dépense",
                      _url("/depenses/ajouter", [("id_societe", id_societe)], "saisir_depense"))

    if code == "travaux_sans_date_paiement":
        id_travaux = detail.get("id_travaux") or ""
        if _safe_int(detail.get("nombre")) == 1 and id_travaux:
            return _geste("Saisir la date de paiement",
                          _url(f"/travaux/{_q(id_travaux)}/modifier", [], "date_paiement"))
        return _geste("Saisir les dates de paiement",
                      _url("/travaux", [("societe", id_societe), ("annee", annee)], "date_paiement"))

    if code == "travaux_depense_a_confirmer":
        return _geste("Confirmer",
                      _url("/depenses", [("id_societe", id_societe), ("annee", annee)], "lien_travaux"))
    if code == "copro_n1_inconnue":
        return _geste("Saisir la régularisation",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "reintegration_copro"))

    if code == "part_teom_non_saisie":
        id_depense = detail.get("id_depense") or ""
        if _safe_int(detail.get("nombre")) == 1 and id_depense:
            return _geste("Saisir la part TEOM",
                          _url(f"/depenses/{_q(id_depense)}/modifier", [], "part_teom", "part_teom"))
        return _geste("Saisir les parts TEOM",
                      _url("/depenses", [("id_societe", id_societe), ("annee", annee),
                                         ("categorie", detail.get("categorie") or "")], "part_teom"))

    if code == "part_fonds_travaux_non_saisie":
        return _geste("Renseigner le fonds de travaux",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "part_fonds_travaux", "fonds-travaux"))

    if code in ("constat_depart_a_valider", "constat_vacance_a_valider"):
        return _geste("Valider le constat",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "constat_225", "constats-225"))
    if code == "vente_date_inconnue":
        return _geste("Vérifier la vacance",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "constat_225", "constats-225"))
    if code == "constat_a_revoir":
        return _geste("Revoir le constat",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "constat_225", "constats-225"))
    if code == "bail_non_saisi":
        return _geste("Voir ces biens",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "constat_225", "constats-225"))
    if code == "depart_sans_date":
        return _geste("Voir les locataires",
                      _url(f"/fiscal/2072/{soc}", [("annee", annee)], "constat_225", "constats-225"))
    if code == "deduction_ancienne_regle":
        return _geste("Voir ces dépenses",
                      _url("/depenses", [("id_societe", id_societe), ("annee", annee),
                                         ("q", "Régularisation de charges")], "deduction_ancienne"))

    if code == "travaux_avant_premiere_location":
        biens = [b for b in (detail.get("biens") or []) if b]
        if len(biens) == 1:
            return _geste("Indiquer depuis quand le bien est destiné à la location",
                          _url(f"/biens/{_q(biens[0])}/modifier", [], "", "mise-en-location"))
        return _geste("Indiquer depuis quand les biens sont destinés à la location", "/biens")

    lien, libelle = ((detail or {}).get("lien") or "").strip(), ((detail or {}).get("libelle_lien") or "").strip()
    if lien.startswith("/") and libelle:
        return _geste(libelle, lien)
    return _geste(a_faire="ouvrir la fiche de la société et compléter ce point.")

def phrase_donnee_base(detail: dict, annee=None) -> str:
    """Documentation retirée de la version publique."""
    code = (detail or {}).get("code") or ""
    if code == "regime_absent":
        return "Régime fiscal non renseigné"
    if code == "regime_non_standard":
        return f"Régime « {detail.get('regime') or '?'} » non reconnu"
    if code == "regimes_contradictoires":
        from db.fiscal.par_regime import TEXTE_REGIMES_CONTRADICTOIRES
        return TEXTE_REGIMES_CONTRADICTOIRES
    if code == "regime_mixte":
        return "Revenus mixtes : biens nus en 2044, biens meublés en BIC"
    if code == "sans_bien":
        return "Aucun bien rattaché à la société"
    if code == "sans_associe":
        return "Aucun associé actif (obligatoire pour une SCI)"
    if code == "sans_siren":
        return "SIREN non renseigné"
    if code == "lmnp_sans_amortissement":
        return "Aucun amortissement calculé (obligatoire en LMNP au réel)"
    if code == "dotation_non_calculee":
        return pluriel(detail.get("nombre"), "bien dont la dotation d'amortissement n'a pas pu être calculée",
                       "biens dont la dotation d'amortissement n'a pas pu être calculée")
    if code == "tva_sans_taux":
        return pluriel(detail.get("nombre"), "bien commercial sans taux de TVA",
                       "biens commerciaux sans taux de TVA")
    if code == "tva_sans_bien_commercial":
        return "Société assujettie à la TVA mais aucun bien commercial"
    if code == "sans_depense":
        return f"Aucune dépense {_safe_int(annee)} saisie alors que des biens existent"
    if code == "travaux_sans_date_paiement":
        base = pluriel(detail.get("nombre"), "travail sans date de paiement",
                       "travaux sans date de paiement")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)}), non déduit(s)" if montant else base
    if code == "travaux_depense_a_confirmer":
        base = pluriel(detail.get("nombre"), "dépense de travaux à confirmer",
                       "dépenses de travaux à confirmer")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)})" if montant else base
    if code == "part_teom_non_saisie":
        base = pluriel(detail.get("nombre"), "taxe foncière sans part TEOM saisie",
                       "taxes foncières sans part TEOM saisie")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)}), TEOM comprise dans la ligne 227" if montant else base
    if code == "part_fonds_travaux_non_saisie":
        base = pluriel(detail.get("nombre"), "appel de copropriété sans part « fonds de travaux » renseignée",
                       "appels de copropriété sans part « fonds de travaux » renseignée")
        montant = _safe_int(detail.get("montant"))
        return (f"{base} ({montant_fr(montant)}), fonds de travaux compris dans la ligne des provisions pour charges "
                "de copropriété") if montant else base
    if code == "copro_n1_inconnue":
        return (f"Provisions de copropriété déduites en {_safe_int(annee) - 1} : inconnues "
                "(ligne 14 de la 2072)")

    if code == "constat_depart_a_valider":
        return pluriel(detail.get("nombre"), "départ de locataire sans constat de charges non récupérées (ligne 225)",
                       "départs de locataires sans constat de charges non récupérées (ligne 225)")
    if code == "constat_vacance_a_valider":
        base = pluriel(detail.get("nombre"), "bien vacant sans constat de charges non récupérées",
                       "biens vacants sans constat de charges non récupérées")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)} de charges récupérables payées)" if montant else base
    if code == "vente_date_inconnue":
        return pluriel(detail.get("nombre"), "bien vendu : la date de vente n'est pas connue, vérifiez la vacance proposée",
                       "biens vendus : la date de vente n'est pas connue, vérifiez la vacance proposée")
    if code == "constat_a_revoir":
        base = pluriel(detail.get("nombre"), "constat de charges non récupérées à revoir",
                       "constats de charges non récupérées à revoir")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)} toujours compté)" if montant else base
    if code == "bail_non_saisi":
        return pluriel(detail.get("nombre"), "bien sans locataire enregistré : vacance réelle ou bail non saisi ?",
                       "biens sans locataire enregistré : vacance réelle ou bail non saisi ?")
    if code == "depart_sans_date":
        return pluriel(detail.get("nombre"), "locataire sorti sans date de départ lisible",
                       "locataires sortis sans date de départ lisible")
    if code == "deduction_ancienne_regle":
        base = pluriel(detail.get("nombre"), "dépense de régularisation de l'ancienne règle à vérifier",
                       "dépenses de régularisation de l'ancienne règle à vérifier")
        montant = _safe_int(detail.get("montant"))
        return f"{base} ({montant_fr(montant)})" if montant else base

    if code == "travaux_avant_premiere_location":
        base = pluriel(detail.get("nombre"), "charge de travaux payée avant la première location",
                       "charges de travaux payées avant la première location")
        nb_biens = len([b for b in (detail.get("biens") or []) if b])
        cible = " du bien" if nb_biens == 1 else (f" de {nb_biens} biens" if nb_biens > 1 else "")
        montant = _safe_int(detail.get("montant"))
        suite = f" ({montant_fr(montant)})" if montant else ""
        deduite = "déduite" if _safe_int(detail.get("nombre")) == 1 else "déduites"
        return f"{base}{cible}{suite}, {deduite} : gardez la preuve de la recherche d'un locataire"

    return ((detail or {}).get("message") or "").strip() or "Donnée de base à compléter"
