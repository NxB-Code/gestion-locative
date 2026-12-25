"""Documentation retirée de la version publique."""
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from db.balance_importee import balance_courante, lignes_de
from db.core import get_db_context
from db.formes_juridiques import entite_depose_2072
from db.plancher import annee_plancher

from .copro_n1 import reintegration_copro_existe
from .liasse import arrondir_euro, charger_table
from .liasse import declaration_2072 as d2
from .moteur_ir import LIGNES_PAR_BIEN, resultat_ir
from .refs_2072 import get_synthese_2072

REPERTOIRE_TABLES = Path(__file__).resolve().parent / 'liasse' / 'tables'
NOMS_TABLES = (('A1', '2072-A1'), ('A1-PRETE', '2072-A1-PRETE'), ('SD', '2072-SD'))

POINTS_PRET = ('loyer_sur_bien_prete', 'pret_gratuit_partiel', 'local_prete_valeur_locative', 'pret_dates_a_confirmer',
               'dependance_sans_logement_prete', 'pret_archive_sans_date_fin')
_LIEN_BIEN = re.compile(r'/biens/([^/]+)/modifier')

MOTIF_SOCIETE_INCONNUE = "Société introuvable."
MOTIF_IS = "Cette société est à l'impôt sur les sociétés : elle dépose une déclaration 2065, pas une 2072."
MOTIF_PERSONNE = ("Cette entité est une personne physique ou une indivision : elle ne dépose pas de 2072, ses revenus "
                  "fonciers vont sur sa 2044.")
MOTIF_REGIME_VIDE = "Le régime fiscal de cette société n'est pas renseigné."
MOTIF_AUTRE_REGIME = "Le régime fiscal « {regime} » ne relève pas de la déclaration 2072."
MOTIF_AVANT_PLANCHER = "Année antérieure au plancher {plancher} : le logiciel ne contient pas de données avant cette année."
MOTIF_FLUX_SANS_2072 = ("Régime effectif IR mais calcul des flux sans 2072 (régime brut de la fiche différent) : renvoi au lot de "
                        "suites ; aucun montant n'est calculé.")
MOTIF_SANS_BALANCE ="Aucune balance de clôture importée pour {annee}."
MOTIF_EXERCICE_NON_CIVIL = "L'exercice {annee} n'est pas l'année civile : la 2072 couvre l'année civile."
MOTIF_SANS_BIEN = "Cette société n'a aucun bien actif : il n'y a pas d'annexe A1 à établir."
MOTIF_BIEN_ARCHIVE = "bien archivé ou vendu dans l'année : la balance sans axe ne peut pas être répartie"
MOTIF_IMMEUBLE_MIXTE = ("immeuble dont un bien est prêté gratuitement et un autre non : la balance sans axe ne peut pas "
                        "être répartie")

ISSUE_IS = {'libelle': "Déclaration 2065 (lot DEC-3)", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_PERSONNE = {'libelle': "2044, page Compléments de la 2044", 'endpoint': 'fiscal.fiscal_2072'}
ISSUE_FICHE = {'libelle': "Renseigner la fiche de la société", 'endpoint': 'societes.societes_modifier'}
ISSUE_ANNEE = {'libelle': "Choisir une année à partir du plancher", 'endpoint': 'fiscal.fiscal_synthese'}
ISSUE_IMPORT = {'libelle': "Importer la balance de clôture", 'endpoint': 'comptabilite_import.import_balance'}

@dataclass(frozen=True)
class Refus2072:
    """Documentation retirée de la version publique."""
    motif: str
    issue: dict

@dataclass(frozen=True)
class Calcul2072:
    """Documentation retirée de la version publique."""
    id_societe: str
    annee: int
    id_balance: int
    entrees: object
    resultat: object
    calcul_flux: object = None
    biens_des_immeubles: object = None

def _refus(motif, issue, **params):
    return Refus2072(motif, {**issue, 'params': params})

def charger_tables(repertoire=None, millesime=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    chemins = {cle: repertoire / f"{nom}_{millesime}.csv" for cle, nom in NOMS_TABLES}
    if not all(c.is_file() for c in chemins.values()):
        return None
    return {cle: charger_table(c) for cle, c in chemins.items()}

COLONNE_SANS_ASSOCIE = "à renseigner"

def initiales(nom_complet):
    """Documentation retirée de la version publique."""
    mots = [m for m in re.split(r'[\s\-]+', str(nom_complet or '').strip()) if m]
    return ''.join(m[0].upper() + '.' for m in mots) or '?'

def _eligibilite(soc, annee, conn):
    """Documentation retirée de la version publique."""
    from db import fiscal_preparation
    id_societe = soc['id_societe']

    regime = fiscal_preparation.regime_effectif(soc).strip()
    code = regime.upper()
    forme = soc['forme_juridique']
    if code == 'IS' or code.endswith('-IS'):
        return _refus(MOTIF_IS, ISSUE_IS)
    famille_ir = code == 'IR' or code.endswith('-IR')
    if not entite_depose_2072('IR' if famille_ir else regime, forme):
        if famille_ir:
            return _refus(MOTIF_PERSONNE, ISSUE_PERSONNE, id_societe=id_societe, annee=annee)
        if regime == '':
            return _refus(MOTIF_REGIME_VIDE, ISSUE_FICHE, id_societe=id_societe)
        return _refus(MOTIF_AUTRE_REGIME.format(regime=regime), ISSUE_FICHE, id_societe=id_societe)
    plancher = annee_plancher(conn)
    if annee < plancher:
        return _refus(MOTIF_AVANT_PLANCHER.format(plancher=plancher), ISSUE_ANNEE)
    return None

def _balance_de_cloture(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    debut, fin = f"{annee}-01-01", f"{annee}-12-31"
    exercices = [dict(e) for e in conn.execute(
        "SELECT id_exercice, date_debut, date_fin FROM exercices_comptables WHERE id_societe = ? "
        "AND COALESCE(archive, 0) = 0 ORDER BY date_debut", (id_societe,)).fetchall()]
    civils = [e for e in exercices if (e['date_debut'], e['date_fin']) == (debut, fin)]
    if not civils:
        chevauchent = [e for e in exercices if e['date_debut'] <= fin and e['date_fin'] >= debut]
        if chevauchent:
            return _refus(MOTIF_EXERCICE_NON_CIVIL.format(annee=annee), ISSUE_FICHE, id_societe=id_societe)
        return _refus(MOTIF_SANS_BALANCE.format(annee=annee), ISSUE_IMPORT)
    balance = balance_courante(conn, id_societe, civils[0]['id_exercice'], 'cloture')
    if balance is None:
        return _refus(MOTIF_SANS_BALANCE.format(annee=annee), ISSUE_IMPORT)
    return balance['id'], lignes_de(conn, balance['id'])

def _biens_du_point(point):
    """Documentation retirée de la version publique."""
    def liste_de_textes(valeur):
        return (list(valeur) if isinstance(valeur, (list, tuple)) and all(isinstance(b, str) and b for b in valeur)
                else None)

    biens = liste_de_textes(point.get('biens'))
    if biens:
        return biens
    trouve = _LIEN_BIEN.fullmatch(point.get('lien') or '')
    if point.get('nombre') == 1 and trouve:
        return [unquote(trouve.group(1))]
    return None

def _points_de_pret(alertes):
    """Documentation retirée de la version publique."""
    par_bien, societe = {}, []
    for point in alertes or []:
        if point.get('code') not in POINTS_PRET:
            continue
        motif = f"point « {point['code']} » du moteur des flux : {point.get('message', '')}"
        biens = _biens_du_point(point)
        if biens is None:
            societe.append(motif)
        else:
            for bien in biens:
                par_bien[bien] = (par_bien[bien] + ' ; ' + motif) if bien in par_bien else motif
    return par_bien, (' ; '.join(societe) if societe else None)

def _biens_prete_partiel(alertes):
    """Documentation retirée de la version publique."""
    partiels = set()
    for point in alertes or []:
        if point.get('code') == 'pret_gratuit_partiel':
            partiels.update(_biens_du_point(point) or ())
    return partiels

def _autre_bien_archive_dans_l_annee(conn, id_societe, annee, retenus):
    """Documentation retirée de la version publique."""
    marques = ','.join('?' * len(retenus))
    exclusion = f" AND id_bien NOT IN ({marques})" if retenus else ''
    ligne = conn.execute(
        "SELECT 1 FROM biens WHERE id_societe = ? AND COALESCE(archive, 0) = 1 "
        "AND (COALESCE(date_archive, '') = '' OR date_archive >= ?)" + exclusion + " LIMIT 1",
        (id_societe, f"{annee}-01-01", *retenus)).fetchone()
    return ligne is not None

def _biens_de(ligne):
    """Documentation retirée de la version publique."""
    return list(ligne.get('biens') or [ligne['id_bien']])

def _immeubles(conn, id_societe, annee, calcul, synthese):
    """Documentation retirée de la version publique."""
    lignes = (synthese or {}).get('immeubles') or []
    alertes = calcul.get('temoins', {}).get('alertes_provisoires')
    points_bien, point_societe = _points_de_pret(alertes)
    partiels = _biens_prete_partiel(alertes)
    archive = None
    retenus = [b for ligne in lignes for b in _biens_de(ligne)]
    if len(lignes) == 1 and _autre_bien_archive_dans_l_annee(conn, id_societe, annee, retenus):
        archive = MOTIF_BIEN_ARCHIVE
    sortie = []
    for ligne in lignes:
        id_bien = ligne['id_bien']
        membres = _biens_de(ligne)
        du_bien = ' ; '.join(points_bien[b] for b in membres if b in points_bien)
        mixte = MOTIF_IMMEUBLE_MIXTE if ligne.get('pret_mixte') else None
        motif = ' ; '.join(m for m in (du_bien or point_societe, mixte, archive) if m) or None
        toute_annee = bool(ligne['retire'])
        partiel = not toute_annee and any(b in partiels for b in membres)
        sortie.append(d2.Immeuble(code=id_bien, libelle=id_bien, axes=(), prete_toute_annee=toute_annee,
                                  prete_partiel=partiel, habitation=True, nb_locaux=None, a_servir=motif))
    return sortie

def _associes(conn, synthese):
    """Documentation retirée de la version publique."""
    bien_du_numero = {l['numero']: l['id_bien'] for l in (synthese or {}).get('immeubles') or []}
    repartition = (synthese or {}).get('repartition') or {}
    sortie = []
    for part in repartition.get('associes', []):
        ligne = conn.execute("SELECT nb_parts FROM associes WHERE id_associe = ?", (part['id_associe'],)).fetchone()
        sortie.append(d2.Associe(
            id=str(part['id_associe']), initiales=initiales(part.get('nom_complet')), parts=int((ligne['nb_parts'] if ligne else 0) or 0),
            annee_entiere=part.get('jours_detention') == part.get('jours_annee'),
            immeubles_occupes=tuple(bien_du_numero[n] for n in part.get('immeubles_gratuits', ()))))
    return _associes_si_parts_coherentes(repartition, sortie)

def _associes_si_parts_coherentes(repartition, associes):
    """Documentation retirée de la version publique."""

    total_non_renseigne = repartition.get('nb_parts_total_renseigne') is False and bool(repartition.get('associes'))
    incoherent = (repartition.get('parts_coherentes') is False or repartition.get('parts_entieres_coherentes') is False
                  or total_non_renseigne)
    if not incoherent:
        return associes
    colonnes = [d2.Associe(id=str((p.get('ids_associe') or [p['cle']])[0]), initiales=initiales(p.get('nom_complet')), parts=0,
                           annee_entiere=False)
                for p in repartition.get('personnes') or []]
    return colonnes or [d2.Associe(id='aucun', initiales=COLONNE_SANS_ASSOCIE, parts=0, annee_entiere=False)]

def _regularisation_transmise(id_societe, annee, immeubles, calcul, regularisation):
    """Documentation retirée de la version publique."""
    codes = {i.code for i in immeubles}
    zeros = {code for code in regularisation['zeros'] if code in codes}
    if not reintegration_copro_existe(id_societe, annee):
        return {code: {'14': 0} for code in zeros}
    montant = int(calcul['lignes']['230'])
    if montant == 0:
        return {i.code: {'14': 0} for i in immeubles}
    if regularisation['cas'] == 'contradiction':
        return {}
    transmis = {code: {'14': 0} for code in zeros}
    if regularisation['immeuble'] in codes:
        transmis[regularisation['immeuble']] = {'14': montant}
    return transmis

def calculer_depuis_la_balance(id_societe, annee, repertoire_tables=None, tables=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    with get_db_context() as conn:
        soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?",
                           (id_societe,)).fetchone()
        if soc is None:
            return _refus(MOTIF_SOCIETE_INCONNUE, ISSUE_ANNEE)
        refus = _eligibilite(dict(soc), annee, conn)
        if refus is not None:
            return refus
        lue = _balance_de_cloture(conn, id_societe, annee)
        if isinstance(lue, Refus2072):
            return lue
        id_balance, lignes = lue
        calcul = resultat_ir(id_societe, annee)
        synthese = get_synthese_2072(id_societe, annee, resultat=calcul)
        if synthese is None:
            return _refus(MOTIF_FLUX_SANS_2072, ISSUE_FICHE, id_societe=id_societe)
        immeubles = _immeubles(conn, id_societe, annee, calcul, synthese)
        if not immeubles:
            return _refus(MOTIF_SANS_BIEN, ISSUE_FICHE, id_societe=id_societe)
        associes = _associes(conn, synthese)
    entrees = d2.Entrees2072(
        annee=annee, exercice_debut=f"{annee}-01-01", exercice_fin=f"{annee}-12-31",
        balance=tuple((l.compte, None, l.debit, l.credit) for l in lignes),
        immeubles=tuple(immeubles), associes=tuple(associes), nb_parts_total=int(soc['nb_parts_total'] or 0),
        complements=_regularisation_transmise(id_societe, annee, immeubles, calcul, synthese['annexes']['regularisation_230']))
    if tables is None:
        tables = {}
        chargees = charger_tables(repertoire_tables, annee + 1)
        if chargees is not None:
            tables[annee + 1] = chargees
    return Calcul2072(id_societe, annee, id_balance, entrees, d2.calculer_2072(entrees, tables), calcul,
                      {l['id_bien']: tuple(_biens_de(l)) for l in synthese.get('immeubles') or []})

A1_PAR_BIEN = (('211', '1'), ('221', '6'), ('222', '7'), ('223', '8'), ('224', '9'), ('225', '10'), ('227', '12'),
               ('229', '13'), ('230', '14'), ('250', '17'))
A1_SOCIETE = A1_PAR_BIEN + (('215', '5'), ('240', '16'), ('261', '18'), ('261', '23'))
SD_PAR_FLUX = (('215', 'R1'), ('224', 'R2'), ('240', 'R3'), ('250', 'R4'), ('261', 'R5'))
A2_PAR_FLUX = (('l111', 'A'), ('l112', 'B'), ('l113', 'D'), ('l114', 'E'))

def valeurs_flux(id_societe, annee, calcul=None, immeuble_unique=None):
    """Documentation retirée de la version publique."""
    calcul = resultat_ir(id_societe, annee, calcul)
    synthese = get_synthese_2072(id_societe, annee, resultat=calcul)
    if synthese is None:
        return None
    lignes = calcul['lignes']
    flux = {'SD': {case: arrondir_euro(lignes[code]) for code, case in SD_PAR_FLUX}, 'A1': {}, 'A2': {}}
    if immeuble_unique is not None:
        flux['A1'][immeuble_unique] = {case: arrondir_euro(lignes[code]) for code, case in A1_SOCIETE}
    else:
        annexes = synthese['annexes']
        for cle in annexes['ordre']:
            ligne = annexes['non_reparti'] if cle == '' else annexes['par_immeuble'][cle]
            flux['A1'][cle] = {case: arrondir_euro(ligne[code]) for code, case in A1_PAR_BIEN}
        regul = annexes.get('regularisation_230') or {}
        if regul.get('immeuble') is None and regul.get('montant'):
            for code in regul.get('concernes') or ():
                if code in flux['A1']:
                    flux['A1'][code]['14'] = None
    for part in (synthese.get('repartition') or {}).get('associes', []):
        flux['A2'][str(part['id_associe'])] = {case: arrondir_euro(part[cle]) for cle, case in A2_PAR_FLUX}
    return flux

def flux_dans_l_immeuble_unique(calcul_flux, code, biens=None):
    """Documentation retirée de la version publique."""
    autres = [bien for bien, ligne in calcul_flux['par_bien'].items()
              if bien not in ('', code, *(biens or ())) and any(ligne.get(c) for c in LIGNES_PAR_BIEN)]
    return not autres

def comparer_au_flux(calcul2072, resultat_flux=None):
    """Documentation retirée de la version publique."""
    calcul_flux = resultat_flux if resultat_flux is not None else calcul2072.calcul_flux
    unique = calcul2072.entrees.immeubles[0].code if len(calcul2072.entrees.immeubles) == 1 else None
    if calcul_flux is None:
        calcul_flux = resultat_ir(calcul2072.id_societe, calcul2072.annee)
    comparable = unique is None or flux_dans_l_immeuble_unique(
        calcul_flux, unique, (calcul2072.biens_des_immeubles or {}).get(unique))
    flux = valeurs_flux(calcul2072.id_societe, calcul2072.annee, calcul_flux, immeuble_unique=unique if comparable else None)
    if flux is None:
        return None
    if not comparable:
        flux['A1'] = {cle: {case: None for case in cases} for cle, cases in flux['A1'].items()}
    return d2.comparer(calcul2072.resultat, flux)
