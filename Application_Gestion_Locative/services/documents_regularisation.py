"""Documentation retirée de la version publique."""
from datetime import date

from db.avis_mentions import champs_manquants
from db.core import fetchone
from db.deduction_loi import est_logement
from db.loyers import (_sejours_de_l_annee, calculer_charges_reelles, dernier_jour_du_sorti, get_regularisation,
                       get_regularisation_lignes, periode_du_sorti)
from db.quittances_presentation import forme_est_nom_propre
from helpers import montant_fr
from services.annees_regularisation import loyers_a_creer
from services.mention_decompte import PHRASE_TVA_ILLISIBLE, loi_89_s_applique_au_locataire, refus_tva_du_locataire

_SOURCES_REDUITES = ('depenses', 'teom')
_SOURCE_SYNDIC = 'ventilation'
REPARTITION_SYNDIC = "Décompte du syndic"

TITRE_A_CORRIGER = "Décompte à corriger avant remise"
TITRE_A_COMPLETER = "Décompte à compléter avant remise"
TITRE_HORS_LOGICIEL = "Décompte à établir hors du logiciel pour l'instant"
TITRE_NON_ETABLI = "Décompte non établi"

def _lire_date(texte):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(texte) if texte else None
    except (ValueError, TypeError):
        return None

def _enumerer(elements):
    """Documentation retirée de la version publique."""
    if len(elements) <= 1:
        return "".join(elements)
    return f"{', '.join(elements[:-1])} et {elements[-1]}"

def sejours_dans_l_annee(id_locataire, annee, fin=None):
    """Documentation retirée de la version publique."""
    debut_annee, fin_annee = date(annee, 1, 1), date(annee, 12, 31)
    loc = fetchone("SELECT date_entree_bail, statut_locataire FROM locataires WHERE id_locataire = ?",
                   (id_locataire,))
    if not loc:
        return None
    date_entree = _lire_date(loc.get('date_entree_bail'))
    est_sorti = loc.get('statut_locataire') == 'Sorti'

    date_sortie = (fin or dernier_jour_du_sorti(id_locataire)) if est_sorti else None
    if est_sorti and date_sortie is None:
        return None

    sejours = _sejours_de_l_annee(id_locataire, date_entree, date_sortie, debut_annee, fin_annee, est_sorti)
    if sejours is not None:
        return sejours
    if date_entree is None:
        return None
    debut = max(debut_annee, date_entree)
    fin = min(fin_annee, date_sortie) if date_sortie else fin_annee
    return [(debut, fin)] if debut <= fin else []

def texte_periode(sejours, annee):
    """Documentation retirée de la version publique."""
    if sejours is None:
        return f"Année {annee}"
    return _enumerer([f"du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}" for debut, fin in sejours])

def _pourcent(fraction):
    return f"{fraction * 100:.2f}".replace('.', ',') + "\u00a0%"

def explications_reduction(reg, logement, periode_imprimee=True):
    """Documentation retirée de la version publique."""
    if reg.get('detail_source') == 'live':
        sources = {ligne.get('source') for ligne in reg.get('detail_postes') or []}
        if not sources.intersection(_SOURCES_REDUITES):
            return []
        hors_syndic = _SOURCE_SYNDIC in sources
    elif reg.get('detail_source') == 'lignes' and reg.get('teom_affichee'):
        hors_syndic = True
    else:
        return []
    phrases = []
    prorata, quote_part = reg.get('prorata'), reg.get('quote_part')
    if prorata is not None and prorata < 1:
        if hors_syndic:
            sujet = "Les charges qui ne viennent pas du décompte du syndic"
        else:
            sujet = f"Les charges du {'logement' if logement else 'local'}"
        quand = "pour cette période" if periode_imprimee else "au prorata de votre présence dans l'année"
        phrases.append(f"{sujet} sont comptées {quand} : {_pourcent(prorata)}.")
    if quote_part is not None and quote_part < 1:

        lesquelles = " qui ne viennent pas du décompte du syndic" if hors_syndic else ""
        phrases.append(f"Votre part des charges{lesquelles} : {_pourcent(quote_part)}.")
    return phrases

def lignes_du_tableau(reg, lignes_enregistrees, periode_imprimee=True):
    """Documentation retirée de la version publique."""
    if reg.get('detail_source') not in ('live', 'lignes'):
        return []

    postes = [lg for lg in lignes_enregistrees if lg['recuperable'] is None or int(lg['recuperable']) == 1]
    prorata, quote_part = reg.get('prorata'), reg.get('quote_part')
    reduit = ", période couverte" if periode_imprimee else ", prorata de présence"
    periode = reduit if prorata is not None and prorata < 1 else ""
    entiere = quote_part is None or quote_part >= 1
    part = "En totalité" if entiere else f"Votre part : {_pourcent(quote_part)}"
    part_teom = "" if entiere else f", votre part : {_pourcent(quote_part)}"
    tableau, rang = [], 0
    for detail in reg.get('detail_postes') or []:

        source = detail.get('source') or (_SOURCE_SYNDIC if rang < len(postes) else 'teom')
        ligne = {'nom': detail['categorie'], 'categorie_parente': '', 'notes': '', 'part': detail['montant'],
                 'avant': detail.get('montant_total', detail.get('montant_syndic'))}
        if source == _SOURCE_SYNDIC:
            saisie = postes[rang] if rang < len(postes) else {}
            rang += 1
            ligne.update(categorie_parente=saisie.get('poste_parent') or '', notes=saisie.get('notes') or '',
                         repartition=REPARTITION_SYNDIC)
        elif source == 'teom':
            cle = reg['teom']['cle_txt']
            ligne.update(nom=f"TEOM de l'avis de taxe foncière (TEOM : part du local {cle})",
                         repartition=f"Part du local : {cle}{part_teom}{periode}")
        else:
            ligne['repartition'] = part + periode
        tableau.append(ligne)
    return tableau

def _calcul_du_jour(reg):
    """Documentation retirée de la version publique."""
    return calculer_charges_reelles(reg['id_locataire'], reg['annee'], cle_teom_pdm=reg.get('cle_teom_pdm'),
                                    fin=reg.get('fin_du_dossier'))

def _detail_manquant(reg, loc):
    """Documentation retirée de la version publique."""
    if not loi_89_s_applique_au_locataire(loc):
        return False
    if int(reg.get('charges_reelles') or 0) == 0:
        return _calcul_du_jour(reg)['total'] != 0
    return not reg.get('detail_source')

def page_de_remplacement(reg, loc):
    """Documentation retirée de la version publique."""
    if _lire_date(reg.get('date_envoi_decompte')) and not reg.get('points_bloquants'):
        return None

    phrase_tva, ecrans = refus_tva_du_locataire(loc)
    if phrase_tva:
        if ecrans:
            cible, libelle = f"/biens/{loc['id_bien_affecte']}/modifier", "Ouvrir la fiche du bien"
        else:
            cible, libelle = "/regularisation", "Revenir aux régularisations"
        titre = TITRE_NON_ETABLI if phrase_tva == PHRASE_TVA_ILLISIBLE else TITRE_HORS_LOGICIEL
        return {'repere': 'decompte-hors-logiciel', 'titre': titre, 'texte': phrase_tva,
                'points': [], 'invite': "", 'lien': cible, 'libelle_lien': libelle}
    lien = f"/regularisation/ajouter?locataire={reg['id_locataire']}&annee={reg['annee']}"
    if reg.get('points_bloquants'):
        return {'repere': 'decompte-a-corriger', 'titre': TITRE_A_CORRIGER,
                'texte': "Ce décompte comporte un point bloquant : aucun total n'est remis au locataire tant qu'il "
                         "subsiste.",
                'points': [p['message'] for p in reg['points_bloquants']],
                'invite': "Corrigez la régularisation : ", 'lien': lien, 'libelle_lien': "ouvrir le formulaire"}
    manque = loyers_a_creer(reg['id_locataire'], reg['annee'])
    if manque and reg.get('charges_appelees_modifiee_manuellement') != 1:
        return {'repere': 'decompte-loyers-a-creer', 'titre': TITRE_A_COMPLETER, 'texte': manque, 'points': [], 'invite': "",
                'lien': f"/locataires/{reg['id_locataire']}/sortie/bilan#mois_sans_loyer", 'libelle_lien': "Ouvrir le bilan de sortie"}
    if _detail_manquant(reg, loc):
        total = montant_fr(reg['charges_reelles'])
        calcul = _calcul_du_jour(reg)
        doit = "Un décompte remis au locataire doit montrer chaque charge."
        if not get_regularisation_lignes(reg['id_reg']) and not calcul['detail']:
            texte = f"Le total enregistré est de {total}. Aucun poste n'est saisi. {doit} Complétez les postes dans la fiche."
        else:
            texte = (f"Le total enregistré est de {total}, mais le détail des charges donne aujourd'hui "
                     f"{montant_fr(calcul['total'])}. {doit} Ouvrez la fiche et enregistrez-la de nouveau.")
        return {'repere': 'decompte-a-completer', 'titre': TITRE_A_COMPLETER, 'texte': texte,
                'points': [], 'invite': "", 'lien': lien, 'libelle_lien': "Ouvrir la fiche"}
    return None

def avertissement_deja_remis(reg, loc):
    """Documentation retirée de la version publique."""
    envoi = _lire_date(reg.get('date_envoi_decompte'))
    if not envoi:
        return None
    if reg.get('points_bloquants'):
        return f"Ce décompte ne peut pas sortir, même avec sa date d'envoi. {' '.join(p['message'] for p in reg['points_bloquants'])}"
    motifs = []
    phrase_tva, ecrans = refus_tva_du_locataire(loc)
    if phrase_tva == PHRASE_TVA_ILLISIBLE:
        motifs.append("La TVA de ce bail n'a pas pu être lue.")
    elif phrase_tva:
        debut = "La TVA de ce bien n'est pas renseignée" if ecrans else "Ce bail est soumis à la TVA"
        motifs.append(f"{debut}, et le document n'en porte aucune.")
    if _detail_manquant(reg, loc):
        motifs.append("Le détail enregistré ne donne pas son total.")
    fin = reg.get('fin_du_dossier')
    jour = dernier_jour_du_sorti(reg['id_locataire']) if fin else None
    if jour and fin > jour:
        motifs.append(f"Il compte les charges jusqu'au {fin:%d/%m/%Y} ; le locataire ne les doit plus que jusqu'au {jour:%d/%m/%Y}.")
    if not motifs:
        return None
    return f"Ce décompte a déjà été remis le {envoi:%d/%m/%Y} : il reste imprimable. {' '.join(motifs)}"

def alertes_d_ecran(reg, loc):
    """Documentation retirée de la version publique."""
    phrases = []
    if _lire_date(reg.get('date_envoi_decompte')):
        complet = get_regularisation(reg['id_reg'])
        if complet:
            phrases.append(avertissement_deja_remis(complet, loc))
    id_societe = (loc or {}).get('id_societe')
    if id_societe:
        phrases.append(phrase_societe_incomplete(
            fetchone("SELECT * FROM societes WHERE id_societe = ?", (id_societe,))))
    return [phrase for phrase in phrases if phrase]

def champs_societe_manquants(societe):
    """Documentation retirée de la version publique."""
    if not societe or forme_est_nom_propre(societe.get('forme_juridique')):
        return []
    manquants, _bail = champs_manquants(societe)
    return [libelle for libelle in manquants if libelle not in ('son SIREN', 'son numéro de TVA')]

def phrase_societe_incomplete(societe):
    """Documentation retirée de la version publique."""
    manquants = champs_societe_manquants(societe)
    return f"Fiche de la société incomplète : il manque {_enumerer(manquants)}." if manquants else None

def contexte_documents(reg, loc):
    """Documentation retirée de la version publique."""
    annee = int(reg['annee'])
    fin = reg.get('fin_du_dossier')
    sejours = sejours_dans_l_annee(reg['id_locataire'], annee, fin)
    jours_annee = (date(annee, 12, 31) - date(annee, 1, 1)).days + 1
    jours = sum((fin - debut).days + 1 for debut, fin in sejours) if sejours else 0
    postes = get_regularisation_lignes(reg['id_reg'])
    return {

        'montant_global': not postes and not _calcul_du_jour(reg)['detail'],
        'periode_couverte': texte_periode(sejours, annee),
        'phrase_depart': periode_du_sorti(reg['id_locataire'], annee, fin)[1],
        'periode_incomplete': bool(sejours) and jours < jours_annee,
        'jours_occupation': jours,
        'jours_annee': jours_annee,
        'explications_reduction': explications_reduction(reg, est_logement((loc or {}).get('type_lot')), bool(sejours)),
        'tableau': lignes_du_tableau(reg, postes, bool(sejours)),
        'remplacement': page_de_remplacement(reg, loc),
    }
