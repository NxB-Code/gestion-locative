"""Documentation retirée de la version publique."""
import json

from db.core import get_db_context
from db.frais_avances import MOYEN_DEPOT
from db.rapprochement_loyers import _ecart_en_mois, _proximite
from db.ventilation_loyers import mois_dans_le_compte, sql_appel_propre
from services.refus_metier import RefusMetier

REFUS_PAS_PROPOSE = "Cette ligne de la banque ne peut pas payer ce frais. Rien n'a été modifié."

_SQL_FRAIS = (
    "SELECT f.id, f.id_depense, f.id_locataire, f.nature, f.date_paiement, f.moyen, d.montant, d.date_depense, "
    "d.id_societe, l.identite_complete AS nom, EXISTS (SELECT 1 FROM regularisations_charges g "
    "WHERE g.id_locataire = f.id_locataire AND g.statut = 'Régularisé' AND COALESCE(g.archive, 0) = 0 AND g.ecart > 0 "
    "AND NOT EXISTS (SELECT 1 FROM regularisation_paiements p WHERE p.id_reg = g.id_reg AND p.date_annulation = '')) "
    "AS regul FROM frais_avances f JOIN depenses d ON d.id_depense = f.id_depense "
    "JOIN locataires l ON l.id_locataire = f.id_locataire "
    "WHERE f.date_annulation = '' AND COALESCE(f.id_ligne_bancaire, '') = '' ORDER BY f.mois, f.id")
_SQL_LOYERS = (
    "SELECT f.id_locataire, f.id_transaction, f.mois_facturation AS mois, " + sql_appel_propre('f') + " AS centimes, "
    "l.mois_reprise, COALESCE(f.total_encaisse_reel, 0) AS encaisse "
    "FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
    "WHERE f.archive = 0 AND COALESCE(f.rapproche, 0) = 0 AND f.id_locataire IN (SELECT value FROM json_each(?)) "
    "ORDER BY f.id_locataire, f.mois_facturation, f.id_transaction")

def propositions_de_frais(conn, lignes, liens):
    """Documentation retirée de la version publique."""
    libres = [ligne for ligne in lignes
              if (ligne['montant'] or 0) > 0 and not str(ligne['statut'] or '').startswith('Rapproché')
              and not liens.get(ligne['id_ligne'])]
    if not libres:
        return {}
    dus, notes = {}, []
    for rang in conn.execute(_SQL_FRAIS).fetchall():
        frais = dict(rang)
        if not frais['date_paiement']:
            dus.setdefault((frais['id_societe'], frais['id_locataire']), []).append(frais)
        elif frais['moyen'] != MOYEN_DEPOT:
            notes.append(frais)
    loyers = {}
    if dus:
        for r in conn.execute(_SQL_LOYERS, (json.dumps(sorted({loc for _s, loc in dus})),)).fetchall():
            if mois_dans_le_compte(r['mois'], r['mois_reprise']):
                loyers.setdefault(r['id_locataire'], []).append(dict(r))
    trouves = {}
    for ligne in libres:
        montant, jour = ligne['montant'], str(ligne['date_operation'] or '')[:10]
        societe = str(ligne['id_societe'] or '').strip()

        lot = {'noter': [], 'partager': [], 'relier': [], 'trois': [], 'peut_etre': []}
        for (soc, id_locataire), liste in dus.items():
            if soc != societe:
                continue
            admis = [f for f in liste if str(f['date_depense'])[:10] <= jour]
            for groupe in [[f] for f in admis] + ([admis] if len(admis) > 1 else []):
                total = sum(f['montant'] for f in groupe)
                base = {'id_locataire': id_locataire, 'nom': groupe[0]['nom'], 'part': total,
                        'ids': ','.join(str(f['id']) for f in groupe),
                        'natures': ', '.join(f"« {f['nature']} »" for f in groupe)}
                if groupe[0]['regul'] and any(montant - total > loyer['centimes']
                                              and _ecart_en_mois(jour[:7], loyer['mois']) in (0, 1)
                                              for loyer in loyers.get(id_locataire, [])):
                    lot['trois'].append(base)
                if total == montant:
                    lot['noter'].append(base)
                elif montant > total:
                    if any(loyer['centimes'] < montant < loyer['centimes'] + total
                           and _ecart_en_mois(jour[:7], loyer['mois']) in (0, 1) for loyer in loyers.get(id_locataire, [])):
                        lot['peut_etre'].append(base)
                    lot['partager'] += [
                        dict(base, partage=loyer['id_transaction'], mois=loyer['mois'], autre=montant - total,
                             paye=loyer['encaisse'] >= loyer['centimes'])
                        for loyer in loyers.get(id_locataire, [])
                        if loyer['centimes'] == montant - total and _ecart_en_mois(jour[:7], loyer['mois']) in (0, 1)]
        for f in notes:
            if (f['id_societe'] == societe and f['montant'] == montant and str(f['date_depense'])[:10] <= jour
                    and _proximite([{'date_paiement': f['date_paiement']}], jour) == 'ok'):
                lot['relier'].append(dict(f, ids=str(f['id'])))
        if any(lot.values()):
            trouves[ligne['id_ligne']] = lot
    return trouves

def _ligne_et_candidats(conn, id_ligne):
    from db.pieces_operations import liens_ligne_releve
    rang = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne = ?", (id_ligne,)).fetchone()
    vide = {'noter': [], 'partager': [], 'relier': []}
    if rang is None:
        return None, vide
    ligne = dict(rang)
    return ligne, propositions_de_frais(conn, [ligne], {id_ligne: liens_ligne_releve(id_ligne, conn)}).get(id_ligne, vide)

def _rapprocher(conn, id_ligne):
    conn.execute("UPDATE releve_bancaire SET statut = 'Rapproché', score_confiance = NULL WHERE id_ligne = ?", (id_ligne,))

def _payer(conn, ligne, ids, adresse_ip):
    """Documentation retirée de la version publique."""
    jour = str(ligne['date_operation'] or '')[:10]
    for id_frais in ids.split(','):
        conn.execute("UPDATE frais_avances SET date_paiement = ?, moyen = 'Virement', id_ligne_bancaire = ? WHERE id = ?",
                     (jour, ligne['id_ligne'], int(id_frais)))
        _journal(conn, 'NOTER_PAIEMENT_FRAIS', id_frais, ligne['id_societe'], "Frais payé par un virement.",
                 '', f"id_ligne_bancaire={ligne['id_ligne']}", adresse_ip)

def _journal(conn, type_action, id_frais, id_societe, description, avant, apres, adresse_ip):
    from db.frais_avances import _journal as journal
    journal(conn, type_action, id_frais, id_societe, description, avant, apres, adresse_ip)

def noter_depuis_la_banque(id_ligne, ids, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        ligne, lot = _ligne_et_candidats(conn, id_ligne)
        if not any(c['ids'] == ids for c in lot['noter']):
            raise RefusMetier(REFUS_PAS_PROPOSE)
        _payer(conn, ligne, ids, adresse_ip)
        _rapprocher(conn, id_ligne)

def relier_a_la_banque(id_ligne, ids, adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        ligne, lot = _ligne_et_candidats(conn, id_ligne)
        if not any(c['ids'] == ids for c in lot['relier']):
            raise RefusMetier(REFUS_PAS_PROPOSE)
        conn.execute("UPDATE frais_avances SET id_ligne_bancaire = ? WHERE id = ?", (id_ligne, int(ids)))
        _journal(conn, 'RELIER_PAIEMENT_FRAIS', ids, ligne['id_societe'], "Paiement d'un frais relié à la banque.", '',
                 f"id_ligne_bancaire={id_ligne}", adresse_ip)
        _rapprocher(conn, id_ligne)

def partages_de_la_page(conn, id_ligne, candidats):
    """Documentation retirée de la version publique."""
    from db.regularisation_banque import partages_de_la_page as partages
    return partages(conn, id_ligne, [dict(c, id_reg=(c['id_locataire'], c['ids'])) for c in candidats])

def partager_depuis_la_banque(id_ligne, ids, id_transaction, choix='', adresse_ip=''):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        _ligne, lot = _ligne_et_candidats(conn, id_ligne)
    part = next((c['part'] for c in lot['partager'] if c['ids'] == ids and c['partage'] == id_transaction), 0)
    if not part:
        raise RefusMetier(REFUS_PAS_PROPOSE)

    def ecrire(conn):
        ligne, frais_lus = _ligne_et_candidats(conn, id_ligne)
        if not any(c['ids'] == ids and c['partage'] == id_transaction and c['part'] == part
                   for c in frais_lus['partager']):
            raise RefusMetier(REFUS_PAS_PROPOSE)
        _payer(conn, ligne, ids, adresse_ip)

    from db.loyers import rapprocher_ligne_bancaire_manuellement
    return rapprocher_ligne_bancaire_manuellement(id_ligne, id_transaction, choix, part, ecrire)
