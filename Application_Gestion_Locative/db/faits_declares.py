"""Documentation retirée de la version publique."""
import re

from db.declarations_deposees import date_iso, ligne_sql, lignes_sql

LECTURE_ENCAISSEMENT = 'encaissement'
LECTURE_CREANCE = 'creance'

_LECTURE_DE = {'2072': LECTURE_ENCAISSEMENT, '2044': LECTURE_ENCAISSEMENT, '2042': LECTURE_ENCAISSEMENT,
               '2065': LECTURE_CREANCE, '2031': LECTURE_CREANCE}

_FAMILLE_DE = {'2072-ir': 'ir_2072', 'ir': 'ir', 'micro-foncier': 'micro_foncier', '2065-is': 'is', 'is': 'is',
               'lmnp-bic': 'bic', 'lmnp': 'bic', 'lmp': 'bic', 'mixte-bic-2044': 'mixte'}

_MOIS_BIEN_FORME = re.compile(r'\d{4}-(0[1-9]|1[0-2])')

def _societe(conn, id_societe):
    return ligne_sql(conn, "SELECT * FROM societes WHERE id_societe = ?", (id_societe,))

def _regime(conn, id_societe, date):
    """Documentation retirée de la version publique."""
    societe = _societe(conn, id_societe) or {}
    valeurs = []
    for colonne in ('regime_fiscal_2026', 'regime_fiscal'):
        valeur = str(societe.get(colonne) or '').strip()
        if valeur and valeur.lower() not in [v.lower() for v in valeurs]:
            valeurs.append(valeur)
    return valeurs

def _famille(regime):
    return _FAMILLE_DE.get(str(regime or '').strip().lower())

def periode_annuelle(conn, id_societe, nature, annee):
    """Documentation retirée de la version publique."""
    if _LECTURE_DE.get(nature) == LECTURE_CREANCE:
        from db.fiscal.exercice import bornes_exercice
        bornes = bornes_exercice(conn, id_societe, annee)
        return bornes['debut'], bornes['fin']
    return f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31"

def periode_pour_date(conn, id_societe, nature, date):
    """Documentation retirée de la version publique."""
    iso = _iso_mois(date)
    if _LECTURE_DE.get(nature) != LECTURE_CREANCE:
        return f"{iso[:4]}-01-01", f"{iso[:4]}-12-31"
    from db.fiscal.exercice import bornes_exercice
    annee = int(iso[:4])
    for candidat in (annee, annee + 1):
        bornes = bornes_exercice(conn, id_societe, candidat)
        if bornes['debut'][:7] <= iso[:7] <= bornes['fin'][:7]:
            return bornes['debut'], bornes['fin']
    bornes = bornes_exercice(conn, id_societe, annee)
    return bornes['debut'], bornes['fin']

def _iso_mois(date):
    """Documentation retirée de la version publique."""
    texte = str(date or '').strip()
    return date_iso(texte + '-01' if re.fullmatch(r'\d{4}-\d{2}', texte) else texte)

def _bien_meuble(conn, flux):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import est_location_meublee
    id_bien = (flux or {}).get('id_bien_flux') or (flux or {}).get('id_bien')
    bien = ligne_sql(conn, "SELECT regime_location, type_lot FROM biens WHERE id_bien = ?", (id_bien,)) if id_bien else None
    if not bien:
        return None
    return est_location_meublee(bien['regime_location'], bien['type_lot'])

def natures_de(conn, id_societe, date, flux=None):
    """Documentation retirée de la version publique."""
    noms = []
    for regime in _regime(conn, id_societe, date) or ['']:
        for nom in _noms_de_famille(conn, id_societe, _famille(regime), flux):
            if nom not in noms:
                noms.append(nom)
    return [{'nature': n, 'lecture': _LECTURE_DE[n], 'periode': periode_pour_date(conn, id_societe, n, date)}
            for n in noms]

def _noms_de_famille(conn, id_societe, famille, flux):
    """Documentation retirée de la version publique."""
    from db.formes_juridiques import (
        A_CONFIRMER, INDIVISION, PERSONNE_PHYSIQUE, entite_depose_2072, nature_fiscale_entite,
    )
    forme_juridique = (_societe(conn, id_societe) or {}).get('forme_juridique')
    forme = nature_fiscale_entite(forme_juridique)
    sans_2072 = forme in (PERSONNE_PHYSIQUE, INDIVISION)
    if famille == 'ir_2072':

        return ['2072', '2044'] if sans_2072 else ['2072']
    if famille == 'ir':

        noms = ['2072'] if entite_depose_2072('IR', forme_juridique) else []
        if sans_2072 or forme == A_CONFIRMER:
            noms.append('2044')
        return noms
    if famille == 'micro_foncier':
        return ['2042']
    if famille == 'is':
        return ['2065']
    if famille == 'bic':
        return ['2031']
    if famille == 'mixte':
        meuble = _bien_meuble(conn, flux)
        return ['2031', '2044'] if meuble is None else ['2031'] if meuble else ['2044']
    return ['2072', '2044', '2065', '2031']

def _fait(id_societe, nature, periode, montant, origine, date, locataire):
    return {'id_societe': id_societe, 'nature': nature, 'periode': periode, 'montant_centimes': int(montant),
            'montant_connu': True, 'origine': origine, 'date': date,
            'id_locataire': (locataire or {}).get('id_locataire'),
            'mois_reprise': (locataire or {}).get('mois_reprise')}

def _locataire_et_societe(conn, id_locataire):
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return None, None, None
    loc = ligne_sql(conn, "SELECT id_locataire, id_bien_affecte, mois_reprise FROM locataires WHERE id_locataire = ?",
                    (id_locataire,))
    if not loc or not str(loc['id_bien_affecte'] or '').strip():
        return None, None, None
    bien = ligne_sql(conn, "SELECT id_bien, id_societe FROM biens WHERE id_bien = ?", (loc['id_bien_affecte'],))
    if not bien or not str(bien['id_societe'] or '').strip():
        return None, None, None
    if not _societe(conn, bien['id_societe']):
        return None, None, None
    return loc, bien['id_bien'], bien['id_societe']

def _versements_du_bien(conn, id_bien, hors=None):
    """Documentation retirée de la version publique."""
    from db.gestion_deleguee import annee_du_versement
    resultat = []
    for v in lignes_sql(conn, "SELECT * FROM versements_gestionnaire WHERE id_bien = ? "
                              "ORDER BY date_versement, id_versement", (id_bien,)):
        if hors is not None and v['id_versement'] == hors:
            continue
        v['fiscal'] = annee_du_versement(v)
        resultat.append(v)
    return resultat

def _ligne_flux(conn, id_transaction, surcharge):
    """Documentation retirée de la version publique."""
    surcharge = surcharge or {}
    if surcharge.get('supprime'):
        return None
    ligne = ligne_sql(conn, "SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)) \
        if id_transaction else None
    if ligne is None and not surcharge.get('flux'):
        return None
    ligne = dict(ligne or {})
    ligne.update(surcharge.get('flux') or {})
    return ligne

def _faits_ir_bruts(conn, ligne, id_societe, locataire, id_bien, surcharge, existe_en_base):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import TvaIllisible
    from db.fiscal.encaissements import charger_paiements, paiements_datees_du_flux, ventiler_flux_par_date
    ident = ligne.get('id_transaction') or '__nouveau__'

    fx = {**ligne, 'id_transaction': ident, 'mois_facturation': ligne.get('mois_facturation'),
          'date_encaissement': ligne.get('date_encaissement'), 'loyer_hc_appele': ligne.get('loyer_hc_appele'),
          'charges_appelees': ligne.get('charges_appelees'),
          'report_mois_precedent': ligne.get('report_mois_precedent'),
          'total_encaisse_reel': ligne.get('total_encaisse_reel'), 'id_locataire': ligne.get('id_locataire'),
          'id_bien_flux': id_bien}
    banque, details = charger_paiements([ident], conn) if existe_en_base else ({}, {})
    if 'details' in surcharge:
        details = {ident: [(d, m) for d, m in surcharge['details']]}
    if 'banque' in surcharge:
        banque = {ident: {k: (d, m) for k, (d, m) in surcharge['banque'].items()}}
    _source, par_date, _motif = paiements_datees_du_flux(fx, banque, details)

    lues = {}
    for date_paiement in par_date:
        natures = [n for n in natures_de(conn, id_societe, date_paiement, fx) if n['lecture'] == LECTURE_ENCAISSEMENT]
        if natures:
            lues[date_paiement] = natures
    if not lues:
        return [], fx
    try:
        parts = ventiler_flux_par_date(fx, par_date)
    except TvaIllisible:
        return [dict(_fait(id_societe, n['nature'], n['periode'], 0, ('flux', ident, par_date[d]), d, locataire), montant_connu=False)
                for d in sorted(lues) for n in lues[d]], fx
    faits = []
    for date_paiement, (part_loyer, _provisions) in sorted(parts.items()):
        if not part_loyer:
            continue
        for n in lues.get(date_paiement, []):
            faits.append(_fait(id_societe, n['nature'], n['periode'], part_loyer, ('flux', ident),
                               date_paiement, locataire))
    return faits, fx

def _faits_creance(conn, ligne, id_societe, locataire, id_bien):
    """Documentation retirée de la version publique."""
    from db.fiscal.creances import _montants_propres
    if str(ligne.get('statut_paiement') or '') == 'Annulé':
        return []
    mois = str(ligne.get('mois_facturation') or '')[:7]
    ident = ligne.get('id_transaction') or '__nouveau__'
    if not _MOIS_BIEN_FORME.fullmatch(mois):

        annee = re.match(r'(\d{4})-', str(ligne.get('mois_facturation') or ''))
        if not annee:
            return []
        date = f"{annee.group(1)}-01-01"
        return [dict(_fait(id_societe, n['nature'], n['periode'], 0, ('flux', ident), date, locataire),
                     montant_connu=False)
                for n in natures_de(conn, id_societe, date, {'id_bien_flux': id_bien})
                if n['lecture'] == LECTURE_CREANCE]
    loyer, provisions = _montants_propres(ligne.get('loyer_hc_appele'), ligne.get('charges_appelees'),
                                          ligne.get('total_appele'))
    if not (loyer + provisions):
        return []
    faits = []
    for n in natures_de(conn, id_societe, mois + '-01', {'id_bien_flux': id_bien}):
        if n['lecture'] == LECTURE_CREANCE:
            faits.append(_fait(id_societe, n['nature'], n['periode'], loyer + provisions, ('flux', ident),
                               mois + '-01', locataire))
    return faits

def _faits_bruts_du_flux(conn, id_transaction, surcharge):
    """Documentation retirée de la version publique."""
    surcharge = surcharge or {}
    ligne = _ligne_flux(conn, id_transaction, surcharge)
    if ligne is None or int(ligne.get('archive') or 0):
        return [], None, None
    locataire, id_bien, id_societe = _locataire_et_societe(conn, ligne.get('id_locataire'))
    if id_societe is None:
        return [], None, None
    existe = bool(id_transaction) and bool(
        ligne_sql(conn, "SELECT 1 AS ok FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)))
    faits, fx = _faits_ir_bruts(conn, ligne, id_societe, locataire, id_bien, surcharge, existe)
    faits += _faits_creance(conn, ligne, id_societe, locataire, id_bien)
    return faits, fx, id_bien

def faits_du_flux(conn, id_transaction, surcharge=None):
    """Documentation retirée de la version publique."""
    from db.fiscal.gestion_deleguee_fiscal import couverts_par_versement
    faits, fx, id_bien = _faits_bruts_du_flux(conn, id_transaction, surcharge)
    if not faits:
        return []
    couvert = fx['id_transaction'] in couverts_par_versement(_versements_du_bien(conn, id_bien), [fx])
    return [f for f in faits if not (couvert and _LECTURE_DE[f['nature']] == LECTURE_ENCAISSEMENT)]

def faits_du_versement(conn, id_versement, surcharge=None):
    """Documentation retirée de la version publique."""
    from db.fiscal.gestion_deleguee_fiscal import couverts_par_versement, recette_versement
    from db.gestion_deleguee import annee_du_versement
    surcharge = surcharge or {}
    base = ligne_sql(conn, "SELECT * FROM versements_gestionnaire WHERE id_versement = ?", (id_versement,)) \
        if id_versement else None
    propose = None
    if not surcharge.get('supprime') and (base is not None or surcharge.get('versement')):
        propose = dict(base or {})
        propose.update(surcharge.get('versement') or {})
    etats = {'avant': base, 'apres': propose}
    for etat in etats.values():
        if etat is not None:
            etat['fiscal'] = annee_du_versement(etat)
    ident = (propose or base or {}).get('id_versement') or id_versement or '__nouveau__'
    faits = {'avant': [], 'apres': []}
    societes = {}
    for id_bien in {e['id_bien'] for e in etats.values() if e is not None}:
        bien = ligne_sql(conn, "SELECT id_bien, id_societe FROM biens WHERE id_bien = ?", (id_bien,))
        if bien and str(bien['id_societe'] or '').strip() and _societe(conn, bien['id_societe']):
            societes[id_bien] = bien['id_societe']

    for cote, etat in etats.items():
        if etat is None or etat['id_bien'] not in societes or etat['fiscal']['annee'] is None:
            continue
        montant = recette_versement(etat)
        if montant:
            id_societe, annee = societes[etat['id_bien']], int(etat['fiscal']['annee'])
            for n in natures_de(conn, id_societe, f"{annee:04d}-06-30", {'id_bien': etat['id_bien']}):
                if n['lecture'] == LECTURE_ENCAISSEMENT:
                    faits[cote].append(_fait(id_societe, n['nature'], n['periode'], montant, ('versement', ident),
                                             f"{annee:04d}-12-31", None))

    for id_bien in sorted(societes):
        autres = _versements_du_bien(conn, id_bien, hors=base['id_versement'] if base else None)
        versions = {cote: autres + ([e] if e is not None and e['id_bien'] == id_bien else [])
                    for cote, e in etats.items()}
        lignes = []
        for f in lignes_sql(conn, "SELECT f.id_transaction FROM flux_financiers f JOIN locataires l "
                                  "ON l.id_locataire = f.id_locataire WHERE l.id_bien_affecte = ? AND f.archive = 0",
                            (id_bien,)):
            brut = _ligne_flux(conn, f['id_transaction'], None)
            lignes.append({'id_transaction': f['id_transaction'], 'mois_facturation': brut['mois_facturation'],
                           'id_locataire': brut['id_locataire'], 'id_bien_flux': id_bien})
        couverts = {cote: couverts_par_versement(v, lignes) for cote, v in versions.items()}
        for id_flux in sorted(couverts['avant'] | couverts['apres']):
            bruts, _fx, _id_bien = _faits_bruts_du_flux(conn, id_flux, None)
            bruts = [f for f in bruts if _LECTURE_DE[f['nature']] == LECTURE_ENCAISSEMENT]
            for cote in ('avant', 'apres'):
                if id_flux not in couverts[cote]:
                    faits[cote] += bruts
    return faits['avant'], faits['apres']
