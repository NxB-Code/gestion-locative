"""Documentation retirée de la version publique."""
import os
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from db.core import get_db_context, fetchall, fetchone, execute, _validate_identifier
from services.refus_metier import RefusMetier, message_pour_utilisateur
from db.ventilation_loyers import appel_propre_flux, remise_flux, sql_appel_propre, sql_flux_vivant

def _normaliser_texte(texte):
    """Documentation retirée de la version publique."""
    texte = unicodedata.normalize('NFD', str(texte or ''))
    texte = ''.join(c for c in texte if unicodedata.category(c) != 'Mn')
    texte = re.sub(r'[^a-zA-Z0-9\s]', ' ', texte)
    return ' '.join(texte.lower().split())

def _mots_dans_texte(mots_nom, texte_normalise):
    """Documentation retirée de la version publique."""
    mots_significatifs = [m for m in mots_nom if len(m) >= 3]
    if not mots_significatifs:
        return False
    return all(mot in texte_normalise for mot in mots_significatifs)

def get_stats(id_societe=None):
    """Documentation retirée de la version publique."""
    from db.choix_formulaire import STATUT_BIEN_FAMILLE
    with get_db_context() as conn:
        stats = {'nb_famille': conn.execute(
            "SELECT COUNT(*) FROM biens WHERE statut_bien = ? AND COALESCE(archive, 0) = 0 AND (? = '' OR id_societe = ?)",
            (STATUT_BIEN_FAMILLE, id_societe or '', id_societe)).fetchone()[0]}
        mois = date.today().strftime("%Y-%m")

        if id_societe:

            stats['nb_biens'] = conn.execute(
                "SELECT COUNT(*) FROM biens WHERE id_societe = ? AND (archive=0 OR archive IS NULL)",
                (id_societe,)
            ).fetchone()[0]
            stats['nb_loues'] = conn.execute(
                "SELECT COUNT(*) FROM biens WHERE statut_bien='Loué' AND id_societe = ? "
                "AND (archive=0 OR archive IS NULL)", (id_societe,)
            ).fetchone()[0]
            stats['nb_locataires'] = conn.execute(
                "SELECT COUNT(*) FROM locataires l JOIN biens b ON l.id_bien_affecte=b.id_bien "
                "WHERE l.statut_locataire='Actif' AND b.id_societe=? "
                "AND (l.archive=0 OR l.archive IS NULL)", (id_societe,)
            ).fetchone()[0]
            stats['nb_societes'] = conn.execute(
                "SELECT COUNT(*) FROM societes WHERE (archive=0 OR archive IS NULL)"
            ).fetchone()[0]

            r = conn.execute(
                "SELECT COALESCE(SUM(" + sql_appel_propre('f') + "),0), "
                "COALESCE(SUM(f.total_encaisse_reel),0) "
                "FROM flux_financiers f "
                "JOIN locataires l ON f.id_locataire=l.id_locataire "
                "JOIN biens b ON l.id_bien_affecte=b.id_bien "
                "WHERE f.mois_facturation LIKE ? AND b.id_societe=? "
                "AND (f.archive=0 OR f.archive IS NULL)",
                (mois + '%', id_societe)
            ).fetchone()
            stats['alertes_baux'] = conn.execute(
                "SELECT COUNT(*) FROM locataires l JOIN biens b ON l.id_bien_affecte=b.id_bien "
                "WHERE l.statut_locataire='Actif' AND l.date_expiration_bail != '' "
                "AND l.date_expiration_bail <= date('now','+90 days') AND b.id_societe=? "
                "AND (l.archive=0 OR l.archive IS NULL)",
                (id_societe,)
            ).fetchone()[0]
        else:

            stats['nb_biens'] = conn.execute(
                "SELECT COUNT(*) FROM biens WHERE (archive=0 OR archive IS NULL)"
            ).fetchone()[0]
            stats['nb_loues'] = conn.execute(
                "SELECT COUNT(*) FROM biens WHERE statut_bien='Loué' AND (archive=0 OR archive IS NULL)"
            ).fetchone()[0]
            stats['nb_locataires'] = conn.execute(
                "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Actif' "
                "AND (archive=0 OR archive IS NULL)"
            ).fetchone()[0]
            stats['nb_societes'] = conn.execute(
                "SELECT COUNT(*) FROM societes WHERE (archive=0 OR archive IS NULL)"
            ).fetchone()[0]

            r = conn.execute(
                "SELECT COALESCE(SUM(" + sql_appel_propre('f') + "),0), "
                "COALESCE(SUM(f.total_encaisse_reel),0) "
                "FROM flux_financiers f WHERE f.mois_facturation LIKE ? "
                "AND (f.archive=0 OR f.archive IS NULL)",
                (mois + '%',)
            ).fetchone()
            stats['alertes_baux'] = conn.execute(
                "SELECT COUNT(*) FROM locataires WHERE statut_locataire='Actif' "
                "AND date_expiration_bail != '' "
                "AND date_expiration_bail <= date('now','+90 days') "
                "AND (archive=0 OR archive IS NULL)"
            ).fetchone()[0]

        stats['appele_mois']   = r[0]
        stats['encaisse_mois'] = r[1]

        from db.loyers import get_impayes
        stats['impaye_mois'] = sum(
            int(i.get('montant_du') or 0) for i in get_impayes(id_societe=id_societe)
        )

        if id_societe:
            gd = conn.execute(
                "SELECT COALESCE(SUM(gestionnaire_loyer_garanti), 0) "
                "FROM biens WHERE gestion_deleguee = 1 AND id_societe = ? "
                "AND (archive = 0 OR archive IS NULL)",
                (id_societe,)
            ).fetchone()[0]
        else:
            gd = conn.execute(
                "SELECT COALESCE(SUM(gestionnaire_loyer_garanti), 0) "
                "FROM biens WHERE gestion_deleguee = 1 "
                "AND (archive = 0 OR archive IS NULL)"
            ).fetchone()[0]
        stats['loyers_garantis_total'] = gd
    return stats

def get_graphique_revenus(id_societe=None):
    """Documentation retirée de la version publique."""

    with get_db_context() as conn:
        if id_societe:
            rows = conn.execute(f"""
                SELECT f.mois_facturation,
                       COALESCE(SUM({sql_appel_propre('f')}),0) AS appele,
                       COALESCE(SUM(f.total_encaisse_reel),0) AS encaisse
                FROM flux_financiers f
                JOIN locataires l ON f.id_locataire = l.id_locataire
                JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE f.mois_facturation >= strftime('%Y-%m', date('now','-11 months'))
                  AND (f.archive = 0 OR f.archive IS NULL)
                  AND b.id_societe = ?
                GROUP BY f.mois_facturation
                ORDER BY f.mois_facturation
            """, (id_societe,)).fetchall()
        else:
            rows = conn.execute(f"""
                SELECT f.mois_facturation,
                       COALESCE(SUM({sql_appel_propre('f')}),0) AS appele,
                       COALESCE(SUM(f.total_encaisse_reel),0) AS encaisse
                FROM flux_financiers f
                WHERE f.mois_facturation >= strftime('%Y-%m', date('now','-11 months'))
                  AND (f.archive = 0 OR f.archive IS NULL)
                GROUP BY f.mois_facturation
                ORDER BY f.mois_facturation
            """).fetchall()
    return rows

def get_travaux(id_bien=None):
    q = """
        SELECT t.*, b.adresse_complete
        FROM travaux t
        LEFT JOIN biens b ON t.id_bien = b.id_bien
    """
    if id_bien:
        return fetchall(q + " WHERE t.id_bien=? AND t.archive=0 ORDER BY t.date_debut DESC", (id_bien,))
    return fetchall(q + " WHERE t.archive=0 ORDER BY t.date_debut DESC, t.statut")

def get_travail(id_travaux):
    return fetchone("""
        SELECT t.*, b.adresse_complete, b.id_societe
        FROM travaux t LEFT JOIN biens b ON t.id_bien=b.id_bien
        WHERE t.id_travaux=?""", (id_travaux,))

def get_travaux_stats():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        total = conn.execute("SELECT COALESCE(SUM(montant_ttc),0) FROM travaux WHERE statut='Terminé'").fetchone()[0]
        deductible = conn.execute(
            "SELECT COALESCE(SUM(montant_ttc),0) FROM travaux WHERE statut='Terminé' AND deductible=1").fetchone()[0]
        en_cours = conn.execute("SELECT COUNT(*) FROM travaux WHERE statut='En cours'").fetchone()[0]
    return {'total_termine': total, 'total_deductible': deductible, 'en_cours': en_cours}

def get_parametre(cle, defaut='', id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        row = fetchone(
            "SELECT valeur FROM parametres WHERE cle=? AND id_societe=?",
            (cle, id_societe)
        )
        if row:
            return row['valeur']

    row = fetchone(
        "SELECT valeur FROM parametres WHERE cle=? AND (id_societe IS NULL OR id_societe='')",
        (cle,)
    )
    return row['valeur'] if row else defaut

def set_parametre(cle, valeur, id_societe=None):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context

    id_societe_norm = id_societe or ''
    with get_db_context(commit=True) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?,?,?)",
            (cle, valeur, id_societe_norm)
        )

PARAM_NATURE_BASE = 'nature_base'
NATURE_BASE_PREUVE_2025 = 'preuve_2025'
MOTIF_ENVOI_DESACTIVE_PREUVE = 'Envoi désactivé : base de preuve'

def base_de_preuve_courante():
    """Documentation retirée de la version publique."""
    return (get_parametre(PARAM_NATURE_BASE, '') or '').strip() == NATURE_BASE_PREUVE_2025

PARAM_ENVOI_COURRIELS = 'envoi_courriels_actif'
MOTIF_ENVOI_DESACTIVE = (
    "L'envoi par courriel est désactivé. Téléchargez le document et envoyez-le vous-même.")

def envoi_courriels_actif():
    """Documentation retirée de la version publique."""
    return get_parametre(PARAM_ENVOI_COURRIELS, '') == '1'

def get_parametres_smtp():
    if base_de_preuve_courante():
        return {
            'smtp_host': '', 'smtp_port': '587', 'smtp_user': '', 'smtp_mdp': '',
            'smtp_password': '', 'smtp_from': '',
            'auto_quittance_email': '0', 'alertes_bail_actif': '0', 'alertes_bail_dest': '',
            'alertes_bail_jours': get_parametre('alertes_bail_jours', '90'),
            'envoi_desactive_motif': MOTIF_ENVOI_DESACTIVE_PREUVE,
        }
    if not envoi_courriels_actif():
        return {
            'smtp_host': '', 'smtp_port': '587', 'smtp_user': '', 'smtp_mdp': '',
            'smtp_password': '', 'smtp_from': '',
            'auto_quittance_email': '0', 'alertes_bail_actif': '0', 'alertes_bail_dest': '',
            'alertes_bail_jours': get_parametre('alertes_bail_jours', '90'),
            'envoi_desactive_motif': MOTIF_ENVOI_DESACTIVE,
        }
    return get_parametres_smtp_bruts()

def get_parametres_smtp_bruts():
    """Documentation retirée de la version publique."""
    smtp_mdp = get_parametre('smtp_mdp',  '')
    smtp_password = get_parametre('smtp_password', '')
    mot_de_passe = smtp_mdp or smtp_password
    return {
        'smtp_host':  get_parametre('smtp_host', ''),
        'smtp_port':  get_parametre('smtp_port', '587'),
        'smtp_user':  get_parametre('smtp_user', ''),
        'smtp_mdp':   mot_de_passe,
        'smtp_password': mot_de_passe,
        'smtp_from':  get_parametre('smtp_from', ''),
        'auto_quittance_email': get_parametre('auto_quittance_email', '0'),
        'alertes_bail_actif':   get_parametre('alertes_bail_actif',   '0'),
        'alertes_bail_dest':    get_parametre('alertes_bail_dest',    ''),
        'alertes_bail_jours':   get_parametre('alertes_bail_jours',   '90'),
        'envoi_desactive_motif': '',
    }

def get_qif_mapping_comptes():
    """Documentation retirée de la version publique."""
    return fetchall(
        """
        SELECT m.compte_qif, m.id_societe, s.nom_societe
        FROM qif_mapping_comptes m
        LEFT JOIN societes s ON s.id_societe = m.id_societe
        ORDER BY m.compte_qif
        """
    )

def set_qif_mapping_compte(compte_qif, id_societe):
    """Documentation retirée de la version publique."""
    compte_qif = (compte_qif or '').strip()
    id_societe = (id_societe or '').strip()
    with get_db_context(commit=True) as conn:
        conn.execute(
            """
            INSERT INTO qif_mapping_comptes (compte_qif, id_societe, date_maj)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(compte_qif) DO UPDATE SET
                id_societe = excluded.id_societe,
                date_maj   = excluded.date_maj
            """,
            (compte_qif, id_societe),
        )

def delete_qif_mapping_compte(compte_qif):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute(
            "DELETE FROM qif_mapping_comptes WHERE compte_qif = ?",
            ((compte_qif or '').strip(),),
        )

def get_historique_bien(id_bien):

    return fetchall(f"""
        SELECT l.*,
               COALESCE(SUM(f.total_encaisse_reel), 0)  AS total_encaisse,
               COALESCE(SUM({sql_appel_propre('f')}), 0) AS total_appele,
               COUNT(f.id_transaction)                   AS nb_flux
        FROM locataires l
        LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
             AND (f.archive = 0 OR f.archive IS NULL)
        WHERE l.id_bien_affecte = ?
        GROUP BY l.id_locataire
        ORDER BY l.date_entree_bail DESC
    """, (id_bien,))

def get_restitutions_dg():
    return fetchall("""
        SELECT r.*, l.identite_complete, l.depot_garantie, l.email_contact,
               b.adresse_complete, s.nom_societe, s.adresse_siege, s.representant_legal
        FROM restitutions_dg r
        JOIN locataires l ON r.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        ORDER BY r.date_restitution DESC
    """)

def get_restitution_dg(id_locataire):
    return fetchone("""
        SELECT r.*, l.identite_complete, l.depot_garantie, l.email_contact,
               l.date_entree_bail, l.date_expiration_bail,
               b.adresse_complete, b.type_lot,
               s.nom_societe, s.adresse_siege, s.representant_legal, s.siret
        FROM restitutions_dg r
        JOIN locataires l ON r.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE r.id_locataire = ?
    """, (id_locataire,))

def get_historique_revisions(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchall(
        "SELECT h.*, p.contenu AS preuve_irl FROM historique_revisions h "
        "LEFT JOIN preuves_revision_irl p ON p.id_revision=h.id_revision "
        "WHERE h.id_locataire=? ORDER BY h.date_revision DESC, h.id_revision DESC",
        (id_locataire,)
    )

def get_locataires_dg():
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT l.id_locataire, l.identite_complete, l.statut_locataire,
               l.depot_garantie, l.date_entree_bail, l.date_expiration_bail,
               b.adresse_complete,
               r.id_restitution, r.montant_restitue, r.statut AS statut_dg
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN restitutions_dg r ON r.id_locataire = l.id_locataire
        WHERE l.depot_garantie > 0
        ORDER BY l.statut_locataire DESC, l.identite_complete
    """)

def get_releve_bancaire(statut=None, id_societe=None):
    """Documentation retirée de la version publique."""
    conditions = []
    params     = []
    if statut:
        conditions.append("rb.statut = ?")
        params.append(statut)
    if id_societe:
        conditions.append("rb.id_societe = ?")
        params.append(id_societe)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    q = f"""
        SELECT rb.*,
               dep.categorie       AS dep_categorie,
               dep.fournisseur     AS dep_fournisseur,
               dep.libelle         AS dep_libelle,
               dep.montant         AS dep_montant,
               dep.date_depense    AS dep_date,
               dep.id_societe      AS dep_id_societe,
               dep.id_bien         AS dep_id_bien,
               dep.recuperable     AS dep_recuperable,
               fl.mois_facturation AS flux_mois,
               fl.id_locataire     AS flux_id_locataire,
               fl.archive          AS flux_archive,
               {sql_appel_propre('fl')} AS flux_montant,
               fl.statut_paiement  AS flux_statut,
               fl.total_encaisse_reel AS flux_encaisse,
               loc.id_bien_affecte AS flux_bien,
               loc.identite_complete AS flux_locataire
        FROM releve_bancaire rb
        LEFT JOIN depenses dep
               ON dep.id_depense = rb.id_transaction
              AND rb.id_transaction LIKE 'DEP-%'
        LEFT JOIN flux_financiers fl
               ON fl.id_transaction = rb.id_transaction
              AND rb.id_transaction NOT LIKE 'DEP-%'
        LEFT JOIN locataires loc
               ON loc.id_locataire = fl.id_locataire
        {where}
        ORDER BY rb.date_operation DESC
    """
    return fetchall(q, params) if params else fetchall(q)

from db.pieces_operations import (
    liens_ligne_releve, points_a_verifier_banque, paiement_du_rapprochement, paiement_remplacant_marquer_paye)

def tenter_rapprochement_auto(conn, id_societe=None, lignes_exclues=None):
    """Documentation retirée de la version publique."""
    from datetime import datetime as _dt
    from db.fiscal.encaissements import date_iso_canonique
    from db.deja_note_hors_loyer import refus_de_relier_seul
    from db.rapprochement_loyers import (SCORE_LIEN_ANNULE, detail_ligne_rapprochee, doute_sur_le_mois_d_avant, geste_a_la_main,
                                         note_bien_avant_la_banque, remarque_mois_d_avant_solde, texte_de_l_ecart)

    details = []

    remarques_par_ligne = {}

    notes_non_reprises = {}

    notes_paiement_echoue = {}

    propositions = {}

    lignes_refusees_sans_date = []

    def _mois_adjacents(date_str):
        """Documentation retirée de la version publique."""
        if not date_str:
            return []
        try:
            d = _dt.fromisoformat(date_str[:10])
            m, a = d.month, d.year
            prev_m = 12 if m == 1 else m - 1
            prev_a = a - 1 if m == 1 else a
            next_m = 1 if m == 12 else m + 1
            next_a = a + 1 if m == 12 else a
            return [
                f"{prev_a:04d}-{prev_m:02d}",
                f"{a:04d}-{m:02d}",
                f"{next_a:04d}-{next_m:02d}",
            ]
        except (ValueError, TypeError):
            return []

    _MOTS_GENERIQUES = {'mme', 'mlle', 'monsieur', 'madame', 'sarl', 'sas', 'sasu', 'eurl', 'sci', 'snc', 'ste',
                        'societe', 'des', 'les', 'vir', 'virement', 'loyer'}

    def _locataires_nommes(libelle):
        """Documentation retirée de la version publique."""
        jetons = set(_normaliser_texte(libelle).split())
        complets, mots_des_complets, partiels = set(), set(), {}
        for loc in locataires_norm:
            mots = [m for m in loc['mots_nom'] if len(m) >= 3 and m not in _MOTS_GENERIQUES]
            if not mots:
                continue
            if all(m in jetons for m in mots):
                complets.add(loc['id_locataire'])
                mots_des_complets.update(mots)
            elif any(m in jetons for m in mots):
                partiels[loc['id_locataire']] = {m for m in mots if m in jetons}
        nommes = complets | {i for i, m in partiels.items() if m - mots_des_complets}
        return nommes, len(nommes) == 1 and bool(complets)

    def _loyers_voisins(date_operation, societe, montant):
        """Documentation retirée de la version publique."""
        from db.loyers import base_fraiche_flux
        from db.paye_par_locataire import MODE
        from db.ventilation_loyers import appel_propre_flux
        mois = _mois_adjacents(date_operation)
        if not mois:
            return []
        requete = ("SELECT f.*, l.identite_complete AS nom_locataire FROM flux_financiers f "
                   "JOIN locataires l ON l.id_locataire = f.id_locataire "
                   "JOIN biens b ON b.id_bien = l.id_bien_affecte "
                   "WHERE f.rapproche = 0 AND f.archive = 0 AND f.mois_facturation IN (?, ?, ?)")
        params = list(mois)
        if societe:
            requete += " AND b.id_societe = ?"
            params.append(societe)
        loyers = []
        for f in conn.execute(requete + " ORDER BY f.mois_facturation, f.id_transaction", params).fetchall():
            encaisse = f['total_encaisse_reel'] or 0
            appele = max(0, base_fraiche_flux(conn, f))
            details = conn.execute("SELECT montant_paye, date_paiement, mode_paiement FROM flux_paiements_details WHERE id_transaction = ?",
                                   (f['id_transaction'],)).fetchall()
            verses = ([(p['montant_paye'], str(p['date_paiement'] or '')) for p in details]
                      or [(encaisse, str(f['date_encaissement'] or ''))])

            egaux = [p['mode_paiement'] for p in details if p['montant_paye'] == montant]
            moyens = set(egaux or [p['mode_paiement'] for p in details]) if montant > appele - encaisse else set()
            if egaux and moyens - {'Espèces', MODE}:
                moyens = set()
            saisis = {m for m, _ in verses}
            loyers.append({
                'id_transaction': f['id_transaction'], 'id_locataire': f['id_locataire'],
                'nom': f['nom_locataire'], 'mois': f['mois_facturation'], 'encaisse': encaisse, 'appele': appele,
                'paye': encaisse > 0 and (montant == encaisse or montant in saisis), 'verses': verses,
                'hors_banque': next((m for m in (('Espèces', MODE) if egaux else (MODE, 'Espèces')) if m in moyens), ''),
                'ancien': note_bien_avant_la_banque(verses, montant, date_operation),

                'suivant': f['mois_facturation'] > date_operation[:7],
                'd_avance': (montant, date_operation[:7]) in [(m, j[:7]) for m, j in verses],
                'impaye': encaisse == 0 and montant > 0 and appele == montant,

                'attend': montant > 0 and montant in (appele - encaisse, appel_propre_flux(f) - encaisse),
            })
        return loyers

    def _proposition(ligne, montant, texte, loyers=()):
        from db.loyers import _date_fr as _df, _eur_fr as _ef
        propositions[ligne['id_ligne']] = (
            f"Ligne bancaire du {_df(date_iso_canonique(ligne['date_operation']))} ({_ef(montant)}) "
            f"NON rapprochée : {texte} {geste_a_la_main(ligne, loyers and all(x['suivant'] for x in loyers))}")

    def _proposer_hors_banque(ligne, montant, loyer):
        suite = (("en espèces. Si vous avez déposé ces espèces à la banque, choisissez « C'est ce paiement » : rien ne sera ajouté. "
                  "Sinon, choisissez « C'est un autre paiement », ou créez d'abord le loyer qu'il paie.") if loyer['hors_banque'] == 'Espèces' else
                 "mais par une dépense du locataire : ce virement est sans doute un autre paiement.")
        _proposition(ligne, montant, f"le loyer de {loyer['nom']} ({loyer['mois'][5:7]}/{loyer['mois'][:4]}) est déjà noté payé de ce "
                                     f"montant, {suite}", [loyer])

    def _proposer_mois_suivant(ligne, montant, loyer):
        etat = 'attend ce montant' if loyer['impaye'] else 'est déjà noté payé de ce montant, à une date d\'un autre mois'
        _proposition(ligne, montant, f"le loyer de {loyer['nom']} ({loyer['mois'][5:7]}/{loyer['mois'][:4]}) {etat}, "
                                     "mais il est du mois suivant.", [loyer])

    def _proposer_ecart(ligne, montant, loyer):
        texte = texte_de_l_ecart(loyer, montant)
        if texte:
            _proposition(ligne, montant, texte, [loyer])

    def _conteste(loyer, montant, ligne):

        from db.loyers import candidat_conteste_par_autre_mois
        note = candidat_conteste_par_autre_mois(conn, loyer['id_transaction'], montant, ligne['date_operation'])
        if note:
            notes_non_reprises[ligne['id_ligne']] = note
        return bool(note)

    def _choisir_loyer(ligne, montant, mois_op):
        """Documentation retirée de la version publique."""
        nommes, nom_sur = _locataires_nommes(ligne['libelle'])
        loyers = _loyers_voisins(ligne['date_operation'], ligne['id_societe'] or id_societe, montant)
        siens = [x for x in loyers if not nommes or x['id_locataire'] in nommes]
        if len(nommes) >= 2:
            _proposition(ligne, montant, "le libellé nomme plusieurs locataires.", siens)
            return None
        payes = [x for x in siens if x['paye'] and not x['ancien']]
        impayes = [x for x in siens if x['impaye']]
        if not nom_sur:
            pretendants = [x for x in loyers if x['paye'] or x['attend']]
            concurrents = {x['id_locataire']: x['nom'] for x in pretendants}
            if len(concurrents) >= 2:
                _proposition(ligne, montant, "plusieurs locataires attendent ou ont réglé ce montant "
                                             f"({', '.join(sorted(concurrents.values()))}).", pretendants)
                return None

        meme = [x for x in payes if x['mois'] == mois_op]
        if len(meme) == 1:
            if meme[0]['hors_banque']:
                _proposer_hors_banque(ligne, montant, meme[0])
                return None
            return meme[0], 'exact', 'Rapproché', 100

        meme = [x for x in impayes if x['mois'] == mois_op]
        if nom_sur and len(meme) == 1:
            return meme[0], 'par_nom', 'Rapproché (nom)', 95

        voisins = [x for x in payes if x['mois'] != mois_op and not _conteste(x, montant, ligne)]
        if len(voisins) == 1:
            if voisins[0]['suivant'] and not voisins[0]['d_avance']:
                _proposer_mois_suivant(ligne, montant, voisins[0])
                return None
            doute = doute_sur_le_mois_d_avant(conn, voisins[0], montant, ligne['date_operation'])
            if doute:
                _proposition(ligne, montant, doute, voisins)
                return None
            if voisins[0]['hors_banque']:
                _proposer_hors_banque(ligne, montant, voisins[0])
                return None
            return voisins[0], 'tolerant_date', 'Rapproché', 85

        if not payes and len(impayes) == 1:
            if impayes[0]['suivant']:
                _proposer_mois_suivant(ligne, montant, impayes[0])
                return None
            if nom_sur:
                if impayes[0]['mois'] < mois_op:
                    remarques_par_ligne[ligne['id_ligne']] = remarque_mois_d_avant_solde(
                        conn, impayes[0], montant, ligne['date_operation'])
                return impayes[0], 'tolerant_date', 'Rapproché', 85
            _proposition(ligne, montant, f"le loyer de {impayes[0]['nom']} ({impayes[0]['mois'][5:7]}/{impayes[0]['mois'][:4]}) "
                                         "attend ce montant, mais le libellé "
                                         + ("ne porte qu'une partie de son nom." if nommes else "ne nomme personne."))
            return None
        anciens = [x for x in siens if x['paye'] and x['ancien']]
        if any(_conteste(x, montant, ligne) for x in anciens):
            return None
        if anciens:
            note = min(anciens, key=lambda x: x['mois'] != mois_op)
            _proposition(ligne, montant, f"le loyer de {note['nom']} ({note['mois'][5:7]}/{note['mois'][:4]}) est déjà noté "
                                         "payé de ce montant, plus de 10 jours avant ce virement : il règle sans doute un "
                                         "autre mois, à créer s'il manque.")
            return None

        if siens:
            if nommes:
                proche = min(siens, key=lambda x: (x['mois'] != mois_op, abs((x['encaisse'] or x['appele']) - montant)))
                _proposer_ecart(ligne, montant, proche)
            else:
                proches = [x for x in siens if x['encaisse'] > 0 and 0 < abs(x['encaisse'] - montant) <= 200]
                if proches:
                    _proposer_ecart(ligne, montant, min(proches, key=lambda x: abs(x['encaisse'] - montant)))
        return None

    def _marquer_rapproche_flux(id_ligne, id_trans, statut, score=None,
                               montant_ligne_centimes=0, date_operation=''):
        """Documentation retirée de la version publique."""

        def _poser_rapprochement():
            conn.execute("""
                UPDATE releve_bancaire
                SET statut=?, id_transaction=?, id_transaction_matched=?, score_confiance=?
                WHERE id_ligne=?
            """, (statut, id_trans, id_trans, score, id_ligne))
            conn.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction=?",
                         (id_trans,))

        if montant_ligne_centimes and montant_ligne_centimes > 0:
            from db.point_de_reprise import refus_paiement_flux as _refus_reprise
            refus_reprise = _refus_reprise(id_trans, conn)
            if refus_reprise:
                from db.loyers import _date_fr as _dfr, _eur_fr as _efr
                notes_paiement_echoue[id_ligne] = (
                    f"Ligne bancaire du {_dfr(date_operation)} ({_efr(montant_ligne_centimes)}) NON rapprochée "
                    f"(mois antérieur à la reprise) : {refus_reprise}")
                return None

            from db.rapprochement_loyers import paiement_pris_par_une_autre_ligne
            if paiement_pris_par_une_autre_ligne(conn, id_trans):
                from db.fiscal._commun import euros_fr as _euros
                from db.loyers import _date_fr as _dfr
                notes_paiement_echoue[id_ligne] = (
                    f"Ligne bancaire du {_dfr(date_operation)} ({_euros(montant_ligne_centimes)}) NON rapprochée : un "
                    "paiement de ce loyer est déjà confirmé par une autre ligne de banque. Rapprochez-la à la main.")
                return None

        detail_pris_a_la_banque = False
        if montant_ligne_centimes and montant_ligne_centimes > 0:
            from db.loyers import remplacer_marquer_paye_par_banque_auto
            resultat_remplacement = remplacer_marquer_paye_par_banque_auto(
                conn, id_trans, id_ligne, montant_ligne_centimes, date_operation)
            detail_pris_a_la_banque = bool(resultat_remplacement)
            if resultat_remplacement.note:
                remarques_par_ligne[id_ligne] = resultat_remplacement.note
        if detail_pris_a_la_banque:
            _poser_rapprochement()
            return True

        if montant_ligne_centimes and montant_ligne_centimes > 0:

            flux_row = conn.execute(
                "SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_trans,)
            ).fetchone()
            if flux_row:

                from db.loyers import base_fraiche_flux
                _appele = max(0, base_fraiche_flux(conn, flux_row))
                _encaisse = flux_row['total_encaisse_reel'] or 0
                if _appele > 0 and _encaisse >= _appele:
                    _poser_rapprochement()
                    return True
                if (_appele > 0 and _encaisse > 0
                        and montant_ligne_centimes > (_appele - _encaisse)):
                    _poser_rapprochement()
                    return True

            from db.loyers import ajouter_paiement_detail

            date_banque = date_iso_canonique(date_operation)

            from db.rapprochement_loyers import deja_saisi_avant_l_import
            deja_saisi = deja_saisi_avant_l_import(conn, id_trans, montant_ligne_centimes, date_banque)
            if deja_saisi:
                from db.fiscal._commun import euros_fr as _euros
                from db.loyers import _date_fr as _dfr
                notes_paiement_echoue[id_ligne] = (
                    f"Ligne bancaire du {_dfr(date_banque)} ({_euros(montant_ligne_centimes)}) NON rapprochée : {deja_saisi}. "
                    "Rapprochez-la à la main.")
                return None

            if not conn.in_transaction:
                conn.execute("BEGIN")
            conn.execute("SAVEPOINT k1_paiement_auto")
            try:
                from db.loyers import recaler_chaine_locataire
                ajouter_paiement_detail(
                    id_trans,
                    date_banque,
                    montant_ligne_centimes,
                    mode='Virement bancaire',
                    reference=f'Rapprochement auto #{id_ligne}',
                    _connexion=conn
                )
                _loc = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?",
                                    (id_trans,)).fetchone()
                if _loc and _loc['id_locataire']:
                    recaler_chaine_locataire(
                        _loc['id_locataire'], conn,
                        cause=f"rapprochement automatique de la ligne {id_ligne} au flux {id_trans}")
                conn.execute("RELEASE SAVEPOINT k1_paiement_auto")
            except Exception as _e:
                conn.execute("ROLLBACK TO SAVEPOINT k1_paiement_auto")
                conn.execute("RELEASE SAVEPOINT k1_paiement_auto")

                import logging as _log
                _log.warning(
                    "Paiement auto rapprochement %s → %s : %s",
                    id_ligne, id_trans, _e
                )
                from db.loyers import _date_fr as _df, _eur_fr as _ef
                notes_paiement_echoue[id_ligne] = (
                    f"Ligne bancaire du {_df(date_banque)} ({_ef(montant_ligne_centimes)}) "
                    f"NON rapprochée : le paiement n'a pas pu être enregistré sur le loyer ({_e}). "
                    "Rapprochez à la main via « Détail paiements » du loyer.")
                return None
        _poser_rapprochement()
        return True

    conditions = ["statut='Non rapproché'", "COALESCE(score_confiance, -1) != ?"]
    params = [SCORE_LIEN_ANNULE]
    if id_societe:
        conditions.append("id_societe = ?")
        params.append(id_societe)
    where = " AND ".join(conditions)
    lignes = conn.execute(
        "SELECT * FROM releve_bancaire WHERE " + where + " ORDER BY date_operation, rowid", params
    ).fetchall()

    if lignes_exclues:
        exclues = {str(x) for x in lignes_exclues}
        lignes = [l for l in lignes if l['id_ligne'] not in exclues]

    if id_societe:
        locataires_connus = conn.execute("""
            SELECT l.id_locataire, l.identite_complete,
                   l.loyer_hc_indexe, l.charges_actuelles
            FROM locataires l
            JOIN biens b ON b.id_bien = l.id_bien_affecte
            WHERE b.id_societe = ?
              AND l.statut_locataire IN ('Actif', 'Sorti')
              AND l.archive = 0
        """, (id_societe,)).fetchall()
    else:
        locataires_connus = conn.execute("""
            SELECT id_locataire, identite_complete,
                   loyer_hc_indexe, charges_actuelles
            FROM locataires
            WHERE statut_locataire IN ('Actif', 'Sorti')
              AND archive = 0
        """).fetchall()

    locataires_norm = []
    for loc in locataires_connus:
        nom_norm = _normaliser_texte(loc['identite_complete'])
        mots_nom = nom_norm.split()
        if mots_nom:
            locataires_norm.append({
                'id_locataire': loc['id_locataire'],
                'nom_norm': nom_norm,
                'mots_nom': mots_nom,
            })

    nb_exact = nb_par_nom = nb_tolerant_date = nb_tolerant_montant = nb_depenses = 0

    for ligne in lignes:
        id_ligne = ligne['id_ligne']
        montant_ligne = int(round(float(ligne['montant'] or 0)))
        montant = abs(montant_ligne)
        mois_op  = ligne['date_operation'][:7] if ligne['date_operation'] else ''

        if montant_ligne >= 0:

            if montant > 0 and date_iso_canonique(ligne['date_operation']) is None:
                lignes_refusees_sans_date.append({
                    'id_ligne': id_ligne,
                    'date_operation': ligne['date_operation'] or '',
                    'libelle': ligne['libelle'] or '',
                    'montant_centimes': montant,
                    'motif': ("Date d'opération absente ou illisible : la ligne n'est pas rapprochée "
                              "(sans date de paiement, la recette ne peut pas être datée). Réimportez le "
                              "relevé avec des dates lisibles, ou saisissez le paiement dans « Détail "
                              "paiements » du loyer."),
                })
                continue

            choix = _choisir_loyer(ligne, montant, mois_op) if montant > 0 and mois_op else None
            refus_seul = refus_de_relier_seul(conn, choix[0], montant, ligne['date_operation']) if choix else ''
            if refus_seul:
                notes_non_reprises[id_ligne] = refus_seul
            elif choix:
                loyer, passe, statut, score = choix
                paiement_auto_ok = _marquer_rapproche_flux(
                    id_ligne, loyer['id_transaction'], statut, score=score,
                    montant_ligne_centimes=montant,
                    date_operation=ligne['date_operation'] or '')
                if paiement_auto_ok is None:
                    continue
                if passe == 'exact':
                    nb_exact += 1
                elif passe == 'par_nom':
                    nb_par_nom += 1
                else:
                    nb_tolerant_date += 1
                details.append(detail_ligne_rapprochee(
                    conn, ligne, loyer['id_transaction'], passe, statut, score,
                    montant, mois_op, paiement_auto_ok=paiement_auto_ok))

        else:
            if not mois_op:
                continue

            societe = ligne['id_societe']
            deps = conn.execute("""
                SELECT id_depense FROM depenses
                WHERE montant = ? AND strftime('%Y-%m', date_depense) = ?
                  AND rapproche = 0 AND archive = 0 AND paye_par IS NULL AND id_societe = ?
                  AND COALESCE(id_facture_repartie, '') = ''
                UNION ALL SELECT NULL FROM factures_reparties
                WHERE montant_total = ? AND strftime('%Y-%m', date_paiement) = ? AND id_societe_payeuse = ? AND archive = 0
            """, (montant, mois_op, societe) * 2).fetchall()
            nb_lignes = conn.execute("""
                SELECT COUNT(*) AS n FROM releve_bancaire
                WHERE montant = ? AND substr(date_operation, 1, 7) = ?
                  AND statut = 'Non rapproché' AND id_societe = ?
            """, (ligne['montant'], mois_op, societe)).fetchone()['n']
            if len(deps) == 1 and deps[0]['id_depense'] and nb_lignes == 1:
                dep = deps[0]
                conn.execute("""
                    UPDATE releve_bancaire SET statut='Rapproché',
                           id_transaction=?, id_transaction_matched=?, score_confiance=60
                    WHERE id_ligne=?
                """, (dep['id_depense'], dep['id_depense'], id_ligne))
                conn.execute("""
                    UPDATE depenses SET rapproche=1, id_ligne_bancaire=?
                    WHERE id_depense=?
                """, (id_ligne, dep['id_depense']))
                nb_depenses += 1
                details.append(detail_ligne_rapprochee(
                    conn, ligne, dep['id_depense'], 'depenses', 'Rapproché', 60,
                    montant, mois_op))

    for _d in details:
        if _d['id_ligne'] in remarques_par_ligne:
            _d['remarque'] = remarques_par_ligne[_d['id_ligne']]

    _rapprochees = {_d['id_ligne'] for _d in details}
    lignes_date_non_reprise = [
        {'id_ligne': _id, 'remarque': _note}
        for _id, _note in notes_non_reprises.items() if _id not in _rapprochees]

    from db.loyers import loyers_non_payes_reclamant_le_montant, _date_fr as _df2, _eur_fr as _ef2
    _deja = _rapprochees | set(notes_non_reprises) | set(notes_paiement_echoue)
    for _l in lignes:
        _m = abs(int(round(float(_l['montant'] or 0))))
        if (int(round(float(_l['montant'] or 0))) <= 0 or _l['id_ligne'] in _deja

                or (_l['id_ligne'] in propositions and _locataires_nommes(_l['libelle'])[0])
                or date_iso_canonique(_l['date_operation']) is None):
            continue
        _mois = loyers_non_payes_reclamant_le_montant(conn, _l['id_societe'], _l['date_operation'], _m)
        if len(_mois) >= 2:
            lignes_date_non_reprise.append({
                'id_ligne': _l['id_ligne'],
                'remarque': (f"Ligne bancaire du {_df2(date_iso_canonique(_l['date_operation']))} ({_ef2(_m)}) "
                             f"NON rapprochée : plusieurs loyers non payés attendent ce montant "
                             f"({', '.join(_mois)}). {geste_a_la_main(_l, min(_mois) > _l['date_operation'][:7])}")})
    lignes_paiement_echoue = [
        {'id_ligne': _id, 'remarque': _note}
        for _id, _note in notes_paiement_echoue.items() if _id not in _rapprochees]

    nb_paiements_auto_echecs = (
        sum(1 for d in details if not d.get('paiement_auto_ok', True)) + len(lignes_paiement_echoue)
    )

    return {
        'exact':             nb_exact,
        'par_nom':           nb_par_nom,
        'tolerant_date':     nb_tolerant_date,
        'tolerant_montant':  nb_tolerant_montant,
        'depenses':          nb_depenses,
        'total':             nb_exact + nb_par_nom + nb_tolerant_date + nb_tolerant_montant + nb_depenses,
        'details':           details,
        'paiements_auto_echecs': nb_paiements_auto_echecs,

        'lignes_refusees_sans_date': lignes_refusees_sans_date,
        'refus_sans_date': len(lignes_refusees_sans_date),

        'lignes_date_non_reprise': lignes_date_non_reprise,

        'lignes_paiement_echoue': lignes_paiement_echoue,

        'lignes_propositions': [
            {'id_ligne': _id, 'remarque': _note} for _id, _note in propositions.items()
            if _id not in _rapprochees and _id not in notes_paiement_echoue and _id not in notes_non_reprises
            and _id not in {x['id_ligne'] for x in lignes_date_non_reprise}],
    }

def phrases_rapprochement_a_verifier(resultat):
    """Documentation retirée de la version publique."""
    r = resultat or {}
    phrases = [d['remarque'] for d in (r.get('details') or []) if d.get('remarque')]
    for cle in ('lignes_date_non_reprise', 'lignes_paiement_echoue', 'lignes_propositions'):
        phrases += [x['remarque'] for x in (r.get(cle) or []) if x.get('remarque')]
    return phrases

class AnnulationEchouee(Exception):
    """Documentation retirée de la version publique."""

@contextmanager
def _tout_ou_rien(conn):
    from db.garde_gestes import QuestionExerciceDeclare
    try:
        yield
    except QuestionExerciceDeclare:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise AnnulationEchouee() from exc

def annuler_rapprochement_approx(id_ligne, reponses=None):
    """Documentation retirée de la version publique."""
    from db.loyers import recaler_chaine_locataire
    from db.garde_gestes import garde_du_loyer

    with get_db_context(commit=True) as conn, _tout_ou_rien(conn):
        conn.execute('BEGIN IMMEDIATE')
        ligne = conn.execute(
            "SELECT id_ligne, statut, id_transaction FROM releve_bancaire WHERE id_ligne = ?",
            (id_ligne,)
        ).fetchone()
        if not ligne:
            return {'ok': False, 'message': "Ligne bancaire introuvable."}
        if (ligne['statut'] or '') != 'Rapproché (approx)':
            return {
                'ok': False,
                'message': "Seuls les rapprochements « montant approché (± 2 €) » "
                           "peuvent être annulés depuis ce bouton.",
            }
        id_transaction = ligne['id_transaction']
        if not id_transaction:
            return {'ok': False, 'message': "Aucune transaction liée à annuler."}

        from db.point_de_reprise import refus_paiement_flux
        refus_reprise = refus_paiement_flux(id_transaction, conn)
        if refus_reprise:
            return {'ok': False, 'message': refus_reprise}

        with garde_du_loyer(conn, id_transaction, reponses) as garde:
            flux = conn.execute(
                "SELECT id_transaction, id_locataire, total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?",
                (id_transaction,)
            ).fetchone()

            paiement = conn.execute(
                """
                SELECT id, montant_paye FROM flux_paiements_details
                WHERE id_transaction = ? AND reference_paiement = ?
                """,
                (id_transaction, f'Rapprochement auto #{id_ligne}'),
            ).fetchone()
            if paiement:
                conn.execute("DELETE FROM flux_paiements_details WHERE id = ?", (paiement['id'],))

            encaisse_avant = encaisse_apres = int((flux['total_encaisse_reel'] if flux else 0) or 0)
            if flux:
                if paiement:
                    encaisse_apres = max(0, encaisse_avant - int(paiement['montant_paye'] or 0))

                autre_ligne = conn.execute(
                    "SELECT 1 FROM releve_bancaire WHERE id_ligne != ? AND (id_transaction = ? OR id_transaction_matched = ?) "
                    "LIMIT 1", (id_ligne, id_transaction, id_transaction)).fetchone()
                conn.execute("""
                    UPDATE flux_financiers
                    SET rapproche = ?, total_encaisse_reel = ?
                    WHERE id_transaction = ?
                """, (1 if autre_ligne else 0, encaisse_apres, id_transaction))
                recaler_chaine_locataire(
                    flux['id_locataire'], conn,
                    cause=f"rapprochement approché annulé sur le flux {id_transaction} (ligne {id_ligne})")

            from db.rapprochement_loyers import SCORE_LIEN_ANNULE
            conn.execute("""
                UPDATE releve_bancaire
                SET statut = 'Non rapproché', id_transaction = NULL,
                    id_transaction_matched = NULL, score_confiance = ?
                WHERE id_ligne = ?
            """, (SCORE_LIEN_ANNULE, id_ligne))

            conn.execute(
                "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, detail_apres, "
                "ip_source, est_automatique, id_societe) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
                ('derapprochement', 'releve_bancaire', str(id_ligne),
                 f"Rapprochement automatique (±2€) annulé — ligne {id_ligne} → {id_transaction}",
                 f"statut=Rapproché (approx), id_transaction={id_transaction}, encaisse={encaisse_avant}",
                 f"statut=Non rapproché, encaisse={encaisse_apres}", '', None))
    return {'ok': True, 'message': "Rapprochement annulé. La ligne est de nouveau à traiter.",
            'textes_declarations': garde.textes}

def enregistrer_rapport_import(id_societe, nb_importees, nb_doublons, rejets,
                               erreurs, resultat_rapprochement, id_import=None):
    """Documentation retirée de la version publique."""
    import json
    import uuid

    if not id_import:
        id_import = f"IMP-{uuid.uuid4().hex[:10].upper()}"
    resume = {
        'rejets':          list(rejets or []),
        'erreurs':         list(erreurs or []),
        'rapprochement':   resultat_rapprochement or {},
    }
    with get_db_context(commit=True) as conn:
        conn.execute("""
            INSERT INTO import_rapports
                (id_import, id_societe, nb_importees, nb_doublons, nb_rejets,
                 nb_erreurs, resume_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (id_import, id_societe or '', nb_importees, nb_doublons or 0,
              len(rejets or []), len(erreurs or []), json.dumps(resume, ensure_ascii=False)))
    return id_import

def get_rapport_import(id_import):
    """Documentation retirée de la version publique."""
    import json

    row = fetchone("SELECT * FROM import_rapports WHERE id_import = ?", (id_import,))
    if not row:
        return None
    rapport = dict(row)
    try:
        resume = json.loads(rapport.get('resume_json') or '{}')
    except (ValueError, TypeError):
        resume = {}
    rapport['rejets']        = resume.get('rejets', [])
    rapport['erreurs']       = resume.get('erreurs', [])
    rapport['rapprochement'] = resume.get('rapprochement', {})
    return rapport

def get_stats_rapprochement(id_societe=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        soc_cond_releve = "AND id_societe = ?" if id_societe else ""
        soc_filter_flux = ""
        if id_societe:
            soc_filter_flux = """
                AND id_locataire IN (
                    SELECT l.id_locataire FROM locataires l
                    JOIN biens b ON b.id_bien = l.id_bien_affecte
                    WHERE b.id_societe = ?
                )
            """
        params_r = (id_societe,) if id_societe else ()

        _orphelin_exclu = "AND statut != 'Rapproché (flux archivé)'"
        _orphelin_inclu = "OR statut = 'Rapproché (flux archivé)'"

        total      = conn.execute("SELECT COUNT(*) FROM releve_bancaire WHERE 1=1 " + soc_cond_releve, params_r).fetchone()[0]
        rappr      = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE statut LIKE 'Rapproché%' " +
            _orphelin_exclu + " " + soc_cond_releve, params_r
        ).fetchone()[0]

        exact      = conn.execute("SELECT COUNT(*) FROM releve_bancaire WHERE statut='Rapproché' " + soc_cond_releve, params_r).fetchone()[0]
        par_nom    = conn.execute("SELECT COUNT(*) FROM releve_bancaire WHERE statut='Rapproché (nom)' " + soc_cond_releve, params_r).fetchone()[0]
        approx     = conn.execute("SELECT COUNT(*) FROM releve_bancaire WHERE statut='Rapproché (approx)' " + soc_cond_releve, params_r).fetchone()[0]

        nr_credits = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE (statut NOT LIKE 'Rapproché%' " +
            _orphelin_inclu + ") AND montant >= 0 " + soc_cond_releve, params_r
        ).fetchone()[0]
        nr_debits  = conn.execute(
            "SELECT COUNT(*) FROM releve_bancaire WHERE (statut NOT LIKE 'Rapproché%' " +
            _orphelin_inclu + ") AND montant < 0 " + soc_cond_releve, params_r
        ).fetchone()[0]
        montant_nr = conn.execute(
            "SELECT COALESCE(SUM(ABS(montant)),0) FROM releve_bancaire "
            "WHERE (statut NOT LIKE 'Rapproché%' " + _orphelin_inclu + ") " + soc_cond_releve, params_r
        ).fetchone()[0]

        flux_r     = conn.execute("SELECT COUNT(*) FROM flux_financiers WHERE rapproche=1 " + soc_filter_flux, params_r).fetchone()[0]
        flux_nr    = conn.execute("SELECT COUNT(*) FROM flux_financiers WHERE rapproche=0 AND statut_paiement IN ('Soldé','Partiel') " + soc_filter_flux, params_r).fetchone()[0]

    taux = round(rappr / total * 100) if total > 0 else 0

    return {
        'total':                 total,
        'rapproches':            rappr,
        'non_rapproches':        total - rappr,
        'taux_rapprochement':    taux,
        'exact':                 exact,
        'par_nom':               par_nom,
        'approx':                approx,
        'nr_credits':            nr_credits,
        'nr_debits':             nr_debits,
        'montant_non_rapproche': int(round(montant_nr)),
        'flux_rapproches':       flux_r,
        'flux_non_rapproches':   flux_nr,
    }

from db.rapports_gestion import (
    CATEGORIES_DEPENSES, FILTRE_SANS_CATEGORIE, get_depenses, get_depense, get_stats_depenses, get_annees_depenses,
    _MOIS_FR, get_donnees_rapport_mensuel, get_tresorerie_previsionnelle)

def enregistrer_action(type_action, entite_type, entite_id='', description='',
                       detail_avant='', detail_apres='', ip_source='',
                       est_automatique=0, id_societe=None):
    """Documentation retirée de la version publique."""
    try:
        with get_db_context(commit=True) as conn:
            cur = conn.execute("""
                INSERT INTO journal_audit
                    (type_action, entite_type, entite_id, description,
                     detail_avant, detail_apres, ip_source,
                     est_automatique, id_societe)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (type_action, entite_type, str(entite_id), description,
                  str(detail_avant)[:5000] if detail_avant else '',
                  str(detail_apres)[:5000] if detail_apres else '',
                  ip_source, 1 if est_automatique else 0, id_societe))
            return cur.lastrowid
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (db/operations.py:enregistrer_action) — dette 12d", exc_info=True)
        return None

def journaliser_action_auto(type_action, entite_type, entite_id='',
                             description='', id_societe=None,
                             resultat='', lien_url='', detail=''):
    """Documentation retirée de la version publique."""
    import json as _json_r05
    detail_apres = _json_r05.dumps(
        {'resultat': resultat or '', 'lien_url': lien_url or '', 'detail': detail or ''},
        ensure_ascii=False,
    )
    return enregistrer_action(
        type_action, entite_type, entite_id=entite_id, description=description,
        detail_apres=detail_apres, est_automatique=1, id_societe=id_societe,
    )

def _journal_audit_filtres(entite_type=None, entite_id=None, type_action=None,
                           date_debut=None, date_fin=None, recherche=None,
                           est_automatique=None, id_societe=None):
    """Documentation retirée de la version publique."""
    conditions = []
    params = []

    if entite_type:
        conditions.append("entite_type = ?")
        params.append(entite_type)
    if entite_id:
        conditions.append("entite_id = ?")
        params.append(str(entite_id))
    if type_action:
        conditions.append("type_action = ?")
        params.append(type_action)
    if date_debut:
        conditions.append("date_action >= ?")
        params.append(date_debut)
    if date_fin:
        conditions.append("date_action <= ?")
        params.append(date_fin)
    if recherche:
        motif = f"%{recherche}%"
        conditions.append(
            "(description LIKE ? OR entite_type LIKE ? OR entite_id LIKE ?)")
        params.extend([motif, motif, motif])
    if est_automatique is not None:
        conditions.append("est_automatique = ?")
        params.append(1 if est_automatique else 0)
    if id_societe:
        conditions.append("id_societe = ?")
        params.append(id_societe)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    return where, params

def get_journal_audit(limite=100, entite_type=None, entite_id=None,
                      type_action=None, date_debut=None, date_fin=None,
                      offset=0, recherche=None, est_automatique=None,
                      id_societe=None):
    """Documentation retirée de la version publique."""
    where, params = _journal_audit_filtres(entite_type, entite_id, type_action,
                                           date_debut, date_fin, recherche,
                                           est_automatique, id_societe)
    params = params + [limite, int(offset)]
    with get_db_context() as conn:
        rows = conn.execute(
            f"SELECT * FROM journal_audit{where} "
            "ORDER BY date_action DESC, id_action DESC LIMIT ? OFFSET ?",
            params
        ).fetchall()
    return [dict(r) for r in rows]

def compter_journal_audit(entite_type=None, entite_id=None, type_action=None,
                          date_debut=None, date_fin=None, recherche=None,
                          est_automatique=None, id_societe=None):
    """Documentation retirée de la version publique."""
    where, params = _journal_audit_filtres(entite_type, entite_id, type_action,
                                           date_debut, date_fin, recherche,
                                           est_automatique, id_societe)
    with get_db_context() as conn:
        row = conn.execute(
            f"SELECT COUNT(*) FROM journal_audit{where}", params
        ).fetchone()
    return row[0] if row else 0

def get_stats_journal():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        stats = {}
        stats['actions_aujourdhui'] = conn.execute(
            "SELECT COUNT(*) FROM journal_audit WHERE date_action >= date('now', 'localtime')"
        ).fetchone()[0]
        stats['actions_mois'] = conn.execute(
            "SELECT COUNT(*) FROM journal_audit WHERE date_action >= date('now', 'start of month', 'localtime')"
        ).fetchone()[0]
        row = conn.execute(
            "SELECT date_action, description FROM journal_audit ORDER BY date_action DESC LIMIT 1"
        ).fetchone()
        stats['derniere_action'] = dict(row) if row else None
        stats['par_type'] = [dict(r) for r in conn.execute("""
            SELECT type_action, COUNT(*) as nb
            FROM journal_audit
            WHERE date_action >= date('now', '-30 days', 'localtime')
            GROUP BY type_action ORDER BY nb DESC
        """).fetchall()]
    return stats

def compter_journal_audit_a_purger(nb_jours=365):
    """Documentation retirée de la version publique."""
    nb_jours = max(1, int(nb_jours))
    with get_db_context() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM journal_audit WHERE date_action < date('now', ? || ' days', 'localtime')",
            (f'-{nb_jours}',)
        ).fetchone()
        return row['n'] if row else 0

def purger_journal_audit(nb_jours=365):
    """Documentation retirée de la version publique."""
    nb_jours = max(1, int(nb_jours))
    with get_db_context(commit=True) as conn:
        try:
            cursor = conn.execute(
                "DELETE FROM journal_audit WHERE date_action < date('now', ? || ' days', 'localtime')",
                (f'-{nb_jours}',)
            )
            nb = cursor.rowcount
        finally:
            pass
        return nb

def verifier_dependances_societe(id_societe):
    """Documentation retirée de la version publique."""
    deps = {}
    with get_db_context() as conn:
        nb_biens = conn.execute(
            "SELECT COUNT(*) FROM biens WHERE id_societe=? AND archive=0",
            (id_societe,)
        ).fetchone()[0]
        if nb_biens:
            deps['biens'] = nb_biens

        nb_depenses = conn.execute(
            "SELECT COUNT(*) FROM depenses WHERE id_societe=? AND archive=0",
            (id_societe,)
        ).fetchone()[0]
        if nb_depenses:
            deps['depenses'] = nb_depenses

        nb_associes = conn.execute(
            "SELECT COUNT(*) FROM associes WHERE id_societe=? AND statut='Actif'",
            (id_societe,)
        ).fetchone()[0]
        if nb_associes:
            deps['associes'] = nb_associes

        try:
            nb_baux = conn.execute(
                """SELECT COUNT(*) FROM baux b
                   JOIN locataires l ON b.id_locataire = l.id_locataire
                   JOIN biens bi ON l.id_bien_affecte = bi.id_bien
                   WHERE bi.id_societe = ? AND bi.archive = 0
                     AND b.statut IN ('Signé', 'Actif', 'En cours')""",
                (id_societe,)
            ).fetchone()[0]
            if nb_baux:
                deps['baux'] = nb_baux
        except Exception:
            pass

        nb_documents = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE type_entite='societe' AND id_entite=?",
            (id_societe,)
        ).fetchone()[0]
        if nb_documents:
            deps['documents'] = nb_documents

        try:
            nb_mappings_qif = conn.execute(
                "SELECT COUNT(*) FROM qif_mapping_comptes WHERE id_societe=?",
                (id_societe,)
            ).fetchone()[0]
            if nb_mappings_qif:
                deps['correspondances_qif'] = nb_mappings_qif
        except Exception:
            pass
    return deps

def verifier_dependances_bien(id_bien):
    """Documentation retirée de la version publique."""
    deps = {}
    with get_db_context() as conn:
        nb_locataires = conn.execute(
            "SELECT COUNT(*) FROM locataires WHERE id_bien_affecte=? AND archive=0 AND statut_locataire='Actif'",
            (id_bien,)
        ).fetchone()[0]
        if nb_locataires:
            deps['locataires_actifs'] = nb_locataires

        nb_travaux = conn.execute(
            "SELECT COUNT(*) FROM travaux WHERE id_bien=? AND archive=0 AND statut IN ('Planifié', 'En cours')",
            (id_bien,)
        ).fetchone()[0]
        if nb_travaux:
            deps['travaux_en_cours'] = nb_travaux

        nb_sinistres = conn.execute(
            "SELECT COUNT(*) FROM sinistres WHERE id_bien=? AND archive=0 AND statut NOT IN ('Clos', 'Classé')",
            (id_bien,)
        ).fetchone()[0]
        if nb_sinistres:
            deps['sinistres_ouverts'] = nb_sinistres

        nb_amort = conn.execute(
            "SELECT COUNT(*) FROM amortissements WHERE id_bien=? AND statut='En cours'",
            (id_bien,)
        ).fetchone()[0]
        if nb_amort:
            deps['amortissements_en_cours'] = nb_amort

        try:
            nb_baux_actifs = conn.execute(
                """SELECT COUNT(*) FROM baux b
                   JOIN locataires l ON b.id_locataire = l.id_locataire
                   WHERE l.id_bien_affecte=? AND b.statut IN ('Signé', 'Actif', 'En cours')""",
                (id_bien,)
            ).fetchone()[0]
            if nb_baux_actifs:
                deps['baux_actifs'] = nb_baux_actifs
        except Exception:
            pass
    return deps

def _dependances_locataire_depuis_conn(conn, id_locataire):
    """Documentation retirée de la version publique."""
    deps = {}

    from db.ventilation_loyers import ventiler_chaine_locataire
    ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)
    if ventilation is not None and max(0, ventilation.solde_net) > 0:
        deps['flux_non_soldes'] = max(1, ventilation.nb_mois_a_reste)

    nb_restitutions = conn.execute(
        "SELECT COUNT(*) FROM restitutions_dg WHERE id_locataire=? AND statut='En attente'",
        (id_locataire,)
    ).fetchone()[0]
    if nb_restitutions:
        deps['restitutions_dg_en_attente'] = nb_restitutions

    nb_baux_actifs = conn.execute(
        "SELECT COUNT(*) FROM baux WHERE id_locataire=? AND statut='Signé'",
        (id_locataire,)
    ).fetchone()[0]
    if nb_baux_actifs:
        deps['baux_signes'] = nb_baux_actifs

    nb_reg = conn.execute(
        "SELECT COUNT(*) FROM regularisations_charges WHERE id_locataire=? "
        "AND archive=0 AND statut='A régulariser'",
        (id_locataire,)
    ).fetchone()[0]
    if nb_reg:
        deps['regularisations_en_attente'] = nb_reg

    return deps

def verifier_dependances_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return _dependances_locataire_depuis_conn(conn, id_locataire)

def archiver_entite(table, colonne_pk, id_entite):
    """Documentation retirée de la version publique."""
    _validate_identifier(table)
    _validate_identifier(colonne_pk)
    with get_db_context(commit=True) as conn:
        _cols = {
            row[1] for row in conn.execute(
                f"PRAGMA table_info({table})"
            ).fetchall()
        }
        if 'archive' not in _cols:
            raise ValueError(
                f"Table {table!r} sans colonne 'archive' — soft delete impossible"
            )
        if 'date_archive' in _cols:
            conn.execute(
                f"UPDATE {table} SET archive=1, date_archive=? WHERE {colonne_pk}=?",
                (datetime.now().isoformat(), id_entite)
            )
        else:
            conn.execute(
                f"UPDATE {table} SET archive=1 WHERE {colonne_pk}=?",
                (id_entite,)
            )

def archiver_societe(id_societe, forcer=False):
    """Documentation retirée de la version publique."""
    if not forcer:
        deps = verifier_dependances_societe(id_societe)
        if deps:
            details = ', '.join(f"{v} {k}" for k, v in deps.items())
            return False, f"Impossible d'archiver : dépendances actives ({details})"
    archiver_entite('societes', 'id_societe', id_societe)
    enregistrer_action('ARCHIVER', 'societe', id_societe, "Société archivée")
    return True, "Société archivée avec succès"

def archiver_bien(id_bien, forcer=False):
    """Documentation retirée de la version publique."""
    if not forcer:
        deps = verifier_dependances_bien(id_bien)
        if deps:
            details = ', '.join(f"{v} {k}" for k, v in deps.items())
            return False, f"Impossible d'archiver : dépendances actives ({details})"
    archiver_entite('biens', 'id_bien', id_bien)
    enregistrer_action('ARCHIVER', 'bien', id_bien, "Bien archivé")
    return True, "Bien archivé avec succès"

MESSAGE_ARCHIVAGE_ECHEC = ("Le locataire n'a pas pu être archivé : réessayez ; si l'erreur revient, le détail est dans "
                           "le journal.")

MESSAGE_ARCHIVAGE_ACTIF = ("Ce locataire est encore « Actif » : enregistrez d'abord sa sortie, puis archivez-le.")

def archiver_locataire(id_locataire, forcer=False):
    """Documentation retirée de la version publique."""
    try:
        with get_db_context(commit=True) as conn:
            if not forcer:

                if conn.execute(
                        "SELECT 1 FROM locataires l JOIN flux_financiers f ON f.id_locataire = l.id_locataire "
                        "WHERE l.id_locataire = ? AND l.statut_locataire IN ('Actif', 'actif') "
                        "AND COALESCE(f.archive, 0) = 0 LIMIT 1", (id_locataire,)).fetchone():
                    return False, MESSAGE_ARCHIVAGE_ACTIF
                deps = _dependances_locataire_depuis_conn(conn, id_locataire)
                if deps:
                    details = ', '.join(f"{v} {k}" for k, v in deps.items())
                    return False, (
                        f"Impossible d'archiver : dépendances actives ({details})"
                    )

            _locataires_cols = {
                row[1] for row in conn.execute(
                    "PRAGMA table_info(locataires)"
                ).fetchall()
            }
            if 'date_archive' in _locataires_cols:
                conn.execute(
                    "UPDATE locataires SET archive=1, date_archive=? "
                    "WHERE id_locataire=?",
                    (datetime.now().isoformat(), id_locataire)
                )
            else:
                conn.execute(
                    "UPDATE locataires SET archive=1 WHERE id_locataire=?",
                    (id_locataire,)
                )

            try:
                conn.execute(
                    "INSERT INTO journal_audit "
                    "(type_action, entite_type, entite_id, description, "
                    " detail_avant, detail_apres, ip_source) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ('ARCHIVER', 'locataire', str(id_locataire),
                     "Locataire archivé", '', '', '')
                )
            except Exception:
                import logging as _log_12d  # noqa: PLC0415
                _log_12d.error("Exception avalee silencieusement (db/operations.py:archiver_locataire) — dette 12d", exc_info=True)
                pass
        return True, "Locataire archivé avec succès"
    except sqlite3.OperationalError as exc:
        if 'locked' in str(exc).lower():
            return False, (
                "Impossible d'archiver ce locataire pour l'instant : la base "
                "est momentanement verrouillee par une autre operation. "
                "Reessayez dans quelques secondes."
            )

        import logging as _log_7f5  # noqa: PLC0415
        _log_7f5.error("Erreur de base lors de l'archivage du locataire %s : %s", id_locataire, exc, exc_info=True)
        return False, MESSAGE_ARCHIVAGE_ECHEC
    except Exception as exc:  # pragma: no cover - defensif
        import logging as _log_7f5  # noqa: PLC0415
        _log_7f5.error("Erreur inattendue lors de l'archivage du locataire %s : %s", id_locataire, exc, exc_info=True)
        return False, MESSAGE_ARCHIVAGE_ECHEC

_REQUETES_RESTAURATION = {
    ('societes', 'id_societe'): "UPDATE societes SET archive=0, date_archive='' WHERE id_societe=?",
    ('biens', 'id_bien'): "UPDATE biens SET archive=0, date_archive='' WHERE id_bien=?",
    ('locataires', 'id_locataire'): "UPDATE locataires SET archive=0, date_archive='' WHERE id_locataire=?",
    ('travaux', 'id_travaux'): "UPDATE travaux SET archive=0, date_archive='' WHERE id_travaux=?",
    ('sinistres', 'id_sinistre'): "UPDATE sinistres SET archive=0, date_archive='' WHERE id_sinistre=?",
    ('depenses', 'id_depense'): "UPDATE depenses SET archive=0, date_archive='' WHERE id_depense=?",
    ('artisans', 'id_artisan'): "UPDATE artisans SET archive=0, date_archive='' WHERE id_artisan=?",
    ('documents', 'id_document'): "UPDATE documents SET archive=0, date_archive='' WHERE id_document=?",
}

def restaurer_entite(table, colonne_pk, id_entite, conn=None):
    """Documentation retirée de la version publique."""
    _validate_identifier(table)
    _validate_identifier(colonne_pk)
    requete = _REQUETES_RESTAURATION.get((table, colonne_pk))
    if requete is None:
        raise ValueError("Table non restaurable")
    if conn is not None:
        conn.execute(requete, (id_entite,))
        return
    with get_db_context(commit=True) as conn_propre:
        conn_propre.execute(requete, (id_entite,))

def get_archives(table, colonne_pk):
    """Documentation retirée de la version publique."""
    _validate_identifier(table)
    _validate_identifier(colonne_pk)

    cols_info = fetchall(f"PRAGMA table_info({table})")
    col_names = {c['name'] for c in cols_info}
    if 'archive' not in col_names:
        return []
    if 'date_archive' in col_names:
        return fetchall(f"SELECT * FROM {table} WHERE archive=1 ORDER BY date_archive DESC")
    return fetchall(f"SELECT * FROM {table} WHERE archive=1")

def get_revenus_par_bien(limite=8, id_societe=None):
    """Documentation retirée de la version publique."""
    if id_societe:
        return fetchall(f"""
            SELECT b.id_bien,
                   COALESCE(b.id_societe, '—')              AS id_societe,
                   COALESCE(s.nom_societe, '')              AS nom_societe,
                   COALESCE(b.adresse_complete, '')         AS adresse_complete,
                   COALESCE(SUM(f.total_encaisse_reel), 0)  AS total_encaisse
            FROM biens b
            LEFT JOIN societes s ON s.id_societe = b.id_societe
            LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
            LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
                 AND f.mois_facturation >= strftime('%Y-%m', date('now','-11 months'))
                 AND {sql_flux_vivant('f')}
            WHERE b.archive = 0 AND b.id_societe = ?
            GROUP BY b.id_bien, b.id_societe
            ORDER BY total_encaisse DESC
            LIMIT ?
        """, (id_societe, limite))
    return fetchall(f"""
        SELECT b.id_bien,
               COALESCE(b.id_societe, '—')              AS id_societe,
               COALESCE(s.nom_societe, '')              AS nom_societe,
               COALESCE(b.adresse_complete, '')         AS adresse_complete,
               COALESCE(SUM(f.total_encaisse_reel), 0)  AS total_encaisse
        FROM biens b
        LEFT JOIN societes s ON s.id_societe = b.id_societe
        LEFT JOIN locataires l ON l.id_bien_affecte = b.id_bien
        LEFT JOIN flux_financiers f ON f.id_locataire = l.id_locataire
             AND f.mois_facturation >= strftime('%Y-%m', date('now','-11 months'))
             AND {sql_flux_vivant('f')}
        WHERE b.archive = 0
        GROUP BY b.id_bien, b.id_societe
        ORDER BY total_encaisse DESC
        LIMIT ?
    """, (limite,))

def get_flux_non_rapproches():
    """Documentation retirée de la version publique."""
    from db.rapprochement_loyers import loyers_rapproches_a_montrer
    a_montrer = loyers_rapproches_a_montrer()
    return [f for f in fetchall(f"""
        SELECT f.id_transaction, f.mois_facturation, {sql_appel_propre('f')} AS appel_du_mois, f.rapproche,
               f.total_encaisse_reel, f.statut_paiement,
               f.id_locataire, f.archive,
               l.identite_complete, l.id_bien_affecte,
               b.id_societe
        FROM flux_financiers f
        JOIN locataires l ON l.id_locataire = f.id_locataire
        JOIN biens b ON b.id_bien = l.id_bien_affecte
        WHERE f.archive = 0
        ORDER BY f.mois_facturation DESC, l.identite_complete
    """) if f['rapproche'] == 0 or f['id_transaction'] in a_montrer]

def _date_releve_fr(texte):
    """Documentation retirée de la version publique."""
    brut = str(texte or '').strip()
    try:
        return datetime.strptime(brut, '%Y-%m-%d').strftime('%d/%m/%Y') if len(brut) == 10 else brut
    except ValueError:
        return brut

def _montant_releve(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return None
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None

def get_lignes_releve_par_flux(ids_transaction):
    """Documentation retirée de la version publique."""
    ids = [i for i in dict.fromkeys(str(i) for i in (ids_transaction or ())) if i]
    resultat = {}
    for debut in range(0, len(ids), 500):
        tranche = ids[debut:debut + 500]
        lignes = fetchall(
            "SELECT id_ligne, date_operation, libelle, montant, sens, id_transaction_matched "
            "FROM releve_bancaire WHERE id_transaction_matched IN (%s) "
            "ORDER BY date_operation, id_ligne" % ','.join('?' * len(tranche)),
            tranche)
        for ligne in lignes:
            resultat.setdefault(ligne['id_transaction_matched'], []).append({
                'id_ligne': ligne['id_ligne'],
                'date_operation': ligne['date_operation'] or '',
                'date_fr': _date_releve_fr(ligne['date_operation']),
                'libelle': ligne['libelle'] or '',
                'montant': _montant_releve(ligne['montant']),
                'sens': ligne['sens'] or '',
            })
    return resultat

def get_suggestions_rapprochement(id_ligne):
    """Documentation retirée de la version publique."""
    from db.rapprochement_loyers import candidats_par_locataire

    with get_db_context() as conn:
        ligne = conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne=?", (id_ligne,)).fetchone()
        if not ligne:
            return []
        groupes = candidats_par_locataire(conn, dict(ligne), _normaliser_texte)

        groupes.sort(key=lambda g: max(s['score'] for s in g), reverse=True)
        return [s for g in groupes[:5] for s in g]

def get_date_sortie_effective(id_locataire):
    """Documentation retirée de la version publique."""
    historique = fetchone("""SELECT date_fin FROM historique_occupation
        WHERE id_locataire=? AND date_fin IS NOT NULL AND date_fin != ''
        ORDER BY id DESC LIMIT 1""", (id_locataire,))
    if historique:
        return historique['date_fin']
    restitution = fetchone("""SELECT date_remise_cles FROM restitutions_dg
        WHERE id_locataire=? AND date_remise_cles IS NOT NULL AND date_remise_cles != ''
        ORDER BY rowid DESC LIMIT 1""", (id_locataire,))
    return restitution['date_remise_cles'] if restitution else None

def date_depart_fiscale(id_locataire):
    """Documentation retirée de la version publique."""
    locataire = fetchone("""SELECT statut_locataire, date_expiration_bail, date_entree_bail FROM locataires
        WHERE id_locataire=?""", (id_locataire,))

    entree = _date_iso_lisible((locataire or {}).get('date_entree_bail'))

    def _valide(candidate):
        return candidate if candidate and not (entree and candidate < entree) else None

    lue = _valide(_date_iso_lisible(get_date_sortie_effective(id_locataire)))
    if lue:
        return lue
    if locataire and (locataire['statut_locataire'] or '').strip() == 'Sorti':
        return _valide(_date_iso_lisible(locataire['date_expiration_bail']))
    return None

def _date_iso_lisible(valeur):
    """Documentation retirée de la version publique."""
    texte = str(valeur or '').strip()[:10]
    if len(texte) != 10:
        return None
    try:
        return datetime.strptime(texte, '%Y-%m-%d').date().isoformat()
    except ValueError:
        return None

def enregistrer_restitution_unique(conn, valeurs, jeton, parcours, refus=None):
    """Documentation retirée de la version publique."""
    import hashlib
    import json
    contenu = json.dumps(valeurs, sort_keys=True, ensure_ascii=False)
    identite = jeton or contenu
    identifiant = 'DG-' + hashlib.sha256(
        (parcours + ':' + valeurs['id_locataire'] + ':' + identite).encode('utf8')
    ).hexdigest()
    precedente = conn.execute('SELECT * FROM restitutions_dg WHERE id_restitution=?',
                              (identifiant,)).fetchone()
    if precedente:
        if any(precedente[cle] != valeur for cle, valeur in valeurs.items()):

            raise RefusMetier('Cette soumission a déjà été enregistrée avec un autre contenu. Ouvrez un nouveau formulaire pour une correction.')
        return identifiant, False
    if refus:
        raise RefusMetier(refus)
    colonnes = list(valeurs)
    for colonne in colonnes:
        _validate_identifier(colonne)
    conn.execute('INSERT INTO restitutions_dg (id_restitution,' + ','.join(colonnes)
                 + ') VALUES (' + ','.join('?' for _ in range(len(colonnes)+1)) + ')',
                 [identifiant] + [valeurs[c] for c in colonnes])
    return identifiant, True

def calculer_solde_tout_compte(id_locataire, date_sortie_str, *, motif=None, date_fin=None):
    """Documentation retirée de la version publique."""
    from calendar import monthrange

    from db.loyers import (calculer_prorata_loyer, fiche_de_sortie, get_montants_appel_locataire,
                           mois_sans_loyer_avant_sortie)
    loc = fetchone("""
        SELECT id_locataire, loyer_hc_bail, loyer_hc_indexe, charges_bail, charges_actuelles,
               depot_garantie, date_entree_bail, id_bien_affecte,
               statut_locataire, renouvellement_tacite, date_conge_locataire, date_conge_bailleur, motif_fin_loyer, date_fin_loyer,
               logement_au_depart, suivants_connus, fin_bail_a_la_sortie, solde_ouverture, mois_reprise, identite_complete, date_expiration_bail
        FROM locataires WHERE id_locataire = ?
    """, (id_locataire,))
    if loc and motif is not None:
        loc.update(motif_fin_loyer=motif, date_fin_loyer=date_fin or '')
    if not loc:
        return None

    solde_ouverture = int(loc.get('solde_ouverture') or 0)

    sorti = loc['statut_locataire'] == 'Sorti'
    date_sortie_str = ((get_date_sortie_effective(id_locataire) if sorti else None)
                       or date_depart_fiscale(id_locataire) or date_sortie_str)
    try:
        date_sortie = date.fromisoformat(date_sortie_str)
    except (ValueError, TypeError):
        date_sortie = date.today()

    from db.loyer_du_bail import fiche_pour_mois
    with get_db_context() as conn:
        fiche = fiche_pour_mois(conn, loc, date_sortie.strftime('%Y-%m'))
    loyer_hc, charges = get_montants_appel_locataire(fiche)

    from db.fin_loyer import (arret_du_loyer, calcul_dernier_jour, completer_mois_d_avant, jours_deja_couverts, ligne_du_bail,
                              montants_du_mois_coupe, part_figee_du_mois_coupe, texte_du)
    from db.gestion import contexte_bail_locataire
    contexte_du = contexte_bail_locataire(fiche)
    date_due, raison_due = calcul_dernier_jour(fiche, contexte_du, date_sortie.isoformat())
    article_du = ligne_du_bail(contexte_du['regime'], contexte_du['type_lot'], contexte_du['zone_tendue'])['article']
    jour_du = date.fromisoformat(date_due)
    mois_du = jour_du.strftime('%Y-%m')
    with get_db_context() as conn:
        fiche_du = fiche_pour_mois(conn, loc, mois_du)
    loyer_du_mois, charges_du_mois = get_montants_appel_locataire(fiche_du)
    nb_jours_mois = monthrange(jour_du.year, jour_du.month)[1]
    nb_jours_occupes = jour_du.day
    est_dernier_jour = (nb_jours_occupes == nb_jours_mois)

    calcul = calculer_prorata_loyer(dict(fiche_de_sortie(fiche_du, jour_du), id_locataire=None), mois_du)
    if calcul.get('appliquer'):
        loyer_prorata, charges_prorata = calcul['loyer_prorata'], calcul['charges_prorata']
        premier_jour, dernier_jour = calcul['premier_jour'], calcul['dernier_jour']
    else:
        loyer_prorata, charges_prorata = loyer_du_mois, charges_du_mois
        premier_jour, dernier_jour = 1, nb_jours_mois
    nb_jours_occupes = dernier_jour - premier_jour + 1
    jours_du_loyer = nb_jours_mois - premier_jour + 1

    from db.ventilation_loyers import sql_tva_figee
    from db.fiscal.tva_echeance import avec_tva_en_sus, tva_figee_pour_loyer
    flux_mois_sortie = fetchone(f"""
        SELECT loyer_hc_appele, charges_appelees, remise_base, remise_taxe, notes_paiement, {sql_tva_figee(None)}
        FROM flux_financiers
        WHERE id_locataire = ? AND mois_facturation = ?
          AND (archive = 0 OR archive IS NULL)
    """, (id_locataire, mois_du))

    trop_percu_mois = 0
    tva_prorata = 0

    couverts = (jours_deja_couverts(flux_mois_sortie, fiche_du, date_sortie, date_due) if flux_mois_sortie else None)
    if flux_mois_sortie:
        loyer_prorata, charges_prorata = montants_du_mois_coupe(flux_mois_sortie, loyer_prorata, charges_prorata, couverts)
    jours_du_loyer = couverts or jours_du_loyer
    a_retoucher = bool(flux_mois_sortie) and (couverts is not None or not est_dernier_jour) and (
        flux_mois_sortie['loyer_hc_appele'] or 0, flux_mois_sortie['charges_appelees'] or 0) not in (
        (0, 0), (loyer_prorata, charges_prorata))
    if a_retoucher:

        appele_plein = appel_propre_flux(flux_mois_sortie)

        tva_prorata = tva_figee_pour_loyer(flux_mois_sortie, loyer_prorata,
                                           part=part_figee_du_mois_coupe(flux_mois_sortie, charges_prorata, couverts,
                                                                         nb_jours_occupes, jours_du_loyer))
        appele_prorata = loyer_prorata + charges_prorata + tva_prorata
        if appele_plein > appele_prorata:
            trop_percu_mois = appele_plein - appele_prorata

    prorata = {
        'mois_sortie':       mois_du,
        'nb_jours_occupes':  nb_jours_occupes,
        'nb_jours_mois':     nb_jours_mois,
        'premier_jour':      premier_jour,
        'dernier_jour':      dernier_jour,
        'loyer_prorata':     loyer_prorata,
        'charges_prorata':   charges_prorata,
        'trop_percu_mois':   trop_percu_mois,
    }

    from db.ventilation_loyers import sommes_dues, ventiler_paiements
    flux_all = fetchall(f"""
        SELECT id_transaction, mois_facturation, loyer_hc_appele, charges_appelees,
               remise_base, remise_taxe, total_encaisse_reel, date_encaissement, notes_paiement, {sql_tva_figee(None)}
        FROM flux_financiers
        WHERE id_locataire = ? AND (archive = 0 OR archive IS NULL)
        ORDER BY mois_facturation ASC
    """, (id_locataire,))

    from db.quittances_presentation import mois_en_lettres
    loyers_apres_depart, loyers_trop_courts = [], []

    lignes_retouchees = []
    for f in flux_all:
        ligne = dict(f)

        ancien = arret_du_loyer(ligne)
        if ancien and ancien[1] < date_due and (
                ligne['loyer_hc_appele'] or 0) < (loyer_prorata if ligne['mois_facturation'] == mois_du else loyer_hc):
            loyers_trop_courts.append({'jusqu_au': '/'.join(reversed(ancien[1].split('-'))), 'montant': appel_propre_flux(ligne),
                                       'libelle': mois_en_lettres(ligne['mois_facturation']), 'depart': ancien[1] < date_sortie.isoformat()})
        ligne = completer_mois_d_avant(ligne, loc, date_sortie.isoformat(), mois_du)
        ligne.pop('notes_paiement', None)
        if (ligne.get('mois_facturation') or '') > date_due[:7]:
            appele = appel_propre_flux(ligne)
            if appele > 0:
                loyers_apres_depart.append({'mois': ligne['mois_facturation'], 'montant': appele,
                                            'libelle': mois_en_lettres(ligne['mois_facturation']),
                                            'paye': int(ligne.get('total_encaisse_reel') or 0)})
            ligne = avec_tva_en_sus(dict(ligne, loyer_hc_appele=0, charges_appelees=0), 0)
            ligne['remise_base'] = ligne['remise_taxe'] = 0
        if (ligne.get('mois_facturation') or '') == mois_du and a_retoucher:

            plein = appel_propre_flux(ligne) + remise_flux(ligne)
            remise_utile = max(0, remise_flux(ligne)
                               - max(0, plein - (loyer_prorata + charges_prorata + tva_prorata)))
            ligne['loyer_hc_appele'] = loyer_prorata
            ligne['charges_appelees'] = charges_prorata
            ligne = avec_tva_en_sus(ligne, tva_prorata)
            ligne['remise_base'] = remise_utile
            ligne['remise_taxe'] = 0
        lignes_retouchees.append(ligne)

    ventilation = ventiler_paiements(lignes_retouchees, solde_ouverture, mois_reprise=loc.get('mois_reprise'))

    sommes = sommes_dues(ventilation, max([mois_du] + [m.mois for m in ventilation.mois]))

    detail_mois = [{
        'mois':                m.mois,
        'appele':              m.appele_propre,
        'encaisse':            m.encaisse_rattache,
        'impute':              m.impute,
        'reste_loyer':         m.reste_loyer,
        'reste_remboursement': m.reste_remboursement,
        'solde':               -m.reste_loyer,
    } for m in ventilation.mois]
    total_appele_brut   = sum(m.appele_propre for m in ventilation.mois)
    total_encaisse_brut = sum(m.encaisse_rattache for m in ventilation.mois)

    solde_flux = total_encaisse_brut - total_appele_brut - solde_ouverture

    bilan_flux = {
        'total_appele':    total_appele_brut,
        'total_encaisse':  total_encaisse_brut,
        'solde_ouverture': solde_ouverture,
        'solde':           solde_flux,
        'detail_mois':     detail_mois,
        'reste_ouverture': sommes['arriere_ouverture'],
        'restitutions':    sommes['restitutions_detail'],
        'total_restitution': sommes['total_restitution'],
        'total_du':        sommes['total_du'],
        'credit':          sommes['credit'],
    }

    from services.annees_regularisation import regularisation_du_solde
    annee_sortie = date_sortie.year
    illisible = loc['statut_locataire'] == 'Sorti' and not date_depart_fiscale(id_locataire)
    regularisation = regularisation_du_solde(id_locataire, annee_sortie, None if illisible else {
        'depart': date_sortie.isoformat(), 'motif': motif, 'date_fin': date_fin})

    from services.mention_decompte import PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, PHRASE_TVA_ILLISIBLE, raison_sans_regularisation
    regularisation['sans_objet'] = regularisation['en_attente'] and raison_sans_regularisation(id_locataire) not in (
        None, PHRASE_TVA, PHRASE_TVA_A_RENSEIGNER, PHRASE_TVA_ILLISIBLE)

    retenue_loyers = sommes['total_du']

    retenue_degradations = 0
    avertissement_edl = None

    edl_sortie = fetchone("""
        SELECT id_edl FROM etats_lieux
        WHERE id_locataire = ? AND type_edl = 'Sortie'
          AND (archive = 0 OR archive IS NULL)
        ORDER BY date_edl DESC LIMIT 1
    """, (id_locataire,))

    if edl_sortie:

        elements_degrades = fetchall(f"""
            SELECT e.nom_element, e.etat, e.commentaire, p.nom_piece
            FROM edl_elements e
            JOIN edl_pieces p ON p.id_piece = e.id_piece
            WHERE p.id_edl = ? AND e.etat NOT IN ({','.join('?' * len(ETATS_SANS_DEGRADATION))})
        """, (edl_sortie['id_edl'], *ETATS_SANS_DEGRADATION))

        edl_entree = fetchone("""
            SELECT id_edl FROM etats_lieux
            WHERE id_locataire = ? AND type_edl = 'Entree'
              AND (archive = 0 OR archive IS NULL)
            ORDER BY date_edl ASC LIMIT 1
        """, (id_locataire,))

        etats_entree = {}
        if edl_entree:
            elems_entree = fetchall("""
                SELECT e.nom_element, e.etat, p.nom_piece
                FROM edl_elements e
                JOIN edl_pieces p ON p.id_piece = e.id_piece
                WHERE p.id_edl = ?
            """, (edl_entree['id_edl'],))
            for el in elems_entree:
                cle = f"{el.get('nom_piece', '')}|{el.get('nom_element', '')}"
                etats_entree[cle] = el.get('etat', '')

        nb_nouvelles_degradations = 0
        for el in elements_degrades:
            cle = f"{el.get('nom_piece', '')}|{el.get('nom_element', '')}"
            etat_entree = etats_entree.get(cle, 'Bon')
            if etat_entree in ETATS_SANS_DEGRADATION:
                nb_nouvelles_degradations += 1

        retenue_degradations = nb_nouvelles_degradations * 5000
        if nb_nouvelles_degradations > 0:
            avertissement_edl = (
                f"{nb_nouvelles_degradations} dégradation(s) constatée(s) à la sortie "
                f"(non présentes à l'entrée). Montant estimé à ajuster selon devis."
            )
    else:
        avertissement_edl = (
            "Aucun état des lieux de sortie enregistré. "
            "Retenue dégradations fixée à 0 — veuillez effectuer l'EDL avant la sortie."
        )

    retenue_nettoyage = 0
    retenue_autres    = 0
    from db.depot_garantie import lire_depot, provision_au_solde, question_du_solde
    with get_db_context() as conn:
        depot = lire_depot(conn, loc)
    restitution_finale, diagnostic_retenues = depot['ligne'], depot['diagnostic']
    deductions_globales, motif_deductions = depot['deductions'], depot['motif_deductions']
    dg_initial = depot['depot']
    if restitution_finale:
        retenue_loyers, retenue_degradations = depot['retenue_loyers'], depot['retenue_degradations']
        retenue_nettoyage, retenue_autres = depot['retenue_nettoyage'], depot['retenue_autres']
        avertissement_edl = None
        total_retenues, montant_restitue = depot['total'], depot['a_rendre']
    else:
        retenue_loyers = max(0, min(retenue_loyers + regularisation['montant_regul'], dg_initial))
        total_retenues = retenue_loyers + retenue_degradations
        montant_restitue = max(0, dg_initial - total_retenues)
    deja_rendu = depot['deja_rendu']
    date_rendu = ''
    if deja_rendu:
        from db.loyers import _date_bail_lisible
        lue = _date_bail_lisible(restitution_finale.get('date_restitution'))
        date_rendu = lue.strftime('%d/%m/%Y') if lue else ''

    retenues_dg = {
        'dg_initial':            dg_initial,
        'retenue_loyers':        retenue_loyers,
        'retenue_degradations':  retenue_degradations,
        'retenue_nettoyage':     retenue_nettoyage,
        'retenue_autres':        retenue_autres,
        'total_retenues':        total_retenues,
        'montant_restitue':      montant_restitue,
        'deja_rendu':            deja_rendu,
        'date_rendu':            date_rendu,
        'avertissement_edl':     avertissement_edl,

        'deductions':            deductions_globales,
        'motif_deductions':      motif_deductions,
        'deduction_a_afficher':  bool(deductions_globales > 0 and deductions_globales != (
            retenue_loyers + retenue_degradations + retenue_nettoyage + retenue_autres)),
    }

    manquants = mois_sans_loyer_avant_sortie(id_locataire, date_sortie.isoformat(), motif=motif, date_fin=date_fin)
    retenues_dg['provision_gardee'] = provision_au_solde(restitution_finale, sommes['total_du'], regularisation, manquants)
    solde_final = (dg_initial - deja_rendu + solde_flux - retenue_degradations
                   - retenue_nettoyage - retenue_autres - retenues_dg['provision_gardee'] - regularisation['montant_regul'])

    if solde_final > 0:
        sens = 'bailleur_doit'
    elif solde_final < 0:
        sens = 'locataire_doit'
    else:
        sens = 'solde'

    question = question_du_solde(restitution_finale, sommes['total_du'], regularisation)
    diagnostic_retenues = diagnostic_retenues or question
    if diagnostic_retenues:
        solde_final = None
        sens = 'a_verifier'

    penalite_retard_dg = 0
    penalite_retard_dg_nb_mois = 0
    penalite_retard_dg_erreur = None
    penalite_retard_dg_a_verifier = None
    penalite_retard_dg_hors_loi_89 = None
    penalite_retard_dg_repli = False
    if restitution_finale and restitution_finale.get('date_remise_cles'):
        from db.depot_garantie import (
            calculer_majoration_dg, MajorationDGIncalculable, mention_majoration_a_verifier,
            mention_hors_loi_89)
        try:
            res_maj = calculer_majoration_dg(
                id_locataire, restitution_finale, loc.get('depot_garantie'),
                aujourdhui=date.today())
            if res_maj.get('mention_hors_loi_89') == mention_hors_loi_89():
                penalite_retard_dg_hors_loi_89 = mention_hors_loi_89()
            penalite_retard_dg = res_maj['majoration']
            penalite_retard_dg_nb_mois = res_maj['nb_mois']
            penalite_retard_dg_repli = res_maj['repli_restitue_sans_date']
            if res_maj['qualification'] == 'a_verifier' and res_maj['nb_mois'] > 0:
                penalite_retard_dg_a_verifier = mention_majoration_a_verifier(res_maj['nb_mois'])
        except MajorationDGIncalculable as exc:
            penalite_retard_dg = None
            penalite_retard_dg_nb_mois = None
            penalite_retard_dg_erreur = message_pour_utilisateur(exc)

    synthese = {
        'diagnostic':         diagnostic_retenues,
        'question':           question,
        'solde_final':        solde_final,
        'sens':               sens,
        'penalite_retard_dg': penalite_retard_dg,
        'penalite_retard_dg_nb_mois': penalite_retard_dg_nb_mois,
        'penalite_retard_dg_erreur':  penalite_retard_dg_erreur,
        'penalite_retard_dg_a_verifier': penalite_retard_dg_a_verifier,
        'penalite_retard_dg_hors_loi_89': penalite_retard_dg_hors_loi_89,
        'penalite_retard_dg_repli':   penalite_retard_dg_repli,
    }

    return {
        'id_locataire':  id_locataire,
        'date_sortie':   date_sortie_str,
        'loyer_appele':  loyer_hc + charges,
        'date_due':      date_due,
        'raison_due':    raison_due,
        'point_due':     texte_du(date_due, raison_due, article_du),
        'loyers_ramenes': lignes_retouchees,
        'loyers_apres_depart': loyers_apres_depart,
        'loyers_trop_courts': loyers_trop_courts,
        'mois_manquants': manquants,
        'prorata':       prorata,
        'bilan_flux':    bilan_flux,
        'regularisation': regularisation,
        'retenues_dg':   retenues_dg,
        'synthese':      synthese,
    }

ETATS_SANS_DEGRADATION = ('Bon', 'Bon état', 'Neuf', 'Usure normale')

def date_sortie_proposee(id_locataire):
    """Documentation retirée de la version publique."""
    loc = fetchone("SELECT * FROM locataires WHERE id_locataire = ?", (id_locataire,))
    depart = get_date_sortie_effective(id_locataire)
    if depart and not (loc and loc['statut_locataire'] == 'Sorti'):
        depart = date_depart_fiscale(id_locataire)
    if depart:
        return depart
    from db.gestion import analyser_fin_bail
    fin = analyser_fin_bail(dict(loc), avec_points=False)['fin'] if loc else ''
    return fin or date.today().isoformat()

def get_retenues_dg_auto(id_locataire):
    """Documentation retirée de la version publique."""

    loc = fetchone("""
        SELECT id_locataire, depot_garantie, date_expiration_bail,
               date_entree_bail, id_bien_affecte
        FROM locataires WHERE id_locataire = ?
    """, (id_locataire,))
    if not loc:
        return None

    dg_initial = int(loc.get('depot_garantie') or 0)
    date_sortie_str = date_sortie_proposee(id_locataire)

    try:
        stc = calculer_solde_tout_compte(id_locataire, date_sortie_str)
        if stc and stc.get('retenues_dg'):
            ret = stc['retenues_dg']

            degradations_detail = _get_degradations_edl(id_locataire)

            nb_nouv_stc = len([d for d in degradations_detail if d.get('nouvelle')])
            return {
                'dg_initial':            ret.get('dg_initial', dg_initial),
                'retenue_loyers':        ret.get('retenue_loyers', 0),
                'retenue_degradations':  ret.get('retenue_degradations', 0),
                'retenue_nettoyage':     ret.get('retenue_nettoyage', 0),
                'retenue_autres':        ret.get('retenue_autres', 0),
                'total_retenues':        ret.get('total_retenues', 0),
                'montant_restitue':      ret.get('montant_restitue', 0),
                'avertissement_edl':     ret.get('avertissement_edl'),
                'degradations_detail':   degradations_detail,
                'nb_degradations_nouvelles': nb_nouv_stc,
                'source': 'stc',
            }
    except RefusMetier:
        raise
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (db/operations.py:get_retenues_dg_auto) — dette 12d", exc_info=True)
        pass

    from db.loyers import calculer_solde_chaine_independant
    solde_net = calculer_solde_chaine_independant(id_locataire)
    retenue_loyers = max(0, solde_net or 0)

    retenue_degradations = 0
    avertissement_edl = None
    degradations_detail = _get_degradations_edl(id_locataire)
    nb_nouv = 0

    if degradations_detail:
        nb_nouv = len([d for d in degradations_detail if d.get('nouvelle')])
        retenue_degradations = nb_nouv * 5000
        if nb_nouv > 0:
            avertissement_edl = (
                f"{nb_nouv} dégradation(s) constatée(s) à la sortie "
                f"(non présentes à l'entrée). Montant estimé à ajuster selon devis."
            )
    else:

        edl = fetchone("""
            SELECT id_edl FROM etats_lieux
            WHERE id_locataire = ? AND type_edl = 'Sortie'
              AND (archive = 0 OR archive IS NULL)
            ORDER BY date_edl DESC LIMIT 1
        """, (id_locataire,))
        if not edl:
            avertissement_edl = (
                "Aucun état des lieux de sortie enregistré. "
                "Retenue dégradations fixée à 0 — veuillez effectuer l'EDL avant la sortie."
            )

    total_retenues = retenue_loyers + retenue_degradations
    montant_restitue = max(0, dg_initial - total_retenues)

    return {
        'dg_initial':           dg_initial,
        'retenue_loyers':       retenue_loyers,
        'retenue_degradations': retenue_degradations,
        'retenue_nettoyage':    0,
        'retenue_autres':       0,
        'total_retenues':       total_retenues,
        'montant_restitue':     montant_restitue,
        'avertissement_edl':    avertissement_edl,
        'degradations_detail':  degradations_detail,
        'nb_degradations_nouvelles': nb_nouv,
        'source': 'fallback',
    }

def _get_degradations_edl(id_locataire):
    """Documentation retirée de la version publique."""
    edl_sortie = fetchone("""
        SELECT id_edl FROM etats_lieux
        WHERE id_locataire = ? AND type_edl = 'Sortie'
          AND (archive = 0 OR archive IS NULL)
        ORDER BY date_edl DESC LIMIT 1
    """, (id_locataire,))
    if not edl_sortie:
        return []

    elements_degrades = fetchall(f"""
        SELECT e.nom_element, e.etat, e.commentaire, p.nom_piece
        FROM edl_elements e
        JOIN edl_pieces p ON p.id_piece = e.id_piece
        WHERE p.id_edl = ? AND e.etat NOT IN ({','.join('?' * len(ETATS_SANS_DEGRADATION))})
    """, (edl_sortie['id_edl'], *ETATS_SANS_DEGRADATION))

    if not elements_degrades:
        return []

    edl_entree = fetchone("""
        SELECT id_edl FROM etats_lieux
        WHERE id_locataire = ? AND type_edl = 'Entree'
          AND (archive = 0 OR archive IS NULL)
        ORDER BY date_edl ASC LIMIT 1
    """, (id_locataire,))

    etats_entree = {}
    if edl_entree:
        elems_entree = fetchall("""
            SELECT e.nom_element, e.etat, p.nom_piece
            FROM edl_elements e
            JOIN edl_pieces p ON p.id_piece = e.id_piece
            WHERE p.id_edl = ?
        """, (edl_entree['id_edl'],))
        for el in elems_entree:
            cle = f"{el.get('nom_piece', '')}|{el.get('nom_element', '')}"
            etats_entree[cle] = el.get('etat', '')

    result = []
    for el in elements_degrades:
        cle = f"{el.get('nom_piece', '')}|{el.get('nom_element', '')}"
        etat_entree = etats_entree.get(cle, 'Bon')
        nouvelle = etat_entree in ETATS_SANS_DEGRADATION
        result.append({
            'nom_piece':    el.get('nom_piece', ''),
            'nom_element':  el.get('nom_element', ''),
            'etat_sortie':  el.get('etat', ''),
            'etat_entree':  etat_entree,
            'commentaire':  el.get('commentaire', ''),
            'nouvelle':     nouvelle,
        })
    return result
