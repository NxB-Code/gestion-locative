"""Documentation retirée de la version publique."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from db.indexation_commerciale import (
    FENETRE_PME, indice_affiche, indice_nouveau_pour, numero_trimestre, motif_triennale,
)

M_PME = ("Statut PME de {identite} à renseigner pour l'échéance du {date} : plafond de 3,5 % possible "
         "(loi n° 2022-1158, article 14). Les échéances suivantes en dépendent. Sans cette réponse, aucun montant "
         "n'est calculé à partir de cette date. Renseignez-le dans « Références du bail commercial ». ")
M_PME = M_PME.rstrip()
M_INDICE = ("L'{indice} du {trimestre} {annee} n'est pas dans la série vérifiée. S'il est paru, ajoutez-le dans "
            "« Indices des loyers commerciaux ». En attendant, le loyer en vigueur ne change pas et l'échéance du {date} "
            "n'est pas calculée.")
M_DATE_INDEXATION = ("La date d'indexation des références ({jour}/{mois}) n'existe pas certaines années : "
                     "corrigez-la dans « Références du bail commercial ». Aucun loyer indexé n'est calculé.")
M_L112 = ("Références à vérifier : le trimestre de l'indice ({t}) n'est pas celui de l'indice de base ({tb}). "
          "La première période de variation ne ferait pas un an : ce cas n'est pas calculé "
          "(article L. 112-1 du Code monétaire et financier).")
M_DEPEND = "Non calculée : dépend de l'échéance du {date}, à débloquer d'abord."
M_REF_ABSENTES = "Références du bail commercial à renseigner : aucun loyer indexé n'est calculé sans elles."
M_PAS_PLEIN_DROIT = ("L'indexation n'est pas « de plein droit » dans les références : calcul non proposé, "
                     "à faire examiner.")
M_UNITE = ("Le loyer de référence est saisi par {unite} : seul un loyer annuel est pris en charge pour l'instant. "
           "Calcul non proposé.")
M_HAUSSE_SEULE = ("Clause à la hausse seulement : la jurisprudence l'écarte (article L. 145-39 du Code de commerce). "
                  "Calcul non proposé : à faire examiner.")

M_PLAFOND_ILLISIBLE = ("Plafond prévu au bail illisible dans les références : corrigez-le dans « Références du bail "
                       "commercial ». Aucun loyer indexé n'est calculé.")
M_PLAFOND_DEPASSE = ("Hausse de {hausse} % au {date}, au-delà du plafond de {plafond} % du bail : montant non "
                     "calculé à partir de cette date. Faites vérifier la clause avant toute demande.")
M_PLAFOND_VERIFIE = ("Plafond de {plafond} % par an prévu au bail : aucune hausse annuelle ne le dépasse, il ne change "
                     "aucun montant.")
M_BASE_DISCORDANTE = ("L'indice de base des références ({valeur_ref}) ne correspond pas à la série vérifiée "
                      "({valeur_serie}), ou n'y figure pas : à vérifier avant tout calcul.")
M_HISTORIQUE = "Les échéances déjà enregistrées ne correspondent plus au calcul : à vérifier. Rien n'a été enregistré."
M_CADENCE = ("Le bail prévoit un loyer {cadence} : le loyer annuel indexé est affiché, mais l'enregistrement n'est "
             "possible que pour un loyer mensuel pour l'instant.")

_RANGS = {1: '1er', 2: '2e', 3: '3e', 4: '4e'}

def _jjmmaaaa(d):
    return f'{d.day:02d}/{d.month:02d}/{d.year}'

def _trimestre_lettres(numero):
    return f'{_RANGS[numero]} trimestre'

def centiemes(valeur_texte):
    """Documentation retirée de la version publique."""
    try:
        valeur = Decimal(str(valeur_texte).strip().replace(',', '.')) * 100
    except (InvalidOperation, ValueError):
        return None
    if not valeur.is_finite() or valeur != valeur.to_integral_value() or valeur <= 0:
        return None
    return int(valeur)

def etape_loyer(loyer, n, a, plafond):
    """Documentation retirée de la version publique."""
    if plafond and n * 1000 > a * 1035:
        return (2 * loyer * 1035 + 1000) // 2000
    return (2 * loyer * n + a) // (2 * a)

def terme_mensuel(annuel):
    """Documentation retirée de la version publique."""
    return annuel // 12

def plafond_du_bail(references):
    """Documentation retirée de la version publique."""
    brut = str(references.get('plafond_contractuel_pct') or '').strip()
    if not brut:
        return None
    try:
        valeur = Decimal(brut.replace(',', '.'))
    except InvalidOperation:
        return False
    if not valeur.is_finite() or valeur <= 0 or valeur > 100:
        return False
    return valeur

def depasse_le_plafond(loyer_avant, loyer_apres, plafond):
    """Documentation retirée de la version publique."""
    au_plafond = (Decimal(loyer_avant) * (100 + plafond) / 100).quantize(Decimal(1), ROUND_HALF_UP)
    return loyer_apres > au_plafond

def _hausse_affichee(loyer_avant, loyer_apres, plafond):
    """Documentation retirée de la version publique."""
    exacte = Decimal(loyer_apres - loyer_avant) * 100 / Decimal(loyer_avant)
    affichee = exacte
    for chiffres in range(2, 7):
        affichee = exacte.quantize(Decimal(1).scaleb(-chiffres), ROUND_HALF_UP)
        if affichee > plafond:
            break
    return affichee

def _pourcentage(valeur):
    """Documentation retirée de la version publique."""
    texte = format(valeur.normalize(), 'f')
    return texte.replace('.', ',')

def premiere_echeance(references):
    """Documentation retirée de la version publique."""
    if (not references or references.get('type_indexation') != 'echelle_mobile' or not references.get('jour_indexation')
            or not references.get('mois_indexation')):
        return None
    base = (int(references['base_annee']), numero_trimestre(references['base_trimestre']))
    for annee in range(base[0], base[0] + 3):
        try:
            e = date(annee, int(references['mois_indexation']), int(references['jour_indexation']))
        except ValueError:
            return None
        if indice_nouveau_pour(e, references['trimestre']) > base:
            return e.isoformat()
    return None

def _refus_entier(references, serie, jusqu_au):
    if references is None:
        return M_REF_ABSENTES
    if references.get('type_indexation') != 'echelle_mobile':
        return motif_triennale(references)
    if references.get('de_plein_droit') != 1:
        return M_PAS_PLEIN_DROIT
    if references.get('unite_loyer') != 'an':
        return M_UNITE.format(unite=references.get('unite_loyer'))
    if not references.get('jour_indexation') or not references.get('mois_indexation'):
        return M_REF_ABSENTES
    jour, mois = int(references['jour_indexation']), int(references['mois_indexation'])
    for annee in range(int(references['base_annee']), jusqu_au.year + 1):
        try:
            date(annee, mois, jour)
        except ValueError:
            return M_DATE_INDEXATION.format(jour=f'{jour:02d}', mois=f'{mois:02d}')
    if references.get('trimestre') != references.get('base_trimestre'):
        return M_L112.format(t=_trimestre_lettres(numero_trimestre(references['trimestre'])),
                             tb=_trimestre_lettres(numero_trimestre(references['base_trimestre'])))
    if references.get('clause_hausse_seule') == 1:
        return M_HAUSSE_SEULE
    if plafond_du_bail(references) is False:
        return M_PLAFOND_ILLISIBLE
    base_ref = centiemes(references.get('base_valeur'))
    base_serie = None
    for ligne in serie:
        if (ligne.get('verifie') == 1 and ligne.get('indice') == references['indice']
                and ligne.get('trimestre') == references['base_trimestre']
                and ligne.get('annee') == int(references['base_annee'])):
            base_serie = ligne
    if base_serie is None or base_ref is None or centiemes(base_serie['valeur']) != base_ref:
        return M_BASE_DISCORDANTE.format(
            valeur_ref=indice_affiche(references['indice'], references.get('base_valeur')),
            valeur_serie=indice_affiche(references['indice'], base_serie['valeur']) if base_serie
            else 'absent de la série')
    return ''

def _indice_sortie(trimestre_annee, ligne):
    if ligne is None:
        return None
    return {'trimestre': ligne['trimestre'], 'annee': ligne['annee'], 'valeur': ligne['valeur'],
            'publie_le': ligne.get('publie_le')}

def calculer_chaine_commerciale(references, serie, pme, jusqu_au, identite='le preneur'):
    """Documentation retirée de la version publique."""
    refus = _refus_entier(references, serie, jusqu_au)
    if refus:
        return {'refus': refus, 'echeances': []}

    indice = references['indice']
    trimestre = references['trimestre']
    utilisables = {}
    for ligne in serie:
        if ligne.get('verifie') == 1 and ligne.get('indice') == indice and centiemes(ligne['valeur']) is not None:
            utilisables[(int(ligne['annee']), numero_trimestre(ligne['trimestre']))] = ligne

    plafond_bail = plafond_du_bail(references)
    base_annee = int(references['base_annee'])
    base = (base_annee, numero_trimestre(references['base_trimestre']))
    loyer = int(references['loyer_base'])
    premiere_refusee = None
    plafond_depasse = False
    echeances = []
    for annee in range(base_annee, jusqu_au.year + 1):
        e = date(annee, int(references['mois_indexation']), int(references['jour_indexation']))
        nouvel = indice_nouveau_pour(e, trimestre)
        if nouvel <= base:
            continue
        if e > jusqu_au:
            break
        ancien = (nouvel[0] - 1, nouvel[1])
        ligne_nouvel, ligne_ancien = utilisables.get(nouvel), utilisables.get(ancien)
        echeance = {'date_effet': e.isoformat(),
                    'indice_ancien': _indice_sortie(ancien, ligne_ancien),
                    'indice_nouveau': _indice_sortie(nouvel, ligne_nouvel),
                    'facteur': None, 'plafonne': False, 'loyer_avant': None, 'loyer_apres': None,
                    'terme_mensuel': None, 'ecart_arrondi_annuel': None, 'publication_tardive': None,
                    'statut': 'refusee', 'motif': ''}
        echeances.append(echeance)
        if premiere_refusee is not None:
            echeance['motif'] = M_DEPEND.format(date=_jjmmaaaa(premiere_refusee))
            continue
        manquant = next(((cle, ref) for cle, ref in ((nouvel, ligne_nouvel), (ancien, ligne_ancien))
                         if ref is None), None)
        statut_pme = 'non'
        if manquant is None:
            plafond_possible = indice == 'ILC' and FENETRE_PME[0] <= nouvel <= FENETRE_PME[1]
            if plafond_possible:
                statut_pme = pme.get(e.isoformat(), {}).get('statut') or 'inconnu'
        if manquant is not None:
            cle = manquant[0]
            echeance['motif'] = M_INDICE.format(indice=indice, trimestre=_trimestre_lettres(cle[1]), annee=cle[0],
                                                date=_jjmmaaaa(e))
        elif statut_pme not in ('oui', 'non'):
            echeance['motif'] = M_PME.format(identite=identite, date=_jjmmaaaa(e))
        else:
            n, a = centiemes(ligne_nouvel['valeur']), centiemes(ligne_ancien['valeur'])
            plafond = plafond_possible and statut_pme == 'oui'
            loyer_apres = etape_loyer(loyer, n, a, plafond)
            if plafond_bail is not None and depasse_le_plafond(loyer, loyer_apres, plafond_bail):
                hausse = _hausse_affichee(loyer, loyer_apres, plafond_bail)
                echeance['motif'] = M_PLAFOND_DEPASSE.format(hausse=str(hausse).replace('.', ','), date=_jjmmaaaa(e),
                                                             plafond=_pourcentage(plafond_bail))
                premiere_refusee, plafond_depasse = e, True
                continue
            terme = terme_mensuel(loyer_apres)
            publie = ligne_nouvel.get('publie_le')
            echeance.update({
                'facteur': str((Decimal(n) / Decimal(a)).quantize(Decimal('0.000001'))),
                'plafonne': bool(plafond and n * 1000 > a * 1035),
                'loyer_avant': loyer, 'loyer_apres': loyer_apres, 'terme_mensuel': terme,
                'ecart_arrondi_annuel': 12 * terme - loyer_apres,
                'publication_tardive': None if not publie else date.fromisoformat(publie) > e,
                'statut': 'calculee', 'motif': ''})
            loyer = loyer_apres
            continue
        premiere_refusee = e
    note_plafond = ''
    if plafond_bail is not None and not plafond_depasse and any(x['statut'] == 'calculee' for x in echeances):
        note_plafond = M_PLAFOND_VERIFIE.format(plafond=_pourcentage(plafond_bail))
    return {'refus': '', 'echeances': echeances, 'note_plafond': note_plafond}
