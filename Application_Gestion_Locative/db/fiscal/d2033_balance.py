"""Documentation retirée de la version publique."""
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from db.balance_importee import balance_courante, exercice_par_id, exercice_precedent, lignes_de
from db.core import get_db_context
from db.plancher import annee_plancher
from db.registre_cpt import COMPTES_SUPPRIMES_ANC_2022_06
from services.refus_metier import message_pour_utilisateur

from .exercice import bornes_exercice
from .liasse import charger_table
from .liasse import declaration_2033 as d3

REPERTOIRE_TABLES = Path(__file__).resolve().parent / 'liasse' / 'tables'
NOMS_TABLES = (('A', '2033-A'), ('B', '2033-B'), ('C', '2033-C'), ('39C', '39C-PLAFOND'))
CLE_OPTION = '39c_option:'
VALEURS_OPTION = ('a', 'c', '')
FAMILLE_LMNP = ('LMNP-BIC', 'LMNP')
AVERTISSEMENT_REGIME = "régime réel simplifié supposé (liasse 2033 ; référentiel : sous-régime à vérifier)"

MOTIF_SOCIETE_INCONNUE = "Société introuvable."
MOTIF_LMP = ("Cette entité est au LMP : le report des amortissements différés de l'art. 39 C II ne concerne que le LMNP ; le "
             "LMP n'est pas encore pris en charge par le logiciel.")
MOTIF_IS = "Cette entité est à l'impôt sur les sociétés : elle dépose une déclaration 2065, pas une 2033 du LMNP."
MOTIF_IR = "Le régime fiscal « {regime} » ne relève pas de la 2033 du LMNP (2072 ou 2044 pour les revenus fonciers, micro)."
MOTIF_REGIME_VIDE = "Le régime fiscal de cette entité n'est pas renseigné."
MOTIF_AVANT_PLANCHER = "Année antérieure au plancher {plancher} : le logiciel ne contient pas de données avant cette année."
MOTIF_SANS_EXERCICE = "Aucun exercice comptable (non archivé) de cette entité ne clôt en {annee}."
MOTIF_EXERCICE_NON_CALE = ("L'exercice du {debut} au {fin} de cette entité clôt en {annee} mais pas à la date de clôture de sa fiche "
                           "({cloture}) : la fiche et l'exercice doivent dire la même clôture.")
MOTIF_SANS_BALANCE = "Aucune balance de clôture importée pour {annee}."
MOTIF_ENTREES = "Balance inutilisable pour la 2033 : {detail}"
MOTIF_OPTION_INCONNUE = ("Option de l'art. 39 C inconnue : choisissez « a » (imputer jusqu'au plafond), « c » (garder les "
                         "déficits antérieurs) ou laissez vide (à choisir).")
MOTIF_EXERCICE_AUTRE = "Cet exercice n'appartient pas à cette entité."
MOTIF_EXERCICE_ARCHIVE = "Cet exercice est archivé : l'option de l'art. 39 C ne s'écrit pas sur un exercice archivé."

ISSUE_LMP = {'libelle': "LMP : hors du lot de la 2033 du LMNP", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_IS = {'libelle': "Déclaration 2065 (lot DEC-4)", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_IR = {'libelle': "2044, page Compléments de la 2044", 'endpoint': 'fiscal.fiscal_2072'}
ISSUE_SYNTHESE = {'libelle': "Synthèse fiscale de l'entité", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_FICHE = {'libelle': "Renseigner la fiche de l'entité", 'endpoint': 'societes.societes_modifier'}
ISSUE_PLANCHER = {'libelle': "Choisir une année à partir du plancher ou régler le plancher de saisie",
                  'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_IMPORT = {'libelle': "Importer la balance de clôture", 'endpoint': 'comptabilite_import.import_balance'}
ISSUE_OPTION = {'libelle': "Choisir l'ordre d'imputation (a ou c)", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_VERROU = {'libelle': "Lever le verrou de clôture (écran CPT-4b)", 'endpoint': 'comptabilite.exercice_cloture'}
ISSUE_CLOTURE = {'libelle': "Voir la clôture de l'exercice (écran CPT-4b)", 'endpoint': 'comptabilite.exercice_cloture'}

_A_LIRE = object()

@dataclass(frozen=True)
class Refus2033:
    """Documentation retirée de la version publique."""
    motif: str
    issue: dict

@dataclass(frozen=True)
class Calcul2033:
    """Documentation retirée de la version publique."""
    id_societe: str
    annee: int
    id_exercice: str
    id_balance: int
    entrees: object
    resultat: object
    avertissements: tuple = (AVERTISSEMENT_REGIME,)

class OptionRefusee(ValueError):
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

def _refus(motif, issue, **params):
    return Refus2033(motif, {**issue, 'params': params})

def charger_tables(repertoire=None, millesime=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    chemins = {cle: repertoire / f"{nom}_{millesime}.csv" for cle, nom in NOMS_TABLES}
    if not all(c.is_file() for c in chemins.values()):
        return None
    return {cle: charger_table(c) for cle, c in chemins.items()}

def charger_tables_disponibles(repertoire=None, millesime=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    demandees = charger_tables(repertoire, millesime)
    if demandees is not None:
        return {millesime: demandees}
    annees = set()
    for _, nom in NOMS_TABLES:
        annees |= {int(m.group(1)) for c in repertoire.glob(f"{nom}_*.csv") if (m := re.fullmatch(rf"{re.escape(nom)}_(\d{{4}})\.csv", c.name))}
    for annee in sorted(annees, reverse=True):
        recentes = charger_tables(repertoire, annee)
        if recentes is not None:
            return {annee: recentes}
    return {}

def _refus_regime(soc, annee=None):
    """Documentation retirée de la version publique."""
    from db import fiscal_preparation
    id_societe = soc['id_societe']
    regime = fiscal_preparation.regime_effectif(soc).strip()
    code = regime.upper()
    synthese = {'societe': id_societe, **({} if annee is None else {'annee': annee})}
    if code in FAMILLE_LMNP:
        return None
    if code.startswith('LMP'):
        return _refus(MOTIF_LMP, ISSUE_LMP, **synthese)
    if code == 'IS' or code.endswith('-IS'):
        return _refus(MOTIF_IS, ISSUE_IS, **synthese)
    if code:
        page_2072 = code in ('IR', '2072-IR') and str(soc.get('regime_fiscal') or '').strip() == 'IR'
        if page_2072:
            return _refus(MOTIF_IR.format(regime=regime), ISSUE_IR, id_societe=id_societe)
        return _refus(MOTIF_IR.format(regime=regime), ISSUE_SYNTHESE, **synthese)
    return _refus(MOTIF_REGIME_VIDE, ISSUE_FICHE, id_societe=id_societe)

def _eligibilite(soc, annee, conn):
    refus = _refus_regime(soc, annee)
    if refus is not None:
        return refus
    plancher = annee_plancher(conn)
    if annee < plancher:
        return _refus(MOTIF_AVANT_PLANCHER.format(plancher=plancher), ISSUE_PLANCHER)
    return None

def _exercice(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    cloture = bornes_exercice(conn, id_societe, annee)['fin']
    dans_l_annee = conn.execute(
        "SELECT id_exercice, date_debut, date_fin FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
        "AND date_fin >= ? AND date_fin <= ? ORDER BY date_fin DESC, id_exercice", (id_societe, f"{annee:04d}-01-01",
                                                                                   f"{annee:04d}-12-31")).fetchall()
    for ligne in dans_l_annee:
        if ligne['date_fin'] == cloture:
            return exercice_par_id(conn, ligne['id_exercice'])
    if dans_l_annee:
        ligne = dans_l_annee[0]
        return _refus(MOTIF_EXERCICE_NON_CALE.format(debut=_fr(ligne['date_debut']), fin=_fr(ligne['date_fin']), annee=annee,
                                                     cloture=_fr(cloture)), ISSUE_FICHE, id_societe=id_societe)
    return _refus(MOTIF_SANS_EXERCICE.format(annee=annee), ISSUE_FICHE, id_societe=id_societe)

def _fr(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

def _ouverture(conn, id_societe, exercice):
    """Documentation retirée de la version publique."""
    propre = balance_courante(conn, id_societe, exercice['id_exercice'], 'ouverture')
    if propre is not None:
        return lignes_de(conn, propre['id'])
    precedent = exercice_precedent(conn, exercice)
    if precedent is not None:
        cloture = balance_courante(conn, id_societe, precedent['id_exercice'], 'cloture')
        if cloture is not None:
            return lignes_de(conn, cloture['id'])
    return None

def _stock_ouverture(id_societe, annee):
    """Documentation retirée de la version publique."""
    from .amortissements import get_reliquat_39c_initial
    saisie = get_reliquat_39c_initial(id_societe)
    if saisie and int(saisie['annee_reference']) == annee - 1:
        return int(saisie['montant_centimes'])
    return None

def lire_option_39c(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    if not id_societe or not id_exercice:
        return None
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?",
                         (CLE_OPTION + str(id_exercice), str(id_societe))).fetchone()
    if not ligne:
        return None
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in ('a', 'c') else None

def calculer_depuis_la_balance(id_societe, annee, repertoire_tables=None, tables=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    with get_db_context() as conn:
        soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
        if soc is None:
            return _refus(MOTIF_SOCIETE_INCONNUE, ISSUE_PLANCHER)
        refus = _eligibilite(dict(soc), annee, conn)
        if refus is not None:
            return refus
        exercice = _exercice(conn, id_societe, annee)
        if isinstance(exercice, Refus2033):
            return exercice
        balance = balance_courante(conn, id_societe, exercice['id_exercice'], 'cloture')
        if balance is None:
            return _refus(MOTIF_SANS_BALANCE.format(annee=annee), ISSUE_IMPORT)
        lignes = lignes_de(conn, balance['id'])
        ouverture = _ouverture(conn, id_societe, exercice)
        option = lire_option_39c(conn, id_societe, exercice['id_exercice'])
        stock = _stock_ouverture(id_societe, annee)
    try:
        entrees = d3.Entrees2033(
            annee=annee, exercice_debut=exercice['date_debut'], exercice_fin=exercice['date_fin'],
            balance=tuple((l.compte, l.compte_aux, l.debit, l.credit) for l in lignes),
            balance_ouverture=None if ouverture is None else tuple((l.compte, l.compte_aux, l.debit, l.credit)
                                                                    for l in ouverture),
            complements=None, stock_39c_ouverture=stock, deficits_anterieurs=None, option_39c=option,
            immeubles_en_usufruit=(), comptes_supprimes=COMPTES_SUPPRIMES_ANC_2022_06)
    except d3.ErreurEntrees as erreur:

        if isinstance(erreur, d3.ErreurEntreesBailleur):
            return _refus(MOTIF_ENTREES.format(detail=message_pour_utilisateur(erreur)), ISSUE_IMPORT)
        logging.warning("Entrées de la 2033 refusées : %s", erreur)
        return _refus(MOTIF_ENTREES.format(detail="le détail est dans le journal"), ISSUE_IMPORT)
    if tables is None:
        tables = charger_tables_disponibles(repertoire_tables, annee + 1)
    return Calcul2033(id_societe, annee, exercice['id_exercice'], balance['id'], entrees, d3.calculer_2033(entrees, tables))

def enregistrer_option_39c(conn, id_societe, id_exercice, valeur):
    """Documentation retirée de la version publique."""
    from db import journal_clotures
    texte = '' if valeur is None else str(valeur).strip().lower()
    if texte not in VALEURS_OPTION:
        raise OptionRefusee(_refus(MOTIF_OPTION_INCONNUE, ISSUE_OPTION, id_societe=id_societe))
    soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if soc is None:
        raise OptionRefusee(_refus(MOTIF_SOCIETE_INCONNUE, ISSUE_PLANCHER))
    refus = _refus_regime(dict(soc))
    if refus is not None:
        raise OptionRefusee(refus)
    exercice = conn.execute("SELECT id_societe, COALESCE(archive, 0) FROM exercices_comptables WHERE id_exercice = ?",
                            (id_exercice,)).fetchone()
    if exercice is None or str(exercice[0]) != str(id_societe):
        raise OptionRefusee(_refus(MOTIF_EXERCICE_AUTRE, ISSUE_FICHE, id_societe=id_societe))
    if exercice[1]:
        raise OptionRefusee(_refus(MOTIF_EXERCICE_ARCHIVE, ISSUE_FICHE, id_societe=id_societe))
    message = journal_clotures.message_exercice_verrouille(conn, id_exercice)
    if message:

        issue = ISSUE_VERROU if journal_clotures.etat_exercice(conn, id_exercice)['etat'] == 'verrouille' else ISSUE_CLOTURE
        raise OptionRefusee(_refus(message, issue, id_societe=id_societe, id_exercice=id_exercice))
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?",
                         (CLE_OPTION + str(id_exercice), str(id_societe))).fetchone()
    avant = None if ligne is None else ('' if ligne[0] is None else str(ligne[0]))
    if (avant or '') == texte:
        return texte or None
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)",
                 (CLE_OPTION + str(id_exercice), texte, str(id_societe)))
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "est_automatique, id_societe) VALUES ('option_39c_enregistree', 'option_39c', ?, ?, ?, ?, 0, ?)",
        (str(id_exercice), f"Option de l'art. 39 C de l'exercice {id_exercice} : {avant or 'à choisir'} -> {texte or 'à choisir'}",
         json.dumps({'option': avant or ''}, ensure_ascii=False), json.dumps({'option': texte}, ensure_ascii=False),
         str(id_societe)))
    return texte or None

def _lire_synthese(id_societe, annee):
    """Documentation retirée de la version publique."""
    from . import par_regime
    synthese = par_regime.get_synthese_fiscale_v2(int(annee), id_societe)
    for entite in (synthese or {}).get('societes', []):
        if entite.get('id_societe') == id_societe:
            regime = str(entite.get('regime_fiscal') or '').strip()
            if not regime.upper().startswith('LMNP'):
                return None, regime
            return dict(entite.get('lignes_formulaire') or {}), regime
    return None, None

def lignes_du_flux(id_societe, annee):
    """Documentation retirée de la version publique."""
    return _lire_synthese(id_societe, annee)[0]

def comparer_au_flux(calcul2033, flux=_A_LIRE):
    """Documentation retirée de la version publique."""
    raison = None
    if flux is _A_LIRE:
        flux, regime_synthese = _lire_synthese(calcul2033.id_societe, calcul2033.annee)
        if flux is None and regime_synthese is not None:
            raison = (f"régime brut ≠ régime effectif : la synthèse par régime lit le régime « {regime_synthese or 'vide'} » "
                      "(colonne historique), le calcul de la balance le régime effectif de l'entité (LMNP)")
    return d3.comparer(calcul2033.resultat, flux, raison)
