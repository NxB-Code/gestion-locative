"""Documentation retirée de la version publique."""
from datetime import date

from db.biens_prets_gratuits import fusionner_intervalles, lister_prets_du_bien
from db.core import fetchall, fetchone, get_db_context
from db.operations import date_depart_fiscale

SANS_FIN = date(9999, 12, 30)

def _date(texte):
    try:
        return date.fromisoformat(str(texte or '').strip()[:10])
    except ValueError:
        return None

def _jj(jour):
    return jour.strftime('%d/%m/%Y')

def _message(nom, debut, fin):
    quand = f"depuis le {_jj(debut)}" if fin == SANS_FIN else f"du {_jj(debut)} au {_jj(fin)}"
    return (f"Bail de {nom} et prêt gratuit aux mêmes dates, {quand}. Si {nom} paie un loyer, terminez le prêt la veille de "
            "son entrée. Sinon, corrigez les dates du bail.")

def conflits_du_bien(id_bien):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        prets = lister_prets_du_bien(conn, id_bien)
    if not prets:
        return []
    conflits = []
    for locataire in fetchall("SELECT id_locataire, identite_complete, date_entree_bail, statut_locataire, archive "
                              "FROM locataires WHERE id_bien_affecte = ? ORDER BY date_entree_bail, id_locataire",
                              (id_bien,)):
        entree = _date(locataire['date_entree_bail'])
        if entree is None:
            continue
        depart = _date(date_depart_fiscale(locataire['id_locataire']))
        if depart is None and (locataire['archive'] or (locataire['statut_locataire'] or '').strip() == 'Sorti'):
            continue
        communs = []
        for pret in prets:
            debut = _date(pret['date_debut'])
            fin = _date(pret['date_fin']) if pret['date_fin'] else SANS_FIN
            if debut is None or fin is None:
                continue
            commun = (max(debut, entree), min(fin, depart or SANS_FIN))
            if commun[0] <= commun[1]:
                communs.append(commun)
        for debut, fin in fusionner_intervalles(communs):
            conflits.append({'id_locataire': locataire['id_locataire'],
                             'message': _message(locataire['identite_complete'] or locataire['id_locataire'], debut, fin)})
    return conflits

def messages_du_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    ligne = fetchone("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (id_locataire,))
    if not ligne or not ligne['id_bien_affecte']:
        return []
    return [c['message'] for c in conflits_du_bien(ligne['id_bien_affecte']) if c['id_locataire'] == id_locataire]
