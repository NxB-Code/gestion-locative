"""Documentation retirée de la version publique."""
import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from db import avis_taxe_fonciere as atf
from db import balance_importee as bi
from db import declarations_deposees as dd
from db import is_taux_reduit
from db import methode_taxe_fonciere as mtf
from db.fiscal_preparation import regime_effectif
from db.plancher import annee_plancher
from db.registre_cpt import COMPTES_SUPPRIMES_ANC_2022_06, OUVERTURE_ANC_2022_06, plan_pour_entite
from db.tva_periodicite import periodicite_tva
from services import taxe_fonciere as tf
from services.refus_metier import RefusMetier, message_pour_utilisateur

from . import d2033_balance as ad
from . import deficits_is
from .exercice import bornes_exercice
from .liasse import charger_table
from .liasse import declaration_2065 as d65
from .liasse import liasse_is as lis
from .regimes_fiscaux import REGIMES_FISCAUX

REPERTOIRE_TABLES = Path(__file__).resolve().parent / 'liasse' / 'tables'
CLE_COMPLEMENTS = 'liasse_is_complements:'
NATURE_DEPOT = '2065'
PCG_TAXES_FONCIERES = '63512'
FORMULAIRE_K4, CASE_K4 = '2058-B', 'K4'
VARIANTE_STOCK_RECALCULE = d65.VARIANTE_STOCK_RECALCULE
VARIANTE_TF_SUIT = d65.VARIANTE_TF_SUIT_LA_COMPTABILITE

K4_COMPLEMENT = 'complement'
K4_DIS1_REFERENCE = 'dis1_reference'
K4_DIS1_ANCIENNE = 'dis1_ancienne'
K4_ABSENT = 'absent'

MOTIF_SOCIETE_INCONNUE = ad.MOTIF_SOCIETE_INCONNUE
MOTIF_PAS_IS = "Cette entité n'est pas à l'impôt sur les sociétés : la liasse de l'IS (2065) ne la concerne pas."
MOTIF_REGIME_VIDE = ad.MOTIF_REGIME_VIDE
MOTIF_AVANT_PLANCHER = ad.MOTIF_AVANT_PLANCHER
MOTIF_SANS_EXERCICE = ad.MOTIF_SANS_EXERCICE
MOTIF_EXERCICE_NON_CALE = ad.MOTIF_EXERCICE_NON_CALE
MOTIF_SANS_BALANCE = ad.MOTIF_SANS_BALANCE
MOTIF_ENTREES = "Balance ou compléments inutilisables pour la liasse de l'IS : {detail}"
MOTIF_CASE_INCONNUE = "Case inconnue de la liasse de l'IS : {formulaire} {case}."
MOTIF_CASE_CALCULEE = "La case {formulaire} {case} est calculée par le logiciel : elle ne se saisit pas."
MOTIF_MONTANT = "Montant refusé pour {formulaire} {case} : un nombre entier de centimes est attendu (ou rien : à renseigner)."
MOTIF_FORME = "Compléments refusés : {formulaire : {case : centimes}} est attendu."

MOTIF_SAISIE_AVEC_CLOTURE = ("La case {formulaire} {case} ne se saisit pas : la clôture de l'exercice précédent est importée, "
                             "le logiciel lit cette case dans cette clôture.")
MOTIF_PART_NEGATIVE = "Montant refusé pour {formulaire} {case} : une part à plus d'un an ne peut pas être négative."
MOTIF_PART_NON_OFFERTE = ("La case {formulaire} {case} ne se saisit pas : la ligne de montant brut dont elle est une part s'imprime 0 €, "
                          "il n'y a rien à répartir.")
MOTIF_EXERCICE_AUTRE = ad.MOTIF_EXERCICE_AUTRE
MOTIF_EXERCICE_ARCHIVE = "Cet exercice est archivé : un complément de la liasse de l'IS ne s'écrit pas sur un exercice archivé."
RENVOI_CPT4A = ("part à moins d'un an des emprunts non fournie : CPT-4a n'offre aucune fonction publique qui la somme (renvoi R-4-CPT4a) ; "
                "les cases d'échéances de la 2057 qui en dépendent restent à renseigner")

@dataclass(frozen=True)
class Refus2065:
    """Documentation retirée de la version publique."""
    motif: str
    issue: dict

@dataclass(frozen=True)
class CalculLiasseIS:
    """Documentation retirée de la version publique."""
    id_societe: str
    annee: int
    id_exercice: str
    id_balance: int
    entrees: object
    resultat: object
    k4_source: str
    avertissements: tuple = ()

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

def _refus(motif, issue, **params):
    return Refus2065(motif, {**issue, 'params': params})

def _fr(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"

def charger_tables_is(repertoire=None):
    """Documentation retirée de la version publique."""
    repertoire = Path(repertoire) if repertoire is not None else REPERTOIRE_TABLES
    jeux = {}
    for formulaire in d65.FORMULAIRES_ASSEMBLES:
        for chemin in repertoire.glob(f"{formulaire}_*.csv"):
            m = re.fullmatch(rf"{re.escape(formulaire)}_(\d{{4}})\.csv", chemin.name)
            if m:
                jeux.setdefault(int(m.group(1)), {})[formulaire] = charger_table(chemin)
    return jeux

def lire_complements_liasse_is(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    cle = f"{CLE_COMPLEMENTS}{id_exercice}"
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (cle, str(id_societe))).fetchone()
    texte = '' if ligne is None or ligne[0] is None else str(ligne[0]).strip()
    if not texte:
        return {}, []
    try:
        brut = json.loads(texte)
        sortie = {}
        for formulaire, par_case in brut.items():
            sortie[formulaire] = {}
            for case, valeur in par_case.items():
                if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
                    raise ValueError(case)
                sortie[formulaire][case] = valeur
        return sortie, []
    except (ValueError, AttributeError, TypeError):
        return {}, [f"compléments illisibles, toutes les cases saisies à renseigner : {cle} = {texte[:60]!r}"]

def _formes_ok(complements):
    if not isinstance(complements, dict):
        return False
    return all(isinstance(f, str) and isinstance(par, dict) and all(isinstance(c, str) and c for c in par) for f, par in complements.items())

def _codes_connus(formulaire, repertoire=None, annee=None):
    """Documentation retirée de la version publique."""
    jeux = charger_tables_is(repertoire)
    millesimes = sorted(jeux, reverse=True)
    if annee is not None:
        millesimes = [m for m in millesimes if m <= annee] + [m for m in millesimes if m > annee]
    for millesime in millesimes:
        table = jeux[millesime].get(formulaire)
        if table is not None:
            return {ligne.case for ligne in table.lignes}
    return set()

def _refuser_ce_que_l_ecran_n_offre_pas(conn, id_societe, id_exercice, millesime, propres):
    """Documentation retirée de la version publique."""
    deja, _ = lire_complements_liasse_is(conn, id_societe, id_exercice)

    def nouvelle(formulaire, case):
        valeur = propres.get(formulaire, {}).get(case)
        return valeur is not None and deja.get(formulaire, {}).get(case) != valeur
    sans_cloture = d65.codes_saisis_sans_cloture('2058-C')
    presentes = [c for c in sans_cloture if propres.get('2058-C', {}).get(c) is not None]
    if presentes:
        exercice = conn.execute("SELECT * FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,)).fetchone()
        precedent = bi.exercice_precedent(conn, dict(exercice)) if exercice is not None else None
        if _lignes(conn, id_societe, precedent)[0] is not None:
            nouvelles = [c for c in presentes if nouvelle('2058-C', c)]
            if nouvelles:
                raise ComplementRefuse(_refus(MOTIF_SAISIE_AVEC_CLOTURE.format(formulaire='2058-C', case=nouvelles[0]), ad.ISSUE_FICHE,
                                              id_societe=id_societe))
            for case in presentes:
                del propres['2058-C'][case]
    saisies_immo = [c for c in d65.CASES_IMMO_FIN_A_SAISIR if nouvelle('2057', c)]
    for case in saisies_immo:
        if propres['2057'][case] < 0:
            raise ComplementRefuse(_refus(MOTIF_PART_NEGATIVE.format(formulaire='2057', case=case), ad.ISSUE_FICHE, id_societe=id_societe))
    if saisies_immo and millesime is not None:
        calcul = calculer_depuis_la_balance(conn, id_societe, millesime)
        if isinstance(calcul, CalculLiasseIS):
            if calcul.id_exercice != id_exercice:

                raise ComplementRefuse(_refus(MOTIF_PART_NON_OFFERTE.format(formulaire='2057', case=saisies_immo[0]), ad.ISSUE_FICHE,
                                              id_societe=id_societe))
            offertes = calcul.resultat.nombres.immo_fin_a_saisir
            for case in saisies_immo:
                if case not in offertes:
                    raise ComplementRefuse(_refus(MOTIF_PART_NON_OFFERTE.format(formulaire='2057', case=case), ad.ISSUE_FICHE,
                                                  id_societe=id_societe))

def enregistrer_complements_liasse_is(conn, id_societe, id_exercice, complements, repertoire=None):
    """Documentation retirée de la version publique."""
    from db import journal_clotures
    if not _formes_ok(complements):
        raise ComplementRefuse(_refus(MOTIF_FORME, ad.ISSUE_FICHE, id_societe=id_societe))
    propres = {}
    fin_exercice = conn.execute("SELECT date_fin FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,)).fetchone()
    millesime = int(str(fin_exercice[0])[:4]) if fin_exercice and fin_exercice[0] else None
    for formulaire in sorted(complements):
        if formulaire not in lis.FORMULAIRES:
            raise ComplementRefuse(_refus(MOTIF_CASE_INCONNUE.format(formulaire=formulaire, case='*'), ad.ISSUE_FICHE, id_societe=id_societe))
        connus = _codes_connus(formulaire, repertoire, millesime)
        propres[formulaire] = {}
        for case in sorted(complements[formulaire]):
            valeur = complements[formulaire][case]
            if case not in connus:
                raise ComplementRefuse(_refus(MOTIF_CASE_INCONNUE.format(formulaire=formulaire, case=case), ad.ISSUE_FICHE,
                                              id_societe=id_societe))
            if case in d65.INJECTEES.get(formulaire, ()) and case not in d65.codes_saisis_sans_cloture(formulaire):
                raise ComplementRefuse(_refus(MOTIF_CASE_CALCULEE.format(formulaire=formulaire, case=case), ad.ISSUE_FICHE,
                                              id_societe=id_societe))
            if valeur is not None and (isinstance(valeur, bool) or not isinstance(valeur, int)):
                raise ComplementRefuse(_refus(MOTIF_MONTANT.format(formulaire=formulaire, case=case), ad.ISSUE_FICHE, id_societe=id_societe))
            propres[formulaire][case] = valeur
    soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if soc is None:
        raise ComplementRefuse(_refus(MOTIF_SOCIETE_INCONNUE, ad.ISSUE_PLANCHER))
    if not is_taux_reduit.societe_a_l_is(dict(soc)):
        raise ComplementRefuse(_refus(MOTIF_PAS_IS, ad.ISSUE_FICHE, id_societe=id_societe))
    exercice = conn.execute("SELECT id_societe, COALESCE(archive, 0) FROM exercices_comptables WHERE id_exercice = ?", (id_exercice,)).fetchone()
    if exercice is None or str(exercice[0]) != str(id_societe):
        raise ComplementRefuse(_refus(MOTIF_EXERCICE_AUTRE, ad.ISSUE_FICHE, id_societe=id_societe))
    if exercice[1]:
        raise ComplementRefuse(_refus(MOTIF_EXERCICE_ARCHIVE, ad.ISSUE_FICHE, id_societe=id_societe))
    message = journal_clotures.message_exercice_verrouille(conn, id_exercice)
    if message:
        issue = ad.ISSUE_VERROU if journal_clotures.etat_exercice(conn, id_exercice)['etat'] == 'verrouille' else ad.ISSUE_CLOTURE
        raise ComplementRefuse(_refus(message, issue, id_societe=id_societe, id_exercice=id_exercice))
    _refuser_ce_que_l_ecran_n_offre_pas(conn, id_societe, id_exercice, millesime, propres)
    texte = json.dumps(propres, sort_keys=True, ensure_ascii=False, separators=(',', ':')) if propres else ''
    cle = f"{CLE_COMPLEMENTS}{id_exercice}"
    ligne = conn.execute("SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?", (cle, str(id_societe))).fetchone()
    avant = None if ligne is None else ('' if ligne[0] is None else str(ligne[0]))
    if (avant or '') == texte:
        return propres
    conn.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)", (cle, texte, str(id_societe)))
    conn.execute(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, est_automatique, "
        "id_societe) VALUES ('complements_liasse_is_enregistres', 'complements_liasse_is', ?, ?, ?, ?, 0, ?)",
        (str(id_exercice), f"Compléments de la liasse de l'IS de l'exercice {id_exercice} : {avant or 'à servir'} -> {texte or 'à servir'}",
         json.dumps({'complements': avant or ''}, ensure_ascii=False), json.dumps({'complements': texte}, ensure_ascii=False),
         str(id_societe)))
    return propres

def _exercice(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    cloture = bornes_exercice(conn, id_societe, annee)['fin']
    dans_l_annee = conn.execute(
        "SELECT id_exercice, id_societe, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? "
        "AND COALESCE(archive, 0) = 0 AND date_fin >= ? AND date_fin <= ? ORDER BY date_fin DESC, id_exercice", (id_societe, f"{annee:04d}-01-01", f"{annee:04d}-12-31")).fetchall()
    for ligne in dans_l_annee:
        if ligne['date_fin'] == cloture:
            return dict(ligne)
    if dans_l_annee:
        ligne = dans_l_annee[0]
        return _refus(MOTIF_EXERCICE_NON_CALE.format(debut=_fr(ligne['date_debut']), fin=_fr(ligne['date_fin']), annee=annee,
                                                     cloture=_fr(cloture)), ad.ISSUE_FICHE, id_societe=id_societe)
    return _refus(MOTIF_SANS_EXERCICE.format(annee=annee), ad.ISSUE_FICHE, id_societe=id_societe)

def _refus_regime(soc):
    """Documentation retirée de la version publique."""
    regime = regime_effectif(soc).strip()
    if not regime:
        return _refus(MOTIF_REGIME_VIDE, ad.ISSUE_FICHE, id_societe=soc['id_societe'])
    if is_taux_reduit.societe_a_l_is(soc):
        return None
    return _refus(MOTIF_PAS_IS, ad.ISSUE_SYNTHESE, societe=soc['id_societe'])

def _lignes(conn, id_societe, exercice, nature='cloture'):
    """Documentation retirée de la version publique."""
    if exercice is None:
        return None, None
    balance = bi.balance_courante(conn, id_societe, exercice['id_exercice'], nature)
    if balance is None:
        return None, None
    return bi.lignes_de(conn, balance['id']), balance['id']

ORIGINE_CLOTURE_N_1 = 'cloture_n_1'
ORIGINE_OUVERTURE_N = 'ouverture_n'
TEXTE_E1 = ("Charge à payer de taxe foncière au début de l'exercice : {montant}, lue dans le bilan d'ouverture importé "
            "(la clôture de l'exercice précédent n'est pas importée).")
TEXTE_METHODE_PROPOSEE = ("taxe foncière : méthode de cet exercice pas encore enregistrée, calcul en année entière (la loi) ; "
                          "à indiquer sur l'écran Taxe foncière")
TEXTE_PREMIER_EXERCICE = ("taxe foncière : aucun exercice enregistré ne finit la veille de celui-ci ; l'écart entre la taxe entière et "
                          "la charge à payer d'ouverture est compté dans la charge, changement de méthode compris. Pour le porter "
                          "autrement, indiquez « 6 mois + 6 mois » pour cet exercice sur l'écran Taxe foncière et passez en année "
                          "entière à l'exercice suivant")
TEXTE_REPORT_A_CONFIRMER = ("taxe foncière : le rattrapage du changement de méthode ({montant}) est compté au résultat de l'exercice. Le "
                            "report à nouveau choisi auparavant n'est pas repris, car la méthode de l'exercice précédent a été "
                            "enregistrée de nouveau depuis ; s'il vaut toujours, à choisir de nouveau sur l'écran Taxe foncière")

def _lignes_de_debut(conn, id_societe, exercice, precedent):
    """Documentation retirée de la version publique."""
    lignes, _ = _lignes(conn, id_societe, precedent)
    if lignes is not None:
        return lignes, ORIGINE_CLOTURE_N_1
    lignes, _ = _lignes(conn, id_societe, exercice, 'ouverture')
    if lignes is not None:
        return lignes, ORIGINE_OUVERTURE_N
    return None, None

PAGE_COMPARAISON = 'Balances reçues'
TEXTE_E2 = ("Charge à payer de taxe foncière au début de l'exercice : le bilan d'ouverture donne {a} € et la clôture de l'exercice "
            "précédent {b} €. Le calcul garde la clôture précédente ; les deux lignes de taxe foncière de la 2058-A (9K et 9L) sont à "
            "vérifier. Corrigez la pièce erronée, puis réimportez-la depuis la page « {page} ».")

def _tuples(lignes):
    return None if lignes is None else tuple((l.compte, l.compte_aux, l.debit, l.credit) for l in lignes)

def _sans_symbole(centimes):
    """Documentation retirée de la version publique."""
    return lis._eur(centimes)[:-2]

def _contradiction_ouverture(conn, soc, exercice, lignes_debut, origine):
    """Documentation retirée de la version publique."""
    if origine != ORIGINE_CLOTURE_N_1:
        return ''
    compte = atf.compte_charge_a_payer(soc['id_societe'], soc['forme_juridique'] or '')
    if compte is None:
        return ''
    ouverture, _ = _lignes(conn, soc['id_societe'], exercice, 'ouverture')
    if ouverture is None:
        return ''
    a, b = _solde_credit(ouverture, compte), _solde_credit(lignes_debut, compte)
    if a == b:
        return ''
    return TEXTE_E2.format(a=_sans_symbole(a), b=_sans_symbole(b), page=PAGE_COMPARAISON)

def _solde_credit(lignes, numero):
    """Documentation retirée de la version publique."""
    return -sum(l.solde for l in lignes if l.compte.startswith(numero))

def _charge_tf_balance(lignes, plan):
    """Documentation retirée de la version publique."""
    numeros = tuple(c.numero for c in (plan or ()) if c.pcg == PCG_TAXES_FONCIERES)
    return sum(l.solde for l in lignes if numeros and l.compte.startswith(numeros))

def _aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def _exercices_tf(conn, id_societe):
    return [dict(r) for r in conn.execute(
        "SELECT id_exercice, date_debut, date_fin, statut FROM exercices_comptables WHERE id_societe = ? AND COALESCE(archive, 0) = 0 "
        "ORDER BY date_debut DESC", (id_societe,)).fetchall()]

def _biens(conn, id_societe):
    biens = [dict(r) for r in conn.execute(
        "SELECT id_bien, adresse_complete, COALESCE(archive, 0) AS archive, date_archive, date_acquisition FROM biens "
        "WHERE id_societe = ? ORDER BY id_bien", (id_societe,)).fetchall()]
    for bien in biens:
        sortie = tf.date_de_sortie(bien)
        bien['sortie'] = sortie.isoformat() if sortie else ''
    return biens

def _charge_cpt3(conn, soc, exercice, exercices, lignes_n, lignes_debut, traitement):
    """Documentation retirée de la version publique."""
    id_societe = soc['id_societe']
    compte = atf.compte_charge_a_payer(id_societe, soc['forme_juridique'] or '')
    debut, fin = exercice['date_debut'], exercice['date_fin']
    if compte is None:
        return tf.resultat_a_servir(debut, fin, "compte de charges à payer de taxe foncière absent du plan de l'entité", traitement), None, {}
    ouverture = None if lignes_debut is None else _solde_credit(lignes_debut, compte)
    chaine = tf.chaine_des_exercices(exercices, exercice)
    if chaine.cause:
        return tf.resultat_a_servir(debut, fin, chaine.cause, traitement), ouverture, {}
    precedent = chaine.precedent
    methodes = mtf.methodes_des_exercices(conn, id_societe, exercices, _aujourdhui())
    resultat = tf.charge_taxe_fonciere(
        debut, fin, atf.lire_avis(conn, id_societe), None, traitement, cap_precedente_centimes=ouverture,
        cap_passee_centimes=_solde_credit(lignes_n, compte), debut_precedent=precedent['date_debut'] if precedent else None,
        biens=_biens(conn, id_societe), debut_portion=chaine.debut_portion, **mtf.arguments_du_moteur(methodes, exercice, precedent))
    return resultat, ouverture, methodes[exercice['id_exercice']]

def _k4(complements, saisie, annee_n_1):
    """Documentation retirée de la version publique."""
    saisi = complements.get(FORMULAIRE_K4, {}).get(CASE_K4)
    if saisi is not None:
        return K4_COMPLEMENT, saisi
    if saisie:
        reference = int(saisie['exercice_reference'])
        if reference == annee_n_1:
            return K4_DIS1_REFERENCE, int(saisie['montant_centimes'])
        if reference < annee_n_1:
            return K4_DIS1_ANCIENNE, None
    return K4_ABSENT, None

def _stock_rederoule(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    rederoule = deficits_is.calculer_stock_deficits_is(conn, id_societe, annee)
    notes = []
    if rederoule.get('exercices_incomplets'):
        notes.append("stock de déficits re-déroulé : exercice(s) " + ', '.join(str(a) for a in rederoule['exercices_incomplets'])
                     + " commencé(s) avant le démarrage des données du logiciel, résultat partiel ou vide")
    if rederoule.get('exercices_emprunt_entier'):
        notes.append("stock de déficits re-déroulé : exercice(s) " + ', '.join(str(a) for a in rederoule['exercices_emprunt_entier'])
                     + " avec échéances d'emprunt entières déduites (capital compris), déficit à corriger")

    for phrase in rederoule.get('alertes_dotation') or []:
        notes.append("stock de déficits re-déroulé : " + phrase)
    if rederoule.get('exercices_ht_manquant'):
        notes.append("stock de déficits re-déroulé : exercice(s) " + ', '.join(str(a) for a in rederoule['exercices_ht_manquant'])
                     + " avec un montant hors taxe de travaux manquant, déficit à corriger")
    return int(rederoule['ouverture']), notes

def _parametres_is():
    ref = REGIMES_FISCAUX['IS']
    return d65.ParametresIS(taux_reduit_pct=ref['taux_is_reduit'], taux_normal_pct=ref['taux_is_normal'],
                            plafond_reduit_centimes=ref['seuil_taux_reduit'] * 100, plafond_ca_centimes=ref['plafond_ca_taux_reduit'] * 100)

def _identification(soc):
    return {'designation': (soc['nom_societe'] or '').strip() or None, 'adresse': (soc['adresse_siege'] or '').strip() or None,
            'siret': re.sub(r"\s+", '', soc['siret'] or '') or None}

def calculer_depuis_la_balance(conn, id_societe, annee_de_cloture, repertoire=None, variantes_actives=()):
    """Documentation retirée de la version publique."""
    annee = int(annee_de_cloture)
    soc = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if soc is None:
        return _refus(MOTIF_SOCIETE_INCONNUE, ad.ISSUE_PLANCHER)
    soc = dict(soc)
    refus = _refus_regime(soc)
    if refus is not None:
        return refus
    plancher = annee_plancher(conn)
    if annee < plancher:
        return _refus(MOTIF_AVANT_PLANCHER.format(plancher=plancher), ad.ISSUE_PLANCHER)
    exercice = _exercice(conn, id_societe, annee)
    if isinstance(exercice, Refus2065):
        return exercice
    lignes_n, id_balance = _lignes(conn, id_societe, exercice)
    if lignes_n is None:
        return _refus(MOTIF_SANS_BALANCE.format(annee=annee), ad.ISSUE_IMPORT)
    precedent = bi.exercice_precedent(conn, exercice)
    lignes_debut, origine_debut = _lignes_de_debut(conn, id_societe, exercice, precedent)
    lignes_n_1 = lignes_debut if origine_debut == ORIGINE_CLOTURE_N_1 else None
    annee_n_1 = int(precedent['date_fin'][:4]) if precedent else annee - 1
    complements, avertissements = lire_complements_liasse_is(conn, id_societe, exercice['id_exercice'])
    complements = {f: dict(par) for f, par in complements.items()}
    avertissements = list(avertissements)
    actives = set(variantes_actives)
    saisie_dis1 = deficits_is.lire_deficits_is_initial(id_societe, conn)
    if precedent and annee_n_1 >= annee and saisie_dis1:

        avertissements.append(f"deux exercices finissent en {annee} : la saisie DIS-1 (exercice de référence {saisie_dis1['exercice_reference']}) "
                              "ne dit pas lequel des deux elle décrit ; K4 non déduit de cette saisie, à saisir en complément (YK déposé)")
        saisie_dis1 = None
    source_k4, k4 = _k4(complements, saisie_dis1, annee_n_1)
    stock = None
    if k4 is not None and source_k4 != K4_COMPLEMENT:
        complements.setdefault(FORMULAIRE_K4, {})[CASE_K4] = k4
    if VARIANTE_STOCK_RECALCULE in actives or source_k4 == K4_DIS1_ANCIENNE:
        stock, notes_stock = _stock_rederoule(conn, id_societe, annee)
        avertissements.extend(notes_stock)
        actives.add(VARIANTE_STOCK_RECALCULE)
    traitement, _propose = atf.traitement_is_affiche(id_societe, conn)
    exercices = _exercices_tf(conn, id_societe)
    courant = next(e for e in exercices if e['id_exercice'] == exercice['id_exercice'])
    sous_traitement = tf.TRAITEMENT_SUIT_LA_COMPTABILITE if VARIANTE_TF_SUIT in actives else traitement
    resultat_tf, ouverture, choix_tf = _charge_cpt3(conn, soc, courant, exercices, lignes_n, lignes_debut, sous_traitement)
    if origine_debut == ORIGINE_OUVERTURE_N and ouverture is not None:
        avertissements.append(TEXTE_E1.format(montant=lis._eur(ouverture)))
    if choix_tf.get('methode_proposee'):
        avertissements.append(TEXTE_METHODE_PROPOSEE)
    if choix_tf.get('report_a_confirmer') and resultat_tf.rattrapage_centimes:
        avertissements.append(TEXTE_REPORT_A_CONFIRMER.format(montant=lis._eur(resultat_tf.rattrapage_centimes)))
    if (resultat_tf.statut == 'valeur' and resultat_tf.methode == tf.METHODE_ANNEE_ENTIERE and resultat_tf.methode_precedente is None
            and ouverture is not None and resultat_tf.correction_centimes):
        avertissements.append(TEXTE_PREMIER_EXERCICE)
    autre_methode = tf.dette_de_l_autre_methode(atf.lire_avis(conn, id_societe), courant['date_debut'], courant['date_fin'],
                                                resultat_tf.methode, resultat_tf.cap.centimes)
    plan = plan_pour_entite(id_societe, 'IS', soc['forme_juridique'] or '')
    associes = conn.execute("SELECT COUNT(*) FROM associes WHERE id_societe = ?", (id_societe,)).fetchone()[0]
    depots = dd.deposees_pour(conn, id_societe, NATURE_DEPOT, exercice['date_debut'], exercice['date_fin'])
    depot = depots[0] if depots else None
    try:
        entrees_liasse = lis.EntreesLiasseIS(
            balance_n=_tuples(lignes_n), balance_n_1=_tuples(lignes_n_1), complements=complements, variantes_actives=tuple(sorted(actives)),
            comptes_supprimes=COMPTES_SUPPRIMES_ANC_2022_06, associes_multiples=associes > 1,
            balance_ouverture=_tuples(lignes_debut) if origine_debut == ORIGINE_OUVERTURE_N else None)
        entrees_fiscal = d65.EntreesFiscalIS(
            entrees_liasse, retraitement_tf=d65.retraitement_depuis_cpt3(
                resultat_tf, ouverture, _contradiction_ouverture(conn, soc, courant, lignes_debut, origine_debut),
                compte_dette=atf.compte_charge_a_payer(id_societe, soc['forme_juridique'] or '') or '', dette_autre_methode=autre_methode),
            charge_tf_comptable_centimes=_charge_tf_balance(lignes_n, plan), stock_recalcule_centimes=stock)
        entrees = d65.EntreesAssemblage(
            entrees_fiscal, exercice['date_debut'], exercice['date_fin'], _parametres_is(),
            capital_libere=is_taux_reduit.capital_libere(id_societe, conn),
            loyers_soumis_tva=True if periodicite_tva(id_societe, conn) else None, identification=_identification(soc),
            deposee_le=depot['date_depot'] if depot else None, rectificative=bool(depot['rectificative']) if depot else None,
            effet_anc_2022_06=OUVERTURE_ANC_2022_06)
        resultat = d65.calculer_liasse_is(charger_tables_is(repertoire), entrees)
    except lis.ErreurEntreesLiasse as erreur:

        if isinstance(erreur, lis.ErreurEntreesLiasseBailleur):

            return _refus(MOTIF_ENTREES.format(detail=message_pour_utilisateur(erreur)), ad.ISSUE_SYNTHESE, id_societe=id_societe)
        logging.warning("Entrées de la liasse de l'IS refusées : %s", erreur)
        return _refus(MOTIF_ENTREES.format(detail="le détail est dans le journal"), ad.ISSUE_IMPORT)
    if isinstance(resultat, d65.RefusLiasseIS):
        return _refus(resultat.motif, {'libelle': resultat.issue, 'endpoint': 'fiscal.fiscal_synthese'}, code=resultat.code,
                      millesime=resultat.millesime, id_societe=id_societe)
    notes = tuple(avertissements) + (RENVOI_CPT4A,)
    return CalculLiasseIS(id_societe, annee, exercice['id_exercice'], id_balance, entrees, resultat, source_k4, notes)

COMPARAISONS = (('resultat_is_avant_imputation', 'résultat avant imputation des déficits'),
                ('resultat_fiscal_is', 'résultat fiscal après imputation'),
                ('is_total', "impôt sur les sociétés"))
TOLERANCE_ARRONDI_CENTIMES = 50
_A_LIRE = object()
CLE_DOTATION_NON_CALCULEE = 'dotation_non_calculee'

def lignes_du_flux(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    from . import par_regime
    synthese = par_regime.get_synthese_fiscale_v2(int(annee), id_societe)
    for entite in (synthese or {}).get('societes', []):
        if entite.get('id_societe') == id_societe:
            if str(entite.get('regime_fiscal') or '').strip().upper() != 'IS':
                return None
            lignes = dict(entite.get('lignes_formulaire') or {})
            if (entite.get('totaux') or {}).get('amortissements_a_servir'):
                lignes[CLE_DOTATION_NON_CALCULEE] = ' '.join(
                    str(p.get('message') or '') for p in (entite.get('alertes_provisoires') or ())
                    if p.get('code') == 'dotation_non_calculee').strip()
            return lignes
    return None

def _valeurs_liasse(resultat):
    """Documentation retirée de la version publique."""
    def euros(case):
        c = resultat.fiscal.cases.get(('2058-A', case, 'N'))
        return None if c is None or c.etat in ('a_servir', 'incertain') else c.valeur_euros
    xi, xj, xn, xo = euros('XI'), euros('XJ'), euros('XN'), euros('XO')
    info = resultat.is_information
    return {'resultat_is_avant_imputation': None if xi is None or xj is None else xi - xj,
            'resultat_fiscal_is': None if xn is None or xo is None else xn - xo,
            'is_total': info['valeur_euros'] if info['etat'] in ('servi', 'zero') else None}

def comparer_au_flux(conn, calcul, flux=_A_LIRE):
    """Documentation retirée de la version publique."""
    if flux is _A_LIRE:
        flux = lignes_du_flux(conn, calcul.id_societe, calcul.annee)
    liasse = _valeurs_liasse(calcul.resultat)
    dotation_en_echec = flux is not None and CLE_DOTATION_NON_CALCULEE in flux
    sortie = []
    for cle, libelle in COMPARAISONS:
        ligne_flux = None if flux is None or dotation_en_echec else flux.get(cle)
        valeur_liasse = liasse[cle]
        entree = {'ligne': cle, 'libelle': libelle, 'flux_centimes': ligne_flux, 'liasse_euros': valeur_liasse, 'ecart_centimes': None,
                  'statut': 'non_comparable'}
        if dotation_en_echec and flux[CLE_DOTATION_NON_CALCULEE]:
            entree['point'] = flux[CLE_DOTATION_NON_CALCULEE]
        if ligne_flux is not None and valeur_liasse is not None:
            ecart = valeur_liasse * 100 - int(ligne_flux)
            entree['ecart_centimes'] = ecart
            entree['statut'] = 'egal' if ecart == 0 else ('arrondi' if abs(ecart) <= TOLERANCE_ARRONDI_CENTIMES else 'a_expliquer')
        sortie.append(entree)
    return tuple(sortie)
