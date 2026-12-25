"""Documentation retirée de la version publique."""
from flask import url_for
from datetime import date

def contexte_global(titre, *, portee='Tout le patrimoine', periode=None, retour_url=None, retour_libelle='Paramètres et suivi'):
    contexte = {'chemin': [portee], 'titre': titre,
                'retour_url': retour_url or url_for('parametres.parametres_hub'),
                'retour_libelle': retour_libelle}
    if periode:
        contexte['periode'] = periode
    return contexte

def portee_filtree(id_societe='', id_bien='', societes=(), biens=()):
    """Documentation retirée de la version publique."""
    if id_bien:
        bien = next((b for b in biens if b.get('id_bien') == id_bien), None)
        return (bien.get('adresse') or bien.get('id_bien')) if bien else 'Filtre bien sans correspondance'
    if id_societe:
        societe = next((s for s in societes if s.get('id_societe') == id_societe), None)
        return (societe.get('nom') or societe.get('nom_societe') or societe.get('id_societe')) if societe else 'Filtre société sans correspondance'
    return 'Tout le patrimoine'

def periode_dates(debut='', fin=''):
    def afficher(valeur, defaut):
        if not valeur:
            return defaut
        try:
            return date.fromisoformat(valeur).strftime('%d/%m/%Y')
        except ValueError:
            return None
    debut_affiche, fin_affiche = afficher(debut, 'début'), afficher(fin, 'présent')
    if debut_affiche is None or fin_affiche is None:
        return 'Période : date non reconnue'
    return 'Du ' + debut_affiche + ' au ' + fin_affiche
