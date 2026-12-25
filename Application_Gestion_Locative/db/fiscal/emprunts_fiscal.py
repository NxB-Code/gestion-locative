"""Documentation retirée de la version publique."""
import statistics
from datetime import date, timedelta
from urllib.parse import quote

from db import emprunts as db_emprunts

from ._commun import (normaliser_categorie, a_colonnes_rattachement, sql_depense_dans_exercice, part_de_depense,
                      societe_assujettie)
from .exercice import sql_date_dans_exercice

CATEGORIE_INTERETS = "Intérêts d'emprunt"
CATEGORIE_ASSURANCE_EMPRUNTEUR = 'Assurance emprunteur'
CATEGORIE_FRAIS_EMPRUNT = "Frais d'emprunt (dossier, garantie)"
_INTERETS_NORMALISEE = normaliser_categorie(CATEGORIE_INTERETS)
_ASSURANCE_NORMALISEE = normaliser_categorie(CATEGORIE_ASSURANCE_EMPRUNTEUR)

SEUIL_ECHEANCE_ENTIERE = 2
LIBELLE_SANS_BIEN = 'Dépenses sans bien (toute la société)'

def est_couvert(resultat, cle_bien):
    """Documentation retirée de la version publique."""
    tableau = resultat['tableau']
    return cle_bien in tableau or '' in tableau

def entree_couvrante(resultat, cle_bien):
    """Documentation retirée de la version publique."""
    if not est_couvert(resultat, cle_bien):
        return None
    tableau = resultat['tableau']
    return tableau[cle_bien] if cle_bien in tableau else tableau['']

def deduction_tableau(entree):
    """Documentation retirée de la version publique."""
    return entree['interets'] + entree['assurance']

def biens_couverts(fetch, annee, id_societe=None):
    """Documentation retirée de la version publique."""
    sql = ("SELECT b.id_bien FROM biens b WHERE EXISTS ("
           "SELECT 1 FROM emprunts e JOIN emprunt_echeances ech ON ech.id_emprunt = e.id_emprunt "
           "WHERE e.id_societe = b.id_societe AND (e.id_bien = b.id_bien OR e.id_bien IS NULL) "
           "AND strftime('%Y', ech.date_echeance) = ?)")
    params = [str(int(annee))]
    if id_societe:
        sql += ' AND b.id_societe = ?'
        params.append(id_societe)
    return {r['id_bien'] for r in fetch(sql, tuple(params))}

def _lien_emprunts(id_societe, id_bien=''):
    lien = '/emprunts?societe=' + quote(str(id_societe), safe='')
    if id_bien:
        lien += '&bien=' + quote(str(id_bien), safe='')
    return lien

def _montant(centimes):
    from helpers import montant_fr
    return montant_fr(centimes)

def _periode(annee, bornes):
    """Documentation retirée de la version publique."""
    return tuple(bornes) if bornes else (f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31")

def _tableau_de_l_annee(conn, id_societe, annee, bornes=None):
    tableau = {}
    sql_date, params_date = sql_date_dans_exercice('ech.date_echeance', *_periode(annee, bornes))
    for r in conn.execute("""
            SELECT e.id_bien, ech.capital, ech.interets, ech.assurance
            FROM emprunt_echeances ech
            JOIN emprunts e ON e.id_emprunt = ech.id_emprunt
            WHERE e.id_societe = ?
              AND """ + sql_date + """
        """, (id_societe, *params_date)):
        entree = tableau.setdefault(r['id_bien'] or '', {'interets': 0, 'assurance': 0, 'capital': 0, 'nombre': 0})
        entree['interets'] += int(r['interets'])
        entree['assurance'] += int(r['assurance'])
        entree['capital'] += int(r['capital'])
        entree['nombre'] += 1
    return tableau

def _depenses_remplacables(conn, id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    sql_date, params_date = sql_date_dans_exercice('d.date_depense', *_periode(annee, bornes))
    colonnes_cpt6 = ''

    en_bic_is = bool(bornes) and a_colonnes_rattachement(conn)
    if en_bic_is:
        sql_date, params_date = sql_depense_dans_exercice('d.', *bornes)
        colonnes_cpt6 = ", d.date_service, d.fin_service, d.facture_au_nom, d.montant_tva_deductible"
    rows = conn.execute("""
        SELECT d.id_bien, d.categorie, d.montant, d.montant + 0 AS montant_lu, b.adresse_complete""" + colonnes_cpt6 + """
        FROM depenses d
        LEFT JOIN biens b ON b.id_bien = d.id_bien
        WHERE d.id_societe = ?
          AND """ + sql_date + """
          AND d.recuperable = 0
          AND d.archive = 0
    """, (id_societe, *params_date)).fetchall()
    assujettie = societe_assujettie(conn, id_societe) if en_bic_is else False

    def montant_de(r):
        if not en_bic_is:
            return int(r['montant'] or 0)

        return part_de_depense({**dict(r), 'montant': r['montant_lu']}, bornes[0], bornes[1], assujettie)
    canoniques = {_INTERETS_NORMALISEE: CATEGORIE_INTERETS, _ASSURANCE_NORMALISEE: CATEGORIE_ASSURANCE_EMPRUNTEUR}
    return [{'cle_bien': r['id_bien'] or '', 'montant': montant_de(r),
             'categorie': canoniques[normaliser_categorie(r['categorie'])],
             'adresse': (r['adresse_complete'] or r['id_bien'] or '') if r['id_bien'] else LIBELLE_SANS_BIEN}
            for r in rows if normaliser_categorie(r['categorie']) in canoniques]

def _alertes_echeance_entiere(id_societe, depenses_non_couvertes):
    """Documentation retirée de la version publique."""
    groupes = {}
    for d in depenses_non_couvertes:
        groupes.setdefault((d['cle_bien'], d['montant']), []).append(d)
    alertes = []
    for (cle, montant), liste in sorted(groupes.items()):
        if len(liste) < SEUIL_ECHEANCE_ENTIERE:
            continue
        lieu = 'Dépenses sans bien' if not cle else f"Bien {liste[0]['adresse']}"
        alertes.append({
            'code': 'A1', 'cle_bien': cle, 'nombre': len(liste), 'montant': montant,
            'message': (f"{lieu} : {len(liste)} prélèvements identiques de {_montant(montant)} classés en "
                        "intérêts — probablement l'échéance entière (capital compris). "
                        "Saisissez le tableau d'amortissement ; si ce sont des frais de dossier ou de garantie, "
                        f"choisissez la catégorie « {CATEGORIE_FRAIS_EMPRUNT} »."),
            'lien': _lien_emprunts(id_societe, cle),
        })
    return alertes

def _alertes_depenses_absorbees(conn, id_societe, annee, absorbees, bornes=None):
    """Documentation retirée de la version publique."""
    if not absorbees:
        return []
    sql_date, params_date = sql_date_dans_exercice('ech.date_echeance', *_periode(annee, bornes))
    libelles = ', '.join(r['libelle'] for r in conn.execute("""
        SELECT DISTINCT e.libelle FROM emprunts e
        JOIN emprunt_echeances ech ON ech.id_emprunt = e.id_emprunt
        WHERE e.id_societe = ? AND e.id_bien IS NULL AND """ + sql_date + """
        ORDER BY e.libelle""", (id_societe, *params_date)))
    alertes = []
    for cle in sorted(absorbees):
        ligne = absorbees[cle]
        alertes.append({
            'code': 'A3', 'cle_bien': cle, 'nombre': ligne['nombre'], 'montant': ligne['montant'],
            'message': (f"Bien {ligne['adresse']} : {ligne['nombre']} prélèvement(s) ({_montant(ligne['montant'])}) "
                        f"remplacé(s) par l'emprunt de la société {libelles}. S'ils relèvent de cet emprunt, "
                        "retirez le bien de ces dépenses ; si le bien a son propre prêt, saisissez son tableau."),
            'lien': _lien_emprunts(id_societe, cle),

            'lien_depenses': ((f"/depenses?categorie={quote(next(iter(ligne['categories'])), safe='')}"
                               if len(ligne['categories']) == 1 else '/depenses?')
                              + f"&id_societe={quote(str(id_societe), safe='')}&id_bien={quote(cle, safe='')}"
                              f"&annee={annee}"),
        })
    return alertes

def _alertes_tableau_incomplet(conn, id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    debut_annee, fin_annee = _periode(annee, bornes)
    fin = date.fromisoformat(fin_annee)
    alertes = []
    for emprunt in conn.execute('SELECT * FROM emprunts WHERE id_societe = ? ORDER BY libelle, id_emprunt',
                                (id_societe,)).fetchall():
        echeances = conn.execute('SELECT * FROM emprunt_echeances WHERE id_emprunt = ? ORDER BY date_echeance',
                                 (emprunt['id_emprunt'],)).fetchall()
        if not echeances:
            continue
        avert, _informations = db_emprunts.avertissements(emprunt, echeances)

        dates = [date.fromisoformat(e['date_echeance']) for e in echeances]
        ecarts = [(b - a).days for a, b in zip(dates, dates[1:])][1:]
        ecart = statistics.median(ecarts) if ecarts else 1
        w1 = (any(a['code'] == 'W1' for a in avert) and dates[-1] + timedelta(days=ecart) <= fin)

        w4 = any(a.isoformat() < fin_annee and b.isoformat() > debut_annee
                 for a, b in db_emprunts.trous_probables(echeances))
        if w1 or w4:
            alertes.append({
                'code': 'A2', 'id_emprunt': emprunt['id_emprunt'],
                'message': (f"Le tableau de {emprunt['libelle']} est incomplet pour {annee} : complétez-le "
                            "(ou, si le prêt a été soldé, collez la ligne de solde : capital = restant dû, "
                            "restant 0)."),
                'lien': f"/emprunts/{emprunt['id_emprunt']}",
            })
    return alertes

def interets_emprunt(conn, id_societe, annee, bornes=None):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    tableau = _tableau_de_l_annee(conn, id_societe, annee, bornes)
    resultat = {'annee': annee, 'tableau': tableau, 'couverts': set(tableau)}
    depenses = _depenses_remplacables(conn, id_societe, annee, bornes)

    remplacees = {}
    non_couvertes = []
    absorbees = {}
    for d in depenses:
        couvrante = entree_couvrante(resultat, d['cle_bien'])
        if couvrante is None:
            if d['categorie'] == CATEGORIE_INTERETS:
                non_couvertes.append(d)
            continue
        if d['categorie'] == CATEGORIE_ASSURANCE_EMPRUNTEUR and couvrante['assurance'] <= 0:
            continue
        if d['cle_bien'] and d['cle_bien'] not in tableau:
            ligne_a = absorbees.setdefault(d['cle_bien'], {'adresse': d['adresse'], 'nombre': 0, 'montant': 0,
                                                           'categories': set()})
            ligne_a['nombre'] += 1
            ligne_a['montant'] += d['montant']
            ligne_a['categories'].add(d['categorie'])
        ligne = remplacees.setdefault((d['cle_bien'], d['categorie']), {
            'cle_bien': d['cle_bien'], 'adresse': d['adresse'], 'categorie': d['categorie'],
            'nombre': 0, 'montant': 0})
        ligne['nombre'] += 1
        ligne['montant'] += d['montant']
    resultat['remplacees'] = [remplacees[c] for c in sorted(remplacees)]
    resultat['alertes'] = (_alertes_echeance_entiere(id_societe, non_couvertes)
                           + _alertes_tableau_incomplet(conn, id_societe, annee, bornes)
                           + _alertes_depenses_absorbees(conn, id_societe, annee, absorbees, bornes))
    return resultat
