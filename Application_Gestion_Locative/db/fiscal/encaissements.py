"""Documentation retirée de la version publique."""
import datetime

from db.core import fetchall

_TAILLE_LOT = 400

SOURCE_BANQUE = 'banque'
SOURCE_DETAIL = 'detail'
SOURCE_ENCAISSEMENT = 'encaissement'
SOURCE_SANS_DATE = 'sans_date'
SOURCE_NON_PROUVE = 'non_prouve'

MOTIF_DATE = 'date_non_prouvee'
MOTIF_MONTANT = 'montant_different'

def annee_depuis_date_iso(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if len(texte) != 10:
        return None
    try:
        return datetime.datetime.strptime(texte, '%Y-%m-%d').year
    except ValueError:
        return None

def annee_depuis_mois(mois):
    """Documentation retirée de la version publique."""
    texte = str(mois or '')
    if len(texte) >= 5 and texte[4] == '-' and texte[:4].isdigit():
        return int(texte[:4])
    return None

def _entier(valeur):
    """Documentation retirée de la version publique."""
    try:
        return int(round(float(valeur or 0)))
    except (TypeError, ValueError):
        return 0

def _par_lots(identifiants):
    identifiants = sorted(identifiants)
    for i in range(0, len(identifiants), _TAILLE_LOT):
        yield identifiants[i:i + _TAILLE_LOT]

def charger_paiements(ids_flux, conn=None):
    """Documentation retirée de la version publique."""
    ids = set(ids_flux)
    banque = {}
    details = {}
    lire = fetchall if conn is None else (
        lambda requete, params=(): [dict(r) for r in conn.execute(requete, params).fetchall()])
    for lot in _par_lots(ids):
        marques = ','.join('?' * len(lot))
        from db.regularisation_paiements import SQL_PART_DU_RELEVE
        lignes = lire(
            "SELECT id_ligne, date_operation, id_transaction, id_transaction_matched,"
            f"       {SQL_PART_DU_RELEVE} AS montant"
            "  FROM releve_bancaire"
            " WHERE statut LIKE 'Rapproch%'"
            f"   AND (id_transaction IN ({marques})"
            f"        OR id_transaction_matched IN ({marques}))",
            tuple(lot) + tuple(lot))
        for ligne in lignes:
            for colonne in ('id_transaction', 'id_transaction_matched'):
                id_flux = ligne[colonne]
                if id_flux in ids:
                    banque.setdefault(id_flux, {})[ligne['id_ligne']] = (
                        ligne['date_operation'], _entier(ligne['montant']))
        for det in lire(
                "SELECT id_transaction, date_paiement, montant_paye"
                f"  FROM flux_paiements_details WHERE id_transaction IN ({marques})",
                tuple(lot)):
            details.setdefault(det['id_transaction'], []).append(
                (det['date_paiement'], _entier(det['montant_paye'])))
    return banque, details

def date_iso_canonique(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()
    if len(texte) != 10:
        return None
    try:
        return datetime.datetime.strptime(texte, '%Y-%m-%d').date().isoformat()
    except ValueError:
        return None

def date_repli_mois(mois):
    """Documentation retirée de la version publique."""
    annee = annee_depuis_mois(mois)
    if annee is None:
        return None
    texte = str(mois)
    if len(texte) >= 7 and texte[5:7].isdigit() and 1 <= int(texte[5:7]) <= 12:
        return f'{annee:04d}-{texte[5:7]}-01'
    return f'{annee:04d}-01-01'

def _agreger_par_date(couples, encaisse):
    """Documentation retirée de la version publique."""
    par_date = {}
    total = 0
    for date_txt, montant in couples:
        date_iso = date_iso_canonique(date_txt)
        if date_iso is None:
            return None
        par_date[date_iso] = par_date.get(date_iso, 0) + montant
        total += montant
    if not par_date or total != encaisse:
        return None
    return par_date

def _annees_de(par_date):
    """Documentation retirée de la version publique."""
    par_annee = {}
    for date_iso, montant in par_date.items():
        annee = int(date_iso[:4])
        par_annee[annee] = par_annee.get(annee, 0) + montant
    return par_annee

def paiements_datees_du_flux(fx, banque, details):
    """Documentation retirée de la version publique."""
    encaisse = _entier(fx.get('total_encaisse_reel'))
    if encaisse == 0:
        return None, {}, None
    id_flux = fx.get('id_transaction')

    lignes_banque = list(banque.get(id_flux, {}).values())
    par_date = _agreger_par_date(lignes_banque, encaisse)
    if par_date is not None:
        return SOURCE_BANQUE, par_date, None

    lignes_detail = details.get(id_flux, [])
    par_date = _agreger_par_date(lignes_detail, encaisse)
    if par_date is not None:
        return SOURCE_DETAIL, par_date, None

    mois = fx.get('mois_facturation')
    annee_mois = annee_depuis_mois(mois)
    repli = date_repli_mois(mois)
    date_enc = date_iso_canonique(fx.get('date_encaissement'))

    if lignes_banque or lignes_detail:
        cle = repli if annee_mois is not None else date_enc
        if cle is None:
            return SOURCE_NON_PROUVE, {}, MOTIF_MONTANT
        return SOURCE_NON_PROUVE, {cle: encaisse}, MOTIF_MONTANT

    if date_enc is not None:
        if annee_mois is None or int(date_enc[:4]) == annee_mois:
            return SOURCE_ENCAISSEMENT, {date_enc: encaisse}, None

        return SOURCE_NON_PROUVE, {repli: encaisse}, MOTIF_DATE

    if annee_mois is not None:
        return SOURCE_SANS_DATE, {repli: encaisse}, None
    return SOURCE_SANS_DATE, {}, None

def tva_par_annee_du_flux(fx, par_date):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import parts_tva_encaissees
    return _annees_de(parts_tva_encaissees(fx, par_date))

def ventiler_flux(fx, par_annee, tva_par_annee):
    """Documentation retirée de la version publique."""
    par_annee = {annee: paye - tva_par_annee[annee] for annee, paye in par_annee.items()}
    loyer_hc = _entier(fx.get('loyer_hc_appele'))
    charges_mois = _entier(fx.get('charges_appelees'))
    encaisse = sum(par_annee.values())
    appels_propres = loyer_hc + charges_mois
    resultat = {}
    if not (appels_propres > 0 and encaisse != 0):
        for annee, paye in par_annee.items():
            resultat[annee] = (paye, 0)
        return resultat
    part_totale = (encaisse * loyer_hc) // appels_propres
    annees = sorted(par_annee)
    deja = 0
    for rang, annee in enumerate(annees):
        paye = par_annee[annee]
        if rang < len(annees) - 1:
            part = (paye * loyer_hc) // appels_propres
        else:
            part = part_totale - deja
        deja += part
        resultat[annee] = (part, paye - part)
    return resultat

def repartir_pour_annee(flux_rows, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    banque, details = charger_paiements(
        fx['id_transaction'] for fx in flux_rows)
    loyers_bruts = 0
    provisions = 0
    concernes = []
    sans_date_mois = []
    sans_date_montant = 0
    confirmer_mois = []
    confirmer_montant = 0
    confirmer_motifs = {MOTIF_DATE: 0, MOTIF_MONTANT: 0}
    ailleurs = {'nb': 0, 'montant': 0}
    ici = {'nb': 0, 'montant': 0}
    trop_nb = 0
    trop_excedent = 0
    for fx in flux_rows:
        source, par_date, motif = paiements_datees_du_flux(fx, banque, details)
        par_annee = _annees_de(par_date)
        annee_facturee = annee_depuis_mois(fx.get('mois_facturation'))
        facture_ici = annee_facturee == annee
        paye_ici = annee in par_annee
        if facture_ici or paye_ici:
            concernes.append(fx['id_transaction'])
        if paye_ici:
            part_loyer, part_provisions = ventiler_flux(fx, par_annee, tva_par_annee_du_flux(fx, par_date))[annee]
            loyers_bruts += part_loyer
            provisions += part_provisions
        if facture_ici and source == SOURCE_SANS_DATE and par_annee:
            sans_date_mois.append(fx.get('mois_facturation'))
            sans_date_montant += par_annee.get(annee, 0)
        if facture_ici and motif is not None and par_annee:
            confirmer_mois.append(fx.get('mois_facturation'))
            confirmer_montant += par_annee.get(annee, 0)
            confirmer_motifs[motif] += 1
        if facture_ici:
            ailleurs_montant = sum(m for a, m in par_annee.items() if a != annee)
            if ailleurs_montant:
                ailleurs['nb'] += 1
                ailleurs['montant'] += ailleurs_montant
            encaisse = _entier(fx.get('total_encaisse_reel'))

            from db.ventilation_loyers import appel_propre_flux
            du = appel_propre_flux(fx) + max(_entier(fx.get('report_mois_precedent')), 0)
            if encaisse > du:
                trop_nb += 1
                trop_excedent += encaisse - du
        elif paye_ici:
            ici['nb'] += 1
            ici['montant'] += par_annee[annee]
    return {
        'loyers_bruts': loyers_bruts,
        'provisions': provisions,
        'concernes': concernes,
        'sans_date': {
            'nb': len(sans_date_mois),
            'montant': sans_date_montant,
            'mois': sorted(sans_date_mois),
        },
        'a_confirmer': {
            'nb': len(confirmer_mois),
            'montant': confirmer_montant,
            'mois': sorted(confirmer_mois),
            'motifs': confirmer_motifs,
        },
        'hors_annee': {
            'factures_payes_ailleurs': ailleurs,
            'payes_ici_factures_ailleurs': ici,
        },
        'trop_percus': {'nb': trop_nb, 'excedent': trop_excedent},
    }

def ventiler_flux_par_date(fx, par_date):
    """Documentation retirée de la version publique."""
    from db.ventilation_loyers import parts_tva_encaissees
    parts = parts_tva_encaissees(fx, par_date)
    hors_tva = {d: paye - parts[d] for d, paye in par_date.items()}
    annuel = ventiler_flux(fx, _annees_de(par_date), _annees_de(parts))
    appels_propres = (_entier(fx.get('loyer_hc_appele'))
                      + _entier(fx.get('charges_appelees')))
    loyer_hc = _entier(fx.get('loyer_hc_appele'))
    proportionnel = appels_propres > 0 and sum(hors_tva.values()) != 0
    resultat = {}
    for annee, (part_annee, _provisions_annee) in annuel.items():
        dates = sorted(d for d in par_date if int(d[:4]) == annee)
        deja = 0
        for rang, date_iso in enumerate(dates):
            paye = hors_tva[date_iso]
            if not proportionnel:
                part = paye
            elif rang < len(dates) - 1:
                part = (paye * loyer_hc) // appels_propres
            else:
                part = part_annee - deja
            deja += part
            resultat[date_iso] = (part, paye - part)
    return resultat

def _temoin_vide():
    return {'nb': 0, 'montant': 0, 'mois': []}

def encaisse_par_periode(flux_rows, debut, fin, par_flux=False):
    """Documentation retirée de la version publique."""
    d0 = date_iso_canonique(debut)
    d1 = date_iso_canonique(fin)
    if d0 is None or d1 is None or d0 > d1:
        raise ValueError(f'periode invalide : {debut!r} -> {fin!r}')
    flux_rows = list(flux_rows)
    banque, details = charger_paiements(fx['id_transaction'] for fx in flux_rows)
    loyer = 0
    provisions = 0
    ttc = 0
    sans_date = _temoin_vide()
    a_confirmer = _temoin_vide()
    a_confirmer['motifs'] = {MOTIF_DATE: 0, MOTIF_MONTANT: 0}
    liste_par_flux = []
    for fx in flux_rows:
        source, par_date, motif = paiements_datees_du_flux(fx, banque, details)

        if not any(d0 <= date_iso <= d1 for date_iso in par_date):
            continue
        flux_loyer = flux_prov = flux_paye = 0
        flux_dans_periode = False
        for date_iso, (part, prov) in ventiler_flux_par_date(fx, par_date).items():
            if d0 <= date_iso <= d1:
                loyer += part
                provisions += prov
                ttc += par_date[date_iso]
                flux_loyer += part
                flux_prov += prov
                flux_paye += par_date[date_iso]
                flux_dans_periode = True
        if par_flux and flux_dans_periode:
            liste_par_flux.append({
                'id_transaction': fx['id_transaction'],
                'id_locataire': fx.get('id_locataire'),
                'loyer_appele': _entier(fx.get('loyer_hc_appele')),
                'provisions_appelees': _entier(fx.get('charges_appelees')),
                'paye': flux_paye, 'loyer': flux_loyer, 'provisions': flux_prov,
                'tva': flux_paye - flux_loyer - flux_prov,
            })
        repli = date_repli_mois(fx.get('mois_facturation'))
        if repli is None or repli not in par_date or not (d0 <= repli <= d1):
            continue
        if source == SOURCE_SANS_DATE:
            temoin = sans_date
        elif motif is not None:
            temoin = a_confirmer
            a_confirmer['motifs'][motif] += 1
        else:
            continue
        temoin['nb'] += 1
        temoin['montant'] += par_date[repli]
        temoin['mois'].append(fx.get('mois_facturation'))
    sans_date['mois'].sort()
    a_confirmer['mois'].sort()
    resultat = {
        'loyer': loyer,
        'provisions': provisions,
        'tva': ttc - loyer - provisions,
        'ttc': ttc,
        'temoins': {'sans_date': sans_date, 'a_confirmer': a_confirmer},
    }
    if par_flux:
        resultat['par_flux'] = liste_par_flux
    return resultat

def encaisse_societe(id_societe, debut, fin=None, id_bien=None, par_flux=False):
    """Documentation retirée de la version publique."""
    if fin is None:
        annee = int(debut)
        debut, fin = f'{annee:04d}-01-01', f'{annee:04d}-12-31'
    from db.ventilation_loyers import sql_tva_figee
    colonnes = (
        "SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,"
        "       f.loyer_hc_appele, f.charges_appelees, f.remise_base, f.remise_taxe,"
        "       f.report_mois_precedent,"
        "       f.total_encaisse_reel, f.id_locataire, b.id_bien AS id_bien_flux,"
        f"       {sql_tva_figee('f')}"
        "  FROM flux_financiers f"
        "  JOIN locataires l ON l.id_locataire = f.id_locataire"
        "  JOIN biens b ON b.id_bien = l.id_bien_affecte"
        " WHERE b.id_societe = ?"
        "   AND f.archive = 0")
    if id_bien is None:
        flux = fetchall(colonnes, (id_societe,))
    else:
        flux = fetchall(colonnes + " AND b.id_bien = ?", (id_societe, id_bien))
    if par_flux:
        return encaisse_par_periode(flux, debut, fin, par_flux=True)
    return encaisse_par_periode(flux, debut, fin)
