"""Documentation retirée de la version publique."""
from datetime import date

from dateutil.relativedelta import relativedelta

def aujourd_hui():
    """Documentation retirée de la version publique."""
    return date.today()

_TYPES_DPE_INDIVIDUEL = {'dpe', 'diagnostic_dpe', 'dpe (diagnostic de performance énergétique)',
                         'dpe (diagnostic de performance energetique)'}

def est_dpe_individuel(document):
    """Documentation retirée de la version publique."""
    type_doc = str((document or {}).get('type_document') or '').strip().lower()
    return type_doc in _TYPES_DPE_INDIVIDUEL

def nom_evoque_collectif(document):
    """Documentation retirée de la version publique."""
    if not est_dpe_individuel(document):
        return False
    nom = ' '.join(str((document or {}).get(champ) or '').lower()
                   for champ in ('nom_affiche', 'nom_fichier'))
    return any(mot in nom for mot in ('copropri', 'collectif', 'immeuble'))

def _date_iso(valeur):
    if isinstance(valeur, date):
        return valeur
    if not isinstance(valeur, str) or len(valeur.strip()) != 10:
        return None
    try:
        return date.fromisoformat(valeur.strip())
    except ValueError:
        return None

def evaluer_validite_dpe(document, date_acte, date_controle=None):
    """Documentation retirée de la version publique."""
    acte = _date_iso(date_acte)
    if not acte:
        return {'statut': 'inconnu', 'motif': "Date de l'acte absente ou illisible.", 'echeance': None,
                'cause': 'acte'}
    emission = _date_iso((document or {}).get('date_emission'))
    if not emission:
        return {'statut': 'inconnu', 'motif': "Date d'émission du DPE absente ou illisible ; le texte lu et le nom du fichier ne prouvent pas cette date.", 'echeance': None,
                'cause': 'emission'}
    if emission > (date_controle or aujourd_hui()):
        return {'statut': 'inconnu', 'motif': "Date d'émission du DPE future au contrôle.", 'echeance': None,
                'cause': 'emission'}
    if emission > acte:
        return {'statut': 'inconnu', 'motif': "Date d'émission du DPE postérieure à l'acte.", 'echeance': None,
                'cause': 'posterieur'}

    if date(2013, 1, 1) <= emission <= date(2017, 12, 31):
        borne = date(2023, 1, 1)
    elif date(2018, 1, 1) <= emission <= date(2021, 6, 30):
        borne = date(2025, 1, 1)
    else:
        borne = emission + relativedelta(years=10)

    cause_borne = 'borne'
    saisie_brute = (document or {}).get('date_expiration')
    if saisie_brute:
        saisie = _date_iso(saisie_brute)
        if not saisie or saisie <= emission:
            return {'statut': 'inconnu', 'motif': "Échéance saisie illisible ou antérieure à l'émission.", 'echeance': None,
                    'cause': 'echeance_saisie'}
        if saisie < borne:
            borne = saisie
            cause_borne = 'saisie'

    statut = 'valide' if acte < borne else 'expire'
    motif = (f"DPE émis le {emission.isoformat()} ; échéance légale ou saisie "
             f"au {borne.isoformat()} (premier jour non valable). "
             "Contrôle temporel seul ; numéro ADEME non vérifié.")
    return {'statut': statut, 'motif': motif, 'echeance': borne,
            'cause': cause_borne if statut == 'expire' else ''}

def choisir_dpe(documents, date_acte):
    """Documentation retirée de la version publique."""
    candidats = []
    for doc in documents:
        resultat = evaluer_validite_dpe(doc, date_acte)
        rang = {'valide': 0, 'inconnu': 1, 'expire': 2}[resultat['statut']]
        candidats.append((rang, doc, resultat))
    if not candidats:
        return None, None
    candidats.sort(key=lambda c: (c[0], -(_date_iso(c[1].get('date_emission')) or date.min).toordinal(),
                                  str(c[1].get('id_document') or '')))
    _, doc, resultat = candidats[0]
    return doc, resultat
