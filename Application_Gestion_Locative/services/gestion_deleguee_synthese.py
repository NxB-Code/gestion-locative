"""Documentation retirée de la version publique."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from db.core import fetchall, fetchone

SEUIL_CRG_AVERTISSEMENT_JOURS = 60
SEUIL_CRG_CRITIQUE_JOURS = 90

MOIS_ANNEE = [f"{m:02d}" for m in range(1, 13)]

MOIS_FR = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)

_MOTIF_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

TOLERANCE_ECART_CENTIMES = 100

def calculer_ecart_versement(versement):
    """Documentation retirée de la version publique."""
    v = _row_to_dict(versement) or {}
    brut = int(v.get('loyer_brut_encaisse') or 0)
    hon = int(v.get('honoraires_gestionnaire') or 0)
    ret = int(v.get('autres_retenues') or 0)
    net = int(v.get('montant_net_recu') or 0)
    attendu = brut - hon - ret
    motif = (v.get('motif_ecart') or '').strip()
    en_ecart = net != 0 and attendu != net
    ecart = attendu - net
    return {
        'en_ecart': en_ecart,
        'justifie': en_ecart and bool(motif),
        'motif_requis': en_ecart and abs(ecart) > TOLERANCE_ECART_CENTIMES and not motif,
        'brut': brut,
        'honoraires': hon,
        'retenues': ret,
        'net': net,
        'attendu': attendu,
        'ecart': ecart,
        'motif': motif,
    }

def _row_to_dict(row):
    """Documentation retirée de la version publique."""
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return dict(row)

def _biens_deleguees(id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        rows = fetchall(
            """
            SELECT b.*, s.nom_societe
            FROM biens b
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE b.gestion_deleguee = 1
              AND (b.archive = 0 OR b.archive IS NULL)
              AND b.id_societe = ?
            ORDER BY b.adresse_complete
            """,
            (id_societe,),
        )
    else:
        rows = fetchall(
            """
            SELECT b.*, s.nom_societe
            FROM biens b
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE b.gestion_deleguee = 1
              AND (b.archive = 0 OR b.archive IS NULL)
            ORDER BY b.adresse_complete
            """
        )
    return [_row_to_dict(r) for r in rows]

def _versements_du_bien(id_bien, annee=None):
    """Documentation retirée de la version publique."""
    if annee:
        debut = f"{annee}-01-01"
        fin = f"{annee}-12-31"
        rows = fetchall(
            """
            SELECT * FROM versements_gestionnaire
            WHERE id_bien = ?
              AND date_versement >= ?
              AND date_versement <= ?
            ORDER BY date_versement DESC
            """,
            (id_bien, debut, fin),
        )
    else:
        rows = fetchall(
            """
            SELECT * FROM versements_gestionnaire
            WHERE id_bien = ?
            ORDER BY date_versement DESC
            """,
            (id_bien,),
        )
    return [_row_to_dict(r) for r in rows]

def _dernier_versement(id_bien):
    """Documentation retirée de la version publique."""
    row = fetchone(
        """
        SELECT * FROM versements_gestionnaire
        WHERE id_bien = ?
        ORDER BY date_versement DESC
        LIMIT 1
        """,
        (id_bien,),
    )
    return _row_to_dict(row)

def _quittances_du_bien(id_bien, annee=None):
    """Documentation retirée de la version publique."""
    if annee:
        prefixe = f"{annee}-"
        rows = fetchall(
            """
            SELECT * FROM quittances_importees
            WHERE id_bien = ?
              AND mois_couvert LIKE ?
            ORDER BY mois_couvert DESC
            """,
            (id_bien, prefixe + "%"),
        )
    else:
        rows = fetchall(
            """
            SELECT * FROM quittances_importees
            WHERE id_bien = ?
            ORDER BY mois_couvert DESC
            """,
            (id_bien,),
        )
    return [_row_to_dict(r) for r in rows]

def _tous_versements_du_bien(id_bien):
    """Documentation retirée de la version publique."""
    rows = fetchall(
        """
        SELECT * FROM versements_gestionnaire
        WHERE id_bien = ?
        ORDER BY date_versement, id_versement
        """,
        (id_bien,),
    )
    return [_row_to_dict(r) for r in rows]

def _lire_date(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    texte = str(valeur)
    if not _MOTIF_DATE.fullmatch(texte):
        return None
    try:
        return date.fromisoformat(texte)
    except ValueError:
        return None

def _etat_bord(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None or valeur == "":
        return "vide", None
    d = _lire_date(valeur)
    if d is None:
        return "illisible", None
    return "lisible", d

def _afficher_date_versement(valeur, date_lue):
    """Documentation retirée de la version publique."""
    if date_lue is not None:
        return date_lue.strftime("%d/%m/%Y")
    if valeur is None or not str(valeur).strip():
        return ""
    return str(valeur)

def _analyser_couverture(id_bien, annee, today=None):
    """Documentation retirée de la version publique."""
    if today is None:
        today = date.today()

    try:
        debut_annee = date(annee, 1, 1)
        fin_annee = date(annee, 12, 31)
    except (ValueError, OverflowError):

        return [], [], []

    mois_couverts = set()
    a_verifier = []
    a_completer = []

    for v in _tous_versements_du_bien(id_bien):
        etat_debut, debut = _etat_bord(v.get("periode_debut"))
        etat_fin, fin = _etat_bord(v.get("periode_fin"))
        date_brute = v.get("date_versement")
        date_v = _lire_date(str(date_brute if date_brute is not None else "")[:10])
        affichee = _afficher_date_versement(date_brute, date_v)

        if etat_debut == "lisible" and etat_fin == "lisible" and fin >= debut:
            if debut <= fin_annee and fin >= debut_annee:
                premier = max(debut, debut_annee)
                dernier = min(fin, fin_annee)
                for m in range(premier.month, dernier.month + 1):
                    mois_couverts.add(f"{m:02d}")
            continue

        bords_lisibles = [d for d in (debut, fin) if d is not None]
        retenu = (
            (date_v is not None and debut_annee <= date_v <= fin_annee)
            or any(debut_annee <= b <= fin_annee for b in bords_lisibles)
        )
        if not retenu:
            continue

        if etat_debut == "vide" and etat_fin == "vide":
            mois_couverts.add(f"{date_v.month:02d}")
        elif (etat_debut == "lisible" and etat_fin == "vide") or (
            etat_debut == "vide" and etat_fin == "lisible"
        ):
            bord = debut if debut is not None else fin
            if debut_annee <= bord <= fin_annee:
                mois_couverts.add(f"{bord.month:02d}")
            a_completer.append(
                {"id_versement": v.get("id_versement"), "date_versement_affichee": affichee}
            )
        else:
            a_verifier.append(
                {"id_versement": v.get("id_versement"), "date_versement_affichee": affichee}
            )

    if annee < today.year:
        mois_a_verifier = MOIS_ANNEE
    elif annee == today.year:
        mois_a_verifier = [f"{m:02d}" for m in range(1, today.month + 1)]
    else:

        mois_a_verifier = []

    manquants = [
        f"{annee}-{m}" for m in mois_a_verifier if m not in mois_couverts
    ]
    return manquants, a_verifier, a_completer

def _calculer_mois_manquants(id_bien, annee, today=None):
    """Documentation retirée de la version publique."""
    return _analyser_couverture(id_bien, annee, today=today)[0]

def _libelle_mois(mois_aaaa_mm):
    """Documentation retirée de la version publique."""
    annee, mois = mois_aaaa_mm.split("-")
    return f"{MOIS_FR[int(mois) - 1]} {annee}"

def _statut_dernier_crg(id_bien, today=None):
    """Documentation retirée de la version publique."""
    if today is None:
        today = date.today()

    dernier = _dernier_versement(id_bien)
    if not dernier:
        return {
            "couleur": "danger",
            "libelle": "Aucun compte rendu",
            "jours_depuis": None,
            "date_dernier": "",
            "date_dernier_affichee": "",
        }

    date_str = dernier.get("date_versement") or ""
    d = _lire_date(str(date_str)[:10])
    if d is None:
        return {
            "couleur": "secondary",
            "libelle": "Date du dernier compte rendu à vérifier",
            "jours_depuis": None,
            "date_dernier": date_str,
            "date_dernier_affichee": date_str,
        }

    jours = (today - d).days
    if jours < 0:

        couleur = "success"
        libelle = "Récent (date à venir)"
    elif jours < SEUIL_CRG_AVERTISSEMENT_JOURS:
        couleur = "success"
        libelle = f"Récent ({jours} jour{'s' if jours > 1 else ''})"
    elif jours < SEUIL_CRG_CRITIQUE_JOURS:
        couleur = "warning"
        libelle = f"À relancer ({jours} jours sans compte rendu)"
    else:
        couleur = "danger"
        libelle = f"Critique ({jours} jours sans compte rendu)"

    return {
        "couleur": couleur,
        "libelle": libelle,
        "jours_depuis": jours,
        "date_dernier": date_str[:10],
        "date_dernier_affichee": d.strftime("%d/%m/%Y"),
    }

def calculer_synthese_par_bien(id_bien, annee, today=None):
    """Documentation retirée de la version publique."""
    versements = _versements_du_bien(id_bien, annee)

    recettes_brutes = sum(int(v.get("loyer_brut_encaisse") or 0) for v in versements)
    honoraires = sum(int(v.get("honoraires_gestionnaire") or 0) for v in versements)
    autres_retenues = sum(int(v.get("autres_retenues") or 0) for v in versements)
    net_recu = sum(int(v.get("montant_net_recu") or 0) for v in versements)

    quittances = _quittances_du_bien(id_bien, annee)
    mois_manquants, a_verifier, a_completer = _analyser_couverture(
        id_bien, annee, today=today
    )

    return {
        "id_bien": id_bien,
        "recettes_brutes": recettes_brutes,
        "honoraires": honoraires,
        "autres_retenues": autres_retenues,
        "net_recu": net_recu,
        "nb_versements": len(versements),
        "mois_manquants": mois_manquants,
        "nb_mois_manquants": len(mois_manquants),
        "mois_manquants_libelles": [_libelle_mois(m) for m in mois_manquants],
        "periodes_a_verifier": a_verifier,
        "periodes_a_completer": a_completer,
        "nb_quittances_importees": len(quittances),
    }

def resumer_preuves_gestion_deleguee_bien(id_bien, annee=None, today=None):
    """Documentation retirée de la version publique."""
    if today is None:
        today = date.today()
    if annee is None:
        annee = today.year

    versements = _versements_du_bien(id_bien, annee)
    quittances = _quittances_du_bien(id_bien, annee)
    dernier = _dernier_versement(id_bien)
    statut_crg = _statut_dernier_crg(id_bien, today=today)
    sans_document = [
        v for v in versements
        if not (v.get("pdf_cr_chemin") or "").strip()
    ]

    row_bien = fetchone(
        """
        SELECT gestion_deleguee
        FROM biens
        WHERE id_bien = ?
        LIMIT 1
        """,
        (id_bien,),
    )
    mode_gestion = "delegue"
    if row_bien:
        bien = _row_to_dict(row_bien) or {}
        mode_gestion = "delegue" if int(bien.get("gestion_deleguee") or 0) == 1 else "direct"

    return {
        "id_bien": id_bien,
        "annee": annee,
        "dernier_versement": dernier,
        "statut_crg": statut_crg,
        "nb_versements": len(versements),
        "nb_versements_sans_document": len(sans_document),
        "nb_quittances_importees": len(quittances),
        "mode_gestion": mode_gestion,
        "mode_gestion_label": "Delegue" if mode_gestion == "delegue" else "Direct",
    }

def construire_synthese_annuelle(annee, id_societe=None, today=None):
    """Documentation retirée de la version publique."""
    biens = _biens_deleguees(id_societe=id_societe)
    if today is None:
        today = date.today()

    biens_enrichis = []
    total_recettes = 0
    total_honoraires = 0
    total_autres = 0
    total_net = 0
    total_mois_manquants = 0

    for b in biens:
        synth = calculer_synthese_par_bien(b["id_bien"], annee, today=today)
        statut = _statut_dernier_crg(b["id_bien"], today=today)
        dernier = _dernier_versement(b["id_bien"])

        biens_enrichis.append({
            "bien": b,
            "synthese": synth,
            "statut_crg": statut,
            "dernier_versement": dernier,
        })

        total_recettes += synth["recettes_brutes"]
        total_honoraires += synth["honoraires"]
        total_autres += synth["autres_retenues"]
        total_net += synth["net_recu"]
        total_mois_manquants += len(synth["mois_manquants"])

    return {
        "annee": annee,
        "biens_delegues": biens_enrichis,
        "totaux_societe": {
            "recettes_brutes": total_recettes,
            "honoraires": total_honoraires,
            "autres_retenues": total_autres,
            "net_recu": total_net,
            "nb_biens": len(biens_enrichis),
            "nb_mois_manquants": total_mois_manquants,
        },
    }

def calculer_alertes_gestion_deleguee(id_societe=None, today=None):
    """Documentation retirée de la version publique."""
    if today is None:
        today = date.today()
    alertes = []

    for b in _biens_deleguees(id_societe=id_societe):
        statut = _statut_dernier_crg(b["id_bien"], today=today)
        couleur = statut["couleur"]
        if couleur == "warning":
            alertes.append({
                "severite": "avertissement",
                "categorie": "bien_delegue_sans_crg_recent",
                "message": (
                    f"CRG manquant - pas de CRG depuis {statut['jours_depuis']} jours "
                    f"pour {b.get('adresse_complete') or b['id_bien']}"
                ),
                "id_bien": b["id_bien"],
                "lien": f"/gestion-deleguee/versement/nouveau?id_bien={b['id_bien']}",
                "type_action": "crg_manquant",
                "action_libelle": "Enregistrer un CRG",
            })
        elif couleur == "danger":
            jours = statut["jours_depuis"]
            if jours is None:

                alertes.append({
                    "severite": "critique",
                    "categorie": "bien_delegue_sans_crg_recent",
                    "message": (
                        f"CRG manquant - aucun CRG enregistre pour "
                        f"{b.get('adresse_complete') or b['id_bien']}"
                    ),
                    "id_bien": b["id_bien"],
                    "lien": f"/gestion-deleguee/versement/nouveau?id_bien={b['id_bien']}",
                    "type_action": "crg_manquant",
                    "action_libelle": "Enregistrer un CRG",
                })
            else:
                alertes.append({
                    "severite": "critique",
                    "categorie": "bien_delegue_sans_crg_recent",
                    "message": (
                        f"CRG manquant - plus de {jours} jours sans CRG pour "
                        f"{b.get('adresse_complete') or b['id_bien']}"
                    ),
                    "id_bien": b["id_bien"],
                    "lien": f"/gestion-deleguee/versement/nouveau?id_bien={b['id_bien']}",
                    "type_action": "crg_manquant",
                    "action_libelle": "Enregistrer un CRG",
                })

    if id_societe:
        rows_v = fetchall(
            """
            SELECT v.id_versement, v.id_bien, v.date_versement, v.gestionnaire_nom,
                   b.adresse_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            WHERE (v.pdf_cr_chemin IS NULL OR v.pdf_cr_chemin = '')
              AND COALESCE(b.gestion_deleguee, 0) = 1
              AND (b.archive = 0 OR b.archive IS NULL)
              AND b.id_societe = ?
            ORDER BY v.date_versement DESC
            """,
            (id_societe,),
        )
    else:
        rows_v = fetchall(
            """
            SELECT v.id_versement, v.id_bien, v.date_versement, v.gestionnaire_nom,
                   b.adresse_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            WHERE (v.pdf_cr_chemin IS NULL OR v.pdf_cr_chemin = '')
              AND COALESCE(b.gestion_deleguee, 0) = 1
              AND (b.archive = 0 OR b.archive IS NULL)
            ORDER BY v.date_versement DESC
            """
        )
    for v in rows_v:
        v = _row_to_dict(v)
        alertes.append({
            "severite": "avertissement",
            "categorie": "versement_sans_document",
            "message": (
                f"Versement gestionnaire sans CRG - versement du {v.get('date_versement', '?')} "
                f"({v.get('adresse_complete') or v.get('id_bien')})"
            ),
            "id_bien": v.get("id_bien"),
            "id_versement": v.get("id_versement"),
            "lien": f"/gestion-deleguee/versement/{v.get('id_versement')}/modifier",
            "type_action": "versement_sans_crg",
            "action_libelle": "Joindre le CRG",
        })

    rows_q1 = fetchall(
        """
        SELECT id_quittance_importee, id_bien, mois_couvert, emetteur, montant_total
        FROM quittances_importees
        WHERE id_bien IS NULL OR id_bien = ''
        ORDER BY mois_couvert DESC
        """
    )

    rows_q2 = fetchall(
        """
        SELECT qi.id_quittance_importee, qi.id_bien, qi.mois_couvert,
               qi.emetteur, qi.montant_total
        FROM quittances_importees qi
        LEFT JOIN biens b ON qi.id_bien = b.id_bien
        WHERE qi.id_bien IS NOT NULL
          AND qi.id_bien != ''
          AND b.id_bien IS NULL
        ORDER BY qi.mois_couvert DESC
        """
    )
    for q in list(rows_q1) + list(rows_q2):
        q = _row_to_dict(q)
        alertes.append({
            "severite": "avertissement",
            "categorie": "quittance_importee_non_rattachee",
            "message": (
                f"Quittance importee non rattachee - {q.get('mois_couvert') or '?'} "
                f"({q.get('emetteur') or 'sans emetteur'}) "
                f"non rattachee a un bien"
            ),
            "id_quittance": q.get("id_quittance_importee"),

            "lien": "/quittances/importer",
            "type_action": "quittance_importee",
            "action_libelle": "Rattacher une quittance",
        })

    if id_societe:
        rows_ecart = fetchall(
            """
            SELECT v.*, b.adresse_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            WHERE COALESCE(b.gestion_deleguee, 0) = 1
              AND (b.archive = 0 OR b.archive IS NULL)
              AND b.id_societe = ?
            ORDER BY v.date_versement DESC
            """,
            (id_societe,),
        )
    else:
        rows_ecart = fetchall(
            """
            SELECT v.*, b.adresse_complete
            FROM versements_gestionnaire v
            JOIN biens b ON v.id_bien = b.id_bien
            WHERE COALESCE(b.gestion_deleguee, 0) = 1
              AND (b.archive = 0 OR b.archive IS NULL)
            ORDER BY v.date_versement DESC
            """
        )
    for v in rows_ecart:
        v = _row_to_dict(v)
        ecart_info = calculer_ecart_versement(v)
        if ecart_info["en_ecart"] and not ecart_info["justifie"]:
            ecart_euros = round(ecart_info["ecart"] / 100, 2)
            alertes.append({
                "severite": "avertissement",
                "categorie": "versement_ecart_non_justifie",
                "message": (
                    f"Écart non justifié - versement du {v.get('date_versement', '?')} "
                    f"({v.get('adresse_complete') or v.get('id_bien')}) : écart de {ecart_euros} €"
                ),
                "id_bien": v.get("id_bien"),
                "id_versement": v.get("id_versement"),
                "lien": f"/gestion-deleguee/versement/{v.get('id_versement')}/modifier",
                "type_action": "versement_ecart",
                "action_libelle": "Justifier ou corriger",
            })

    ordre_sev = {"critique": 0, "avertissement": 1, "info": 2}
    alertes.sort(key=lambda a: (ordre_sev.get(a["severite"], 9), a["categorie"]))
    return alertes
