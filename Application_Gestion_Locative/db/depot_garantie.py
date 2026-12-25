"""Documentation retirée de la version publique."""
import logging
import re
import unicodedata
from datetime import date

from dateutil.relativedelta import relativedelta

from db import loyers as _loyers
from db import core as _core
from db import depot_virements as _virements
from services.refus_metier import RefusMetier

class MajorationDGIncalculable(RefusMetier):
    """Documentation retirée de la version publique."""

def mention_majoration_a_verifier(nb_mois):
    """Documentation retirée de la version publique."""
    return ("Majoration à vérifier : la retenue enregistrée couvre tout le dépôt sans être "
            f"ventilée ({nb_mois} période(s) mensuelle(s) commencée(s)).")

REGIMES_HORS_LOI_89 = ('Commercial 3-6-9', 'Précaire')

BAIL_HORS_LOI, MOBILITE_SANS_DEPOT, LOT_SANS_LOGEMENT = 'bail commercial ou précaire', 'bail mobilité', 'lot loué sans logement'

def mention_hors_loi_89(raison=BAIL_HORS_LOI):
    """Documentation retirée de la version publique."""
    return f"Majoration de l'art. 22 non applicable ({raison})"

def _mots_des_noms(fiche):
    """Documentation retirée de la version publique."""
    noms = f"{fiche.get('identite_complete') or ''} {fiche.get('co_titulaire_nom') or ''}"
    plat = unicodedata.normalize('NFKD', noms).encode('ascii', 'ignore').decode('ascii').lower()
    return set(re.findall(r'[a-z0-9]+', plat)) - {'m', 'mr', 'mme', 'mlle', 'monsieur', 'madame', 'et'}

def loue_avec_un_logement(loc):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    from services.mention_decompte import loi_89_s_applique_au_locataire
    noms = _mots_des_noms(loc)
    if not noms or _core.fetchone("SELECT 1 FROM clauses_indexation_garage WHERE id_locataire = ?", (loc['id_locataire'],)):
        return False
    entree, depart = loc.get('date_entree_bail') or '', date_depart_fiscale(loc['id_locataire']) or '9999'
    for autre in _core.fetchall(
            "SELECT l.id_locataire, l.identite_complete, l.co_titulaire_nom, l.date_entree_bail, b.type_lot, b.regime_location "
            "FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE b.id_societe = ? AND l.id_locataire != ?",
            (loc.get('id_societe'), loc['id_locataire'])):
        autres = _mots_des_noms(autre)
        if (autres and (autres <= noms or noms <= autres) and (autre['date_entree_bail'] or '') <= depart
                and (date_depart_fiscale(autre['id_locataire']) or '9999') >= entree and loi_89_s_applique_au_locataire(autre)):
            return True
    return False

def article_22_s_applique(loc):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import HABITATION, INCONNU, famille_regime
    from db.quittances_presentation import lot_hors_loi_1989
    from services.mention_decompte import bail_signe_du_locataire, loi_89_s_applique, regime_du_logement
    if not loc:
        return False
    bail = bail_signe_du_locataire(loc['id_locataire'])
    return loi_89_s_applique(loc, bail) or (
        famille_regime(regime_du_logement(loc, bail)) in (HABITATION, INCONNU) and lot_hors_loi_1989(loc.get('type_lot'))
        and loue_avec_un_logement(loc))

def raison_hors_article_22(id_locataire):
    """Documentation retirée de la version publique."""
    from db.deduction_loi import COMMERCIAL, MOBILITE, famille_regime
    from db.quittances_presentation import lot_hors_loi_1989
    from services.mention_decompte import bail_signe_du_locataire, regime_du_logement
    loc = _loyers.get_locataire_pour_avis(id_locataire)
    if not loc or article_22_s_applique(loc):
        return ''
    famille = famille_regime(regime_du_logement(loc, bail_signe_du_locataire(id_locataire)))
    if famille == COMMERCIAL:
        return BAIL_HORS_LOI
    if famille == MOBILITE:
        return MOBILITE_SANS_DEPOT
    return LOT_SANS_LOGEMENT if lot_hors_loi_1989(loc.get('type_lot')) else ''

def _regime_hors_loi_89(id_locataire):
    """Documentation retirée de la version publique."""
    return bool(raison_hors_article_22(id_locataire))

def _pour_le_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    ligne = _core.fetchone("SELECT identite_complete FROM locataires WHERE id_locataire = ?", (id_locataire,))
    nom = ((ligne['identite_complete'] if ligne else '') or '').strip()
    return f" pour {nom}" if nom else ''

def _aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def _fr(jour):
    return jour.strftime('%d/%m/%Y')

def _date_iso(valeur):
    """Documentation retirée de la version publique."""
    if isinstance(valeur, date):
        return valeur
    try:
        return date.fromisoformat(str(valeur or '').strip()[:10])
    except (ValueError, TypeError):
        return None

def etat_des_lieux_non_conforme(rest):
    """Documentation retirée de la version publique."""
    rest = rest or {}
    if rest.get('presence_degradations'):
        return True
    try:
        return any(int(rest.get(case) or 0) > 0 for case in ('retenue_degradations', 'retenue_nettoyage'))
    except (TypeError, ValueError):
        return False

def _calc_date_limite_dg(date_remise_cles_str, presence_degradations):
    """Documentation retirée de la version publique."""
    if not date_remise_cles_str:
        return None
    try:
        d = date.fromisoformat(str(date_remise_cles_str)[:10])
        delai = 2 if presence_degradations else 1
        return d + relativedelta(months=delai)
    except (ValueError, TypeError):
        return None

def _qualifier_solde_dg_a_echeance(id_locataire, rest, depot_locataire, date_limite):
    """Documentation retirée de la version publique."""
    try:
        depot = max(int(depot_locataire or 0),
                    int((rest or {}).get('montant_dg') or 0),
                    int((rest or {}).get('depot_initial') or 0))
        retenues_detail = sum(int((rest or {}).get(cle) or 0) for cle in (
            'retenue_loyers', 'retenue_degradations', 'retenue_nettoyage', 'retenue_autres'))
        retenues_globales = int((rest or {}).get('deductions') or 0)
    except (TypeError, ValueError):
        return 'a_verifier'
    if depot <= 0:
        return 'aucun'
    if not rest:
        return 'du'
    if max(retenues_detail, retenues_globales) < depot:
        return 'du'

    retenue_edl = sum(int(rest.get(cle) or 0) for cle in (
        'retenue_degradations', 'retenue_nettoyage', 'retenue_autres'))
    if retenue_edl >= depot or (
            retenues_globales >= depot and bool(rest.get('presence_degradations'))):
        return 'aucun'
    if not date_limite:
        return 'a_verifier'

    retenue_loyers = int(rest.get('retenue_loyers') or 0)
    if retenue_loyers >= depot:
        from db.loyers import calculer_solde_chaine_independant
        dette = calculer_solde_chaine_independant(
            id_locataire, avant_mois=date_limite.strftime('%Y-%m'))
        if dette is not None and dette >= depot:
            return 'aucun'
    return 'a_verifier'

def _net_restant_du(rest, depot_locataire):
    """Documentation retirée de la version publique."""
    stocke = (rest or {}).get('montant_restitue')
    if stocke is not None:
        return max(0, int(stocke))
    depot = int((rest or {}).get('montant_dg') or 0) \
        or int((rest or {}).get('depot_initial') or 0) \
        or int(depot_locataire or 0)
    retenues_detail = sum(int((rest or {}).get(cle) or 0) for cle in (
        'retenue_loyers', 'retenue_degradations', 'retenue_nettoyage', 'retenue_autres'))
    retenues_globales = int((rest or {}).get('deductions') or 0)
    return max(0, depot - max(retenues_detail, retenues_globales))

def _net_restant_du_sur(rest, depot_locataire):
    """Documentation retirée de la version publique."""
    try:
        return _net_restant_du(rest, depot_locataire)
    except (TypeError, ValueError):
        return 0

def depot_deja_rendu(rest, depot):
    """Documentation retirée de la version publique."""
    if not rest or rest.get('statut') != 'Restitué':
        return 0
    return min(_net_restant_du(_virements.restitution_a_ce_jour(rest), depot), max(0, int(depot or 0)))

def calculer_majoration_dg(id_locataire, rest, depot_locataire, aujourdhui=None):
    """Documentation retirée de la version publique."""
    aujourdhui = aujourdhui or _aujourdhui()
    rest = rest or None
    d_cles = _date_iso(rest.get('date_remise_cles')) if rest else None
    d_rest = _date_iso(rest.get('date_restitution')) if rest else None
    statut = (rest or {}).get('statut')

    raison = raison_hors_article_22(id_locataire)
    if raison:
        net = _net_restant_du_sur(rest, depot_locataire)
        return {
            'qualification': 'hors_loi_89',
            'date_limite': None,
            'date_fin': None,
            'assiette': 0,
            'nb_mois': 0,
            'majoration': 0,
            'net_restant_du': net,
            'total_a_restituer': net,
            'repli_restitue_sans_date': False,
            'mention_hors_loi_89': mention_hors_loi_89(raison),
        }

    if statut == 'Restitué' and d_cles and d_rest and d_rest < d_cles:
        raise MajorationDGIncalculable(
            f"La date de restitution ({_fr(d_rest)}) est antérieure à la remise des clés "
            f"({_fr(d_cles)}) : vérifiez les deux dates.")
    if statut == 'Restitué' and d_rest and d_rest > aujourdhui:
        raise MajorationDGIncalculable(
            f"La date de restitution ({_fr(d_rest)}) est postérieure à aujourd'hui "
            f"({_fr(aujourdhui)}) alors que le dépôt est marqué « Restitué » : corrigez la "
            "date, ou repassez le dossier en « En cours » si la restitution est prévue.")

    date_limite = _calc_date_limite_dg(
        (rest or {}).get('date_remise_cles'), etat_des_lieux_non_conforme(rest))
    qualification = _qualifier_solde_dg_a_echeance(
        id_locataire, rest, depot_locataire, date_limite)
    net = _net_restant_du_sur(rest, depot_locataire)

    resultat = {
        'qualification': qualification,
        'date_limite': date_limite,
        'date_fin': None,
        'assiette': 0,
        'nb_mois': 0,
        'majoration': 0,
        'net_restant_du': net,
        'total_a_restituer': net,
        'repli_restitue_sans_date': False,
    }
    if not (rest and (rest.get('date_remise_cles') or '') != ''
            and qualification in ('du', 'a_verifier')):
        return resultat
    if d_cles is None:
        if qualification == 'a_verifier':
            return resultat
        raise MajorationDGIncalculable(
            f"Date de remise des clés invalide{_pour_le_locataire(id_locataire)} : corrigez-la dans la "
            "restitution du dépôt de garantie.")

    date_fin = aujourdhui
    if statut == 'Restitué':
        if d_rest:
            date_fin = d_rest
        elif qualification == 'du':
            resultat['repli_restitue_sans_date'] = True
    resultat['date_fin'] = date_fin

    nb_mois = _loyers.compter_periodes_retard_dg(
        d_cles, date_fin, not etat_des_lieux_non_conforme(rest))
    resultat['nb_mois'] = nb_mois
    if nb_mois <= 0 or qualification == 'a_verifier':

        return resultat

    assiette = _loyers._get_loyer_hc_locataire(id_locataire, d_cles)
    if assiette is None or int(assiette) <= 0:
        raise MajorationDGIncalculable(
            f"Loyer en principal introuvable{_pour_le_locataire(id_locataire)} : renseignez le loyer HC "
            "du bail sur la fiche du locataire.")
    assiette = int(assiette)
    resultat['assiette'] = assiette

    resultat['majoration'] = (assiette * nb_mois + 5) // 10
    resultat['total_a_restituer'] = net + resultat['majoration']
    return resultat

_CASES_RETENUES = ('retenue_loyers', 'retenue_degradations', 'retenue_nettoyage', 'retenue_autres')

def somme_comparee(total_du, regul, arretee, trop):
    """Documentation retirée de la version publique."""
    regul = int(regul or 0)
    if regul and not arretee:
        regul = max(0, regul) if trop else 0
    return max(0, int(total_du) + regul), regul

def excedent_loyers(restitution, total_du, regul, arretee, loyer_manquant):
    """Documentation retirée de la version publique."""
    if not restitution or loyer_manquant:
        return 0
    try:
        retenues = [int(restitution.get(c) or 0) for c in _CASES_RETENUES]
        depot = int(restitution.get('montant_dg') or restitution.get('depot_initial') or 0)
        if depot - int(restitution.get('montant_restitue') or 0) != sum(retenues):
            return 0
        return max(0, retenues[0] - somme_comparee(total_du, regul, arretee, True)[0])
    except (TypeError, ValueError):
        return 0

def dit_la_provision(motif):
    """Documentation retirée de la version publique."""
    return bool(re.search(r'\bprovisions?\b', motif or '', re.IGNORECASE))

def case_des_loyers(ligne):
    """Documentation retirée de la version publique."""
    try:
        return int(ligne.get('retenue_loyers') or 0) if ligne else None
    except (TypeError, ValueError):
        return None

def provision_a_noter(rest, avant, total_du, dire):
    """Documentation retirée de la version publique."""
    motif, dite = rest.get('motif_deductions'), avant.get('provision_dite')
    if not dit_la_provision(motif):
        return None
    case = int(rest.get('retenue_loyers') or 0)
    meme_motif = (motif or '').split() == (avant.get('motif_deductions') or '').split()
    if case == case_des_loyers(avant) and (dite or meme_motif):
        return dite
    if total_du is None:
        return None
    gardee = max(0, case - max(0, int(total_du)))
    return gardee if dire else min(gardee, int(dite or 0))

def noter_la_provision(conn, id_restitution, stc, dire=True):
    """Documentation retirée de la version publique."""
    lignes = conn.execute('''SELECT * FROM restitutions_dg WHERE id_locataire =
        (SELECT id_locataire FROM restitutions_dg WHERE id_restitution = ?) ORDER BY rowid DESC LIMIT 2''',
                          (id_restitution,)).fetchall()
    rest, avant = dict(lignes[0]), dict(lignes[1]) if len(lignes) == 2 else {}
    fiche = _virements._fiche(rest['id_locataire'])
    if avant and _virements._ancien_sejour(avant, fiche):
        avant = {}
    connu = stc and not any((stc.get('mois_manquants') or {}).get(c) for c in ('manquants', 'refus'))
    if avant and fiche.get('statut_locataire') != 'Sorti' and avant['date_remise_cles'] != rest['date_remise_cles']:
        connu = False
    total_du = None
    if connu:
        regul = stc.get('regularisation') or {}
        arretee = regularisation_arretee(rest['id_locataire'], regul.get('annee'))
        total_du = somme_comparee(stc['bilan_flux']['total_du'], regul.get('montant_regul') if arretee else 0, arretee, True)[0]

        total_du += _virements.vire_hors_provision(rest, conn)
        dire = dire and not arretee
        if arretee and avant.get('statut') != 'Restitué':
            avant = {}
    dite = provision_a_noter(rest, avant, total_du, dire)
    conn.execute('UPDATE restitutions_dg SET provision_dite = ? WHERE id_restitution = ?', (dite, id_restitution))
    return dite

def provision_admise(id_locataire, arretee):
    """Documentation retirée de la version publique."""
    if arretee:
        return False
    from db.copro_lectures import lot_de_copropriete_saisi
    from services.mention_decompte import (loi_89_s_applique_au_locataire,
                                           regularisation_possible_du_locataire)
    loc = _loyers.get_locataire_pour_avis(id_locataire)
    if not (loi_89_s_applique_au_locataire(loc) and regularisation_possible_du_locataire(loc)[0]):
        return False
    return loc.get('type_lot') != 'Maison' or lot_de_copropriete_saisi(loc.get('id_bien_affecte'))

def plafond_de_provision(restitution):
    """Documentation retirée de la version publique."""
    return int(restitution.get('montant_dg') or restitution.get('depot_initial') or 0) // 5

def complement_compte(regularisation):
    """Documentation retirée de la version publique."""
    return max(0, int((regularisation or {}).get('montant_regul') or 0))

def provision_permise(restitution, exces, arretee, complement=0):
    """Documentation retirée de la version publique."""
    dite = min(int(restitution.get('provision_dite') or 0), plafond_de_provision(restitution)) - complement
    dite = min(int(exces or 0), dite)
    return dite if dite > 0 and provision_admise(restitution['id_locataire'], arretee) else 0

def provision_a_dire(restitution, exces, arretee):
    """Documentation retirée de la version publique."""
    return (0 < int(exces or 0) <= plafond_de_provision(restitution) and not dit_la_provision(restitution.get('motif_deductions'))
            and provision_admise(restitution['id_locataire'], arretee))

def regularisation_arretee(id_locataire, annee):
    """Documentation retirée de la version publique."""
    dossier = _core.fetchone("SELECT statut FROM regularisations_charges WHERE id_locataire = ? AND annee = ? "
                       "AND (archive = 0 OR archive IS NULL)", (id_locataire, annee))
    return (dossier or {}).get('statut') == 'Régularisé'

def provision_au_solde(restitution, total_du, regularisation, mois_manquants):
    """Documentation retirée de la version publique."""
    if not restitution:
        return 0

    return _provision_gardee(_virements.restitution_a_ce_jour(restitution), total_du, regularisation, mois_manquants)

def provision_a_imprimer(rest, stc):
    """Documentation retirée de la version publique."""
    if not rest or not stc:
        return 0
    try:
        if not _virements.derniere_restitution(rest['id_locataire']):
            return 0
        if rest.get('statut') == 'Restitué' and regularisation_arretee(rest['id_locataire'], stc['regularisation']['annee']):
            return provision_permise(rest, rest.get('retenue_loyers'), False)
        return _provision_gardee(dict(rest), stc['bilan_flux']['total_du'], stc['regularisation'],
                                 stc.get('mois_manquants') or {})
    except Exception as e:
        logging.warning(f"Provision à imprimer illisible : {e}")
        return 0

def _provision_gardee(restitution, total_du, regularisation, mois_manquants):
    """Documentation retirée de la version publique."""
    arretee = regularisation_arretee(restitution['id_locataire'], regularisation['annee'])
    exces = excedent_loyers(restitution, total_du, regularisation['montant_regul'], arretee,
                            bool(mois_manquants.get('manquants') or mois_manquants.get('refus')))
    return provision_permise(restitution, exces, arretee, complement_compte(regularisation))

def regularisation_en_double(total_du, regul, annee, retenues, depot):
    """Documentation retirée de la version publique."""
    loyers, degradations, nettoyage, autres = (int(retenues.get(c) or 0) for c in _CASES_RETENUES)
    montant = int(regul or 0)
    if autres <= 0 or montant <= 0:
        return None
    du = max(0, int(total_du) + montant)
    if loyers >= min(du, max(0, depot - degradations - nettoyage - autres)):
        return None
    return montant, annee

def question_ouverte(restitution, total_du, regul, annee, ecart_compte):
    """Documentation retirée de la version publique."""
    if not restitution:
        return None
    question = regularisation_en_double(total_du, regul, annee, restitution,
                                        int(restitution.get('montant_dg') or restitution.get('depot_initial') or 0))
    if question and restitution.get('regularisation_dite_a_part') == ecart_compte:
        return None
    return question

def phrase_regularisation_en_double(question):
    if not question:
        return None
    from helpers import montant_fr
    return (f"Le logiciel compte déjà la régularisation des charges de {question[1]} ({montant_fr(question[0])}). "
            "Si elle est dans « Autres retenues », mettez-la dans « Loyers et charges dus ».")

PHRASE_LOYER_GARDE = ("Vous gardez un loyer impayé ? Il ne compte dans vos revenus que si vous faites deux gestes. D'abord, notez la "
                      "somme gardée comme payée sur ce loyer, au jour où vous la gardez. Ensuite, écrivez-la dans « Autres "
                      "retenues » et, si elle est encore dans « Loyers et charges dus », retirez-la.")

def aide_loyer_garde(id_locataire):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import est_location_meublee
    from db.is_taux_reduit import societe_a_l_is
    from db.fiscal_preparation import regime_effectif
    from db.ventilation_loyers import ventiler_chaine_locataire
    loc = _loyers.get_locataire_pour_avis(id_locataire)
    if not loc or loc.get('gestion_deleguee') or est_location_meublee(loc.get('regime_location'), loc.get('type_lot')):
        return None
    societe = _core.fetchone("SELECT * FROM societes WHERE id_societe = ?", (loc.get('id_societe'),))
    if not societe or societe_a_l_is(societe) or regime_effectif(societe).upper().startswith('LM'):
        return None
    ventilation = ventiler_chaine_locataire(id_locataire)
    if not ventilation or not ventilation.mois:
        return None
    return {'texte': PHRASE_LOYER_GARDE, 'ouverte': any(mois.reste > 0 for mois in ventilation.mois)}

def question_du_solde(restitution, total_du, regularisation):
    """Documentation retirée de la version publique."""
    return phrase_regularisation_en_double(question_ouverte(
        restitution, total_du, regularisation['montant_regul'], regularisation['annee'], regularisation['ecart_compte']))

_LIBELLES_RETENUES = (
    ('retenue_loyers', 'loyers et charges dus'),
    ('retenue_degradations', 'dégradations'),
    ('retenue_nettoyage', 'remise en état / nettoyage'),
    ('retenue_autres', 'autres'),
)

def lire_depot(conn, loc):
    """Documentation retirée de la version publique."""
    loc = dict(loc)
    ligne = conn.execute("""SELECT * FROM restitutions_dg
        WHERE id_locataire=? ORDER BY rowid DESC LIMIT 1""", (loc['id_locataire'],)).fetchone()
    ligne = dict(ligne) if ligne else None
    if (loc.get('statut_locataire') != 'Sorti' and ligne
            and '' < (ligne.get('date_remise_cles') or '') < (loc.get('date_entree_bail') or '')):
        ligne = None
    lu = ligne or {}
    depot = (int(lu.get('montant_dg') or lu.get('depot_initial') or 0) if ligne
             else int(loc.get('depot_garantie') or 0))
    retenues = {cle: int(lu.get(cle) or 0) for cle, _ in _LIBELLES_RETENUES}
    deductions = int(lu.get('deductions') or 0)
    total = sum(retenues.values())
    a_rendre, diagnostic = max(0, depot - total), None
    if deductions and deductions != total:

        from helpers import montant_fr
        diagnostic = ('Bilan à vérifier : la déduction de ' + montant_fr(deductions)
                      + " n'est pas détaillée. Détaillez-la sur "
                      + ('la page du dépôt de garantie.' if loc.get('statut_locataire') == 'Sorti'
                         else "l'écran de sortie du locataire."))
        total, a_rendre = deductions, int(lu.get('montant_restitue') or 0)
    return {**retenues, 'depot': depot, 'total': total, 'a_rendre': a_rendre, 'rendu': lu.get('statut') == 'Restitué',
            'enregistre': ligne is not None, 'diagnostic': diagnostic, 'deductions': deductions,
            'motif_deductions': (lu.get('motif_deductions') or '').strip(), 'ligne': ligne,
            'deja_rendu': depot_deja_rendu(ligne, depot)}

def deduire_depot(depot, du):
    """Documentation retirée de la version publique."""
    if depot['diagnostic']:
        return None
    pris = depot['retenue_degradations'] + depot['retenue_nettoyage'] + depot['retenue_autres']
    return max(0, min(du, depot['depot'] - pris - depot['deja_rendu']))

def _non_certifiable(raison, apercu_consultable=True):
    """Documentation retirée de la version publique."""
    return {'certifiable': False, 'raison': raison, 'apercu_consultable': apercu_consultable,
            'projet': 'Projet : restitution non certifiable (' + raison + ')'}

def _date_apres_aujourdhui(texte, aujourdhui=None):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(str(texte).strip()[:10]) > (aujourdhui or date.today())
    except ValueError:
        return False

LIBELLE_PROVISION = 'Provision sur charges, en attendant les comptes de la copropriété'
_ESPACES = str.maketrans({'\xa0': ' ', '\u202f': ' '})
_SEPARATEURS = ('—', '–', ';', '.', '-')
_DETAIL_DE_LA_SOMME = re.compile(r'(?:dont|y compris|soit)\b', re.IGNORECASE)
LIBELLES_DECOMPTE = {
    'total': 'Déductions', 'ecart': 'Autres déductions',
    'retenue_loyers': 'Retenue — loyers et charges dus',
    'retenue_degradations': 'Retenue — dégradations (EDL de sortie)',
    'retenue_nettoyage': 'Retenue — remise en état / nettoyage',
    'retenue_autres': 'Retenue — autres',
}
LIBELLES_LETTRE = {
    'total': 'Retenues sur dépôt', 'ecart': 'Autres déductions',
    'retenue_loyers': 'Loyers et charges dus',
    'retenue_degradations': 'Réparations locatives (dégradations)',
    'retenue_nettoyage': 'Remise en état / nettoyage',
    'retenue_autres': 'Autres retenues',
}

LIBELLES_BILAN = {
    'total': 'Déductions', 'ecart': 'Autres déductions', 'motif_seul': 'Motif des retenues',
    'retenue_loyers': 'Loyers et charges dus', 'retenue_degradations': 'Dégradations',
    'retenue_nettoyage': 'Nettoyage', 'retenue_autres': 'Autres retenues',
}
LIBELLES_BILAN_PDF = {
    'total': 'Déductions', 'ecart': 'Autres déductions', 'motif_seul': 'Motif des retenues',
    'retenue_loyers': 'Retenue loyers et charges dus', 'retenue_degradations': 'Retenue dégradations',
    'retenue_nettoyage': 'Retenue nettoyage', 'retenue_autres': 'Retenue autres',
}

def suite_du_motif(texte):
    """Documentation retirée de la version publique."""
    suite = texte.lstrip()
    if '\n' in texte[:len(texte) - len(suite)] and not _DETAIL_DE_LA_SOMME.match(suite):
        return True
    return suite.startswith(_SEPARATEURS) and not _DETAIL_DE_LA_SOMME.match(suite[1:].lstrip())

def motif_a_imprimer(rest, provision):
    """Documentation retirée de la version publique."""
    motif = ((rest or {}).get('motif_deductions') or '').strip()
    if not provision and (rest or {}).get('provision_dite') == 0 and motif.rstrip(' .').endswith(LIBELLE_PROVISION):
        return motif.rstrip(' .')[:-len(LIBELLE_PROVISION)].rstrip(' \r\n—–-;,.')
    if not provision or not motif:
        return motif
    from helpers import montant_fr
    loyers = int(rest.get('retenue_loyers') or 0)
    lu = re.match(
        rf"(Loyers et charges dus|Loyers impayés) : {re.escape(montant_fr(loyers).translate(_ESPACES))}"
        r"( \(dont régularisation des charges de \d{4} : -?[\d ]+,\d\d €\))?", motif.translate(_ESPACES))
    if not lu or not suite_du_motif(motif[lu.end():]):
        return motif
    parties = [f"{lu[1]} : {montant_fr(loyers - provision)}" if loyers > provision else '', motif[lu.end():].lstrip(' \r\n—–-,;.')]
    return ' — '.join(p for p in parties if p)

def lignes_de_retenue_si_lisibles(rest, libelles, provision=0):
    """Documentation retirée de la version publique."""
    try:
        return lignes_de_retenue(rest, libelles, provision)
    except (TypeError, ValueError):
        return None

def lignes_de_retenue(rest, libelles, provision=0):
    """Documentation retirée de la version publique."""
    if not rest:
        return []
    detail = [(cle, int(rest.get(cle) or 0)) for cle, _ in _LIBELLES_RETENUES]
    lignes = []
    for cle, montant in detail:
        gardee = provision if cle == 'retenue_loyers' else 0
        if montant - gardee > 0:
            lignes.append((libelles[cle], montant - gardee, ''))
        if gardee:
            lignes.append((LIBELLE_PROVISION, gardee, ''))
    total = int(rest.get('deductions') or 0)
    motif = motif_a_imprimer(rest, provision)
    ecart = total - sum(montant for _, montant, _ in lignes)
    sans_montant = libelles.get('motif_seul', libelles['total'])
    if not lignes and total > 0:
        lignes.append((libelles['total'], total, motif))
    elif lignes and ecart > 0:
        lignes.append((libelles['ecart'], ecart, motif))
    elif motif:
        lignes.append((sans_montant, None, motif))
    return lignes

def preparer_attestation_restitution(rest, depot_fiche=0, aujourdhui=None, provision=0):
    """Documentation retirée de la version publique."""
    if not rest:
        return {'certifiable': False, 'raison': "aucune restitution n'est enregistrée",
                'projet': 'Projet : restitution non encore effectuée'}
    statut = rest.get('statut')
    if statut == 'Litige':
        return {'certifiable': False, 'raison': 'la restitution est en litige',
                'projet': 'Projet : restitution en litige'}
    if statut != 'Restitué':
        return {'certifiable': False, 'raison': "la restitution n'est pas encore effectuée",
                'projet': 'Projet : restitution non encore effectuée'}
    try:
        depot = int(rest.get('montant_dg') or 0) or int(rest.get('depot_initial') or 0)
        restitue = int(rest.get('montant_restitue') or 0)
        deductions = int(rest.get('deductions') or 0)
        retenues = [(int(rest.get(cle) or 0), libelle) for cle, libelle in _LIBELLES_RETENUES]
    except (TypeError, ValueError):
        return _non_certifiable("les montants enregistrés sont illisibles", apercu_consultable=False)
    somme_retenues = sum(m for m, _ in retenues)
    deduction = deductions if deductions > 0 else somme_retenues
    if not (rest.get('date_restitution') or '').strip():
        return _non_certifiable("la date de restitution n'est pas renseignée")
    if _date_apres_aujourdhui(rest['date_restitution'], aujourdhui):
        return _non_certifiable("la date de restitution est postérieure à aujourd'hui")
    if depot <= 0:
        return _non_certifiable("le dépôt de garantie enregistré est nul")
    if deduction >= depot:

        return _non_certifiable("les sommes retenues atteignent ou dépassent le dépôt de garantie : "
                                "aucune somme n'est restituée")
    if max(0, depot - deduction) != restitue:
        return _non_certifiable(
            "le dépôt, la déduction et le montant restitué enregistrés ne concordent pas")
    motif = motif_a_imprimer(rest, provision)
    if not motif and deduction > 0:
        motif = ', '.join(libelle for m, libelle in retenues if m > 0)
    return {'certifiable': True, 'projet': None, 'raison': None,
            'montant_restitue': restitue, 'depot': depot, 'deduction': deduction,
            'motif': motif, 'date_restitution': _date_fr(rest['date_restitution'])}

def _date_fr(texte):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(str(texte).strip()[:10]).strftime('%d/%m/%Y')
    except ValueError:
        return str(texte).strip()
