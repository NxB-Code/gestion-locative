"""Documentation retirée de la version publique."""
import logging
from datetime import date

from db.core import get_db_context
from db.declarations_deposees import date_fr, deposees_pour
from db.fiscal.moteur_ir import resultat_ir
from db.formes_juridiques import entite_depose_2072
from db.plancher import annee_plancher
from helpers import montant_fr

logger = logging.getLogger(__name__)

def depot_de_l_annee(conn, id_societe, annee, depose_une_2072):
    """Documentation retirée de la version publique."""
    nature = '2072' if depose_une_2072 else '2044'
    depots = deposees_pour(conn, id_societe, nature, f'{annee:04d}-01-01', f'{annee:04d}-12-31')
    return {'nature': nature, 'date_depot': depots[0]['date_depot']} if depots else None

def _annee_de(iso):
    """Documentation retirée de la version publique."""
    texte = (iso or '').strip()
    return int(texte[:4]) if len(texte) >= 4 and texte[:4].isdigit() else None

def annees_touchees(date_debut, date_fin, plancher, aujourdhui):
    """Documentation retirée de la version publique."""
    premiere = _annee_de(date_debut)
    if premiere is None:
        return []
    derniere = _annee_de(date_fin) if (date_fin or '').strip() else aujourdhui.year
    if derniere is None:
        return []
    return list(range(max(premiere, plancher), min(derniere, aujourdhui.year) + 1))

def _revenu_net(id_societe, annee):
    return int(resultat_ir(id_societe, annee)['lignes']['261'])

def instantane(id_bien, date_debut, date_fin):
    """Documentation retirée de la version publique."""
    vide = {'id_societe': None, 'annees': {}}
    try:
        with get_db_context() as conn:
            ligne = conn.execute(
                "SELECT b.id_societe, s.regime_fiscal, s.forme_juridique FROM biens b "
                "LEFT JOIN societes s ON s.id_societe = b.id_societe WHERE b.id_bien = ?", (id_bien,)).fetchone()
            if not ligne or not ligne[0] or str(ligne[1] or '').strip() != 'IR':
                return vide
            id_societe = ligne[0]
            annees = {}
            for annee in annees_touchees(date_debut, date_fin, annee_plancher(conn), date.today()):
                depot = depot_de_l_annee(conn, id_societe, annee, entite_depose_2072(ligne[1], ligne[2]))
                if depot:
                    annees[(annee, depot['nature'])] = {'depot': depot['date_depot'], 'avant': None}
        for (annee, nature), photo in annees.items():
            photo['avant'] = _revenu_net(id_societe, annee)
        return {'id_societe': id_societe, 'annees': annees}
    except Exception:
        logger.error("Écart d'une année déposée : calcul d'avant le geste impossible (bien %s)", id_bien, exc_info=True)
        return vide

def instantane_societe(id_societe, annees):
    """Documentation retirée de la version publique."""
    vide = {'id_societe': None, 'annees': {}}
    try:
        if not id_societe:
            return vide
        with get_db_context() as conn:
            ligne = conn.execute(
                "SELECT regime_fiscal, forme_juridique FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
            if not ligne or str(ligne[0] or '').strip() != 'IR':
                return vide
            photos = {}
            plancher = annee_plancher(conn)
            for annee in sorted({a for a in annees if a is not None}):
                if annee < plancher or annee > date.today().year:
                    continue
                depot = depot_de_l_annee(conn, id_societe, annee, entite_depose_2072(ligne[0], ligne[1]))
                if depot:
                    photos[(annee, depot['nature'])] = {'depot': depot['date_depot'], 'avant': None}
        for (annee, nature), photo in photos.items():
            photo['avant'] = _revenu_net(id_societe, annee)
        return {'id_societe': id_societe, 'annees': photos}
    except Exception:
        logger.error("Écart d'une année déposée : calcul d'avant le geste impossible (société %s)", id_societe, exc_info=True)
        return vide

def messages(photo):
    """Documentation retirée de la version publique."""
    sortie = []
    try:
        for (annee, nature), avant in sorted(photo['annees'].items()):
            apres = _revenu_net(photo['id_societe'], annee)
            if apres == avant['avant']:
                continue
            sortie.append(
                f"La {nature} de {annee} (déposée le {date_fr(avant['depot'])}) change : revenu net "
                f"{montant_fr(avant['avant'])} → {montant_fr(apres)} (écart {montant_fr(apres - avant['avant'])}). "
                "Rien n'est envoyé.")
    except Exception:
        logger.error("Écart d'une année déposée : calcul d'après le geste impossible (société %s)", photo.get('id_societe'),
                     exc_info=True)
    return sortie
