"""Documentation retirée de la version publique."""
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType

from db.core import get_db_context
from services.refus_metier import RefusMetier

from . import d2033_balance as ad
from . import deficits_bic
from .d2033_balance import Refus2033
from .liasse import charger_table
from .liasse import declaration_2031 as d31
from .liasse import declaration_2033 as d3
from .liasse import declaration_2033de as d3de
from .liasse.declaration_2033 import COMPLEMENTS_ADMIS
from .liasse.moteur import INCERTAIN, ZERO
from .liasse.suivi_deficits_bic import calculer_suivi

REPERTOIRE_TABLES = ad.REPERTOIRE_TABLES
NOMS_TABLES_DEC3B = (('D', '2033-D'), ('E', '2033-E'), ('2031', '2031'), ('2042', '2042CPRO-LMNP'))
CLE_COMPLEMENT = '2033b_complement:'
_DECIMAL = re.compile(r'[0-9]+')
ID_DUREE_AUTRE = d31.ID_DUREE_AUTRE
MOTIF_CASE_INCONNUE = "Case inconnue : les compléments du cadre B admis sont {admis}."
MOTIF_SUIVI_LIGNE_2 = ("suivi des déficits : la ligne 2 de la 2031 (revenus mobiliers) n'est pas zéro ou est à servir : le résultat de la "
                       "ligne 4 n'est pas connu du suivi, imputation et bénéfice net à servir (jamais 352 - 354 brut)")
MOTIF_MONTANT ="Montant invalide : des centimes entiers positifs ou nuls (ou vide pour « à servir »)."
ISSUE_COMPLEMENT = ad.ISSUE_SYNTHESE

class ComplementRefuse(RefusMetier):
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

@dataclass(frozen=True)
class CalculDEC3b:
    """Documentation retirée de la version publique."""
    calcul2033_dec3a: object
    entrees: object
    resultat2033: object
    resultat2033de: object
    resultat2031: object
    resultat2042: object
    suivi: object
    avertissements: tuple

def charger_tables_dec3b(repertoire=None, millesime=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    chemins = {cle: repertoire / f"{nom}_{millesime}.csv" for cle, nom in NOMS_TABLES_DEC3B}
    if not all(c.is_file() for c in chemins.values()):
        return None
    return {cle: charger_table(c) for cle, c in chemins.items()}

def charger_tables_dec3b_disponibles(repertoire=None, millesime=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    demandees = charger_tables_dec3b(repertoire, millesime)
    if demandees is not None:
        return {millesime: demandees}
    annees = set()
    for _, nom in NOMS_TABLES_DEC3B:
        annees |= {int(m.group(1)) for c in repertoire.glob(f"{nom}_*.csv")
                   if (m := re.fullmatch(rf"{re.escape(nom)}_(\d{{4}})\.csv", c.name))}
    for annee in sorted(annees, reverse=True):
        recentes = charger_tables_dec3b(repertoire, annee)
        if recentes is not None:
            return {annee: recentes}
    return {}

def lire_complements_2033b(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    complements, avertissements = {}, []
    for case in COMPLEMENTS_ADMIS:
        cle = f"{CLE_COMPLEMENT}{id_exercice}:{case}"
        ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (cle, str(id_societe))).fetchone()
        texte = '' if ligne is None or ligne[0] is None else str(ligne[0]).strip()
        if not texte:
            complements[case] = None
        elif _DECIMAL.fullmatch(texte):
            complements[case] = int(texte)
        else:
            complements[case] = None
            avertissements.append(f"complément illisible, case {case} à servir : {cle} = {texte!r}")
    return complements, avertissements

def _refus(motif, issue, **params):
    return Refus2033(motif, {**issue, 'params': params})

def enregistrer_complement_2033b(conn, id_societe, id_exercice, case, centimes):
    """Documentation retirée de la version publique."""
    from db import journal_clotures
    if case not in COMPLEMENTS_ADMIS:
        raise ComplementRefuse(_refus(MOTIF_CASE_INCONNUE.format(admis=', '.join(COMPLEMENTS_ADMIS)), ISSUE_COMPLEMENT,
                                      id_societe=id_societe))
    if centimes is not None and (isinstance(centimes, bool) or not isinstance(centimes, int) or centimes < 0):
        raise ComplementRefuse(_refus(MOTIF_MONTANT, ISSUE_COMPLEMENT, id_societe=id_societe))
    texte = '' if centimes is None else str(centimes)
    soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if soc is None:
        raise ComplementRefuse(_refus(ad.MOTIF_SOCIETE_INCONNUE, ad.ISSUE_PLANCHER))
    refus = ad._refus_regime(dict(soc))
    if refus is not None:
        raise ComplementRefuse(refus)
    exercice = conn.execute("SELECT id_societe, COALESCE(archive, 0) FROM exercices_comptables WHERE id_exercice = ?",
                            (id_exercice,)).fetchone()
    if exercice is None or str(exercice[0]) != str(id_societe):
        raise ComplementRefuse(_refus(ad.MOTIF_EXERCICE_AUTRE, ad.ISSUE_FICHE, id_societe=id_societe))
    if exercice[1]:
        raise ComplementRefuse(_refus("Cet exercice est archivé : un complément du cadre B ne s'écrit pas sur un exercice archivé.",
                                      ad.ISSUE_FICHE, id_societe=id_societe))
    message = journal_clotures.message_exercice_verrouille(conn, id_exercice)
    if message:
        issue = ad.ISSUE_VERROU if journal_clotures.etat_exercice(conn, id_exercice)['etat'] == 'verrouille' else ad.ISSUE_CLOTURE
        raise ComplementRefuse(_refus(message, issue, id_societe=id_societe, id_exercice=id_exercice))
    cle = f"{CLE_COMPLEMENT}{id_exercice}:{case}"
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (cle, str(id_societe))).fetchone()
    avant = None if ligne is None else ('' if ligne[0] is None else str(ligne[0]))
    if (avant or '') == texte:
        return centimes
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)", (cle, texte, str(id_societe)))
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
        "est_automatique, id_societe) VALUES ('complement_2033b_enregistre', 'complement_2033b', ?, ?, ?, ?, 0, ?)",
        (f"{id_exercice}:{case}", f"Complément {case} de la 2033-B de l'exercice {id_exercice} : {avant or 'à servir'} -> {texte or 'à servir'}",
         json.dumps({'centimes': avant or ''}, ensure_ascii=False), json.dumps({'centimes': texte}, ensure_ascii=False), str(id_societe)))
    return centimes

def _revenus_mobiliers_nuls(resultat2031):
    """Documentation retirée de la version publique."""
    c2 = resultat2031.cases.get('C2-TOTAL')
    return c2 is not None and c2.etat == ZERO

def _resultat_annee(resultat2033, resultat2031=None):
    """Documentation retirée de la version publique."""
    sortie = {}
    sans_x = resultat2031 is not None and not _revenus_mobiliers_nuls(resultat2031)
    for borne, cases in resultat2033.option_39c['bornes'].items():
        a, b = cases.get('352'), cases.get('354')
        sortie[borne] = None if sans_x or a is None or b is None or a.valeur_euros is None or b.valeur_euros is None else a.valeur_euros - b.valeur_euros
    return sortie

def _bornes_incertaines(resultat2033):
    """Documentation retirée de la version publique."""
    sortie = []
    for borne, cases in resultat2033.option_39c['bornes'].items():
        if any(cases.get(c) is not None and cases[c].etat == INCERTAIN for c in ('352', '354')):
            sortie.append(borne)
    return tuple(sortie)

def calculer_liasse_lmnp(id_societe, annee, repertoire_tables=None, tables=None, tables_dec3b=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    calc = ad.calculer_depuis_la_balance(id_societe, annee, repertoire_tables, tables)
    if isinstance(calc, Refus2033):
        return calc
    with get_db_context() as conn:
        complements, av1 = lire_complements_2033b(conn, id_societe, calc.id_exercice)
        origines, av2 = deficits_bic.lire_origines(conn, id_societe)
        soc = conn.execute("SELECT nom_societe, adresse_siege, siren FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    identification = d31.Identification2031(soc['nom_societe'], soc['adresse_siege'], soc['siren'])
    tables_2033 = tables or ad.charger_tables_disponibles(repertoire_tables, annee + 1)
    tables_d = tables_dec3b or charger_tables_dec3b_disponibles(repertoire_tables, annee + 1)
    parametres = d31.parametres_suivi(tables_d.get(annee + 1))
    suivi0 = calculer_suivi(annee, origines, parametres)
    total = suivi0.total_reportable
    entrees = replace(calc.entrees, complements=complements, deficits_anterieurs=total)
    res2033 = d3.calculer_2033(entrees, tables_2033)
    bornes_variantes = None
    if suivi0.total_reportable_6ans is not None and suivi0.total_reportable_6ans != total:
        res6 = d3.calculer_2033(replace(entrees, deficits_anterieurs=suivi0.total_reportable_6ans), tables_2033)
        bornes_variantes = {ID_DUREE_AUTRE: res6.option_39c['bornes']}
    res3de = d3de.calculer_2033de(entrees, res2033, tables_d)
    r31 = d31.calculer_2031(entrees, res2033, identification, tables_d, (), bornes_variantes)
    if 'REGIME' in r31.cases:
        regime = r31.cases['REGIME']
        avec = replace(regime, avertissements=regime.avertissements + (ad.AVERTISSEMENT_REGIME,))
        r31 = replace(r31, cases=MappingProxyType({**r31.cases, 'REGIME': avec}))

    suivi = calculer_suivi(annee, origines, parametres, _resultat_annee(res2033, r31), bornes_incertaines=_bornes_incertaines(res2033))
    r42 = d31.calculer_2042cpro(r31, suivi, tables_d, declarant=None)
    motif_l2 = ((MOTIF_SUIVI_LIGNE_2,) if parametres is not None and 'C2-TOTAL' in r31.cases and not _revenus_mobiliers_nuls(r31) else ())
    avertissements = (*calc.avertissements, *av1, *av2, *suivi.avertissements, *motif_l2)
    return CalculDEC3b(calc, entrees, res2033, res3de, r31, r42, suivi, avertissements)
