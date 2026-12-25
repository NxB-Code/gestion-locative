"""Documentation retirée de la version publique."""
import re
from datetime import date

from db.biens_prets_gratuits import usage_est_logement
from db.plancher import date_plancher

_RE_ISO = re.compile(r'\d{4}-\d{2}-\d{2}')

SOURCE_BAIL = 'bail'
SOURCE_ENTREE = 'entree'
SOURCE_LOYER = 'loyer'

_ORDRE_SOURCES = (SOURCE_BAIL, SOURCE_ENTREE, SOURCE_LOYER)
LIBELLE_SOURCE = {
    SOURCE_BAIL: 'bail',
    SOURCE_ENTREE: 'entrée du locataire',
    SOURCE_LOYER: 'premier loyer appelé',
}

TYPES_LOT_LOGEMENT = ('Appartement', 'Maison', 'Studio')

def est_logement_candidat(usage_bien, type_lot):
    """Documentation retirée de la version publique."""
    if not usage_est_logement(usage_bien):
        return False
    if (usage_bien or '').strip():
        return True
    type_lot = (type_lot or '').strip()
    return not type_lot or type_lot in TYPES_LOT_LOGEMENT

class DateInvalide(ValueError):
    """Documentation retirée de la version publique."""

def date_iso_lisible(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte or '').strip()[:10]
    if not _RE_ISO.fullmatch(brut):
        return None
    try:
        date.fromisoformat(brut)
    except ValueError:
        return None
    return brut

def jjmmaaaa(iso):
    """Documentation retirée de la version publique."""
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if _RE_ISO.fullmatch(iso or '') else (iso or '')

def etat_mise_en_location(conn, ids_biens):
    """Documentation retirée de la version publique."""
    ids = [i for i in dict.fromkeys(ids_biens or []) if i]
    if not ids:
        return {}
    marques = ','.join('?' * len(ids))
    plancher = date_plancher(conn)
    etats = {}
    for r in conn.execute(
            f"SELECT id_bien, date_acquisition, destine_location_depuis FROM biens WHERE id_bien IN ({marques})", ids):
        acquisition = date_iso_lisible(r['date_acquisition'])
        etats[r['id_bien']] = {
            'premiere': None, 'source': None,
            'historique_complet': bool(acquisition and acquisition >= plancher),
            'destine_depuis': date_iso_lisible(r['destine_location_depuis']) or '',
        }
    candidates = {i: [] for i in etats}
    for r in conn.execute(
            f"SELECT id_bien_affecte AS id_bien, date_entree_bail AS d FROM locataires "
            f"WHERE COALESCE(archive, 0) = 0 AND id_bien_affecte IN ({marques})", ids):
        jour = date_iso_lisible(r['d'])
        if jour and r['id_bien'] in candidates:
            candidates[r['id_bien']].append((jour, _ORDRE_SOURCES.index(SOURCE_ENTREE)))
    for r in conn.execute(
            f"SELECT l.id_bien_affecte AS id_bien, b.date_debut AS d FROM baux b "
            f"JOIN locataires l ON l.id_locataire = b.id_locataire WHERE l.id_bien_affecte IN ({marques})", ids):
        jour = date_iso_lisible(r['d'])
        if jour and r['id_bien'] in candidates:
            candidates[r['id_bien']].append((jour, _ORDRE_SOURCES.index(SOURCE_BAIL)))
    for r in conn.execute(
            f"SELECT l.id_bien_affecte AS id_bien, f.mois_facturation AS d FROM flux_financiers f "
            f"JOIN locataires l ON l.id_locataire = f.id_locataire "
            f"WHERE COALESCE(f.archive, 0) = 0 AND COALESCE(f.loyer_hc_appele, 0) > 0 "
            f"AND COALESCE(f.mois_facturation, '') <> '' AND l.id_bien_affecte IN ({marques})", ids):
        jour = date_iso_lisible(str(r['d'] or '').strip()[:7] + '-01')
        if jour and r['id_bien'] in candidates:
            candidates[r['id_bien']].append((jour, _ORDRE_SOURCES.index(SOURCE_LOYER)))
    for id_bien, liste in candidates.items():
        if liste:
            jour, rang = min(liste)
            etats[id_bien]['premiere'] = jour
            etats[id_bien]['source'] = _ORDRE_SOURCES[rang]
    return etats

def candidats_diligences(etats, annee):
    """Documentation retirée de la version publique."""
    debut = f"{int(annee):04d}-01-01"
    return {id_bien: etat for id_bien, etat in etats.items()
            if etat['historique_complet'] and (etat['premiere'] is None or etat['premiere'] > debut)}

def lire_destine_du_formulaire(texte, aujourdhui=None):
    """Documentation retirée de la version publique."""
    brut = (texte or '').strip()
    if not brut:
        return ''
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', brut)
    iso = date_iso_lisible(f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else brut)
    if iso is None or len(brut) != 10:
        raise DateInvalide("Date illisible : saisissez une date réelle (jour/mois/année).")
    if iso > (aujourdhui or date.today()).isoformat():
        raise DateInvalide("Cette date est dans le futur : indiquez la date de votre première preuve de l'intention de louer.")
    return iso

def enregistrer_destine_location(conn, id_bien, iso):
    """Documentation retirée de la version publique."""
    curseur = conn.execute("UPDATE biens SET destine_location_depuis = ? WHERE id_bien = ?", (iso or '', id_bien))
    return curseur.rowcount > 0
