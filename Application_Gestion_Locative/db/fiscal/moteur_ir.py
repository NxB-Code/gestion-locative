"""Documentation retirée de la version publique."""
import re
from calendar import monthrange
from copy import deepcopy
from datetime import date
from urllib.parse import quote

from db.biens_prets_gratuits import (
    USAGES_LOGEMENT, USAGES_NON_DEPENDANCE, borne_dans_annee, fusionner_intervalles, intervalle_dans_annee,
    intervalles_de_l_annee, lire_prets_gratuits, usage_est_logement,
)
from db.core import get_db_context, fetchall
from db.entites import get_bien
from db.factures_reparties import doublons_k6, parts_a_verifier
from db.gestionnaires import get_gestionnaire_actuel_du_bien, get_gestionnaires_par_bien
from db.formes_juridiques import NATURES_SANS_2072, est_location_meublee, nature_fiscale_entite
from db.nature_travaux import (
    SQL_EST_CONSTRUCTION, est_construction, LIBELLE_NON_DEDUCTIBLE_CONSTRUCTION,
    SQL_EST_AMELIORATION_HORS_HABITATION, LIBELLE_NON_DEDUCTIBLE_HORS_HABITATION, NATURE_AMELIORATION, usage_a_preciser,
)
from db import revision_irl
from db.premiere_location import candidats_diligences, est_logement_candidat, etat_mise_en_location, jjmmaaaa
from ._commun import (
    sort_categorie, libelle_et_filtre_categorie, SORT_CASE, SORT_NON_DEDUCTIBLE, euros_fr,
    est_frais_bancaire_au_forfait, est_libelle_bancaire_emprunt, point_bancaire_emprunt, point_frais_bancaires, lire_227, ligne_information_teom, SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE,
)
from .amortissements import SQL_TRAVAUX_EN_CHARGE
from .copro_n1 import get_reintegration_copro, point_copro_n1_inconnue, reintegration_copro_existe
from .emprunts_fiscal import CATEGORIE_INTERETS, interets_emprunt
from .encaissements import annee_depuis_mois, repartir_pour_annee, ventiler_flux_par_date
from .gestion_deleguee_fiscal import LIBELLE_RETENUES, integrer_gestion_deleguee

LIBELLES_LIGNES = {
    '211': 'Loyers bruts encaissés',
    '215': 'Total des recettes',
    '221': "Frais d'administration et de gestion",
    '222': 'Autres frais de gestion — forfait 20 € par local',
    '223': "Primes d'assurance",
    '224': "Dépenses de réparation, d'entretien et d'amélioration",
    '225': 'Charges récupérables non récupérées',
    '227': 'Taxes foncières',
    '229': 'Provisions pour charges de copropriété',
    '230': 'Régularisation des provisions pour charges de copropriété '
           "déduites au titre de l'année précédente",
    '240': 'Total des frais et charges (221 à 229, moins 230)',
    '250': "Intérêts d'emprunt",
    '261': 'Revenu (ou déficit) foncier net',
}

LIGNES_PAR_BIEN = ('211', '221', '222', '223', '224', '225', '227', '229', '230', '250')

CODE_POINT_AGENCE_SANS_VERSEMENT = 'agence_sans_versement'

CODE_POINT_ANNEE_NON_TERMINEE = 'annee_non_terminee'
TEXTE_ANNEE_NON_TERMINEE = "L'année {annee} n'est pas terminée : la déclaration reste provisoire jusqu'au 31/12/{annee}."

TEXTE_AGENCE_EN_COURS = ("{bien} est confié à une agence et aucun versement n'est saisi pour {annee} : "
                         "ses loyers ne sont pas comptés dans la déclaration.")
TEXTE_AGENCE_TERMINE = ("{bien} a été confié à une agence jusqu'au {fin} et aucun versement n'est saisi pour {annee} : "
                        "ses loyers ne sont pas comptés dans la déclaration.")

TEXTE_MANDAT_RECOUVREMENT_EN_COURS = ("Ce bien a un mandat de recouvrement en cours : sa fiche ne permet de renseigner le mandat de "
                                      "gestion locative qu'après la fin de ce mandat.")
TEXTE_AUTRE_MANDAT_EN_COURS = ("Ce bien a un autre mandat en cours : sa fiche ne permet de renseigner le mandat de gestion locative "
                               "qu'après la fin de ce mandat.")
LIEN_SAISIE_VERSEMENT = '/gestion-deleguee/versement/nouveau'

LIBELLE_LIEN_SAISIE_VERSEMENT = 'Saisir un versement'

LIEN_FICHE_BIEN_MANDAT = '/biens/{id_bien}/modifier#accordion-gestionnaire'
LIBELLE_LIEN_RENSEIGNER_MANDAT = 'Renseigner le mandat de gestion'

_MOTIF_DATE_ISO = re.compile(r'\d{4}-\d{2}-\d{2}')

def _date_iso_stricte(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if not _MOTIF_DATE_ISO.fullmatch(texte):
        return None
    try:
        date.fromisoformat(texte)
    except ValueError:
        return None
    return texte

def _mandat_agence_touche_l_annee(mandat, annee):
    """Documentation retirée de la version publique."""
    if (mandat.get('type_mandat') or 'gestion_locative') != 'gestion_locative':
        return False
    debut_saisi = str(mandat.get('date_debut_mandat') or '').strip()
    fin_saisie = str(mandat.get('date_fin_mandat') or '').strip()
    debut, fin = _date_iso_stricte(debut_saisi), _date_iso_stricte(fin_saisie)
    if (debut_saisi and debut is None) or (fin_saisie and fin is None):
        return True
    if debut and debut > f'{annee}-12-31':
        return False
    if fin and fin < f'{annee}-01-01':
        return False
    return True

def _points_agence_sans_versement(*, ids_biens, biens, cles_retirees, biens_avec_versement_annee, annee):
    """Documentation retirée de la version publique."""
    points = []
    for id_bien in ids_biens:
        if id_bien in cles_retirees or id_bien in biens_avec_versement_annee:
            continue
        fiche = biens[id_bien]
        archive_le = _date_iso_stricte(str(fiche.get('date_archive') or '')[:10])
        if fiche.get('archive') and archive_le and archive_le < f'{annee}-01-01':
            continue
        lignes_mandat = get_gestionnaires_par_bien(id_bien, actifs_seulement=False)
        mandats = [m for m in lignes_mandat if _mandat_agence_touche_l_annee(m, annee)]
        sans_mandat_agence = not any((m.get('type_mandat') or 'gestion_locative') == 'gestion_locative' for m in lignes_mandat)
        drapeau = int((get_bien(id_bien) or {}).get('gestion_deleguee') or 0) == 1
        if not mandats and not drapeau:
            continue
        fins = [_date_iso_stricte(m.get('date_fin_mandat')) for m in mandats]
        termine = bool(mandats) and all(str(m.get('date_fin_mandat') or '').strip() for m in mandats) and any(fins)
        if termine:
            message = TEXTE_AGENCE_TERMINE.format(bien=fiche['adresse'], fin=jjmmaaaa(max(f for f in fins if f)), annee=annee)
            lien, libelle_lien = '', ''
        else:
            message = TEXTE_AGENCE_EN_COURS.format(bien=fiche['adresse'], annee=annee)
            if sans_mandat_agence and get_gestionnaire_actuel_du_bien(id_bien):

                lien, libelle_lien = '', ''
                autre_mandat = get_gestionnaire_actuel_du_bien(id_bien).get('type_mandat')
                message += ' ' + (TEXTE_MANDAT_RECOUVREMENT_EN_COURS if autre_mandat == 'recouvrement' else TEXTE_AUTRE_MANDAT_EN_COURS)
            elif sans_mandat_agence:
                lien = LIEN_FICHE_BIEN_MANDAT.format(id_bien=quote(str(id_bien), safe=''))
                libelle_lien = LIBELLE_LIEN_RENSEIGNER_MANDAT
            else:
                lien, libelle_lien = LIEN_SAISIE_VERSEMENT, LIBELLE_LIEN_SAISIE_VERSEMENT
        points.append({'code': CODE_POINT_AGENCE_SANS_VERSEMENT, 'nombre': 1, 'montant': 0, 'message': message,
                       'lien': lien, 'libelle_lien': libelle_lien, 'id_bien': id_bien})
    return points

CODE_POINT_COPRO_N1_REGUL = 'copro_n1_regularisation_non_saisie'
CODE_POINT_FACTURES_A_CONFIRMER = 'factures_reparties_a_confirmer'
CODE_POINT_FACTURES_BROUILLON = 'factures_reparties_brouillon'
CODE_POINT_FACTURES_DOUBLON = 'factures_reparties_doublon_possible'
LIEN_FACTURES_REPARTIES = '/factures-reparties'

TEXTE_COPRO_N1_REGUL = ("Des provisions de copropriété ont été déduites en {n1} ({montant}) et leur régularisation n'est pas saisie "
                        "pour {annee} : saisissez le montant à réintégrer (0,00 € si rien n'est à réintégrer).")

LIBELLE_LIEN_COPRO_N1_REGUL = 'Saisir la régularisation'

TEXTE_FACTURES_A_CONFIRMER = ("Factures réparties payées par une autre entité : {n} {parts} ({montant}). Déduction à confirmer : "
                              "la société a-t-elle remboursé cette entité, ou lui avait-elle donné mandat de payer ?")

TEXTE_FACTURES_BROUILLON = ("Factures réparties restées à l'état de brouillon : {n} {parts} ({montant}), "
                            "répartition non terminée. Terminez-la ou annulez-la.")

TEXTE_FACTURES_DOUBLON = ("{n} {depenses} du même montant qu'une facture répartie payée par la même société ({montant}) : "
                          "s'il s'agit de la même facture, elle serait déduite deux fois. Vérifiez ; si ce sont deux dépenses "
                          "différentes, déclarez-les distinctes.")

LIBELLE_LIEN_FACTURES_REPARTIES = 'Voir les factures réparties'

CODE_POINT_PARTS_INCOHERENTES = 'parts_associes_incoherentes'
CODE_POINT_TOTAL_PARTS_NON_RENSEIGNE = 'nb_parts_total_non_renseigne'
TEXTE_PARTS_INCOHERENTES = ("Les parts des associés de {societe} ne correspondent pas au nombre total de parts de la société : "
                            "la répartition entre associés n'est pas calculée. Corrigez les parts, puis revenez ici.")
LIBELLE_LIEN_PARTS_INCOHERENTES = 'Corriger les parts des associés'
TEXTE_TOTAL_PARTS_NON_RENSEIGNE = ("Le nombre total de parts de {societe} n'est pas renseigné : la répartition entre associés ne peut "
                                   "pas être vérifiée. Renseignez-le sur la fiche de la société.")
LIBELLE_LIEN_TOTAL_PARTS_NON_RENSEIGNE = 'Renseigner le nombre total de parts'
LIEN_ASSOCIES_SOCIETE = '/societes/{id_societe}/modifier#associes'
LIEN_TOTAL_PARTS_SOCIETE = '/societes/{id_societe}/modifier#nb_parts_total'

def point_parts_incoherentes(id_societe, nom_societe):
    """Documentation retirée de la version publique."""
    return {'code': CODE_POINT_PARTS_INCOHERENTES, 'nombre': 1, 'montant': 0,
            'message': TEXTE_PARTS_INCOHERENTES.format(societe=nom_societe or id_societe),
            'lien': LIEN_ASSOCIES_SOCIETE.format(id_societe=quote(str(id_societe), safe='')),
            'libelle_lien': LIBELLE_LIEN_PARTS_INCOHERENTES}

def point_total_parts_non_renseigne(id_societe, nom_societe):
    """Documentation retirée de la version publique."""
    return {'code': CODE_POINT_TOTAL_PARTS_NON_RENSEIGNE, 'nombre': 1, 'montant': 0,
            'message': TEXTE_TOTAL_PARTS_NON_RENSEIGNE.format(societe=nom_societe or id_societe),
            'lien': LIEN_TOTAL_PARTS_SOCIETE.format(id_societe=quote(str(id_societe), safe='')),
            'libelle_lien': LIBELLE_LIEN_TOTAL_PARTS_NON_RENSEIGNE}

def point_copro_n1_regularisation_non_saisie(provisions_n1, id_societe, annee):
    """Documentation retirée de la version publique."""
    if provisions_n1 <= 0:
        return None
    return {
        'code': CODE_POINT_COPRO_N1_REGUL, 'nombre': 1, 'montant': int(provisions_n1),
        'message': TEXTE_COPRO_N1_REGUL.format(n1=int(annee) - 1, montant=euros_fr(int(provisions_n1)), annee=annee),
        'lien': f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={annee}",
        'libelle_lien': LIBELLE_LIEN_COPRO_N1_REGUL,
    }

def _points_factures_reparties(*, parts, doublons, cles_retirees):
    """Documentation retirée de la version publique."""
    points = []

    def _mot(n, singulier, pluriel):
        return singulier if n == 1 else pluriel
    for code, cle, modele in ((CODE_POINT_FACTURES_A_CONFIRMER, 'a_confirmer', TEXTE_FACTURES_A_CONFIRMER),
                              (CODE_POINT_FACTURES_BROUILLON, 'brouillons', TEXTE_FACTURES_BROUILLON)):
        retenues = [p for p in parts[cle] if p['id_bien'] not in cles_retirees]
        if retenues:
            montant = sum(p['montant'] for p in retenues)
            points.append({'code': code, 'nombre': len(retenues), 'montant': montant,
                           'message': modele.format(n=len(retenues), parts=_mot(len(retenues), 'part', 'parts'),
                                                    montant=euros_fr(montant)),
                           'lien': LIEN_FACTURES_REPARTIES, 'libelle_lien': LIBELLE_LIEN_FACTURES_REPARTIES})
    restants = [d for d in doublons if not d['levee'] and d['id_bien'] not in cles_retirees]
    if restants:
        n, montant = len(restants), sum(d['montant_depense'] for d in restants)
        points.append({'code': CODE_POINT_FACTURES_DOUBLON, 'nombre': n, 'montant': montant,
                       'message': TEXTE_FACTURES_DOUBLON.format(
                           n=n, depenses=_mot(n, 'dépense', 'dépenses'), montant=euros_fr(montant)),
                       'lien': LIEN_FACTURES_REPARTIES, 'libelle_lien': LIBELLE_LIEN_FACTURES_REPARTIES})
    return points

def _bancaires_emprunt_restants(depenses_bien_cat, ids_biens_societe, cles_retirees):
    """Documentation retirée de la version publique."""
    restants = {}
    for r in depenses_bien_cat:
        cle = r['id_bien'] if r['id_bien'] in ids_biens_societe else ''
        if cle in cles_retirees or not est_libelle_bancaire_emprunt(r['categorie']):
            continue
        restants[r['categorie']] = restants.get(r['categorie'], 0) + int(round(r['total'] or 0))
    return restants

def _frais_bancaires_forfait_restants(depenses_bien_cat, ids_biens_societe, cles_retirees, par_bien):
    """Documentation retirée de la version publique."""
    total = 0
    for r in depenses_bien_cat:
        cle = r['id_bien'] if r['id_bien'] in ids_biens_societe else ''
        if cle in cles_retirees:
            continue
        if sort_categorie(r['categorie'])[0] != SORT_NON_DEDUCTIBLE or not est_frais_bancaire_au_forfait(r['categorie']):
            continue
        montant = int(round(r['total'] or 0))
        partiel = par_bien.get(cle, {}).get('pret_gratuit_partiel')
        if partiel:
            montant = _prorata_jours(montant, partiel['jours_annee'] - partiel['jours'], partiel['jours_annee'])
        total += montant
    return total

def travaux_payes_par_bien(conn, annee, id_societe=None):
    """Documentation retirée de la version publique."""
    par_bien = {}
    for r in lire_travaux_payes(conn, annee, id_societe):
        par_bien[r['id_bien']] = par_bien.get(r['id_bien'], 0) + (r['montant_ttc'] or 0)
    return {id_bien: int(total) for id_bien, total in par_bien.items()}

def lire_travaux_payes(conn, annee, id_societe=None):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT t.id_travaux, t.id_bien, t.montant_ttc, t.date_paiement, t.description, t.type_travaux
        FROM travaux t
        LEFT JOIN biens bt ON bt.id_bien = t.id_bien
        LEFT JOIN societes s ON s.id_societe = bt.id_societe
        WHERE t.deductible = 1
          AND t.archive = 0
          AND """ + SQL_TRAVAUX_EN_CHARGE + """
          AND """ + SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE + """
          AND strftime('%Y', t.date_paiement) = ?"""
    parametres = [str(annee)]
    if id_societe is not None:
        sql += " AND bt.id_societe = ?"
        parametres.append(id_societe)
    sql += " ORDER BY t.id_travaux"
    return [dict(r) for r in conn.execute(sql, parametres).fetchall()]

def travaux_sans_date_paiement(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    lignes = conn.execute("""
        SELECT t.id_travaux, t.id_bien, t.description, t.montant_ttc, t.statut
        FROM travaux t
        JOIN biens bt ON bt.id_bien = t.id_bien
        LEFT JOIN societes s ON s.id_societe = bt.id_societe
        WHERE bt.id_societe = ?
          AND t.deductible = 1
          AND t.archive = 0
          AND """ + SQL_TRAVAUX_EN_CHARGE + """
          AND """ + SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE + """
          AND strftime('%Y', t.date_paiement) IS NULL
          AND COALESCE(t.statut, '') <> 'Annulé'
          AND CASE WHEN TRIM(COALESCE(t.date_fin, '')) <> ''
                   THEN strftime('%Y', t.date_fin) ELSE strftime('%Y', t.date_debut) END = ?
        ORDER BY t.date_fin, t.id_travaux
    """, (id_societe, str(annee))).fetchall()
    travaux = [{
        'id_travaux': r['id_travaux'], 'id_bien': r['id_bien'],
        'description': r['description'] or '', 'statut': r['statut'] or '',
        'montant': int(r['montant_ttc'] or 0),
        'lien': f"/travaux/{r['id_travaux']}/modifier",
    } for r in lignes]
    return {'nombre': len(travaux), 'montant': sum(t['montant'] for t in travaux), 'travaux': travaux}

def alerte_travaux_sans_date_paiement(point, id_societe, annee):
    """Documentation retirée de la version publique."""
    n = point['nombre']
    if not n:
        return None
    mot = 'travail' if n == 1 else 'travaux'
    return {
        'code': 'travaux_sans_date_paiement',
        'nombre': n, 'montant': point['montant'],
        'message': (f"{n} {mot} sans date de paiement ({euros_fr(point['montant'])}) : "
                    f"non déduit{'' if n == 1 else 's'} de {annee} tant que la date de paiement "
                    "n'est pas saisie (art. 29 et 31 CGI : déduction l'année du paiement)."),
        'lien': (point['travaux'][0]['lien'] if n == 1
                 else "/travaux?societe=" + quote(str(id_societe), safe='')
                      + f"&annee={annee}&a_faire=date_paiement"),
        'libelle_lien': 'Saisir la date de paiement',
        'id_travaux': point['travaux'][0]['id_travaux'],
    }

def depenses_travaux_a_confirmer(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    n = int(annee)
    depenses = []
    for r in conn.execute("""
        SELECT id_depense, id_bien, date_depense, montant, libelle, categorie,
               CASE WHEN """ + SQL_EST_AMELIORATION_HORS_HABITATION + """ THEN 1 ELSE 0 END AS hors_habitation,
               CAST(strftime('%Y', date_depense) AS INTEGER) AS an
        FROM depenses
        WHERE id_societe = ?
          AND COALESCE(archive, 0) = 0
          AND COALESCE(recuperable, 0) = 0
          AND COALESCE(TRIM(id_travaux), '') = ''
          AND COALESCE(sans_travail, 0) = 0
        ORDER BY date_depense, id_depense
    """, (id_societe,)).fetchall():

        if r['an'] is None or sort_categorie(r['categorie']) != (SORT_CASE, '224') or r['hors_habitation']:
            continue
        depenses.append(r)
    if not depenses:
        return {'nombre': 0, 'montant': 0, 'depenses': []}
    travaux = conn.execute("""
        SELECT t.id_bien,
               CAST(COALESCE(strftime('%Y', NULLIF(TRIM(t.date_paiement), '')),
                             strftime('%Y', NULLIF(TRIM(t.date_fin), '')),
                             strftime('%Y', NULLIF(TRIM(t.date_debut), ''))) AS INTEGER) AS an
        FROM travaux t
        JOIN biens b ON b.id_bien = t.id_bien
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE b.id_societe = ?
          AND t.deductible = 1
          AND t.archive = 0
          AND """ + SQL_TRAVAUX_EN_CHARGE + """
          AND COALESCE(t.statut, '') <> 'Annulé'
          AND """ + SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE + """
    """, (id_societe,)).fetchall()

    def _paire(d, t):
        if (d['id_bien'] or '').strip() and d['id_bien'] != t['id_bien']:
            return False
        if t['an'] is None:
            return d['an'] == n
        return (abs(d['an'] - n) <= 1 and abs(t['an'] - n) <= 1 and (d['an'] == n or t['an'] == n))

    retenues = [{
        'id_depense': d['id_depense'], 'id_bien': d['id_bien'] or '', 'date_depense': d['date_depense'] or '',
        'montant': int(d['montant'] or 0), 'libelle': d['libelle'] or '',
    } for d in depenses if any(_paire(d, t) for t in travaux)]
    return {'nombre': len(retenues), 'montant': sum(d['montant'] for d in retenues), 'depenses': retenues}

def alerte_depenses_travaux_a_confirmer(point, id_societe, annee):
    """Documentation retirée de la version publique."""
    n = point['nombre']
    if not n:
        return None
    if n == 1:
        debut = f"1 dépense de travaux ({euros_fr(point['montant'])}) : paie-t-elle"
    else:
        debut = f"{n} dépenses de travaux ({euros_fr(point['montant'])}) : paient-elles"
    return {
        'code': 'travaux_depense_a_confirmer',
        'nombre': n, 'montant': point['montant'],
        'message': (debut + " un travail déjà saisi ? Une facture se déduit une seule fois (art. 31 CGI)."),
        'lien': "/depenses?id_societe=" + quote(str(id_societe), safe='') + f"&annee={annee}&a_faire=lien_travaux",
        'libelle_lien': 'Confirmer',
        'id_depense': point['depenses'][0]['id_depense'],
    }

def _ranger_construction(non_deductibles, c):
    """Documentation retirée de la version publique."""
    montant = int(round(c['construction'] or 0))
    nombre = int(c['nb_construction'] or 0)
    existante = next((x for x in non_deductibles if x['categorie'] == LIBELLE_NON_DEDUCTIBLE_CONSTRUCTION), None)
    if existante:
        existante['nombre'] += nombre
        existante['montant'] += montant
    else:
        non_deductibles.append({'categorie': LIBELLE_NON_DEDUCTIBLE_CONSTRUCTION, 'filtre': '',
                                'nombre': nombre, 'montant': montant})
    return c['construction'] or 0

def _ranger_hors_habitation(non_deductibles, c):
    """Documentation retirée de la version publique."""
    montant = int(round(c['hors_habitation'] or 0))
    nombre = int(c['nb_hors_habitation'] or 0)
    existante = next((x for x in non_deductibles if x['categorie'] == LIBELLE_NON_DEDUCTIBLE_HORS_HABITATION), None)
    if existante:
        existante['nombre'] += nombre
        existante['montant'] += montant
    else:
        non_deductibles.append({'categorie': LIBELLE_NON_DEDUCTIBLE_HORS_HABITATION, 'filtre': '',
                                'nombre': nombre, 'montant': montant})
    return c['hors_habitation'] or 0

def depenses_amelioration_usage_a_preciser(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    depenses = []
    for r in conn.execute(
            "SELECT id_depense, id_bien, categorie, montant, date_depense, "
            "(SELECT bu.usage_bien FROM biens bu WHERE bu.id_bien = depenses.id_bien) AS usage_bien, "
            "(SELECT bu.type_lot FROM biens bu WHERE bu.id_bien = depenses.id_bien) AS type_lot, "
            "(SELECT bu.id_bien FROM biens bu WHERE bu.id_bien = depenses.id_bien) AS bien_trouve "
            "FROM depenses WHERE id_societe = ? AND strftime('%Y', date_depense) = ? AND recuperable = 0 AND archive = 0 "
            "AND COALESCE(nature_travaux, '') = ? ORDER BY date_depense, id_depense",
            (id_societe, str(annee), NATURE_AMELIORATION)).fetchall():
        if sort_categorie(r['categorie']) == (SORT_CASE, '224') and usage_a_preciser(r['usage_bien'], r['type_lot']):
            depenses.append({'id_depense': r['id_depense'], 'id_bien': r['id_bien'] or '',
                             'montant': int(round(r['montant'] or 0)), 'bien_trouve': bool(r['bien_trouve']),
                             'jour': _jour_iso(r['date_depense'])})
    return depenses

def point_amelioration_usage_a_preciser(depenses, cles_retirees, id_societe, annee):
    """Documentation retirée de la version publique."""
    restantes = [d for d in depenses if d['id_bien'] not in cles_retirees]
    if not restantes:
        return None
    n = len(restantes)
    montant = sum(d['montant'] for d in restantes)
    biens = []
    for d in restantes:
        if d['id_bien'] and d['id_bien'] not in biens:
            biens.append(d['id_bien'])
    premiere = restantes[0]
    if n == 1:
        debut = f"1 amélioration ({euros_fr(montant)}) sur un bien dont l'usage n'est pas renseigné, ou sans bien : déduite."
    else:
        debut = f"{n} améliorations ({euros_fr(montant)}) sur un bien dont l'usage n'est pas renseigné, ou sans bien : déduites."
    message = (debut + " Une amélioration n'est déductible que pour un logement ou sa dépendance immédiate (garage, cave) ; "
               "pour un autre local, seuls la protection contre l'amiante et l'accueil des personnes handicapées le sont : "
               "précisez l'usage du bien.")
    if premiere['id_bien'] and premiere['bien_trouve']:
        lien = f"/biens/{quote(str(premiere['id_bien']), safe='')}/modifier#usage_bien"
        libelle_lien = "Préciser l'usage du bien"
    else:
        lien = f"/depenses/{quote(str(premiere['id_depense']), safe='')}/modifier"
        libelle_lien = 'Rattacher la dépense à un bien'
    return {'code': 'amelioration_usage_a_preciser', 'nombre': n, 'montant': montant, 'biens': biens,
            'message': message, 'lien': lien, 'libelle_lien': libelle_lien, 'id_depense': premiere['id_depense']}

_CONSEIL_VACANCE = ("Un logement vacant est réputé réservé à son propriétaire, et ses charges ne sont alors pas déductibles, "
                    "sauf si vous établissez avoir tout fait pour {le_louer} : gardez-en la preuve (annonces, mandat d'agence, "
                    "loyer au prix du marché).")

def point_diligences_location(etats, charges_datees, biens, id_societe, annee):
    """Documentation retirée de la version publique."""
    gardes_par_bien = {}
    for id_bien, etat in etats.items():
        premiere, destine = etat['premiere'], etat['destine_depuis']
        gardes = []
        for e in charges_datees.get(id_bien, []):
            if e['case'] != '224':
                continue
            if e['jour'] is not None:
                iso = e['jour'].isoformat()
                if premiere is not None and iso >= premiere:
                    continue
                if destine and iso >= destine:
                    continue
            gardes.append(e)
        if gardes:
            gardes_par_bien[id_bien] = gardes
    if not gardes_par_bien:
        return None
    ids = sorted(gardes_par_bien)
    nombre = sum(len(g) for g in gardes_par_bien.values())
    montant = sum(e['montant'] for g in gardes_par_bien.values() for e in g)
    if len(ids) == 1:
        id_bien = ids[0]
        etat = etats[id_bien]
        premiere, destine = etat['premiere'], etat['destine_depuis']
        adresse = (biens.get(id_bien) or {}).get('adresse') or id_bien
        repere = f"({jjmmaaaa(premiere)})" if premiere else "(aucune location saisie)"
        if destine and (premiere is None or destine < premiere):
            repere += f" et avant le {jjmmaaaa(destine)}, date depuis laquelle vous déclarez le bien destiné à la location"
        message = (f"{adresse} : {euros_fr(montant)} de travaux payés avant la première location {repere}, déduits. "
                   + _CONSEIL_VACANCE.format(le_louer='le louer'))
        lien = f"/biens/{quote(str(id_bien), safe='')}/modifier#mise-en-location"
        libelle_lien = 'Indiquer depuis quand le bien est destiné à la location'
    else:
        adresses = [(biens.get(i) or {}).get('adresse') or i for i in ids]
        liste = ' ; '.join(adresses[:3]) + (' ; …' if len(adresses) > 3 else '')
        message = (f"{len(ids)} biens ({liste}) : {euros_fr(montant)} de travaux payés avant leur première location, déduits. "
                   + _CONSEIL_VACANCE.format(le_louer='les louer'))
        lien = '/biens'
        libelle_lien = 'Indiquer depuis quand les biens sont destinés à la location'
    return {'code': 'travaux_avant_premiere_location', 'nombre': nombre, 'montant': montant, 'biens': ids,
            'message': message, 'lien': lien, 'libelle_lien': libelle_lien}

def alerte_part_teom_non_saisie(point, id_societe, annee):
    """Documentation retirée de la version publique."""
    n = point['nombre']
    if not n:
        return None
    mot = 'taxe foncière' if n == 1 else 'taxes foncières'
    depenses = point['depenses']
    categories = {d['categorie'] for d in depenses}
    return {
        'code': 'part_teom_non_saisie',
        'nombre': n, 'montant': point['montant'],
        'message': (f"{n} {mot} sans part TEOM saisie ({euros_fr(point['montant'])}) : la TEOM n'est pas "
                    f"déductible, elle est comprise pour l'instant dans la ligne 227 de {annee} "
                    "(saisissez « dont TEOM » lu sur l'avis, 0,00 € s'il n'y en a pas)."),
        'lien': (f"/depenses/{quote(str(depenses[0]['id_depense']), safe='')}/modifier" if n == 1
                 else "/depenses?id_societe=" + quote(str(id_societe), safe='') + f"&annee={annee}"
                      + ("&categorie=" + quote(next(iter(categories)), safe='') if len(categories) == 1 else '')),
        'libelle_lien': 'Saisir la part TEOM',
        'id_depense': depenses[0]['id_depense'],
        'categorie': next(iter(categories)) if len(categories) == 1 else '',
    }

def _ventiler_loyers_et_provisions(flux_rows, annee):
    """Documentation retirée de la version publique."""
    detail = repartir_pour_annee(flux_rows, annee)
    return detail['loyers_bruts'], detail['provisions'], detail

def _entree_par_bien_vide():
    entree = {code: 0 for code in LIGNES_PAR_BIEN}
    entree['provisions'] = 0
    entree['local'] = False
    return entree

def _arrondir_et_reporter(bruts):
    """Documentation retirée de la version publique."""
    arrondis = {cle: int(round(brut)) for cle, brut in bruts.items()}
    return arrondis, int(round(sum(bruts.values()))) - sum(arrondis.values())

def _decomposer_par_bien(*, ids_biens_societe, flux_annee, annee, gestion, depenses_bien_cat, travaux_par_bien,
                         lecture_227, emprunts_250, lecture_225, reintegration, locaux):
    """Documentation retirée de la version publique."""
    societe = set(ids_biens_societe)
    par_bien = {'': _entree_par_bien_vide()}
    for id_bien in ids_biens_societe:
        par_bien[id_bien] = _entree_par_bien_vide()

    def entree(cle):
        return par_bien.setdefault(cle, _entree_par_bien_vide())

    def cle_de(id_bien):
        """Documentation retirée de la version publique."""
        return id_bien if id_bien in societe else ''

    flux_par_bien = {}
    for fx in flux_annee:
        flux_par_bien.setdefault(fx['id_bien_flux'], []).append(fx)
    for id_bien, lot in flux_par_bien.items():
        repartition = repartir_pour_annee(lot, annee)
        entree(id_bien)['211'] += repartition['loyers_bruts']
        entree(id_bien)['provisions'] += repartition['provisions']
    for id_bien, versements in gestion['par_bien'].items():
        entree(id_bien)['211'] += versements['recettes']

    depenses = {}
    for r in depenses_bien_cat:
        sort, case = sort_categorie(r['categorie'])
        if sort == SORT_CASE and case != '227':
            cible = depenses.setdefault(case, {})
            cle = cle_de(r['id_bien'] or '')
            cible[cle] = cible.get(cle, 0) + (r['total'] or 0) - (
                ((r['construction'] or 0) + (r['hors_habitation'] or 0)) if case == '224' else 0)

    reste = {code: 0 for code in LIGNES_PAR_BIEN}

    def poser(code, bruts):
        arrondis, reste[code] = _arrondir_et_reporter(bruts)
        for cle, montant in arrondis.items():
            entree(cle)[code] += montant

    bruts_221 = dict(depenses.get('221', {}))
    for id_bien, versements in gestion['par_bien'].items():
        bruts_221[id_bien] = bruts_221.get(id_bien, 0) + versements['honoraires']
    poser('221', bruts_221)
    poser('223', depenses.get('223', {}))

    bruts_224 = dict(depenses.get('224', {}))
    for id_bien, montant in travaux_par_bien.items():
        bruts_224[id_bien] = bruts_224.get(id_bien, 0) + montant
    poser('224', bruts_224)
    poser('229', depenses.get('229', {}))

    poser('250', depenses.get('250', {}))
    for remplacee in emprunts_250['remplacees']:
        entree(cle_de(remplacee['cle_bien']))['250'] -= remplacee['montant']
    for cle, tableau in emprunts_250['tableau'].items():
        entree(cle_de(cle))['250'] += tableau['interets'] + tableau['assurance']

    for cle, net in lecture_227['par_bien'].items():
        entree(cle_de(cle))['227'] += net
    for constat in lecture_225['constats']:
        entree(cle_de(constat['id_bien'] or ''))['225'] += max(int(constat['montant'] or 0), 0)

    entree('')['230'] += reintegration
    for id_bien in locaux:
        entree(id_bien)['local'] = True
        entree(id_bien)['222'] = 2000

    for code, montant in reste.items():
        par_bien[''][code] += montant
    return par_bien, reste

CODES_RETRAIT_PRET = ('221', '222', '223', '224', '225', '227', '229', '250')

METHODE_PRET_PARTIEL = 'mixte'
METHODES_PRET_PARTIEL = ('mixte', 'jours', 'a_servir')
CODES_ANNUELS_PRORATA = ('223', '227', '229')
CODES_DATES = ('221', '224')

def _totaux_240_261(lignes):
    """Documentation retirée de la version publique."""
    lignes['240'] = (lignes['221'] + lignes['222'] + lignes['223'] + lignes['224'] + lignes['225']
                     + lignes['227'] + lignes['229'] - lignes['230'])
    lignes['261'] = lignes['215'] - lignes['240'] - lignes['250']

def _point_pret(code, biens, message, id_societe, montant=0, libelle_lien='Voir le bien'):
    """Documentation retirée de la version publique."""
    n = len(biens)
    return {
        'code': code, 'nombre': n, 'montant': montant, 'message': message,
        'lien': (f"/biens/{quote(str(biens[0][0]), safe='')}/modifier" if n == 1
                 else "/biens"),
        'libelle_lien': libelle_lien,
        'biens': [b[0] for b in biens],
    }

def _point_date_illisible(id_bien, adresse, elements, id_societe, annee):
    """Documentation retirée de la version publique."""
    phrases = []
    for x in elements:
        if x['travaux']:
            phrases.append(f"Travail « {x['libelle']} » de date illisible ({x['date']}) : il reste déduit "
                           f"({euros_fr(x['montant'])}) ; s'il a été payé pendant le prêt, il n'est pas déductible : "
                           "corrigez sa date.")
        else:
            phrases.append(f"Dépense « {x['libelle']} » de date illisible ({x['date']}) : elle reste déduite "
                           f"({euros_fr(x['montant'])}) ; si elle a été payée pendant le prêt, elle n'est pas déductible : "
                           "corrigez sa date.")
    point = _point_pret('pret_depense_date_illisible', [(id_bien, adresse)], f"{adresse} : " + ' '.join(phrases),
                        id_societe, montant=sum(x['montant'] for x in elements), libelle_lien='Corriger la date')
    point['nombre'] = len(elements)
    if len(elements) == 1:
        x = elements[0]
        gabarit = '/travaux/{}/modifier' if x['travaux'] else '/depenses/{}/modifier'
        point['lien'] = gabarit.format(quote(str(x['id']), safe=''))
    else:
        point['lien'] = f"/depenses?id_societe={quote(str(id_societe), safe='')}&annee={annee}"
    return point

def _prorata_jours(montant, jours, jours_annee):
    """Documentation retirée de la version publique."""
    quotient = (2 * abs(int(montant)) * jours + jours_annee) // (2 * jours_annee)
    return quotient if montant >= 0 else -quotient

def _retrait_au_prorata(montant, jours, jours_annee):
    """Documentation retirée de la version publique."""
    return max(_prorata_jours(montant, jours, jours_annee), 0)

def _jour_iso(texte):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(str(texte or '')[:10])
    except ValueError:
        return None

def lire_charges_datees(conn, id_societe, annee, ids_biens):
    """Documentation retirée de la version publique."""
    ids = set(ids_biens)
    if not ids:
        return {}
    par_bien = {}
    lignes = conn.execute(
        "SELECT id_depense, id_bien, categorie, libelle, montant, date_depense, nature_travaux, "
        "CASE WHEN " + SQL_EST_AMELIORATION_HORS_HABITATION + " THEN 1 ELSE 0 END AS hors_habitation FROM depenses "
        "WHERE id_societe = ? AND strftime('%Y', date_depense) = ? AND recuperable = 0 AND archive = 0 "
        "ORDER BY date_depense, id_depense", (id_societe, str(annee))).fetchall()
    for r in lignes:
        if r['id_bien'] not in ids:
            continue
        sort, case = sort_categorie(r['categorie'])
        if sort != SORT_CASE or case not in CODES_DATES:
            continue
        if case == '224' and (est_construction(r['nature_travaux']) or r['hors_habitation']):
            continue
        jour = _jour_iso(r['date_depense'])
        par_bien.setdefault(r['id_bien'], []).append({
            'date': jour.isoformat() if jour else str(r['date_depense'] or ''),
            'libelle': (r['libelle'] or '').strip() or (r['categorie'] or ''),
            'montant': int(round(r['montant'] or 0)), 'case': case, 'id': r['id_depense'], 'travaux': False,
            'jour': jour})
    for t in lire_travaux_payes(conn, annee, id_societe):
        if t['id_bien'] not in ids:
            continue
        jour = _jour_iso(t['date_paiement'])
        par_bien.setdefault(t['id_bien'], []).append({
            'date': jour.isoformat() if jour else str(t['date_paiement'] or ''),
            'libelle': (t['description'] or '').strip() or (t['type_travaux'] or ''),
            'montant': int(round(t['montant_ttc'] or 0)), 'case': '224', 'id': t['id_travaux'], 'travaux': True,
            'jour': jour})
    for liste in par_bien.values():
        liste.sort(key=lambda x: (x['date'], str(x['id'])))
    return par_bien

def _couvre(intervalles, debut, fin):
    """Documentation retirée de la version publique."""
    return any(a <= debut and fin <= b for a, b in intervalles)

def _meme_occupant(periode, autre):
    """Documentation retirée de la version publique."""
    if periode['id_associe'] and autre['id_associe']:
        return periode['id_associe'] == autre['id_associe']
    if _occupant_vide(periode) or _occupant_vide(autre):
        return False
    return periode['occupant'] == autre['occupant']

def _occupant_vide(periode):
    """Documentation retirée de la version publique."""
    return not periode['id_associe'] and not (periode['occupant'] or '').strip()

def _statut_dependance(id_bien, pret, prets, biens, annee, contradictoires):
    """Documentation retirée de la version publique."""
    if (biens[id_bien]['usage_bien'] or '').strip() in USAGES_NON_DEPENDANCE:
        return None
    periodes = [p for p in pret['periodes'] if intervalle_dans_annee(p, annee) is not None]
    if not periodes:
        return None
    for p in periodes:
        cible = biens.get(p['id_bien_logement'] or '')
        if cible is None or cible['id_bien'] == id_bien or not usage_est_logement(cible['usage_bien']):
            return None
    verdict = ('suit', None)
    for p in periodes:
        debut, fin = intervalle_dans_annee(p, annee)
        id_logement = p['id_bien_logement']
        if id_logement in contradictoires:
            return ('contradictoire', id_logement)
        periodes_logement = (prets.get(id_logement) or {}).get('periodes') or []
        lisibles = [(q, intervalle_dans_annee(q, annee)) for q in periodes_logement]
        if not _couvre(fusionner_intervalles(i for _, i in lisibles if i is not None), debut, fin):
            return ('couverture', id_logement)
        memes = fusionner_intervalles(i for q, i in lisibles if i is not None and _meme_occupant(p, q))
        if not _couvre(memes, debut, fin) and verdict[0] == 'suit':
            vide = _occupant_vide(p) or any(i is not None and i[0] <= fin and debut <= i[1] and _occupant_vide(q)
                                            for q, i in lisibles)
            verdict = ('occupant_vide' if vide else 'occupant', id_logement)
    return verdict

def _retrait_partiel(*, cle, pret, intervalles, par_bien, emprunts_250, travaux_par_bien, honoraires, charges_datees):
    """Documentation retirée de la version publique."""
    jours, jours_annee = pret['jours'], pret['jours_annee']
    case = par_bien[cle]
    retenu = dict.fromkeys(CODES_RETRAIT_PRET, 0)
    for code in CODES_ANNUELS_PRORATA:
        retenu[code] = _retrait_au_prorata(case[code], jours, jours_annee)
    retenu['250'] = _retrait_au_prorata(case['250'], jours, jours_annee)
    datees, plafonnees, travaux_retires, illisibles = [], [], 0, []
    if METHODE_PRET_PARTIEL == 'jours':
        retenu['221'] = _retrait_au_prorata(case['221'] - honoraires, jours, jours_annee)
        retenu['224'] = _retrait_au_prorata(case['224'], jours, jours_annee)
        travaux_retires = _retrait_au_prorata(int(travaux_par_bien.get(cle, 0)), jours, jours_annee)
    else:
        illisibles = [x for x in charges_datees.get(cle, []) if x['jour'] is None]
        datees = [x for x in charges_datees.get(cle, [])
                  if x['jour'] is not None and any(a <= x['jour'] <= b for a, b in intervalles)]
        for code in CODES_DATES:
            somme = sum(x['montant'] for x in datees if x['case'] == code)
            if somme >= 0:
                retenu[code] = min(somme, max(case[code], 0))
                if retenu[code] < somme:
                    plafonnees.append(code)
            else:
                retenu[code] = 0
                plafonnees.append(code)
        somme_travaux = sum(x['montant'] for x in datees if x['travaux'])
        travaux_retires = min(max(somme_travaux, 0), max(retenu['224'], 0))
    tableau = emprunts_250['tableau'].get(cle) or {'interets': 0, 'assurance': 0}
    part_tableau = _prorata_jours(tableau['interets'] + tableau['assurance'], jours, jours_annee)
    part_interets = _prorata_jours(tableau['interets'], jours, jours_annee)
    detail = {
        'tableau_interets': part_interets, 'tableau_assurance': part_tableau - part_interets,
        'depenses_250': retenu['250'] - part_tableau, 'travaux_retires': travaux_retires,
        'depenses_datees': [{k: x[k] for k in ('date', 'libelle', 'montant', 'case', 'id')} for x in datees],
        'plafonnees': plafonnees, 'illisibles': illisibles,
    }
    return retenu, detail

def _points_loyer_pendant_pret_partiel(*, prets, biens, ids_biens, flux, id_societe, annee):
    """Documentation retirée de la version publique."""
    points = []
    for id_bien in ids_biens:
        pret = prets.get(id_bien)
        if pret is None or pret['annee_entiere']:
            continue
        pretes = intervalles_de_l_annee(pret['periodes'], annee)
        montant = 0
        for fx in flux:
            mois = str(fx.get('mois_facturation') or '')
            numero = int(mois[5:7]) if mois[5:7].isdigit() else 0
            if fx['id_bien_flux'] != id_bien or annee_depuis_mois(mois) != annee or not 1 <= numero <= 12:
                continue
            premier = date(annee, numero, 1)
            dernier = date(annee, numero, monthrange(annee, numero)[1])
            encaisse = int(fx.get('total_encaisse_reel') or 0)
            if encaisse > 0 and any(debut <= premier and dernier <= fin for debut, fin in pretes):
                parts = ventiler_flux_par_date(fx, {premier.isoformat(): encaisse})
                montant += sum(loyer for loyer, _charges in parts.values())
        if montant > 0:
            points.append(_point_pret(
                'loyer_pendant_pret_partiel', [(id_bien, biens[id_bien]['adresse'])],
                (f"Loyer reçu pour {biens[id_bien]['adresse']} pendant son prêt gratuit ({euros_fr(montant)} en {annee}) : "
                 "le partage des charges est à vérifier. Corrigez la fin du prêt ou le loyer."),
                id_societe, montant=montant, libelle_lien='Corriger le prêt'))
    return points

def _retirer_biens_prets(*, lignes, par_bien, prets, biens, ids_biens_societe, biens_avec_versement, id_societe,
                         annee, travaux_par_bien, emprunts_250, reste_arrondi, interets_detail,
                         charges_datees=None, honoraires_par_bien=None):
    """Documentation retirée de la version publique."""
    if METHODE_PRET_PARTIEL not in METHODES_PRET_PARTIEL:
        raise ValueError(f"METHODE_PRET_PARTIEL « {METHODE_PRET_PARTIEL} » inconnue : {METHODES_PRET_PARTIEL}")
    charges_datees = charges_datees or {}
    honoraires_par_bien = honoraires_par_bien or {}

    archives_vides = {b for b in ids_biens_societe
                      if biens[b]['archive'] and not any(par_bien[b][code] for code in LIGNES_PAR_BIEN)}
    prets = {b: pret for b, pret in prets.items() if b not in archives_vides}
    retires, contradictoires, partiels_a_servir, partiels, locaux, dependances = [], [], [], [], [], []
    ordre = []

    ids_contradictoires = frozenset(
        b for b in ids_biens_societe
        if (prets.get(b) or {}).get('annee_entiere') and (par_bien[b]['211'] != 0 or b in biens_avec_versement))
    for id_bien in ids_biens_societe:
        pret = prets.get(id_bien)
        if pret is None:
            continue
        bien = biens[id_bien]
        if not usage_est_logement(bien['usage_bien']):
            statut = _statut_dependance(id_bien, pret, prets, biens, annee, ids_contradictoires)
            if statut is None:
                locaux.append(bien)
                continue
            if statut[0] != 'suit':
                dependances.append((bien, statut))
                continue
        if not pret['annee_entiere']:
            if METHODE_PRET_PARTIEL == 'a_servir':
                partiels_a_servir.append(bien)
            else:
                partiels.append(id_bien)
                ordre.append((id_bien, 'partiel'))
        elif id_bien in ids_contradictoires:
            contradictoires.append(bien)
        else:
            retires.append(id_bien)
            ordre.append((id_bien, 'entier'))

    points = []

    a_compter = [b for b in ids_biens_societe if b not in archives_vides]
    tous = bool(a_compter) and all(b in retires for b in a_compter)
    if tous:
        ordre.append(('', 'entier'))
    elif retires or partiels:

        part = {code: par_bien[''][code] - reste_arrondi.get(code, 0) for code in CODES_RETRAIT_PRET}
        if any(part.values()):
            montant = sum(part.values())
            points.append({
                'code': 'charges_societe_a_affecter', 'nombre': 1, 'montant': montant,
                'message': (f"Charges sans bien ({euros_fr(montant)}) dans une société qui prête un bien gratuitement : "
                            "elles restent déduites en entier, sans retirer la part du bien prêté, qui n'est pas "
                            "déductible. Affectez à son bien chaque dépense qui ne concerne qu'un bien, et au bien "
                            "prêté celles qui ne concernent que lui : elles ne seront plus déduites pour la période "
                            "du prêt. Pour une charge commune à plusieurs biens, répartissez-la entre les biens "
                            "(Dépenses, bouton « Répartir une facture ») : la part du bien prêté ne sera plus "
                            "déduite pour la période du prêt. Pour la période du prêt, la taxe foncière, l'assurance, "
                            "la copropriété et les intérêts sont retirés au prorata des jours prêtés, quelle que soit "
                            "leur date de paiement ; les travaux et les frais de gestion (hors honoraires du "
                            "gestionnaire) payés pendant le prêt sont retirés en entier, ceux payés en dehors restent "
                            "déduits."),
                'lien': f"/depenses?id_societe={quote(str(id_societe), safe='')}&annee={annee}",
                'libelle_lien': 'Affecter les dépenses',
            })

    temoin = []
    locaux_retires = 0
    illisibles_par_bien = {}
    for cle, genre in ordre:
        pret = prets.get(cle) or {}
        if genre == 'partiel':
            intervalles = intervalles_de_l_annee(pret['periodes'], annee)
            retenu, detail = _retrait_partiel(
                cle=cle, pret=pret, intervalles=intervalles, par_bien=par_bien, emprunts_250=emprunts_250,
                travaux_par_bien=travaux_par_bien, honoraires=int(honoraires_par_bien.get(cle, 0)),
                charges_datees=charges_datees)
            if detail['illisibles']:
                illisibles_par_bien[cle] = detail['illisibles']
            for code in CODES_RETRAIT_PRET:
                lignes[code] -= retenu[code]
                par_bien[cle][code] -= retenu[code]
            par_bien[cle]['pret_gratuit_partiel'] = {
                'jours': pret['jours'], 'jours_annee': pret['jours_annee'], 'methode': METHODE_PRET_PARTIEL}
            interets_detail['tableau_interets'] -= detail['tableau_interets']
            interets_detail['tableau_assurance'] -= detail['tableau_assurance']
            interets_detail['depenses'] -= detail['depenses_250']
            dont_depenses = (retenu['221'] + retenu['223'] + retenu['224'] - detail['travaux_retires']
                             + retenu['227'] + retenu['229'] + detail['depenses_250'])
            temoin.append({
                'id_bien': cle, 'adresse': biens[cle]['adresse'],
                'occupant': pret.get('occupant') or '', 'associe': bool(pret.get('id_associe')),
                'cases': retenu,
                'total': sum(retenu[code] for code in ('221', '222', '223', '224', '225', '227', '229', '250')),
                'dont_depenses': dont_depenses,
                'partiel': True, 'jours': pret['jours'], 'jours_annee': pret['jours_annee'],
                'methode': METHODE_PRET_PARTIEL,
                'periodes': [(a.isoformat(), b.isoformat()) for a, b in intervalles],
                'depenses_datees': detail['depenses_datees'], 'plafonnees': detail['plafonnees'],
            })
            continue
        retenu = {code: par_bien[cle][code] for code in CODES_RETRAIT_PRET}
        for code in CODES_RETRAIT_PRET:
            lignes[code] -= retenu[code]
            par_bien[cle][code] = 0
        if cle:
            par_bien[cle]['pret_gratuit'] = True
            if par_bien[cle]['local']:
                locaux_retires += 1
                par_bien[cle]['local'] = False
        elif not any(retenu.values()):
            continue
        tableau = emprunts_250['tableau'].get(cle) or {'interets': 0, 'assurance': 0}
        depenses_250 = retenu['250'] - tableau['interets'] - tableau['assurance']
        dont_depenses = (retenu['221'] + retenu['223'] + retenu['224'] - int(travaux_par_bien.get(cle, 0))
                         + retenu['227'] + retenu['229'] + depenses_250)
        interets_detail['tableau_interets'] -= tableau['interets']
        interets_detail['tableau_assurance'] -= tableau['assurance']
        interets_detail['depenses'] -= depenses_250
        temoin.append({
            'id_bien': cle,
            'adresse': biens[cle]['adresse'] if cle else 'Part société',
            'occupant': pret.get('occupant') or '',
            'associe': bool(pret.get('id_associe')),
            'cases': retenu,
            'total': sum(retenu[code] for code in ('221', '222', '223', '224', '225', '227', '229', '250')),
            'dont_depenses': dont_depenses,
            'partiel': False,
        })

    if contradictoires:
        n = len(contradictoires)
        recu = sum(par_bien[b['id_bien']]['211'] for b in contradictoires)
        points.append(_point_pret(
            'loyer_sur_bien_prete', [(b['id_bien'], b['adresse']) for b in contradictoires],
            (f"Loyer reçu sur {n} bien{'s' if n > 1 else ''} déclaré{'s' if n > 1 else ''} prêté"
             f"{'s' if n > 1 else ''} gratuitement toute l'année {annee} ({euros_fr(recu)}) : aucune charge n'est "
             "retirée. Corrigez la période de prêt ou le loyer."),
            id_societe, montant=recu, libelle_lien='Corriger le prêt'))
    if partiels_a_servir:
        n = len(partiels_a_servir)
        points.append(_point_pret(
            'pret_gratuit_partiel', [(b['id_bien'], b['adresse']) for b in partiels_a_servir],
            (f"{n} bien{'s' if n > 1 else ''} prêté{'s' if n > 1 else ''} gratuitement une partie de {annee} : "
             "partage des charges à faire valider, aucune charge n'est retirée pour l'instant."),
            id_societe, libelle_lien='Voir le prêt'))
    if partiels:
        partiels_temoin = [t for t in temoin if t['partiel']]
        n = len(partiels_temoin)
        retire = sum(t['total'] for t in partiels_temoin)
        detail_methode = ("toutes les charges au prorata des jours" if METHODE_PRET_PARTIEL == 'jours' else
                          "taxe foncière, assurance, intérêts et charges de copropriété au prorata des jours ; frais de "
                          "gestion et travaux selon leur date de paiement")
        message = (f"{n} bien{'s' if n > 1 else ''} prêté{'s' if n > 1 else ''} gratuitement une partie de {annee} : "
                   f"charges de la période prêtée retirées ({euros_fr(retire)}), selon la méthode retenue par le "
                   f"bailleur ({detail_methode}). Les jours non prêtés ne sont pas forcément "
                   "déductibles : un logement vacant qui n'est pas offert à la location est lui aussi réservé "
                   "(BOFiP CHAMP-20-20 § 60).")
        sans_loyer = [biens[b]['adresse'] for b in partiels
                      if par_bien[b]['211'] == 0 and b not in biens_avec_versement]
        if sans_loyer:
            message += (f" Sans aucun loyer en {annee} : {', '.join(sans_loyer)} ; à vérifier : le prorata peut être "
                        "insuffisant.")
        point = _point_pret(
            'pret_gratuit_partiel', [(b, biens[b]['adresse']) for b in partiels], message, id_societe,
            montant=retire, libelle_lien='Voir le prêt')
        point['information'] = True
        points.append(point)
    for id_bien, elements in illisibles_par_bien.items():
        points.append(_point_date_illisible(id_bien, biens[id_bien]['adresse'], elements, id_societe, annee))
    if locaux:
        n = len(locaux)
        points.append(_point_pret(
            'local_prete_valeur_locative', [(b['id_bien'], b['adresse']) for b in locaux],
            (f"{n} local{'aux' if n > 1 else ''} prêté{'s' if n > 1 else ''} gratuitement qui n'est pas un "
             "logement : sa valeur locative est imposable (2072-S-A1 ligne 4), à faire chiffrer. "
             "Aucune charge n'est retirée."),
            id_societe, libelle_lien='Voir le bien'))
    for bien, (motif, id_logement) in dependances:
        nature = bien['type_lot'] or 'Dépendance'
        debut = (f"{nature} {bien['adresse']} est déclaré(e) dépendance du logement {biens[id_logement]['adresse']}")
        if motif == 'contradictoire':
            message = (f"Le logement {biens[id_logement]['adresse']} a des loyers sur une période déclarée prêtée : rien "
                       f"n'est retiré pour sa dépendance {nature} {bien['adresse']} tant que ce n'est pas corrigé.")
        elif motif == 'couverture':
            message = (f"{debut}, qui n'est pas prêté sur toute sa période : rien n'est retiré ; corrigez les "
                       "périodes.")
        elif motif == 'occupant_vide':
            message = (f"{debut}, dont l'occupant (ou celui du logement) n'est pas renseigné : rien n'est retiré, rien n'est "
                       "deviné ; renseignez l'occupant.")
        else:
            message = (f"{debut}, dont l'occupant n'est pas celui du logement sur ces jours : rien n'est retiré ; "
                       "corrigez l'occupant ou retirez le lien.")
        points.append(_point_pret(
            'dependance_sans_logement_prete', [(bien['id_bien'], bien['adresse'])], message, id_societe,
            libelle_lien='Corriger le prêt'))

    a_confirmer, a_confirmer_borne = [], []
    for id_bien in ids_biens_societe:
        cochees = [p for p in (prets.get(id_bien) or {}).get('periodes', [])
                   if p['dates_a_confirmer'] and intervalle_dans_annee(p, annee) is not None]
        if cochees:
            a_confirmer.append(id_bien)
            if any(borne_dans_annee(p, annee) for p in cochees):
                a_confirmer_borne.append(id_bien)
    if a_confirmer:
        point = _point_pret(
            'pret_dates_a_confirmer', [(b, biens[b]['adresse']) for b in a_confirmer],
            (f"Dates du prêt gratuit de {', '.join(biens[b]['adresse'] for b in a_confirmer)} à confirmer : le calcul "
             "les utilise telles quelles ; confirmez-les sur la fiche du bien."),
            id_societe, libelle_lien='Confirmer les dates')
        point['biens_borne'] = list(a_confirmer_borne)
        points.append(point)

    for id_bien in ids_biens_societe:
        bien = biens[id_bien]
        if not bien['archive']:
            continue
        date_archive = str(bien.get('date_archive') or '')[:10]
        if date_archive and date_archive >= f"{annee}-12-31":
            continue
        if any(p['date_fin'] == '' and intervalle_dans_annee(p, annee) is not None
               for p in (prets.get(id_bien) or {}).get('periodes', [])):
            points.append(_point_pret(
                'pret_archive_sans_date_fin', [(id_bien, bien['adresse'])],
                (f"{bien['adresse']} : bien archivé, prêté gratuitement sans date de fin. Le prêt est compté jusqu'au 31 "
                 "décembre. S'il a cessé avant, désarchivez le bien, saisissez la date de fin du prêt, puis archivez-le de "
                 "nouveau."),
                id_societe, libelle_lien='Voir le bien'))
    return temoin, points, locaux_retires

CODES_RETRAIT_MEUBLE = ('211',) + CODES_RETRAIT_PRET

_CODES_TOTAL_MEUBLE = ('211', '221', '222', '223', '224', '225', '227', '229', '250')

_CODES_CHARGES_COMMUNES = ('221', '222', '223', '224', '225', '227', '229', '250')

def _retirer_biens_meubles(*, lignes, par_bien, biens, ids_biens_societe, nature, gestion, id_societe, annee,
                           travaux_par_bien, emprunts_250, reste_arrondi, interets_detail):
    """Documentation retirée de la version publique."""
    meubles = [b for b in ids_biens_societe
               if est_location_meublee(biens[b]['regime_location'], biens[b]['type_lot'])]
    sans_activite = lambda b: biens[b]['archive'] and not any(par_bien[b][code] for code in LIGNES_PAR_BIEN)
    temoin, points, locaux_retires = [], [], 0

    if nature not in NATURES_SANS_2072:
        if any(not sans_activite(b) for b in meubles):
            points.append({
                'code': 'sci_ir_bien_meuble', 'nombre': 1, 'montant': 0,
                'message': ("Location meublée dans une société à l'IR : assujettissement à l'IS possible "
                            "(art. 206-2 CGI). À examiner avec le comptable."),
                'lien': f"/societes/{quote(str(id_societe), safe='')}/modifier",
                'libelle_lien': 'Voir la société',
            })
        return temoin, points, [], 0

    for id_bien in meubles:
        retenu = {code: par_bien[id_bien][code] for code in CODES_RETRAIT_MEUBLE}
        if not any(retenu.values()):
            continue
        for code in CODES_RETRAIT_MEUBLE:
            lignes[code] -= retenu[code]
            par_bien[id_bien][code] = 0
        par_bien[id_bien]['provisions'] = 0
        par_bien[id_bien]['meuble_hors_2044'] = True
        if par_bien[id_bien]['local']:
            locaux_retires += 1
            par_bien[id_bien]['local'] = False
        tableau = emprunts_250['tableau'].get(id_bien) or {'interets': 0, 'assurance': 0}
        depenses_250 = retenu['250'] - tableau['interets'] - tableau['assurance']
        honoraires = int((gestion['par_bien'].get(id_bien) or {}).get('honoraires', 0))
        dont_depenses = (retenu['221'] - honoraires + retenu['223'] + retenu['224']
                         - int(travaux_par_bien.get(id_bien, 0)) + retenu['227'] + retenu['229'] + depenses_250)
        interets_detail['tableau_interets'] -= tableau['interets']
        interets_detail['tableau_assurance'] -= tableau['assurance']
        interets_detail['depenses'] -= depenses_250
        total = sum(retenu[code] for code in _CODES_TOTAL_MEUBLE)
        adresse = biens[id_bien]['adresse']
        temoin.append({
            'id_bien': id_bien, 'adresse': adresse, 'regime_location': biens[id_bien]['regime_location'] or '',
            'cases': retenu, 'total': total, 'dont_depenses': dont_depenses,
        })
        points.append({
            'code': 'bien_meuble_hors_2044', 'nombre': 1, 'montant': total,
            'message': (f"{adresse} : location meublée, hors 2044 (art. 35 CGI) — {euros_fr(retenu['211'])} de loyers, "
                        f"{euros_fr(total - retenu['211'])} de charges. Micro-BIC ou réel : à choisir."),
            'lien': f"/biens/{quote(str(id_bien), safe='')}/modifier", 'libelle_lien': 'Voir le bien',
        })

    lignes['215'] = lignes['211']

    if temoin:

        part = {code: par_bien[''][code] - reste_arrondi.get(code, 0) for code in _CODES_CHARGES_COMMUNES}
        if any(part.values()):
            montant = sum(part.values())
            points.append({
                'code': 'charges_communes_a_ventiler', 'nombre': 1, 'montant': montant,
                'message': f"{euros_fr(montant)} de charges sans bien : part du meublé à préciser.",
                'lien': f"/depenses?id_societe={quote(str(id_societe), safe='')}&annee={annee}",
                'libelle_lien': 'Affecter les dépenses',
            })

    a_renseigner = [b for b in ids_biens_societe
                    if b not in meubles and not biens[b]['archive']
                    and not str(biens[b]['regime_location'] or '').strip()]
    if a_renseigner:
        points.append(_point_pret(
            'regime_location_a_renseigner', [(b, biens[b]['adresse']) for b in a_renseigner],
            (f"{len(a_renseigner)} bien{'s' if len(a_renseigner) > 1 else ''} sans régime de location "
             "(Vide, Meublé...) : il reste dans la 2044. S'il est loué meublé, il relève des BIC (art. 35 CGI)."),
            id_societe, libelle_lien='Renseigner le régime'))
    return temoin, points, meubles, locaux_retires

def _entree_regularisation(id_societe, annee, montant):
    """Documentation retirée de la version publique."""
    return {'origine': 'regularisation', 'id': f'{id_societe}|{annee}', 'code': '230', 'montant': int(montant), 'date': '',
            'libelle': "Réintégration des provisions de copropriété (ligne 230)", 'repartissable': False,
            'motif': 'regularisation'}

def _detail_part_societe(*, id_societe, annee, depenses, lecture_227, lecture_229, emprunts_250, lecture_225,
                         reintegration, ids_biens_societe, cles_retirees):
    """Documentation retirée de la version publique."""
    from ._commun import normaliser_categorie
    if '' in cles_retirees:

        return [_entree_regularisation(id_societe, annee, reintegration)] if reintegration else []
    societe = set(ids_biens_societe) - {''}
    libelles = {d['id_depense']: (d['libelle'] or '').strip() for d in depenses}
    detail = []

    def ajouter(origine, ident, code, montant, date, libelle, id_bien, repartissable=True, motif=''):
        if not montant:
            return
        detail.append({
            'origine': origine, 'id': ident, 'code': code, 'montant': int(montant), 'date': date or '',
            'libelle': libelle, 'repartissable': repartissable and not id_bien,
            'motif': 'autre_societe' if id_bien else motif})

    remplacees = {(r['cle_bien'], normaliser_categorie(r['categorie'])) for r in emprunts_250['remplacees']}
    for d in depenses:
        sort, case = sort_categorie(d['categorie'])
        id_bien = d['id_bien'] or ''
        if sort != SORT_CASE or case not in ('221', '223', '224', '250') or id_bien in societe:
            continue
        montant = int(round(d['montant'] or 0))
        if case == '224':
            montant -= (montant if d['construction'] else 0) + (montant if d['hors_habitation'] else 0)
        if case == '250' and (id_bien, normaliser_categorie(d['categorie'])) in remplacees:
            continue
        ajouter('depense', d['id_depense'], case, montant, d['date_depense'],
                libelles[d['id_depense']] or (d['categorie'] or '').strip(), id_bien)
    for ligne in lecture_227['lignes']:
        if ligne['id_bien'] not in societe:
            ajouter('depense', ligne['id_depense'], '227', ligne['montant'] - ligne['teom'], ligne['date'],
                    libelles.get(ligne['id_depense']) or ligne['categorie'], ligne['id_bien'])
    for ligne in lecture_229['lignes']:
        if ligne['id_bien'] not in societe:
            ajouter('depense', ligne['id_depense'], '229', ligne['montant'] - ligne['fonds'], ligne['date'],
                    libelles.get(ligne['id_depense']) or ligne['categorie'], ligne['id_bien'])
    for cle, tableau in emprunts_250['tableau'].items():
        if cle not in societe:
            ajouter('tableau_emprunt', f"{cle or id_societe}|{annee}", '250', tableau['interets'] + tableau['assurance'], '',
                    "Intérêts et assurance de l'emprunt (tableau d'amortissement)", cle)
    for constat in lecture_225['constats']:
        id_bien = constat['id_bien'] or ''
        if id_bien not in societe:
            ajouter('constat', constat['id_constat'], '225', max(int(constat['montant'] or 0), 0),
                    constat['date_evenement'], f"Charges non récupérées ({constat['motif']})", id_bien, False, 'constat')
    if reintegration:
        detail.append(_entree_regularisation(id_societe, annee, reintegration))
    return sorted(detail, key=lambda e: (e['code'], e['date'], str(e['id'])))

def calculer_ir(id_societe, annee):
    """Documentation retirée de la version publique."""

    from db.ventilation_loyers import sql_tva_figee
    flux_annee = fetchall(f"""
        SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,
               f.loyer_hc_appele, f.charges_appelees, f.report_mois_precedent,
               f.total_encaisse_reel, f.remise_base, f.remise_taxe, f.id_locataire, b.id_bien AS id_bien_flux,
               {sql_tva_figee('f')}
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND f.archive = 0
    """, (id_societe,))

    gestion = integrer_gestion_deleguee(id_societe, annee, flux_annee)
    flux_saisis = flux_annee
    flux_annee = [fx for fx in flux_annee
                  if fx['id_transaction'] not in gestion['ids_flux_couverts']]
    loyers_bruts, provisions_encaissees, detail_encaissements = \
        _ventiler_loyers_et_provisions(flux_annee, annee)
    loyers_bruts += gestion['loyers_bruts']

    flux_orphelins = fetchall(f"""
        SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,
               f.id_locataire,
               CASE WHEN l.id_locataire IS NULL THEN 'Locataire supprimé'
                    ELSE COALESCE(NULLIF(l.identite_complete, ''), '(sans nom)')
               END AS identite_complete,
               f.loyer_hc_appele, f.charges_appelees, f.report_mois_precedent,
               f.total_encaisse_reel, f.remise_base, f.remise_taxe,
               {sql_tva_figee('f')}
        FROM flux_financiers f
        LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
        LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        WHERE COALESCE(f.archive, 0) = 0
          AND (l.id_locataire IS NULL
               OR l.id_bien_affecte IS NULL OR TRIM(l.id_bien_affecte) = ''
               OR b.id_bien IS NULL OR b.id_societe IS NULL OR TRIM(b.id_societe) = ''
               OR s.id_societe IS NULL)
        ORDER BY f.id_locataire
    """)
    loyers_bruts_orphelins, provisions_orphelins, detail_orphelins = \
        _ventiler_loyers_et_provisions(flux_orphelins, annee)
    flux_concernes = set(detail_orphelins['concernes'])
    locataires_sans_bien = {}
    for fx in flux_orphelins:
        if fx['id_transaction'] in flux_concernes:
            locataires_sans_bien.setdefault(fx['id_locataire'], fx['identite_complete'])
    flux_sans_bien = {
        'nb_locataires': len(locataires_sans_bien),
        'loyers_bruts': loyers_bruts_orphelins,
        'provisions': provisions_orphelins,
        'locataires': [
            {'id_locataire': k, 'identite_complete': v}
            for k, v in locataires_sans_bien.items()
        ],
    }

    charges_par_cat = fetchall("""
        SELECT categorie, SUM(montant) as total, COUNT(*) AS nombre,
               SUM(CASE WHEN """ + SQL_EST_CONSTRUCTION + """ THEN montant ELSE 0 END) AS construction,
               SUM(CASE WHEN """ + SQL_EST_CONSTRUCTION + """ THEN 1 ELSE 0 END) AS nb_construction,
               SUM(CASE WHEN """ + SQL_EST_AMELIORATION_HORS_HABITATION + """ THEN montant ELSE 0 END) AS hors_habitation,
               SUM(CASE WHEN """ + SQL_EST_AMELIORATION_HORS_HABITATION + """ THEN 1 ELSE 0 END) AS nb_hors_habitation
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 0
          AND archive = 0
        GROUP BY categorie
    """, (id_societe, str(annee)))

    depenses_bien_cat = fetchall("""
        SELECT id_bien, categorie, SUM(montant) AS total,
               SUM(CASE WHEN """ + SQL_EST_CONSTRUCTION + """ THEN montant ELSE 0 END) AS construction,
               SUM(CASE WHEN """ + SQL_EST_AMELIORATION_HORS_HABITATION + """ THEN montant ELSE 0 END) AS hors_habitation
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 0
          AND archive = 0
        GROUP BY id_bien, categorie
    """, (id_societe, str(annee)))

    with get_db_context() as conn_travaux:
        travaux_par_bien = travaux_payes_par_bien(conn_travaux, annee, id_societe)
        total_travaux = sum(travaux_par_bien.values())
        travaux_sans_paiement = travaux_sans_date_paiement(conn_travaux, id_societe, annee)

        depenses_a_confirmer = depenses_travaux_a_confirmer(conn_travaux, id_societe, annee)

    montants_cases = {'227': 0, '223': 0, '221': 0, '250': 0, '229': 0, '224': 0}
    categories_non_mappees = []
    depenses_non_deductibles = []
    frais_bancaires_forfait = 0

    for c in charges_par_cat:
        sort, case = sort_categorie(c['categorie'])
        if sort == SORT_CASE:
            if case == '224' and c['nb_construction']:
                montants_cases['224'] -= _ranger_construction(depenses_non_deductibles, c)
            if case == '224' and c['nb_hors_habitation']:
                montants_cases['224'] -= _ranger_hors_habitation(depenses_non_deductibles, c)
            if case != '227':
                montants_cases[case] += c['total']
            continue
        libelle, filtre = libelle_et_filtre_categorie(c['categorie'])
        ligne = {
            'categorie': libelle,

            'filtre': filtre,
            'nombre': int(c['nombre'] or 0),
            'montant': int(round(c['total'])),
        }

        cible = (depenses_non_deductibles if sort == SORT_NON_DEDUCTIBLE
                 else categories_non_mappees)

        existante = next((x for x in cible if x['filtre'] == filtre), None)
        if existante:
            existante['nombre'] += ligne['nombre']
            existante['montant'] += ligne['montant']
        else:
            cible.append(ligne)

    if gestion['retenues']['nombre']:
        categories_non_mappees.append({
            'categorie': LIBELLE_RETENUES,
            'filtre': '',
            'nombre': gestion['retenues']['nombre'],
            'montant': gestion['retenues']['montant'],
            'versements': gestion['retenues']['versements'],
        })

    with get_db_context() as conn_227:
        lecture_227 = lire_227(conn_227, id_societe, annee)
    montants_cases['227'] = lecture_227['net']

    from ._commun import lire_229, ligne_information_fonds_travaux, point_part_fonds_non_saisie
    with get_db_context() as conn_229:
        lecture_229 = lire_229(conn_229, id_societe, annee)
    taxe_fonciere    = montants_cases['227']
    assurance       = montants_cases['223']

    frais_gestion    = montants_cases['221'] + gestion['honoraires']

    with get_db_context() as conn_emprunts:
        emprunts_250 = interets_emprunt(conn_emprunts, id_societe, annee)
    montant_remplace = sum(r['montant'] for r in emprunts_250['remplacees'])
    tableau_interets = sum(t['interets'] for t in emprunts_250['tableau'].values())
    tableau_assurance = sum(t['assurance'] for t in emprunts_250['tableau'].values())
    interets_depenses = int(round(montants_cases['250'])) - montant_remplace
    interets         = interets_depenses + tableau_interets + tableau_assurance
    interets_detail = {
        'tableau_interets': tableau_interets,
        'tableau_assurance': tableau_assurance,
        'depenses': interets_depenses,
        'remplacees': montant_remplace,
    }
    interets_remplacees = {
        'categorie': CATEGORIE_INTERETS,
        'nb': sum(r['nombre'] for r in emprunts_250['remplacees']),
        'montant': montant_remplace,
        'biens': emprunts_250['remplacees'],
    }
    provisions_copro = montants_cases['229']
    depenses_travaux = montants_cases['224']

    travaux_224 = total_travaux + depenses_travaux

    sommes_par_bien = fetchall("""
        SELECT b.id_bien,
               SUM(COALESCE(f.loyer_hc_appele,0))    AS loyers_appeles,
               SUM(COALESCE(f.total_encaisse_reel,0)) AS encaisse_ttc,
               SUM(COALESCE(f.charges_appelees,0))   AS charges_appelees
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND f.mois_facturation LIKE ?
          AND f.archive = 0
        GROUP BY b.id_bien
    """, (id_societe, f"{annee}-%"))
    biens_a_flux = [r for r in sommes_par_bien
                    if r['loyers_appeles'] > 0 or r['encaisse_ttc'] > 0]
    nb_locaux = len({r['id_bien'] for r in biens_a_flux}
                    | gestion['biens_avec_versement'])
    forfait_20_local = nb_locaux * 2000

    recup_par_cat = fetchall("""
        SELECT categorie, SUM(montant) AS total, COUNT(*) AS nombre
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 1
          AND archive = 0
        GROUP BY categorie
    """, (id_societe, str(annee)))
    for rc in recup_par_cat:

        if sort_categorie(rc['categorie'], regle_teom=False, pour_deduction=False)[0] != SORT_NON_DEDUCTIBLE:
            continue
        libelle, filtre = libelle_et_filtre_categorie(rc['categorie'])
        existante = next((x for x in depenses_non_deductibles
                          if x['filtre'] == filtre), None)
        if existante:
            existante['nombre'] += int(rc['nombre'] or 0)
            existante['montant'] += int(round(rc['total'] or 0))
        else:
            depenses_non_deductibles.append({
                'categorie': libelle, 'filtre': filtre,
                'nombre': int(rc['nombre'] or 0),
                'montant': int(round(rc['total'] or 0)),
            })

    ligne_teom = ligne_information_teom(lecture_227)
    if ligne_teom:
        depenses_non_deductibles.append(ligne_teom)
    ligne_fonds = ligne_information_fonds_travaux(lecture_229)
    if ligne_fonds:
        depenses_non_deductibles.append(ligne_fonds)

    from db.constats_charges import lire_225, lire_recuperables_payees, points_constats
    with get_db_context() as conn_225:
        lecture_225 = lire_225(conn_225, id_societe, annee)
        recuperables_payees = lire_recuperables_payees(conn_225, id_societe, annee)
    charges_non_recuperees = lecture_225['montant']

    reintegration_provisions_copro = get_reintegration_copro(id_societe, annee)

    point_n1 = point_copro_n1_inconnue(id_societe, annee)
    alertes_provisoires = [a for a in (point_n1,) if a]

    rang_point_teom = len(alertes_provisoires)

    alertes_provisoires.extend(points_constats(id_societe, annee))

    lignes = {
        '211': int(round(loyers_bruts)),
        '215': int(round(loyers_bruts)),
        '221': int(round(frais_gestion)),
        '222': int(round(forfait_20_local)),
        '223': int(round(assurance)),
        '224': int(round(travaux_224)),
        '225': int(round(charges_non_recuperees)),
        '227': int(round(taxe_fonciere)),
        '229': int(round(provisions_copro)),
        '230': int(round(reintegration_provisions_copro)),
        '250': int(round(interets)),
    }

    biens_societe = fetchall(
        "SELECT id_bien, adresse_complete, usage_bien, regime_location, type_lot, COALESCE(archive, 0) AS archive, "
        "COALESCE(date_archive, '') AS date_archive "
        "FROM biens WHERE id_societe = ? ORDER BY id_bien",
        (id_societe,))
    ids_biens_societe = [r['id_bien'] for r in biens_societe]

    ligne_societe = fetchall("SELECT forme_juridique FROM societes WHERE id_societe = ?", (id_societe,))
    nature_entite = nature_fiscale_entite(ligne_societe[0]['forme_juridique'] if ligne_societe else '')
    biens_par_id = {r['id_bien']: {'id_bien': r['id_bien'], 'adresse': r['adresse_complete'] or r['id_bien'],
                                   'usage_bien': r['usage_bien'], 'regime_location': r['regime_location'],
                                   'type_lot': r['type_lot'], 'archive': r['archive'], 'date_archive': r['date_archive']}
                    for r in biens_societe}
    par_bien, reste_arrondi = _decomposer_par_bien(
        ids_biens_societe=ids_biens_societe, flux_annee=flux_annee, annee=annee, gestion=gestion,
        depenses_bien_cat=depenses_bien_cat, travaux_par_bien=travaux_par_bien,
        lecture_227=lecture_227, emprunts_250=emprunts_250, lecture_225=lecture_225,
        reintegration=int(round(reintegration_provisions_copro)),
        locaux=({r['id_bien'] for r in biens_a_flux} | gestion['biens_avec_versement']))

    lignes['229'] -= lecture_229['fonds']
    for cle, fonds in lecture_229['par_bien'].items():
        par_bien[cle if cle in par_bien else '']['229'] -= fonds

    biens_meubles, points_meubles, ids_meubles, locaux_meubles = _retirer_biens_meubles(
        lignes=lignes, par_bien=par_bien, biens=biens_par_id, ids_biens_societe=ids_biens_societe,
        nature=nature_entite, gestion=gestion, id_societe=id_societe, annee=annee,
        travaux_par_bien=travaux_par_bien, emprunts_250=emprunts_250, reste_arrondi=reste_arrondi,
        interets_detail=interets_detail)
    nb_locaux -= locaux_meubles
    with get_db_context() as conn_prets:
        prets = lire_prets_gratuits(conn_prets, id_societe, annee)

        ids_prets_partiels = [b for b, pret in prets.items() if not pret['annee_entiere']]
        charges_datees = (lire_charges_datees(conn_prets, id_societe, annee, ids_prets_partiels)
                          if METHODE_PRET_PARTIEL == 'mixte' else {})
    biens_pretes, points_prets, locaux_pretes = _retirer_biens_prets(
        lignes=lignes, par_bien=par_bien, prets=prets, biens=biens_par_id,
        ids_biens_societe=[b for b in ids_biens_societe if b not in ids_meubles],
        biens_avec_versement=gestion['biens_avec_versement'],
        id_societe=id_societe, annee=annee, travaux_par_bien=travaux_par_bien, emprunts_250=emprunts_250,
        reste_arrondi=reste_arrondi, interets_detail=interets_detail, charges_datees=charges_datees,
        honoraires_par_bien={b: v['honoraires'] for b, v in gestion['par_bien'].items()})
    nb_locaux -= locaux_pretes
    alertes_provisoires.extend(points_prets)
    alertes_provisoires.extend(_points_loyer_pendant_pret_partiel(
        prets=prets, biens=biens_par_id, ids_biens=[b for b in ids_biens_societe if b not in ids_meubles],
        flux=flux_saisis, id_societe=id_societe, annee=annee))
    alertes_provisoires.extend(points_meubles)

    cles_retirees = {t['id_bien'] for t in biens_pretes if not t['partiel']} | set(ids_meubles)

    depenses_detail = fetchall("""
        SELECT id_depense, id_bien, categorie, libelle, date_depense, montant,
               CASE WHEN """ + SQL_EST_CONSTRUCTION + """ THEN 1 ELSE 0 END AS construction,
               CASE WHEN """ + SQL_EST_AMELIORATION_HORS_HABITATION + """ THEN 1 ELSE 0 END AS hors_habitation
        FROM depenses
        WHERE id_societe = ?
          AND strftime('%Y', date_depense) = ?
          AND recuperable = 0
          AND archive = 0
        ORDER BY date_depense, id_depense
    """, (id_societe, str(annee)))
    charges_societe = _detail_part_societe(
        id_societe=id_societe, annee=annee, depenses=depenses_detail, lecture_227=lecture_227,
        lecture_229=lecture_229, emprunts_250=emprunts_250, lecture_225=lecture_225,
        reintegration=int(round(reintegration_provisions_copro)), ids_biens_societe=ids_biens_societe,
        cles_retirees=cles_retirees)
    depenses_teom = [d for d in lecture_227['sans_part']['depenses'] if d['id_bien'] not in cles_retirees]
    sans_part_restant = {'nombre': len(depenses_teom), 'montant': sum(d['montant'] for d in depenses_teom),
                         'depenses': depenses_teom}
    point_teom = alerte_part_teom_non_saisie(sans_part_restant, id_societe, annee)

    sans_date_restant = [t for t in travaux_sans_paiement['travaux'] if t['id_bien'] not in cles_retirees]
    travaux_sans_paiement = {'nombre': len(sans_date_restant),
                             'montant': sum(t['montant'] for t in sans_date_restant), 'travaux': sans_date_restant}
    a_confirmer_restant = [d for d in depenses_a_confirmer['depenses'] if (d['id_bien'] or '') not in cles_retirees]
    depenses_a_confirmer = {'nombre': len(a_confirmer_restant),
                            'montant': sum(d['montant'] for d in a_confirmer_restant), 'depenses': a_confirmer_restant}
    alerte_a_confirmer = alerte_depenses_travaux_a_confirmer(depenses_a_confirmer, id_societe, annee)
    avertissement_travaux = alerte_a_confirmer['message'] if alerte_a_confirmer else None
    tete = [a for a in (alerte_travaux_sans_date_paiement(travaux_sans_paiement, id_societe, annee),
                        alerte_a_confirmer) if a]
    alertes_provisoires[0:0] = tete
    if point_teom:
        alertes_provisoires.insert(rang_point_teom + len(tete), point_teom)

    point_ir3 = None
    usage_ir3 = []
    with get_db_context() as conn_ir3:
        regime_ir3 = ((conn_ir3.execute("SELECT regime_fiscal FROM societes WHERE id_societe = ?",
                                        (id_societe,)).fetchone() or [''])[0] or 'IR').strip() or 'IR'

        if regime_ir3 not in ('Micro-foncier', 'LMNP', 'LMP', 'IS'):
            etats_ir3 = candidats_diligences(etat_mise_en_location(
                conn_ir3, [b for b in ids_biens_societe
                           if b not in cles_retirees
                           and est_logement_candidat(biens_par_id[b]['usage_bien'], biens_par_id[b]['type_lot'])]), annee)
            datees_ir3 = lire_charges_datees(conn_ir3, id_societe, annee, list(etats_ir3))
            periodes_pretees = {t['id_bien']: t['periodes'] for t in biens_pretes if t['partiel']}
            for b_ir3, liste_ir3 in datees_ir3.items():
                if b_ir3 in periodes_pretees:
                    datees_ir3[b_ir3] = [e for e in liste_ir3 if e['jour'] is None or not any(
                        debut <= e['jour'].isoformat() <= fin for debut, fin in periodes_pretees[b_ir3])]
            point_ir3 = point_diligences_location(etats_ir3, datees_ir3, biens_par_id, id_societe, annee)

            usage_ir3 = depenses_amelioration_usage_a_preciser(conn_ir3, id_societe, annee)

            usage_ir3 = [e for e in usage_ir3 if e['id_bien'] not in periodes_pretees or e['jour'] is None or not any(
                debut <= e['jour'].isoformat() <= fin for debut, fin in periodes_pretees[e['id_bien']])]
    if point_ir3:
        alertes_provisoires.append(point_ir3)

    sans_part_fonds = [d for d in lecture_229['sans_part']['depenses'] if d['id_bien'] not in cles_retirees]
    point_fonds = point_part_fonds_non_saisie(sans_part_fonds, id_societe, annee)
    if point_fonds:
        alertes_provisoires.append(point_fonds)
    point_usage_ir3 = point_amelioration_usage_a_preciser(usage_ir3, cles_retirees, id_societe, annee)
    if point_usage_ir3:
        alertes_provisoires.append(point_usage_ir3)

    if regime_ir3 not in ('Micro-foncier', 'LMNP', 'LMP', 'IS'):
        alertes_provisoires.extend(_points_agence_sans_versement(
            ids_biens=ids_biens_societe, biens=biens_par_id, cles_retirees=cles_retirees,
            biens_avec_versement_annee=set(gestion['par_bien']), annee=annee))

        with get_db_context() as conn_a2:

            regime_ecrit = ((conn_a2.execute("SELECT regime_fiscal FROM societes WHERE id_societe = ?",
                                             (id_societe,)).fetchone() or [''])[0] or '').strip()
            if regime_ecrit == 'IR' and point_n1 is None and not reintegration_copro_existe(id_societe, annee):
                annee_n1 = int(annee) - 1
                entiers_n1 = {b for b, p in lire_prets_gratuits(conn_a2, id_societe, annee_n1).items() if p['annee_entiere']}
                provisions_n1 = sum(l['montant'] - l['fonds'] for l in lire_229(conn_a2, id_societe, annee_n1)['lignes']
                                    if not l['pont'] and l['id_bien'] not in cles_retirees and l['id_bien'] not in entiers_n1)
                point_c3 = point_copro_n1_regularisation_non_saisie(provisions_n1, id_societe, annee)
                if point_c3:
                    alertes_provisoires.append(point_c3)

            alertes_provisoires.extend(_points_factures_reparties(
                parts=parts_a_verifier(conn_a2, id_societe, annee), doublons=doublons_k6(conn_a2, id_societe, annee),
                cles_retirees=cles_retirees))

    if int(annee) >= revision_irl.aujourdhui().year:
        alertes_provisoires.append({'code': CODE_POINT_ANNEE_NON_TERMINEE, 'nombre': 1, 'montant': 0,
                                    'message': TEXTE_ANNEE_NON_TERMINEE.format(annee=int(annee)),
                                    'lien': '', 'libelle_lien': ''})

    bancaires_emprunt = _bancaires_emprunt_restants(depenses_bien_cat, ids_biens_societe, cles_retirees)
    frais_bancaires_forfait = _frais_bancaires_forfait_restants(depenses_bien_cat, ids_biens_societe, cles_retirees, par_bien)

    _totaux_240_261(lignes)
    lignes = {code: lignes[code] for code in LIBELLES_LIGNES}
    total_charges = lignes['240']
    revenu_net = lignes['261']

    tresorerie_par_bien = {id_bien: {'loyers_appeles': 0, 'encaisse_ttc': 0, 'charges_appelees': 0}
                           for id_bien in ids_biens_societe}
    for r in sommes_par_bien:
        tresorerie_par_bien[r['id_bien']] = {
            'loyers_appeles': int(r['loyers_appeles']), 'encaisse_ttc': int(r['encaisse_ttc']),
            'charges_appelees': int(r['charges_appelees'])}

    temoins = {

        'loyers_bruts': lignes['211'],
        'total_charges': total_charges,
        'revenu_net': revenu_net,
        'charges_par_categorie': {c['categorie']: c['total'] for c in charges_par_cat},
        'nb_locaux': nb_locaux,
        'flux_sans_bien': flux_sans_bien,

        'encaissements_sans_date': detail_encaissements['sans_date'],
        'encaissements_a_confirmer': detail_encaissements['a_confirmer'],
        'encaissements_hors_annee': detail_encaissements['hors_annee'],
        'trop_percus': detail_encaissements['trop_percus'],

        'gestion_deleguee': {
            'nb_versements': gestion['nb_versements'],
            'loyers_bruts': gestion['loyers_bruts'],
            'honoraires': gestion['honoraires'],
            'autres_retenues': gestion['autres_retenues'],
        },
        'versements_sans_periode': gestion['temoins']['versements_sans_periode'],
        'versements_a_cheval': gestion['temoins']['versements_a_cheval'],
        'versements_sans_date': gestion['temoins']['versements_sans_date'],
        'flux_couverts_par_gestionnaire':
            gestion['temoins']['flux_couverts_par_gestionnaire'],
        'doublon_possible': gestion['temoins']['doublon_possible'],
        'frais_gestion_double': gestion['temoins']['frais_gestion_double'],
        'recette_superieure_au_brut':
            gestion['temoins']['recette_superieure_au_brut'],
        'provisions_possibles': gestion['temoins']['provisions_possibles'],
        'provisions_probables': gestion['temoins']['provisions_probables'],
        'categories_non_mappees': categories_non_mappees,

        'interets_detail': interets_detail,
        'interets_remplacees': interets_remplacees,
        'alertes_emprunt': emprunts_250['alertes'],

        'alertes_provisoires': alertes_provisoires,

        **({'points_information': (
                ([point_frais_bancaires(frais_bancaires_forfait, id_societe, annee)] if frais_bancaires_forfait else [])
                + [point_bancaire_emprunt(cat, total, id_societe, annee) for cat, total in sorted(bancaires_emprunt.items())
                   if total])}
           if frais_bancaires_forfait or any(bancaires_emprunt.values()) else {}),
        'travaux_sans_date_paiement': travaux_sans_paiement,

        'teom_non_deductible': {'montant': lecture_227['teom'], 'nombre': lecture_227['teom_nombre']},

        'recuperables_payees': {'montant': recuperables_payees['montant'],
                                'nombre': recuperables_payees['nombre'],
                                'dont_teom': recuperables_payees['teom']},
        'constats_225': lecture_225,
        'part_teom_non_saisie': sans_part_restant,

        'fonds_travaux_229': {'brut': lecture_229['brut'], 'fonds': lecture_229['fonds'], 'nombre': lecture_229['nombre'], 'fonds_nombre': lecture_229['fonds_nombre'], 'lignes': lecture_229['lignes'], 'sans_part': sans_part_fonds},

        'depenses_non_deductibles': depenses_non_deductibles,

        'biens_pretes_gratuitement': biens_pretes,

        'biens_meubles_hors_2044': biens_meubles,

        'avertissement_travaux': avertissement_travaux,

        'note_assiette': (
            "La ligne 211 ne déclare que la part loyer des encaissements (au "
            "prorata loyer / charges du mois facturé) : les provisions de "
            "charges encaissées ne sont jamais déclarées en recettes. La ligne "
            "225 ne reçoit que les charges non récupérées que vous avez "
            "constatées (départ du locataire, vacance du bien) ; tant que le "
            "locataire est en place, les charges récupérables payées sont "
            "neutres. Un loyer compte dans l'année où il est payé (date de la "
            "banque, sinon des paiements saisis), quel que soit le mois "
            "facturé ; sans preuve de paiement (date d'une autre année, montant "
            "qui ne correspond pas, ou aucune date), il reste compté dans "
            "l'année du mois facturé et il est signalé. Les années antérieures "
            "affichées suivent les mêmes règles."
        ),
    }
    return {
        'annee': annee,
        'id_societe': id_societe,
        'lignes': lignes,
        'par_bien': par_bien,
        'tresorerie_par_bien': tresorerie_par_bien,
        'reste_arrondi': reste_arrondi,
        'charges_societe': charges_societe,
        'temoins': temoins,
    }

def resultat_ir(id_societe, annee, resultat=None):
    """Documentation retirée de la version publique."""
    if resultat is None:
        return calculer_ir(id_societe, annee)
    if resultat.get('id_societe') != id_societe or str(resultat.get('annee')) != str(annee):
        raise ValueError(
            f"Résultat de calcul passé pour {resultat.get('id_societe')!r}/{resultat.get('annee')!r}, "
            f"demandé pour {id_societe!r}/{annee!r}.")
    return resultat

def presenter_2044(resultat):
    """Documentation retirée de la version publique."""
    temoins = resultat['temoins']
    sortie = {
        'annee': resultat['annee'],
        'id_societe': resultat['id_societe'],
        'loyers_bruts': temoins['loyers_bruts'],
        'lignes': {code: {'label': LIBELLES_LIGNES[code], 'montant': montant}
                   for code, montant in resultat['lignes'].items()},
    }

    sortie.update((cle, deepcopy(valeur)) for cle, valeur in temoins.items() if cle != 'loyers_bruts')
    return sortie

