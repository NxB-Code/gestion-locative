"""Documentation retirée de la version publique."""
import re
from calendar import monthrange
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta

from db.core import fetchone, get_db_context
from db.revision_irl import est_regime_commercial
from services.refus_metier import RefusMetier

MOTIFS_DATES = ('depart_accepte', 'reloue')
_MOIS_DU_MOTIF = {'un_mois': 1, 'trois_mois': 3}
LOTS_HORS_LOGEMENT = ('Parking', 'Cave', 'Terrain', 'Bureaux', 'Local commercial')
CONTRAT_A_VERIFIER = ("La loi de 1989 ne s'applique que si ce lot est loué avec un logement. "
                      "Vérifiez la durée du préavis dans le contrat.")
CONGE_TARDIF = ("Votre congé a été donné trop tard, puis le locataire a donné le sien. La règle est incertaine : ce solde ne compte "
                "aucun loyer après le départ. Renseignez-vous avant de réclamer davantage.")
_NATURES = {'preavis': 'fin du préavis', 'terme': 'fin du bail', 'depart_accepte': 'départ accepté par le bailleur'}

def ligne_du_bail(regime, type_lot, zone_tendue):
    """Documentation retirée de la version publique."""
    from db.gestion import est_preavis_meuble, _texte_simple
    if est_regime_commercial(regime):
        return {'du': False, 'au_choix': False, 'motifs': (), 'question': False, 'article': ''}
    if est_preavis_meuble(regime, type_lot):
        article = 'art. 25-15' if _texte_simple(regime).startswith('mobilit') else 'art. 25-8'
        return {'du': True, 'au_choix': False, 'motifs': MOTIFS_DATES, 'question': False, 'article': article}
    motifs = tuple(_MOIS_DU_MOTIF) + MOTIFS_DATES
    if str(type_lot or '').strip() in LOTS_HORS_LOGEMENT:
        return {'du': False, 'au_choix': True, 'motifs': motifs, 'question': False, 'article': ''}
    return {'du': True, 'au_choix': False, 'motifs': motifs, 'question': bool(zone_tendue), 'article': 'art. 15'}

def _iso(valeur):
    texte = str(valeur or '').strip()[:10]
    try:
        return date.fromisoformat(texte).isoformat() if len(texte) == 10 else ''
    except ValueError:
        return ''

def motif_retenu(loc, ligne):
    """Documentation retirée de la version publique."""
    motif = str(dict(loc).get('motif_fin_loyer') or '').strip()
    if motif not in ligne['motifs']:
        return '', ''
    if motif not in MOTIFS_DATES:
        return motif, ''
    saisie = _iso(dict(loc).get('date_fin_loyer'))
    return (motif, saisie) if saisie else ('', '')

def fin_selon_motif(conge, motif, date_saisie, regime, type_lot, zone_tendue):
    """Documentation retirée de la version publique."""
    from db.gestion import calculer_date_fin_preavis
    if motif in MOTIFS_DATES:
        return date_saisie
    if motif in _MOIS_DU_MOTIF and _iso(conge):
        return (date.fromisoformat(_iso(conge)) + relativedelta(months=_MOIS_DU_MOTIF[motif])).isoformat()
    return calculer_date_fin_preavis(conge, 'Locataire', type_lot, zone_tendue, regime)

def fin_du_preavis(loc, conge, origine, type_lot, zone_tendue, regime=''):
    """Documentation retirée de la version publique."""
    from db.gestion import calculer_date_fin_preavis
    ligne = ligne_du_bail(regime, type_lot, zone_tendue)
    motif, saisie = motif_retenu(loc, ligne) if origine == 'Locataire' and ligne['du'] else ('', '')
    if not motif:
        return calculer_date_fin_preavis(conge, origine, type_lot, zone_tendue, regime)
    return fin_selon_motif(conge, motif, saisie, regime, type_lot, zone_tendue)

def borner_au_terme(loc, ctx, fin):
    """Documentation retirée de la version publique."""
    from db.gestion import duree_reconduction_tacite
    terme = _iso(loc.get('date_expiration_bail'))
    se_reconduit = (not _iso(loc.get('date_conge_bailleur')) and terme
                    and loc.get('renouvellement_tacite') in (1, '1', True)
                    and duree_reconduction_tacite(ctx['regime'], ctx['forme_juridique'], loc.get('date_entree_bail'), terme)[0])
    if terme and not se_reconduit and terme < fin:
        return terme, True
    return fin, False

def conge_bailleur_trop_tard(conge, terme, ctx, entree):
    """Documentation retirée de la version publique."""
    from db.gestion import calculer_date_fin_preavis, duree_reconduction_tacite
    conge, terme = _iso(conge), _iso(terme)
    if not conge or not terme or not _ligne(ctx)['du']:
        return False
    if not duree_reconduction_tacite(ctx['regime'], ctx['forme_juridique'], entree, terme)[0]:
        return False
    return calculer_date_fin_preavis(conge, 'Bailleur', ctx['type_lot'], ctx['zone_tendue'], ctx['regime']) > terme

def message_du_conge(fiche, ctx):
    """Documentation retirée de la version publique."""
    fiche = dict(fiche)
    ligne = _ligne(ctx)
    if not ligne['du']:
        return None
    terme, entree = _iso(fiche.get('date_expiration_bail')), _iso(fiche.get('date_entree_bail'))
    if not terme:
        return None
    fin_du_bail = f"{date.fromisoformat(terme):%d/%m/%Y}"
    conge_b = _iso(fiche.get('date_conge_bailleur'))
    conge_l = _iso(fiche.get('date_conge_locataire'))
    if conge_b:
        if not conge_bailleur_trop_tard(conge_b, terme, ctx, fiche.get('date_entree_bail')):
            return f"Congé du bailleur donné à temps : il prend effet à la fin du bail, le {fin_du_bail}.", 'info'
        texte = "Congé du bailleur reçu trop tard (six mois avant la fin du bail, trois en meublé) : il est nul."
        if not conge_l or conge_l < entree:
            texte += (" Si le locataire reste, videz cette date ; sinon ses loyers s'arrêtent à la fin du bail, "
                      f"le {fin_du_bail}.")
        return texte, 'warning'
    if not conge_l:
        return None
    fin = fin_du_preavis(fiche, conge_l, 'Locataire', ctx['type_lot'], ctx['zone_tendue'], ctx['regime'])
    if not _iso(fin):
        return None
    jours = (date.fromisoformat(terme) - date.fromisoformat(_iso(fin))).days
    if jours <= 30:
        return None
    return (f"ℹ Congé anticipé : fin de préavis le {date.fromisoformat(_iso(fin)):%d/%m/%Y}, soit {jours} jours "
            "avant la fin du bail. Le locataire devra payer le loyer jusqu'à la fin du préavis.", 'info')

def _conge_tardif(loc, ctx, conge):
    """Documentation retirée de la version publique."""
    from db.gestion import calculer_date_fin_preavis
    conge_b, terme = _iso(loc.get('date_conge_bailleur')), _iso(loc.get('date_expiration_bail'))
    if not terme or not conge_b or conge_b >= conge or conge_b < _iso(loc.get('date_entree_bail')):
        return False
    return calculer_date_fin_preavis(conge_b, 'Bailleur', ctx['type_lot'], ctx['zone_tendue'], ctx['regime']) > terme

def _bailleur_d_abord(loc, ctx, conge, depart):
    """Documentation retirée de la version publique."""
    from db.gestion import calculer_date_fin_preavis, est_preavis_meuble
    conge_b = _iso(loc.get('date_conge_bailleur'))
    if not conge_b or conge_b >= conge or conge_b < _iso(loc.get('date_entree_bail')):
        return False
    delai = calculer_date_fin_preavis(conge_b, 'Bailleur', ctx['type_lot'], ctx['zone_tendue'], ctx['regime'])
    terme = _iso(loc.get('date_expiration_bail'))
    if _conge_tardif(loc, ctx, conge):
        return False
    fin = terme or delai
    mois = 3 if est_preavis_meuble(ctx['regime'], ctx['type_lot']) else 6
    return (date.fromisoformat(fin) - relativedelta(months=mois)).isoformat() <= depart <= fin

def _ligne_lue(conn, requete, params):
    """Documentation retirée de la version publique."""
    if conn is None:
        return fetchone(requete, params)
    curseur = conn.execute(requete, params)
    ligne = curseur.fetchone()
    return dict(zip([colonne[0] for colonne in curseur.description], ligne)) if ligne else None

def _veille_du_suivant(loc, depart, fin, conn=None):
    """Documentation retirée de la version publique."""
    bien, moi = loc.get('id_bien_affecte'), loc.get('id_locataire') or ''
    if not bien:
        return ''
    ligne = _ligne_lue(conn, """SELECT MIN(entree) AS entree FROM (
                                  SELECT substr(date_entree_bail, 1, 10) AS entree FROM locataires
                                   WHERE id_bien_affecte = ? AND id_locataire <> ? AND COALESCE(archive, 0) = 0
                                  UNION ALL SELECT substr(date_debut, 1, 10) FROM historique_occupation
                                   WHERE id_bien = ? AND id_locataire <> ?)
                                WHERE entree BETWEEN ? AND ?""", (bien, moi, bien, moi, depart, fin))
    connues = [jour for jour in str(loc.get('suivants_connus') or '').split() if depart <= jour <= fin]
    entree = min([_iso(jour) for jour in [ligne['entree'] if ligne else '', *connues] if _iso(jour)], default='')
    return (date.fromisoformat(entree) - timedelta(days=1)).isoformat() if entree else ''

def calcul_dernier_jour(loc, ctx, depart, conn=None):
    """Documentation retirée de la version publique."""
    loc = dict(loc)
    if loc.get('fin_bail_a_la_sortie') and _iso(loc.get('date_expiration_bail')) == loc['fin_bail_a_la_sortie']:
        loc['date_expiration_bail'] = ''
    if depart and depart < _iso(loc.get('date_entree_bail')):
        loc['date_entree_bail'] = ''
    ligne = ligne_du_bail(ctx['regime'], ctx['type_lot'], ctx['zone_tendue'])
    conge = _iso(loc.get('date_conge_locataire'))
    if conge < _iso(loc.get('date_entree_bail')):
        conge = ''
    motif, saisie = motif_retenu(loc, ligne)
    mobilite = ligne['article'] == 'art. 25-15'
    if not conge or not (ligne['du'] or motif) or (not mobilite and _bailleur_d_abord(loc, ctx, conge, depart)):
        return depart, 'depart'
    fin = fin_selon_motif(conge, motif, saisie, ctx['regime'], ctx['type_lot'], ctx['zone_tendue'])
    if depart and fin > depart and not mobilite and _conge_tardif(loc, ctx, conge):
        return depart, 'incertain'
    fin, bornee = borner_au_terme(loc, ctx, fin)
    raison = 'terme' if bornee else motif if motif in MOTIFS_DATES else 'preavis'
    veille = _veille_du_suivant(loc, depart, fin, conn) if depart and fin > depart else ''
    if veille:
        fin, raison = veille, 'reloue'
    return (fin, raison) if fin > depart else (depart, 'depart')

def _fiche_et_bail(conn, id_locataire):
    """Documentation retirée de la version publique."""
    return _ligne_lue(conn, """SELECT l.*, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
                                      b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
                                      s.forme_juridique AS bail_forme_juridique
                               FROM locataires l LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
                               LEFT JOIN societes s ON s.id_societe = b.id_societe
                               WHERE l.id_locataire = ?""", (id_locataire,))

def _depart_sur(conn, fiche):
    """Documentation retirée de la version publique."""
    lu = _ligne_lue(conn, """SELECT date_fin AS jour FROM historique_occupation
                             WHERE id_locataire = ? AND date_fin IS NOT NULL AND date_fin != ''
                             ORDER BY id DESC LIMIT 1""", (fiche['id_locataire'],))
    lu = lu or _ligne_lue(conn, """SELECT date_remise_cles AS jour FROM restitutions_dg
                                   WHERE id_locataire = ? AND date_remise_cles IS NOT NULL AND date_remise_cles != ''
                                   ORDER BY rowid DESC LIMIT 1""", (fiche['id_locataire'],))
    entree = _iso(fiche.get('date_entree_bail'))
    jour = _iso(lu['jour']) if lu else ''
    if jour and jour >= entree:
        return jour
    if str(fiche.get('statut_locataire') or '').strip() == 'Sorti':
        terme = _iso(fiche.get('date_expiration_bail'))
        return terme if terme and terme >= entree else ''
    return ''

def fiche_du_depart(loc, depart, conn=None):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import fiche_pour_mois
    if not (loc.get('id_locataire') and depart):
        return loc
    if conn is None:
        with get_db_context() as lecture:
            return fiche_du_depart(loc, depart, lecture)
    en_base = _ligne_lue(conn, "SELECT date_expiration_bail FROM locataires WHERE id_locataire = ?", (loc['id_locataire'],))
    if en_base is None:
        return loc
    try:
        return fiche_pour_mois(conn, dict(loc, **en_base), depart[:7])
    except RefusMetier:
        return loc

def _regle(conn, id_locataire, depart, motif, date_fin):
    """Documentation retirée de la version publique."""
    from db.gestion import contexte_bail_locataire
    fiche = _fiche_et_bail(conn, id_locataire)
    if fiche is None:
        return None, '', '', '', ''
    if motif is not None:
        fiche['motif_fin_loyer'] = motif
    if date_fin is not None:
        fiche['date_fin_loyer'] = date_fin
    depart = _iso(depart) or _depart_sur(conn, fiche)
    if not depart:
        return fiche, '', '', '', ''
    ctx = contexte_bail_locataire(fiche)
    jour, raison = calcul_dernier_jour(fiche_du_depart(fiche, depart, conn), ctx, depart, conn)
    article = '' if raison in ('depart', 'incertain', 'terme') else ligne_du_bail(ctx['regime'], ctx['type_lot'], ctx['zone_tendue'])['article']
    return fiche, depart, jour, raison, article

def texte_du(jour, raison, article):
    """Documentation retirée de la version publique."""
    if raison in ('', 'depart'):
        return ''
    if raison == 'incertain':
        return CONGE_TARDIF
    du = date.fromisoformat(jour)
    debut = f"Loyer dû jusqu'au {du:%d/%m/%Y} : "
    if raison == 'reloue':
        return debut + f"logement reloué le {du + timedelta(days=1):%d/%m/%Y}."
    loi = f" (loi du 6 juillet 1989, {article})" if article and raison != 'terme' else ''
    return debut + _NATURES[raison] + loi + '.'

def dernier_jour_du(id_locataire, depart=None, *, motif=None, date_fin=None, conn=None):
    """Documentation retirée de la version publique."""
    if conn is None:
        from db.operations import date_depart_fiscale
        depart = depart or date_depart_fiscale(id_locataire)
        with get_db_context() as lecture:
            return dernier_jour_du(id_locataire, depart, motif=motif, date_fin=date_fin, conn=lecture)
    _, _, jour, raison, article = _regle(conn, id_locataire, depart, motif, date_fin)
    return {'date': jour, 'raison': raison, 'article': article, 'texte': texte_du(jour, raison, article)}

def arret_du_loyer(flux):
    """Documentation retirée de la version publique."""
    note = re.search(r'Prorata (\d+)/\d+ jours \([^)]*(?:sortie|fin de préavis|fin du bail) le (\d{2})/(\d{2})/(\d{4})',
                     flux.get('notes_paiement') or '')
    return (int(note[1]), '-'.join((note[4], note[3], note[2]))) if note else None

def jours_deja_couverts(flux, fiche, date_sortie, date_due):
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_prorata_loyer, fiche_de_sortie
    arret = arret_du_loyer(flux)
    if arret and arret[1] < date_due:
        return arret[0]
    mois = date_due[:7]
    if date_due > date_sortie.isoformat() and mois == date_sortie.strftime('%Y-%m'):
        au_depart = calculer_prorata_loyer(dict(fiche_de_sortie(fiche, date_sortie), id_locataire=None), mois)
        if au_depart.get('appliquer') and (flux.get('loyer_hc_appele'), flux.get('charges_appelees')) == (
                au_depart['loyer_prorata'], au_depart['charges_prorata']):
            return au_depart['jours_occupes']
    return None

def montants_du_mois_coupe(flux, loyer, charges, couverts):
    """Documentation retirée de la version publique."""
    appeles = (flux.get('loyer_hc_appele') or 0, flux.get('charges_appelees') or 0)
    if couverts is not None or appeles == (0, 0):
        return loyer, charges
    return min(loyer, appeles[0]), min(charges, appeles[1])

def part_figee_du_mois_coupe(flux, charges, couverts, jours, jours_du_loyer):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import part_charges_figee_au_prorata
    if couverts is None and charges == (flux.get('charges_appelees') or 0):
        return None
    return part_charges_figee_au_prorata(flux, jours, jours_du_loyer)

def _ramener_au_jour(flux, fiche_du, date_sortie, date_due):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import tva_figee_pour_loyer
    from db.loyers import calculer_prorata_loyer, fiche_de_sortie, get_montants_appel_locataire
    from db.ventilation_loyers import appel_propre_flux, remise_flux
    jour_du = date.fromisoformat(date_due)
    nb_jours = monthrange(jour_du.year, jour_du.month)[1]
    calcul = calculer_prorata_loyer(dict(fiche_de_sortie(fiche_du, jour_du), id_locataire=None), date_due[:7])
    if calcul.get('appliquer'):
        loyer, charges = calcul['loyer_prorata'], calcul['charges_prorata']
        premier, dernier = calcul['premier_jour'], calcul['dernier_jour']
    else:
        loyer, charges = get_montants_appel_locataire(fiche_du)
        premier, dernier = 1, nb_jours
    couverts = jours_deja_couverts(flux, fiche_du, date_sortie, date_due)
    loyer, charges = montants_du_mois_coupe(flux, loyer, charges, couverts)
    montants = (flux.get('loyer_hc_appele') or 0, flux.get('charges_appelees') or 0)
    if (couverts is None and jour_du.day == nb_jours) or montants in ((0, 0), (loyer, charges)):
        return flux
    lu = dict({'remise_base': 0, 'remise_taxe': 0, 'tva_appelee': 0, 'taux_tva_pdm': None, 'tva_base_ht': None}, **flux)
    part = part_figee_du_mois_coupe(lu, charges, couverts, dernier - premier + 1, couverts or nb_jours - premier + 1)
    tva = tva_figee_pour_loyer(lu, loyer, part=part)
    plein = appel_propre_flux(lu) + remise_flux(lu)
    remise = max(0, remise_flux(lu) - max(0, plein - (loyer + charges + tva)))
    ramene = dict(flux, loyer_hc_appele=loyer, charges_appelees=charges)
    for colonne, valeur in (('tva_appelee', tva), ('remise_base', remise), ('remise_taxe', 0)):
        if colonne in flux:
            ramene[colonne] = valeur
    return ramene

def completer_mois_d_avant(flux, fiche, depart, mois_du, conn=None, bail_illisible_admis=False):
    """Documentation retirée de la version publique."""
    mois = (flux.get('mois_facturation') or '')[:7]
    if not mois or mois >= mois_du or not (arret_du_loyer(flux) or mois == depart[:7]):
        return flux
    if conn is None:
        with get_db_context() as lecture:
            return completer_mois_d_avant(flux, fiche, depart, mois_du, lecture, bail_illisible_admis)
    fin = date(int(mois[:4]), int(mois[5:]), monthrange(int(mois[:4]), int(mois[5:]))[1]).isoformat()
    return _ramener_au_jour(flux, _fiche_du_mois(conn, fiche, mois, bail_illisible_admis), date.fromisoformat(depart), fin)

def _fiche_du_mois(conn, fiche, mois, bail_illisible_admis):
    from db.loyer_du_bail import fiche_pour_mois
    try:
        return fiche_pour_mois(conn, fiche, mois)
    except RefusMetier:
        if not bail_illisible_admis:
            raise
        return fiche

def loyers_dus(id_locataire, loyers, depart=None, *, motif=None, date_fin=None, conn=None, bail_illisible_admis=False):
    """Documentation retirée de la version publique."""
    if conn is None:
        from db.operations import date_depart_fiscale
        depart = depart or date_depart_fiscale(id_locataire)
        with get_db_context() as lecture:
            return loyers_dus(id_locataire, loyers, depart, motif=motif, date_fin=date_fin, conn=lecture,
                              bail_illisible_admis=bail_illisible_admis)
    copies = [dict(flux) for flux in loyers]
    fiche, depart, date_due, _, _ = _regle(conn, id_locataire, depart, motif, date_fin)
    if not date_due:
        return copies
    mois_du = date_due[:7]
    fiche_du = None
    for rang, flux in enumerate(copies):
        mois = flux.get('mois_facturation') or ''
        if mois > mois_du:
            for colonne in ('loyer_hc_appele', 'charges_appelees', 'tva_appelee', 'remise_base', 'remise_taxe'):
                if colonne in flux:
                    flux[colonne] = 0
        elif mois == mois_du:
            fiche_du = fiche_du or _fiche_du_mois(conn, fiche, mois_du, bail_illisible_admis)
            copies[rang] = _ramener_au_jour(flux, fiche_du, date.fromisoformat(depart), date_due)
        else:
            copies[rang] = completer_mois_d_avant(flux, fiche, depart, mois_du, conn, bail_illisible_admis)
    return copies

LIBELLES_MOTIFS = {'': 'Selon le logement', 'un_mois': 'Un mois : la lettre donne et justifie un motif prévu par la loi',
                   'trois_mois': 'Trois mois : la lettre ne donne pas de motif',
                   'depart_accepte': 'Départ plus tôt accepté par le bailleur', 'reloue': 'Logement reloué'}
QUESTION_MOTIF = 'La lettre précise-t-elle son motif et le justifie-t-elle ?'
QUESTION_SANS_REPONSE = f'Répondez à la question « {QUESTION_MOTIF} » : la fiche n\'est pas enregistrée.'
_REPONSES = {'oui': 'un_mois', 'non': 'trois_mois', 'nsp': ''}
MOTIFS_D_UN_MOIS = ("Motifs prévus par la loi : logement en zone tendue, premier emploi, mutation, perte d'emploi ou nouvel emploi "
                    "après une perte d'emploi, santé avec certificat médical, violences dans le couple ou sur un enfant, RSA ou "
                    "AAH, logement social attribué.")

def _ligne(ctx):
    return ligne_du_bail(ctx['regime'], ctx['type_lot'], ctx['zone_tendue'])

def phrase_a_verifier(fiche, ctx):
    """Documentation retirée de la version publique."""
    conge = _iso(fiche.get('date_conge_locataire'))
    ligne = _ligne(ctx)
    if not (ligne['question'] and conge) or motif_retenu(fiche, ligne)[0]:
        return ''
    trois = date.fromisoformat(conge) + relativedelta(months=3)
    return ("Un mois seulement si la lettre demande ce préavis pour la zone tendue (l'adresse du logement suffit) ou justifie "
            f"un autre motif de la loi ; sinon trois mois, jusqu'au {trois:%d/%m/%Y}. Vérifiez la lettre.")

def motifs_d_un_mois(ctx):
    """Documentation retirée de la version publique."""
    ligne = _ligne(ctx)
    return MOTIFS_D_UN_MOIS if ligne['du'] and 'un_mois' in ligne['motifs'] else ''

def choix_a_la_sortie(fiche, ctx, motif=None, date_fin=None):
    """Documentation retirée de la version publique."""
    fiche = dict(fiche)
    ligne = _ligne(ctx)
    conge = _iso(fiche.get('date_conge_locataire'))
    if not conge or conge < _iso(fiche.get('date_entree_bail')) or not ligne['motifs']:
        return None
    if motif is not None:
        fiche.update(motif_fin_loyer=motif, date_fin_loyer=date_fin or '')
    retenu = str(fiche.get('motif_fin_loyer') or '')
    retenu = retenu if retenu in ligne['motifs'] else ''
    return {'choix': [(code, LIBELLES_MOTIFS[code]) for code in ('',) + ligne['motifs']], 'motif': retenu,
            'date': _iso(fiche.get('date_fin_loyer')) if retenu in MOTIFS_DATES else '',
            'a_verifier': phrase_a_verifier(fiche, ctx), 'motifs_d_un_mois': motifs_d_un_mois(ctx)}

def aides_de_la_date_de_sortie(fiche, ctx):
    """Documentation retirée de la version publique."""
    from db.gestion import _est_precaire
    fiche = dict(fiche)
    if _est_precaire(ctx['regime']):
        date_a_taper = 'Fin du bail, pas le jour des clés.'
    elif est_regime_commercial(ctx['regime']):
        date_a_taper = ("Date d'effet du congé, ou de l'accord qui met fin au bail, pas le jour des clés : attendez cette date "
                        "pour enregistrer la sortie.")
    else:
        date_a_taper = 'Date réelle de remise des clés / libération du logement.'
    ligne, entree = _ligne(ctx), _iso(fiche.get('date_entree_bail'))

    def _note(champ):
        jour = _iso(fiche.get(champ))
        return bool(jour) and jour >= entree

    conge, deces = '', ''
    present = str(fiche.get('statut_locataire') or '').strip() != 'Sorti'
    if present and ligne['du'] and not (_note('date_conge_locataire') or _note('date_conge_bailleur')):
        conge = ("Aucun congé sur sa fiche : le loyer s'arrête à la date de sortie. Vous avez reçu sa lettre ? Tapez d'abord sa "
                 "date sur la fiche.")
    if present and ligne['article'] == 'art. 15':
        if _note('date_conge_locataire'):
            deces = ('Si personne ne reprend le bail, tapez le jour du décès et choisissez « Départ plus tôt accepté par le '
                     'bailleur », à cette même date.')
        else:
            deces = 'Si personne ne reprend le bail, tapez le jour du décès, sans saisir de congé.'
    return {'date': date_a_taper, 'conge': conge, 'deces': deces}

def refus_du_motif(fiche, ctx, motif, date_fin, depart):
    """Documentation retirée de la version publique."""
    ligne = _ligne(ctx)
    if motif not in MOTIFS_DATES or motif not in ligne['motifs']:
        return ''
    saisie = _iso(date_fin)
    if not saisie:
        return "Indiquez la date jusqu'à laquelle le loyer est dû : ce motif la demande."
    jour = date.fromisoformat(saisie)
    if saisie < _iso(depart):
        return f"La date du préavis ({jour:%d/%m/%Y}) est avant le départ : corrigez-la."
    conge = _iso(fiche.get('date_conge_locataire'))
    mois = 3 if 'un_mois' in ligne['motifs'] else 1
    if conge:
        butoir = date.fromisoformat(conge) + relativedelta(months=mois)
        if jour > butoir:
            return (f"La date du préavis ({jour:%d/%m/%Y}) dépasse la fin du préavis ({butoir:%d/%m/%Y}) : "
                    "corrigez-la.")
    return ''

def motifs_de_la_fiche(fiche, ctx):
    """Documentation retirée de la version publique."""
    ligne = _ligne(ctx)
    codes = [code for code in ('', 'un_mois', 'trois_mois') if not code or code in ligne['motifs']]
    retenu = str(fiche.get('motif_fin_loyer') or '')
    if retenu in ligne['motifs'] and retenu not in codes:
        codes.append(retenu)
    return [(code, LIBELLES_MOTIFS[code]) for code in codes] if len(codes) > 1 else []

def question_posee(conge, ancien_conge, ctx):
    """Documentation retirée de la version publique."""
    return bool(_iso(conge)) and _iso(conge) != _iso(ancien_conge) and _ligne(ctx)['question']

def motif_a_ecrire(formulaire, ancien, ctx):
    """Documentation retirée de la version publique."""
    conge = formulaire.get('date_conge_locataire')
    if not _iso(conge):
        return '', '', False
    if question_posee(conge, ancien.get('date_conge_locataire'), ctx):
        reponse = formulaire.get('question_motif')
        return (_REPONSES[reponse], '', False) if reponse in _REPONSES else ('', '', True)
    motif = formulaire.get('motif_fin_loyer')
    motif = str(ancien.get('motif_fin_loyer') or '') if motif is None else motif
    motif = motif if motif in LIBELLES_MOTIFS else ''
    return motif, str(ancien.get('date_fin_loyer') or '') if motif in MOTIFS_DATES else '', False
