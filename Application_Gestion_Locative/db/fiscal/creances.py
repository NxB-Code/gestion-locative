"""Documentation retirée de la version publique."""
import fnmatch
from urllib.parse import quote

_ZERO = {'loyer_hc': 0, 'provisions': 0, 'total': 0, 'nb_flux': 0}

def bornes_annee_civile(annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    return f"{annee:04d}-01-01", f"{annee:04d}-12-31"

_MOIS_BIEN_FORME = "[0-9][0-9][0-9][0-9]-[0-1][0-9]*"
_SQL_MOIS = ("((f.mois_facturation GLOB '" + _MOIS_BIEN_FORME + "'"
             " AND substr(f.mois_facturation, 1, 7) BETWEEN ? AND ?)"
             " OR (f.mois_facturation NOT GLOB '" + _MOIS_BIEN_FORME + "'"
             " AND f.mois_facturation GLOB '[0-9][0-9][0-9][0-9]-*'"
             " AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) BETWEEN ? AND ?))")

def _bornes_mois(debut, fin):
    """Documentation retirée de la version publique."""
    debut, fin = str(debut), str(fin)
    annee_debut, annee_fin = int(debut[:4]), int(fin[:4])
    annee_min = annee_debut if debut[:7] <= f"{annee_debut:04d}-01" else annee_debut + 1
    annee_max = annee_fin if fin[:7] >= f"{annee_fin:04d}-12" else annee_fin - 1
    return debut[:7], fin[:7], annee_min, annee_max

SQL_MOIS_FACTURE = _SQL_MOIS

def params_mois_facture(debut, fin):
    """Documentation retirée de la version publique."""
    return list(_bornes_mois(debut, fin))

def filtre_mois_information(debut, fin, annee_ir=None):
    """Documentation retirée de la version publique."""
    if annee_ir is not None:
        return "f.mois_facturation LIKE ?", [f"{annee_ir}-%"]
    return SQL_MOIS_FACTURE, params_mois_facture(debut, fin)

def _dans_la_periode(mois, bornes):
    """Documentation retirée de la version publique."""
    mois_debut, mois_fin, annee_min, annee_max = bornes
    mois = str(mois or '')
    if fnmatch.fnmatchcase(mois, _MOIS_BIEN_FORME):
        return mois_debut <= mois[:7] <= mois_fin
    return bool(fnmatch.fnmatchcase(mois, '[0-9][0-9][0-9][0-9]-*')) and annee_min <= int(mois[:4]) <= annee_max

def _montants_propres(loyer_hc, charges, total_appele):
    """Documentation retirée de la version publique."""
    if loyer_hc is None and charges is None:
        return int(total_appele or 0), 0
    return int(loyer_hc or 0), int(charges or 0)

def flux_dus(conn, id_societe, debut, fin, id_bien=None):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT b.id_bien, f.id_transaction, f.id_locataire, f.loyer_hc_appele, f.charges_appelees, f.total_appele
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND f.archive = 0
          AND COALESCE(f.statut_paiement, '') <> 'Annulé'
          AND """ + _SQL_MOIS + """
    """
    params = [id_societe, *_bornes_mois(debut, fin)]
    if id_bien is not None:
        sql += " AND b.id_bien = ?"
        params.append(id_bien)
    sortie = []
    for r in conn.execute(sql, params).fetchall():
        loyer, charges = _montants_propres(r['loyer_hc_appele'], r['charges_appelees'], r['total_appele'])
        sortie.append({'id_bien': r['id_bien'], 'id_transaction': r['id_transaction'], 'id_locataire': r['id_locataire'],
                       'loyer_hc': loyer, 'provisions': charges})
    return sortie

def recettes_dues(conn, id_societe, debut, fin, id_bien=None):
    """Documentation retirée de la version publique."""
    par_bien = {}
    for fl in flux_dus(conn, id_societe, debut, fin, id_bien):
        t = par_bien.setdefault(fl['id_bien'], dict(_ZERO))
        t['loyer_hc'] += fl['loyer_hc']
        t['provisions'] += fl['provisions']
        t['total'] += fl['loyer_hc'] + fl['provisions']
        t['nb_flux'] += 1
    return par_bien

def remises_accordees(conn, id_societe, debut, fin, id_bien=None):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT b.id_bien, SUM(COALESCE(f.remise_base, 0) + COALESCE(f.remise_taxe, 0)) AS remise
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND f.archive = 0
          AND COALESCE(f.statut_paiement, '') <> 'Annulé'
          AND COALESCE(f.remise_base, 0) + COALESCE(f.remise_taxe, 0) > 0
          AND substr(f.date_remise, 1, 10) BETWEEN ? AND ?
    """
    params = [id_societe, str(debut)[:10], str(fin)[:10]]
    if id_bien is not None:
        sql += " AND b.id_bien = ?"
        params.append(id_bien)
    sql += " GROUP BY b.id_bien"
    return {r['id_bien']: int(r['remise']) for r in conn.execute(sql, params).fetchall()}

def total_societe(recettes):
    """Documentation retirée de la version publique."""
    out = dict(_ZERO)
    for t in recettes.values():
        for cle in out:
            out[cle] += t[cle]
    return out

def loyers_non_encaisses(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import (
        appel_propre_flux, parts_tva_encaissees, remise_flux, saisi_tva_comprise, sql_tva_figee,
    )
    bornes = _bornes_mois(debut, fin)
    lignes = conn.execute(f"""
        SELECT f.id_transaction, f.id_locataire, f.mois_facturation, f.loyer_hc_appele, f.charges_appelees,
               f.total_appele, f.report_mois_precedent, f.total_encaisse_reel,
               f.remise_base, f.remise_taxe, {sql_tva_figee('f')},
               COALESCE(b.gestion_deleguee, 0) AS gestion_deleguee
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ?
          AND f.archive = 0
          AND COALESCE(f.statut_paiement, '') <> 'Annulé'
          AND COALESCE(f.mois_facturation, '') <> ''
        ORDER BY f.id_locataire, substr(f.mois_facturation, 1, 7), f.id_transaction
    """, (id_societe,)).fetchall()
    par_locataire = {}
    for r in lignes:
        par_locataire.setdefault(r['id_locataire'], []).append(r)

    nombre = montant = tva = 0
    comprise = {'nombre': 0, 'montant': 0}
    for flux in par_locataire.values():

        restes, credits = [], []
        for r in flux:

            if r['loyer_hc_appele'] is None and r['charges_appelees'] is None:
                propre = sum(_montants_propres(None, None, r['total_appele'])) - remise_flux(r)
            else:
                propre = appel_propre_flux(r)
            encaisse = max(int(r['total_encaisse_reel'] or 0), 0)
            report_brut = int(r['report_mois_precedent'] or 0)
            report = max(report_brut, 0)
            sur_arriere = min(encaisse, report)
            sur_propre = min(max(encaisse - report, 0), max(propre, 0))
            restes.append(max(propre, 0) - sur_propre)
            credits.append((sur_arriere, max(-report_brut, 0)))

        for j, (sur_arriere, credit) in enumerate(credits):
            for montant_a_imputer, jusqu_a in ((sur_arriere, j), (credit, j + 1)):
                for i in range(jusqu_a):
                    if montant_a_imputer <= 0:
                        break
                    pris = min(montant_a_imputer, restes[i])
                    restes[i] -= pris
                    montant_a_imputer -= pris
        for r, reste in zip(flux, restes):
            if int(r['gestion_deleguee'] or 0):
                continue
            if _dans_la_periode(r['mois_facturation'], bornes) and reste > 0:
                nombre += 1
                mois = f"{str(r['mois_facturation'])[:7]}-01"
                part = sum(parts_tva_encaissees(r, {mois: reste}).values())
                montant += reste - part
                tva += part
                if saisi_tva_comprise(r):
                    comprise['nombre'] += 1
                    comprise['montant'] += reste
    resultat = {'nombre': nombre, 'montant': montant}
    if tva:
        resultat['tva'] = tva
    if comprise['nombre']:
        resultat['tva_comprise'] = comprise
    return resultat

def mention_tva_impayes(impayes):
    """Documentation retirée de la version publique."""
    comprise = impayes.get('tva_comprise')
    dits = (f"{comprise['nombre']} loyer(s) saisi(s) TVA comprise : {comprise['montant'] / 100:.2f} €" if comprise else '')
    if 'tva' in impayes:
        return f" (hors TVA, sauf {dits})" if dits else " (hors TVA)"
    return f" (dont {dits})" if dits else ""

_MOIS_PAR_PERIODICITE = {'trimestrielle': 3, 'semestrielle': 6, 'annuelle': 12}

def _indice_mois(mois):
    """Documentation retirée de la version publique."""
    mois = str(mois or '')
    if not fnmatch.fnmatchcase(mois, _MOIS_BIEN_FORME):
        return None
    numero = int(mois[5:7])
    return int(mois[:4]) * 12 + numero - 1 if 1 <= numero <= 12 else None

def _cadence_deduite(mois):
    """Documentation retirée de la version publique."""
    rangs = sorted({m for m in (_indice_mois(x) for x in mois) if m is not None})
    ecarts = {b - a for a, b in zip(rangs, rangs[1:])}
    return next(iter(ecarts)) if len(ecarts) == 1 and next(iter(ecarts)) in (3, 6, 12) else 0

def point_flux_a_cheval(conn, id_societe, debut, fin, deduire=False):
    """Documentation retirée de la version publique."""
    try:
        periodes = conn.execute("SELECT id_locataire, lower(trim(periodicite_loyer)) AS p FROM baux").fetchall()
    except Exception:
        periodes = []
    declaree = {}
    for r in periodes:
        n = _MOIS_PAR_PERIODICITE.get(r['p'])
        if n:
            declaree[r['id_locataire']] = max(n, declaree.get(r['id_locataire'], 0))
    flux = conn.execute("""
            SELECT f.id_locataire, f.mois_facturation, f.loyer_hc_appele, f.charges_appelees, f.total_appele
            FROM flux_financiers f
            JOIN locataires l ON l.id_locataire = f.id_locataire
            JOIN biens b ON b.id_bien = l.id_bien_affecte
            WHERE b.id_societe = ?
              AND f.archive = 0
              AND COALESCE(f.statut_paiement, '') <> 'Annulé'
        """, (id_societe,)).fetchall()
    if not declaree and not deduire:
        return None
    mois_par_locataire = dict(declaree)
    if deduire:
        mois_par_flux = {}
        for r in flux:
            mois_par_flux.setdefault(r['id_locataire'], []).append(r['mois_facturation'])
        for id_locataire, mois in mois_par_flux.items():
            if id_locataire not in declaree:
                n = _cadence_deduite(mois)
                if n:
                    mois_par_locataire[id_locataire] = n
    debut_m, fin_m = _indice_mois(str(debut)[:7]), _indice_mois(str(fin)[:7])
    nombre = montant = 0
    for r in flux:
        n = mois_par_locataire.get(r['id_locataire'])
        premier = _indice_mois(r['mois_facturation'])
        if not n or premier is None:
            continue
        dernier = premier + n - 1
        if dernier >= debut_m and premier <= fin_m and (premier < debut_m or dernier > fin_m):
            loyer, charges = _montants_propres(r['loyer_hc_appele'], r['charges_appelees'], r['total_appele'])
            nombre += 1
            montant += loyer + charges
    if not nombre:
        return None
    return {
        'code': 'periode_a_cheval_sur_la_cloture', 'nombre': nombre, 'montant': montant,
        'message': ("Période facturée à cheval sur la clôture : répartition à confirmer. "
                    f"{nombre} quittance(s) non mensuelle(s) couvrent des mois de deux exercices ; chacune reste "
                    "comptée au mois facturé, sans prorata."),
        'lien': '/biens', 'libelle_lien': 'Voir les biens',
    }

def point_mois_mal_formes(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    mois_debut, mois_fin, annee_min, annee_max = _bornes_mois(debut, fin)
    nombre = montant = 0
    for r in conn.execute("""
            SELECT f.mois_facturation, f.loyer_hc_appele, f.charges_appelees, f.total_appele
            FROM flux_financiers f
            JOIN locataires l ON l.id_locataire = f.id_locataire
            JOIN biens b ON b.id_bien = l.id_bien_affecte
            WHERE b.id_societe = ?
              AND f.archive = 0
              AND COALESCE(f.statut_paiement, '') <> 'Annulé'
              AND f.mois_facturation NOT GLOB '""" + _MOIS_BIEN_FORME + """'
              AND f.mois_facturation GLOB '[0-9][0-9][0-9][0-9]-*'
              AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) BETWEEN ? AND ?
        """, (id_societe, int(str(debut)[:4]), int(str(fin)[:4]))):
        if annee_min <= int(r['mois_facturation'][:4]) <= annee_max:
            continue
        loyer, charges = _montants_propres(r['loyer_hc_appele'], r['charges_appelees'], r['total_appele'])
        nombre += 1
        montant += loyer + charges
    if not nombre:
        return None
    return {
        'code': 'mois_facture_mal_forme', 'nombre': nombre, 'montant': montant,
        'message': (f"Mois facturé mal formé : {nombre} flux dont le mois n'est connu que par son année ne peuvent pas "
                    "être placés dans cet exercice avec certitude ; ils ne sont comptés dans aucun exercice tant que "
                    "le mois n'est pas corrigé (format AAAA-MM)."),
        'lien': '/biens', 'libelle_lien': 'Voir les biens',
    }

def point_montants_ht_ttc(conn, id_societe, recettes):
    """Documentation retirée de la version publique."""
    from .tva_etat_bien import ETAT_TAXE, etats_tva_biens
    from db.tva_nature_loyer import NATURE_HT
    avec = {i for i, r in recettes.items() if (r or {}).get('nb_flux')}
    concernes = [(e['id_bien'], e['adresse']) for e in etats_tva_biens(conn, id_societe, avec)
                 if e['etat'] == ETAT_TAXE and e['nature'] != NATURE_HT and e['id_bien'] in avec]
    if not concernes:
        return None
    n = len(concernes)
    return {
        'code': 'montants_ht_ttc_a_confirmer', 'nombre': n,
        'montant': sum(recettes[i]['total'] for i, _ in concernes),
        'message': ("Montants HT ou TTC à confirmer : la société est assujettie à la TVA et "
                    f"{'ce bien facture' if n == 1 else 'ces biens facturent'} la TVA ; les recettes BIC / IS "
                    "reprennent les montants des quittances tels qu'ils sont saisis, sans conversion. Une recette "
                    "hors taxe est attendue : à confirmer avec le comptable."),
        'lien': (f"/biens/{quote(str(concernes[0][0]), safe='')}/modifier" if n == 1 else "/biens"),
        'libelle_lien': 'Voir le bien' if n == 1 else 'Voir les biens',
    }
