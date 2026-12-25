"""Documentation retirée de la version publique."""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import re
from dateutil.relativedelta import relativedelta
from services.refus_metier import RefusMetier, message_pour_utilisateur

TERRITOIRES = {
    'continental': ('001515333', 'Métropole hors Corse'),
    'corse': ('010760507', 'Corse'),
    'article73': ('010760509', "Collectivités de l’article 73"),
}

def territoire_contrat_irl(id_locataire):
    """Documentation retirée de la version publique."""
    from db.core import fetchone
    ligne = fetchone('SELECT territoire FROM contrats_revision_irl WHERE id_locataire=?', (id_locataire,))
    return ligne['territoire'] if ligne else None

def migrer_revision_irl(conn):

    conn.execute('''CREATE TABLE IF NOT EXISTS contrats_revision_irl (
        id_locataire TEXT PRIMARY KEY REFERENCES locataires(id_locataire),
        clause INTEGER, territoire TEXT, trimestre TEXT,
        premiere_echeance TEXT, premiere_annee_indice INTEGER,
        date_contrat_regime TEXT, date_demande TEXT,
        source_contrat TEXT
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS series_irl_verifiees (
        territoire TEXT NOT NULL, trimestre TEXT NOT NULL, annee INTEGER NOT NULL,
        valeur TEXT NOT NULL, publie_le TEXT NOT NULL, source TEXT NOT NULL,
        verifie INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (territoire,trimestre,annee)
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS preuves_revision_irl (
        id_revision INTEGER PRIMARY KEY REFERENCES historique_revisions(id_revision),
        contenu TEXT NOT NULL
    )''')

    observations = [
        (2021,'T1','2021-04-15','130.69','130.69','130.69'),
        (2021,'T2','2021-07-13','131.12','131.12','131.12'),
        (2021,'T3','2021-10-15','131.67','131.67','131.67'),
        (2021,'T4','2022-01-14','132.62','132.62','132.62'),
        (2022,'T1','2022-04-15','133.93','133.93','133.93'),
        (2022,'T2','2022-07-13','135.84','135.84','135.84'),
        (2022,'T3','2022-10-14','136.27','134.30','134.96'),
        (2022,'T4','2023-01-13','137.26','135.27','135.93'),
        (2023,'T1','2023-04-14','138.61','136.60','137.27'),
        (2023,'T2','2023-07-13','140.59','138.55','139.23'),
        (2023,'T3','2023-10-13','141.03','136.98','138.33'),
        (2023,'T4','2024-01-12','142.06','137.97','139.32'),
        (2024,'T1','2024-04-12','143.46','139.33','140.70'),
        (2024,'T2','2024-07-12','145.17','143.07','143.77'),
        (2024,'T3','2024-10-15','144.51','140.36','141.74'),
        (2024,'T4','2025-01-15','144.64','140.48','141.86'),
        (2025,'T1','2025-04-15','145.47','141.28','142.67'),
        (2025,'T2','2025-07-11','146.68','144.56','145.27'),
    ]
    for annee,trimestre,publication,*valeurs in observations:
        source = '6466841' if (annee,trimestre) <= (2022,'T2') else '8608932'
        if (annee,trimestre) == (2022,'T3'):
            source = '6542469'
        for territoire,valeur in zip(TERRITOIRES,valeurs):
            conn.execute('INSERT OR IGNORE INTO series_irl_verifiees VALUES (?,?,?,?,?,?,1)',
                (territoire,trimestre,annee,valeur,publication,'https://www.insee.fr/fr/statistiques/' + source))

def migrer_notification_irl(conn):
    """Documentation retirée de la version publique."""
    colonnes = {r[1] for r in conn.execute('PRAGMA table_info(contrats_revision_irl)')}
    if 'source_notification' not in colonnes:
        conn.execute("ALTER TABLE contrats_revision_irl ADD COLUMN source_notification TEXT DEFAULT ''")

def calcul_ratio(loyer, reference, nouveau):
    """Documentation retirée de la version publique."""
    try:
        base, ref, ind = map(lambda v: Decimal(str(v)), (loyer, reference, nouveau))
        if not all(x.is_finite() for x in (base, ref, ind)):
            return None, None, False
        if base < 0 or base != base.to_integral_value() or ref <= 0 or ind <= 0:
            return None, None, False
        montant = int((base * ind / ref).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        taux = float(((ind / ref - 1) * 100).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
        return montant, taux, False
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None, None, False

LIBELLE_DERNIER_RENOUVELLEMENT = 'Dernière reconduction ou dernier renouvellement du bail (fiche locataire)'
LIBELLE_EXPIRATION_BAIL = 'Date d’expiration du bail (fiche locataire)'
LIBELLE_DATE_REGIME = 'Date de conclusion ou de dernière reconduction / renouvellement du contrat'
ECRAN_REFERENCES = 'Références du bail / série INSEE'

def est_regime_commercial(regime):
    """Documentation retirée de la version publique."""
    texte = (regime or '').strip().lower()
    return texte.startswith('commercial') or texte in ('précaire', 'precaire')

def aujourdhui():
    """Documentation retirée de la version publique."""
    return date.today()

def valider_dates_bail(entree, ancien_renouvellement, ancienne_expiration,
                       nouveau_renouvellement, nouvelle_expiration, aujourd_hui):
    """Documentation retirée de la version publique."""
    renouvellement_change = nouveau_renouvellement != ancien_renouvellement
    expiration_change = nouvelle_expiration != ancienne_expiration
    if not (renouvellement_change or expiration_change):
        return
    jour_entree = _jour_ou_none(entree) if entree else None
    renouvellement = expiration = None
    if nouveau_renouvellement:
        if not renouvellement_change:

            renouvellement = _jour_ou_none(nouveau_renouvellement)
        else:
            renouvellement = _jour_saisi(nouveau_renouvellement)
            if renouvellement is None:
                raise RefusMetier(f'« {LIBELLE_DERNIER_RENOUVELLEMENT} » refusée : date invalide.')
            if jour_entree and renouvellement < jour_entree:
                raise RefusMetier(f'« {LIBELLE_DERNIER_RENOUVELLEMENT} » refusée : le {renouvellement.isoformat()} '
                                 f'précède l’entrée dans les lieux du bail ({jour_entree.isoformat()}).')
            if renouvellement > aujourd_hui:
                raise RefusMetier(f'« {LIBELLE_DERNIER_RENOUVELLEMENT} » refusée : le {renouvellement.isoformat()} '
                                 'est postérieur à aujourd’hui ; une reconduction future n’a pas eu lieu.')
    if expiration_change:
        if not nouvelle_expiration:
            raise RefusMetier(f'« {LIBELLE_EXPIRATION_BAIL} » ne peut pas être vidée ici ; modifiez la fiche du locataire.')
        expiration = _jour_saisi(nouvelle_expiration)
        if expiration is None:
            raise RefusMetier(f'« {LIBELLE_EXPIRATION_BAIL} » refusée : date invalide.')
        if jour_entree and expiration <= jour_entree:
            raise RefusMetier(f'« {LIBELLE_EXPIRATION_BAIL} » refusée : le {expiration.isoformat()} '
                             f'doit suivre l’entrée dans les lieux ({jour_entree.isoformat()}).')
    else:
        expiration = _jour_ou_none(nouvelle_expiration)
    if renouvellement and expiration and expiration <= renouvellement:
        raise RefusMetier(f'« {LIBELLE_EXPIRATION_BAIL} » ({expiration.isoformat()}) doit suivre '
                         f'« {LIBELLE_DERNIER_RENOUVELLEMENT} » ({renouvellement.isoformat()}).')

def _jour_saisi(value):
    """Documentation retirée de la version publique."""
    try:
        jour = date.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None
    return jour if jour.isoformat() == str(value) else None

def _jour_ou_none(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None

def _jour(value, libelle):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise RefusMetier(f'À vérifier : {libelle} absent ou invalide.') from None

def calendrier_contractuel(premiere, jour):
    """Documentation retirée de la version publique."""
    decalage = jour.year - premiere.year
    echeance = premiere + relativedelta(years=decalage)
    if echeance > jour:
        decalage -= 1
        echeance = premiere + relativedelta(years=decalage)
    prochaine = premiere + relativedelta(years=max(0, decalage + 1))
    return decalage, echeance if decalage >= 0 else None, prochaine

def _demande_trop_tot(demande, echeance):
    return (f'Votre demande du {demande:%d/%m/%Y} précède l’échéance du {echeance:%d/%m/%Y}. Ce jour venu, mettez '
            f'{echeance:%d/%m/%Y} comme « Date de demande » : la révision partira de ce jour.')

class RefusGelDpe(RefusMetier):
    """Documentation retirée de la version publique."""

def _gel_dpe(dpe, territoire, date_regime, expiration, jour):
    """Documentation retirée de la version publique."""
    if dpe not in ('F', 'G'):
        return ''
    seuil = date(2024, 7, 1) if territoire == 'article73' else date(2022, 8, 24)
    if date_regime >= seuil:
        return 'champ'
    return 'expire' if expiration and expiration <= jour and date_regime < expiration else ''

def _sans_revision_possible(conn, id_locataire, jour):
    """Documentation retirée de la version publique."""
    contrat = conn.execute('''SELECT c.clause, c.territoire, c.date_contrat_regime, b.dpe_classe, l.date_expiration_bail
        FROM contrats_revision_irl c JOIN locataires l ON l.id_locataire=c.id_locataire
        LEFT JOIN biens b ON b.id_bien=l.id_bien_affecte WHERE c.id_locataire=?''', (id_locataire,)).fetchone()
    if not contrat:
        return False
    if contrat['clause'] == 0:
        return True
    regime = _jour_ou_none(contrat['date_contrat_regime'])
    return bool(regime) and bool(_gel_dpe((contrat['dpe_classe'] or '').strip().upper(), contrat['territoire'], regime,
                                          _jour_ou_none(contrat['date_expiration_bail']), jour))

def calculer_revision(conn, id_locataire, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    today = aujourd_hui or aujourdhui()
    loc = conn.execute('''SELECT l.*, b.regime_location, b.dpe_classe,
        b.indice_revision, b.zone_tendue, b.loyer_reference,
        b.loyer_reference_majore, b.complement_loyer FROM locataires l LEFT JOIN biens b
        ON b.id_bien=l.id_bien_affecte WHERE l.id_locataire=?''', (id_locataire,)).fetchone()
    if not loc or loc['statut_locataire'] != 'Actif':
        raise RefusMetier('À vérifier : locataire actif introuvable.')
    from db.deduction_loi import est_mobilite, MESSAGE_REVISION_MOBILITE
    if est_mobilite(loc['regime_location']):
        raise RefusMetier(MESSAGE_REVISION_MOBILITE)
    if (loc['regime_location'] or '').lower() not in ('vide', 'meublé', 'meuble'):
        raise RefusMetier('À vérifier : régime hors habitation IRL prise en charge.')
    if (loc['indice_revision'] or '').upper() != 'IRL':
        raise RefusMetier('À vérifier : indice du bien discordant avec une révision IRL.')
    row = conn.execute('SELECT * FROM contrats_revision_irl WHERE id_locataire=?', (id_locataire,)).fetchone()
    if not row:
        raise RefusMetier('À vérifier : clause et références contractuelles IRL à compléter.')
    contrat = dict(row)
    if contrat['clause'] != 1:
        raise RefusMetier('À vérifier : clause de révision absente ou inconnue.')
    if contrat['territoire'] not in TERRITOIRES:
        raise RefusMetier('À vérifier : territoire inconnu.')
    if contrat['trimestre'] not in ('T1', 'T2', 'T3', 'T4') or not contrat['source_contrat']:
        raise RefusMetier('À vérifier : trimestre contractuel ou référence du bail absent.')
    premiere = _jour(contrat['premiere_echeance'], 'première échéance contractuelle')
    demande = _jour(contrat['date_demande'], 'date de demande effective')
    if not (contrat.get('source_notification') or '').strip():
        raise RefusMetier('À vérifier : référence du justificatif de notification absente. Confirmez la demande réellement adressée avant toute indexation automatique.')
    regime = _jour(contrat['date_contrat_regime'], 'date de conclusion / dernière reconduction')
    entree = _jour(loc['date_entree_bail'], 'date d’entrée du bail')
    if demande > today or regime > demande or premiere <= entree:
        raise RefusMetier('À vérifier : dates du contrat, échéance ou demande incohérentes / futures. '
            f'Contrôlez, dans « {ECRAN_REFERENCES} », la première échéance ({premiere.isoformat()}), la date de demande '
            f'({demande.isoformat()}) et « {LIBELLE_DATE_REGIME} » ({regime.isoformat()}) : un contrat daté après la demande ne la régit pas.')
    if demande < premiere:
        raise RefusMetier(_demande_trop_tot(demande, premiere))

    renouvellement = loc['date_dernier_renouvellement'] or ''
    if renouvellement:
        renouvellement_date = _jour(renouvellement, 'dernier renouvellement connu')
        if renouvellement_date < entree or renouvellement_date > today:
            raise RefusMetier(
                f'À vérifier : date de renouvellement connue ({renouvellement_date.isoformat()}) incohérente avec le bail '
                f'(entrée du {entree.isoformat()}) ou postérieure à aujourd’hui ({today.isoformat()}). '
                f'Corrigez le champ « {LIBELLE_DERNIER_RENOUVELLEMENT} » dans « {ECRAN_REFERENCES} ».')
        if renouvellement_date <= demande and regime < renouvellement_date:
            raise RefusMetier('À vérifier : qualification IRL périmée ; une reconduction ou un renouvellement plus récent est enregistré. '
                f'Actualisez le champ « {LIBELLE_DATE_REGIME} » dans « {ECRAN_REFERENCES} ».')
    if loc['periodicite_revision'] != 'Annuelle':
        raise RefusMetier('À vérifier : la révision IRL d’habitation doit être annuelle.')
    annee = contrat['premiere_annee_indice']
    if not isinstance(annee, int) or annee not in (premiere.year, premiere.year - 1):
        raise RefusMetier('À vérifier : année d’indice de la première échéance incohérente.')
    decalage, echeance, prochaine = calendrier_contractuel(premiere, demande)

    if today >= echeance + relativedelta(years=1):
        raise RefusMetier('Saisie historique à vérifier : la notification renseignée concerne une échéance ancienne. Contrôlez son justificatif et les montants déjà appliqués ; la date de saisie ne suffit pas à établir une forclusion. Aucune écriture automatique.')
    cible = annee + decalage
    dernier = conn.execute('SELECT MAX(date_revision) FROM historique_revisions WHERE id_locataire=?', (id_locataire,)).fetchone()[0]
    derniere = max(dernier or '', loc['date_derniere_revision'] or '')
    if derniere >= echeance.isoformat():

        if demande.isoformat() > derniere:
            raise RefusMetier(_demande_trop_tot(demande, prochaine))
        raise RefusMetier('À vérifier : une révision a déjà été enregistrée pour cette échéance.')

    ref_bail = (loc['trimestre_irl_ref'] or '').upper().replace('IRL-', '').replace(' ', '-')
    if not re.fullmatch(contrat['trimestre'] + r'-\d{4}', ref_bail) or int(ref_bail[-4:]) > cible - 1:
        raise RefusMetier('À vérifier : trimestre de la fiche discordant avec le bail.')
    indices = []
    for year in (cible - 1, cible):
        ind = conn.execute('''SELECT * FROM series_irl_verifiees
            WHERE territoire=? AND trimestre=? AND annee=?''',
            (contrat['territoire'], contrat['trimestre'], year)).fetchone()
        if not ind or ind['verifie'] != 1 or not ind['source']:
            raise RefusMetier(f'À vérifier : IRL {TERRITOIRES[contrat["territoire"]][1]} {contrat["trimestre"]}-{year} manquant ou non vérifié. '
                'Aucun indice n’est présumé : saisissez la valeur publiée par l’INSEE, sa date de publication et le lien de la source '
                'dans « Références du bail / série INSEE », rubrique « Compléter un indice territorial vérifié ».')
        if _jour(ind['publie_le'], 'publication INSEE') > demande:
            raise RefusMetier('À vérifier : indice non publié à la date de demande.')
        indices.append(dict(ind))
    base = loc['loyer_hc_indexe'] if loc['loyer_hc_indexe'] is not None and loc['loyer_hc_indexe'] != 0 else loc['loyer_hc_bail']
    nouveau, variation, _ = calcul_ratio(base, indices[0]['valeur'], indices[1]['valeur'])
    if nouveau is None or base <= 0 or nouveau <= 0:
        raise RefusMetier('À vérifier : loyer ou indices non positifs / invalides.')

    plafond = 0
    avertissement_encadrement = ''
    if loc['zone_tendue'] and loc['loyer_reference'] and loc['loyer_reference'] > 0:
        from db.alertes import _calculer_conformite_encadrement
        enc = _calculer_conformite_encadrement(nouveau, loc['loyer_reference'],
            loc['loyer_reference_majore'], loc['complement_loyer'] or 0)
        plafond = int(Decimal(str(enc['plafond'])).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        if not enc['conforme']:
            avertissement_encadrement = ('Loyer au-dessus du plafond d’encadrement : une action en diminution '
                'est possible au renouvellement du bail. La révision annuelle reste calculée sur l’IRL.')
    dpe = (loc['dpe_classe'] or '').strip().upper()
    if dpe not in tuple('ABCDEFG'):
        raise RefusMetier('À vérifier : classe DPE inconnue avant une indexation automatique.')
    expiration = _jour_ou_none(loc['date_expiration_bail'])
    gel = _gel_dpe(dpe, contrat['territoire'], regime, expiration, demande)
    if gel == 'champ':
        raise RefusGelDpe(f'Indexation automatique refusée : DPE {dpe} dans le champ du gel (article 17-1 III, loi Climat et résilience art. 159), y compris lorsque le ratio baisse. Une réduction volontaire relève d’une qualification distincte.')
    if gel == 'expire':
        raise RefusGelDpe(f'Indexation automatique refusée : DPE {dpe} et le bail a expiré le {expiration.isoformat()} sans reconduction ni renouvellement saisi '
            f'(date de conclusion ou de dernière reconduction enregistrée : {regime.isoformat()}). Un bail tacitement reconduit depuis le 24/08/2022 '
            '(01/07/2024 pour l’article 73) entre dans le gel (article 17-1 III, loi Climat et résilience art. 159). '
            'Saisissez la reconduction ou le renouvellement réels dans « Références du bail / série INSEE », '
            'champ « Date de conclusion ou de dernière reconduction / renouvellement du contrat ».')
    resultat = dict(id_locataire=id_locataire, ancien_loyer=base, nouveau_loyer=nouveau,
        variation_pct=variation, indice='IRL', trimestre_ref=f'{contrat["trimestre"]}-{cible - 1}',
        trimestre_nouveau=f'{contrat["trimestre"]}-{cible}', irl_ref=indices[0]['valeur'],
        irl_nouveau=indices[1]['valeur'], date_effet=demande.isoformat(),
        date_demande=demande.isoformat(), source_notification=contrat['source_notification'], echeance=echeance.isoformat(),
        territoire=contrat['territoire'], serie=TERRITOIRES[contrat['territoire']][0],
        contrat=contrat, indices=indices, dpe_classe=dpe,
        date_dernier_renouvellement=renouvellement,
        nouveau_loyer_theorique=nouveau, plafonne=0, loyer_max_legal=plafond)

    resultat['empreinte'] = hashlib.sha256(json.dumps(resultat, sort_keys=True).encode()).hexdigest()

    resultat['avertissement_encadrement'] = avertissement_encadrement
    resultat['rappel'] = rappel_flux_deja_appeles(conn, id_locataire, demande, base, nouveau)
    return resultat

def _centimes_fr(valeur):
    return f'{valeur / 100:.2f}'.replace('.', ',') + ' €'

def geste_loyers_deja_crees(conn, id_locataire, mois, montant):
    """Documentation retirée de la version publique."""
    lies = conn.execute(f"""SELECT COUNT(*) FROM flux_financiers WHERE id_locataire=? AND rapproche=1 AND COALESCE(archive,0)=0
        AND mois_facturation IN ({','.join('?' * len(mois))})""", (id_locataire, *mois)).fetchone()[0]
    return (f'À faire : dans « Loyers & paiements », « Modifier » {"ce loyer" if len(mois) == 1 else "chacun de ces loyers"} et mettre '
            f'{montant} dans « Loyer HC appelé », avant sa quittance.'
            + (' Un loyer déjà rapproché avec la banque se modifie après « Annuler le rapprochement », sur le même écran ; '
               'rapprochez-le ensuite de nouveau.' if lies else ''))

def rappel_flux_deja_appeles(conn, id_locataire, date_effet, ancien, nouveau):
    """Documentation retirée de la version publique."""
    vide = {'mois': [], 'montant': 0, 'texte': ''}
    if nouveau == ancien:
        return vide
    le_premier = date_effet.day == 1
    lignes = conn.execute(f"""SELECT mois_facturation, loyer_hc_appele FROM flux_financiers
        WHERE id_locataire=? AND mois_facturation {'>=' if le_premier else '>'} ? AND mois_facturation != ''
        AND statut_paiement != 'Annulé' AND COALESCE(archive,0)=0
        AND COALESCE(notes_paiement,'') NOT LIKE 'Prorata%'
        ORDER BY mois_facturation""", (id_locataire, date_effet.isoformat()[:7])).fetchall()
    franchises = [l[0] for l in lignes if not (l[1] or 0)]
    mois = [(l[0], nouveau - l[1]) for l in lignes if (l[1] or 0) and l[1] != nouveau]
    if not mois:
        return vide
    total = sum(m[1] for m in mois)
    texte = (f'Rappel à régulariser : {len(mois)} mois déjà appelé(s) avant cette révision ({", ".join(m[0] for m in mois)}) '
             f'à un loyer hors charges différent de {_centimes_fr(nouveau)} ; rappel dû : {_centimes_fr(total)} '
             + ('(mois entier, à partir du mois de la révision). ' if le_premier else
                f'(mois entier, à partir du mois suivant le {date_effet.strftime("%d/%m/%Y")} ; le mois de la révision n’est pas compté). ')
             + 'Aucun rappel n’est enregistré automatiquement. '
             + geste_loyers_deja_crees(conn, id_locataire, [m[0] for m in mois], _centimes_fr(nouveau))
             + (f' Mois appelés à 0 € (franchise) non comptés : {", ".join(franchises)}.' if franchises else ''))
    return {'mois': [m[0] for m in mois], 'montant': total, 'texte': texte}

def _retard_contractuel(conn, ligne, premiere, jour, variation, base):
    """Documentation retirée de la version publique."""
    derniere = ligne.get('date_derniere_revision') or ''
    max_historique = conn.execute('SELECT MAX(date_revision) FROM historique_revisions WHERE id_locataire=?',
                                  (ligne['id_locataire'],)).fetchone()[0] or ''
    derniere = max(derniere, max_historique)
    echeances, n = [], 0
    while True:
        echeance = premiere + relativedelta(years=n)
        if echeance >= jour:
            break
        if echeance.isoformat() > derniere:
            echeances.append(echeance)
        n += 1
    forcloses = [e for e in echeances if e + relativedelta(years=1) < jour]
    perte = 0
    if forcloses and variation and base and base > 0:
        perte = int(round(base * (variation / 100) * len(forcloses)))
    ligne.update(revision_en_retard=bool(echeances), revision_forclose=bool(forcloses),
        nb_revisions_forcloses=len(forcloses), annees_perdues=len(forcloses),
        premiere_forclusion=forcloses[0].isoformat() if forcloses else None,
        perte_mensuelle_estimee=perte,
        jours_retard_irl=(jour - echeances[0]).days if echeances else 0)

def enrichir_apercu(conn, ligne):
    if ligne['is_commercial'] or est_regime_commercial(ligne.get('regime_location')):
        return

    variation_heritee, base_heritee = ligne.get('variation_pct'), ligne.get('loyer_base')
    ligne.update(nouveau_loyer=None, variation_pct=None, revision_disponible=False,
        nouveau_loyer_theorique=None, variation_pct_theorique=None,
        irl_ref=None, irl_dernier=None, val_ref=None, val_last=None,
        irl_dernier_cle=None, plafonne_irl=False, dpe_gel_bloque=False,
        a_jour=False, plafonne_encadrement=False, nouveau_loyer_avant_cap=None,
        prochaine_revision=None, jours_avant_revision=None, derniere_echeance_due=None,
        ref_manquante=False, ref_introuvable=False, irl_deja_appliquee=False, irl_sans_revision=False,
        irl_avertissement='', irl_rappel='', irl_rappel_montant=0)

    jour_courant = aujourdhui()
    calendrier = conn.execute('SELECT premiere_echeance FROM contrats_revision_irl WHERE id_locataire=?',
                             (ligne['id_locataire'],)).fetchone()
    if calendrier:
        try:
            premiere = _jour(calendrier['premiere_echeance'], 'première échéance contractuelle')
            _, due, prochaine = calendrier_contractuel(premiere, jour_courant)
            dernier = ligne.get('date_derniere_revision') or ''
            if due == jour_courant and dernier < due.isoformat():
                prochaine = due
            ligne.update(irl_deja_appliquee=bool(due and dernier >= due.isoformat()),
                prochaine_revision=prochaine.isoformat(),
                jours_avant_revision=(prochaine - jour_courant).days,
                derniere_echeance_due=due.isoformat() if due else None)
            _retard_contractuel(conn, ligne, premiere, jour_courant, variation_heritee, base_heritee)
        except ValueError:
            pass
    if _sans_revision_possible(conn, ligne['id_locataire'], jour_courant):
        ligne.update(irl_sans_revision=True, revision_en_retard=False, revision_forclose=False, nb_revisions_forcloses=0,
            annees_perdues=0, premiere_forclusion=None, perte_mensuelle_estimee=0, jours_retard_irl=0)
    try:
        p = calculer_revision(conn, ligne['id_locataire'])
        ligne.update(nouveau_loyer=p['nouveau_loyer'], variation_pct=p['variation_pct'],
            loyer_actuel=p['ancien_loyer'], loyer_base=p['ancien_loyer'],
            trimestre_ref=p['trimestre_ref'], irl_ref=float(p['irl_ref']),
            val_ref=float(p['irl_ref']), irl_dernier=float(p['irl_nouveau']),
            val_last=float(p['irl_nouveau']), irl_dernier_cle='IRL-' + p['trimestre_nouveau'],
            nouveau_loyer_theorique=p['nouveau_loyer_theorique'],
            plafonne_encadrement=False, nouveau_loyer_avant_cap=None,
            revision_disponible=p['nouveau_loyer'] != p['ancien_loyer'],
            ref_manquante=False, ref_introuvable=False,
            a_jour=p['nouveau_loyer'] == p['ancien_loyer'],
            irl_empreinte=p['empreinte'], irl_territoire=p['territoire'],
            irl_serie=p['serie'], irl_date_effet=p['date_effet'], irl_sources=p['indices'],
            irl_motif='', irl_avertissement=p['avertissement_encadrement'],
            irl_rappel=p['rappel']['texte'], irl_rappel_montant=p['rappel']['montant'])
    except ValueError as exc:
        ligne['irl_motif'] = message_pour_utilisateur(exc)
        if isinstance(exc, RefusGelDpe):
            ligne['dpe_gel_bloque'] = True

def appliquer_revision(conn, id_locataire, empreinte, aujourd_hui=None):
    """Documentation retirée de la version publique."""
    p = calculer_revision(conn, id_locataire, aujourd_hui)
    if not empreinte or empreinte != p['empreinte']:
        raise RefusMetier('À vérifier : aperçu absent ou modifié depuis son affichage. Rechargez la révision.')
    if p['ancien_loyer'] == p['nouveau_loyer']:
        raise RefusMetier('Aucune variation à appliquer.')
    cur = conn.execute('''INSERT INTO historique_revisions
        (id_locataire,date_revision,ancien_loyer,nouveau_loyer,variation_pct,indice,
        trimestre_ref,irl_ref,trimestre_nouveau,irl_nouveau,plafonne,loyer_max_legal)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
        (id_locataire,p['date_effet'],p['ancien_loyer'],p['nouveau_loyer'],p['variation_pct'],
         'IRL',p['trimestre_ref'],p['irl_ref'],p['trimestre_nouveau'],p['irl_nouveau'],
         p['plafonne'],p['loyer_max_legal']))
    conn.execute('INSERT INTO preuves_revision_irl VALUES (?,?)',
        (cur.lastrowid,json.dumps(p, ensure_ascii=False, sort_keys=True)))
    conn.execute('''UPDATE locataires SET loyer_hc_indexe=?,variation_pct=?,
        trimestre_irl_ref=?,date_derniere_revision=? WHERE id_locataire=?''',
        (p['nouveau_loyer'],p['variation_pct'],p['trimestre_nouveau'],p['date_effet'],id_locataire))
    p['id_revision'] = cur.lastrowid
    return p

SERIE_2025T3_2026T2 = [
    (2025, 'T3', '2025-10-15', '145.77', '141.58', '142.97', 'https://www.insee.fr/fr/statistiques/8655863'),
    (2025, 'T4', '2026-01-15', '145.78', '141.59', '142.98', 'https://www.insee.fr/fr/statistiques/8725568'),
    (2026, 'T1', '2026-04-15', '146.60', '142.38', '143.78', 'https://www.insee.fr/fr/statistiques/8974207'),
    (2026, 'T2', '2026-07-10', '148.37', '146.22', '146.94', 'https://www.insee.fr/fr/statistiques/9022797'),
]

def migrer_series_irl_2025t3_2026t2(conn):
    """Documentation retirée de la version publique."""
    for annee, trimestre, publication, *valeurs, source in SERIE_2025T3_2026T2:
        for territoire, valeur in zip(TERRITOIRES, valeurs):
            conn.execute('INSERT OR IGNORE INTO series_irl_verifiees VALUES (?,?,?,?,?,?,1)',
                (territoire, trimestre, annee, valeur, publication, source))

GRAINE_INDICES_IRL = {
    'IRL-T1-2022': ((135.84, 2.48), (133.93, 2.48)), 'IRL-T2-2022': ((136.27, 3.60), (135.84, 3.60)),
    'IRL-T3-2022': ((136.27, 3.49), (136.27, 3.49)), 'IRL-T4-2022': ((138.33, 3.50), (137.26, 3.50)),
    'IRL-T1-2023': ((140.59, 3.49), (138.61, 3.49)), 'IRL-T2-2023': ((141.63, 3.94), (140.59, 3.50)),
    'IRL-T3-2023': ((143.31, 5.16), (141.03, 3.49)), 'IRL-T4-2023': ((142.06, 2.69), (142.06, 3.50)),
    'IRL-T1-2024': ((143.46, 2.04), (143.46, 3.50)), 'IRL-T2-2024': ((144.41, 1.96), (145.17, 3.26)),
    'IRL-T3-2024': ((145.15, 1.28), (144.51, 2.47)), 'IRL-T4-2024': ((146.13, 2.86), (144.64, 1.82)),
    'IRL-T1-2025': ((146.75, 2.30), (145.47, 1.40)), 'IRL-T2-2025': ((147.43, 2.10), (146.68, 1.04)),
}

def migrer_corrige_graine_indices_irl(conn):
    """Documentation retirée de la version publique."""
    for cle, ((ancienne, ancienne_var), (nouvelle, nouvelle_var)) in GRAINE_INDICES_IRL.items():
        if (ancienne, ancienne_var) == (nouvelle, nouvelle_var):
            continue
        ligne = conn.execute('SELECT valeur, variation FROM indices_irl WHERE cle=?', (cle,)).fetchone()
        if ligne is None or abs(ligne[0] - ancienne) > 0.0005 or abs((ligne[1] or 0) - ancienne_var) > 0.0005:
            continue
        conn.execute('UPDATE indices_irl SET valeur=?, variation=? WHERE cle=?', (nouvelle, nouvelle_var, cle))
        conn.execute("""INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres)
            VALUES ('correction_indice_irl', 'indice_irl', ?, ?, ?, ?)""",
            (cle, f'Ancienne graine erronée de {cle} remplacée par la valeur INSEE (migration 20261012_corrige_graine_indices_irl).',
             f'valeur {ancienne}, variation {ancienne_var}', f'valeur {nouvelle}, variation {nouvelle_var}'))

def indices_pour_saisie_manuelle(indices_historiques):
    """Documentation retirée de la version publique."""
    from db.core import fetchall  # noqa: PLC0415
    liste = {i['cle']: dict(i) for i in (indices_historiques or [])}
    territoires = {'continental'} | {r['territoire'] for r in fetchall(
        """SELECT DISTINCT c.territoire FROM contrats_revision_irl c JOIN locataires l ON l.id_locataire=c.id_locataire
           WHERE l.statut_locataire='Actif'""") if r['territoire'] in TERRITOIRES}
    for ligne in fetchall("SELECT territoire, trimestre, annee, valeur FROM series_irl_verifiees WHERE verifie=1"):
        if ligne['territoire'] not in territoires:
            continue
        suffixe = '' if ligne['territoire'] == 'continental' else '-' + ligne['territoire']
        cle = f"IRL-{ligne['trimestre']}-{ligne['annee']}{suffixe}"
        entree = liste.setdefault(cle, {'cle': cle, 'type_indice': 'IRL', 'trimestre': ligne['trimestre'],
                                        'annee': ligne['annee'], 'variation': 0.0})
        entree['valeur'] = float(ligne['valeur'])
        entree['libelle'] = cle + ('' if suffixe == '' else f" ({TERRITOIRES[ligne['territoire']][1]})")
    return sorted(liste.values(), key=lambda i: (-int(i['annee']), -int(str(i['trimestre'])[-1]), i['cle']))
