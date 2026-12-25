"""Documentation retirée de la version publique."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import re
import sqlite3

from db.core import fetchall, fetchone, get_db_context
from db.plancher import annee_plancher
from services.refus_metier import RefusMetier

class RefusExercice(RefusMetier):
    """Documentation retirée de la version publique."""

STATUTS_EXERCICE = {"ouvert", "clos", "a_verifier"}

LIBELLE_BOUTON_CREER_EXERCICE = "Créer l'exercice {annee}"
LIBELLE_BOUTON_COMPTE_PROVISOIRE = "Ajouter un compte bancaire provisoire"

def libelle_bouton_creer_exercice(annee) -> str:
    """Documentation retirée de la version publique."""
    return LIBELLE_BOUTON_CREER_EXERCICE.format(annee=annee)

def lister_comptes_bancaires(id_societe: str, inclure_archives: bool = False) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return []
    sql = """
        SELECT id_compte, id_societe, libelle, banque, iban_masque,
               reference_interne, compte_comptable, journal, actif, archive,
               date_creation
        FROM comptes_bancaires
        WHERE id_societe = ?
    """
    params: list = [id_societe]
    if not inclure_archives:
        sql += " AND archive = 0"
    sql += " ORDER BY actif DESC, banque, libelle, id_compte"
    return fetchall(sql, tuple(params)) or []

def lister_exercices_comptables(id_societe: str, inclure_archives: bool = False) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return []
    sql = """
        SELECT id_exercice, id_societe, date_debut, date_fin, libelle,
               statut, regime_fiscal, archive, date_creation
        FROM exercices_comptables
        WHERE id_societe = ?
    """
    params: list = [id_societe]
    if not inclure_archives:
        sql += " AND archive = 0"
    sql += " ORDER BY date_debut DESC, date_fin DESC, id_exercice"
    return fetchall(sql, tuple(params)) or []

def lire_socle_entite(id_societe: str) -> dict | None:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    societe = fetchone(
        """
        SELECT id_societe, nom_societe, forme_juridique, regime_fiscal,
               regime_fiscal_2026
        FROM societes
        WHERE id_societe = ?
        """,
        (id_societe,),
    )
    if not societe:
        return None
    return {
        "societe": societe,
        "comptes": lister_comptes_bancaires(id_societe),
        "exercices": lister_exercices_comptables(id_societe),
    }

def _suffixe_socle(id_societe: str) -> str:
    suffixe = re.sub(r"[^A-Za-z0-9]+", "_", id_societe.strip().upper()).strip("_")
    return suffixe or "ENTITE"

MESSAGE_DOUBLON = "Un exercice existe déjà sur cette période : corrigez ses dates avec « Mettre à jour »."
MESSAGE_TROU = (
    "Le nouvel exercice ne suit pas le dernier (date de clôture changée ?). Si les dates du dernier exercice sont "
    "fausses, corrigez-les avec « Mettre à jour » ; sinon, l'exercice de transition se crée avec votre comptable."
)
MESSAGE_SOCIETE = "Société introuvable ou archivée."
MESSAGE_AVANT_DEMARRAGE = "L'exercice {annee} est antérieur au démarrage des données : voyez-le avec votre comptable."
MESSAGE_ANNEE_VISEE = "L'exercice {annee} existe déjà ou n'est plus le suivant : rechargez la page."
MESSAGE_TROP_LOINTAIN = "L'exercice {annee} commence dans plus d'un an : créez-le plus tard."
MESSAGE_CLOTURE_INCONNUE = "Renseignez d'abord la date de clôture dans la fiche de la société."
MESSAGE_COMPTE_PRIS = "Un compte provisoire existe déjà, inactif ou archivé : réactivez-le."
MESSAGE_COMPTE_PRESENT = "Un compte bancaire actif existe déjà pour cette société."

class RefusCreationExercice(Exception):
    """Documentation retirée de la version publique."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

def message_trop_lointain(annee) -> str:
    return MESSAGE_TROP_LOINTAIN.format(annee=annee)

def aujourdhui() -> date:
    """Documentation retirée de la version publique."""
    return date.today()

def _un_an_apres(jour: date) -> date:
    """Documentation retirée de la version publique."""
    try:
        return jour.replace(year=jour.year + 1)
    except ValueError:
        return jour.replace(year=jour.year + 1, day=28)

def _refus(code: str, message: str) -> dict:
    return {"code": code, "message": message}

def _annee_creable(plancher: int, depart: dict, exercices: list) -> tuple:
    """Documentation retirée de la version publique."""
    if not any((e["date_debut"] or "") <= depart["fin"] and (e["date_fin"] or "") >= depart["debut"] for e in exercices):
        return plancher, True
    dernier = max(exercices, key=lambda e: e["date_fin"] or "")
    return int(dernier["date_fin"][:4]) + 1, False

def _situation(conn, id_societe: str) -> dict:
    """Documentation retirée de la version publique."""
    from db.fiscal.exercice import bornes_exercice

    vide = {"societe": None, "annee": None, "debut": None, "fin": None, "compte_a_creer": False, "annee_depart": None}
    societe = conn.execute(
        """
        SELECT id_societe, nom_societe, forme_juridique, regime_fiscal,
               regime_fiscal_2026
        FROM societes
        WHERE id_societe = ?
          AND (archive = 0 OR archive IS NULL)
        """,
        (id_societe,),
    ).fetchone() if id_societe else None
    if not societe:
        return {**vide, "refus": _refus("societe", MESSAGE_SOCIETE)}

    plancher = annee_plancher(conn)
    depart = bornes_exercice(conn, id_societe, plancher)
    exercices = conn.execute(
        "SELECT id_exercice, date_debut, date_fin FROM exercices_comptables WHERE id_societe = ? AND archive = 0",
        (id_societe,),
    ).fetchall()
    dernier = max(exercices, key=lambda e: e["date_fin"] or "", default=None)
    annee, est_depart = _annee_creable(plancher, depart, exercices)
    bornes = depart if est_depart else bornes_exercice(conn, id_societe, annee)
    debut, fin = bornes["debut"], bornes["fin"]

    refus = None

    if (bornes["point"] or {}).get("code") == "cloture_exercice_a_confirmer":
        refus = _refus("cloture_inconnue", MESSAGE_CLOTURE_INCONNUE)
    elif annee < plancher:
        refus = _refus("avant_demarrage", MESSAGE_AVANT_DEMARRAGE.format(annee=annee))
    elif conn.execute(
        """
        SELECT 1
        FROM exercices_comptables
        WHERE id_societe = ?
          AND archive = 0
          AND date_debut <= ?
          AND date_fin >= ?
        LIMIT 1
        """,
        (id_societe, fin, debut),
    ).fetchone():
        refus = _refus("doublon", MESSAGE_DOUBLON)
    elif dernier is not None and not est_depart and debut != _lendemain(dernier["date_fin"]):
        refus = _refus("trou", MESSAGE_TROU)
    elif debut > _un_an_apres(aujourdhui()).isoformat():
        refus = _refus("trop_lointain", message_trop_lointain(annee))

    compte_existant = conn.execute(
        """
        SELECT 1
        FROM comptes_bancaires
        WHERE id_societe = ?
          AND actif = 1
          AND archive = 0
        LIMIT 1
        """,
        (id_societe,),
    ).fetchone()
    return {
        "societe": societe, "annee": annee, "debut": debut, "fin": fin, "refus": refus,
        "compte_a_creer": not compte_existant, "annee_depart": plancher,
    }

def _lendemain(date_iso: str) -> str:
    try:
        return (date.fromisoformat(date_iso) + timedelta(days=1)).isoformat()
    except (TypeError, ValueError):
        return ""

def exercice_creable(id_societe: str, conn=None) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    if conn is None:
        with get_db_context() as connexion:
            situation = _situation(connexion, id_societe)
    else:
        situation = _situation(conn, id_societe)
    return {
        "id_societe": id_societe,
        **{cle: situation[cle] for cle in ("annee", "debut", "fin", "refus", "compte_a_creer", "annee_depart")},
    }

def _entier(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, bool):
        return None
    if isinstance(valeur, int):
        return valeur
    if isinstance(valeur, str) and re.fullmatch(r"\d{1,4}", valeur.strip()):
        return int(valeur.strip())
    return None

def _inserer_compte(conn, id_societe: str, annee: int, maintenant: str) -> None:
    """Documentation retirée de la version publique."""
    curseur = conn.execute(
        """
        INSERT OR IGNORE INTO comptes_bancaires
            (id_compte, id_societe, libelle, banque, iban_masque,
             reference_interne, compte_comptable, journal, actif,
             archive, date_creation)
        VALUES (?, ?, ?, ?, '', ?, '512', 'BQ', 1, 0, ?)
        """,
        (
            f"SOCLE_{annee}_{_suffixe_socle(id_societe)}_512",
            id_societe,
            "Compte bancaire provisoire à vérifier",
            "À préciser",
            "Provisoire à vérifier",
            maintenant,
        ),
    )
    if curseur.rowcount != 1:
        raise RefusCreationExercice("compte_existant", MESSAGE_COMPTE_PRIS)

def creer_exercice_suivant(id_societe: str, annee_visee) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    with get_db_context(commit=True) as conn:
        conn.execute("BEGIN IMMEDIATE")
        situation = _situation(conn, id_societe)
        refus = situation["refus"]
        if refus and refus["code"] == "societe":
            raise RefusCreationExercice(**refus)
        visee = _entier(annee_visee)
        if visee != situation["annee"]:
            raise RefusCreationExercice(
                "annee_visee", MESSAGE_ANNEE_VISEE.format(annee=situation["annee"] if visee is None else visee))
        if refus:
            raise RefusCreationExercice(**refus)

        annee, societe = situation["annee"], situation["societe"]
        suffixe = _suffixe_socle(id_societe)
        maintenant = datetime.now().isoformat(timespec="seconds")
        nom_entite = (societe["nom_societe"] or id_societe).strip()
        regime = (
            (societe["regime_fiscal_2026"] or "").strip()
            or (societe["regime_fiscal"] or "").strip()
        )
        curseur = conn.execute(
            """
            INSERT OR IGNORE INTO exercices_comptables
                (id_exercice, id_societe, date_debut, date_fin, libelle,
                 statut, regime_fiscal, archive, date_creation)
            VALUES (?, ?, ?, ?, ?,
                    'a_verifier', ?, 0, ?)
            """,
            (
                f"SOCLE_{annee}_{suffixe}_EX",
                id_societe,
                situation["debut"],
                situation["fin"],
                f"Exercice {annee} à vérifier - {nom_entite}",
                regime,
                maintenant,
            ),
        )
        if curseur.rowcount != 1:
            raise RefusCreationExercice("annee_visee", MESSAGE_ANNEE_VISEE.format(annee=annee))
        if situation["compte_a_creer"]:
            _inserer_compte(conn, id_societe, annee, maintenant)

    return {
        "ok": True,
        "id_societe": id_societe,
        "annee": annee,
        "debut": situation["debut"],
        "fin": situation["fin"],
        "id_exercice": f"SOCLE_{annee}_{suffixe}_EX",
        "exercice_cree": True,
        "compte_cree": bool(situation["compte_a_creer"]),
    }

def message_exercice_cree(resultat: dict) -> str:
    """Documentation retirée de la version publique."""
    texte = (
        f"Exercice {resultat['annee']} créé, du {_fr(resultat['debut'])} au {_fr(resultat['fin'])}, à vérifier : "
        "passez-le à « ouvert » avec « Mettre à jour » quand ses dates sont justes."
    )
    if resultat.get("compte_cree"):
        texte += " Compte bancaire provisoire créé."
    return texte

def creer_compte_provisoire(id_societe: str) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    with get_db_context(commit=True) as conn:
        conn.execute("BEGIN IMMEDIATE")
        situation = _situation(conn, id_societe)
        if situation["refus"] and situation["refus"]["code"] == "societe":
            raise RefusCreationExercice(**situation["refus"])
        if not situation["compte_a_creer"]:
            raise RefusCreationExercice("compte_present", MESSAGE_COMPTE_PRESENT)
        _inserer_compte(conn, id_societe, situation["annee_depart"], datetime.now().isoformat(timespec="seconds"))
    return {"ok": True, "id_societe": id_societe, "compte_cree": True}

def initialiser_socle_2026_entite(id_societe: str) -> dict:
    """Documentation retirée de la version publique."""
    if not id_societe:
        raise ValueError("id_societe obligatoire")
    with get_db_context() as conn:
        annee = annee_plancher(conn)
    try:
        resultat = creer_exercice_suivant(id_societe, annee)
    except RefusCreationExercice as exc:
        if exc.code == "societe":
            raise ValueError("entite introuvable ou archivee") from exc
        return {"ok": True, "id_societe": id_societe, "compte_cree": False, "exercice_cree": False}
    return {
        "ok": True,
        "id_societe": id_societe,
        "compte_cree": resultat["compte_cree"],
        "exercice_cree": resultat["exercice_cree"],
    }

def periodes_se_chevauchent(debut_a: str, fin_a: str, debut_b: str, fin_b: str) -> bool:
    """Documentation retirée de la version publique."""
    return debut_a <= fin_b and fin_a >= debut_b

def _valider_date_iso(value: str, champ: str) -> None:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError) as exc:
        raise RefusExercice(f"{champ} doit etre une date ISO YYYY-MM-DD") from exc

def detecter_chevauchements_exercice(
    id_societe: str,
    date_debut: str,
    date_fin: str,
    id_exercice_exclu: str | None = None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not id_societe:
        return []
    sql = """
        SELECT id_exercice, id_societe, date_debut, date_fin, libelle,
               statut, regime_fiscal
        FROM exercices_comptables
        WHERE id_societe = ?
          AND archive = 0
          AND statut IN ('ouvert', 'clos')
          AND ? <= date_fin
          AND ? >= date_debut
    """
    params: list = [id_societe, date_debut, date_fin]
    if id_exercice_exclu:
        sql += " AND id_exercice != ?"
        params.append(id_exercice_exclu)
    sql += " ORDER BY date_debut, date_fin"
    return fetchall(sql, tuple(params)) or []

def _fr(date_iso: str) -> str:
    return f"{date_iso[8:10]}/{date_iso[5:7]}/{date_iso[:4]}"

def _contradiction_avec_la_cloture(id_societe: str, date_fin: str) -> str | None:
    """Documentation retirée de la version publique."""
    from db.fiscal.exercice import bornes_exercice
    with get_db_context() as conn:
        if not conn.execute("SELECT 1 FROM societes WHERE id_societe = ?", (id_societe,)).fetchone():
            return None
        exercice = bornes_exercice(conn, id_societe, int(date_fin[:4]))
    point = exercice["point"]
    if point and point["code"] == "cloture_exercice_a_confirmer":
        return None
    if date_fin == exercice["fin"]:
        return None
    return (
        f"Exercice refusé : il finit le {_fr(date_fin)}, alors que les statuts de la société clôturent "
        f"l'exercice le {_fr(exercice['fin'])[:5]}. Mettez la date de fin au {_fr(exercice['fin'])} ou, si les "
        "statuts ont changé, corrigez d'abord la date de clôture dans la fiche de la société. Rien n'a été enregistré."
    )

def _refus_cloture_sans_enregistrement(id_societe: str, id_exercice: str | None) -> str | None:
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        try:
            a_registre = conn.execute(
                "SELECT 1 FROM cpt_entites WHERE id_societe = ? AND partie_double = 1", (id_societe,)).fetchone()
            enregistree = bool(id_exercice) and conn.execute(
                "SELECT 1 FROM cpt_clotures WHERE id_exercice = ?", (id_exercice,)).fetchone()
        except sqlite3.OperationalError:
            return None
    if a_registre and not enregistree:
        return ("Exercice refusé : il ne passe à « clos » que par la procédure de clôture, qui enregistre d'abord "
                "la clôture comptable. Utilisez le lien « Verrouiller la saisie… » de la ligne de l'exercice. "
                "Rien n'a été enregistré.")
    return None

def valider_exercice_comptable(
    id_societe: str,
    date_debut: str,
    date_fin: str,
    statut: str = "ouvert",
    id_exercice_exclu: str | None = None,
) -> list[dict]:
    """Documentation retirée de la version publique."""
    if not id_societe:
        raise RefusExercice("id_societe obligatoire")
    _valider_date_iso(date_debut, "date_debut")
    _valider_date_iso(date_fin, "date_fin")
    if date_debut > date_fin:
        raise RefusExercice("date_debut doit etre inferieure ou egale a date_fin")
    if statut not in STATUTS_EXERCICE:
        raise RefusExercice("statut exercice invalide")
    if statut == "clos":
        refus_cloture = _refus_cloture_sans_enregistrement(id_societe, id_exercice_exclu)
        if refus_cloture:
            raise RefusExercice(refus_cloture)
    if statut == "a_verifier":
        return []
    contradiction = _contradiction_avec_la_cloture(id_societe, date_fin)
    if contradiction:
        raise RefusExercice(contradiction)
    chevauchements = detecter_chevauchements_exercice(
        id_societe, date_debut, date_fin, id_exercice_exclu,
    )
    if chevauchements:
        raise RefusExercice("exercice comptable chevauchant")
    return chevauchements

def modifier_exercice_comptable(
    id_societe: str,
    id_exercice: str,
    date_debut: str,
    date_fin: str,
    statut: str,
    regime_fiscal: str | None = None,
) -> dict:
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or "").strip()
    id_exercice = (id_exercice or "").strip()
    if not id_societe:
        raise RefusExercice("id_societe obligatoire")
    if not id_exercice:
        raise RefusExercice("id_exercice obligatoire")

    statut_val = (statut or "").strip()
    regime_val = (regime_fiscal or "").strip()
    valider_exercice_comptable(
        id_societe=id_societe,
        date_debut=date_debut,
        date_fin=date_fin,
        statut=statut_val,
        id_exercice_exclu=id_exercice,
    )

    with get_db_context(commit=True) as conn:
        exercice = conn.execute(
            """
            SELECT id_exercice, id_societe
            FROM exercices_comptables
            WHERE id_exercice = ?
              AND id_societe = ?
              AND (archive = 0 OR archive IS NULL)
            """,
            (id_exercice, id_societe),
        ).fetchone()
        if not exercice:
            raise RefusExercice("exercice introuvable pour cette societe")

        try:
            conn.execute(
                """
                UPDATE exercices_comptables
                SET date_debut = ?,
                    date_fin = ?,
                    statut = ?,
                    regime_fiscal = ?
                WHERE id_exercice = ?
                  AND id_societe = ?
                  AND (archive = 0 OR archive IS NULL)
                """,
                (
                    date_debut,
                    date_fin,
                    statut_val,
                    regime_val,
                    id_exercice,
                    id_societe,
                ),
            )
        except sqlite3.IntegrityError as exc:

            if str(exc).startswith("Exercice comptable :"):
                raise RefusExercice(str(exc)) from exc
            raise

        from db.retours_restauration import reevaluer_a_verifier
        reevaluer_a_verifier(conn, id_societe)

    from db import journal_externe
    journal_externe.consigner()

    return {
        "ok": True,
        "id_societe": id_societe,
        "id_exercice": id_exercice,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "statut": statut_val,
        "regime_fiscal": regime_val,
    }
