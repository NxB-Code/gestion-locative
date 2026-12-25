"""Documentation retirée de la version publique."""
import calendar
import re
from datetime import date, timedelta
from urllib.parse import quote

from ._commun import _arrondi_demi_haut, normaliser_categorie
from .regimes_fiscaux import REGIMES_FISCAUX

JOURS_ANNEE_COMMERCIALE = 360
JOURS_MOIS_COMMERCIAL = 30

_FORMES_ANNEE_CIVILE = frozenset(normaliser_categorie(f) for f in ('Nom propre', 'Personne physique'))
_RE_CLOTURE = re.compile(r'^(\d{2})/(\d{2})$')

def rang_debut_360(d):
    """Documentation retirée de la version publique."""
    return (d.month - 1) * JOURS_MOIS_COMMERCIAL + (min(d.day, JOURS_MOIS_COMMERCIAL) - 1)

def rang_fin_360(d):
    """Documentation retirée de la version publique."""
    if d.month == 2 and d.day >= 28:
        return 2 * JOURS_MOIS_COMMERCIAL
    if d.day == calendar.monthrange(d.year, d.month)[1]:
        return d.month * JOURS_MOIS_COMMERCIAL
    return (d.month - 1) * JOURS_MOIS_COMMERCIAL + min(d.day, JOURS_MOIS_COMMERCIAL)

def temps_fin_360(d):
    """Documentation retirée de la version publique."""
    return JOURS_ANNEE_COMMERCIALE * d.year + rang_fin_360(d)

def temps_debut_360(d):
    """Documentation retirée de la version publique."""
    return temps_fin_360(d - timedelta(days=1))

def jours_360(debut, fin):
    """Documentation retirée de la version publique."""
    return temps_fin_360(fin) - temps_debut_360(debut)

def est_annee_civile(debut, fin):
    """Documentation retirée de la version publique."""
    debut, fin = str(debut), str(fin)
    return debut[:4] == fin[:4] and debut[4:] == '-01-01' and fin[4:] == '-12-31'

def _fr(d):
    return d.strftime('%d/%m/%Y')

def _lire_cloture(texte):
    """Documentation retirée de la version publique."""
    m = _RE_CLOTURE.match(texte or '')
    if not m:
        return None
    jour, mois = int(m.group(1)), int(m.group(2))
    if mois < 1 or mois > 12 or jour < 1 or jour > calendar.monthrange(2024, mois)[1]:
        return None
    return mois, jour

def _cloture_de(annee, mois, jour):
    """Documentation retirée de la version publique."""
    return date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))

def _point(id_societe, code, message):
    return {
        'code': code, 'nombre': 1, 'montant': 0, 'message': message,
        'lien': f"/societes/{quote(str(id_societe), safe='')}/modifier", 'libelle_lien': 'Voir la société',
    }

def bornes_exercice(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    row = conn.execute("SELECT * FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    soc = dict(row) if row else {}
    mois, jour = 12, 31
    point = None
    forme = normaliser_categorie(soc.get('forme_juridique'))
    if soc:
        brut = (soc.get('date_cloture_exercice') or '').strip()
        lue = _lire_cloture(brut)
        if lue:
            mois, jour = lue
        elif brut or forme not in _FORMES_ANNEE_CIVILE:
            point = _point(id_societe, 'cloture_exercice_a_confirmer', (
                "Date de clôture de l'exercice à confirmer : "
                + (f"la clôture « {brut} » de la société est illisible (format attendu JJ/MM)" if brut
                   else "aucune date de clôture n'est renseignée pour la société")
                + ". L'exercice est lu du 01/01 au 31/12 ; à confirmer dans la fiche de la société."))
    fin = _cloture_de(annee, mois, jour)
    debut = _cloture_de(annee - 1, mois, jour) + timedelta(days=1)
    debut_flux = debut if debut.day == 1 else (debut.replace(day=1) + timedelta(days=32)).replace(day=1)
    if point is None and debut.day != 1:
        point = _point(id_societe, 'cloture_en_cours_de_mois', (
            f"Clôture en cours de mois ({_fr(fin)}) : le loyer du mois facturé à cheval sur la clôture est compté "
            "dans l'exercice qui contient le premier jour de ce mois, sans prorata ; répartition à confirmer."))
    civil = debut.isoformat() == f"{annee:04d}-01-01" and fin.isoformat() == f"{annee:04d}-12-31"
    nb_jours = (fin - debut).days + 1
    return {
        'annee': annee, 'debut': debut.isoformat(), 'fin': fin.isoformat(), 'debut_flux': debut_flux.isoformat(),
        'libelle': f"Exercice {annee}" if civil else f"Exercice du {_fr(debut)} au {_fr(fin)}",
        'nb_jours': nb_jours, 'duree_360': jours_360(debut, fin), 'douze_mois': nb_jours in (365, 366),
        'civil': civil, 'point': point,
    }

def sql_date_dans_exercice(colonne, debut, fin):
    """Documentation retirée de la version publique."""
    if est_annee_civile(debut, fin):
        return f"strftime('%Y', {colonne}) = ?", [str(debut)[:4]]
    return f"date({colonne}) BETWEEN ? AND ?", [str(debut), str(fin)]

def sql_prefixe_dans_exercice(colonne, debut, fin):
    """Documentation retirée de la version publique."""
    if est_annee_civile(debut, fin):
        return f"{colonne} LIKE ?", [f"{str(debut)[:4]}-%"]
    return f"substr(COALESCE({colonne}, '') || '-01', 1, 10) BETWEEN ? AND ?", [str(debut), str(fin)]

def parametres_is(exercice):
    """Documentation retirée de la version publique."""
    ref = REGIMES_FISCAUX['IS']
    seuil = ref['seuil_taux_reduit'] * 100
    duree = int(exercice['duree_360'])
    prorata = duree != JOURS_ANNEE_COMMERCIALE
    point = None
    if prorata:
        seuil = _arrondi_demi_haut(seuil * duree, JOURS_ANNEE_COMMERCIALE)
    if str(exercice.get('fin') or '9999') < '2022-12-31':
        point = {'code': 'taux_is_a_verifier', 'nombre': 1, 'montant': 0,
                 'message': ("Taux d'IS de cet exercice à vérifier (taux et plafond antérieurs) : l'exercice est clos "
                             "avant le 31/12/2022 ; les taux de 15 % / 25 % et le plafond de 42 500 € sont ceux des "
                             "exercices récents."),
                 'lien': '', 'libelle_lien': ''}
    return {'taux_reduit': ref['taux_is_reduit'] / 100, 'taux_normal': ref['taux_is_normal'] / 100,
            'seuil': seuil, 'prorata': prorata, 'point': point}
