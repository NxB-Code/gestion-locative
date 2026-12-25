"""Documentation retirée de la version publique."""
import calendar

from db.core import get_db_context
from db.tva_periodicite import redevable_au_referentiel
from services.refus_metier import RefusMetier

EXIGIBILITE_ENCAISSEMENTS = 'encaissements'
EXIGIBILITE_DEBITS = 'debits'
EXIGIBILITES_TVA = (EXIGIBILITE_ENCAISSEMENTS, EXIGIBILITE_DEBITS)
EXIGIBILITE_A_RENSEIGNER = ''
_CLE_PARAMETRE = 'tva_exigibilite'
LIBELLES_EXIGIBILITE = {'encaissements': 'sur les encaissements', 'debits': 'sur les débits (option)'}

MSG_REFUS = ("Exigibilité de la TVA inconnue : choisissez « sur les encaissements », « sur les débits » "
             "ou « à renseigner ».")

def exigibilite_tva(id_societe, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    sql = "SELECT valeur FROM parametres WHERE cle = ? AND id_societe = ?"
    params = (_CLE_PARAMETRE, str(id_societe))
    if conn is not None:
        ligne = conn.execute(sql, params).fetchone()
    else:
        with get_db_context() as ouverte:
            ligne = ouverte.execute(sql, params).fetchone()
    if not ligne:
        return None
    valeur = str(ligne[0] or '').strip().lower()
    return valeur if valeur in EXIGIBILITES_TVA else None

def valider_exigibilite_tva(valeur):
    """Documentation retirée de la version publique."""
    normalisee = str(valeur if valeur is not None else '').strip().lower()
    if normalisee != EXIGIBILITE_A_RENSEIGNER and normalisee not in EXIGIBILITES_TVA:
        raise RefusMetier(MSG_REFUS)
    return normalisee

def ecrire_exigibilite_tva(id_societe, valeur, conn=None):
    """Documentation retirée de la version publique."""
    if not id_societe or not str(id_societe).strip():
        raise ValueError("Société à indiquer pour enregistrer l'exigibilité de la TVA.")
    normalisee = valider_exigibilite_tva(valeur)
    sql = "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)"
    params = (_CLE_PARAMETRE, normalisee, str(id_societe))
    if conn is not None:
        conn.execute(sql, params)
    else:
        with get_db_context(commit=True) as ouverte:
            ouverte.execute(sql, params)
    return normalisee

def societe_concernee_tva(societe, conn=None):
    """Documentation retirée de la version publique."""
    return bool(societe['assujetti_tva']) or redevable_au_referentiel(societe['id_societe'], conn)

def variantes_a_montrer(exigibilite):
    """Documentation retirée de la version publique."""
    if exigibilite == EXIGIBILITE_ENCAISSEMENTS:
        return (EXIGIBILITE_ENCAISSEMENTS,)
    if exigibilite == EXIGIBILITE_DEBITS:
        return (EXIGIBILITE_DEBITS,)
    return (EXIGIBILITE_ENCAISSEMENTS, EXIGIBILITE_DEBITS)

def bornes_periode(libelle):
    """Documentation retirée de la version publique."""
    texte = str(libelle or '')
    try:
        annee = int(texte[:4])
        if len(texte) == 7 and texte[4] == '-' and texte[5] == 'T' and texte[6] in '1234':
            premier = (int(texte[6]) - 1) * 3 + 1
            dernier = premier + 2
        elif len(texte) == 7 and texte[4] == '-':
            premier = dernier = int(texte[5:7])
            if not 1 <= premier <= 12:
                return None
        else:
            return None
    except ValueError:
        return None
    fin_jour = calendar.monthrange(annee, dernier)[1]
    return f"{annee:04d}-{premier:02d}-01", f"{annee:04d}-{dernier:02d}-{fin_jour:02d}"

def _libelles_de_la_granularite(annee, granularite):
    """Documentation retirée de la version publique."""
    if granularite == 'mois':
        return [f"{int(annee):04d}-{m:02d}" for m in range(1, 13)]
    if granularite == 'trimestre':
        return [f"{int(annee):04d}-T{t}" for t in range(1, 5)]
    return []

def ca3_deposee_centimes(ca3):
    """Documentation retirée de la version publique."""
    return (ca3['tva_collectee_euros'] - (ca3.get('l15_euros') or 0) - (ca3.get('l5b_euros') or 0)) * 100

def reserve_ca3(ca3):
    """Documentation retirée de la version publique."""
    return ca3.get('l15_euros') is None or ca3.get('l5b_euros') is None

def _couverte_par_une_ca3_plus_large(libelle, ca3_vigueur):
    """Documentation retirée de la version publique."""
    bornes = bornes_periode(libelle)
    if bornes is None:
        return False
    debut, fin = bornes
    return any(c['periode_debut'] <= debut and fin <= c['periode_fin']
               and (c['periode_debut'], c['periode_fin']) != bornes for c in ca3_vigueur)

def ecarts_avec_ca3(periodes, ca3_vigueur, granularite=None, annee=None):
    """Documentation retirée de la version publique."""
    from services import controle_tva as ct
    par_bornes = {(c['periode_debut'], c['periode_fin']): c for c in ca3_vigueur}
    lignes = {p['periode']: {'periode': p['periode'], 'loyers_ht': p.get('loyers_ht', 0), 'tva': p['tva']}
              for p in periodes}

    for p in periodes:
        if p.get('mois_hors_exercice'):
            lignes[p['periode']]['mois_hors_exercice'] = list(p['mois_hors_exercice'])
        if p.get('bien_a_renseigner'):
            lignes[p['periode']]['bien_a_renseigner'] = True
    for libelle in _libelles_de_la_granularite(annee, granularite) if granularite and annee else []:
        if libelle not in lignes and bornes_periode(libelle) in par_bornes:
            lignes[libelle] = {'periode': libelle, 'loyers_ht': 0, 'tva': 0}
    sortie = []
    for libelle in sorted(lignes):
        ligne = lignes[libelle]
        if ligne.get('bien_a_renseigner'):
            sortie.append({**ligne, 'deposee': None, 'ecart': None, 'etat': 'total_incomplet', 'reserve': False, 'couverte': False})
            continue
        if ligne.get('mois_hors_exercice'):
            sortie.append({**ligne, 'deposee': None, 'ecart': None, 'etat': 'trimestre_incomplet', 'reserve': False,
                           'couverte': False})
            continue
        ca3 = par_bornes.get(bornes_periode(libelle))
        if ca3 is None or ca3.get('tva_collectee_euros') is None:
            sortie.append({**ligne, 'deposee': None, 'ecart': None, 'etat': 'sans_ca3', 'reserve': False,
                           'couverte': _couverte_par_une_ca3_plus_large(libelle, ca3_vigueur)})
            continue
        deposee = ca3_deposee_centimes(ca3)
        ecart = ligne['tva'] - deposee
        if ecart == 0:
            etat = 'egal'
        elif ct.ecart_est_arrondi(ecart, 1):
            etat = 'arrondi'
        else:
            etat = 'ecart'
        sortie.append({**ligne, 'deposee': deposee, 'ecart': ecart, 'etat': etat, 'reserve': reserve_ca3(ca3),
                       'couverte': False})
    return sortie

def ecarts_ca3_de_la_societe(conn, id_societe, periodes, granularite=None, annee=None):
    """Documentation retirée de la version publique."""
    from db import ca3_deposees
    from services import controle_tva as ct
    return ecarts_avec_ca3(periodes, ct.ca3_en_vigueur(ca3_deposees.ca3_de(conn, id_societe)), granularite, annee)
