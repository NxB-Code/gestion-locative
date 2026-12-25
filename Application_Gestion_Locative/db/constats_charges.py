"""Documentation retirée de la version publique."""
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote

from db.biens_prets_gratuits import intervalles_de_l_annee, lire_prets_gratuits
from db.core import fetchall, fetchone, get_db_context
from db.regularisation_paiements import restes_a_payer
from services.refus_metier import RefusMetier

MIGRATION_ID = '20261022_constats_charges_non_recuperees'

MOTIF_DEPART = 'depart'
MOTIF_EXPULSION = 'expulsion'
MOTIF_SURENDETTEMENT = 'surendettement'
MOTIF_VACANCE = 'vacance'
MOTIFS = (MOTIF_DEPART, MOTIF_EXPULSION, MOTIF_SURENDETTEMENT, MOTIF_VACANCE)
MOTIFS_LOCATAIRE = (MOTIF_DEPART, MOTIF_EXPULSION, MOTIF_SURENDETTEMENT)
LIBELLES_MOTIF = {
    MOTIF_DEPART: 'Départ',
    MOTIF_EXPULSION: "Jugement d'expulsion",
    MOTIF_SURENDETTEMENT: 'Surendettement',
    MOTIF_VACANCE: 'Vacance',
}

CODE_DEPART_A_VALIDER = 'constat_depart_a_valider'
CODE_VACANCE_A_VALIDER = 'constat_vacance_a_valider'
CODE_BAIL_NON_SAISI = 'bail_non_saisi'
CODE_DEPART_SANS_DATE = 'depart_sans_date'
CODE_DEDUCTION_ANCIENNE_REGLE = 'deduction_ancienne_regle'
CODE_CONSTAT_A_REVOIR = 'constat_a_revoir'
CODE_VENTE_DATE_INCONNUE = 'vente_date_inconnue'
CODES_POINTS = (CODE_DEPART_A_VALIDER, CODE_VACANCE_A_VALIDER, CODE_BAIL_NON_SAISI,
                CODE_DEPART_SANS_DATE, CODE_DEDUCTION_ANCIENNE_REGLE, CODE_CONSTAT_A_REVOIR, CODE_VENTE_DATE_INCONNUE)

LIBELLE_RECUPERABLES_NEUTRES = 'Charges récupérables payées pour le compte des locataires'

class ConstatInvalide(RefusMetier):
    """Documentation retirée de la version publique."""

def migrer_constats_charges(conn):
    """Documentation retirée de la version publique."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS constats_charges_non_recuperees (
            id_constat         INTEGER PRIMARY KEY AUTOINCREMENT,
            id_societe         TEXT NOT NULL REFERENCES societes(id_societe),
            id_bien            TEXT NOT NULL DEFAULT '',
            id_locataire       TEXT,
            annee              INTEGER NOT NULL,
            motif              TEXT NOT NULL
                               CHECK (motif IN ('depart','expulsion','surendettement','vacance')),
            date_evenement     TEXT DEFAULT '',
            montant            INTEGER NOT NULL DEFAULT 0 CHECK (montant >= 0),
            detail_proposition TEXT DEFAULT '',
            notes              TEXT DEFAULT '',
            date_saisie        TEXT DEFAULT '',
            archive            INTEGER DEFAULT 0,
            date_archive       TEXT DEFAULT ''
        )
    """)
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_constat_charges_locataire "
        "ON constats_charges_non_recuperees(id_locataire, annee, motif) "
        "WHERE id_locataire IS NOT NULL AND COALESCE(archive,0)=0")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_constat_charges_vacance "
        "ON constats_charges_non_recuperees(id_bien, annee) "
        "WHERE motif='vacance' AND COALESCE(archive,0)=0")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_constat_charges_societe_annee "
        "ON constats_charges_non_recuperees(id_societe, annee)")

def lire_225(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    lignes = conn.execute("""
        SELECT id_constat, id_bien, id_locataire, motif, date_evenement, montant, notes
        FROM constats_charges_non_recuperees
        WHERE id_societe = ? AND annee = ? AND COALESCE(archive, 0) = 0
        ORDER BY motif, id_constat
    """, (id_societe, int(annee))).fetchall()
    constats = [dict(r) for r in lignes]
    par_motif = {}
    total = 0
    for c in constats:
        montant = max(int(c['montant'] or 0), 0)
        total += montant
        par_motif[c['motif']] = par_motif.get(c['motif'], 0) + montant
    return {'montant': total, 'nombre': len(constats), 'constats': constats, 'par_motif': par_motif}

def lire_recuperables_payees(conn, id_societe, annee):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_CASE, SORT_NON_DEDUCTIBLE
    lignes = conn.execute("""
        SELECT id_bien, categorie, montant, recuperable, part_teom
        FROM depenses
        WHERE id_societe = ? AND strftime('%Y', date_depense) = ? AND archive = 0
    """, (id_societe, str(int(annee)))).fetchall()
    resultat = {'par_bien': {}, 'montant': 0, 'nombre': 0, 'teom': 0}
    for r in lignes:
        montant = int(round(r['montant'] or 0))
        cle = r['id_bien'] or ''
        if r['recuperable'] == 1:

            if sort_categorie(r['categorie'], regle_teom=False, pour_deduction=False)[0] == SORT_NON_DEDUCTIBLE:
                continue
            part = montant
        elif r['recuperable'] == 0 and r['part_teom'] is not None:
            if sort_categorie(r['categorie']) != (SORT_CASE, '227'):
                continue
            part = min(max(int(r['part_teom']), 0), max(montant, 0))
            if part <= 0:
                continue
            resultat['teom'] += part
        else:
            continue
        resultat['par_bien'][cle] = resultat['par_bien'].get(cle, 0) + part
        resultat['montant'] += part
        resultat['nombre'] += 1
    return resultat

def _date_iso(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()[:10]
    if len(texte) != 10:
        return None
    try:
        return datetime.strptime(texte, '%Y-%m-%d').date()
    except ValueError:
        return None

def date_fr(valeur):
    """Documentation retirée de la version publique."""
    d = _date_iso(valeur)
    return d.strftime('%d/%m/%Y') if d else str(valeur or '')

def jours_vacants(intervalles, annee):
    """Documentation retirée de la version publique."""
    debut_an, fin_an = date(annee, 1, 1), date(annee, 12, 31)
    jours_annee = (fin_an - debut_an).days + 1
    bornes = []
    for debut, fin in intervalles:
        a, b = max(debut or debut_an, debut_an), min(fin or fin_an, fin_an)
        if a <= b:
            bornes.append((a, b))
    bornes.sort()
    couverts = 0
    courant = None
    for a, b in bornes:
        if courant is None:
            courant = [a, b]
        elif a <= courant[1] + timedelta(days=1):
            courant[1] = max(courant[1], b)
        else:
            couverts += (courant[1] - courant[0]).days + 1
            courant = [a, b]
    if courant is not None:
        couverts += (courant[1] - courant[0]).days + 1
    return jours_annee - couverts, jours_annee

def _collecter(id_societe, annee):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    annee = int(annee)
    biens = fetchall(
        "SELECT id_bien, adresse_complete, COALESCE(archive, 0) AS archive FROM biens "
        "WHERE id_societe = ? ORDER BY id_bien", (id_societe,))
    locataires = fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte AS id_bien, l.date_entree_bail,
               l.date_expiration_bail, l.statut_locataire, COALESCE(l.archive, 0) AS archive,
               b.adresse_complete
        FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ? ORDER BY l.id_locataire
    """, (id_societe,))
    for l in locataires:
        l['depart'] = date_depart_fiscale(l['id_locataire'])
        l['nom'] = (l['identite_complete'] or '').strip() or l['id_locataire']
    historique = fetchall("""
        SELECT h.id_bien, h.id_locataire, h.date_debut, h.date_fin
        FROM historique_occupation h JOIN biens b ON b.id_bien = h.id_bien
        WHERE b.id_societe = ?
    """, (id_societe,))
    constats = fetchall("""
        SELECT * FROM constats_charges_non_recuperees
        WHERE id_societe = ? AND COALESCE(archive, 0) = 0 ORDER BY annee, motif, id_constat
    """, (id_societe,))
    with get_db_context() as conn:
        recuperables = lire_recuperables_payees(conn, id_societe, annee)

        prets = lire_prets_gratuits(conn, id_societe, annee)
    return {'annee': annee, 'id_societe': id_societe, 'biens': biens, 'locataires': locataires,
            'historique': historique, 'constats': constats, 'recuperables': recuperables, 'prets': prets}

def _intervalles_bien(id_bien, faits):
    """Documentation retirée de la version publique."""
    intervalles = []
    for l in faits['locataires']:
        if l['id_bien'] != id_bien:
            continue
        if l['archive'] and l['depart'] is None:
            continue
        debut = _date_iso(l['date_entree_bail'])

        fin = _date_iso(l['depart']) if l['depart'] else None
        intervalles.append((debut, fin))
    for h in faits['historique']:
        if h['id_bien'] != id_bien:
            continue
        debut, fin = _date_iso(h['date_debut']), _date_iso(h['date_fin'])
        if debut and fin and fin < debut:
            continue
        intervalles.append((debut, fin))
    return intervalles

def _intervalles_bien_avec_prets(id_bien, faits):
    """Documentation retirée de la version publique."""
    intervalles = _intervalles_bien(id_bien, faits)
    pret = faits.get('prets', {}).get(id_bien)
    if pret:
        intervalles.extend((debut, fin) for debut, fin in intervalles_de_l_annee(pret['periodes'], faits['annee']))
    return intervalles

def _collecter_occupation(id_societe):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    locataires = fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.id_bien_affecte AS id_bien, l.date_entree_bail,
               l.date_expiration_bail, l.statut_locataire, COALESCE(l.archive, 0) AS archive,
               b.adresse_complete
        FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE b.id_societe = ? ORDER BY l.id_locataire
    """, (id_societe,))
    for l in locataires:
        l['depart'] = date_depart_fiscale(l['id_locataire'])
        l['nom'] = (l['identite_complete'] or '').strip() or l['id_locataire']
    historique = fetchall("""
        SELECT h.id_bien, h.id_locataire, h.date_debut, h.date_fin
        FROM historique_occupation h JOIN biens b ON b.id_bien = h.id_bien
        WHERE b.id_societe = ?
    """, (id_societe,))
    return {'locataires': locataires, 'historique': historique}

def biens_sans_occupation(id_societe, annee, ids_biens):
    """Documentation retirée de la version publique."""
    faits = _collecter_occupation(id_societe)
    annee = int(annee)
    sans_occupation = []
    for id_bien in ids_biens:
        intervalles = _intervalles_bien(id_bien, faits)
        if not intervalles:
            sans_occupation.append(id_bien)
            continue
        vacants, jours_annee = jours_vacants(intervalles, annee)
        if vacants == jours_annee:
            sans_occupation.append(id_bien)
    return sans_occupation

def _constat_actif(faits, motif=None, id_locataire=None, id_bien=None, annee=None, jusqu_a=None):
    """Documentation retirée de la version publique."""
    for c in faits['constats']:
        if motif is not None and c['motif'] != motif:
            continue
        if id_locataire is not None and c['id_locataire'] != id_locataire:
            continue
        if id_bien is not None and c['id_bien'] != id_bien:
            continue
        if annee is not None and c['annee'] != annee:
            continue
        if jusqu_a is not None and c['annee'] > jusqu_a:
            continue
        return c
    return None

def _departs_de_l_annee(faits):
    annee = faits['annee']
    return [l for l in faits['locataires'] if l['depart'] and l['depart'][:4] == str(annee)]

def _sortis_sans_date(faits):
    """Documentation retirée de la version publique."""
    debut_annee = date(faits['annee'], 1, 1)
    fin_annee = date(faits['annee'], 12, 31)
    resultat = []
    for l in faits['locataires']:
        if (l['statut_locataire'] or '').strip() != 'Sorti' or l['depart']:
            continue
        entree = _date_iso(l['date_entree_bail'])
        if entree and entree > fin_annee:
            continue
        successeur = False
        for autre in faits['locataires']:
            if autre['id_locataire'] == l['id_locataire'] or autre['id_bien'] != l['id_bien']:
                continue
            entree_autre = _date_iso(autre['date_entree_bail'])
            if entree_autre and entree_autre < debut_annee and (entree is None or entree_autre > entree):
                successeur = True
                break
        if not successeur:
            resultat.append(l)
    return resultat

def _constats_a_revoir(faits):
    """Documentation retirée de la version publique."""
    annee = faits['annee']
    locataires = {l['id_locataire']: l for l in faits['locataires']}
    situations = {s['id_bien']: s for s in _situation_biens(faits)}
    resultat = []
    for c in faits['constats']:
        if c['annee'] != annee:
            continue
        if c['motif'] == MOTIF_DEPART:
            loc = locataires.get(c['id_locataire'])
            if not loc or not loc['depart'] or loc['depart'][:4] != str(annee):
                resultat.append((c, f"le départ de ce locataire n'est plus enregistré en {annee}"))
                continue
            garde = json.loads(c.get('detail_proposition') or '{}').get('complements_payes', 0)
            depuis = _complements_payes(c['id_locataire'], annee) - garde
            if depuis:
                resultat.append((c, f"{_euros(abs(depuis))} {'payés' if depuis > 0 else 'rendus ou retirés'} depuis"))
        elif c['motif'] == MOTIF_VACANCE:
            sit = situations.get(c['id_bien'])
            if _pret_toute_l_annee(faits, c['id_bien']):
                resultat.append((c, "bien prêté gratuitement toute l'année"))
            elif sit is None:
                resultat.append((c, "ce bien n'est plus un bien actif de la société"))
            elif not sit['sans_occupant'] and not sit['jours_vacants']:
                resultat.append((c, f"ce bien n'a plus aucun jour vacant en {annee}"))
    return resultat

def _pret_toute_l_annee(faits, id_bien):
    """Documentation retirée de la version publique."""
    pret = faits.get('prets', {}).get(id_bien)
    return bool(pret and pret['annee_entiere'])

def _situation_biens(faits):
    """Documentation retirée de la version publique."""
    annee = faits['annee']
    situations = []
    for b in faits['biens']:
        if _pret_toute_l_annee(faits, b['id_bien']):
            continue
        base = faits['recuperables']['par_bien'].get(b['id_bien'], 0)
        if b['archive'] and base <= 0:
            continue
        intervalles = _intervalles_bien_avec_prets(b['id_bien'], faits)

        sans_occupant = not _intervalles_bien(b['id_bien'], faits)
        vacants, jours_annee = (jours_vacants(intervalles, annee) if not sans_occupant
                                else (None, (date(annee, 12, 31) - date(annee, 1, 1)).days + 1))
        situations.append({
            'id_bien': b['id_bien'], 'adresse': b['adresse_complete'] or b['id_bien'], 'archive': bool(b['archive']),
            'sans_occupant': sans_occupant, 'jours_vacants': vacants, 'jours_annee': jours_annee,
            'base': base,
            'constat': _constat_actif(faits, motif=MOTIF_VACANCE, id_bien=b['id_bien'], annee=annee),
        })
    return situations

def proposer_vacance(base_centimes, jours_vacants_, jours_annee):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import _arrondi_demi_haut
    if base_centimes <= 0 or jours_vacants_ <= 0:
        return 0
    return _arrondi_demi_haut(int(base_centimes) * int(jours_vacants_), int(jours_annee))

def _provisions_encaissees_jusqua(id_locataire, annee):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import (
        _annees_de, charger_paiements, paiements_datees_du_flux, tva_par_annee_du_flux, ventiler_flux,
    )
    from db.ventilation_loyers import sql_tva_figee
    flux = fetchall(f"""
        SELECT id_transaction, mois_facturation, date_encaissement, loyer_hc_appele, charges_appelees,
               remise_base, remise_taxe, report_mois_precedent, total_encaisse_reel, {sql_tva_figee(None)}
        FROM flux_financiers WHERE id_locataire = ? AND COALESCE(archive, 0) = 0
    """, (id_locataire,))
    banque, details = charger_paiements(fx['id_transaction'] for fx in flux)
    total = 0
    for fx in flux:
        _source, par_date, _motif = paiements_datees_du_flux(fx, banque, details)
        if not par_date:
            continue
        par_annee = _annees_de(par_date)
        for a, (_part_loyer, provisions) in ventiler_flux(fx, par_annee, tva_par_annee_du_flux(fx, par_date)).items():
            if a <= annee:
                total += provisions
    return total

def _complements_payes(id_locataire, annee):
    """Documentation retirée de la version publique."""
    ids = [r['id_reg'] for r in fetchall(
        "SELECT id_reg FROM regularisations_charges WHERE id_locataire = ? AND COALESCE(archive, 0) = 0 AND annee <= ?",
        (id_locataire, int(annee)))]
    return sum(lu['recus'] - lu['rendus'] for lu in restes_a_payer(ids, jusqu_a=f'{int(annee)}-12-31').values())

def proposer_depart(id_locataire, annee):
    """Documentation retirée de la version publique."""
    regs = fetchall("""
        SELECT charges_reelles FROM regularisations_charges
        WHERE id_locataire = ? AND COALESCE(archive, 0) = 0 AND annee <= ?
    """, (id_locataire, int(annee)))
    charges_reelles = sum(int(r['charges_reelles'] or 0) for r in regs)
    provisions = _provisions_encaissees_jusqua(id_locataire, int(annee))
    retenue_dg = 0

    ponts = fetchall("""
        SELECT d.montant FROM depenses d
        WHERE COALESCE(d.archive, 0) = 0
          AND d.id_regularisation_source IN (
              SELECT id_reg FROM regularisations_charges WHERE id_locataire = ? AND annee <= ?)
    """, (id_locataire, int(annee)))
    deja_deduit_pont = sum(int(p['montant'] or 0) for p in ponts)
    complements = _complements_payes(id_locataire, annee)
    brut = charges_reelles - provisions - retenue_dg - deja_deduit_pont - complements

    gere = _bien_gere_pour_locataire(id_locataire, int(annee))
    return {
        'charges_reelles': charges_reelles, 'nb_regularisations': len(regs),
        'provisions_encaissees': provisions, 'retenue_dg_charges': retenue_dg,
        'deja_deduit_pont': deja_deduit_pont, 'nb_pont': len(ponts), 'complements_payes': complements,
        'gere_par_agence': gere,
        'proposition': None if gere else min(max(0, brut), max(0, charges_reelles)),
    }

def _bien_gere_pour_locataire(id_locataire, annee):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    from db.gestion_deleguee import get_versements_deleguee_societe
    loc = fetchone("""
        SELECT l.id_bien_affecte AS id_bien, l.date_entree_bail, b.id_societe, COALESCE(b.gestion_deleguee, 0) AS gere
        FROM locataires l LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte WHERE l.id_locataire = ?
    """, (id_locataire,))
    if not loc:
        return False
    if loc['gere']:
        return True
    entree = _date_iso(loc['date_entree_bail'])
    depart = _date_iso(date_depart_fiscale(id_locataire))
    for v in get_versements_deleguee_societe(loc['id_societe']):
        if v['id_bien'] != loc['id_bien']:
            continue
        if (v['id_locataire'] or '') not in ('', id_locataire):
            continue
        debut = _date_iso(v['periode_debut']) or _date_iso(v['date_versement'])
        fin = _date_iso(v['periode_fin']) or _date_iso(v['date_versement'])
        if debut is None and fin is None:
            return True
        debut, fin = debut or fin, fin or debut
        if (depart is None or debut <= depart) and (entree is None or fin >= entree):
            return True
    return False

def lien_carte(id_societe, annee):
    """Documentation retirée de la version publique."""
    return f"/fiscal/2072/{quote(str(id_societe), safe='')}?annee={int(annee)}#constats-225"

def _est_ir(id_societe):
    soc = fetchone("SELECT regime_fiscal FROM societes WHERE id_societe = ?", (id_societe,))
    return bool(soc) and (soc['regime_fiscal'] or '').strip() == 'IR'

def _euros(centimes):
    from db.fiscal._commun import euros_fr
    return euros_fr(centimes)

def points_constats(id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    if not _est_ir(id_societe):
        return []
    faits = _collecter(id_societe, annee)
    lien = lien_carte(id_societe, annee)
    points = []

    departs = [l for l in _departs_de_l_annee(faits)
               if _constat_actif(faits, id_locataire=l['id_locataire'], annee=annee) is None]
    if departs:
        n = len(departs)
        points.append({
            'code': CODE_DEPART_A_VALIDER, 'nombre': n, 'montant': 0,
            'message': (f"{n} locataire{'s' if n > 1 else ''} parti{'s' if n > 1 else ''} en {annee} sans constat de "
                        "charges non récupérées : la ligne 225 reste à 0,00 € tant que vous n'avez pas validé le "
                        "montant (0,00 € si rien n'est à déduire)."),
            'lien': lien, 'libelle_lien': 'Valider le constat',
        })

    vacants, sans_occupant = [], []
    for s in _situation_biens(faits):
        if s['constat'] is not None or s['base'] <= 0:
            continue
        if s['sans_occupant']:
            sans_occupant.append(s)
        elif s['jours_vacants'] > 0:
            vacants.append(s)
    if vacants:
        n, base = len(vacants), sum(s['base'] for s in vacants)
        points.append({
            'code': CODE_VACANCE_A_VALIDER, 'nombre': n, 'montant': base,
            'message': (f"{n} bien{'s' if n > 1 else ''} vacant{'s' if n > 1 else ''} une partie de {annee} avec des "
                        f"charges récupérables payées ({_euros(base)}) sans constat de vacance : validez le montant "
                        "retenu (0,00 € si rien n'est à déduire)."),
            'lien': lien, 'libelle_lien': 'Valider le constat',
        })

    vendus = [s for s in vacants if s['archive']]
    if vendus:
        points.append({
            'code': CODE_VENTE_DATE_INCONNUE, 'nombre': len(vendus), 'montant': sum(s['base'] for s in vendus),
            'message': "La date de vente n'est pas connue : vérifiez que la vacance proposée s'arrête à la vente.",
            'lien': lien, 'libelle_lien': 'Vérifier la vacance',
        })
    if sans_occupant:
        n, base = len(sans_occupant), sum(s['base'] for s in sans_occupant)
        points.append({
            'code': CODE_BAIL_NON_SAISI, 'nombre': n, 'montant': base,
            'message': (f"{n} bien{'s' if n > 1 else ''} sans locataire enregistré avec des charges récupérables "
                        f"payées ({_euros(base)}) : vacance réelle ou bail non saisi ? Aucune déduction de vacance "
                        "n'est proposée tant qu'aucun locataire n'est enregistré."),
            'lien': lien, 'libelle_lien': 'Voir ces biens',
        })

    a_revoir = _constats_a_revoir(faits)
    if a_revoir:
        n, montant = len(a_revoir), sum(c['montant'] for c, _ in a_revoir)

        archives = {b['id_bien'] for b in faits['biens'] if b['archive']}
        tous_archives = all(c['motif'] == MOTIF_VACANCE and c['id_bien'] in archives for c, _ in a_revoir)
        conseil = (". Retirez le constat : rien n'est retiré automatiquement." if tous_archives else
                   ". Retirez le constat ou validez-le de nouveau : rien n'est retiré automatiquement.")
        points.append({
            'code': CODE_CONSTAT_A_REVOIR, 'nombre': n, 'montant': montant,
            'message': (f"{n} constat{'s' if n > 1 else ''} de la ligne 225 à revoir ({_euros(montant)} toujours "
                        f"compté{'s' if n > 1 else ''}) : "
                        + " ; ".join(f"{LIBELLES_MOTIF[c['motif']].lower()} — {raison}" for c, raison in a_revoir[:3])
                        + (" ; ..." if n > 3 else "")
                        + conseil),
            'lien': lien, 'libelle_lien': 'Revoir le constat',
        })

    sortis = _sortis_sans_date(faits)
    if sortis:
        n = len(sortis)
        points.append({
            'code': CODE_DEPART_SANS_DATE, 'nombre': n, 'montant': 0,
            'message': (f"{n} locataire{'s' if n > 1 else ''} « Sorti » sans date de départ lisible : l'année du "
                        "départ est inconnue, la ligne 225 ne peut pas être constatée."),
            'lien': lien, 'libelle_lien': 'Voir les locataires',
        })

    ancienne = fetchone("""
        SELECT COUNT(*) AS nombre, COALESCE(SUM(montant), 0) AS montant FROM depenses
        WHERE id_societe = ? AND strftime('%Y', date_depense) = ? AND archive = 0
          AND id_regularisation_source IS NOT NULL
    """, (id_societe, str(annee)))
    if ancienne and ancienne['nombre']:
        n, montant = int(ancienne['nombre']), int(ancienne['montant'])
        points.append({
            'code': CODE_DEDUCTION_ANCIENNE_REGLE, 'nombre': n, 'montant': montant,
            'message': (f"{n} dépense{'s' if n > 1 else ''} générée{'s' if n > 1 else ''} depuis une régularisation "
                        f"({_euros(montant)}) selon l'ancienne règle, déduite{'s' if n > 1 else ''} en {annee} : à "
                        "vérifier. Si le locataire est parti, faites un constat de départ (la proposition en tient "
                        "compte) ; sinon archivez la dépense : un locataire en place n'ouvre aucune déduction."),
            'lien': (f"/depenses?id_societe={quote(str(id_societe), safe='')}&annee={annee}"
                     f"&q={quote('Régularisation de charges', safe='')}"),
            'libelle_lien': 'Voir ces dépenses',
        })
    return points

def _cle_ligne(motif, id_locataire=None, id_bien=None):
    return f"{motif}:{id_locataire or id_bien or ''}"

def carte_constats(id_societe, annee):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    faits = _collecter(id_societe, annee)
    lignes = []
    for l in _departs_de_l_annee(faits):
        constat = _constat_actif(faits, motif=MOTIF_DEPART, id_locataire=l['id_locataire'], annee=annee)
        autre = _constat_actif(faits, id_locataire=l['id_locataire'], annee=annee)
        lignes.append({
            'cle': _cle_ligne(MOTIF_DEPART, id_locataire=l['id_locataire']), 'motif': MOTIF_DEPART,
            'libelle': f"Départ de {l['nom']}", 'id_locataire': l['id_locataire'], 'id_bien': l['id_bien'],
            'adresse': l['adresse_complete'], 'date_evenement': l['depart'], 'date_fr': date_fr(l['depart']),
            'proposition': proposer_depart(l['id_locataire'], annee), 'constat': constat,
            'deja_constate_ailleurs': (autre if (constat is None and autre is not None) else None),
        })
    for s in _situation_biens(faits):
        if s['constat'] is None and s['base'] <= 0:
            continue
        if not s['sans_occupant'] and not s['jours_vacants'] and s['constat'] is None:
            continue
        proposition = (None if s['sans_occupant']
                       else proposer_vacance(s['base'], s['jours_vacants'], s['jours_annee']))
        lignes.append({
            'cle': _cle_ligne(MOTIF_VACANCE, id_bien=s['id_bien']), 'motif': MOTIF_VACANCE,
            'libelle': f"Vacance de {s['adresse']}", 'id_locataire': None, 'id_bien': s['id_bien'],
            'adresse': s['adresse'], 'sans_occupant': s['sans_occupant'],
            'jours_vacants': s['jours_vacants'], 'jours_annee': s['jours_annee'], 'base': s['base'],
            'proposition': proposition, 'constat': s['constat'],
        })
    noms = {l['id_locataire']: l for l in faits['locataires']}
    adresses = {b['id_bien']: b['adresse_complete'] or b['id_bien'] for b in faits['biens']}
    perimes = {c['id_constat']: raison for c, raison in _constats_a_revoir(faits)}
    valides = []
    for c in faits['constats']:
        if c['annee'] != annee:
            continue
        loc = noms.get(c['id_locataire'])
        valides.append({
            **c, 'libelle_motif': LIBELLES_MOTIF.get(c['motif'], c['motif']),
            'locataire_nom': loc['nom'] if loc else '', 'adresse': adresses.get(c['id_bien'], c['id_bien']),
            'date_fr': date_fr(c['date_evenement']) if c['date_evenement'] else '',
            'a_revoir': perimes.get(c['id_constat'], ''),
        })
    total = sum(c['montant'] for c in valides)
    return {
        'annee': annee, 'id_societe': id_societe, 'lignes': lignes, 'valides': valides, 'total': total,
        'a_valider': sum(1 for l in lignes if l['constat'] is None),
        'sortis_sans_date': [{'id_locataire': l['id_locataire'], 'nom': l['nom'], 'adresse': l['adresse_complete']}
                             for l in _sortis_sans_date(faits)],
        'locataires_choix': [{'id_locataire': l['id_locataire'], 'nom': l['nom'], 'adresse': l['adresse_complete']}
                             for l in faits['locataires'] if not l['archive']],
        'recuperables_payees': faits['recuperables']['montant'],
    }

def refus_recuperable(categorie, recuperable):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import sort_categorie, SORT_NON_DEDUCTIBLE
    try:
        coche = int(recuperable or 0) == 1
    except (TypeError, ValueError):
        coche = False
    if coche and sort_categorie(categorie, regle_teom=False, pour_deduction=False)[0] == SORT_NON_DEDUCTIBLE:
        return (f"La catégorie « {(categorie or '').strip()} » n'est pas déductible : elle ne peut pas être "
                "une charge récupérable sur le locataire. Choisissez « Non récupérable », ou une autre catégorie.")
    return None

def lire_montant_saisi(texte):
    """Documentation retirée de la version publique."""
    from helpers import euros_to_cents_ou_none
    brut = str(texte if texte is not None else '').strip()
    if not brut:
        raise ConstatInvalide("Saisissez le montant retenu en euros (0,00 si rien n'est à déduire) : un champ vide "
                              "n'est pas un constat.")
    if not re.fullmatch(r"[0-9\s .,]+", brut):
        raise ConstatInvalide(f"Le montant « {brut} » n'est pas lisible : saisissez-le en euros, sans symbole "
                              "(ex. 123,45 ou 0).")

    compact = re.sub(r"\s", "", brut)
    dernier = max(compact.rfind(','), compact.rfind('.'))
    if dernier >= 0 and len(compact) - dernier - 1 > 2:
        raise ConstatInvalide(f"Le montant « {brut} » a plus de deux décimales : saisissez-le en euros avec au plus "
                              "deux chiffres après la virgule (ex. 1234,56).")
    centimes = euros_to_cents_ou_none(brut)
    if centimes is None:
        raise ConstatInvalide(f"Le montant « {brut} » n'est pas lisible : saisissez-le en euros (ex. 123,45 ou 0).")
    return centimes

def enregistrer_constat(id_societe, annee, motif, montant_centimes, id_locataire=None, id_bien=None,
                        date_evenement='', notes=''):
    """Documentation retirée de la version publique."""
    annee = int(annee)
    montant = int(montant_centimes)
    if not 2000 <= annee <= 2100:
        raise ConstatInvalide("Année invalide.")
    if motif not in MOTIFS:
        raise ConstatInvalide("Motif de constat inconnu.")
    if montant < 0:
        raise ConstatInvalide("Le montant retenu ne peut pas être négatif.")
    if not _est_ir(id_societe):
        raise ConstatInvalide("Les constats de la ligne 225 ne concernent que les sociétés au régime IR.")
    faits = _collecter(id_societe, annee)

    if motif == MOTIF_VACANCE:

        bien = next((b for b in faits['biens'] if b['id_bien'] == id_bien
                     and (not b['archive'] or faits['recuperables']['par_bien'].get(id_bien, 0) > 0)), None)
        if not bien:
            raise ConstatInvalide("Ce bien n'appartient pas à cette société (ou il est archivé sans charges récupérables "
                                  f"payées en {annee}) : constat refusé.")
        id_locataire, date_evenement = None, ''
        detail = next(({'base': s['base'], 'jours_vacants': s['jours_vacants'], 'jours_annee': s['jours_annee'],
                        'sans_occupant': s['sans_occupant'],
                        'proposition': (None if s['sans_occupant'] else
                                        proposer_vacance(s['base'], s['jours_vacants'], s['jours_annee']))}
                       for s in _situation_biens(faits) if s['id_bien'] == id_bien), {})
    else:
        loc = next((l for l in faits['locataires'] if l['id_locataire'] == id_locataire), None)
        if not loc:
            raise ConstatInvalide("Ce locataire n'appartient pas à cette société : constat refusé.")
        id_bien = loc['id_bien']
        if motif == MOTIF_DEPART:
            if not loc['depart'] or loc['depart'][:4] != str(annee):
                raise ConstatInvalide(
                    f"Aucun départ de ce locataire n'est enregistré en {annee} : la déduction se constate l'année "
                    "du départ (BOFiP, charges non récupérées). Renseignez la sortie du locataire, ou choisissez "
                    "« jugement d'expulsion » / « surendettement » avec la date du jugement.")
            date_evenement = loc['depart']
        else:
            d = _date_iso(date_evenement)
            if not d:
                raise ConstatInvalide("Saisissez la date du jugement (jour/mois/année) pour ce constat.")
            if d.year != annee:
                raise ConstatInvalide(f"La date du jugement ({date_fr(date_evenement)}) n'est pas en {annee} : "
                                      "le constat se rattache à l'année de cette date.")
            date_evenement = d.isoformat()

        autre = next((c for c in faits['constats'] if c['id_locataire'] == id_locataire
                      and c['annee'] == annee and c['motif'] != motif), None)
        if autre:
            raise ConstatInvalide(
                f"Un constat existe déjà pour ce locataire en {annee} ({LIBELLES_MOTIF.get(autre['motif'])}, "
                f"{_euros(autre['montant'])}) : retirez-le avant d'en saisir un autre, la charge ne se déduit "
                "qu'une fois la même année.")
        detail = proposer_depart(id_locataire, annee) if motif == MOTIF_DEPART else {}

    detail_json = json.dumps(detail, ensure_ascii=True)
    maintenant = datetime.now().isoformat(timespec='seconds')
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        if motif == MOTIF_VACANCE:
            existant = conn.execute(
                "SELECT id_constat FROM constats_charges_non_recuperees "
                "WHERE motif='vacance' AND id_bien=? AND annee=? AND COALESCE(archive,0)=0",
                (id_bien, annee)).fetchone()
        else:
            existant = conn.execute(
                "SELECT id_constat FROM constats_charges_non_recuperees "
                "WHERE id_locataire=? AND annee=? AND motif=? AND COALESCE(archive,0)=0",
                (id_locataire, annee, motif)).fetchone()
        if existant:
            conn.execute(
                "UPDATE constats_charges_non_recuperees SET montant=?, date_evenement=?, detail_proposition=?, "
                "notes=?, date_saisie=? WHERE id_constat=?",
                (montant, date_evenement, detail_json, notes or '', maintenant, existant['id_constat']))
            return existant['id_constat']
        curseur = conn.execute(
            "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
            "date_evenement, montant, detail_proposition, notes, date_saisie) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (id_societe, id_bien or '', id_locataire, annee, motif, date_evenement, montant, detail_json,
             notes or '', maintenant))
        return curseur.lastrowid

def retirer_constat(id_societe, id_constat):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        ligne = conn.execute(
            "SELECT annee FROM constats_charges_non_recuperees "
            "WHERE id_constat=? AND id_societe=? AND COALESCE(archive,0)=0", (id_constat, id_societe)).fetchone()
        if not ligne:
            raise ConstatInvalide("Ce constat n'existe pas (ou il est déjà retiré) pour cette société.")
        conn.execute(
            "UPDATE constats_charges_non_recuperees SET archive=1, date_archive=? WHERE id_constat=?",
            (datetime.now().isoformat(timespec='seconds'), id_constat))
        return int(ligne['annee'])
