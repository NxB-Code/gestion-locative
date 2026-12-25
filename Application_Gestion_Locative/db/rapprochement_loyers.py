"""Documentation retirée de la version publique."""
import logging
import re
from datetime import date
from itertools import accumulate

from db.core import get_db_context
from db.point_de_reprise import date_reprise_fr, refus_paiement_flux
from db.regularisation_paiements import SQL_PART_DE_R, retirer_les_paiements_des_lignes
from db.ventilation_loyers import (appel_propre_flux, mois_dans_le_compte, sql_appel_propre, ventiler_paiements)

REFUS_LIGNE_INTROUVABLE = "Ligne bancaire introuvable."
REFUS_LOYER_INTROUVABLE = "Paiement cible introuvable."
REFUS_ARCHIVE = "Ce loyer est archivé : aucun paiement ne peut y être marqué."
REFUS_LIGNE_SANS_SOCIETE = "Ligne bancaire sans entité — à vérifier."
REFUS_LOYER_SANS_SOCIETE = "Paiement sans entité résolue — à vérifier."
REFUS_SOCIETES = "Ligne bancaire et paiement de sociétés différentes — à décider."
REFUS_LOYER_RAPPROCHE = "Paiement déjà rapproché."
REFUS_LOYER_SANS_MOIS = ("Ce loyer n'a pas de mois : donnez-lui son mois dans « Modifier », puis recommencez. "
                         "Rien n'a été modifié.")
REFUS_LIGNE_LIEE = "Ligne bancaire déjà rapprochée."
REFUS_CHOIX_A_FAIRE = ("Ce virement peut être le paiement déjà saisi, ou un autre paiement. Dites lequel, puis recommencez. "
                       "Rien n'a été modifié.")
REFUS_CHOIX_PERIME = ("Ce choix n'est plus possible : les paiements de ce loyer ont changé. Cliquez de nouveau sur le loyer. "
                      "Rien n'a été modifié.")
REFUS_PAS_UN_PAIEMENT = ("Cette ligne n'est pas un paiement reçu : elle ne se rapproche qu'à un loyer du même mois. "
                         "Rien n'a été modifié.")

SCORE_LIEN_ANNULE = 0

_SCORE_D_UNE_QUESTION = 90
_JOURS_MAXIMUM = 31
_JOURS_D_AVANCE = 10
_ECART_JOURNAL_PERDU = 500
_MOTIF_PAIEMENTS_PRIS = re.compile(r'paiements=([0-9,]+)')
_NOMS_DES_MOIS = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre',
                  'novembre', 'décembre')

def _euros(centimes):
    from db.fiscal._commun import euros_fr
    return euros_fr(centimes)

def libelle_mois(mois):
    """Documentation retirée de la version publique."""
    texte = str(mois or '')
    if len(texte) >= 7 and texte[:4].isdigit() and texte[5:7].isdigit() and 1 <= int(texte[5:7]) <= 12:
        return f'{_NOMS_DES_MOIS[int(texte[5:7]) - 1]} {texte[:4]}'
    return texte

def _de(mot):
    """Documentation retirée de la version publique."""
    return f"d'{mot}" if mot[:1] in ('a', 'o') else f'de {mot}'

def _date_fr(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}'

def _cheque_garde_son_annee(annee):
    """Documentation retirée de la version publique."""
    return f"Un chèque ou des espèces reçus en {annee} : laissez la ligne telle quelle, la recette reste en {annee}. "

def _jours_d_ecart(a, b):
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)

def note_bien_avant_la_banque(versements, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    dates = _dates_notees(versements, montant)
    banque = date_iso_canonique(date_banque)
    if not banque or not dates or not all(dates):
        return False
    return all((date.fromisoformat(banque) - date.fromisoformat(j)).days > _JOURS_D_AVANCE for j in dates)

def _dates_notees(versements, montant):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    return [date_iso_canonique(j) for m, j in versements if m == montant] or [date_iso_canonique(j) for _, j in versements]

def restes_une_fois_reparti(conn, id_locataire, mois_loyer, mois_banque):
    """Documentation retirée de la version publique."""
    fiche, loyers = locataire_du_compte(conn, id_locataire)
    arriere = max(0, ventiler(fiche, [f for f in loyers if (f['mois_facturation'] or '') < mois_loyer]).solde_net)
    suite = [f for f in loyers if mois_loyer <= (f['mois_facturation'] or '') <= mois_banque]
    return {m.id_transaction: m.reste_loyer
            for m in ventiler_paiements(suite, arriere, mois_reprise=fiche['mois_reprise']).mois}

def loyer_attendu_au_mois_de_la_banque(conn, id_locataire, mois_loyer, versements, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    banque = date_iso_canonique(date_banque)
    if not banque or not mois_loyer or mois_loyer >= banque[:7]:
        return ''
    nom_du_mois = f'{banque[5:7]}/{banque[:4]}'
    du_mois = conn.execute("SELECT * FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ? AND archive = 0",
                           (id_locataire, banque[:7])).fetchall()
    if du_mois:
        couverts = restes_une_fois_reparti(conn, id_locataire, mois_loyer, banque[:7])

        reste = sum(max(0, min(du, couverts.get(f['id_transaction'], du))) for f in du_mois
                    for du in [appel_propre_flux(f) - (f['total_encaisse_reel'] or 0)])
        return f'celui de {nom_du_mois} attend encore {_euros(reste)}' if reste else ''
    if any(j and j >= banque for j in _dates_notees(versements, montant)):
        return ''
    from db.operations import date_depart_fiscale
    depart = date_depart_fiscale(id_locataire)
    if depart and depart[:7] < banque[:7]:
        return ''
    return f"celui de {nom_du_mois} n'est pas encore créé (à créer s'il est dû)"

def detail_ligne_rapprochee(conn, ligne, id_cible, passe, statut, score,
                             montant_centimes, mois_op, paiement_auto_ok=True):
    """Documentation retirée de la version publique."""
    cible_libelle = '—'
    if passe == 'depenses':
        dep = conn.execute(
            "SELECT categorie, libelle FROM depenses WHERE id_depense = ?",
            (id_cible,)
        ).fetchone()
        if dep:
            cible_libelle = dep['libelle'] or dep['categorie'] or '—'
    else:
        flux = conn.execute("""
            SELECT l.identite_complete
            FROM flux_financiers f
            LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
            WHERE f.id_transaction = ?
        """, (id_cible,)).fetchone()
        if flux:
            cible_libelle = flux['identite_complete'] or '—'
    return {
        'id_ligne':          ligne['id_ligne'],
        'id_transaction':    id_cible,
        'passe':             passe,
        'statut':            statut,
        'score':             score,
        'montant_centimes':  montant_centimes,
        'date_operation':    ligne['date_operation'] or '',
        'libelle':           ligne['libelle'] or '',
        'mois':              mois_op,
        'cible_libelle':     cible_libelle,
        'paiement_auto_ok':  paiement_auto_ok,
    }

def geste_a_la_main(ligne, suivants):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    if not suivants:
        return "Rapprochez cette ligne à la main avec le bon loyer."
    mois = date_iso_canonique(ligne['date_operation'])
    return (f"Si ce virement règle le loyer de {mois[5:7]}/{mois[:4]} ou un plus ancien, absent du logiciel, laissez "
            "cette ligne telle quelle. Ne la rapprochez d'un loyer du mois suivant que s'il a été payé d'avance.")

def texte_de_l_ecart(loyer, montant):
    """Documentation retirée de la version publique."""
    from db.loyers import _eur_fr
    chiffre = loyer['encaisse'] or loyer['appele']
    if chiffre == montant:
        return ''
    nature = 'déjà encaissés' if loyer['encaisse'] else 'appelés'
    mois = f"{loyer['mois'][5:7]}/{loyer['mois'][:4]}"
    if loyer['encaisse'] and loyer['attend']:
        return f"le loyer de {loyer['nom']} ({mois}) attend encore ce montant ({_eur_fr(chiffre)} {nature})."
    if chiffre > 0 and montant > chiffre and montant % chiffre == 0:
        return f"elle vaut {montant // chiffre} fois le loyer de {loyer['nom']} ({mois}, {_eur_fr(chiffre)} {nature})."
    return f"le loyer de {loyer['nom']} ({mois}) porte {_eur_fr(chiffre)} {nature}, écart de {_eur_fr(abs(chiffre - montant))}."

def _mois_du_loyer(loyer):
    return f"{loyer['nom']} ({loyer['mois'][5:7]}/{loyer['mois'][:4]})"

def doute_sur_le_mois_d_avant(conn, loyer, montant, date_banque):
    """Documentation retirée de la version publique."""
    attendu = loyer_attendu_au_mois_de_la_banque(
        conn, loyer['id_locataire'], loyer['mois'], loyer['verses'], montant, date_banque)
    return f"le loyer de {_mois_du_loyer(loyer)} est déjà noté payé de ce montant, mais {attendu}." if attendu else ''

def recette_d_une_autre_annee(loyer, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    banque = date_iso_canonique(date_banque) or ''
    de_ce_montant = any(m == montant for m, _ in loyer['verses'])
    annees = {j[:4] for j in _dates_notees(loyer['verses'], montant) if j}
    autres = sorted(annees - {banque[:4]})
    if not banque or not autres or (de_ce_montant and banque[:4] in annees):
        return ''
    ailleurs = ' et '.join(autres)
    return (f"Ligne bancaire du {_date_fr(banque)} ({_euros(montant)}) NON rapprochée : le loyer de {_mois_du_loyer(loyer)} est déjà noté "
            f"payé {'en partie ' if len(annees) > len(autres) else ''}en {ailleurs}. Relier cette ligne déplacerait la recette de {ailleurs} "
            f"vers {banque[:4]}. {_cheque_garde_son_annee(ailleurs)}Un virement : mettez-le au {_date_fr(banque)} dans "
            "« Détail paiements » de ce loyer, puis rapprochez la ligne à la main.")

def remarque_mois_d_avant_solde(conn, loyer, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    attendu = loyer_attendu_au_mois_de_la_banque(conn, loyer['id_locataire'], loyer['mois'], [], montant, date_banque)
    return (f"Ligne bancaire du {_date_fr(date_iso_canonique(date_banque))} ({_euros(montant)}) reliée au loyer de "
            f"{_mois_du_loyer(loyer)}, impayé de ce montant" + (f' ; {attendu}.' if attendu else '.'))

def _jour(detail):
    return str(detail.get('date_paiement') or '')[:10]

def _proximite(details, date_banque):
    """Documentation retirée de la version publique."""
    jours = [_jour(d) for d in details]
    try:
        if any(_jours_d_ecart(j, date_banque) > _JOURS_MAXIMUM for j in jours):
            return 'loin'
    except ValueError:
        return 'loin'
    return 'annee' if any(j[:4] != date_banque[:4] for j in jours) else 'ok'

def locataire_du_compte(conn, id_locataire):
    """Documentation retirée de la version publique."""
    fiche = conn.execute("SELECT identite_complete, solde_ouverture, mois_reprise FROM locataires WHERE id_locataire = ?",
                         (id_locataire,)).fetchone()
    loyers = [dict(r) for r in conn.execute(
        "SELECT f.* FROM flux_financiers f WHERE f.id_locataire = ? AND f.archive = 0 "
        "ORDER BY f.mois_facturation, f.id_transaction", (id_locataire,)).fetchall()]
    return (dict(fiche) if fiche else None), loyers

def ventiler(fiche, loyers):
    return ventiler_paiements(loyers, fiche['solde_ouverture'], mois_reprise=fiche['mois_reprise'])

def _journal_des_rattachements(conn):
    """Documentation retirée de la version publique."""
    journal = {}
    for entree in conn.execute("SELECT entite_id, detail_apres FROM journal_audit WHERE type_action = 'ligne_rattachee' "
                               "ORDER BY rowid DESC").fetchall():
        journal.setdefault(str(entree['entite_id']), []).append(entree)
    return journal

def _paiements_nommes_au_journal(conn, id_ligne, id_transaction, journal=None):
    """Documentation retirée de la version publique."""
    if journal is None:
        entrees = conn.execute("SELECT detail_apres FROM journal_audit WHERE type_action = 'ligne_rattachee' "
                               "AND entite_id = ? ORDER BY rowid DESC", (str(id_ligne),)).fetchall()
    else:
        entrees = journal.get(str(id_ligne))
    if not entrees:
        return None
    motif = re.compile(rf'id_transaction={re.escape(str(id_transaction))}(?:,|$)')
    for entree in entrees:
        texte = str(entree['detail_apres'] or '')
        if not motif.search(texte):
            continue
        nommes = _MOTIF_PAIEMENTS_PRIS.search(texte)
        return [int(i) for i in nommes.group(1).split(',') if i] if nommes else None
    return None

def comptes_des_paiements(conn, id_locataire, journal=None):
    """Documentation retirée de la version publique."""
    from db import loyers as _loyers
    encaisses = {r['id_transaction']: int(r['total_encaisse_reel'] or 0) for r in conn.execute(
        "SELECT id_transaction, total_encaisse_reel FROM flux_financiers WHERE id_locataire = ?",
        (id_locataire,)).fetchall()}
    details = [dict(r) for r in conn.execute(
        "SELECT d.* FROM flux_paiements_details d JOIN flux_financiers f ON f.id_transaction = d.id_transaction "
        "WHERE f.id_locataire = ? ORDER BY d.id", (id_locataire,)).fetchall()]
    lignes = [dict(r) for r in conn.execute(
        f"SELECT r.id_ligne, {SQL_PART_DE_R} AS montant, r.date_operation, f.id_transaction AS id_loyer "
        "FROM releve_bancaire r "
        "JOIN flux_financiers f ON f.id_transaction IN (r.id_transaction, r.id_transaction_matched) "
        "WHERE f.id_locataire = ? ORDER BY r.date_operation, r.id_ligne", (id_locataire,)).fetchall()]
    liens = {(str(l['id_ligne']), l['id_loyer']) for l in lignes}
    createurs, hors_banque = set(), []
    for detail in details:
        motif = _loyers._MOTIF_LIGNE_BANQUE.match(str(detail.get('reference_paiement') or ''))
        if motif and (motif.group(1), detail['id_transaction']) in liens:
            createurs.add(motif.group(1))
        else:
            hors_banque.append(detail)
    existants = {d['id'] for d in details}
    pris, sans_journal = {}, []
    for ligne in lignes:
        montant = int(ligne['montant'] or 0)
        if str(ligne['id_ligne']) in createurs or montant <= 0:
            continue
        nommes = _paiements_nommes_au_journal(conn, ligne['id_ligne'], ligne['id_loyer'], journal)
        if nommes is not None:
            presents = [i for i in nommes if i in existants]
            pris.update({i: ligne['id_loyer'] for i in presents})
            if len(presents) == len(nommes):
                continue
        if montant - encaisses.get(ligne['id_loyer'], 0) > _ECART_JOURNAL_PERDU:
            jour_ligne = str(ligne['date_operation'] or '')[:10]
            for detail in hors_banque:
                try:
                    proche = _jours_d_ecart(_jour(detail), jour_ligne) <= _JOURS_MAXIMUM
                except ValueError:
                    proche = False
                if proche:
                    pris[detail['id']] = ligne['id_loyer']
        else:
            sans_journal.append(ligne)
    for ligne in sans_journal:
        du_loyer = [d for d in hors_banque if d['id_transaction'] == ligne['id_loyer'] and d['id'] not in pris]
        meme = next((d for d in du_loyer if int(d['montant_paye'] or 0) == int(ligne['montant'] or 0)), None)
        for detail in ([meme] if meme is not None else du_loyer):
            pris[detail['id']] = ligne['id_loyer']
    libres = {}
    for detail in hors_banque:
        if detail['id'] not in pris:
            libres.setdefault(detail['id_transaction'], []).append(detail)
    return libres, pris

def paiements_libres(conn, id_transaction):
    """Documentation retirée de la version publique."""
    loyer = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if not loyer:
        return []
    return comptes_des_paiements(conn, loyer['id_locataire'])[0].get(id_transaction, [])

def paiement_pris_par_une_autre_ligne(conn, id_transaction):
    """Documentation retirée de la version publique."""
    loyer = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if not loyer:
        return False
    pris = comptes_des_paiements(conn, loyer['id_locataire'])[1]
    return any(pris.get(d['id'], id_transaction) != id_transaction for d in _details(conn, id_transaction))

def loyers_confirmes_par_un_virement(ids_loyers):
    """Documentation retirée de la version publique."""
    ids, confirmes, pris_du_compte = {i for i in ids_loyers if i}, set(), {}
    if not ids:
        return confirmes
    try:
        with get_db_context() as conn:
            if not conn.execute("SELECT 1 FROM journal_audit WHERE type_action = 'ligne_rattachee' LIMIT 1").fetchone():
                return confirmes
            for id_loyer in ids:
                loyer = conn.execute("SELECT id_locataire, total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?",
                                     (id_loyer,)).fetchone()
                details = _details(conn, id_loyer) if loyer else []
                if not details or sum(int(d['montant_paye'] or 0) for d in details) != int(loyer['total_encaisse_reel'] or 0):
                    continue
                compte = loyer['id_locataire']
                if compte not in pris_du_compte:
                    pris_du_compte[compte] = comptes_des_paiements(conn, compte)[1]
                if all(d['id'] in pris_du_compte[compte] for d in details):
                    confirmes.add(id_loyer)
    except Exception:
        logging.exception("Loyers confirmés par un virement : lecture impossible")
        return set()
    return confirmes

def loyers_rapproches_a_montrer():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        rapproches = [r['id_transaction'] for r in conn.execute(
            "SELECT id_transaction FROM flux_financiers WHERE rapproche = 1 AND archive = 0").fetchall()]
        restes, avec_libre = {}, set()
        journal = _journal_des_rattachements(conn)
        for r in conn.execute("SELECT DISTINCT id_locataire FROM flux_financiers WHERE rapproche = 1 AND archive = 0 "
                              "AND id_locataire IS NOT NULL").fetchall():
            fiche, loyers = locataire_du_compte(conn, r['id_locataire'])
            avec_libre.update(comptes_des_paiements(conn, r['id_locataire'], journal)[0])
            if fiche:
                restes.update({m.id_transaction: m.reste for m in ventiler(fiche, loyers).mois})
    return {i for i in rapproches if restes.get(i, 0) > 0 or i in avec_libre}

def _details(conn, id_transaction):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id", (id_transaction,)).fetchall()]

def _rattachement(conn, loyer, loyers, libres, mois_reprise, montant, date_banque):
    """Documentation retirée de la version publique."""
    seuls = [[(loyer['id_transaction'], loyer['mois_facturation'], d)]
             for d in libres.get(loyer['id_transaction'], []) if int(d['montant_paye'] or 0) == montant]
    suite, total = [], 0
    rang = next((i for i, l in enumerate(loyers) if l['id_transaction'] == loyer['id_transaction']), None)
    for courant in (loyers[rang:] if rang is not None else []):
        if (int(courant['rapproche'] or 0) == 1
                or not mois_dans_le_compte(courant['mois_facturation'], mois_reprise)):
            break
        details = _details(conn, courant['id_transaction'])
        encaisse = int(courant['total_encaisse_reel'] or 0)
        ids_libres = {d['id'] for d in libres.get(courant['id_transaction'], [])}
        if (encaisse <= 0 or sum(int(d['montant_paye'] or 0) for d in details) != encaisse
                or any(d['id'] not in ids_libres for d in details)):
            break
        suite += [(courant['id_transaction'], courant['mois_facturation'], d) for d in details]
        total += encaisse
        if total >= montant:
            break
    candidats = seuls + ([suite] if suite and total == montant else [])
    autre_annee = None
    for retenus in candidats:
        proximite = _proximite([d for _, _, d in retenus], date_banque)
        if proximite == 'ok':
            return retenus, None
        if proximite == 'annee':
            autre_annee = autre_annee or retenus
    return None, autre_annee

def _difference_imputee(avant, apres):
    """Documentation retirée de la version publique."""
    imputes = {m.id_transaction: m.impute for m in avant.mois}
    repartition = []
    arriere = avant.reste_ouverture - apres.reste_ouverture
    if arriere:
        repartition.append({'mois': '', 'libelle': 'arriéré antérieur', 'montant': arriere})
    par_mois = {}
    for m in apres.mois:
        ecart = m.impute - imputes.get(m.id_transaction, 0)
        if ecart:
            par_mois[m.mois] = par_mois.get(m.mois, 0) + ecart
    repartition += [{'mois': mois, 'libelle': libelle_mois(mois), 'montant': par_mois[mois]} for mois in sorted(par_mois)]
    return repartition

def _alerte(conn, id_societe, id_locataire, montant, date_banque):
    """Documentation retirée de la version publique."""
    autre = conn.execute(
        "SELECT l.identite_complete, f.mois_facturation FROM flux_financiers f "
        "JOIN locataires l ON l.id_locataire = f.id_locataire JOIN biens b ON b.id_bien = l.id_bien_affecte "
        "WHERE b.id_societe = ? AND f.id_locataire != ? AND f.mois_facturation = ? "
        "AND COALESCE(f.rapproche, 0) = 0 AND COALESCE(f.archive, 0) = 0 "
        "AND " + sql_appel_propre('f') + " - COALESCE(f.total_encaisse_reel, 0) = ? "
        "ORDER BY l.identite_complete LIMIT 1", (id_societe, id_locataire, date_banque[:7], montant)).fetchone()
    if not autre:
        return None
    return (f"{autre['identite_complete']} attend aussi {_euros(montant)} pour {libelle_mois(autre['mois_facturation'])}. "
            "Vérifiez le libellé du virement.")

def _saisis_ailleurs(conn, fiche, loyers, libres, montant, date_banque, offerts=()):
    """Documentation retirée de la version publique."""
    trouves = []
    for loyer in loyers:
        if not mois_dans_le_compte(loyer['mois_facturation'], fiche['mois_reprise']):
            continue
        retenus, autre_annee = _rattachement(conn, loyer, loyers, libres, fiche['mois_reprise'], montant, date_banque)
        saisis = retenus or autre_annee
        if saisis and not any(d['id'] in offerts for _, _, d in saisis):
            trouves.append((retenus is None, saisis))
    return min(trouves, key=lambda t: t[0], default=None)

def _mois_des(saisis):
    return [libelle_mois(m) for m in dict.fromkeys(mois for _, mois, _ in saisis)]

def _alerte_deja_saisi(conn, fiche, loyers, libres, offerts, montant, date_banque):
    """Documentation retirée de la version publique."""
    trouve = _saisis_ailleurs(conn, fiche, loyers, libres, montant, date_banque, offerts)
    if trouve is None:
        return None
    autre_annee, saisis = trouve
    mois = _mois_des(saisis)
    if len(saisis) == 1:
        debut = f"Un paiement de {_euros(montant)} est déjà saisi le {_date_fr(_jour(saisis[0][2]))} sur {mois[0]}. "
    else:
        debut = f"Des paiements pour {_euros(montant)} sont déjà saisis sur {', '.join(mois)}. "
    if autre_annee:
        dates = 'sa date' if len(saisis) == 1 else 'leurs dates'
        annees = ' et '.join(sorted({_jour(d)[:4] for _, _, d in saisis} - {date_banque[:4]}))
        return debut + ("Si c'est le même, ne l'ajoutez pas ici. " + _cheque_garde_son_annee(annees)
                        + f"Un virement : corrigez d'abord {dates} dans « Détail paiements ».")
    vise = 'ce loyer' if len(mois) == 1 else f'le loyer {_de(mois[0])}'
    return debut + f"Si c'est le même, choisissez plutôt {vise}."

def _alerte_note_d_un_autre_montant(conn, loyer, fiche, du_compte, libres, avant, montant, date_banque):
    """Documentation retirée de la version publique."""
    from db.paye_par_locataire import MODE
    from db.virement_et_sommes_dues import _sommes_dues
    notes = [(_jour(d), l['mois_facturation'], int(d['montant_paye'] or 0), l['id_transaction']) for l in du_compte
             for d in libres.get(l['id_transaction'], [])
             if 0 < 3 * int(d['montant_paye'] or 0) < 4 * montant and d['mode_paiement'] not in ('Espèces', MODE)
             and _proximite([d], date_banque) != 'loin'
             and not (_jour(d)[:7] < date_banque[:7] and note_bien_avant_la_banque([(montant, _jour(d))], montant, date_banque))]
    if not notes:
        return None
    sans = ventiler(fiche, [dict(l, total_encaisse_reel=int(l['total_encaisse_reel'] or 0) - sum(
        m for _, _, m, i in notes if i == l['id_transaction'])) for l in du_compte])
    justes, justes_sans = ([mois for mois, somme in zip(['', *(m.mois for m in v.mois)], accumulate(
        [v.reste_ouverture, *(m.reste for m in v.mois)])) if somme == montant] for v in (avant, sans))
    if justes and max(justes_sans, default='') < min(mois for _, mois, _, _ in notes):
        return None
    liste = ', '.join(f"{_euros(m)} le {_date_fr(jour)} sur {libelle_mois(mois)}" for jour, mois, m, _ in sorted(notes))
    annees = ' et '.join(sorted({jour[:4] for jour, _, _, _ in notes} - {date_banque[:4]}))
    debut, meme, le, tous = (('Un paiement est déjà noté', 'ce virement', 'ce paiement', '') if len(notes) == 1 else
                             ('Des paiements sont déjà notés', "l'un d'eux", 'celui-là',
                              f" (s'il les paie tous, corrigez-les pour que leur total fasse {_euros(montant)})"))
    geste = f"mettez {le} à {_euros(montant)} au {_date_fr(date_banque)} dans « Détail paiements »{tous}, puis recommencez."
    if (loyer['id_societe'], loyer['id_locataire']) in _sommes_dues(conn):
        geste = "s'il paie aussi un frais ou un complément, notez d'abord cette somme sur sa page ; sinon, " + geste
    return (f"{debut} à la main, sans ligne de banque : {liste}. Si c'est {meme}, ne reliez pas cette ligne ici, il serait compté "
            f"deux fois{f'. {_cheque_garde_son_annee(annees)}Un virement' if annees else ''} : {geste} Si c'est un autre paiement, "
            "reliez-la.")

def _alerte_c_est_ce_paiement(deja, mois):
    """Documentation retirée de la version publique."""
    saisis, sur = deja['paiements_saisis'], ', '.join(libelle_mois(m) for m in sorted(set(mois)))
    if len(saisis) == 1:
        debut = f"Un paiement de {_euros(saisis[0]['montant'])} est déjà saisi le {_date_fr(saisis[0]['date'])} sur {sur}. "
    else:
        debut = f"Des paiements pour {_euros(sum(p['montant'] for p in saisis))} sont déjà saisis sur {sur}. "
    return debut + "Si c'est le même, choisissez « C'est ce paiement »."

def deja_saisi_avant_l_import(conn, id_transaction, montant, date_banque):
    """Documentation retirée de la version publique."""
    loyer = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    fiche, loyers = locataire_du_compte(conn, loyer['id_locataire']) if loyer else (None, [])
    if not fiche or not date_banque:
        return ''
    trouve = _saisis_ailleurs(conn, fiche, loyers, comptes_des_paiements(conn, loyer['id_locataire'])[0], montant, date_banque)
    if trouve is None:
        return ''
    saisis = trouve[1]
    mois = ', '.join(_mois_des(saisis))
    if len(saisis) == 1:
        return f"un paiement de ce montant est déjà saisi le {_date_fr(_jour(saisis[0][2]))} sur {mois}"
    return f"des paiements pour ce montant sont déjà saisis sur {mois}"

def _mois_a_nommer(du_compte, libres, id_choisi, excedent):
    """Documentation retirée de la version publique."""
    rang = next((i for i, l in enumerate(du_compte) if l['id_transaction'] == id_choisi), 0)
    nommes, couvert = set(), 0
    for loyer in du_compte[rang + 1:] + du_compte[:rang][::-1]:
        saisi = sum(max(0, int(d['montant_paye'] or 0)) for d in libres.get(loyer['id_transaction'], []))
        if saisi:
            nommes.add(loyer['mois_facturation'])
            couvert += saisi
        if couvert >= excedent:
            break
    return ', '.join(libelle_mois(m) for m in sorted(nommes))

def _refus_autres_mois(montant, fiche, mois, sinon=''):
    return (f"Ce virement de {_euros(montant)} dépasse ce que {fiche['identite_complete']} doit, et d'autres mois sont déjà "
            f"notés payés ({mois}). S'il paie aussi ces mois, supprimez leurs paiements dans « Détail paiements », puis "
            f"recommencez. {sinon}Rien n'a été modifié.")

def _proposition(mode, id_transaction, fiche, repartition, ventilation, alerte=None, details_vises=(), trop_percu=0):
    solde = ventilation.solde_net if ventilation is not None else 0
    return {'mode': mode, 'id_transaction': id_transaction, 'locataire': (fiche or {}).get('identite_complete') or '—',
            'repartition': repartition, 'reste_apres': max(0, solde), 'avance': max(0, -solde), 'alerte': alerte,
            'details_vises': list(details_vises), 'trop_percu': trop_percu}

def _paiement_montre(detail, libelle_marquer_paye):
    marque = detail.get('reference_paiement') == libelle_marquer_paye
    return {'montant': int(detail['montant_paye'] or 0), 'date': _jour(detail),
            'mode': libelle_marquer_paye if marque else (detail.get('mode_paiement') or '')}

def propositions_du_loyer(conn, id_ligne, id_transaction, part_hors_loyer=0):
    """Documentation retirée de la version publique."""
    from db import loyers as _loyers
    ligne = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()
    loyer = conn.execute("""SELECT f.*, b.id_societe
                            FROM flux_financiers f
                            LEFT JOIN locataires l ON l.id_locataire = f.id_locataire
                            LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte
                            WHERE f.id_transaction = ?""", (id_transaction,)).fetchone()
    if not ligne:
        return {'refus': REFUS_LIGNE_INTROUVABLE}
    if not loyer:
        return {'refus': REFUS_LOYER_INTROUVABLE}
    ligne, loyer = dict(ligne), dict(loyer)
    if int(loyer.get('archive') or 0) == 1:
        return {'refus': REFUS_ARCHIVE}
    if not (ligne.get('id_societe') or '').strip():
        return {'refus': REFUS_LIGNE_SANS_SOCIETE}
    if not (loyer.get('id_societe') or '').strip():
        return {'refus': REFUS_LOYER_SANS_SOCIETE}
    if ligne['id_societe'] != loyer['id_societe']:
        return {'refus': REFUS_SOCIETES}
    refus_reprise = refus_paiement_flux(id_transaction, conn)
    if refus_reprise:
        return {'refus': refus_reprise}
    if not loyer.get('mois_facturation'):
        return {'refus': REFUS_LOYER_SANS_MOIS}
    montant = int(ligne.get('montant') or 0) - part_hors_loyer
    if part_hors_loyer and (part_hors_loyer < 0 or montant <= 0):
        return {'refus': REFUS_PAS_UN_PAIEMENT}
    rapproche = int(loyer.get('rapproche') or 0) == 1
    if montant <= 0 and rapproche:
        return {'refus': REFUS_LOYER_RAPPROCHE}
    if (ligne.get('id_transaction') or '').strip():
        return {'refus': REFUS_LIGNE_LIEE}
    date_banque = _loyers._date_iso_ou_none(ligne.get('date_operation'))
    fiche, loyers = locataire_du_compte(conn, loyer['id_locataire'])
    if montant <= 0:
        if str(ligne.get('date_operation') or '')[:7] != (loyer.get('mois_facturation') or ''):
            return {'refus': REFUS_PAS_UN_PAIEMENT}
        return {'propositions': [_proposition('sans_paiement', id_transaction, fiche, [], ventiler(fiche, loyers))]}
    if date_banque is None:
        return {'refus': (f"Date d'opération de la ligne bancaire absente ou illisible "
                          f"(« {ligne.get('date_operation') or ''} ») : la ligne n'est pas rapprochée, car sans date "
                          "le paiement ne peut pas être daté. Réimportez le relevé avec des dates lisibles, ou "
                          "saisissez le paiement dans « Détail paiements » du loyer.")}
    if date_banque > date.today().isoformat():
        return {'refus': f"La date d'encaissement ({_date_fr(date_banque)}) ne peut pas être dans le futur."}
    if not part_hors_loyer:
        from db.deja_note_hors_loyer import phrase_du_loyer
        deja_note = phrase_du_loyer(conn, loyer, montant, date_banque, fiche, loyers)
        if deja_note:
            return {'refus': f"{deja_note} Rien n'a été modifié."}

    avant = ventiler(fiche, loyers)
    libres, pris = comptes_des_paiements(conn, loyer['id_locataire'])
    from db.paye_par_locataire import MODE
    libres = {i: [d for d in ds if d['mode_paiement'] != MODE] for i, ds in libres.items()}
    du_compte = [l for l in loyers if mois_dans_le_compte(l['mois_facturation'], fiche['mois_reprise'])]
    ailleurs = {l['id_transaction']: libres.get(l['id_transaction'], [])
                for l in du_compte if l['id_transaction'] != id_transaction}
    encaisse = int(loyer.get('total_encaisse_reel') or 0)
    marque_paye = None if rapproche else _loyers._detail_marquer_paye_seul(conn, id_transaction, loyer)[1]
    if marque_paye is not None and marque_paye['id'] in pris:
        marque_paye = None
    montant_marque = int(marque_paye['montant_paye'] or 0) if marque_paye is not None else None

    def apres_paiement(base):
        return ventiler(fiche, [dict(l, total_encaisse_reel=base + montant) if l['id_transaction'] == id_transaction else l
                                for l in loyers])

    retenus = autre_annee = None
    if marque_paye is None or montant_marque != montant:
        retenus, autre_annee = _rattachement(conn, loyer, loyers, libres, fiche['mois_reprise'], montant, date_banque)
    remplace = False
    if not retenus and marque_paye is not None:
        proximite = _proximite([marque_paye], date_banque)
        if proximite == 'ok':
            if montant < montant_marque:
                return {'refus': (
                    f"La banque montre {f'{montant / 100:.2f}'.replace('.', ',')} € alors que "
                    f"« Marquer payé » a enregistré {f'{montant_marque / 100:.2f}'.replace('.', ',')} €. "
                    "Si une partie a été payée autrement (espèces, chèque…), ouvrez « Détail paiements », "
                    "supprimez la ligne « Marquer payé », saisissez chaque paiement sur sa propre ligne, "
                    "puis rapprochez cette ligne bancaire. Rien n'a été enregistré.")}
            remplace = True
        elif proximite == 'annee' and montant >= montant_marque and not autre_annee:
            autre_annee = [(id_transaction, loyer['mois_facturation'], marque_paye)]
    deja, offerts = None, set()
    if retenus:
        par_mois = {}
        for _, mois, detail in retenus:
            par_mois[mois] = par_mois.get(mois, 0) + int(detail['montant_paye'] or 0)
        repartition = [{'mois': m, 'libelle': libelle_mois(m), 'montant': par_mois[m]} for m in sorted(par_mois)]
        offerts = {d['id'] for _, _, d in retenus}
        deja = _proposition('rattache', id_transaction, fiche, repartition, avant,
                            details_vises=[d['id'] for _, _, d in retenus])
        deja['paiements_saisis'] = [_paiement_montre(d, _loyers.LIBELLE_MARQUER_PAYE) for _, _, d in retenus]
    elif remplace:
        sans = ventiler(fiche, [dict(l, total_encaisse_reel=0) if l['id_transaction'] == id_transaction else l
                                for l in loyers])
        apres = apres_paiement(0)
        repartition = _difference_imputee(sans, apres)
        trop_percu = montant - sum(r['montant'] for r in repartition)
        if (montant > montant_marque and trop_percu > 0
                and any(0 < int(d['montant_paye'] or 0) <= trop_percu for ds in ailleurs.values() for d in ds)):
            sinon = ("Sinon, corrigez d'abord le montant du paiement "
                     f"{_de(libelle_mois(loyer['mois_facturation']))}. ")
            return {'refus': _refus_autres_mois(
                montant, fiche, _mois_a_nommer(du_compte, libres, id_transaction, trop_percu), sinon)}
        offerts = {marque_paye['id']}
        deja = _proposition('remplace', id_transaction, fiche, repartition, apres,
                            alerte=_alerte(conn, loyer['id_societe'], loyer['id_locataire'], montant, date_banque),
                            details_vises=[marque_paye['id']], trop_percu=trop_percu)
        deja['paiements_saisis'] = [_paiement_montre(marque_paye, _loyers.LIBELLE_MARQUER_PAYE)]

    if deja is not None:
        verses = [(p['montant'], p['date']) for p in deja['paiements_saisis']]
        mois_payes = [m for _, m, _ in retenus] if retenus else [loyer['mois_facturation']]
        deja['mois_attendu'] = loyer_attendu_au_mois_de_la_banque(
            conn, loyer['id_locataire'], max(mois_payes), verses, montant, date_banque)

        en_retard = any((jour or '')[:7] == date_banque[:7] for _, jour in verses)
        deja['note_avance'] = (bool(deja['mois_attendu']) and not en_retard) or note_bien_avant_la_banque(verses, montant, date_banque)

    autre, refus_autre = None, None
    avoirs_a_venir = sum(-appel_propre_flux(l) for l in du_compte
                         if appel_propre_flux(l) < 0 and (l['mois_facturation'] or '') > date_banque[:7])
    plafond = avant.solde_net + avoirs_a_venir

    avant_reprise = not mois_dans_le_compte(date_banque[:7], fiche['mois_reprise'])
    if avant_reprise:
        refus_autre = (f"Ce virement du {_date_fr(date_banque)} est antérieur au point de reprise de "
                       f"{fiche['identite_complete']} ({date_reprise_fr(fiche['mois_reprise'])}) : le solde du compte de sa "
                       "fiche le comprend déjà. S'il n'y est pas, corrigez ce solde. Rien n'a été modifié.")
    elif plafond <= 0:
        refus_autre = (f"{fiche['identite_complete']} ne doit plus rien sur les loyers enregistrés. Si ce virement "
                       "est déjà saisi, son montant ou sa date diffère de la banque : corrigez-le dans « Détail "
                       "paiements », puis recommencez. Rien n'a été modifié.")
    elif montant > plafond:
        depassement = montant - plafond
        if any(_jour(d) > date_banque and 0 < int(d['montant_paye'] or 0) <= depassement
               for ds in ailleurs.values() for d in ds):
            refus_autre = _refus_autres_mois(
                montant, fiche, _mois_a_nommer(du_compte, libres, id_transaction, depassement))
        else:
            refus_autre = (f"Ce virement de {_euros(montant)} dépasse ce que {fiche['identite_complete']} doit sur les "
                           f"loyers enregistrés ({_euros(plafond)}). Créez d'abord les loyers manquants, puis "
                           "recommencez. S'il a payé d'avance ou s'il part, tapez ce paiement dans « Détail paiements », "
                           "puis rapprochez. Rien n'a été modifié.")
    else:
        apres = apres_paiement(encaisse)
        repartition = _difference_imputee(avant, apres)
        if deja is not None and deja['note_avance']:
            alerte = _alerte_c_est_ce_paiement(deja, mois_payes)
        else:
            alerte = _alerte_deja_saisi(conn, fiche, loyers, libres, offerts, montant, date_banque)
            if not alerte:
                note = (_alerte_note_d_un_autre_montant(conn, loyer, fiche, du_compte, libres, avant, montant, date_banque)
                        if deja is None else None)
                autrui = _alerte(conn, loyer['id_societe'], loyer['id_locataire'], montant, date_banque)
                alerte = ' '.join(a for a in (note, autrui) if a) or None
        autre = _proposition('ajoute', id_transaction, fiche, repartition, apres, alerte=alerte,
                             trop_percu=montant - sum(r['montant'] for r in repartition))

    if deja is None and autre is None:
        if autre_annee and not avant_reprise:
            saisi = sum(int(d['montant_paye'] or 0) for _, _, d in autre_annee)
            jour, mois_paye = next((_jour(d), m) for _, m, d in autre_annee if _jour(d)[:4] != date_banque[:4])
            return {'refus': (
                f"Un paiement de {_euros(saisi)} est déjà saisi le {_date_fr(jour)} et la banque montre {_euros(montant)} "
                f"le {_date_fr(date_banque)}. Si c'est le même, deux cas. {_cheque_garde_son_annee(jour[:4])}"
                f"Un virement : mettez-le au {_date_fr(date_banque)} dans « Détail paiements » du loyer {_de(libelle_mois(mois_paye))} "
                f"(la recette passera de {jour[:4]} à {date_banque[:4]}), puis recommencez. Si c'est un autre paiement, créez "
                "d'abord le loyer qu'il paie, puis recommencez. Rien n'a été modifié.")}
        return {'refus': refus_autre}
    propositions = []
    if deja is not None:
        propositions.append(dict(deja, choix='deja_saisi'))
    if autre is not None:
        propositions.append(dict(autre, choix='autre'))
    if propositions[0].get('note_avance'):
        propositions.reverse()
    return {'propositions': propositions}

def preparer_rapprochement(conn, id_ligne, id_transaction, choix='', part_hors_loyer=0):
    """Documentation retirée de la version publique."""
    decision = propositions_du_loyer(conn, id_ligne, id_transaction, part_hors_loyer)
    if 'refus' in decision:
        return decision
    propositions = decision['propositions']
    if propositions[0]['mode'] == 'sans_paiement':
        return propositions[0]
    if not choix:
        return propositions[0] if len(propositions) == 1 else {'refus': REFUS_CHOIX_A_FAIRE}
    return next((p for p in propositions if p['choix'] == choix), {'refus': REFUS_CHOIX_PERIME})

def _ecart_en_mois(a, b):
    """Documentation retirée de la version publique."""
    try:
        return abs((int(a[:4]) - int(b[:4])) * 12 + int(a[5:7]) - int(b[5:7]))
    except (ValueError, TypeError):
        return None

def mots_du_nom(libelle, nom, normaliser):
    """Documentation retirée de la version publique."""
    mots = [m for m in normaliser(nom).split() if len(m) >= 3]
    if not mots or not libelle:
        return ''
    if all(m in libelle for m in mots):
        return 'exact'
    return 'partiel' if any(m in libelle for m in mots) else ''

def _noter(proposition, loyer, ligne, montant, cumuls, normaliser):
    """Documentation retirée de la version publique."""
    absolu = abs(montant)
    if proposition['mode'] in ('rattache', 'remplace') or not cumuls:
        attendu = absolu
    else:
        attendu = min(cumuls, key=lambda c: abs(c - absolu))
    ecart_euros = abs(absolu - attendu) / 100.0
    score_montant = max(0, int(50 - ecart_euros * 10))

    raisons, score_date = [], 0
    mois_banque = str(ligne.get('date_operation') or '')[:7]
    mois = [r['mois'] for r in proposition['repartition'] if r['mois']] or [loyer['mois_facturation'] or '']
    ecarts = [e for e in (_ecart_en_mois(mois_banque, m) for m in mois if mois_banque and m) if e is not None]
    if proposition.get('note_avance'):
        ecarts = []
    if ecarts and min(ecarts) == 0:
        score_date = 20
        raisons.append('même mois')
    elif ecarts and min(ecarts) == 1:
        score_date = 10
        raisons.append('mois adjacent')

    score_nom = 0
    nomme = mots_du_nom(normaliser(ligne.get('libelle')), proposition['locataire'], normaliser)
    if nomme:
        score_nom = 30 if nomme == 'exact' else 15
        raisons.append(f'nom {nomme} dans libellé')

    if ecart_euros < 0.01:
        raisons.insert(0, 'montant exact')
    elif ecart_euros <= 2.0:
        raisons.insert(0, f'montant proche (écart {ecart_euros:.2f}€)')
    elif ecart_euros <= 5.0:
        raisons.insert(0, f'montant approché (écart {ecart_euros:.2f}€)')

    return dict(proposition, mois=loyer['mois_facturation'] or '', montant_attendu=round(attendu / 100.0, 2),
                montant_attendu_cents=int(attendu), score=score_montant + score_date + score_nom,
                raison=' + '.join(raisons) if raisons else 'correspondance partielle')

def candidats_par_locataire(conn, ligne, normaliser):
    """Documentation retirée de la version publique."""
    id_societe = (ligne.get('id_societe') or '').strip()
    if not id_societe:
        return []
    montant = int(ligne.get('montant') or 0)
    groupes = []
    for fiche_id in [r['id_locataire'] for r in conn.execute(
            "SELECT l.id_locataire FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte "
            "WHERE b.id_societe = ? ORDER BY l.identite_complete, l.id_locataire", (id_societe,)).fetchall()]:
        fiche, loyers = locataire_du_compte(conn, fiche_id)
        ventilation = ventiler(fiche, loyers)
        restes = {m.id_transaction: m.reste for m in ventilation.mois}
        cumuls, total = [], ventilation.reste_ouverture
        for m in ventilation.mois:
            if m.reste > 0:
                total += m.reste
                cumuls.append(total)
        du_compte = [l for l in loyers if mois_dans_le_compte(l['mois_facturation'], fiche['mois_reprise'])]
        plus_ancien = next((l for l in du_compte if restes.get(l['id_transaction'], 0) > 0), None)
        libres = comptes_des_paiements(conn, fiche_id)[0]
        essais = [plus_ancien] if plus_ancien else []
        essais += [l for l in du_compte if l is not plus_ancien and libres.get(l['id_transaction'])]
        meilleures = {}
        for loyer in essais:
            decision = propositions_du_loyer(conn, ligne['id_ligne'], loyer['id_transaction'])
            for proposition in decision.get('propositions', []):
                sorte = proposition.get('choix', '')
                if sorte != 'deja_saisi' and loyer is not plus_ancien:
                    continue
                suggestion = _noter(proposition, loyer, ligne, montant, cumuls, normaliser)
                if suggestion['score'] >= 30 and (sorte not in meilleures
                                                  or suggestion['score'] > meilleures[sorte]['score']):
                    meilleures[sorte] = suggestion
        groupe = [meilleures[s] for s in ('deja_saisi', 'autre', '') if s in meilleures]
        if groupe and groupe[0].get('note_avance'):
            groupe.reverse()
        if len(groupe) == 2:
            groupe = [dict(s, les_deux=True) for s in groupe]
        if groupe:
            groupes.append(_sans_certitude(groupe, str(ligne.get('date_operation') or '')[:10]))
    return groupes

def _sans_certitude(groupe, date_banque):
    """Documentation retirée de la version publique."""
    note_avant = any(p['date'] < date_banque for s in groupe for p in s.get('paiements_saisis', []))
    if len(groupe) < 2 and not note_avant and not groupe[0].get('note_avance'):
        return groupe
    plafond, montres = _SCORE_D_UNE_QUESTION, []
    for suggestion in groupe:
        plafond = min(plafond, suggestion['score'])
        montres.append(dict(suggestion, score=plafond, question=True))
    return montres

def lignes_a_liberer(conn, id_transaction):
    """Documentation retirée de la version publique."""
    from db.operations import paiement_du_rapprochement, paiement_remplacant_marquer_paye
    lignes = []
    for r in conn.execute("SELECT id_ligne FROM releve_bancaire WHERE id_transaction = ? OR id_transaction_matched = ? "
                          "ORDER BY date_operation, id_ligne", (id_transaction, id_transaction)).fetchall():
        a_retirer = paiement_du_rapprochement(conn, r['id_ligne'], id_transaction)
        garde = None if a_retirer else paiement_remplacant_marquer_paye(conn, r['id_ligne'], id_transaction)
        lignes.append({'id_ligne': r['id_ligne'], 'a_retirer': a_retirer, 'garde': garde})
    return lignes

def liberer_les_lignes(conn, lignes, adresse_ip=''):
    """Documentation retirée de la version publique."""
    for ligne in lignes:
        conn.execute("""UPDATE releve_bancaire
                        SET statut='Non rapproché', id_transaction=NULL, id_transaction_matched=NULL, score_confiance=?
                        WHERE id_ligne=?""", (SCORE_LIEN_ANNULE, ligne['id_ligne']))
    return retirer_les_paiements_des_lignes(conn, [ligne['id_ligne'] for ligne in lignes], adresse_ip)
