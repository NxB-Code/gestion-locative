"""Documentation retirée de la version publique."""
import logging
from datetime import date

from db import balance_importee as bi
from db import faits_cloture as fc
from db.core import fetchone
from db.fiscal.copro_n1 import reintegration_copro_existe
from db.fiscal.moteur_ir import resultat_ir
from db.fiscal_preparation import regime_effectif
from db.plancher import annee_plancher, libelle_plancher

logger = logging.getLogger(__name__)

CODE_POINT_COPRO_N1 = 'copro_n1_inconnue'

def famille_cloture(conn, id_societe):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    if ligne is None:
        return 'autre'
    regime = regime_effectif(dict(ligne)).strip().upper()
    if regime == 'IS' or regime.endswith('-IS'):
        return 'IS'
    if bi.sans_partie_double(conn, id_societe) and (regime == 'IR' or regime.endswith('-IR')):
        return 'IR'
    if ('BIC' in regime or 'LMNP' in regime) and not regime.startswith('MICRO'):
        return 'BIC'
    return 'autre'

def _date_lisible(texte):
    brut = str(texte or '')
    if len(brut) != 10:
        return False
    try:
        date.fromisoformat(brut)
    except ValueError:
        return False
    return True

def lire_emprunts(conn, id_societe):
    """Documentation retirée de la version publique."""
    sortie = []
    emprunts = conn.execute("SELECT id_emprunt, libelle FROM emprunts WHERE id_societe = ? ORDER BY libelle, id_emprunt",
                            (id_societe,)).fetchall()
    for emprunt in emprunts:
        echeances = conn.execute("SELECT date_echeance, capital, interets FROM emprunt_echeances WHERE id_emprunt = ? "
                                 "ORDER BY date_echeance", (emprunt['id_emprunt'],)).fetchall()
        lues = [(e['date_echeance'], e['capital'], e['interets']) for e in echeances]
        sortie.append({'libelle': emprunt['libelle'], 'illisible': not all(_date_lisible(e[0]) for e in lues), 'echeances': lues})
    return sortie

def lire_balance(conn, id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    entete = bi.balance_courante(conn, id_societe, id_exercice, 'cloture')
    if entete is None:
        return None
    return {'source': entete['source'], 'soldes': [(ligne.compte, ligne.solde) for ligne in bi.lignes_de(conn, entete['id'])]}

def ecran_2072_accepte(id_societe, annee):
    """Documentation retirée de la version publique."""
    societe = fetchone("SELECT regime_fiscal FROM societes WHERE id_societe = ?", (id_societe,))
    return bool(societe) and (societe['regime_fiscal'] or '').strip() == 'IR' and annee >= annee_plancher()

def lire_copro(id_societe, date_cloture):
    """Documentation retirée de la version publique."""
    annee = int(str(date_cloture)[:4])
    if not reintegration_copro_existe(id_societe, annee) and annee < annee_plancher():
        return {'montant_centimes': 0, 'lien': 'aucun',
                'message': ("exercice antérieur au démarrage des données du logiciel (%s) : la réintégration de %d n'y est pas tenue ; "
                            "montant à établir hors du logiciel, aucun montant supposé" % (libelle_plancher(), annee))}
    if not reintegration_copro_existe(id_societe, annee) and not ecran_2072_accepte(id_societe, annee):
        return {'montant_centimes': 0, 'lien': 'fiche_societe',
                'message': ("Aucune réintégration saisie pour %d, et l'écran de la 2072 ne s'ouvre que pour le régime fiscal « IR » : "
                            "renseignez le régime fiscal de la société sur sa fiche. Aucun montant n'est supposé ici (0,00 € n'est "
                            "pas une réponse)." % annee)}

    try:
        calcul = resultat_ir(id_societe, annee)
        montant = int(calcul['lignes']['230'])
        points = [a for a in calcul['temoins']['alertes_provisoires'] if a.get('code') == CODE_POINT_COPRO_N1]
    except Exception:

        logger.error("Liste de clôture : calcul IR de %s/%s indisponible, provisions de copropriété non chiffrées", id_societe, annee,
                     exc_info=True)
        return {'montant_centimes': 0, 'lien': 'aucun',
                'message': ("Le calcul des revenus fonciers de %d n'a pas pu être fait : provisions de copropriété à réintégrer non "
                            "chiffrées, aucun montant n'est supposé ici (0,00 € n'est pas une réponse)." % annee)}
    message = points[0]['message'] if points else None
    if message is None and not reintegration_copro_existe(id_societe, annee):

        message = ("Aucune réintégration saisie pour %d : l'écran de la 2072 propose un montant à valider, aucun montant n'est "
                   "supposé ici (0,00 € n'est pas une réponse)." % annee)
    return {'montant_centimes': montant, 'message': message}

def construire_donnees(conn, id_societe, exercice, famille):
    """Documentation retirée de la version publique."""
    donnees = {'balance': lire_balance(conn, id_societe, exercice['id_exercice']), 'faits': fc.lire_faits(conn, id_societe),
               'emprunts': [], 'copro': {}}
    if famille in ('IS', 'BIC', 'IR'):
        donnees['emprunts'] = lire_emprunts(conn, id_societe)
    if famille == 'IR':
        donnees['copro'] = lire_copro(id_societe, exercice['date_fin'])
    return donnees
