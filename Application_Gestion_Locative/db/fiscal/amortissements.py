"""Documentation retirée de la version publique."""
import logging
import re
from datetime import date
from fractions import Fraction
from db.core import get_db_context, fetchall, fetchone, execute
from ._commun import (
    _calcul_charges_bien, _depenses_reelles_par_case, societe_assujettie, SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE,
    cases_reelles_hors_teom, teom_227_par_bien,
)
from .creances import recettes_dues, remises_accordees


from .exercice import (
    JOURS_ANNEE_COMMERCIALE, bornes_exercice, rang_debut_360, sql_prefixe_dans_exercice, temps_debut_360,
    temps_fin_360,
)





COMPOSANTS_AMORTISSEMENT = [
    {'libelle': 'Gros œuvre',                    'duree': 50, 'pct': 0.40},
    {'libelle': 'Toiture',                        'duree': 25, 'pct': 0.10},
    {'libelle': 'Installations électriques',      'duree': 25, 'pct': 0.05},
    {'libelle': 'Plomberie / Sanitaires',         'duree': 25, 'pct': 0.05},
    {'libelle': 'Agencements intérieurs',         'duree': 15, 'pct': 0.15},
    {'libelle': 'Étanchéité',                     'duree': 15, 'pct': 0.05},
    {'libelle': 'Ascenseur',                      'duree': 15, 'pct': 0.05},
    {'libelle': 'Façade / Ravalement',            'duree': 20, 'pct': 0.15},
]



logger = logging.getLogger(__name__)

_REGIMES_AMORTISSABLES = ('LMNP', 'LMP', 'IS')


def texte_dotation_non_calculee(adresse):
    """Documentation retirée de la version publique."""
    return f"Dotation aux amortissements non calculée pour le bien {adresse} : vérifiez sa fiche d'amortissement."







SQL_TRAVAUX_EN_CHARGE = (
    "NOT (COALESCE(t.amortissable, 0) = 1 AND TRIM(COALESCE(s.regime_fiscal, '')) IN ("
    + ", ".join(f"'{r}'" for r in _REGIMES_AMORTISSABLES) + "))"
)


STATUT_PAS_EN_SERVICE = 'pas encore en service — sera amorti à son achèvement'
STATUT_ANNULE = 'non amorti — travaux annulé'


STATUT_A_CREER = 'à créer'
STATUT_A_CREER_FUTUR = 'à créer — mise en service future le '








def _arrondi_centime(numerateur, denominateur):
    """Documentation retirée de la version publique."""
    return (2 * numerateur + denominateur) // (2 * denominateur)


def _jours_de_service_premiere_annee(debut):
    """Documentation retirée de la version publique."""
    return JOURS_ANNEE_COMMERCIALE - rang_debut_360(debut)


def _plan_dotations(valeur_origine, duree, debut):
    """Documentation retirée de la version publique."""
    valeur = max(int(valeur_origine or 0), 0)
    duree = max(int(duree or 1), 1)
    if valeur == 0:
        return {}
    jours1 = _jours_de_service_premiere_annee(debut)
    nb_annees = duree if jours1 == JOURS_ANNEE_COMMERCIALE else duree + 1
    plan = {}
    reste = valeur
    for k in range(nb_annees):
        if k == nb_annees - 1:
            dotation = reste
        elif k == 0:
            dotation = _arrondi_centime(valeur * jours1, duree * JOURS_ANNEE_COMMERCIALE)
        else:
            dotation = _arrondi_centime(valeur, duree)
        dotation = min(dotation, reste)
        plan[debut.year + k] = dotation
        reste -= dotation
    return plan


_FORMAT_DATE_ISO = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')


def _date_de_service(date_debut):
    """Documentation retirée de la version publique."""
    texte = str(date_debut or '').strip()
    if not _FORMAT_DATE_ISO.fullmatch(texte):
        return None
    try:
        return date.fromisoformat(texte)
    except ValueError:
        return None


def _plan_ligne(a):
    """Documentation retirée de la version publique."""
    debut = _date_de_service(a.get('date_debut'))
    if debut is None:
        return None, {}
    return debut, _plan_dotations(a.get('valeur_origine'), a.get('duree_annees'), debut)


def _cumul_et_dotation(a, plan, annee):
    """Documentation retirée de la version publique."""
    valeur = int(a.get('valeur_origine') or 0)
    cumul_avant = max(
        int(a.get('cumul_amorti') or 0),
        min(valeur, sum(v for y, v in plan.items() if y < annee)),
    )
    return cumul_avant, min(plan.get(annee, 0), max(valeur - cumul_avant, 0))










def _fenetres_du_plan(debut_service, plan):
    """Documentation retirée de la version publique."""
    rang_service = temps_debut_360(debut_service) - JOURS_ANNEE_COMMERCIALE * debut_service.year
    annees = sorted(plan)
    fenetres = {}
    for i, annee in enumerate(annees):
        debut_fenetre = rang_service if i == 0 else 0
        fin_fenetre = JOURS_ANNEE_COMMERCIALE
        if i == len(annees) - 1 and i > 0 and rang_service > 0:
            fin_fenetre = rang_service
        fenetres[annee] = (debut_fenetre, fin_fenetre)
    return fenetres


def _cumul_plan_a(plan, fenetres, temps):
    """Documentation retirée de la version publique."""
    total = Fraction(0)
    for annee, dotation in plan.items():
        a, b = fenetres[annee]
        debut_fenetre = JOURS_ANNEE_COMMERCIALE * annee + a
        fin_fenetre = JOURS_ANNEE_COMMERCIALE * annee + b
        if temps >= fin_fenetre:
            total += dotation
        elif temps > debut_fenetre:
            total += Fraction(dotation * (temps - debut_fenetre), fin_fenetre - debut_fenetre)
    return total


def _arrondi_fraction(valeur):
    """Documentation retirée de la version publique."""
    return (2 * valeur.numerator + valeur.denominator) // (2 * valeur.denominator)


def _cumul_et_dotation_exercice(a, plan, debut_service, debut_exercice, fin_exercice):
    """Documentation retirée de la version publique."""
    valeur = int(a.get('valeur_origine') or 0)
    fenetres = _fenetres_du_plan(debut_service, plan)
    avant = _arrondi_fraction(_cumul_plan_a(plan, fenetres, temps_debut_360(debut_exercice)))
    apres = _arrondi_fraction(_cumul_plan_a(plan, fenetres, temps_fin_360(fin_exercice)))
    cumul_avant = max(int(a.get('cumul_amorti') or 0), min(valeur, avant))
    return cumul_avant, min(max(apres - avant, 0), max(valeur - cumul_avant, 0))


def calculer_amortissements(id_bien, annee, bornes=None):
    """Documentation retirée de la version publique."""
    amorts = fetchall(
        "SELECT * FROM amortissements WHERE id_bien=? AND statut='En cours'",
        (id_bien,)
    )

    details    = []
    total_dot  = 0
    total_cumul = 0

    for a in amorts:
        a = dict(a)
        debut, plan = _plan_ligne(a)
        valeur_origine = a['valeur_origine'] or 0
        duree          = a['duree_annees'] or 1
        if debut is None:


            cumul = min(valeur_origine, max(int(a['cumul_amorti'] or 0), 0))
            details.append({
                'id_amort':        a['id_amort'],
                'type':            a['type_amort'],
                'libelle':         a['libelle'],
                'valeur_origine':  valeur_origine,
                'duree':           duree,
                'dotation_annuelle': 0,
                'cumul_avant':     cumul,
                'cumul_apres':     cumul,
                'reste_a_amortir': max(valeur_origine - cumul, 0),
                'termine':         False,
                'date_a_renseigner': True,
            })
            continue
        if bornes is None:
            if annee < debut.year:
                continue
        else:
            debut_exercice, fin_exercice = (date.fromisoformat(x) for x in bornes)
            if fin_exercice < debut:
                continue










        if bornes is None:
            cumul_avant, dotation = _cumul_et_dotation(a, plan, annee)
        else:
            cumul_avant, dotation = _cumul_et_dotation_exercice(a, plan, debut, debut_exercice, fin_exercice)


        reste = valeur_origine - cumul_avant
        if reste <= 0:














            details.append({
                'id_amort':        a['id_amort'],
                'type':            a['type_amort'],
                'libelle':         a['libelle'],
                'valeur_origine':  valeur_origine,
                'duree':           duree,
                'dotation_annuelle': 0,
                'cumul_avant':     valeur_origine,
                'cumul_apres':     valeur_origine,
                'reste_a_amortir': 0,
                'termine':         True,
            })
            continue

        cumul_apres       = cumul_avant + dotation
        reste_apres       = valeur_origine - cumul_apres

        total_dot  += dotation
        total_cumul = max(total_cumul, cumul_apres)

        details.append({
            'id_amort':        a['id_amort'],
            'type':            a['type_amort'],
            'libelle':         a['libelle'],
            'valeur_origine':  valeur_origine,
            'duree':           duree,
            'dotation_annuelle': dotation,
            'cumul_avant':     cumul_avant,
            'cumul_apres':     cumul_apres,
            'reste_a_amortir': max(reste_apres, 0),
            'termine':         reste_apres <= 0,
        })

    total_cumul = sum(d['cumul_apres'] for d in details)

    return {
        'id_bien':        id_bien,
        'details':        details,
        'total_dotation': total_dot,
        'total_cumul':    total_cumul,
    }















def get_reliquat_39c_initial(id_societe):
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT * FROM reliquats_39c_initial WHERE id_societe=?",
        (id_societe,),
    )
    return dict(row) if row else None


def save_reliquat_39c_initial(id_societe, annee_reference, montant_centimes, note=''):
    """Documentation retirée de la version publique."""
    execute(
        """INSERT OR REPLACE INTO reliquats_39c_initial
           (id_societe, annee_reference, montant_centimes, note, date_saisie)
           VALUES (?, ?, ?, ?, ?)""",
        (id_societe, int(annee_reference), int(montant_centimes),
         note or '', date.today().isoformat()),
    )


def supprimer_reliquat_39c_initial(id_societe):
    """Documentation retirée de la version publique."""
    execute(
        "DELETE FROM reliquats_39c_initial WHERE id_societe=?",
        (id_societe,),
    )


def base_des_travaux(assujettie, taux_tva_bien):
    """Documentation retirée de la version publique."""
    try:
        taux = float(taux_tva_bien or 0)
    except (TypeError, ValueError):
        taux = 0.0
    return 'HT' if assujettie and taux > 0 else 'TTC'


def base_des_travaux_du_bien(conn, id_societe, id_bien):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT taux_tva FROM biens WHERE id_bien = ?", (id_bien,)).fetchone()
    return base_des_travaux(societe_assujettie(conn, id_societe), ligne['taux_tva'] if ligne else 0)





_SQL_TRAVAIL_EN_CHARGE_TERMINE = (
    "t.statut = 'Terminé' AND t.deductible = 1 AND t.archive = 0 AND " + SQL_TRAVAUX_EN_CHARGE
    + " AND " + SQL_TRAVAIL_NON_PAYE_PAR_DEPENSE
)

CAUSE_DATE_FIN_MANQUANTE = 'date_fin'
CAUSE_MONTANT_HT_MANQUANT = 'montant_ht'


def travaux_engages_par_bien(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    par_bien = {}
    for r in lire_travaux_engages(conn, id_societe, debut, fin):
        par_bien[r['id_bien']] = par_bien.get(r['id_bien'], 0) + (r['montant_retenu'] or 0)
    return par_bien


def _lire_travaux_de_l_exercice(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    sql_fin, params_fin = sql_prefixe_dans_exercice('t.date_fin', debut, fin)
    rows = conn.execute("""
        SELECT t.id_travaux, t.id_bien, t.montant_ttc, t.montant_ht, b2.taux_tva
        FROM travaux t
        JOIN biens b2 ON b2.id_bien = t.id_bien
        LEFT JOIN societes s ON s.id_societe = b2.id_societe
        WHERE b2.id_societe = ?
          AND """ + _SQL_TRAVAIL_EN_CHARGE_TERMINE + """
          AND """ + sql_fin + """
        ORDER BY t.id_travaux
    """, (id_societe, *params_fin)).fetchall()
    assujettie = societe_assujettie(conn, id_societe)
    lus = []
    for r in rows:
        ttc, ht = int(r['montant_ttc'] or 0), int(r['montant_ht'] or 0)
        base = base_des_travaux(assujettie, r['taux_tva'])
        ht_manquant = base == 'HT' and ht <= 0 and ttc > 0
        lus.append({'id_travaux': r['id_travaux'], 'id_bien': r['id_bien'], 'base': base,
                    'montant_ttc': ttc, 'montant_ht': ht, 'ht_manquant': ht_manquant,
                    'sans_tva': bool(assujettie) and base == 'TTC',
                    'montant_retenu': None if ht_manquant else (ht if base == 'HT' else ttc)})
    return lus


def lire_travaux_engages(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    return [{'id_travaux': r['id_travaux'], 'id_bien': r['id_bien'], 'base': r['base'],
             'montant_retenu': r['montant_retenu']}
            for r in _lire_travaux_de_l_exercice(conn, id_societe, debut, fin) if not r['ht_manquant']]


def travaux_en_charge_a_corriger(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    sans_date = conn.execute("""
        SELECT t.id_travaux, t.id_bien, t.montant_ttc, t.montant_ht, t.date_debut, b2.taux_tva
        FROM travaux t
        JOIN biens b2 ON b2.id_bien = t.id_bien
        LEFT JOIN societes s ON s.id_societe = b2.id_societe
        WHERE b2.id_societe = ?
          AND """ + _SQL_TRAVAIL_EN_CHARGE_TERMINE + """
          AND TRIM(COALESCE(t.date_fin, '')) = ''
        ORDER BY t.id_travaux
    """, (id_societe,)).fetchall()
    assujettie = societe_assujettie(conn, id_societe)
    a_corriger = []
    for r in sans_date:


        debut_chantier = (r['date_debut'] or '').strip()
        if debut_chantier and fin and debut_chantier > fin:
            continue
        ttc, ht = int(r['montant_ttc'] or 0), int(r['montant_ht'] or 0)
        connu = ht if base_des_travaux(assujettie, r['taux_tva']) == 'HT' and ht > 0 else ttc
        a_corriger.append({'id_travaux': r['id_travaux'], 'id_bien': r['id_bien'],
                           'cause': CAUSE_DATE_FIN_MANQUANTE, 'montant': connu})
    for r in _lire_travaux_de_l_exercice(conn, id_societe, debut, fin):
        if r['ht_manquant']:
            a_corriger.append({'id_travaux': r['id_travaux'], 'id_bien': r['id_bien'],
                               'cause': CAUSE_MONTANT_HT_MANQUANT, 'montant': r['montant_ttc']})
    return sorted(a_corriger, key=lambda a: (a['id_travaux'], a['cause']))


def biens_travaux_retenus_ttc_sans_tva(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    return sorted({r['id_bien'] for r in _lire_travaux_de_l_exercice(conn, id_societe, debut, fin) if r['sans_tva']})


def _resultat_avant_amort_bic(conn, id_societe, annee):
    """Documentation retirée de la version publique."""

    exercice = bornes_exercice(conn, id_societe, annee)
    bornes = (exercice['debut'], exercice['fin'])

    travaux_map = travaux_engages_par_bien(conn, id_societe, *bornes)

    biens_params = {
        r['id_bien']: dict(r)
        for r in conn.execute(
            "SELECT * FROM biens WHERE id_societe=?", (id_societe,)
        ).fetchall()
    }



    dus = recettes_dues(conn, id_societe, exercice['debut_flux'], exercice['fin'])

    remises = remises_accordees(conn, id_societe, *bornes)
    loyers = conn.execute("""
        SELECT b.id_bien, b.adresse_complete
        FROM biens b
        WHERE b.id_societe = ?
        ORDER BY b.id_bien
    """, (id_societe,)).fetchall()

    depenses_case_bien, _tot_case, _non_mappees = \
        _depenses_reelles_par_case(conn, id_societe, annee, regime='bic_is', bornes=bornes)
    cases_reelles = cases_reelles_hors_teom(depenses_case_bien, True)

    ids_biens_soc = set()
    tot_loyers  = 0
    tot_charges = 0
    for b in loyers:
        b = dict(b)
        ids_biens_soc.add(b['id_bien'])
        params = biens_params.get(b['id_bien'], {})
        du_bien = dus.get(b['id_bien']) or {}
        b['loyers_appeles'] = int(du_bien.get('loyer_hc', 0))
        b['charges_encaissees'] = int(du_bien.get('provisions', 0))
        depenses_bien = {
            case: mapping.get(b['id_bien'], 0)
            for case, mapping in depenses_case_bien.items()
        }
        ch = _calcul_charges_bien(b, params, travaux_map,
                                  depenses_bien=depenses_bien,
                                  cases_reelles=cases_reelles,
                                  teom_227=teom_227_par_bien(depenses_case_bien, True).get(b['id_bien'], 0))
        tot_loyers  += int(du_bien.get('total', 0)) - int(remises.get(b['id_bien'], 0))
        tot_charges += ch['total']

    depenses_hors_bien = sum(
        montant
        for mapping in depenses_case_bien.values()
        for bien_id, montant in mapping.items()
        if bien_id not in ids_biens_soc
    )
    tot_charges += depenses_hors_bien

    return tot_loyers - tot_charges


def _premiere_annee_avec_donnees_societe(conn, id_societe):
    """Documentation retirée de la version publique."""
    row_flux = conn.execute("""
        SELECT MIN(substr(f.mois_facturation,1,4)) AS annee
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ? AND f.archive = 0
    """, (id_societe,)).fetchone()
    row_amort = conn.execute("""
        SELECT MIN(substr(a.date_debut,1,4)) AS annee
        FROM amortissements a
        JOIN biens b ON b.id_bien = a.id_bien
        WHERE b.id_societe = ? AND COALESCE(a.date_debut,'') != ''
    """, (id_societe,)).fetchone()
    candidats = [
        int(r['annee']) for r in (row_flux, row_amort)
        if r and r['annee']
    ]
    return min(candidats) if candidats else None


def resultats_par_exercice(conn, id_societe, debut, fin):
    """Documentation retirée de la version publique."""
    biens_societe = [
        (r['id_bien'], r['adresse_complete']) for r in conn.execute(
            "SELECT id_bien, adresse_complete FROM biens WHERE id_societe=?", (id_societe,)
        ).fetchall()
    ]
    resultats = []
    for e in range(debut, fin + 1):

        exercice_e = bornes_exercice(conn, id_societe, e)
        bornes_e = (exercice_e['debut'], exercice_e['fin'])
        dotation_e = 0
        alertes_e = []
        for id_bien, adresse in biens_societe:
            try:
                a = calculer_amortissements(id_bien, e, bornes=bornes_e)
                dotation_e += int(a['total_dotation'])
            except Exception:
                logger.warning("Dotation non calculée pour le bien %s (exercice %s)", id_bien, e, exc_info=True)
                alertes_e.append(texte_dotation_non_calculee(adresse or id_bien))
        ligne = {
            'exercice':             e,
            'resultat_avant_amort': _resultat_avant_amort_bic(conn, id_societe, e),
            'dotation':             dotation_e,
        }


        ht_manquants = [t['id_travaux'] for t in _lire_travaux_de_l_exercice(conn, id_societe, *bornes_e) if t['ht_manquant']]
        if ht_manquants:
            ligne['travaux_ht_manquant'] = ht_manquants
        if alertes_e:
            ligne['dotation_a_servir'] = True
            ligne['alertes_dotation'] = alertes_e
        resultats.append(ligne)
    return resultats


def calculer_stock_39c(id_societe, annee):
    """Documentation retirée de la version publique."""
    saisie = get_reliquat_39c_initial(id_societe)
    annee_reference_saisie = int(saisie['annee_reference']) if saisie else None
    saisie_posterieure = False
    with get_db_context() as conn:







        if saisie and annee_reference_saisie < annee:
            stock = int(saisie['montant_centimes'])
            debut = annee_reference_saisie + 1
        else:
            stock = 0
            if saisie:
                saisie_posterieure = True
            premiere_annee = _premiere_annee_avec_donnees_societe(conn, id_societe)
            debut = premiere_annee if premiere_annee is not None else annee

        detail_annees = []
        alertes_dotation = []
        exercices_ht_manquant = []


        for r_e in resultats_par_exercice(conn, id_societe, debut, annee - 1):
            e = r_e['exercice']
            dotation_e   = r_e['dotation']
            resultat_e   = r_e['resultat_avant_amort']
            plafond_e    = max(0, resultat_e)
            disponible_e = dotation_e + stock
            deduit_e     = min(disponible_e, plafond_e)
            stock_apres  = disponible_e - deduit_e
            ligne_e = {
                'annee':       e,
                'plafond':     plafond_e,
                'dotation':    dotation_e,
                'deduit':      deduit_e,
                'stock_apres': stock_apres,
            }


            if r_e.get('dotation_a_servir'):
                ligne_e['a_servir'] = True
                alertes_dotation.extend(a for a in r_e.get('alertes_dotation') or [] if a not in alertes_dotation)
            if r_e.get('travaux_ht_manquant'):
                exercices_ht_manquant.append(e)
            detail_annees.append(ligne_e)
            stock = stock_apres

        return {
            'stock_anterieur':    stock,
            'detail_annees':      detail_annees,
            'saisie_posterieure': saisie_posterieure,
            'annee_reference':    annee_reference_saisie,
            **({'alertes_dotation': alertes_dotation} if alertes_dotation else {}),

            **({'exercices_ht_manquant': exercices_ht_manquant} if exercices_ht_manquant else {}),
        }


def _eur(centimes):
    """Documentation retirée de la version publique."""
    entier, dec = divmod(abs(int(centimes or 0)), 100)
    signe = '-' if int(centimes or 0) < 0 else ''
    return f"{signe}{entier:,}".replace(',', ' ') + f",{dec:02d} €"


def _date_fr(iso):
    """Documentation retirée de la version publique."""
    d = _date_de_service(iso)
    return d.strftime('%d/%m/%Y') if d else ''


def _classer_lignes_travaux(conn, id_bien, travaux):
    """Documentation retirée de la version publique."""
    ids_bien = [r['id_travaux'] for r in conn.execute(
        "SELECT id_travaux FROM travaux WHERE id_bien=?", (id_bien,)).fetchall()]
    lignes = [dict(r) for r in conn.execute(
        "SELECT id_amort, libelle, valeur_origine, duree_annees, date_debut, cumul_amorti "
        "FROM amortissements WHERE id_bien=? AND type_amort='Travaux' ORDER BY id_amort",
        (id_bien,)).fetchall()]
    propres, reconnues, anciennes = {}, {}, []
    sans_identifiant = []
    for l in lignes:
        libelle = l['libelle'] or ''
        proprietaires = [i for i in ids_bien if libelle.endswith(f" ({i})")]
        if proprietaires:
            propres.setdefault(max(proprietaires, key=len), l)
        else:
            sans_identifiant.append(l)
    for l in sans_identifiant:
        libelle = l['libelle'] or ''
        montant = int(l['valeur_origine'] or 0)
        cible = [t for t in travaux if libelle == f"Travaux {t['id']}"]
        if not cible:
            cible = [t for t in travaux
                     if t['nu'] == libelle and montant in (t['ht'], t['ttc'])]
            if len(cible) != 1:
                cible = []
        idt = cible[0]['id'] if cible else None
        if idt is not None and idt not in propres and idt not in reconnues:
            reconnues[idt] = l
        else:
            anciennes.append(l)
    return propres, reconnues, anciennes


def _preparer_initialisation(conn, id_bien):
    """Documentation retirée de la version publique."""
    row = conn.execute("SELECT * FROM biens WHERE id_bien=?", (id_bien,)).fetchone()
    if not row:
        return {'lignes': [], 'erreurs': ['Bien introuvable.'], 'id_societe': None,
                'anciennes_lignes': []}
    bien = dict(row)
    soc = conn.execute("SELECT * FROM societes WHERE id_societe=?",
                       (bien.get('id_societe'),)).fetchone()
    regime = (soc['regime_fiscal'] or '').strip() if soc else ''



    base_ht = base_des_travaux(bool(soc) and societe_assujettie(conn, bien.get('id_societe')),
                               bien.get('taux_tva')) == 'HT'
    erreurs = []
    if regime not in _REGIMES_AMORTISSABLES:
        erreurs.append("Les amortissements ne s'appliquent qu'aux régimes LMNP, LMP et IS.")
    achat = int(bien.get('valeur_achat') or 0)
    bati = int(bien.get('valeur_bati') or 0)
    terrain = int(bien.get('valeur_terrain') or 0)



    origine_bati = 'saisi' if bati > 0 else 'aucun'
    estime = False
    if bati <= 0 and achat > 0 and terrain > 0:
        origine_bati = 'achat_moins_terrain'
        bati = achat - terrain
        if bati <= 0:
            bati = 0
            erreurs.append(
                f"Le terrain saisi ({_eur(terrain)}) est égal ou supérieur au prix d'achat ({_eur(achat)}) : "
                "corrigez la fiche du bien, aucune base de bâti n'est devinée.")
    elif bati <= 0 and achat > 0:
        estime = True
        origine_bati = 'estime_85'

        quotient, reste = divmod(achat * 85, 100)
        bati = quotient + int(reste > 50 or (reste == 50 and quotient % 2))
    lignes = []

    def ajouter(type_amort, libelle, montant, duree, debut):
        """Documentation retirée de la version publique."""
        if montant <= 0:
            return
        if any(l['type_amort'] == type_amort and l['libelle'] == libelle for l in lignes):
            return
        existe = conn.execute(
            "SELECT id_amort FROM amortissements WHERE id_bien=? AND type_amort=? AND libelle=?",
            (id_bien, type_amort, libelle)).fetchone()
        lignes.append({'type_amort': type_amort, 'libelle': libelle,
                       'valeur_origine': montant, 'duree': duree, 'date_debut': debut,
                       'statut': 'déjà existant' if existe else 'à créer'})
        if existe:
            return
        if _date_de_service(debut) is None:
            erreurs.append(f"{libelle} : renseignez une date de début valide dans la fiche source.")
        if duree <= 0:
            erreurs.append(f"{libelle} : la durée doit être strictement positive.")

    debut = bien.get('date_acquisition') or ''
    ajouter('Bâti', 'Bâtiment (valeur globale)', bati,
            int(bien.get('duree_amort_bati') or 30), debut)
    ajouter('Mobilier', 'Mobilier et équipements', int(bien.get('valeur_mobilier') or 0),
            int(bien.get('duree_amort_mobilier') or 7), debut)






    travaux = []

    for row_t in conn.execute("SELECT * FROM travaux WHERE id_bien=? AND amortissable=1 AND COALESCE(archive,0)=0",
                              (id_bien,)).fetchall():
        t = dict(row_t)
        fin_t = (t.get('date_fin') or '').strip()
        ttc = int(t.get('montant_ttc') or 0)
        ht = int(t.get('montant_ht') or 0)
        nu = t.get('type_travaux') or f"Travaux {t['id_travaux']}"
        date_fr = _date_fr(fin_t)
        travaux.append({
            'id': t['id_travaux'], 'nu': nu, 'ttc': ttc, 'ht': ht,
            'date_service': _date_de_service(fin_t),
            'montant': ht if base_ht else ttc, 'base': 'HT' if base_ht else 'TTC',
            'ht_manquant': base_ht and ht <= 0 and ttc > 0,
            'duree': int(t.get('duree_amort_travaux') or 10), 'debut': fin_t,
            'statut_fiche': (t.get('statut') or '').strip(),
            'libelle': (f"{nu} — {date_fr} ({t['id_travaux']})" if date_fr
                        else f"{nu} ({t['id_travaux']})")})
    propres, reconnues, anciennes = _classer_lignes_travaux(conn, id_bien, travaux)
    for t in travaux:
        if t['montant'] <= 0 and not t['ht_manquant']:
            continue
        date_service = t['date_service']
        en_service = t['statut_fiche'] == 'Terminé' and date_service is not None
        enregistree = propres.get(t['id']) or reconnues.get(t['id'])
        if enregistree:

            v_enr = int(enregistree['valeur_origine'] or 0)
            d_enr = enregistree['date_debut'] or ''
            ligne = {'type_amort': 'Travaux', 'libelle': enregistree['libelle'],
                     'valeur_origine': v_enr, 'duree': int(enregistree['duree_annees'] or 0),
                     'date_debut': d_enr, 'statut': 'déjà existant',
                     'id_source': t['id'], 'id_amort': enregistree['id_amort']}
            if t['id'] not in propres:
                ligne['statut'] = 'déjà existant (ancien libellé)'
            if v_enr != t['montant'] or d_enr != t['debut']:
                ligne['statut'] = 'déjà existant — écart avec la fiche travaux'
                fin_fiche = _date_fr(t['debut']) or t['debut'] or 'date de fin non renseignée'
                ligne['message'] = (
                    f"Fiche travaux ({t['base']}) : {_eur(t['montant'])} au {fin_fiche} ; "
                    f"ligne enregistrée : {_eur(v_enr)} au {_date_fr(d_enr) or d_enr}. "
                    "La ligne enregistrée est conservée sans recalcul.")
            if not en_service:

                if t['statut_fiche'] == 'Terminé':
                    note = ("La date de fin (mise en service) de la fiche travaux est absente ou invalide : "
                            "la ligne enregistrée est conservée, vérifiez-la.")
                elif t['statut_fiche'] == 'Annulé':
                    note = ("Attention — travaux annulé : vérifiez l'amortissement. "
                            "La ligne enregistrée est conservée, rien n'est supprimé automatiquement.")
                else:
                    note = ("Attention — travaux repassé en cours : vérifiez l'amortissement. "
                            f"Statut actuel de la fiche : « {t['statut_fiche'] or 'non renseigné'} ». "
                            "La ligne enregistrée est conservée, rien n'est supprimé automatiquement.")
                ligne['message'] = f"{ligne['message']} {note}" if 'message' in ligne else note
            lignes.append(ligne)
            continue
        ligne = {'type_amort': 'Travaux', 'libelle': t['libelle'],
                 'valeur_origine': 0 if t['ht_manquant'] else t['montant'],
                 'duree': t['duree'],
                 'date_debut': date_service.isoformat() if date_service else t['debut'],
                 'id_source': t['id']}
        lignes.append(ligne)
        if not en_service:
            if t['statut_fiche'] == 'Terminé':
                if t['debut']:
                    ligne.update(statut='à vérifier', cause='date_fin', message=(
                        f"Date de fin « {t['debut']} » invalide : saisissez une date réelle au format "
                        "AAAA-MM-JJ (mise en service) dans la fiche travaux, puis relancez l'initialisation."))
                else:
                    ligne.update(statut='à vérifier', cause='date_fin', message=(
                        "Travaux terminé sans date de fin : renseignez la date de fin (mise en service) "
                        "dans la fiche travaux, puis relancez l'initialisation."))
            elif t['statut_fiche'] == 'Annulé':
                ligne.update(statut=STATUT_ANNULE, message="Travaux annulé : il n'est pas amorti.")
            else:
                ligne.update(statut=STATUT_PAS_EN_SERVICE, message=(
                    "Un travaux n'est amorti qu'une fois terminé : passez-le au statut « Terminé » "
                    "et renseignez sa date de fin (mise en service)."))
            continue
        if t['ht_manquant']:
            ligne.update(statut='à vérifier', cause='montant_ht', message=(
                "Entité assujettie à la TVA : renseignez le montant HT dans la fiche travaux "
                "(la base amortie est le montant HT), puis relancez l'initialisation."))
            continue
        if anciennes:
            ligne.update(statut='à vérifier', cause='ancienne', message=(
                "Une ancienne ligne de travaux n'est pas rattachée à ce travaux : supprimez-la "
                "(bouton « Supprimer cette ancienne ligne », seulement si rien n'a été amorti dessus) "
                "puis relancez l'initialisation, ou conservez-la si elle a déjà servi."))
            continue
        ligne['statut'] = STATUT_A_CREER
        if date_service > date.today():

            ligne.update(statut=STATUT_A_CREER_FUTUR + _date_fr(t['debut']),
                         mise_en_service_future=True, message=(
                f"Mise en service future le {_date_fr(t['debut'])} : la ligne sera créée, "
                "la dotation ne commencera qu'à cette date."))
        if t['duree'] <= 0:
            erreurs.append(f"{t['libelle']} : la durée doit être strictement positive.")
    if not lignes:
        erreurs.append("Renseignez une valeur positive d'achat, de bâti, de mobilier ou de travaux amortissables.")
    anciennes_lignes = []
    for a in anciennes:




        cumul = _cumul_reconstitue_avant_annee(a, date.today().year)
        anciennes_lignes.append({
            'id_amort': a['id_amort'], 'libelle': a['libelle'],
            'valeur_origine': int(a['valeur_origine'] or 0), 'date_debut': a['date_debut'] or '',
            'cumul_amorti': cumul, 'supprimable': cumul <= 0,
            'raison': ('' if cumul <= 0 else
                       f"{_eur(cumul)} déjà amorti sur cette ligne : la supprimer ferait perdre "
                       "cet historique. Conservez-la ; le rattachement manuel à un travaux "
                       "est prévu en phase C.")})
    return {'lignes': lignes, 'erreurs': erreurs, 'bati_estime': estime,
            'bati_origine': origine_bati, 'valeur_terrain': terrain,
            'valeur_achat': achat, 'id_societe': bien.get('id_societe'),
            'anciennes_lignes': anciennes_lignes}


def preparer_initialisation_amortissements(id_bien):
    with get_db_context() as conn:
        return _preparer_initialisation(conn, id_bien)


def _cumul_reconstitue_avant_annee(a, annee):
    """Documentation retirée de la version publique."""
    _debut, plan = _plan_ligne(a)
    return _cumul_et_dotation(a, plan, annee)[0]


def supprimer_ancienne_ligne_travaux(id_bien, id_amort):
    """Documentation retirée de la version publique."""
    import json
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        apercu = _preparer_initialisation(conn, id_bien)
        cible = next((a for a in apercu['anciennes_lignes'] if a['id_amort'] == id_amort), None)
        if cible is None:
            return {'supprimee': False, 'categorie': 'warning',
                    'message': "Cette ligne n'est pas une ancienne ligne de travaux à vérifier "
                               "pour ce bien : rien n'a été supprimé."}
        if not cible['supprimable']:
            return {'supprimee': False, 'categorie': 'warning',
                    'message': f"Ligne « {cible['libelle']} » conservée, rien n'a été supprimé. "
                               + cible['raison']}
        conn.execute("DELETE FROM amortissements WHERE id_amort=? AND id_bien=?",
                     (id_amort, id_bien))
        conn.execute("""INSERT INTO journal_audit
            (type_action, entite_type, entite_id, description, detail_avant,
             est_automatique, id_societe) VALUES (?,?,?,?,?,0,?)""",
            ('suppression_ancienne_ligne_amortissement', 'bien', id_bien,
             f"Suppression volontaire de l'ancienne ligne de travaux « {cible['libelle']} » "
             "(rien n'était amorti dessus).",
             json.dumps(cible, ensure_ascii=False), apercu['id_societe']))
        return {'supprimee': True, 'categorie': 'success',
                'message': f"Ancienne ligne « {cible['libelle']} » supprimée. Relancez « Initialiser ou "
                           "compléter le plan » pour créer une ligne par travaux."}


def initialiser_amortissements_bien(id_bien):
    """Documentation retirée de la version publique."""
    import json
    import uuid
    with get_db_context(commit=True) as conn:

        conn.execute('BEGIN IMMEDIATE')
        apercu = _preparer_initialisation(conn, id_bien)
        if apercu['erreurs']:
            return {'crees': 0, 'message': ' '.join(apercu['erreurs']), 'details': [],
                    'a_verifier': 0, 'categorie': 'warning'}
        details = []
        for ligne in apercu['lignes']:
            if ligne['statut'] != STATUT_A_CREER and not ligne.get('mise_en_service_future'):
                continue
            conn.execute("""INSERT INTO amortissements
                (id_amort, id_bien, type_amort, libelle, valeur_origine,
                 duree_annees, date_debut, cumul_amorti, statut)
                VALUES (?,?,?,?,?,?,?,0,'En cours')""",
                ('AMORT-' + uuid.uuid4().hex[:8].upper(), id_bien, ligne['type_amort'],
                 ligne['libelle'], ligne['valeur_origine'], ligne['duree'], ligne['date_debut']))
            details.append(dict(ligne, statut='créé'))
        if details:


            conn.execute("""INSERT INTO journal_audit
                (type_action, entite_type, entite_id, description, detail_apres,
                 est_automatique, id_societe) VALUES (?,?,?,?,?,0,?)""",
                ('initialisation_amortissements', 'bien', id_bien,
                 f"Initialisation volontaire : {len(details)} ligne(s) créée(s), lignes existantes préservées.",
                 json.dumps({'lignes_creees': details, 'bati_estime_85_pourcent': apercu['bati_estime'],
                             'bati_origine': apercu['bati_origine'],
                             'valeur_achat': apercu['valeur_achat']}, ensure_ascii=False),
                 apercu['id_societe']))
        a_verifier = [l for l in apercu['lignes'] if l['statut'] == 'à vérifier']
        a_anciennes = [l for l in a_verifier if l.get('cause') == 'ancienne']
        autres_a_verifier = [l for l in a_verifier if l.get('cause') != 'ancienne']
        pas_en_service = [l for l in apercu['lignes'] if l['statut'] == STATUT_PAS_EN_SERVICE]
        futures = [l for l in details if l.get('mise_en_service_future')]
        if details:
            message = f"{len(details)} ligne(s) d'amortissement créée(s) avec succès."
        elif a_verifier:
            message = "Aucune ligne créée."
        else:
            message = "Toutes les lignes d'amortissement existent déjà."
        if a_anciennes:
            message += (f" {len(a_anciennes)} travaux à vérifier : une ancienne ligne de travaux n'est pas "
                        "rattachée à eux, aucune ligne n'a été créée pour eux. Geste : sur l'écran "
                        "d'amortissement du bien, « Supprimer cette ancienne ligne » (seulement si rien "
                        "n'a été amorti dessus), puis relancez l'initialisation.")
        for l in autres_a_verifier:
            message += f" À vérifier — {l['libelle']} : {l['message']}"
        if pas_en_service:
            message += (f" {len(pas_en_service)} travaux pas encore en service : "
                        "ils seront amortis à leur achèvement.")
        if futures:
            message += (f" {len(futures)} travaux à mise en service future : ligne créée, "
                        "la dotation ne commencera qu'à leur date de fin.")

        categorie = ('warning' if a_verifier else 'success' if details else 'info')
        return {'crees': len(details), 'message': message, 'details': details,
                'a_verifier': len(a_verifier), 'categorie': categorie}


def generer_tableau_amortissement(id_bien, nb_annees=None):
    """Documentation retirée de la version publique."""
    bien = fetchone("SELECT * FROM biens WHERE id_bien=?", (id_bien,))
    if not bien:
        return None
    bien = dict(bien)

    amorts = fetchall(
        "SELECT * FROM amortissements WHERE id_bien=? AND statut='En cours'",
        (id_bien,)
    )


    plans_lignes = []
    sans_date = []
    for a in amorts:
        a = dict(a)
        debut, plan = _plan_ligne(a)
        if debut is None:
            sans_date.append(a.get('libelle') or a.get('id_amort'))
        else:
            plans_lignes.append((a, debut, plan))

    if not plans_lignes:
        return {
            'id_bien':  id_bien,
            'adresse':  bien.get('adresse_complete', ''),
            'lignes':   [],
            'resume':   {
                'valeur_amortissable_totale': 0,
                'duree_totale': 0,
                'dotation_annuelle_moyenne': 0.0,
            },
            'sans_date': sans_date,
        }

    annee_base = min(debut.year for _a, debut, _p in plans_lignes)
    annee_fin = max(max(plan, default=debut.year) for _a, debut, plan in plans_lignes)
    if nb_annees is None:
        nb_annees = annee_fin - annee_base + 1

    valeur_amortissable_totale = sum(int(a.get('valeur_origine') or 0) for a, _d, _p in plans_lignes)

    lignes  = []

    for i in range(nb_annees):
        annee = annee_base + i
        dot_bati     = 0
        dot_mobilier = 0
        dot_travaux  = 0
        cumul        = 0

        for a, debut, plan in plans_lignes:
            if annee < debut.year:
                continue
            valeur = int(a.get('valeur_origine') or 0)
            cumul_avant, dot_a = _cumul_et_dotation(a, plan, annee)
            cumul += min(valeur, cumul_avant + dot_a)

            type_a = a.get('type_amort', '')
            if type_a == 'Bâti':
                dot_bati += dot_a
            elif type_a == 'Mobilier':
                dot_mobilier += dot_a
            else:
                dot_travaux += dot_a

        dot_totale = dot_bati + dot_mobilier + dot_travaux
        reste_total = valeur_amortissable_totale - cumul
        vnc         = max(reste_total, 0)

        lignes.append({
            'annee':                annee,
            'dotation_bati':        dot_bati,
            'dotation_mobilier':    dot_mobilier,
            'dotation_travaux':     dot_travaux,
            'dotation_totale':      dot_totale,
            'cumul':                cumul,
            'reste':                max(reste_total, 0),
            'valeur_nette_comptable': vnc,
        })


        if vnc <= 0:
            break


    annees_actives = [l['annee'] for l in lignes if l['dotation_totale'] > 0]
    duree_totale   = (max(annees_actives) - annee_base + 1) if annees_actives else 0

    dotations_non_nulles = [l['dotation_totale'] for l in lignes if l['dotation_totale'] > 0]
    moyenne = round(
        sum(dotations_non_nulles) / len(dotations_non_nulles), 2
    ) if dotations_non_nulles else 0.0

    return {
        'id_bien': id_bien,
        'adresse': bien.get('adresse_complete', ''),
        'lignes':  lignes,
        'resume':  {
            'valeur_amortissable_totale': valeur_amortissable_totale,
            'duree_totale':              duree_totale,
            'dotation_annuelle_moyenne': moyenne,
        },
        'sans_date': sans_date,
    }
