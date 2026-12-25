"""Documentation retirée de la version publique."""
import json
import re

from db.plancher import annee_plancher
from services.refus_metier import RefusMetier, message_pour_utilisateur

from .d2033_balance import ISSUE_PLANCHER, ISSUE_SYNTHESE, MOTIF_SOCIETE_INCONNUE, Refus2033, _refus_regime
from .liasse.suivi_deficits_bic import NATURES, OrigineDeficit

CLE_DEFICIT = 'deficit_bic:'
_MOTIF_CLE = re.compile(r'deficit_bic:([0-9]{4})')
CHAMPS = ('au', 'declare', 'nature', 'recalcule', 'source')
BORNES = ('a', 'c')
MOTIF_ANNEE = "Année d'origine invalide : quatre chiffres attendus."
MOTIF_DONNEES = "Déficit BIC invalide : {detail}"
MOTIF_RECALCULE = ("Le logiciel recalcule l'année {annee} depuis sa balance (à partir du plancher {plancher}) : le recalculé ne se "
                   "saisit que pour une année antérieure.")
ISSUE_SAISIE = ISSUE_SYNTHESE

LIBELLES_CHAMP = {'declare': 'déficit déclaré', 'au': 'année du solde',
                  'recalcule[a]': 'recalculé (option a)', 'recalcule[c]': 'recalculé (option c)'}
DETAIL_OBJET = "les données du déficit sont illisibles : un ensemble de champs nommés est attendu."
DETAIL_CHAMPS = "les données du déficit ne portent pas exactement les champs attendus (déclaré, année du solde, nature, recalculé, source)."
DETAIL_CENTIMES = "le champ « {champ} » doit être un nombre entier de centimes."
DETAIL_ANNEE = "le champ « {champ} » doit être une année écrite en chiffres."
DETAIL_NEGATIF = "le champ « {champ} » ne peut pas être négatif."
DETAIL_AU = "l'année du solde ({au}) ne peut pas précéder l'année d'origine ({annee})."
DETAIL_NATURE = "la nature du déficit n'est pas reconnue."
DETAIL_SOURCE = "la source du déficit est obligatoire : indiquez d'où vient le montant."
DETAIL_RECALCULE = "le recalculé doit être vide ou porter les deux options « a » et « c »."

class DeficitRefuse(RefusMetier):
    """Documentation retirée de la version publique."""

    def __init__(self, refus):
        super().__init__(refus.motif)
        self.refus = refus

    @property
    def motif(self):
        return self.refus.motif

    @property
    def issue(self):
        return self.refus.issue

class _Illisible(RefusMetier):
    """Documentation retirée de la version publique."""

def _refus(motif, issue, **params):
    return Refus2033(motif, {**issue, 'params': params})

def _centimes(valeur, nom, detail=DETAIL_CENTIMES):
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise _Illisible(detail.format(champ=LIBELLES_CHAMP[nom]))
    if valeur < 0:
        raise _Illisible(DETAIL_NEGATIF.format(champ=LIBELLES_CHAMP[nom]))
    return valeur

def _valider(donnees, annee, plancher):
    """Documentation retirée de la version publique."""
    if not isinstance(donnees, dict):
        raise _Illisible(DETAIL_OBJET)
    if set(donnees) != set(CHAMPS):
        raise _Illisible(DETAIL_CHAMPS)
    declare = _centimes(donnees['declare'], 'declare')
    au = _centimes(donnees['au'], 'au', DETAIL_ANNEE)
    if au < annee:
        raise _Illisible(DETAIL_AU.format(au=au, annee=annee))
    if donnees['nature'] not in NATURES:
        raise _Illisible(DETAIL_NATURE)
    if not isinstance(donnees['source'], str) or not donnees['source'].strip():
        raise _Illisible(DETAIL_SOURCE)
    recalcule = donnees['recalcule']
    if recalcule is not None:
        if not isinstance(recalcule, dict) or set(recalcule) != set(BORNES):
            raise _Illisible(DETAIL_RECALCULE)
        if plancher is not None and annee >= plancher:
            raise _Illisible(MOTIF_RECALCULE.format(annee=annee, plancher=plancher))
        recalcule = {b: None if recalcule[b] is None else _centimes(recalcule[b], f"recalcule[{b}]") for b in BORNES}
    return {'au': au, 'declare': declare, 'nature': donnees['nature'], 'recalcule': recalcule, 'source': donnees['source']}

def _canonique(donnees):
    return json.dumps(donnees, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def lire_origines(conn, id_societe):
    """Documentation retirée de la version publique."""
    plancher = annee_plancher(conn)
    lignes = conn.execute("SELECT cle, valeur FROM parametres WHERE substr(cle, 1, ?) = ? AND id_societe = ? ORDER BY cle",
                          (len(CLE_DEFICIT), CLE_DEFICIT, str(id_societe))).fetchall()
    origines, avertissements = [], []
    for cle, valeur in lignes:
        trouve = _MOTIF_CLE.fullmatch(cle)
        if trouve is None:
            avertissements.append(f"clé illisible ignorée : {cle}")
            continue
        annee = int(trouve.group(1))
        texte = '' if valeur is None else str(valeur)
        if not texte.strip():
            continue
        try:
            try:
                donnees = _valider(json.loads(texte), annee, plancher)
            except json.JSONDecodeError:
                raise _Illisible("JSON illisible") from None
        except _Illisible as erreur:
            motif = f"{cle} : {message_pour_utilisateur(erreur)}"
            origines.append(OrigineDeficit(annee=annee, lisible=False, motif=motif))
            avertissements.append(f"déficit illisible, origine à servir : {motif}")
            continue
        origines.append(OrigineDeficit(annee=annee, declare=donnees['declare'], au=donnees['au'], nature=donnees['nature'],
                                       recalcule=donnees['recalcule'], source=donnees['source']))
    return tuple(origines), avertissements

def enregistrer_deficit_bic(conn, id_societe, annee_origine, donnees):
    """Documentation retirée de la version publique."""
    if isinstance(annee_origine, bool) or not isinstance(annee_origine, int) or not 1000 <= annee_origine <= 9999:
        raise DeficitRefuse(_refus(MOTIF_ANNEE, ISSUE_SAISIE, id_societe=id_societe))
    plancher = annee_plancher(conn)
    if donnees is None:
        nouveau = ''
    else:
        try:
            nouveau = _canonique(_valider(donnees, annee_origine, None))
        except _Illisible as erreur:
            raise DeficitRefuse(_refus(MOTIF_DONNEES.format(detail=message_pour_utilisateur(erreur)), ISSUE_SAISIE, id_societe=id_societe)) from None
    soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if soc is None:
        raise DeficitRefuse(_refus(MOTIF_SOCIETE_INCONNUE, ISSUE_PLANCHER))
    refus = _refus_regime(dict(soc))
    if refus is not None:
        raise DeficitRefuse(refus)
    if donnees is not None and donnees.get('recalcule') is not None and annee_origine >= plancher:
        raise DeficitRefuse(_refus(MOTIF_RECALCULE.format(annee=annee_origine, plancher=plancher), ISSUE_SAISIE,
                                   id_societe=id_societe, annee=annee_origine))
    cle = f"{CLE_DEFICIT}{annee_origine}"
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (cle, str(id_societe))).fetchone()
    avant = None if ligne is None else ('' if ligne[0] is None else str(ligne[0]))
    if (avant or '') == nouveau:
        return nouveau or None
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)", (cle, nouveau, str(id_societe)))
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "est_automatique, id_societe) VALUES ('deficit_bic_enregistre', 'deficit_bic', ?, ?, ?, ?, 0, ?)",
        (str(annee_origine), f"Déficit BIC {annee_origine} : {avant or 'aucun'} -> {nouveau or 'aucun'}",
         json.dumps({'valeur': avant or ''}, ensure_ascii=False), json.dumps({'valeur': nouveau}, ensure_ascii=False), str(id_societe)))
    return nouveau or None

__all__ = ['CLE_DEFICIT', 'DeficitRefuse', 'enregistrer_deficit_bic', 'lire_origines']
