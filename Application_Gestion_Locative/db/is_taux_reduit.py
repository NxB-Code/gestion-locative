"""Documentation retirée de la version publique."""
import json

from db.core import get_db_context
from services.refus_metier import RefusMetier

_CLE_PARAMETRE = 'is_capital_libere'

REPONSE_OUI = 'oui'
REPONSE_NON = 'non'
A_RENSEIGNER = ''
REPONSES = (REPONSE_OUI, REPONSE_NON)

LIBELLE = "Capital entièrement libéré ET détenu de manière continue à 75 % au moins par des personnes physiques (CGI 219 I b)"
CHOIX = (('', 'À renseigner'), ('oui', 'Oui'), ('non', 'Non'))

MOTIF_INCONNU = "Réglage du capital libéré inconnu : choisissez « oui », « non » ou « à renseigner »."
MOTIF_SOCIETE = "Société à indiquer pour enregistrer le réglage du capital libéré."

class CapitalLibereRefuse(RefusMetier):
    """Documentation retirée de la version publique."""

def aide_sans_reponse():
    """Documentation retirée de la version publique."""
    from db.fiscal.regimes_fiscaux import REGIMES_FISCAUX
    taux = REGIMES_FISCAUX['IS']['taux_is_reduit']
    return (f"Sans réponse, le taux réduit de {taux:g} % n'est pas appliqué : la liasse laisse à servir la répartition du bénéfice "
            "entre les deux taux. Rien n'est choisi à votre place.")

def societe_a_l_is(societe):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import regime_effectif
    code = regime_effectif(societe).strip().upper()
    return code == 'IS' or code.endswith('-IS')

def capital_libere(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return A_RENSEIGNER
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_CLE_PARAMETRE, str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    if not ligne:
        return A_RENSEIGNER
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in REPONSES else A_RENSEIGNER

def valider_capital_libere(valeur):
    """Documentation retirée de la version publique."""
    normalisee = str(valeur if valeur is not None else '').strip().lower()
    if normalisee != A_RENSEIGNER and normalisee not in REPONSES:
        raise CapitalLibereRefuse(MOTIF_INCONNU)
    return normalisee

def ecrire_capital_libere(id_societe, valeur, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise CapitalLibereRefuse(MOTIF_SOCIETE)
    normalisee = valider_capital_libere(valeur)
    if conn is not None:
        _ecrire(conn, str(id_societe), normalisee)
    else:
        with get_db_context(commit=True) as ouverte:
            _ecrire(ouverte, str(id_societe), normalisee)
    return normalisee

def _ecrire(conn, id_societe, normalisee):
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (_CLE_PARAMETRE, id_societe)).fetchone()
    avant = None if ligne is None else ('' if ligne[0] is None else str(ligne[0]))
    if (avant or '') == normalisee:
        return
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)", (_CLE_PARAMETRE, normalisee, id_societe))
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, est_automatique, "
        "id_societe) VALUES ('capital_libere_enregistre', 'capital_libere', ?, ?, ?, ?, 0, ?)",
        (id_societe, f"Capital libéré (taux réduit de l'IS) : {avant or 'à renseigner'} -> {normalisee or 'à renseigner'}",
         json.dumps({'capital_libere': avant or ''}, ensure_ascii=False), json.dumps({'capital_libere': normalisee}, ensure_ascii=False),
         id_societe))
