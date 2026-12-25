"""Documentation retirée de la version publique."""
import calendar
import logging
import re
import sqlite3
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from db.core import get_db_context, connexion_de_lecture, fetchall, fetchone, execute, mode_suivi_effectif
from db.plancher import mois_plancher
from db.ventilation_loyers import (sql_appel_propre, sql_flux_vivant, sql_flux_du_compte, appel_propre_flux,
                                   remise_flux, document_de_periode, document_du_mois, document_vide, ventiler_chaine_locataire)
from db.garde_gestes import garde_du_loyer
from db.point_de_reprise import mois_avant_reprise, reprise_du_locataire, verifier_paiement_flux, refus_paiement_flux
from services.delais_regularisation import actualiser_delai_decompte
from services.refus_metier import RefusMetier, message_pour_utilisateur
from db.migration_nature_fiscale import DEDUCTIBLE
from db.quittances_presentation import mois_en_lettres, numero_affiche_flux

MODES_SUIVI_LOCATIF_OPERATIONNEL = ("suivi_complet", "suivi_locatif_limite")

def mode_suivi_locatif_operationnel(mode_suivi):
    """Documentation retirée de la version publique."""
    return (mode_suivi or "suivi_complet") in MODES_SUIVI_LOCATIF_OPERATIONNEL

def _sql_mode_suivi_effectif(alias_b="b", alias_s="s"):
    return (
        f"COALESCE(NULLIF({alias_b}.mode_suivi_override, ''), "
        f"{alias_s}.mode_suivi_defaut, 'suivi_complet')"
    )

def _sql_mode_suivi_locatif(alias_b="b", alias_s="s"):
    return _sql_mode_suivi_effectif(alias_b, alias_s) + " IN ('suivi_complet', 'suivi_locatif_limite')"

def get_montants_appel_locataire(loc_dict):
    """Documentation retirée de la version publique."""
    loyer_idx  = loc_dict.get('loyer_hc_indexe')
    loyer_bail = loc_dict.get('loyer_hc_bail')
    loyer = (loyer_idx if loyer_idx and loyer_idx > 0 else loyer_bail) or 0

    charges_act  = loc_dict.get('charges_actuelles')
    charges_bail = loc_dict.get('charges_bail')
    charges = (charges_act if charges_act and charges_act > 0 else charges_bail) or 0

    return int(loyer), int(charges)

def get_revision_locataires(id_societe=None):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    with get_db_context() as conn:

        if id_societe:
            locataires = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.trimestre_irl_ref,
                       l.loyer_hc_bail, l.loyer_hc_indexe, l.periodicite_revision,
                       l.date_entree_bail, l.date_derniere_revision,
                       l.indice_type_commercial, l.id_bien_affecte,
                       b.adresse_complete, b.indice_revision, b.regime_location,
                       b.dpe_classe
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE l.statut_locataire = 'Actif' AND b.id_societe = ?
                ORDER BY l.identite_complete
            """, (id_societe,)).fetchall()
        else:
            locataires = conn.execute("""
                SELECT l.id_locataire, l.identite_complete, l.trimestre_irl_ref,
                       l.loyer_hc_bail, l.loyer_hc_indexe, l.periodicite_revision,
                       l.date_entree_bail, l.date_derniere_revision,
                       l.indice_type_commercial, l.id_bien_affecte,
                       b.adresse_complete, b.indice_revision, b.regime_location,
                       b.dpe_classe
                FROM locataires l
                LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
                WHERE l.statut_locataire = 'Actif'
                ORDER BY l.identite_complete
            """).fetchall()

        irl_map = {}
        for row in fetchall("SELECT cle, valeur, type_indice FROM indices_irl"):
            irl_map[row['cle']] = row

        derniers_irl = {}

        for row in fetchall("SELECT type_indice, cle, trimestre, annee, valeur FROM indices_irl ORDER BY annee DESC, trimestre DESC"):
            if row['type_indice'] not in derniers_irl:
                derniers_irl[row['type_indice']] = row

        ilc_ilat_map = {}
        for row in fetchall("SELECT cle, valeur, type_indice FROM indices_ilc_ilat"):
            ilc_ilat_map[row['cle']] = row

        resultats = []
        from db.revision_irl import aujourdhui
        today = aujourdhui()

        from db.deduction_loi import est_mobilite, est_precaire
        for loc in locataires:
            if est_mobilite(loc['regime_location']) or (est_precaire(loc['regime_location']) and not (loc['periodicite_revision'] or '').strip()):
                continue
            ref    = (loc['trimestre_irl_ref'] or '').strip()
            indice = loc['indice_revision'] or 'IRL'

            if ref and ref.upper().startswith(f"{indice.upper()}-"):
                ref = ref[len(indice)+1:]

            ref = ref.replace(' ', '-')
            loyer  = loc['loyer_hc_bail'] or 0
            freq   = loc['periodicite_revision'] or 'Annuelle'

            prochaine_revision = None
            jours_avant_revision = None
            revision_en_retard   = False

            derniere_echeance_due = None
            base_date_str = loc['date_derniere_revision'] or loc['date_entree_bail'] or ''
            if base_date_str:
                try:
                    from dateutil.relativedelta import relativedelta as _rdelta  # noqa
                    base = _date.fromisoformat(base_date_str[:10])

                    if freq == 'Trimestrielle':

                        delta_revision = _rdelta(months=3)
                    else:

                        delta_revision = _rdelta(years=1)

                    candidate = base + delta_revision
                    while candidate < today:
                        candidate += delta_revision
                    prochaine_revision = candidate
                    jours_avant_revision = (prochaine_revision - today).days

                    echeance_precedente = prochaine_revision - delta_revision
                    if echeance_precedente <= today:
                        derniere_echeance_due = echeance_precedente

                    if not loc['date_derniere_revision']:
                        premiere_echeance = base + delta_revision
                        revision_en_retard = premiere_echeance < today
                except (ValueError, TypeError, ImportError):
                    pass

            from db.revision_irl import est_regime_commercial
            is_commercial = est_regime_commercial(loc['regime_location'])
            loyer_base    = loc['loyer_hc_indexe'] if loc['loyer_hc_indexe'] else loyer

            if is_commercial:

                type_indice_com = (loc['indice_type_commercial'] or 'ILC').upper()
                ref_com = ref
                if ref_com and not ref_com.upper().startswith(('ILC', 'ILAT', 'ICC')):
                    ref_com = f"{type_indice_com}-{ref_com}"
                indice_ref_row  = ilc_ilat_map.get(ref_com) if ref_com else None
                val_ref  = indice_ref_row['valeur']  if indice_ref_row  else None

                val_last = None
                irl_last = None
            else:

                cle_ref  = f"{indice}-{ref}" if ref else None
                irl_ref  = irl_map.get(cle_ref) if cle_ref else None
                val_ref  = irl_ref['valeur'] if irl_ref else None
                irl_last = derniers_irl.get(indice)
                val_last = irl_last['valeur'] if irl_last else None

            ref_introuvable = bool(ref and not val_ref)

            if is_commercial:
                nouveau_loyer, variation_pct, plafonne_irl = None, None, False
                revision_en_retard = False
            else:
                nouveau_loyer, variation_pct, plafonne_irl = _calculer_nouveau_loyer_commercial_legacy(
                    loyer_base, val_ref, val_last
                )

            plafonne_encadrement    = False
            nouveau_loyer_avant_cap = None

            encadrement_non_controle = False
            id_bien_loc = loc['id_bien_affecte'] or ''

            if nouveau_loyer is not None and id_bien_loc and not is_commercial:
                from db.alertes import verifier_encadrement_loyer
                enc = verifier_encadrement_loyer(id_bien_loc)
                if enc and enc.get('zone_tendue'):
                    if enc.get('loyer_max_legal', 0) > 0:
                        if nouveau_loyer > enc['loyer_max_legal']:
                            nouveau_loyer_avant_cap = nouveau_loyer
                            nouveau_loyer           = enc['loyer_max_legal']
                            plafonne_encadrement    = True
                    else:
                        encadrement_non_controle = True

            nouveau_loyer_theorique = None
            variation_pct_theorique = None
            if val_ref and val_last and loyer_base:
                try:
                    _vr = float(val_ref)
                    _vl = float(val_last)
                    if _vr > 0 and _vr != _vl:
                        nouveau_loyer_theorique = int(round(float(loyer_base) * _vl / _vr))
                        variation_pct_theorique = round((_vl / _vr - 1) * 100, 2)
                except (ValueError, TypeError, ZeroDivisionError, OverflowError):
                    nouveau_loyer_theorique = None
                    variation_pct_theorique = None

            dpe_classe = _normaliser_classe_dpe(loc['dpe_classe'] if 'dpe_classe' in loc.keys() else '')
            dpe_gel_bloque = revision_bloquee_dpe(dpe_classe, variation_pct, is_commercial)

            dpe_non_renseigne = (
                not is_commercial
                and not dpe_classe
                and variation_pct is not None
                and variation_pct > 0
            )

            revision_forclose      = False
            nb_revisions_forcloses = 0
            premiere_forclusion    = None
            perte_mensuelle_estimee = 0

            if revision_en_retard and base_date_str:
                try:

                    echeance = base + delta_revision
                    while echeance <= today:
                        date_limite_demande = echeance + relativedelta(years=1)
                        if date_limite_demande < today:

                            if premiere_forclusion is None:
                                premiere_forclusion = echeance
                            nb_revisions_forcloses += 1
                        try:
                            echeance = echeance + delta_revision
                        except (ValueError, OverflowError):
                            break

                    if nb_revisions_forcloses > 0:
                        revision_forclose = True

                        if variation_pct is not None and loyer_base > 0:
                            taux = (variation_pct or 0) / 100
                            perte_mensuelle_estimee = int(round(
                                loyer_base * taux * nb_revisions_forcloses
                            ))
                except (ValueError, TypeError):
                    pass

            resultats.append({
                'id_locataire':            loc['id_locataire'],
                'identite':                loc['identite_complete'],
                'adresse':                 loc['adresse_complete'],
                'loyer_actuel':            loyer_base,
                'loyer_indexe_en_base':    loc['loyer_hc_indexe'] or 0,
                'trimestre_ref':           ref,
                'indice':                  indice,
                'irl_ref':                 val_ref,
                'irl_dernier':             val_last,
                'irl_dernier_cle':         irl_last['cle'] if irl_last else None,
                'nouveau_loyer':           nouveau_loyer,
                'variation_pct':           variation_pct,
                'periodicite':             freq,
                'date_entree_bail':        loc['date_entree_bail'] or '',
                'date_derniere_revision':  loc['date_derniere_revision'] or '',
                'prochaine_revision':      prochaine_revision.isoformat() if prochaine_revision else None,
                'jours_avant_revision':    jours_avant_revision,
                'revision_en_retard':      revision_en_retard,
                'revision_forclose':       revision_forclose,

                'annees_perdues':          nb_revisions_forcloses,

                'nb_revisions_forcloses':  nb_revisions_forcloses,
                'premiere_forclusion':     premiere_forclusion.isoformat() if premiere_forclusion else None,
                'perte_mensuelle_estimee': perte_mensuelle_estimee,
                'ref_manquante':           not bool(ref),
                'ref_introuvable':         ref_introuvable,
                'a_jour':                  (val_ref is not None and val_last is not None
                                            and float(val_ref) == float(val_last)
                                            and not (not bool(ref)) and not ref_introuvable),
                'id_bien_affecte':         id_bien_loc,
                'plafonne_encadrement':    plafonne_encadrement,
                'nouveau_loyer_avant_cap': nouveau_loyer_avant_cap,
                'plafonne_irl':            plafonne_irl,
                'encadrement_non_controle': encadrement_non_controle,

                'loyer_base':              loyer_base,
                'val_ref':                 val_ref,
                'val_last':                val_last,
                'is_commercial':           is_commercial,
                'regime_location':         (loc['regime_location'] or '') if 'regime_location' in loc.keys() else '',
                'nouveau_loyer_theorique': nouveau_loyer_theorique,
                'variation_pct_theorique': variation_pct_theorique,
                'dpe_classe':              dpe_classe,
                'dpe_gel_bloque':          dpe_gel_bloque,
                'dpe_non_renseigne':       dpe_non_renseigne,

                'derniere_echeance_due': (
                    derniere_echeance_due.isoformat() if derniere_echeance_due else None
                ),
                'revision_disponible': bool(
                    derniere_echeance_due is not None
                    and val_last is not None
                    and nouveau_loyer is not None
                    and not revision_forclose
                    and not revision_en_retard
                ),
            })
            from db.revision_irl import enrichir_apercu
            enrichir_apercu(conn, resultats[-1])
            if not is_commercial:
                _enrichir_apercu_garage(conn, resultats[-1], today)
                _enrichir_sans_references_irl(conn, resultats[-1])
            if is_commercial:
                from db.indexation_commerciale import enrichir_apercu_commercial
                enrichir_apercu_commercial(conn, resultats[-1], today)
                if (indice == 'Aucun' and not (loc['indice_type_commercial'] or '').strip()
                        and resultats[-1]['commercial_references_absentes']):
                    resultats[-1]['etat_commercial'] = 'sans_clause'
    return resultats

_SANS_RETARD = dict(nouveau_loyer=None, variation_pct=None, a_jour=False, revision_disponible=False, revision_en_retard=False,
                    revision_forclose=False, nb_revisions_forcloses=0, annees_perdues=0, premiere_forclusion=None,
                    perte_mensuelle_estimee=0, jours_retard_irl=0, ref_manquante=False, ref_introuvable=False, irl_motif='')

def _enrichir_sans_references_irl(conn, ligne):
    """Documentation retirée de la version publique."""
    if ligne.get('garage') or conn.execute('SELECT 1 FROM contrats_revision_irl WHERE id_locataire = ?',
                                           (ligne['id_locataire'],)).fetchone():
        return
    if ligne['indice'] == 'Aucun':
        ligne.update(_SANS_RETARD, sans_indice=True, irl_sans_revision=True)
    elif ligne.get('lot_garage'):
        ligne.update(_SANS_RETARD, garage_a_completer=True)

def _enrichir_apercu_garage(conn, ligne, jour):
    """Documentation retirée de la version publique."""
    from db.indexation_garage import apercu_garage, concerne_garage
    if not concerne_garage(conn, ligne['id_locataire']):
        return
    ligne['lot_garage'] = True
    apercu = apercu_garage(conn, ligne['id_locataire'], jour)
    if apercu is None:
        return
    a_ecrire = apercu['a_refaire'] or apercu['a_enregistrer']
    if a_ecrire and not apercu['refus']:
        derniere = a_ecrire[-1]
        ligne['garage_apres'] = (derniere['loyer_apres'], apercu['forfait_final'])
    ligne.update(_SANS_RETARD, garage=apercu, irl_avertissement='', irl_rappel='', irl_rappel_montant=0,
                 plafonne_encadrement=False, encadrement_non_controle=False, dpe_gel_bloque=False,
                 dpe_non_renseigne=False, prochaine_revision=apercu['prochaine'].isoformat(),
                 jours_avant_revision=(apercu['prochaine'] - jour).days)

def _echeance_anniversaire(date_entree, jour):
    """Documentation retirée de la version publique."""
    try:
        entree = date.fromisoformat(str(date_entree)[:10])
    except (ValueError, TypeError):
        return None
    n = jour.year - entree.year
    echeance = entree + relativedelta(years=n)
    if echeance > jour:
        n -= 1
        echeance = entree + relativedelta(years=n)
    return echeance if n >= 1 else None

def _niveau_et_impact_references(date_entree, jour, derniere_revision):
    """Documentation retirée de la version publique."""
    echeance = _echeance_anniversaire(date_entree, jour)
    if echeance is None:
        return 'info', ''
    limite = echeance + relativedelta(years=1)
    if (derniere_revision or '') >= echeance.isoformat():
        return 'info', (f" La révision de l'échéance du {echeance.isoformat()} est déjà enregistrée ; "
                        f"prochaine échéance anniversaire indicative : {limite.isoformat()}, références à compléter avant cette date.")
    return 'urgent', (f" Échéance anniversaire indicative du {echeance.isoformat()} : sans demande de révision "
                      f"avant le {limite.isoformat()}, la révision de cette échéance est perdue définitivement "
                      "(art. 17-1 loi 89-462).")

def _derniere_revision_enregistree(r):
    """Documentation retirée de la version publique."""
    ligne = fetchone("SELECT MAX(date_revision) AS d FROM historique_revisions WHERE id_locataire=?", (r['id_locataire'],))
    return max(r.get('date_derniere_revision') or '', (ligne['d'] if ligne else '') or '')

def get_alertes_irl(jours_horizon=60, id_societe=None):
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    from db.revision_irl import aujourdhui
    today = aujourdhui()
    tous = get_revision_locataires(id_societe=id_societe)
    alertes = []

    ORDRE_GRAVITE = {'critique': 0, 'urgent': 1, 'info': 2}

    for r in tous:
        if r.get('irl_sans_revision'): continue
        niveau = None
        action = ''

        if r.get('is_commercial'):

            if r.get('etat_commercial') not in ('a_jour', 'sans_clause') and not r.get('commercial_triennale'):
                alertes.append({**r, 'niveau_alerte': 'info' if r.get('etat_commercial') == 'references_a_completer'
                                else 'urgent', 'action_recommandee': r.get('commercial_motif')
                                or 'Indexation du bail commercial à faire ou à vérifier.'})
            continue

        if r.get('garage'):

            dues, refus = r['garage']['a_enregistrer'], r['garage']['refus']
            if dues or refus:
                suite = (f'en attente d’une correction. {refus}' if refus
                         else f"à appliquer depuis le {_date.fromisoformat(dues[0]['date_effet']):%d/%m/%Y}.")
                alertes.append({**r, 'niveau_alerte': 'urgent', 'action_recommandee':
                                f"Révision du garage de {r['identite']} {suite}"})
            continue

        if r.get('garage_a_completer'):
            alertes.append({**r, 'niveau_alerte': 'info', 'action_recommandee':
                            f"Garage de {r['identite']} : renseignez l’indice du contrat dans « Références de la révision du "
                            'garage ».'})
            continue

        motif_irl = '' if r.get('irl_deja_appliquee') else (r.get('irl_motif') or '')

        if r['revision_forclose']:

            niveau = 'critique'
            date_forc  = r.get('premiere_forclusion') or ''
            perte      = r.get('perte_mensuelle_estimee') or 0
            action = (
                f"Révision forclose depuis le {date_forc}. "
                f"Perte estimée : {perte / 100:.2f} €/mois. "
                "Envoyer la demande de révision immédiatement pour limiter les pertes futures."
                + (f" {motif_irl}" if motif_irl else "")
            )

        elif r['revision_en_retard'] and r.get('revision_disponible'):

            niveau = 'urgent'
            action = (
                f"Vous pouvez réviser le loyer depuis le {r.get('derniere_echeance_due') or r.get('prochaine_revision') or ''}. "
                "Le nouveau loyer et la lettre sont déjà pré-calculés — "
                "cliquez pour vérifier puis appliquer."
            )

        elif r['revision_en_retard']:

            niveau = 'urgent'
            jours_retard = r.get('jours_retard_irl') or abs(r['jours_avant_revision'] or 0)

            date_limite_str = ''
            if r.get('jours_retard_irl'):

                date_limite_str = (today - relativedelta(days=r['jours_retard_irl']) + relativedelta(years=1)).isoformat()
            elif r.get('prochaine_revision'):
                try:
                    prochaine = _date.fromisoformat(r['prochaine_revision'])
                    date_limite_str = (prochaine + relativedelta(years=1)).isoformat()
                except (ValueError, TypeError):
                    pass
            action = (
                f"Révision en retard de {jours_retard} jour(s). "
                f"Envoyer la demande de révision avant le {date_limite_str} "
                "pour éviter la forclusion."
                + (f" {motif_irl}" if motif_irl else "")
            )

        elif motif_irl:

            niveau, impact = _niveau_et_impact_references(
                r.get('date_entree_bail'), today, _derniere_revision_enregistree(r))
            action = motif_irl + impact

        elif r['ref_manquante']:

            niveau = 'info'
            action = "Renseigner le trimestre IRL de référence dans la fiche locataire."

        elif r['ref_introuvable']:

            niveau = 'info'
            ref = r.get('trimestre_ref') or '?'
            action = (
                f"Le trimestre {ref} n'existe pas dans la table des indices. "
                "Vérifier la saisie ou importer l'indice."
            )

        elif r.get('revision_disponible'):

            niveau = 'urgent'
            date_dispo = r.get('derniere_echeance_due') or r.get('prochaine_revision') or ''
            action = (
                f"Vous pouvez réviser le loyer depuis le {date_dispo}. "
                "Le nouveau loyer et la lettre sont déjà pré-calculés — "
                "cliquez pour vérifier puis appliquer."
            )

        elif r['jours_avant_revision'] is not None and r['jours_avant_revision'] <= jours_horizon:

            niveau = 'info'
            date_prev = r.get('prochaine_revision') or ''
            action = (
                f"Révision prévue le {date_prev}. "
                "Préparer la notification au locataire."
            )

        if niveau:
            alertes.append({**r, 'niveau_alerte': niveau, 'action_recommandee': action})

    alertes.sort(key=lambda x: ORDRE_GRAVITE.get(x['niveau_alerte'], 99))
    return alertes

def _get_loyer_hc_locataire(id_locataire, date_reference=None):
    """Documentation retirée de la version publique."""
    row = fetchone("SELECT loyer_hc_bail, loyer_hc_indexe FROM locataires "
                   "WHERE id_locataire=?", (id_locataire,))
    if not row:
        return 0
    if date_reference is not None:
        jour = date_reference.isoformat() if hasattr(date_reference, 'isoformat') else str(date_reference)[:10]
        en_vigueur = fetchone(
            "SELECT nouveau_loyer FROM historique_revisions "
            "WHERE id_locataire=? AND substr(date_revision, 1, 10) <= ? "
            "ORDER BY date_revision DESC, id_revision DESC LIMIT 1",
            (id_locataire, jour))
        if en_vigueur:
            return en_vigueur['nouveau_loyer']
        premiere = fetchone(
            "SELECT ancien_loyer FROM historique_revisions WHERE id_locataire=? "
            "ORDER BY date_revision ASC, id_revision ASC LIMIT 1",
            (id_locataire,))
        if premiere:
            return premiere['ancien_loyer']
    indexe = row['loyer_hc_indexe']
    if indexe and indexe > 0:
        return indexe
    return row['loyer_hc_bail']

def calculer_penalite_dg(date_sortie, date_restitution_effective, loyer_hc_bail, edl_conforme=True):
    """
    Art. 22 loi 89-462 : majoration de 10 % du loyer mensuel en principal par
    mois de retard commencé. Délai légal : 1 mois si EDL conforme, 2 mois sinon.

    ``date_sortie`` est la date de REMISE DES CLÉS (point de départ du délai) et
    ``loyer_hc_bail`` l'assiette en centimes (le loyer HC en vigueur à cette
    date, cf. ``_get_loyer_hc_locataire``).

    Décompte : la restitution a ``n`` mois de retard tant qu'elle est antérieure
    ou égale à ``date_remise_cles + (délai + n) mois``. Chaque échéance se
    calcule depuis la remise des clés, jamais depuis une date déjà ramenée en
    fin de mois (qui dériverait : clés 31/01, délai 1 mois → limite 28/02, puis
    28/03 au lieu de 31/03). Exemples (délai 1 mois) : clés 31/01 → restitution
    29/03 et 31/03 = 1 mois de retard, 01/04 = 2 mois ; clés 31/03 → 30/05 et
    31/05 = 1 mois, 01/06 = 2 mois ; restitution le jour exact de la limite =
    aucun retard.

    Non modélisé (à vérifier par le bailleur) : l'exception de l'art. 22
    al. 5 — la majoration n'est pas due lorsque le locataire n'a pas transmis
    l'adresse de son nouveau domicile.
    """
    nb_mois = compter_periodes_retard_dg(date_sortie, date_restitution_effective, edl_conforme)

    return (int(loyer_hc_bail or 0) * nb_mois + 5) // 10

def compter_periodes_retard_dg(date_cles, date_fin, edl_conforme=True):
    """Documentation retirée de la version publique."""
    delai_legal_mois = 1 if edl_conforme else 2
    if date_fin <= date_cles + relativedelta(months=delai_legal_mois):
        return 0
    nb_mois = 0
    while date_cles + relativedelta(months=delai_legal_mois + nb_mois) < date_fin:
        nb_mois += 1
    return nb_mois

SEUIL_TOLERANCE_PAIEMENT = 0

CAP_IRL_PCT = 3.5

CAP_IRL_TEXTE = "Loi Pouvoir d'Achat n° 2022-1158 du 16 août 2022, art. 12"

CAP_IRL_VALIDE_JUSQUAU = "2024-03-31"

def get_cap_irl_info():
    """Documentation retirée de la version publique."""
    from datetime import date as _date
    valide_jusquau = CAP_IRL_VALIDE_JUSQUAU
    try:
        from db.operations import get_parametre
        valeur_param = get_parametre('cap_irl_valide_jusquau', '')
        if valeur_param:
            valide_jusquau = valeur_param
    except Exception:

        pass
    perime = False
    try:
        if valide_jusquau:
            perime = _date.today() > _date.fromisoformat(valide_jusquau[:10])
    except (ValueError, TypeError):
        perime = False
    return {
        'taux': CAP_IRL_PCT,
        'texte': CAP_IRL_TEXTE,
        'valide_jusquau': valide_jusquau,
        'perime': perime,
    }

CLASSES_DPE_GELEES = ('F', 'G')
DPE_GEL_TEXTE = (
    "Art. 159 loi n° 2021-1104 du 22 août 2021 (Climat et Résilience) modifiant "
    "l'art. 17-1 de la loi n° 89-462 : depuis le 24 août 2022, les loyers des "
    "logements classés F ou G au DPE ne peuvent plus être augmentés (gel des "
    "loyers des passoires thermiques en métropole)."
)

def _normaliser_classe_dpe(dpe_classe):
    """Documentation retirée de la version publique."""
    if not dpe_classe:
        return ''
    return str(dpe_classe).strip().upper()[:1]

def revision_bloquee_dpe(dpe_classe, variation_pct, is_commercial=False):
    """Documentation retirée de la version publique."""
    if is_commercial:
        return False
    if variation_pct is None:
        return False
    try:
        if float(variation_pct) <= 0:
            return False
    except (TypeError, ValueError):
        return False
    return _normaliser_classe_dpe(dpe_classe) in CLASSES_DPE_GELEES

def calculer_solde_comptable(total_appele, total_encaisse):
    """Documentation retirée de la version publique."""
    return int(total_appele or 0) - int(total_encaisse or 0)

def base_solde_non_ecretee(flux):
    """Documentation retirée de la version publique."""
    def _champ(cle):
        try:
            valeur = flux[cle]
        except (KeyError, IndexError, TypeError):
            valeur = None
        return int(valeur or 0)
    return appel_propre_flux(flux) + _champ('report_mois_precedent')

def recalculer_solde_report(id_locataire, conn=None):
    """Documentation retirée de la version publique."""
    sql = (
        "UPDATE locataires SET solde_report = COALESCE(solde_ouverture, 0) + "
        "COALESCE((SELECT SUM(" + sql_appel_propre('f') + " - COALESCE(f.total_encaisse_reel, 0)) "
        "FROM flux_financiers f WHERE f.id_locataire = locataires.id_locataire AND "
        + sql_flux_du_compte('f', 'locataires') + "), 0) "
        "WHERE id_locataire = ?"
    )
    if conn is not None:
        conn.execute(sql, (id_locataire,))
    else:
        execute(sql, (id_locataire,))

def get_flux_locataire_mois(id_locataire, mois):
    """Documentation retirée de la version publique."""
    if not id_locataire or not mois:
        return None
    return fetchone(
        "SELECT * FROM flux_financiers "
        "WHERE id_locataire = ? AND mois_facturation = ? AND archive = 0 "
        "ORDER BY id_transaction LIMIT 1",
        (id_locataire, mois))

def calculer_solde_chaine_independant(id_locataire, avant_mois=None, conn=None):
    """Documentation retirée de la version publique."""
    if not id_locataire:
        return None
    filtre_mois = "AND f.mois_facturation < ? " if avant_mois else ""

    sql = (
        "SELECT l.mois_reprise AS mois_reprise, COALESCE(l.solde_ouverture, 0) + COALESCE((SELECT "
        "SUM(" + sql_appel_propre('f') + " "
        "- COALESCE(f.total_encaisse_reel, 0)) FROM flux_financiers f "
        "WHERE f.id_locataire = l.id_locataire AND " + sql_flux_du_compte('f', 'l') + " "
        + filtre_mois +
        "), 0) AS solde_net FROM locataires l WHERE l.id_locataire = ?"
    )
    params = (avant_mois, id_locataire) if avant_mois else (id_locataire,)
    if conn is not None:
        row = conn.execute(sql, params).fetchone()
    else:
        row = fetchone(sql, params)
    if row is None:
        return None
    if avant_mois and row['mois_reprise'] and avant_mois < row['mois_reprise']:
        return None
    return int(row['solde_net'] or 0)

TYPE_ACTION_RECALAGE_CHAINE = 'recalage_chaine'
_STATUTS_NON_TOUCHES = ('Annulé', 'Encaissé')
_LIBELLE_ORIGINE_OUVERTURE = "solde d'ouverture"

def _valeur_comparable(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None:
        return 0
    if isinstance(valeur, float) and valeur.is_integer():
        return int(valeur)
    return valeur

def _statut_du_cache(stocke, base, encaisse):
    """Documentation retirée de la version publique."""
    calcule = determiner_statut_paiement(base, encaisse)
    if stocke in _STATUTS_NON_TOUCHES or (stocke == 'En attente' and calcule == 'Impayé'):
        return stocke
    return calcule

def _plan_cache_chaine(conn, id_locataire):
    """Documentation retirée de la version publique."""
    ouverture = conn.execute("SELECT solde_ouverture FROM locataires WHERE id_locataire = ?",
                             (id_locataire,)).fetchone()
    if ouverture is None:
        return None

    lignes = conn.execute(
        "SELECT f.* FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
        "WHERE f.id_locataire = ? AND " + sql_flux_du_compte('f', 'l') + " "

        "AND f.mois_facturation IS NOT NULL "
        "ORDER BY f.mois_facturation, f.id_transaction", (id_locataire,)).fetchall()
    plan = []
    report = int(ouverture['solde_ouverture'] or 0)
    origine = _LIBELLE_ORIGINE_OUVERTURE
    cumul_du_mois = 0
    mois_en_cours = None
    for ligne in lignes:
        mois = ligne['mois_facturation'] or ''
        if mois_en_cours is not None and mois != mois_en_cours:
            report += cumul_du_mois
            cumul_du_mois = 0
            origine = mois_en_cours
        mois_en_cours = mois
        appel = appel_propre_flux(ligne)
        encaisse = int(ligne['total_encaisse_reel'] or 0)
        base = appel + report
        stocke = ligne['statut_paiement']
        statut = _statut_du_cache(stocke, base, encaisse)
        avant = {'report': _valeur_comparable(ligne['report_mois_precedent']),
                 'total': _valeur_comparable(ligne['total_appele']),
                 'solde': _valeur_comparable(ligne['solde_comptable']),
                 'statut': stocke, 'notes': ligne['notes_paiement'] or ''}
        apres = {'report': report, 'total': max(0, base), 'solde': base - encaisse, 'statut': statut,

                 'notes': _notes_apres_report(avant['notes'], report, origine)}
        plan.append({'id_transaction': ligne['id_transaction'], 'mois': mois,

                     'rapproche': int(ligne['rapproche'] or 0) if 'rapproche' in ligne.keys() else 0,
                     'avant': avant, 'apres': apres,

                     'change': avant != apres,
                     'perime': {k: v for k, v in avant.items() if k != 'notes'}
                               != {k: v for k, v in apres.items() if k != 'notes'}})
        cumul_du_mois += appel - encaisse
    return plan

def flux_a_recaler(conn, id_locataire):
    """Documentation retirée de la version publique."""
    plan = _plan_cache_chaine(conn, id_locataire) if id_locataire else None
    return [p['id_transaction'] for p in (plan or []) if p['perime']]

def rapport_chaine(conn, id_locataire):
    """Documentation retirée de la version publique."""
    def plan_de(c):
        return _plan_cache_chaine(c, id_locataire) if id_locataire else None
    if conn is None:
        with get_db_context() as c:
            plan = plan_de(c)
    else:
        plan = plan_de(conn)
    return {p['id_transaction']: {**p['apres'], 'change': p['perime']} for p in (plan or [])}

def _recaler_chaine(conn, id_locataire, cause):
    """Documentation retirée de la version publique."""
    plan = _plan_cache_chaine(conn, id_locataire) if id_locataire else None
    if plan is None:
        return []
    reecrits = [p for p in plan if p['change']]
    for p in reecrits:
        avant, apres = p['avant'], p['apres']
        conn.execute(
            "UPDATE flux_financiers SET report_mois_precedent = ?, total_appele = ?, solde_comptable = ?, "
            "statut_paiement = ?, notes_paiement = ? WHERE id_transaction = ?",
            (apres['report'], apres['total'], apres['solde'], apres['statut'], apres['notes'],
             p['id_transaction']))
        rapproche = (" Mois rapproché : seul le cache change (encaissé, date et ligne bancaire inchangés)."
                     if p['rapproche'] else "")

        note_change = avant['notes'] != apres['notes']
        seule_note = " Seule la mention de report (notes_paiement) est mise à la forme unique." if not p['perime'] else ""
        notes_avant = f", notes_paiement={avant['notes']}" if note_change else ""
        notes_apres = f", notes_paiement={apres['notes']}" if note_change else ""
        conn.execute(
            "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, "
            "detail_apres) VALUES (?, ?, ?, ?, ?, ?)",
            (TYPE_ACTION_RECALAGE_CHAINE, 'flux_financiers', str(p['id_transaction']),
             f"Cache du flux {p['id_transaction']} ({p['mois']}) recalé : {cause}.{seule_note}{rapproche}",
             f"report_mois_precedent={avant['report']}, total_appele={avant['total']}, "
             f"solde_comptable={avant['solde']}, statut_paiement={avant['statut']}{notes_avant}",
             f"report_mois_precedent={apres['report']}, total_appele={apres['total']}, "
             f"solde_comptable={apres['solde']}, statut_paiement={apres['statut']}{notes_apres}"))
    recalculer_solde_report(id_locataire, conn=conn)
    return reecrits

def recaler_chaine_locataire(id_locataire, conn, *, cause):
    """Documentation retirée de la version publique."""
    return len(_recaler_chaine(conn, id_locataire, cause))

def _recaler_flux_seul(conn, id_transaction):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if ligne is None:
        return
    base = base_fraiche_flux(conn, ligne)
    encaisse = int(ligne['total_encaisse_reel'] or 0)
    conn.execute("UPDATE flux_financiers SET total_appele = ?, solde_comptable = ?, statut_paiement = ? "
                 "WHERE id_transaction = ?",
                 (max(0, base), base - encaisse, _statut_du_cache(ligne['statut_paiement'], base, encaisse),
                  id_transaction))

def _recaler_chaine_du_flux(conn, id_transaction, cause):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT id_locataire FROM flux_financiers WHERE id_transaction = ?",
                         (id_transaction,)).fetchone()
    id_locataire = ligne['id_locataire'] if ligne else None
    plan = _plan_cache_chaine(conn, id_locataire) if id_locataire else None
    if plan is not None:
        recaler_chaine_locataire(id_locataire, conn, cause=cause)

    hors_compte = plan is not None and bool(reprise_du_locataire(id_locataire, conn))
    if (plan is None or id_transaction not in {p['id_transaction'] for p in plan}) and not hors_compte:

        if conn.execute("SELECT 1 FROM flux_financiers f WHERE f.id_transaction = ? AND " + sql_flux_vivant('f'),
                        (id_transaction,)).fetchone():
            _recaler_flux_seul(conn, id_transaction)
    return conn.execute("SELECT statut_paiement FROM flux_financiers WHERE id_transaction = ?",
                        (id_transaction,)).fetchone()['statut_paiement']

def report_frais_flux(flux, conn=None):
    """Documentation retirée de la version publique."""
    id_locataire = flux['id_locataire']
    mois = flux['mois_facturation'] or ''
    report = None
    if id_locataire and mois:
        report = calculer_solde_chaine_independant(id_locataire, avant_mois=mois, conn=conn)
    elif id_locataire:
        ligne = (conn.execute("SELECT solde_ouverture FROM locataires WHERE id_locataire = ?", (id_locataire,))
                 .fetchone() if conn is not None else
                 fetchone("SELECT solde_ouverture FROM locataires WHERE id_locataire = ?", (id_locataire,)))
        report = int(ligne['solde_ouverture'] or 0) if ligne else None
    if report is None:
        report = int(flux['report_mois_precedent'] or 0)
    return report

def base_fraiche_flux(conn, flux):
    """Documentation retirée de la version publique."""
    return appel_propre_flux(flux) + report_frais_flux(flux, conn)

def qualifier_document_paiement(total_appele, total_encaisse):
    """Documentation retirée de la version publique."""
    total_appele = int(total_appele or 0)
    total_encaisse = int(total_encaisse or 0)
    solde = calculer_solde_comptable(total_appele, total_encaisse)

    if total_encaisse <= 0:
        code = "aucun"
        libelle = "Aucun document"
        titre = "AUCUN DOCUMENT A EMETTRE"
    elif solde <= 0:
        code = "quittance"
        libelle = "Quittance"
        titre = "QUITTANCE DE LOYER"
    else:
        code = "recu_partiel"
        libelle = "Reçu de paiement partiel"
        titre = "REÇU DE PAIEMENT PARTIEL"

    return {
        "code": code,
        "libelle": libelle,
        "titre": titre,
        "est_quittance": code == "quittance",
        "est_recu_partiel": code == "recu_partiel",
        "solde": solde,
        "surplus": abs(solde) if code == "quittance" and solde < 0 else 0,
    }

def calculer_nouveau_loyer_irl(loyer_base_centimes, indice_ref, indice_dernier):
    """Documentation retirée de la version publique."""
    from db.revision_irl import calcul_ratio
    montant, taux, cap = calcul_ratio(loyer_base_centimes, indice_ref, indice_dernier)
    if not loyer_base_centimes or indice_ref == indice_dernier:
        return None, None, False
    return montant, taux, cap

def _calculer_nouveau_loyer_commercial_legacy(loyer_base_centimes, indice_ref, indice_dernier):
    """Documentation retirée de la version publique."""
    if not indice_ref or not indice_dernier or not loyer_base_centimes:
        return None, None, False
    try:
        indice_ref_f     = float(indice_ref)
        indice_dernier_f = float(indice_dernier)
        if indice_ref_f <= 0:
            return None, None, False
        if indice_ref_f == indice_dernier_f:
            return None, None, False
        nouveau_loyer = int(round(float(loyer_base_centimes) * indice_dernier_f / indice_ref_f))
        variation_pct = round((indice_dernier_f / indice_ref_f - 1) * 100, 2)
        plafonne = False
        if variation_pct > CAP_IRL_PCT:
            nouveau_loyer = int(round(float(loyer_base_centimes) * (1 + CAP_IRL_PCT / 100)))
            variation_pct = CAP_IRL_PCT
            plafonne = True
        return nouveau_loyer, variation_pct, plafonne
    except (ZeroDivisionError, ValueError, TypeError, OverflowError):
        return None, None, False

def determiner_statut_paiement(total_appele, total_encaisse):
    """Documentation retirée de la version publique."""
    ecart = calculer_solde_comptable(total_appele, total_encaisse)
    if ecart == 0:
        return 'Soldé'
    elif ecart < 0:
        return 'Trop-perçu'
    elif total_encaisse == 0:
        return 'Impayé'
    else:
        return 'Partiel'

_CHAMP_ABSENT = object()

def statut_affiche_flux(flux):
    """Documentation retirée de la version publique."""
    def _champ(cle):
        try:
            return flux[cle]
        except (KeyError, IndexError, TypeError):
            return _CHAMP_ABSENT
    statut = _champ('statut_paiement')
    statut = '' if statut is _CHAMP_ABSENT or statut is None else statut
    total_appele = _champ('total_appele')
    total_encaisse = _champ('total_encaisse_reel')
    if (statut == 'Soldé' and total_appele is not _CHAMP_ABSENT
            and total_encaisse is not _CHAMP_ABSENT
            and calculer_solde_comptable(total_appele, total_encaisse) > 0):
        return 'Partiel'
    return statut

def sql_statut_affiche_flux(alias='f'):
    """Documentation retirée de la version publique."""
    return (
        f"(CASE WHEN {alias}.statut_paiement = 'Soldé' "
        f"AND COALESCE({alias}.total_appele, 0) - COALESCE({alias}.total_encaisse_reel, 0) > 0 "
        f"THEN 'Partiel' ELSE {alias}.statut_paiement END)"
    )

SEUIL_ABANDON_CREANCE_CENTIMES = 100

_EXIGIBILITES_CONNUES = (None, 'encaissements', 'debits')
MSG_REMISE_FLUX_TAXE = ("Ce loyer porte sa TVA (flux taxé) : la remise de centimes n'est pas encore prise en charge "
                        "pour ce cas. Enregistrez le paiement du reste (« Détail paiements ») ou relancez le "
                        "locataire (menu Relances).")
MSG_REMISE_EXIGIBILITE_INCONNUE = ("Exigibilité de la TVA inconnue pour cette société : la remise est refusée. "
                                   "Choisissez l'exigibilité dans la fiche de la société, puis recommencez.")
MSG_REMISE_FLUX_INCOMPLET = "Remise refusée : la ligne du flux est incomplète (TVA appelée inconnue)."

MSG_REMISE_BIEN_TAXE = ("Ce bien est soumis à la TVA : la remise de centimes n'est pas encore possible pour son loyer. "
                        "Enregistrez le paiement du reste (« Détail paiements ») ou relancez le locataire (menu Relances).")
MSG_REMISE_TVA_A_RENSEIGNER = "Renseignez d'abord la nature du loyer (TVA) sur la fiche du bien."
MSG_REMISE_SANS_BIEN = ("Remise refusée : ce locataire n'est rattaché à aucun bien ; rattachez-le à un bien "
                        "d'abord.")
MSG_REMISE_AVANT_REPRISE = ("Ce mois est antérieur au point de reprise : son reste est compris dans le solde "
                            "d'ouverture. Corrigez le solde d'ouverture dans la fiche du locataire.")

class RefusAbandonCreance(ValueError):
    """Documentation retirée de la version publique."""

class ResultatAbandonCreance:
    """Documentation retirée de la version publique."""

    def __init__(self, montant, mois_modifies, reste_apres, origine_reste=None, date_remise=None, compte=None):
        self.montant = montant
        self.mois_modifies = mois_modifies
        self.reste_apres = reste_apres
        self.origine_reste = origine_reste
        self.date_remise = date_remise
        self.compte = compte

    def __int__(self):
        return self.montant

def _centimes_flux(flux, cle):
    return int(flux.get(cle) or 0)

def _restes_abandon(flux):
    """Documentation retirée de la version publique."""
    encaisse = _centimes_flux(flux, 'total_encaisse_reel')
    reste = calculer_solde_comptable(base_solde_non_ecretee(flux), encaisse)
    propre = appel_propre_flux(flux)
    return reste, max(0, min(reste, propre - encaisse))

def _mois_origine_du_reste(flux, precedents):
    """Documentation retirée de la version publique."""
    courant = flux
    nomme = None
    for precedent in precedents:
        reste_precedent, propre_precedent = _restes_abandon(precedent)
        if _centimes_flux(courant, 'report_mois_precedent') != reste_precedent:
            break
        nomme = precedent.get('mois_facturation')
        if propre_precedent > 0:
            break
        courant = precedent
    return nomme

def _note_report(report, mois_precedent):
    if report == 0:
        return ''
    nature = 'trop-perçu' if report < 0 else 'impayé'
    return f"Report {nature} {report / 100:+.2f} € du {mois_precedent}"

_MENTION_REPORT = re.compile(
    r"Report (?:(?:trop-perçu|impayé) [+-]\d+\.\d{2} € du (?:\d{4}-\d{2}|solde d'ouverture)"
    r"|(?:d'ouverture )?[+-]\d+\.\d{2} €)")

def _notes_apres_report(notes, report, mois_precedent):
    """Documentation retirée de la version publique."""
    notes = notes or ''
    segments = notes.split('|')
    gardes = [s for s in segments if not _MENTION_REPORT.fullmatch(s.strip())]
    sans = notes
    if len(gardes) != len(segments):

        sans = '|'.join(gardes)
        if _MENTION_REPORT.fullmatch(segments[0].strip()):
            sans = sans.lstrip()
        if _MENTION_REPORT.fullmatch(segments[-1].strip()):
            sans = sans.rstrip()
    mention = _note_report(report, mois_precedent)
    if sans == notes and not mention:
        return notes
    base = sans.rstrip() if mention else sans
    if base and mention:
        return f"{base} | {mention}"
    return base or mention

def _refus_abandon_trop_percu(flux, montant, suivants, report):
    """Documentation retirée de la version publique."""
    solde = appel_propre_flux(flux) - montant + report - _centimes_flux(flux, 'total_encaisse_reel')
    for suivant in suivants:
        solde = appel_propre_flux(suivant) + solde - _centimes_flux(suivant, 'total_encaisse_reel')
        if solde < 0:
            mois = suivant.get('mois_facturation') or ''
            return (
                f"Ce reste a été réglé avec le paiement de {mois} : l'abandonner ici "
                f"créerait un trop-perçu sur {mois}. Vérifiez ce paiement (bouton "
                f"« Détail paiements » de la ligne de {mois}) ; si le reste est bien "
                "couvert, il n'y a plus rien à abandonner."
            )
    return None

def _evaluer_abandon(flux, precedents=(), suivants=(), attendu=None, avant_reprise=None):
    """Documentation retirée de la version publique."""
    if int(flux.get('archive') or 0):
        return 0, "Ce flux est archivé : aucune remise possible."

    if attendu is not None:
        flux = {**flux, 'report_mois_precedent': attendu}
    reste, reste_propre = _restes_abandon(flux)
    if reste <= 0:
        return reste, "Aucun reste dû sur ce flux : aucune remise à accorder."
    deja = remise_flux(flux)
    if deja > 0:
        return reste, (
            f"Une remise de {deja / 100:.2f} € a déjà été accordée sur ce mois le {_date_fr(flux.get('date_remise'))} : "
            "enregistrez le paiement du reste (« Détail paiements ») ou cliquez sur « Annuler la remise » de la "
            "ligne pour la refaire."
        )
    if reste > SEUIL_ABANDON_CREANCE_CENTIMES:
        return reste, (
            f"Le reste dû ({reste / 100:.2f} €) dépasse 1,00 € : la remise "
            "est réservée aux restes d'un euro au plus. Relancez le locataire "
            "(menu Relances) ou enregistrez le paiement du reste "
            "(bouton « Détail paiements » de la ligne)."
        )
    if int(flux.get('rapproche') or 0) == 1:
        return reste, (
            "Ce flux est rapproché bancairement et donc verrouillé. Cliquez d'abord "
            "sur « Annuler le rapprochement » de la ligne, puis accordez la remise."
        )
    if avant_reprise:
        return reste, MSG_REMISE_AVANT_REPRISE
    if reste_propre <= 0:
        origine = _mois_origine_du_reste(flux, precedents)
        if origine:
            return reste, (
                f"Ce reste ({reste / 100:.2f} €) vient du mois {origine} : la part de ce "
                f"mois est payée, il n'est que reporté ici. Accordez la remise sur la ligne "
                f"de {origine} (« Solder par une remise ») : le report de ce "
                "mois sera corrigé en même temps."
            )
        return reste, (
            f"Ce reste ({reste / 100:.2f} €) vient du solde d'ouverture du locataire : la "
            "part de ce mois est payée. Corrigez le solde d'ouverture dans la fiche du "
            "locataire."
        )
    if _centimes_flux(flux, 'loyer_hc_appele') < reste_propre:
        return reste_propre, (
            "Le loyer appelé de ce flux est inférieur au reste : corrigez le flux "
            "avec « Modifier » plutôt que d'accorder une remise."
        )
    report = _centimes_flux(flux, 'report_mois_precedent')
    refus = _refus_abandon_trop_percu(flux, reste_propre, suivants, report)
    if refus:
        return reste_propre, refus
    return reste_propre, None

def evaluer_abandon_reste_flux(flux, precedents=(), suivants=(), attendu=None, avant_reprise=None):
    """Documentation retirée de la version publique."""
    return _evaluer_abandon(flux, precedents, suivants, attendu, avant_reprise)

def chaine_flux_locataire(conn, flux):
    """Documentation retirée de la version publique."""
    def lire(sql, parametres):
        if conn is None:
            return fetchall(sql, parametres)
        return [dict(r) for r in conn.execute(sql, parametres).fetchall()]

    id_locataire = flux.get('id_locataire')
    mois = flux.get('mois_facturation') or ''
    precedents = lire(
        "SELECT * FROM flux_financiers WHERE id_locataire = ? AND archive = 0 "
        "AND mois_facturation < ? ORDER BY mois_facturation DESC, id_transaction DESC",
        (id_locataire, mois))
    suivants = lire(
        "SELECT * FROM flux_financiers WHERE id_locataire = ? AND archive = 0 "
        "AND mois_facturation > ? ORDER BY mois_facturation, id_transaction",
        (id_locataire, mois))
    attendu = report_frais_flux(flux, conn)

    frais = rapport_chaine(conn, id_locataire)
    for voisin in (*precedents, *suivants):
        if voisin['id_transaction'] in frais:
            voisin['report_mois_precedent'] = frais[voisin['id_transaction']]['report']
            voisin['total_appele'] = frais[voisin['id_transaction']]['total']
            voisin['solde_comptable'] = frais[voisin['id_transaction']]['solde']
    return precedents, suivants, attendu

def ventiler_remise(flux, montant, exigibilite=None):
    """Documentation retirée de la version publique."""
    if exigibilite not in _EXIGIBILITES_CONNUES:
        raise RefusAbandonCreance(MSG_REMISE_EXIGIBILITE_INCONNUE)
    try:
        taxe_portee = int(flux['tva_appelee'] or 0)
    except (KeyError, IndexError, TypeError):

        raise RefusAbandonCreance(MSG_REMISE_FLUX_INCOMPLET)
    if taxe_portee != 0:
        raise RefusAbandonCreance(MSG_REMISE_FLUX_TAXE)
    return int(montant), 0

def _jour_du_geste(aujourdhui=None):
    """Documentation retirée de la version publique."""
    if aujourdhui is None:
        from db.revision_irl import aujourdhui as _horloge
        return _horloge().isoformat()
    if isinstance(aujourdhui, (date, datetime)):
        return aujourdhui.isoformat()[:10]
    return str(aujourdhui)[:10]

def _refus_tva_du_bien_remise(conn, id_transaction, societe):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_lmnp import regime_carte_tva
    if regime_carte_tva(societe, conn) is None:
        return None
    from db.fiscal.tva_etat_bien import ETAT_HORS_CHAMP, ETAT_TAXE, etats_tva_biens
    id_societe = societe['id_societe']
    ligne = conn.execute("SELECT l.id_bien_affecte FROM flux_financiers f JOIN locataires l "
                         "ON l.id_locataire = f.id_locataire WHERE f.id_transaction = ?", (id_transaction,)).fetchone()
    id_bien = ligne[0] if ligne else None
    etat = next((e['etat'] for e in etats_tva_biens(conn, id_societe, frozenset({id_bien})) if e['id_bien'] == id_bien),
                None)
    if etat == ETAT_HORS_CHAMP:
        return None
    return MSG_REMISE_BIEN_TAXE if etat == ETAT_TAXE else MSG_REMISE_TVA_A_RENSEIGNER

def _societe_du_flux(conn, id_transaction):
    """Documentation retirée de la version publique."""
    return conn.execute(
        "SELECT s.* FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
        "JOIN biens b ON b.id_bien = l.id_bien_affecte JOIN societes s ON s.id_societe = b.id_societe "
        "WHERE f.id_transaction = ?", (id_transaction,)).fetchone()

def compte_remise_de_la_societe(societe):
    """Documentation retirée de la version publique."""
    if societe is None:
        return None
    from db.fiscal_preparation import regime_effectif
    from db.registre_cpt import plan_pour_entite
    plan = plan_pour_entite(societe['id_societe'], regime_effectif(societe), societe['forme_juridique'] or '')
    if not plan:
        return None
    return next((compte.numero for compte in plan if compte.pcg == '7096'), None)

def _texte_compte_remise(compte, parentheses=True):
    """Documentation retirée de la version publique."""
    texte = f"compte {compte}" if compte else "sans compte : pas de comptabilité en partie double"
    return f"({texte})" if parentheses else texte

def _refus_exercice_clos_remise(conn, societe, jour):
    """Documentation retirée de la version publique."""
    from db.garde_exercice_clos import exercice_clos_contient
    if societe is not None and exercice_clos_contient(conn, societe['id_societe'], jour):
        return (f"L'exercice qui contient le {_date_fr(jour)} est clos : la remise se fait à une date de "
                "l'exercice en cours.")
    return None

_COLONNES_JOURNAL_REMISE = ('loyer_hc_appele', 'remise_base', 'remise_taxe', 'date_remise', 'total_appele',
                            'total_encaisse_reel', 'solde_comptable')

def _etat_remise_journal(flux):
    """Documentation retirée de la version publique."""
    etat = {cle: flux.get(cle) for cle in _COLONNES_JOURNAL_REMISE}
    etat['remise_base'] = int(etat['remise_base'] or 0)
    etat['remise_taxe'] = int(etat['remise_taxe'] or 0)
    return etat

def _detail_remise_journal(flux, avant_apres):
    """Documentation retirée de la version publique."""
    return ', '.join(f"{cle}={'' if avant_apres[cle] is None else avant_apres[cle]}"
                     for cle in _COLONNES_JOURNAL_REMISE)

def abandonner_reste_flux(id_transaction, aujourdhui=None):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?",
                           (id_transaction,)).fetchone()
        if not row:
            raise RefusAbandonCreance("Flux introuvable.")
        flux = dict(row)
        precedents, suivants, attendu = chaine_flux_locataire(conn, flux)
        reprise = reprise_du_locataire(flux.get('id_locataire'), conn)
        avant_reprise = reprise if mois_avant_reprise(flux.get('mois_facturation'), reprise) else None
        montant, refus = _evaluer_abandon(flux, precedents, suivants, attendu, avant_reprise)
        if refus:
            raise RefusAbandonCreance(refus)
        base_remise, taxe_remise = ventiler_remise(flux, montant, exigibilite=None)
        societe = _societe_du_flux(conn, id_transaction)
        if societe is None:

            raise RefusAbandonCreance(MSG_REMISE_SANS_BIEN)

        refus = _refus_tva_du_bien_remise(conn, id_transaction, societe)
        if refus:
            raise RefusAbandonCreance(refus)
        jour = _jour_du_geste(aujourdhui)
        refus = _refus_exercice_clos_remise(conn, societe, jour)
        if refus:
            raise RefusAbandonCreance(refus)
        compte = compte_remise_de_la_societe(societe)

        encaisse = int(flux.get('total_encaisse_reel') or 0)
        base_apres = appel_propre_flux(flux) - montant + attendu
        avant = _etat_remise_journal(flux)
        apres = {**avant, 'remise_base': base_remise, 'remise_taxe': taxe_remise, 'date_remise': jour,
                 'total_appele': max(0, base_apres), 'total_encaisse_reel': encaisse,
                 'solde_comptable': calculer_solde_comptable(base_apres, encaisse)}
        note = f"Remise accordée {montant / 100:.2f} € le {_date_fr(jour)} {_texte_compte_remise(compte)}"
        notes = (flux.get('notes_paiement') or '').strip()
        notes = f"{notes} | {note}" if notes else note
        conn.execute(
            "UPDATE flux_financiers SET remise_base = ?, remise_taxe = ?, date_remise = ?, notes_paiement = ? "
            "WHERE id_transaction = ?",
            (base_remise, taxe_remise, jour, notes, id_transaction))
        conn.execute(
            "INSERT INTO journal_audit (type_action, entite_type, entite_id, "
            "description, detail_avant, detail_apres) VALUES (?, ?, ?, ?, ?, ?)",
            ('remise_loyer', 'flux_financiers', str(id_transaction),
             f"Remise de {montant / 100:.2f} € accordée le {_date_fr(jour)} sur le flux {id_transaction} "
             f"({flux.get('mois_facturation') or ''}) {_texte_compte_remise(compte)} : "
             "loyer appelé inchangé, aucun encaissement enregistré",
             _detail_remise_journal(flux, avant), _detail_remise_journal(flux, apres)))
        reecrits = _recaler_chaine(
            conn, flux.get('id_locataire'),
            f"remise de {montant / 100:.2f} € accordée sur le flux {id_transaction} "
            f"({flux.get('mois_facturation') or ''})")
    reste_apres = calculer_solde_comptable(base_apres, encaisse)
    origine = (_mois_origine_du_reste({**flux, 'report_mois_precedent': attendu}, precedents)
              if reste_apres > 0 else None)
    return ResultatAbandonCreance(
        montant, [p['mois'] for p in reecrits if p['id_transaction'] != id_transaction],
        reste_apres, origine, date_remise=jour, compte=compte)

def annuler_remise_flux(id_transaction, montant_attendu, date_attendue, aujourdhui=None):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?",
                           (id_transaction,)).fetchone()
        if not row:
            raise RefusAbandonCreance("Flux introuvable.")
        flux = dict(row)
        remise = remise_flux(flux)
        if int(flux.get('archive') or 0):
            raise RefusAbandonCreance("Ce flux est archivé : aucune remise à annuler.")
        if remise <= 0 or remise != int(montant_attendu or 0) or str(flux.get('date_remise') or '') != str(date_attendue or ''):
            raise RefusAbandonCreance(
                "La remise affichée n'est plus celle de ce flux (page périmée) : rechargez la page, puis recommencez.")
        if int(flux.get('rapproche') or 0) == 1:
            raise RefusAbandonCreance(
                "Ce flux est rapproché bancairement et donc verrouillé. Cliquez d'abord sur « Annuler le "
                "rapprochement » de la ligne, puis annulez la remise.")
        reprise = reprise_du_locataire(flux.get('id_locataire'), conn)
        if mois_avant_reprise(flux.get('mois_facturation'), reprise):
            raise RefusAbandonCreance(MSG_REMISE_AVANT_REPRISE)
        societe = _societe_du_flux(conn, id_transaction)
        if societe is not None:
            from db.garde_exercice_clos import exercice_clos_contient
            if exercice_clos_contient(conn, societe['id_societe'], str(flux['date_remise'])[:10]):
                raise RefusAbandonCreance(
                    f"La remise du {_date_fr(flux['date_remise'])} appartient à un exercice clos : elle se corrige "
                    "par une écriture dans l'exercice en cours.")
        jour = _jour_du_geste(aujourdhui)
        avant = _etat_remise_journal(flux)
        apres = {**avant, 'remise_base': 0, 'remise_taxe': 0, 'date_remise': None}
        note = f"Remise de {remise / 100:.2f} € du {_date_fr(flux['date_remise'])} annulée le {_date_fr(jour)}"
        notes = (flux.get('notes_paiement') or '').strip()
        notes = f"{notes} | {note}" if notes else note
        conn.execute(
            "UPDATE flux_financiers SET remise_base = 0, remise_taxe = 0, date_remise = NULL, notes_paiement = ? "
            "WHERE id_transaction = ?", (notes, id_transaction))
        conn.execute(
            "INSERT INTO journal_audit (type_action, entite_type, entite_id, "
            "description, detail_avant, detail_apres) VALUES (?, ?, ?, ?, ?, ?)",
            ('remise_loyer_annulee', 'flux_financiers', str(id_transaction),
             f"Remise de {remise / 100:.2f} € du {_date_fr(flux['date_remise'])} annulée le {_date_fr(jour)} sur le "
             f"flux {id_transaction} ({flux.get('mois_facturation') or ''})",
             _detail_remise_journal(flux, avant), _detail_remise_journal(flux, apres)))
        _recaler_chaine(
            conn, flux.get('id_locataire'),
            f"annulation de la remise de {remise / 100:.2f} € du flux {id_transaction} "
            f"({flux.get('mois_facturation') or ''})")
    return remise

class RefusRecalageReport(ValueError):
    """Documentation retirée de la version publique."""

class ChaineDejaAJour(RefusRecalageReport):
    """Documentation retirée de la version publique."""

class ResultatRecalageReport:
    """Documentation retirée de la version publique."""

    def __init__(self, mois_modifies, report_avant=None, report_apres=None):
        self.mois_modifies = mois_modifies
        self.report_avant = report_avant
        self.report_apres = report_apres

def recaler_report_flux(id_transaction):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?",
                           (id_transaction,)).fetchone()
        if not row:
            raise RefusRecalageReport("Flux introuvable.")
        flux = dict(row)
        if int(flux.get('archive') or 0):
            raise RefusRecalageReport("Ce flux est archivé : aucun recalage possible.")
        if not flux_a_recaler(conn, flux.get('id_locataire')):
            raise ChaineDejaAJour(
                "La chaîne de ce locataire est déjà à jour : rien à recaler.")
        reecrits = _recaler_chaine(conn, flux['id_locataire'], "bouton « Recaler la chaîne »")
    celui_ci = next((p for p in reecrits if p['id_transaction'] == id_transaction), None)
    return ResultatRecalageReport(
        [p['mois'] for p in reecrits],
        celui_ci['avant']['report'] if celui_ci else None,
        celui_ci['apres']['report'] if celui_ci else None)

def get_indices_irl():
    """Documentation retirée de la version publique."""
    return fetchall(
        "SELECT * FROM indices_irl ORDER BY annee DESC, trimestre DESC"
    )

def get_indices_ilc_ilat(type_indice=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        if type_indice:
            rows = conn.execute(
                "SELECT * FROM indices_ilc_ilat WHERE type_indice = ? ORDER BY annee DESC, trimestre DESC",
                (type_indice,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM indices_ilc_ilat ORDER BY type_indice, annee DESC, trimestre DESC"
            ).fetchall()
        return [dict(r) for r in rows]

def get_indice_ilc_ilat_par_cle(cle):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        row = conn.execute("SELECT * FROM indices_ilc_ilat WHERE cle = ?", (cle,)).fetchone()
        return dict(row) if row else None

def get_dernier_indice_ilc_ilat(type_indice='ILC'):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        row = conn.execute(
            "SELECT * FROM indices_ilc_ilat WHERE type_indice = ? ORDER BY annee DESC, trimestre DESC LIMIT 1",
            (type_indice,)
        ).fetchone()
        return dict(row) if row else None

def ajouter_indice_ilc_ilat(type_indice, trimestre, annee, valeur, variation=0):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        cle = f"{type_indice}-T{trimestre}-{annee}"
        conn.execute("""
            INSERT OR REPLACE INTO indices_ilc_ilat (type_indice, trimestre, annee, valeur, variation, cle)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (type_indice, trimestre, int(annee), float(valeur), float(variation), cle))
        return cle

def supprimer_indice_ilc_ilat(id_indice):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("DELETE FROM indices_ilc_ilat WHERE id_indice = ?", (id_indice,))

def save_indice_irl(trimestre, annee, valeur, variation=0.0, type_indice='IRL'):
    """Documentation retirée de la version publique."""
    cle = f"{type_indice}-{trimestre}-{annee}"
    execute(
        "INSERT OR REPLACE INTO indices_irl VALUES (?,?,?,?,?,?)",
        (cle, type_indice, trimestre, int(annee), float(valeur), float(variation))
    )

def calculer_variation_indice_irl(trimestre, annee, valeur, indices_existants=None):
    """Documentation retirée de la version publique."""
    trim = str(trimestre or '').strip().upper()
    if trim and not trim.startswith('T'):
        trim = f"T{trim}"
    try:
        annee_prec = int(annee) - 1
        val_courant = float(valeur)
    except (TypeError, ValueError):
        return None
    cle_prec = f"IRL-{trim}-{annee_prec}"
    if indices_existants is None:
        indices_existants = get_indices_irl()
    val_prec = None
    for idx in indices_existants or []:
        if (idx['cle'] if 'cle' in idx.keys() else idx.get('cle')) == cle_prec:
            val_prec = idx['valeur']
            break
    if not val_prec:
        return None
    try:
        val_prec = float(val_prec)
        if val_prec <= 0:
            return None
        return round((val_courant / val_prec - 1) * 100, 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return None

_RE_PERIODE_IRL = re.compile(
    r'(?:(?P<a1>\d{4})\D{0,3}[Tt](?P<t1>[1-4]))|(?:[Tt](?P<t2>[1-4])\D{0,3}(?P<a2>\d{4}))'
)

def parser_csv_indices_irl(contenu_texte):
    """Documentation retirée de la version publique."""
    lignes = {}
    ignorees = 0
    for brute in (contenu_texte or '').splitlines():
        ligne = brute.strip()
        if not ligne:
            continue

        m = _RE_PERIODE_IRL.search(ligne)
        if not m:

            if any(ch.isdigit() for ch in ligne):
                ignorees += 1
            continue
        annee = m.group('a1') or m.group('a2')
        trimestre = m.group('t1') or m.group('t2')
        if not annee or not trimestre:
            ignorees += 1
            continue

        reste = ligne[m.end():] + ' ' + ligne[:m.start()]
        valeur = None
        for token in re.findall(r'\d+(?:[.,]\d+)?', reste):
            candidat = token.replace(',', '.')
            try:
                v = float(candidat)
            except ValueError:
                continue

            if '.' in candidat and 50 <= v <= 500:
                valeur = round(v, 2)
                break
            if valeur is None and 50 <= v <= 500 and str(int(v)) != annee:
                valeur = round(v, 2)
        if valeur is None:
            ignorees += 1
            continue
        trim = f"T{trimestre}"
        cle = f"IRL-{trim}-{annee}"
        lignes[cle] = {
            'trimestre': trim,
            'annee': int(annee),
            'valeur': valeur,
            'cle': cle,
        }

    lignes_triees = sorted(
        lignes.values(), key=lambda d: (d['annee'], d['trimestre'])
    )
    return {'lignes': lignes_triees, 'ignorees': ignorees}

def construire_apercu_import_irl(lignes_parsees):
    """Documentation retirée de la version publique."""
    existants = {}
    for idx in get_indices_irl() or []:
        existants[idx['cle']] = idx['valeur']
    apercu = []
    for ligne in lignes_parsees or []:
        cle = ligne['cle']
        valeur = ligne['valeur']
        if cle not in existants:
            statut = 'nouveau'
            valeur_actuelle = None
        elif abs(float(existants[cle]) - float(valeur)) < 1e-9:
            statut = 'identique'
            valeur_actuelle = existants[cle]
        else:
            statut = 'ecart'
            valeur_actuelle = existants[cle]
        variation = calculer_variation_indice_irl(
            ligne['trimestre'], ligne['annee'], valeur
        )
        apercu.append({
            **ligne,
            'statut': statut,
            'valeur_actuelle': valeur_actuelle,
            'variation_proposee': variation,
        })
    return apercu

def get_locataire_pour_avis(id_locataire):
    """Documentation retirée de la version publique."""
    return fetchone("""
        SELECT l.*, b.adresse_complete, b.type_lot, b.regime_location, b.id_societe,
               b.surface_m2, b.dpe_classe, b.zone_tendue,
               b.gestion_deleguee, b.gestionnaire_nom, b.gestionnaire_email,
               b.gestionnaire_adresse, b.gestionnaire_type_mandat,
               b.gestionnaire_loyer_garanti,
               b.type_activite_lmnp, b.taux_tva,
               b.mode_suivi_override, s.mode_suivi_defaut,
               COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') AS mode_suivi,
               s.nom_societe, s.adresse_siege, s.representant_legal,
               s.forme_juridique, s.capital_social, s.siret, s.siren, s.num_tva, s.rcs, s.greffe
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE l.id_locataire = ?""", (id_locataire,))

def refus_quittance_a_la_demande(id_locataire):
    """Documentation retirée de la version publique."""
    from db.core import _MODE_SUIVI_IMPACTS
    loc = get_locataire_pour_avis(id_locataire) if id_locataire else None
    if not loc:
        return "Locataire introuvable."
    mode = loc.get('mode_suivi')
    if mode_suivi_locatif_operationnel(mode):
        return None
    libelle = _MODE_SUIVI_IMPACTS.get(mode, {}).get('label', mode)
    return f"Pas de quittance pour ce locataire : son bien est en « {libelle} » (réglage du bien ou de sa société)."

def _document_depuis_ventilation(ventilation, id_transaction, mois=None):
    """Documentation retirée de la version publique."""
    if ventilation is None:
        return document_vide()
    document = document_du_mois(ventilation, id_transaction)
    if document:
        return document
    reprise = ventilation.mois_reprise
    return document_vide(ventilation, avant_reprise=reprise if mois_avant_reprise(mois, reprise) else None)

def _mois_du_flux_vivant(flux):
    """Documentation retirée de la version publique."""
    try:
        if int(flux['archive'] or 0):
            return None
    except (KeyError, IndexError):
        pass
    return flux['mois_facturation'] if 'mois_facturation' in flux.keys() else None

def get_document_paiement_flux(flux, ventilation=None, conn=None):
    """Documentation retirée de la version publique."""
    if ventilation is None:
        ventilation = ventiler_chaine_locataire(flux['id_locataire'], conn=conn)
    from db.champs_quittance import avec_champs_fiches_quittance
    document = _document_depuis_ventilation(ventilation, flux['id_transaction'], mois=_mois_du_flux_vivant(flux))
    from db.quittances_presentation import avec_presentation_mensuelle, versement_apres
    document = avec_champs_fiches_quittance(document, flux['id_locataire'])
    document = avec_presentation_mensuelle(document, flux['id_locataire'], ventilation)

    document['versement_futur'] = versement_apres(document, ventilation, date.today())
    from db.quittances_tva import tva_document_flux
    with get_db_context() as conn_doc:
        document['jours_periode'] = _jours_du_document(conn_doc, flux)
        return {**document, **tva_document_flux(conn_doc, flux, document)}

def lignes_compte_document(document, date_emission=None):
    """Documentation retirée de la version publique."""
    from helpers import montant_fr
    if date_emission is None:
        date_emission = date.today().strftime('%d/%m/%Y')
    lignes = []

    for remise in document.get('remises') or ():
        lignes.append(f"Remise accordée le {_date_fr(remise['date'])} : −{montant_fr(remise['montant'])}")
    lignes.append(f"Montant payé : {montant_fr(document['recu'])}")
    if document.get('versement_ouverture', 0) > 0:
        lignes.append(f"Versement imputé sur l'arriéré antérieur : {montant_fr(document['versement_ouverture'])}")
    if document.get('mention_imputation'):
        lignes.append(document['mention_imputation'])
    if document['reste_loyer'] > 0:
        lignes.append(f"Reste dû sur ce mois (loyer et charges) : {montant_fr(document['reste_loyer'])}")
    for remboursement in document['remboursements']:
        lignes.append(f"Remboursement du {remboursement['date']} non couvert : {montant_fr(remboursement['montant'])} "
                      "restant dû (hors loyer et charges)")
    if document['solde_compte'] > 0:
        lignes.append(f"Solde de votre compte au {date_emission} : {montant_fr(document['solde_compte'])} restant dû")
    elif document['solde_compte'] < 0:
        lignes.append(f"Solde de votre compte au {date_emission} : {montant_fr(-document['solde_compte'])} en votre faveur")
    return lignes

def get_flux_document_du_mois(id_locataire, mois):
    """Documentation retirée de la version publique."""
    flux = fetchall(
        "SELECT id_transaction FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ? "
        "AND archive = 0 ORDER BY date_encaissement DESC, id_transaction DESC", (id_locataire, mois))
    ventilation = ventiler_chaine_locataire(id_locataire)
    if ventilation is None:
        return None
    for f in flux:

        document = document_du_mois(ventilation, f['id_transaction'])
        if document is not None and document['code'] != 'aucun':
            return f['id_transaction']
    return None

def motif_sans_document(id_locataire, mois):
    """Documentation retirée de la version publique."""
    if not fetchone("SELECT 1 FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ? AND archive = 0",
                    (id_locataire, mois)):
        return "Aucun loyer n'a été créé pour ce mois. Générez d'abord les loyers."
    ventilation = ventiler_chaine_locataire(id_locataire)
    lignes = [m for m in ventilation.mois if m.mois == mois] if ventilation else []
    if lignes and all(m.encaisse_rattache <= 0 for m in lignes):
        return "Aucun paiement n'est noté pour ce mois. Notez d'abord le paiement."
    if lignes and all(m.appele_propre > 0 for m in lignes):
        return ("Le paiement noté pour ce mois a servi à un mois plus ancien resté dû : demandez le document de ce mois "
                "plus ancien.")
    return ("Aucun document pour ce mois. Générez d'abord les loyers, puis notez le paiement ; un paiement déjà noté a pu "
            "servir à un mois plus ancien resté dû.")

def message_loyer_existant(mois, geste=("Pour noter un paiement, ouvrez Gestion locative, Loyers & paiements, puis le bouton "
                                       "« Détail paiements » de la ligne.")):
    """Documentation retirée de la version publique."""
    return f"Le loyer de {mois_en_lettres(mois) or mois} existe déjà pour ce locataire. {geste}"

def _mois_entree_bail(date_entree):
    """Documentation retirée de la version publique."""
    from datetime import datetime
    texte = str(date_entree or '')[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            d = datetime.strptime(texte, fmt)
            return f"{d.year:04d}-{d.month:02d}"
        except ValueError:
            continue
    return None

_NOMS_MOIS = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
              'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']

def _fin_bail_de_la_periode(loc, dernier_mois):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    from db.loyer_du_bail import fiche_pour_mois
    fiche = dict(loc)
    try:
        with get_db_context() as conn:
            fiche['date_expiration_bail'] = fiche_pour_mois(conn, fiche, dernier_mois)['date_expiration_bail']
    except RefusMetier:
        if fiche['statut_locataire'] != 'Sorti':
            fiche['date_expiration_bail'] = None
    return _date_bail_lisible(analyser_fin_bail(fiche, avec_points=False)['fin'])

def _donnees_quittance_periode(ventilation, mois_list, loc, annee, label):
    """Documentation retirée de la version publique."""
    date_fin = _fin_bail_de_la_periode(loc, mois_list[-1])
    doc = document_de_periode(ventilation, mois_list, mois_entree=_mois_entree_bail(loc['date_entree_bail']),
                              mois_sortie=date_fin.strftime('%Y-%m') if date_fin else None)
    from db.champs_quittance import avec_champs_fiches_quittance
    doc = avec_champs_fiches_quittance(doc, loc['id_locataire'])
    from db.quittances_presentation import versement_apres
    doc['versement_futur'] = versement_apres(doc, ventilation, date.today())

    def libelle(mois):
        return f"{_NOMS_MOIS[int(mois.split('-')[1])]} {annee}"

    from db.quittances_tva import lecture_tva_periode
    from db.fiscal.tva_echeance import PIED_TVA_PAS_FACTURE
    with get_db_context() as conn_tva:
        doc_tva = lecture_tva_periode(conn_tva, doc, loc, libelle)

    total = {
        'loyer_hc': doc['loyer_hc'], 'charges': doc['charges'],
        'appele': doc['appele'],
        'paye': doc['paye'],
        'recu': doc['recu'],
        'encaisse': doc['encaisse_rattache'],
        'reste_loyer': doc['reste_loyer'], 'reste_remboursement': doc['reste_remboursement'],
        'nb_mois': doc['nb_mois'], 'statut': doc['statut'], 'document_paiement': doc,
    }
    return {
        'lignes': doc['lignes'], 'total': total, 'document': doc, 'label': label,
        'doc_tva': doc_tva, 'texte_facture': (doc_tva or {}).get('texte_facture', ''), 'pied_pas_facture': PIED_TVA_PAS_FACTURE,
        'mois_labels': [libelle(m) for m in doc['mois_cites']],
        'mois_sans_paiement': [libelle(m) for m in doc['mois_sans_paiement']],
        'mois_avec_flux': [libelle(m) for m in doc['mois_avec_flux']],
        'mois_sans_loyer': [libelle(m) for m in doc['mois_sans_loyer']],
        'date_fin_bail': date_fin,
    }

def _date_bail_lisible(texte):
    """Documentation retirée de la version publique."""
    for forme in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(str(texte or '')[:10], forme).date()
        except ValueError:
            continue
    return None

_TRIMESTRES_CIVILS = {1: (1, 3), 2: (4, 6), 3: (7, 9), 4: (10, 12)}

def nom_trimestre_court(annee, trimestre):
    """Documentation retirée de la version publique."""
    return f"{int(trimestre)}T{int(annee) % 100:02d}"

def libelle_trimestre(annee, trimestre):
    """Documentation retirée de la version publique."""
    premier, dernier = _TRIMESTRES_CIVILS[int(trimestre)]
    return (f"{nom_trimestre_court(annee, trimestre)} "
            f"({_NOMS_MOIS[premier].lower()} à {_NOMS_MOIS[dernier].lower()} {int(annee)})")

def _phrase_jours_prorata(prorata, mois):
    """Documentation retirée de la version publique."""
    jours, total = prorata['jours_occupes'], prorata['jours_total']
    nom_mois = _NOMS_MOIS[int(mois[5:7])].lower()

    def jour(numero):
        return '1er' if numero == 1 else str(numero)

    debut, fin = prorata['premier_jour'], prorata['dernier_jour']
    return f"du {jour(debut)} au {jour(fin)} {nom_mois} : {jours} jour{'s' if jours > 1 else ''} sur {total}"

def phrase_jours_du_mois(loc, mois, loyer, charges, conn=None):
    """Documentation retirée de la version publique."""
    from contextlib import nullcontext
    from db.loyer_du_bail import fiche_pour_mois
    if not _MOTIF_MOIS_STRICT.fullmatch(str(mois or '')):
        return ''
    try:
        with (get_db_context() if conn is None else nullcontext(conn)) as lecture:
            fiche = fiche_pour_mois(lecture, loc, mois)
    except RefusMetier:
        return ''
    prorata = calculer_prorata_loyer(fiche, mois)
    if not prorata.get('appliquer') or (loyer, charges) != (prorata['loyer_prorata'], prorata['charges_prorata']):
        return ''
    return _phrase_jours_prorata(prorata, mois)

def _jours_du_document(conn, flux):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(
        "SELECT l.*, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot, b.zone_tendue AS bail_zone_tendue, "
        "b.id_societe AS bail_id_societe, s.forme_juridique AS bail_forme_juridique, f.mois_facturation AS flux_mois, "
        "f.loyer_hc_appele AS flux_loyer, f.charges_appelees AS flux_charges FROM flux_financiers f "
        "JOIN locataires l ON l.id_locataire = f.id_locataire LEFT JOIN biens b ON b.id_bien = l.id_bien_affecte "
        "LEFT JOIN societes s ON s.id_societe = b.id_societe WHERE f.id_transaction = ? AND COALESCE(f.archive, 0) = 0",
        (flux['id_transaction'],)).fetchone()
    if ligne is None:
        return ''
    return phrase_jours_du_mois(dict(ligne), ligne['flux_mois'], ligne['flux_loyer'], ligne['flux_charges'], conn)

def _presentation_bail_trimestre(loc, mois_list, donnees):
    """Documentation retirée de la version publique."""
    import calendar as _calendrier
    premier = date(int(mois_list[0][:4]), int(mois_list[0][5:7]), 1)
    dernier_mois = date(int(mois_list[-1][:4]), int(mois_list[-1][5:7]), 1)
    dernier = dernier_mois.replace(day=_calendrier.monthrange(dernier_mois.year, dernier_mois.month)[1])
    entree = _date_bail_lisible(loc['date_entree_bail'])
    fin = donnees['date_fin_bail']
    mention_debut = f"Bail commencé le {entree.strftime('%d/%m/%Y')}." if entree and premier < entree <= dernier else ''
    mention_fin = f"Bail terminé le {fin.strftime('%d/%m/%Y')}." if fin and premier <= fin < dernier else ''
    mois_entree = entree.strftime('%Y-%m') if entree else None
    mois_fin = fin.strftime('%Y-%m') if fin else None
    lignes_par_mois = {}
    for ligne in donnees['lignes']:
        lignes_par_mois.setdefault(ligne.mois, []).append(ligne)
    locataire = dict(loc)
    rangees = []
    for mois in mois_list:
        if mois in lignes_par_mois:
            prorata = calculer_prorata_loyer(locataire, mois)
            for rang, ligne in enumerate(lignes_par_mois[mois]):
                jours = ''
                if (rang == 0 and prorata.get('appliquer')
                        and ligne.appele_propre == prorata['loyer_prorata'] + prorata['charges_prorata']):
                    jours = _phrase_jours_prorata(prorata, mois)
                rangees.append({'mois': mois, 'hors_bail': False, 'ligne': ligne, 'jours': jours})
        elif (mois_entree and mois < mois_entree) or (mois_fin and mois > mois_fin):
            rangees.append({'mois': mois, 'hors_bail': True, 'ligne': None, 'jours': '',
                            'label': f"{_NOMS_MOIS[int(mois[5:7])]} {mois[:4]}"})
    return {'mention_debut_bail': mention_debut, 'mention_fin_bail': mention_fin, 'lignes_trimestre': rangees}

_MOTIF_MOIS_STRICT = re.compile(r'([0-9]{4})-(0[1-9]|1[0-2])')

def trimestre_a_proposer(mois):
    """Documentation retirée de la version publique."""
    lu = _MOTIF_MOIS_STRICT.fullmatch(mois) if isinstance(mois, str) else None
    if lu is None:
        return None
    annee, numero_mois = int(lu.group(1)), int(lu.group(2))
    if numero_mois % 3 == 0:
        return annee, numero_mois // 3, True
    rang = (numero_mois - 1) // 3
    return (annee, rang, False) if rang > 0 else (annee - 1, 4, False)

def get_quittance_trimestrielle(id_locataire, annee, trimestre):
    """Documentation retirée de la version publique."""
    mois_par_trim = {
        1: ['01','02','03'], 2: ['04','05','06'],
        3: ['07','08','09'], 4: ['10','11','12'],
    }
    mois_list = [f"{annee}-{m}" for m in mois_par_trim.get(int(trimestre), [])]
    if not mois_list:
        return None, []

    with get_db_context() as conn:

        loc = conn.execute("""
            SELECT l.*, b.adresse_complete, b.type_lot, b.numero_lot, b.regime_location, b.id_societe,
                   b.dpe_classe, b.zone_tendue,
                   b.loyer_reference, b.loyer_reference_majore, b.surface_m2,
                   b.mode_suivi_override, s.mode_suivi_defaut,
                   COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') AS mode_suivi,
                   s.nom_societe, s.adresse_siege, s.representant_legal,
                   s.forme_juridique, s.capital_social, s.siret, s.rcs, s.greffe, s.num_tva,
                   hr.date_revision AS irl_date_revision,
                   hr.trimestre_nouveau AS irl_trimestre,
                   hr.irl_nouveau AS irl_valeur
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            LEFT JOIN societes s ON b.id_societe=s.id_societe
            LEFT JOIN (
                SELECT id_locataire, date_revision, trimestre_nouveau, irl_nouveau
                FROM historique_revisions
                WHERE indice='IRL'
                GROUP BY id_locataire
                HAVING date_revision = MAX(date_revision)
            ) hr ON l.id_locataire=hr.id_locataire
            WHERE l.id_locataire=?
              AND COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') IN ('suivi_complet', 'suivi_locatif_limite')
        """, (id_locataire,)).fetchone()

        if not loc:
            return None, []

        ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)

    donnees = _donnees_quittance_periode(ventilation, mois_list, loc, annee, libelle_trimestre(annee, trimestre))
    from db.quittances_presentation import avec_presentation_trimestrielle
    return loc, avec_presentation_trimestrielle(
        {**donnees, **_presentation_bail_trimestre(loc, mois_list, donnees), 'annee': annee, 'trimestre': trimestre},
        ventilation, annee, trimestre)

def get_quittance_annuelle(id_locataire, annee):
    """Documentation retirée de la version publique."""
    annee = str(annee)
    mois_list = [f"{annee}-{str(m).zfill(2)}" for m in range(1, 13)]

    with get_db_context() as conn:

        loc = conn.execute("""
            SELECT l.*, b.adresse_complete, b.type_lot, b.regime_location, b.id_societe,
                   b.mode_suivi_override, s.mode_suivi_defaut,
                   COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') AS mode_suivi,
                   s.nom_societe, s.adresse_siege, s.representant_legal,
                   s.forme_juridique, s.capital_social, s.siret, s.num_tva
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            LEFT JOIN societes s ON b.id_societe=s.id_societe
            WHERE l.id_locataire=?
              AND COALESCE(NULLIF(b.mode_suivi_override, ''), s.mode_suivi_defaut, 'suivi_complet') IN ('suivi_complet', 'suivi_locatif_limite')
        """, (id_locataire,)).fetchone()

        if not loc:
            return None, None

        ventilation = ventiler_chaine_locataire(id_locataire, conn=conn)

    donnees = _donnees_quittance_periode(ventilation, mois_list, loc, annee, f"Année {annee}")
    if not donnees['lignes'] and not donnees['document'].get('avant_reprise'):
        return loc, None
    return loc, {**donnees, 'annee': annee, 'trimestre': None}

def get_regularisations(annee=None):

    q = """
        SELECT r.*, l.identite_complete, b.adresse_complete,
               (SELECT COUNT(*) FROM regularisation_lignes rl WHERE rl.id_reg = r.id_reg) AS nb_lignes
        FROM regularisations_charges r
        LEFT JOIN locataires l ON r.id_locataire=l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        WHERE (r.archive = 0 OR r.archive IS NULL)
    """
    if annee:
        return [actualiser_delai_decompte(r) for r in fetchall(q + " AND r.annee=? ORDER BY l.identite_complete", (annee,))]
    return [actualiser_delai_decompte(r) for r in fetchall(q + " ORDER BY r.annee DESC, l.identite_complete")]

def get_regularisation(id_reg):
    """Documentation retirée de la version publique."""
    reg = fetchone("""
        SELECT r.*, l.identite_complete, l.date_entree_bail, l.date_expiration_bail,
               l.statut_locataire, b.adresse_complete
        FROM regularisations_charges r
        LEFT JOIN locataires l ON r.id_locataire = l.id_locataire
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        WHERE r.id_reg = ?
    """, (id_reg,))
    if not reg:
        return None
    reg = actualiser_delai_decompte(reg)

    detail = calculer_charges_reelles(reg['id_locataire'], reg['annee'],
                                     cle_teom_pdm=reg.get('cle_teom_pdm'))

    reg['fin_du_dossier'] = None
    enregistre = int(reg.get('charges_reelles') or 0)
    if detail.get('total') != enregistre:
        for fin in _autres_fins_du_dossier(reg):
            autre = calculer_charges_reelles(reg['id_locataire'], reg['annee'], cle_teom_pdm=reg.get('cle_teom_pdm'), fin=fin)
            if autre['total'] == enregistre:
                detail, reg['fin_du_dossier'] = autre, fin
                break
    teom = detail.get('teom')
    reg['teom'] = teom
    reg['teom_affichee'] = None

    reg['points_bloquants'] = [p for p in detail.get('points', []) if p['niveau'] == NIVEAU_BLOQUANT]

    detail_live = detail.get('detail', [])
    total_live = sum(int(d.get('montant') or 0) for d in detail_live)

    reg['total_non_recuperable'] = 0

    sources_live = {d.get('source') for d in detail_live}
    if (detail_live and total_live == int(reg.get('charges_reelles') or 0)
            and not ('ventilation' in sources_live and sources_live <= {'ventilation', 'teom'})):
        reg['detail_postes'] = detail_live
        reg['detail_source'] = 'live'
        if any(d.get('source') == 'teom' for d in detail_live):
            reg['teom_affichee'] = teom
    else:
        lignes = get_regularisation_lignes(id_reg)
        libelles_standard = dict(POSTES_CHARGES_RECUPERABLES_STANDARD)
        lignes_recuperables = [lg for lg in lignes if int(lg['recuperable'] if lg['recuperable'] is not None else 1) == 1]
        total_lignes_recup = sum(int(lg['quote_part_locataire'] or 0) for lg in lignes_recuperables)
        teom_montant = int(teom['montant']) if teom else 0
        stocke = int(reg.get('charges_reelles') or 0)
        avec_teom = bool(lignes_recuperables and teom_montant
                         and total_lignes_recup != stocke and total_lignes_recup + teom_montant == stocke)
        if lignes_recuperables and (total_lignes_recup == stocke or avec_teom):
            reg['detail_postes'] = [
                {
                    'categorie': libelles_standard.get(lg['poste'], lg['poste']),
                    'montant_syndic': int(lg['montant_total_syndic'] or 0),
                    'montant': int(lg['quote_part_locataire'] or 0),
                }
                for lg in lignes_recuperables
            ]
            if avec_teom:

                reg['detail_postes'].append({
                    'categorie': libelle_teom(teom['cle_pdm']),
                    'montant_syndic': int(teom['part_brute']),
                    'montant': teom_montant,
                })
                reg['teom_affichee'] = teom
            reg['detail_source'] = 'lignes'
            reg['total_non_recuperable'] = sum(
                int(lg['quote_part_locataire'] or 0)
                for lg in lignes
                if int(lg['recuperable'] if lg['recuperable'] is not None else 1) == 0
            )
        else:
            reg['detail_postes'] = []
            reg['detail_source'] = None

            reg['total_non_recuperable'] = sum(
                int(lg['quote_part_locataire'] or 0)
                for lg in lignes
                if int(lg['recuperable'] if lg['recuperable'] is not None else 1) == 0
            )
    reg['quote_part']    = detail.get('quote_part', 1.0)
    reg['prorata']       = detail.get('prorata', 1.0)

    return reg

POSTES_CHARGES_RECUPERABLES_STANDARD = [
    ('ordures_menageres',   'Ordures ménagères (décompte du syndic)'),
    ('eau_froide',          'Eau froide parties communes'),
    ('eau_chaude',          'Eau chaude collective'),
    ('chauffage_collectif', 'Chauffage collectif'),
    ('ascenseur',           'Ascenseur — entretien'),
    ('entretien_communs',   'Entretien parties communes'),
    ('electricite_communs', 'Électricité parties communes'),
    ('concierge_gardien',   'Concierge / gardien (quote-part récupérable)'),
    ('espaces_verts',       'Entretien espaces verts'),
    ('sortie_poubelles',    'Sortie des poubelles'),
    ('menage',              'Ménage parties communes'),
]

def get_regularisation_lignes(id_reg):
    """Documentation retirée de la version publique."""
    return fetchall(
        "SELECT * FROM regularisation_lignes WHERE id_reg=? ORDER BY ordre, id_ligne",
        (id_reg,)
    )

def save_regularisation_lignes(id_reg, lignes):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute("DELETE FROM regularisation_lignes WHERE id_reg=?", (id_reg,))
        for idx, lg in enumerate(lignes):
            conn.execute("""
                INSERT INTO regularisation_lignes
                    (id_reg, ordre, poste, poste_libre, poste_parent, recuperable,
                     montant_total_syndic, quote_part_locataire, notes, nature_fiscale)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (
                id_reg,
                idx,
                lg.get('poste', ''),
                int(lg.get('poste_libre', 0)),
                lg.get('poste_parent', '') or '',
                int(lg.get('recuperable', 1)),
                int(lg.get('montant_total_syndic', 0)),
                int(lg.get('quote_part_locataire', 0)),
                lg.get('notes', ''),

                lg.get('nature_fiscale', DEDUCTIBLE),
            ))

    return sum(
        int(lg.get('quote_part_locataire', 0))
        for lg in lignes
        if int(lg.get('recuperable', 1)) == 1
    )

def count_regularisation_lignes(id_reg):
    """Documentation retirée de la version publique."""
    row = fetchone(
        "SELECT COUNT(*) AS n FROM regularisation_lignes WHERE id_reg=?", (id_reg,)
    )
    return row['n'] if row else 0

CODE_FLUX_REGUL_CHARGES = 'REGUL_CHARGES'

def dernier_jour_du_sorti(id_locataire, conn=None, sortie=None):
    """Documentation retirée de la version publique."""
    requete = "SELECT * FROM locataires WHERE id_locataire = ?"
    fiche = (fetchone(requete, (id_locataire,)) if conn is None
             else conn.execute(requete, (id_locataire,)).fetchone())
    if not fiche or not (sortie or (fiche['statut_locataire'] or '').strip() == 'Sorti'):
        return None
    from db.fin_loyer import dernier_jour_du
    from db.gestion import analyser_fin_bail
    from db.operations import date_depart_fiscale
    depart = sortie['depart'] if sortie else date_depart_fiscale(id_locataire)
    if not depart:
        return None
    try:
        jour = date.fromisoformat(dernier_jour_du(id_locataire, conn=conn, **sortie)['date'] if sortie
                                  else analyser_fin_bail(dict(fiche), avec_points=False)['fin'])
    except (TypeError, ValueError):
        return None
    if jour.strftime('%Y-%m') <= depart[:7]:
        return jour
    requete = ("SELECT substr(mois_facturation, 1, 7) AS mois FROM flux_financiers WHERE id_locataire = ? AND archive = 0 "
               "AND COALESCE(loyer_hc_appele, 0) = 0 AND COALESCE(charges_appelees, 0) = 0")
    a_zero = {ligne['mois'] for ligne in (fetchall(requete, (id_locataire,)) if conn is None
                                          else conn.execute(requete, (id_locataire,)).fetchall())}
    while jour.strftime('%Y-%m') > depart[:7] and jour.strftime('%Y-%m') in a_zero:
        jour = jour.replace(day=1) - timedelta(days=1)
    return date.fromisoformat(depart) if jour.strftime('%Y-%m') in a_zero else jour

def _depart_du_sorti(id_locataire):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    try:
        return date.fromisoformat(date_depart_fiscale(id_locataire) or '')
    except ValueError:
        return None

def _autres_fins_du_dossier(reg):
    """Documentation retirée de la version publique."""
    jour, depart = dernier_jour_du_sorti(reg['id_locataire']), _depart_du_sorti(reg['id_locataire'])
    if jour is None:
        return []
    fins = [depart] if depart < jour else []
    try:
        date.fromisoformat(reg.get('date_envoi_decompte') or '')
    except ValueError:
        return fins
    from db.gestion import analyser_fin_bail, contexte_bail_locataire
    fiche = dict(fetchone("SELECT * FROM locataires WHERE id_locataire = ?", (reg['id_locataire'],)))
    contexte = contexte_bail_locataire(fiche)

    fin = date.fromisoformat(analyser_fin_bail(dict(fiche, id_bien_affecte=None), contexte, avec_points=False)['fin'])
    while fin > jour:
        fins.append(fin)
        fin = fin.replace(day=1) - timedelta(days=1)
    return fins

def loyers_ramenes_du_sorti(conn, id_locataire, loyers, sortie=None):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import loyers_dus
    try:
        return loyers_dus(id_locataire, loyers, conn=conn, bail_illisible_admis=True, **(sortie or {}))
    except (RefusMetier, TypeError, ValueError):
        return [dict(loyer) for loyer in loyers]

def _arreter_les_partis(conn, resultat, lus, sortie=None):
    """Documentation retirée de la version publique."""
    from db.quittances_presentation import mois_en_lettres
    from helpers import montant_fr
    if not resultat:
        return
    marques = ','.join('?' * len(resultat))
    partis = list(resultat) if sortie else [r['id_locataire'] for r in conn.execute(
        f"SELECT id_locataire FROM locataires WHERE statut_locataire = 'Sorti' AND id_locataire IN ({marques})",
        list(resultat)).fetchall()]
    for id_locataire in partis:
        jour = dernier_jour_du_sorti(id_locataire, conn, sortie)
        if jour is None:
            continue
        retenus = [f for f in lus[id_locataire] if f['mois_facturation'][:7] <= jour.strftime('%Y-%m')]
        ramenes = loyers_ramenes_du_sorti(conn, id_locataire, retenus, sortie)
        detail = [{'mois_facturation': f['mois_facturation'], 'charges_appelees': f['charges_appelees']} for f in ramenes]
        courts = [f"Loyer de {mois_en_lettres(du['mois_facturation'])} créé pour moins de jours qu'il n'en est dû : "
                  f"{montant_fr(cree['charges_appelees'])} de charges au lieu de {montant_fr(du['charges_appelees'])}. "
                  "Corrigez-le dans la liste des loyers."
                  for cree, du in zip(retenus, ramenes) if du['charges_appelees'] > cree['charges_appelees']]
        if detail:
            resultat[id_locataire] = {'total': sum(d['charges_appelees'] for d in detail), 'nb_mois': len(detail),
                                      'detail': detail, 'incomplet': ' '.join(courts)}
        else:
            del resultat[id_locataire]

def lire_provisions(conn, annee, id_locataire=None, sortie=None):
    """Documentation retirée de la version publique."""
    sql = """
        SELECT id_locataire, mois_facturation, COALESCE(charges_appelees, 0) AS charges_appelees,
               COALESCE(loyer_hc_appele, 0) AS loyer_hc_appele, notes_paiement
        FROM flux_financiers
        WHERE mois_facturation LIKE ?
          AND (archive = 0 OR archive IS NULL)
          AND COALESCE(statut_paiement, '') <> 'Annulé'
          AND COALESCE(code_categorie, '') <> ?
    """
    params = [f"{annee}-%", CODE_FLUX_REGUL_CHARGES]
    if id_locataire is not None:
        sql += " AND id_locataire = ?"
        params.append(id_locataire)
    sql += " ORDER BY mois_facturation"
    resultat, lus = {}, {}
    for r in conn.execute(sql, params).fetchall():
        lus.setdefault(r['id_locataire'], []).append(dict(r))
        t = resultat.setdefault(r['id_locataire'], {'total': 0, 'nb_mois': 0, 'detail': []})
        montant = int(r['charges_appelees'] or 0)
        t['total'] += montant
        t['nb_mois'] += 1
        t['detail'].append({'mois_facturation': r['mois_facturation'], 'charges_appelees': montant})
    _arreter_les_partis(conn, resultat, lus, sortie)
    return resultat

def calcul_charges_appelees(id_locataire, annee, sortie=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        lecture = lire_provisions(conn, annee, id_locataire, sortie)
    return lecture.get(id_locataire, {}).get('total', 0)

def loyer_incomplet_du_parti(id_locataire, annee):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return lire_provisions(conn, annee, id_locataire).get(id_locataire, {}).get('incomplet', '')

def detail_charges_appelees(id_locataire, annee):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        lecture = lire_provisions(conn, annee, id_locataire)
    return list(lecture.get(id_locataire, {}).get('detail', []))

def _sejours_de_l_annee(id_locataire, date_entree, date_sortie, debut_annee, fin_annee, est_sorti, en_place=False):
    """Documentation retirée de la version publique."""
    from datetime import date as _d, timedelta as _td
    lignes = fetchall("SELECT date_debut, date_fin FROM historique_occupation WHERE id_locataire = ?",
                      (id_locataire,))

    def _lire(texte):
        try:
            return _d.fromisoformat(str(texte or '').strip()[:10])
        except ValueError:
            return None
    sejours = []
    for r in lignes:
        debut, fin = _lire(r['date_debut']), _lire(r['date_fin'])
        if debut is None:
            continue
        if fin is None:
            fin = date_sortie if (est_sorti and date_sortie and date_sortie >= debut) else None
        sejours.append((debut, fin))
    if not sejours:
        return None

    if est_sorti and date_sortie:
        rang = max(range(len(sejours)), key=lambda i: sejours[i][0])
        debut, fin = sejours[rang]
        if fin and fin < date_sortie and not (date_entree and fin < date_entree):
            sejours[rang] = (debut, date_sortie)

    if (en_place or not est_sorti) and date_entree and not any(f is None for _, f in sejours) \
            and date_entree > max(f for _, f in sejours):
        sejours.append((date_entree, date_sortie))
    bornes = []
    for debut, fin in sejours:
        a, b = max(debut, debut_annee), min(fin or fin_annee, fin_annee)
        if a <= b:
            bornes.append((a, b))
    bornes.sort()
    fusion = []
    for a, b in bornes:
        if fusion and a <= fusion[-1][1] + _td(days=1):
            fusion[-1] = (fusion[-1][0], max(fusion[-1][1], b))
        else:
            fusion.append((a, b))
    return fusion

def calculer_prorata_temporis(id_locataire: str, annee: int, fin=None) -> float:
    """Documentation retirée de la version publique."""
    from datetime import date as _date

    debut_annee = _date(annee, 1, 1)
    fin_annee   = _date(annee, 12, 31)
    jours_annee = (fin_annee - debut_annee).days + 1

    loc = fetchone("""
        SELECT date_entree_bail, date_expiration_bail, statut_locataire
        FROM locataires WHERE id_locataire = ?
    """, (id_locataire,))

    if not loc:
        return 1.0

    date_entree = None
    if loc.get('date_entree_bail'):
        try:
            date_entree = _date.fromisoformat(loc['date_entree_bail'])
        except (ValueError, TypeError):
            pass

    date_sortie = None
    est_parti = fin is not None or loc.get('statut_locataire') == 'Sorti'
    if est_parti:
        date_sortie = fin or dernier_jour_du_sorti(id_locataire)

    sejours = _sejours_de_l_annee(id_locataire, date_entree, date_sortie, debut_annee, fin_annee, est_parti,
                                  en_place=loc.get('statut_locataire') != 'Sorti')
    if sejours is not None:
        jours_presence = sum((b - a).days + 1 for a, b in sejours)
        return min(max(round(jours_presence / jours_annee, 4), 0.0), 1.0)

    debut_effectif = max(debut_annee, date_entree) if date_entree else debut_annee
    fin_effective  = min(fin_annee, date_sortie)   if date_sortie  else fin_annee

    if fin_effective < debut_effectif:
        return 0.0

    jours_presence = (fin_effective - debut_effectif).days + 1
    prorata = round(jours_presence / jours_annee, 4)

    return min(max(prorata, 0.0), 1.0)

def periode_du_sorti(id_locataire, annee, fin=None):
    """Documentation retirée de la version publique."""
    jour = fin or dernier_jour_du_sorti(id_locataire)
    if jour is None:
        return None, None
    from db.operations import date_depart_fiscale
    loc = fetchone("SELECT date_entree_bail FROM locataires WHERE id_locataire = ?", (id_locataire,))
    try:
        entree = date.fromisoformat(loc.get('date_entree_bail') or '')
    except (ValueError, TypeError):
        entree = None
    debut_annee, fin_annee = date(annee, 1, 1), date(annee, 12, 31)
    sejours = _sejours_de_l_annee(id_locataire, entree, jour, debut_annee, fin_annee, True)
    if sejours is None and entree is not None:
        debut, fin = max(debut_annee, entree), min(fin_annee, jour)
        sejours = [(debut, fin)] if debut <= fin else []
    if not sejours:
        return None, None
    morceaux = [f"du {debut:%d/%m/%Y} au {fin:%d/%m/%Y}" for debut, fin in sejours]
    periode = morceaux[0] if len(morceaux) == 1 else f"{', '.join(morceaux[:-1])} et {morceaux[-1]}"
    depart = date.fromisoformat(date_depart_fiscale(id_locataire))
    phrase = None
    if depart < jour and depart.year <= annee <= jour.year:
        phrase = f"Départ le {depart:%d/%m/%Y} ; loyer et charges dus jusqu'au {jour:%d/%m/%Y}."
    return periode, phrase

LIBELLE_COPRO = 'Charges de copropriété'
LIBELLE_TEOM = dict(POSTES_CHARGES_RECUPERABLES_STANDARD)['ordures_menageres']
NIVEAU_BLOQUANT = 'bloquant'
NIVEAU_A_VERIFIER = 'a_verifier'
NIVEAU_INFO = 'info'

_NOMS_RAREMENT_RECUPERABLES = (
    'Taxe foncière', "Intérêts d'emprunt", 'Assurance emprunteur', "Frais d'emprunt (dossier, garantie)",
    'Frais bancaires', 'Honoraires (comptable / avocat)', 'Frais de gestion', 'Remboursement DG',
)

def categorie_rarement_recuperable(categorie):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import normaliser_categorie, sort_categorie, SORT_NON_DEDUCTIBLE
    from db.depenses_teom import est_rangee_en_227
    c = normaliser_categorie(categorie)
    if c in {normaliser_categorie(n) for n in _NOMS_RAREMENT_RECUPERABLES}:
        return True
    return est_rangee_en_227(categorie) or sort_categorie(categorie, regle_teom=False, pour_deduction=False)[0] == SORT_NON_DEDUCTIBLE

def format_cle_teom(cle_pdm):
    """Documentation retirée de la version publique."""
    if cle_pdm is None:
        return ''
    cle = int(cle_pdm)
    return '%d,%02d %%' % (cle // 100, cle % 100)

def lire_cle_teom(texte):
    """Documentation retirée de la version publique."""
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    brut = str(texte if texte is not None else '').replace('%', '').replace(' ', ' ').strip()
    if not brut:
        return None
    try:
        pourcent = Decimal(brut.replace(' ', '').replace(',', '.'))
    except InvalidOperation:
        raise RefusMetier(f"La part du local dans la TEOM « {str(texte).strip()} » n'est pas lisible : "
                          "saisissez un pourcentage (par exemple 62), ou laissez le champ vide.")
    if not pourcent.is_finite() or pourcent < 0 or pourcent > 100:
        raise RefusMetier("La part du local dans la TEOM doit être comprise entre 0 et 100 %.")
    return int((pourcent * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def arrondi_demi_haut(valeur):
    """Documentation retirée de la version publique."""
    from decimal import Decimal, ROUND_HALF_UP
    return int(Decimal(str(valeur)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

def _produit_demi_haut(montant, quote_part, prorata):
    """Documentation retirée de la version publique."""
    from decimal import Decimal
    return arrondi_demi_haut(Decimal(int(montant)) * Decimal(str(quote_part)) * Decimal(str(prorata)))

def teom_apres_cle(part_brute, cle_pdm):
    """Documentation retirée de la version publique."""
    return (int(part_brute) * int(cle_pdm) + 5000) // 10000

def libelle_teom(cle_pdm):
    """Documentation retirée de la version publique."""
    return f"TEOM de l'avis de taxe foncière — part du local {format_cle_teom(cle_pdm)}"

LIBELLE_ORDURES_SYNDIC = dict(POSTES_CHARGES_RECUPERABLES_STANDARD)['ordures_menageres']

def lire_charges_recuperables(conn, ids_bien, annee):
    """Documentation retirée de la version publique."""
    from db.depenses_teom import est_rangee_en_227
    ids = list(dict.fromkeys(i for i in (ids_bien or []) if i))
    resultat = {i: {'par_categorie': {}, 'teom': {'part_brute': 0, 'nombre': 0, 'sans_part': []},
                    'tf_recuperables': [], 'tf_statut_inconnu': [], 'tf_avis': [], 'avis_sans_bien': []}
                for i in ids}
    if not ids:
        return resultat
    marques = ','.join('?' * len(ids))
    societes = {r['id_bien']: r['id_societe'] for r in conn.execute(
        f"SELECT id_bien, id_societe FROM biens WHERE id_bien IN ({marques})", ids).fetchall()}
    ids_soc = sorted({s for s in societes.values() if s})
    sans_bien = ''
    params = list(ids)
    if ids_soc:
        sans_bien = f" OR (COALESCE(id_bien, '') = '' AND id_societe IN ({','.join('?' * len(ids_soc))}))"
        params += ids_soc
    rows = conn.execute(f"""
        SELECT id_depense, id_bien, id_societe, categorie, montant, recuperable, part_teom
        FROM depenses
        WHERE (id_bien IN ({marques}){sans_bien})
          AND strftime('%Y', date_depense) = ?
          AND archive = 0
        ORDER BY date_depense, id_depense
    """, params + [str(annee)]).fetchall()
    for r in rows:
        montant = int(round(r['montant'] or 0))
        est_tf = est_rangee_en_227(r['categorie'])
        if not (r['id_bien'] or ''):

            if est_tf and r['recuperable'] == 0 and (r['part_teom'] or 0) > 0:
                for id_b, id_s in societes.items():
                    if id_s == r['id_societe']:
                        resultat[id_b]['avis_sans_bien'].append(r['id_depense'])
            continue
        bien = resultat[r['id_bien']]
        if est_tf and r['recuperable'] in (0, 1):
            bien['tf_avis'].append(r['id_depense'])
        if r['recuperable'] == 1:
            categorie = (r['categorie'] or '').strip()
            ligne = bien['par_categorie'].setdefault(categorie, {'montant': 0, 'nombre': 0, 'ids': []})
            ligne['montant'] += montant
            ligne['nombre'] += 1
            ligne['ids'].append(r['id_depense'])
            if est_tf:
                part = None if r['part_teom'] is None else min(max(int(r['part_teom']), 0), max(montant, 0))
                bien['tf_recuperables'].append({'id_depense': r['id_depense'], 'montant': montant, 'part_teom': part})
        elif r['recuperable'] == 0 and est_tf:
            if r['part_teom'] is None:
                bien['teom']['sans_part'].append({'id_depense': r['id_depense'], 'montant': montant})
            else:
                part = min(max(int(r['part_teom']), 0), max(montant, 0))
                bien['teom']['part_brute'] += part
                if part > 0:
                    bien['teom']['nombre'] += 1
        elif r['recuperable'] is None and est_tf:
            bien['tf_statut_inconnu'].append(r['id_depense'])
    return resultat

def composer_charges_reelles(lecture, quote_part, prorata, cle_teom_pdm, ventilation, annee, commercial=False):
    """Documentation retirée de la version publique."""
    from db.fiscal._commun import normaliser_categorie
    from db.depenses_teom import est_rangee_en_227
    detail, points = [], []
    ventile = bool(ventilation)
    lecture = lecture or {}
    par_categorie = lecture.get('par_categorie', {})
    teom = lecture.get('teom', {'part_brute': 0, 'nombre': 0, 'sans_part': []})
    part_brute, nombre_avis = teom['part_brute'], teom['nombre']
    sans_part = list(teom['sans_part'])
    ordures_syndic = False
    if ventile:
        if quote_part < 1 or prorata < 1:
            points.append({'code': 'decompte_part_locataire', 'niveau': NIVEAU_A_VERIFIER,
                           'message': "Décompte du syndic : vérifiez que les montants saisis sont la part de ce "
                                      "locataire (quote-part × %, présence n jours)."})
        for lg in ventilation:
            if int(lg['recuperable'] if lg['recuperable'] is not None else 1) != 1:
                continue
            libelle = dict(POSTES_CHARGES_RECUPERABLES_STANDARD).get(lg['poste'], lg['poste'])
            nom = normaliser_categorie(lg['poste'])
            if 'ordures' in nom or 'teom' in nom:
                ordures_syndic = True
            detail.append({'categorie': libelle, 'montant': int(lg['quote_part_locataire'] or 0),
                           'montant_total': int(lg['montant_total_syndic'] or 0), 'nb_depenses': '—',
                           'source': 'ventilation'})
    ordures_depense, ids_ordures = False, []
    copro = normaliser_categorie(LIBELLE_COPRO)
    entete_rare = 'Catégorie rarement récupérable' + ('' if commercial else ' (décret 87-713)')
    suffixe_rare = 'à vérifier selon le bail.' if commercial else 'à vérifier.'
    for categorie, c in sorted(par_categorie.items()):
        est_copro = normaliser_categorie(categorie) == copro
        if ventile and est_copro:
            points.append({'code': 'copro_ignoree', 'niveau': NIVEAU_INFO,
                           'message': f"Les dépenses « {categorie} » ne sont pas ajoutées : le décompte du "
                                      "syndic de la régularisation fait foi."})
            continue
        if not commercial and est_rangee_en_227(categorie):

            continue
        detail.append({'categorie': categorie or '(sans catégorie)',
                       'montant': _produit_demi_haut(c['montant'], quote_part, prorata),
                       'montant_total': c['montant'], 'nb_depenses': c['nombre'], 'source': 'depenses'})
        nom = normaliser_categorie(categorie)
        if 'ordures' in nom or 'teom' in nom:
            ordures_depense = True
            ids_ordures += list(c.get('ids', []))
        if est_copro:
            points.append({'code': 'copro_appels', 'niveau': NIVEAU_A_VERIFIER,
                           'message': f"Charges de copropriété lues sur les paiements de {annee} (appels de fonds) : "
                                      "saisissez le décompte du syndic."})
        if categorie_rarement_recuperable(categorie):
            points.append({'code': 'rarement_recuperable', 'niveau': NIVEAU_A_VERIFIER, 'categorie': categorie,
                           'ids_depenses': list(c.get('ids', [])),
                           'message': f"{entete_rare} : « {categorie} » est comptée, {suffixe_rare}"})
    if not commercial:
        for tf in lecture.get('tf_recuperables', []):
            points.append({'code': 'tf_recuperable', 'niveau': NIVEAU_BLOQUANT, 'id_depense': tf['id_depense'],
                           'message': "Taxe foncière marquée récupérable : seule sa part TEOM l'est ; décochez "
                                      "« récupérable » sur la dépense."})
            if tf['part_teom'] is None:
                sans_part.append({'id_depense': tf['id_depense'], 'montant': tf['montant']})
            else:
                part_brute += tf['part_teom']
                if tf['part_teom'] > 0:
                    nombre_avis += 1
    for sp in sans_part:
        points.append({'code': 'teom_sans_part', 'niveau': NIVEAU_A_VERIFIER, 'id_depense': sp['id_depense'],
                       'message': "Part TEOM de l'avis non renseignée : ouvrez la dépense de taxe foncière "
                                  "et saisissez « Dont TEOM »."})
    for id_dep in lecture.get('tf_statut_inconnu', []):
        points.append({'code': 'tf_statut_inconnu', 'niveau': NIVEAU_A_VERIFIER, 'id_depense': id_dep,
                       'message': "Taxe foncière : statut « récupérable » non renseigné, rien n'est compté. "
                                  "Ouvrez la dépense et choisissez."})
    if len(lecture.get('tf_avis', [])) > 1:
        points.append({'code': 'teom_plusieurs_avis', 'niveau': NIVEAU_A_VERIFIER,
                       'ids_depenses': list(lecture['tf_avis']),
                       'message': f"Plusieurs avis de taxe foncière en {annee} pour ce bien : vérifiez que seul "
                                  f"l'avis de l'année {annee} est retenu."})
    for id_dep in lecture.get('avis_sans_bien', []):
        points.append({'code': 'teom_avis_sans_bien', 'niveau': NIVEAU_A_VERIFIER, 'id_depense': id_dep,
                       'message': "Avis de taxe foncière de la société sans bien, avec une part TEOM : rattachez "
                                  "l'avis au bien pour qu'elle soit reprise."})
    teom_info = None
    if part_brute > 0:
        if cle_teom_pdm is None:
            points.append({'code': 'teom_cle_manquante', 'niveau': NIVEAU_BLOQUANT,
                           'message': "Part du local dans la TEOM à saisir : la TEOM de l'avis n'est pas ajoutée "
                                      "tant que cette part n'est pas connue."})
        else:
            apres_cle = teom_apres_cle(part_brute, cle_teom_pdm)
            montant = _produit_demi_haut(apres_cle, quote_part, prorata)
            teom_info = {'part_brute': part_brute, 'cle_pdm': int(cle_teom_pdm),
                         'cle_txt': format_cle_teom(cle_teom_pdm), 'apres_cle': apres_cle, 'montant': montant}

            if apres_cle:
                detail.append({'categorie': libelle_teom(cle_teom_pdm),
                               'montant': montant, 'montant_total': part_brute,
                               'nb_depenses': nombre_avis, 'source': 'teom'})
            if montant and ordures_syndic:
                points.append({'code': 'teom_double', 'niveau': NIVEAU_BLOQUANT,
                               'message': "Double compte de la TEOM : le décompte du syndic contient une ligne "
                                          "« ordures ménagères » récupérable ET la TEOM de l'avis est ajoutée. "
                                          "Décochez « récupérable » sur la ligne du syndic, ou mettez 0 à la part du "
                                          "local."})
            if montant and ordures_depense:
                points.append({'code': 'teom_double_depense', 'niveau': NIVEAU_BLOQUANT, 'ids_depenses': ids_ordures,
                               'message': "Double compte de la TEOM : une dépense récupérable « ordures ménagères » "
                                          "existe ET la TEOM de l'avis est ajoutée. Décochez « récupérable » sur "
                                          "cette dépense, ou mettez 0 à la part du local."})
    return {'total': sum(d['montant'] for d in detail), 'detail': detail, 'points': points, 'teom': teom_info}

def _ventilation_et_cle(conn, id_locataire, annee):
    """Documentation retirée de la version publique."""
    reg = conn.execute("""
        SELECT * FROM regularisations_charges
        WHERE id_locataire = ? AND annee = ? AND (archive = 0 OR archive IS NULL)
    """, (id_locataire, int(annee))).fetchone()
    if not reg:
        return [], None
    reg = dict(reg)
    lignes = conn.execute(
        "SELECT * FROM regularisation_lignes WHERE id_reg = ? ORDER BY ordre, id_ligne",
        (reg['id_reg'],)).fetchall()
    return [dict(lg) for lg in lignes], reg.get('cle_teom_pdm')

def lire_quote_part(valeur):
    """Documentation retirée de la version publique."""
    if valeur is None or str(valeur).strip() == '':
        return 1.0
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return 1.0

_CLE_AUTO = object()
CLE_ENREGISTREE = _CLE_AUTO

_VENTILATION_FACTICE = [{'poste': '', 'recuperable': 0, 'quote_part_locataire': 0, 'montant_total_syndic': 0}]

def _bail_commercial(conn, id_locataire):
    """Documentation retirée de la version publique."""
    from db.revision_irl import est_regime_commercial
    r = conn.execute("""SELECT b.regime_location FROM locataires l JOIN biens b ON b.id_bien = l.id_bien_affecte
                        WHERE l.id_locataire = ?""", (id_locataire,)).fetchone()
    return bool(r and est_regime_commercial(r['regime_location']))

def calculer_charges_reelles(id_locataire: str, annee: int, cle_teom_pdm=_CLE_AUTO, fin=None) -> dict:
    """Documentation retirée de la version publique."""
    with connexion_de_lecture() as conn:
        loc = conn.execute("""
            SELECT id_bien_affecte, quote_part_charges AS quote_part
            FROM locataires WHERE id_locataire = ?
        """, (id_locataire,)).fetchone()
        if not loc:
            return {'total': 0, 'detail': [], 'charges_appelees': 0, 'ecart': 0,
                    'quote_part': 1.0, 'prorata': 1.0, 'points': [], 'teom': None,
                    'cle_teom_pdm': None, 'incomplet': False, 'supplement_hors_decompte': 0}
        charges_appelees = lire_provisions(conn, annee, id_locataire).get(id_locataire, {}).get('total', 0)
        quote_part = lire_quote_part(loc['quote_part'])
        id_bien = loc['id_bien_affecte'] or ''
        if not id_bien:
            return {'total': 0, 'detail': [], 'charges_appelees': charges_appelees, 'ecart': -charges_appelees,
                    'quote_part': quote_part, 'prorata': 1.0, 'points': [], 'teom': None,
                    'cle_teom_pdm': None, 'incomplet': False, 'supplement_hors_decompte': 0}
        ventilation, cle_stockee = _ventilation_et_cle(conn, id_locataire, annee)
        cle = cle_stockee if cle_teom_pdm is _CLE_AUTO else cle_teom_pdm
        lecture = lire_charges_recuperables(conn, [id_bien], annee)[id_bien]
        commercial = _bail_commercial(conn, id_locataire)

    prorata = calculer_prorata_temporis(id_locataire, annee, fin)
    compose = composer_charges_reelles(lecture, quote_part, prorata, cle, ventilation, annee, commercial)
    from db.regularisation_points import annoter_plancher
    compose['points'] = annoter_plancher(compose['points'])
    total = compose['total']
    supplement = composer_charges_reelles(lecture, quote_part, prorata, cle, _VENTILATION_FACTICE, annee,
                                          commercial)['total']
    return {
        'total':            total,
        'detail':           compose['detail'],
        'charges_appelees': charges_appelees,
        'ecart':            total - charges_appelees,
        'quote_part':       quote_part,
        'prorata':          prorata,
        'points':           compose['points'],
        'teom':             compose['teom'],
        'cle_teom_pdm':     cle,
        'incomplet':        any(p['niveau'] == NIVEAU_BLOQUANT for p in compose['points']),
        'supplement_hors_decompte': supplement,
    }

def _composer_conn(conn, id_locataire, annee, lignes, cle_teom_pdm=_CLE_AUTO):
    """Documentation retirée de la version publique."""
    loc = conn.execute("""SELECT id_bien_affecte, quote_part_charges AS quote_part
                          FROM locataires WHERE id_locataire = ?""", (id_locataire,)).fetchone()
    id_bien = (loc['id_bien_affecte'] or '') if loc else ''
    if not id_bien:
        somme = sum(int(lg.get('quote_part_locataire') or 0) for lg in lignes if int(lg.get('recuperable', 1)) == 1)
        return {'total': somme, 'detail': [], 'points': [], 'teom': None}
    _, cle_stockee = _ventilation_et_cle(conn, id_locataire, annee)
    cle = cle_stockee if cle_teom_pdm is _CLE_AUTO else cle_teom_pdm
    lecture = lire_charges_recuperables(conn, [id_bien], annee)[id_bien]
    commercial = _bail_commercial(conn, id_locataire)
    return composer_charges_reelles(lecture, lire_quote_part(loc['quote_part']),
                                    calculer_prorata_temporis(id_locataire, annee), cle, lignes, annee, commercial)

def composer_pour_enregistrement(id_locataire, annee, lignes, cle_teom_pdm=_CLE_AUTO):
    """Documentation retirée de la version publique."""
    from db.regularisation_points import annoter_plancher
    with get_db_context() as conn:
        composition = _composer_conn(conn, id_locataire, annee, lignes, cle_teom_pdm)
        composition['points'] = annoter_plancher(composition['points'], conn)
    return composition

def calculer_charges_reelles_batch(id_bien_list, annee):
    """Documentation retirée de la version publique."""
    if not id_bien_list:
        return {}
    with get_db_context() as conn:
        return lire_charges_recuperables(conn, id_bien_list, annee)

def _cle_reprise(conn, id_locataire, annee):
    """Documentation retirée de la version publique."""
    loc = conn.execute("SELECT id_bien_affecte FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    bien = (loc['id_bien_affecte'] or '') if loc else ''
    for prec in conn.execute("""
            SELECT annee, cle_teom_pdm FROM regularisations_charges
            WHERE id_locataire = ? AND annee < ? AND cle_teom_pdm IS NOT NULL AND (archive = 0 OR archive IS NULL)
            ORDER BY annee DESC""", (id_locataire, int(annee))).fetchall():
        y = int(prec['annee'])
        lignes = conn.execute("""
            SELECT id_bien FROM historique_occupation
            WHERE id_locataire = ? AND date_debut <= ? AND (COALESCE(date_fin, '') = '' OR date_fin >= ?)
        """, (id_locataire, f'{y}-12-31', f'{y}-01-01')).fetchall()
        biens_de_l_epoque = {r['id_bien'] for r in lignes}
        if biens_de_l_epoque and bien not in biens_de_l_epoque:
            continue
        cle = int(prec['cle_teom_pdm'])
        return {'annee': y, 'cle_pdm': cle, 'libelle': format_cle_teom(cle),
                'texte': format_cle_teom(cle).replace(' %', '')}
    return None

def contexte_proposition_charges(id_locataire, annee, cle_saisie=None):
    """Documentation retirée de la version publique."""
    annee_txt = str(annee or '').strip()
    if not id_locataire or not annee_txt.isdecimal() or not (1900 <= int(annee_txt) <= 2200):
        return {'proposition': None, 'cle_teom_saisie': cle_saisie or '', 'cle_teom_reprise': None}
    with get_db_context() as conn:
        if cle_saisie is None:
            _, cle = _ventilation_et_cle(conn, id_locataire, annee_txt)
            texte = format_cle_teom(cle).replace(' %', '')
        else:
            texte = cle_saisie
            try:
                cle = lire_cle_teom(cle_saisie)
            except ValueError:
                cle = None
        reprise = _cle_reprise(conn, id_locataire, annee_txt) if cle is None else None
    return {'proposition': calculer_charges_reelles(id_locataire, int(annee_txt), cle_teom_pdm=cle),
            'cle_teom_saisie': texte, 'cle_teom_reprise': reprise}

def get_preview_regularisations(annee, ecartes=None):
    """Documentation retirée de la version publique."""
    from db.revision_irl import est_regime_commercial
    from db.regularisation_points import annoter_plancher
    from services.annees_regularisation import loyers_a_creer, provisions_retenues
    with get_db_context() as conn:

        provisions = lire_provisions(conn, annee)
        marques_loc = ','.join('?' * len(provisions)) or "''"
        lignes = [dict(r) for r in conn.execute(f"""
            SELECT l.id_locataire, l.identite_complete,
                   l.id_bien_affecte, l.type_charges,
                   l.quote_part_charges                  AS quote_part,
                   b.adresse_complete, b.regime_location
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            WHERE l.id_locataire IN ({marques_loc})
            ORDER BY l.identite_complete
        """, list(provisions)).fetchall()]

        from services.mention_decompte import raison_sans_regularisation
        raisons = {l['id_locataire']: raison_sans_regularisation(l['id_locataire']) for l in lignes}
        if ecartes is not None:
            ecartes.extend((l['identite_complete'], raisons[l['id_locataire']])
                           for l in lignes if raisons[l['id_locataire']])
        lignes = [l for l in lignes if not raisons[l['id_locataire']]]
        for l in lignes:
            l['charges_appelees'] = provisions[l['id_locataire']]['total']
            l['nb_mois'] = provisions[l['id_locataire']]['nb_mois']
            incomplet = provisions[l['id_locataire']].get('incomplet')
            l['loyer_incomplet'] = '' if incomplet is None else ' '.join(filter(None, (incomplet, loyers_a_creer(l['id_locataire'], annee))))

        existantes = {r['id_locataire']: r for r in [dict(x) for x in conn.execute(
            "SELECT * FROM regularisations_charges WHERE annee=? "
            "AND (archive = 0 OR archive IS NULL)", (annee,)
        ).fetchall()]}
        vus = {id_loc: empreinte_vu_du_guide(conn, r) for id_loc, r in existantes.items()}

        retenues = {id_loc: provisions_retenues(r, provisions.get(id_loc)) for id_loc, r in existantes.items()}

        ventilations = {}
        ids_reg_existants = [r['id_reg'] for r in existantes.values() if r['id_reg']]
        if ids_reg_existants:
            marques = ','.join('?' * len(ids_reg_existants))
            for row in conn.execute(f"""
                SELECT id_reg,
                       COUNT(*) AS nb_lignes,
                       COALESCE(SUM(CASE WHEN COALESCE(recuperable, 1) = 1
                                         THEN quote_part_locataire ELSE 0 END), 0)
                           AS total_recuperable
                FROM regularisation_lignes
                WHERE id_reg IN ({marques})
                GROUP BY id_reg
            """, ids_reg_existants).fetchall():
                ventilations[row['id_reg']] = (
                    int(row['nb_lignes']), int(row['total_recuperable'])
                )

    biens_sans_reg = list({
        l['id_bien_affecte'] for l in lignes
        if l['id_bien_affecte'] and l['id_locataire'] not in existantes
    })
    charges_batch = calculer_charges_reelles_batch(biens_sans_reg, annee)

    result = []
    for l in lignes:
        id_loc = l['id_locataire']
        ex     = existantes.get(id_loc)

        charges_reelles_detail = []
        charges_reelles_points = []
        total_compose = None
        if ex:
            charges_reelles_calc = ex['charges_reelles']
            ecart_calc           = ex['ecart']
            if retenues[id_loc] != int(ex['charges_appelees'] or 0):
                ecart_calc = int(ex['charges_reelles'] or 0) - retenues[id_loc]

            calcul_ex = calculer_charges_reelles(id_loc, annee)
            charges_reelles_points = calcul_ex['points']
            total_compose = calcul_ex['total']
        else:

            id_bien = l.get('id_bien_affecte') or ''

            quote_part = lire_quote_part(l.get('quote_part'))
            prorata = calculer_prorata_temporis(id_loc, annee)
            compose = composer_charges_reelles(
                charges_batch.get(id_bien), quote_part, prorata, None, None, annee,
                est_regime_commercial(l.get('regime_location')))
            compose['points'] = annoter_plancher(compose['points'])
            charges_reelles_detail = [
                {'categorie': d['categorie'], 'montant': d['montant']} for d in compose['detail']]
            charges_reelles_points = compose['points']
            charges_reelles_calc = compose['total']
            charges_app = int(l.get('charges_appelees') or 0)
            ecart_calc = charges_reelles_calc - charges_app if charges_reelles_calc > 0 else None
        nb_ventile, total_ventile = ventilations.get(
            ex['id_reg'] if ex else None, (0, 0))
        result.append({
            'id_locataire':     id_loc,
            'identite':         l['identite_complete'],
            'adresse':          l['adresse_complete'] or '',

            'charges_appelees': retenues[id_loc] if ex else int(l['charges_appelees'] or 0),
            'charges_appelees_dossier': int(ex['charges_appelees'] or 0) if ex else None,
            'ecart_dossier':    ex['ecart'] if ex else None,
            'charges_appelees_loyers': int(l['charges_appelees'] or 0),
            'loyer_incomplet':  l['loyer_incomplet'],
            'date_reg':         (ex['date_reg'] or '') if ex else '',
            'vu':               vus.get(id_loc) or empreinte_vu_du_guide(None, None),
            'base':             {'charges_reelles': int(ex['charges_reelles'] or 0), 'statut': ex['statut'] or '',
                                 'notes': ex['notes'] or '', 'date_reg': ex['date_reg'] or ''} if ex else None,
            'charges_reelles':  charges_reelles_calc,
            'charges_reelles_detail': charges_reelles_detail,
            'charges_reelles_points': charges_reelles_points,
            'ecart':            ecart_calc,
            'statut':           ex['statut'] if ex else 'A régulariser',

            'notes':            (ex['notes'] or '') if ex else '',
            'id_reg':           ex['id_reg'] if ex else None,
            'nb_mois':          l['nb_mois'],
            'deja_saisie':      ex is not None,

            'nb_lignes_ventilation': nb_ventile,
            'total_ventile':         total_ventile,
            'total_ventile_compose': total_compose if nb_ventile else None,
        })
    return result

def _refus_collision_regularisation(existe, id_loc, annee):
    """Documentation retirée de la version publique."""
    if existe is None:
        return None
    annee_existante = existe['annee']
    if not str(annee_existante).lstrip('-').isdigit():
        return 'année illisible sur la ligne existante'
    if existe['id_locataire'] != id_loc or int(annee_existante) != int(annee):
        return 'id_reg déjà utilisé par un autre locataire/année'
    return None

def ligne_ecrite_par_le_guide(conn, id_loc, annee, id_reg_poste):
    """Documentation retirée de la version publique."""
    existe = conn.execute(
        "SELECT id_reg, id_locataire, annee, charges_reelles, "
        "       statut_rapprochement, archive, date_reg, charges_appelees, statut, notes, date_envoi_decompte, ecart, "
        "       charges_appelees_modifiee_manuellement "
        "FROM regularisations_charges WHERE id_reg=?", (id_reg_poste,)
    ).fetchone()
    if _refus_collision_regularisation(existe, id_loc, annee):
        return existe

    ligne_active = conn.execute(
        "SELECT id_reg, id_locataire, annee, charges_reelles, "
        "       statut_rapprochement, archive, date_reg, charges_appelees, statut, notes, date_envoi_decompte, ecart, "
        "       charges_appelees_modifiee_manuellement "
        "FROM regularisations_charges "
        "WHERE id_locataire=? AND annee=? AND archive=0",
        (id_loc, int(annee))
    ).fetchone()

    if ligne_active is not None and (existe is None or existe['id_reg'] != ligne_active['id_reg']):
        return ligne_active
    return existe

def empreinte_vu_du_guide(conn, dossier, saisie=None, montre=None):
    """Documentation retirée de la version publique."""
    import hashlib
    import json

    def condense(valeurs):
        return hashlib.sha256(json.dumps(valeurs).encode('utf-8')).hexdigest()[:32]

    def saisissable(montant, statut, notes):
        return condense([montant, statut or '', (notes or '').replace('\r\n', '\n')])

    if montre is not None:
        return saisissable(*montre)
    if dossier is None or dossier['archive'] not in (0, None):
        return f"{saisissable(None, 'A régulariser', '')}.neuf"
    d = dict(dossier)
    if saisie is not None:
        d['charges_reelles'] = saisie['charges_reelles']
        d['statut'] = saisie['statut']
        if saisie['notes'] is not None:
            d['notes'] = saisie['notes']
    postes = [list(p) for p in conn.execute(
        "SELECT ordre, poste, poste_libre, poste_parent, recuperable, montant_total_syndic, quote_part_locataire, notes, "
        "nature_fiscale FROM regularisation_lignes WHERE id_reg=? ORDER BY ordre, id_ligne", (d['id_reg'],)).fetchall()]
    etat = condense([d['id_reg'], int(d['charges_appelees'] or 0), int(d['charges_reelles'] or 0), d['statut'] or '',
                     (d['notes'] or '').replace('\r\n', '\n'), d['date_reg'] or '', d['date_envoi_decompte'] or '',
                     postes])
    return f"{saisissable(int(d['charges_reelles'] or 0), d['statut'], d['notes'])}.{etat}"

def sauvegarder_regularisations_groupees(annee, lignes):
    """Documentation retirée de la version publique."""
    from db.regularisation_points import annoter_plancher
    from services.annees_regularisation import provisions_retenues
    from services.mention_decompte import raison_sans_regularisation
    crees, maj = 0, 0
    loyers_du_jour = None
    regularisations_traitees = []

    sans_regularisation = {l['id_locataire']: raison_sans_regularisation(l['id_locataire']) for l in lignes}
    with get_db_context(commit=True) as conn:
        for l in lignes:
            id_loc  = l['id_locataire']
            non_touchee = l.get('non_touchee')
            if sans_regularisation.get(id_loc):
                if non_touchee:
                    continue
                _nom = conn.execute("SELECT identite_complete FROM locataires WHERE id_locataire=?", (id_loc,)).fetchone()
                regularisations_traitees.append({
                    'id_reg':            l.get('id_reg') or f"REG-{annee}-{id_loc}",
                    'id_locataire':      id_loc,
                    'identite_complete': (_nom['identite_complete'] if _nom else None) or id_loc,
                    'cree':              False,
                    'refus':             sans_regularisation[id_loc],
                })
                continue
            c_reel  = int(l.get('charges_reelles') or 0)
            c_appel = int(l.get('charges_appelees') or 0)

            id_reg  = l.get('id_reg') or f"REG-{annee}-{id_loc}"
            statut  = l.get('statut', 'A régulariser')
            notes   = l.get('notes')

            date_reg_guide = l.get('date_reg') or ''

            identite_row = conn.execute(
                "SELECT identite_complete FROM locataires WHERE id_locataire=?",
                (id_loc,)
            ).fetchone()

            if identite_row is None:
                regularisations_traitees.append({
                    'id_reg':            id_reg,
                    'id_locataire':      id_loc,
                    'identite_complete': id_loc,
                    'cree':              False,
                    'refus':             'locataire inconnu',
                })
                continue

            existe = ligne_ecrite_par_le_guide(conn, id_loc, annee, id_reg)

            refus_collision = _refus_collision_regularisation(existe, id_loc, annee)
            if refus_collision:
                regularisations_traitees.append({
                    'id_reg':            id_reg,
                    'id_locataire':      id_loc,
                    'identite_complete': identite_row[0],
                    'cree':              False,
                    'refus':             refus_collision,
                })
                continue

            if existe is not None:
                id_reg = existe['id_reg']

            actif = existe if existe is not None and existe['archive'] in (0, None) else None
            if non_touchee and (actif is None or l['vu'].endswith('.neuf')):
                continue
            vu_base = empreinte_vu_du_guide(conn, actif)
            if actif is not None and (non_touchee or empreinte_vu_du_guide(conn, actif, {
                    'charges_reelles': c_reel, 'statut': statut, 'notes': notes}) == vu_base):

                entree = {'id_reg': id_reg, 'id_locataire': id_loc, 'identite_complete': identite_row[0],
                          'cree': False}

                if (statut == 'Régularisé' and actif['statut'] == 'Régularisé' and date_reg_guide
                        and not (actif['date_reg'] or '').strip() and l.get('vu') in (None, vu_base)):
                    conn.execute("UPDATE regularisations_charges SET date_reg=? WHERE id_reg=?",
                                 (date_reg_guide, id_reg))
                    entree['date_ajoutee'] = True
                    maj += 1
                else:
                    entree['inchange'] = True
                regularisations_traitees.append(entree)
                continue
            if l.get('vu') is not None and l['vu'] != vu_base:
                regularisations_traitees.append({
                    'id_reg': id_reg, 'id_locataire': id_loc, 'identite_complete': identite_row[0], 'cree': False,
                    'refus': "dossier modifié ailleurs depuis l'ouverture du guide", 'perime': True,
                })
                continue
            if loyers_du_jour is None:
                loyers_du_jour = lire_provisions(conn, annee)

            if actif is None and l.get('vu') is not None and c_appel != loyers_du_jour.get(id_loc, {'total': 0})['total']:
                regularisations_traitees.append({
                    'id_reg': id_reg, 'id_locataire': id_loc, 'identite_complete': identite_row[0], 'cree': False,
                    'refus': "loyers changés depuis l'ouverture du guide", 'perime': True,
                })
                continue
            if actif is not None:
                c_appel = provisions_retenues(dict(actif), loyers_du_jour.get(id_loc))
                if notes is None:
                    notes = actif['notes']
            elif notes is None:
                notes = ''
            ecart = c_reel - c_appel

            date_ancienne = actif['date_reg'] if actif is not None else ''
            date_a_ecrire = date_ancienne
            if statut == 'Régularisé' and date_reg_guide and (
                    not (date_ancienne or '').strip() or (actif is not None and actif['statut'] != 'Régularisé')):
                date_a_ecrire = date_reg_guide

            ventil = conn.execute(
                "SELECT COUNT(*) AS nb, "
                "       COALESCE(SUM(CASE WHEN COALESCE(recuperable, 1) = 1 "
                "                         THEN quote_part_locataire ELSE 0 END), 0) "
                "           AS total, "

                "       COALESCE(SUM(CASE WHEN COALESCE(recuperable, 1) = 0 "
                "                          AND nature_fiscale IS NOT 'non_deductible' "
                "                         THEN 1 ELSE 0 END), 0) AS nb_non_recup, "
                "       COALESCE(SUM(CASE WHEN COALESCE(recuperable, 1) = 0 "
                "                          AND nature_fiscale IS NOT 'non_deductible' "
                "                         THEN quote_part_locataire ELSE 0 END), 0) "
                "           AS total_non_recup "
                "FROM regularisation_lignes WHERE id_reg=?", (id_reg,)
            ).fetchone()

            reactivation = existe is not None and existe['archive'] not in (0, None)
            nb_ventile = int(ventil['nb']) if ventil else 0
            lignes_a_effacer = 0
            totaux_attendus = {int(ventil['total'])} if ventil else set()
            stockees = [dict(r) for r in conn.execute(
                "SELECT * FROM regularisation_lignes WHERE id_reg=?", (id_reg,)).fetchall()] if nb_ventile else []

            composition = _composer_conn(conn, id_loc, annee, stockees)
            if nb_ventile > 0:
                totaux_attendus.add(int(composition['total']))
            points_bloquants = [p['message'] for p in annoter_plancher(composition['points'], conn)
                                if p['niveau'] == NIVEAU_BLOQUANT]

            au_total_garde = actif is not None and c_reel == int(actif['charges_reelles'] or 0)
            if au_total_garde:
                totaux_attendus.add(c_reel)

            if nb_ventile > 0 and statut == 'Régularisé' and au_total_garde and actif['statut'] != 'Régularisé':
                teom_avis = composition.get('teom')
                donnes = {int(composition['total']), int(ventil['total']),
                          int(ventil['total']) + int(teom_avis['montant'] if teom_avis else 0)}
                if c_reel not in donnes:
                    from helpers import montant_fr
                    enregistre = int(existe['charges_reelles'] or 0) if existe is not None else 0
                    regularisations_traitees.append({
                        'id_reg': id_reg, 'id_locataire': id_loc, 'identite_complete': identite_row[0], 'cree': False,
                        'refus': f"statut « Régularisé » refusé : le détail donne {montant_fr(composition['total'])}, "
                                 f"le dossier est enregistré à {montant_fr(enregistre)}",
                        'detail_a_mettre_a_jour': True, 'total_detail': int(composition['total']),
                        'total_enregistre': enregistre,
                    })
                    continue
            if nb_ventile > 0 and c_reel not in totaux_attendus:
                if reactivation or l.get('remplacer_ventilation'):
                    lignes_a_effacer = nb_ventile
                else:
                    regularisations_traitees.append({
                        'id_reg':            id_reg,
                        'id_locataire':      id_loc,
                        'identite_complete': identite_row[0],
                        'cree':              False,
                        'refus':             'ventilation détaillée à confirmer',
                        'nb_lignes_ventilation': nb_ventile,
                        'total_ventile':     int(ventil['total']),
                    })
                    continue

            if statut == 'Régularisé' and points_bloquants:
                regularisations_traitees.append({
                    'id_reg': id_reg, 'id_locataire': id_loc, 'identite_complete': identite_row[0], 'cree': False,
                    'refus': 'statut « Régularisé » refusé, point bloquant à lever : ' + ' / '.join(points_bloquants),
                })
                continue

            if existe is not None:

                statut_rappr_existant = existe['statut_rapprochement']
                degrade = bool(
                    c_reel != int(existe['charges_reelles'] or 0)
                    and statut_rappr_existant
                    and statut_rappr_existant != 'non_rapproche'
                )
                if degrade:
                    conn.execute("""
                        UPDATE regularisations_charges
                        SET annee=?, id_locataire=?, charges_appelees=?,
                            charges_reelles=?, ecart=?, statut=?, notes=?,
                            date_reg=?,
                            archive=0, date_archive=NULL,
                            statut_rapprochement='ecart_a_verifier'
                        WHERE id_reg=?
                    """, (int(annee), id_loc, c_appel, c_reel, ecart, statut,
                          notes, date_a_ecrire, id_reg))
                else:
                    conn.execute("""
                        UPDATE regularisations_charges
                        SET annee=?, id_locataire=?, charges_appelees=?,
                            charges_reelles=?, ecart=?, statut=?, notes=?,
                            date_reg=?,
                            archive=0, date_archive=NULL
                        WHERE id_reg=?
                    """, (int(annee), id_loc, c_appel, c_reel, ecart, statut,
                          notes, date_a_ecrire, id_reg))
            else:
                conn.execute("""
                    INSERT INTO regularisations_charges
                      (id_reg, annee, id_locataire, charges_appelees,
                       charges_reelles, ecart, statut, notes, date_reg)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (id_reg, int(annee), id_loc, c_appel, c_reel, ecart,
                      statut, notes, date_a_ecrire))
            anciennes = ''
            if reactivation:
                from db.quittances_presentation import date_jj_mm_aaaa
                from helpers import montant_fr
                anciennes = ', '.join(
                    f"{libelle} le {date_jj_mm_aaaa(existe[colonne])}"
                    for colonne, libelle in (('date_reg', 'régularisation'), ('date_envoi_decompte', 'envoi du décompte'))
                    if existe[colonne])
                conn.execute("UPDATE regularisations_charges SET date_envoi_decompte='', delai_legal_respecte=NULL "
                             "WHERE id_reg=?", (id_reg,))

                conn.execute(
                    "INSERT INTO journal_audit (type_action, entite_type, entite_id, description) "
                    "VALUES ('REACTIVER', 'regularisation', ?, ?)",
                    (id_reg, "Régularisation réactivée par le guide (elle était archivée). Anciennes dates effacées : "
                             f"{anciennes or 'aucune'}. Total d'avant : {montant_fr(existe['charges_reelles'])}, écart "
                             f"d'avant : {montant_fr(existe['ecart'])}."))
            if lignes_a_effacer:

                conn.execute(
                    "DELETE FROM regularisation_lignes WHERE id_reg=?", (id_reg,)
                )
            regularisations_traitees.append({
                'id_reg':            id_reg,
                'id_locataire':      id_loc,
                'identite_complete': identite_row[0],
                'cree':              existe is None,

                'ventilation_effacee': lignes_a_effacer,
                'ventilation_effacee_sans_confirmation': bool(
                    lignes_a_effacer and reactivation
                    and not l.get('remplacer_ventilation')),

                'reactivation': bool(reactivation),
                'anciennes': anciennes,
                'date_ajoutee': bool(actif is not None and actif['statut'] == 'Régularisé'
                                     and not (actif['date_reg'] or '').strip() and date_a_ecrire),
                'points_bloquants': points_bloquants,

                'non_recup_efface':        int(ventil['nb_non_recup']) if lignes_a_effacer else 0,
                'non_recup_efface_montant': int(ventil['total_non_recup']) if lignes_a_effacer else 0,
            })
            if existe is not None:
                maj += 1
            else:
                crees += 1
    return crees, maj, regularisations_traitees

CATEGORIE_DEPENSE_REGULARISATION = 'Charges de copropriété'

def calculer_part_non_recuperee(reg):
    """Documentation retirée de la version publique."""
    charges_appelees = int(reg.get('charges_appelees') or 0)
    charges_reelles = int(reg.get('charges_reelles') or 0)
    return max(0, charges_reelles - charges_appelees)

def get_depense_generee_pour_regularisation(id_reg):
    """Documentation retirée de la version publique."""
    return fetchone(
        """
        SELECT * FROM depenses
        WHERE id_regularisation_source = ?
          AND COALESCE(archive, 0) = 0
        ORDER BY id_depense
        LIMIT 1
        """,
        (id_reg,),
    )

def resoudre_cible_depense_regularisation(reg):
    """Documentation retirée de la version publique."""
    loc = fetchone(
        """
        SELECT l.id_bien_affecte AS id_bien, b.adresse_complete AS adresse_bien,
               b.id_societe AS id_societe, s.nom_societe AS nom_societe,
               s.regime_fiscal AS regime_fiscal_societe
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE l.id_locataire = ?
        """,
        (reg.get('id_locataire'),),
    )
    id_bien = (loc['id_bien'] if loc else '') or ''
    id_societe = (loc['id_societe'] if loc else '') or ''
    if not id_bien or not id_societe:
        return None
    return {
        'id_bien':               id_bien,
        'adresse_bien':          (loc['adresse_bien'] or '') if loc else '',
        'id_societe':            id_societe,
        'nom_societe':           (loc['nom_societe'] or '') if loc else '',
        'regime_fiscal_societe': (loc['regime_fiscal_societe'] or '') if loc else '',
    }

def resoudre_date_projetee_depense_regularisation(reg):
    """Documentation retirée de la version publique."""
    date_reg = (reg.get('date_reg') or '').strip()
    return date_reg or date.today().isoformat()

def resoudre_annees_a_verifier_regularisation(reg):
    """Documentation retirée de la version publique."""
    annee_reg = int(reg.get('annee') or 0)
    date_projetee = resoudre_date_projetee_depense_regularisation(reg)
    annee_texte = date_projetee[:4]
    annee_projetee = int(annee_texte) if annee_texte.isdigit() else annee_reg
    return sorted({annee_reg, annee_projetee})

def get_depenses_copro_existantes(id_bien, annees):
    """Documentation retirée de la version publique."""
    annees_str = sorted({str(int(a)) for a in annees if a not in (None, '')})
    if not annees_str:
        return {
            'nb': 0, 'total': 0, 'annees': [],
            'nb_copro': 0, 'total_copro': 0,
            'nb_recuperable': 0, 'total_recuperable': 0,
        }
    placeholders = ','.join('?' for _ in annees_str)

    row_copro = fetchone(
        f"""
        SELECT COUNT(*) AS nb, COALESCE(SUM(montant), 0) AS total
        FROM depenses
        WHERE id_bien = ?
          AND categorie = ?
          AND strftime('%Y', date_depense) IN ({placeholders})
          AND COALESCE(archive, 0) = 0
        """,
        (id_bien, CATEGORIE_DEPENSE_REGULARISATION, *annees_str),
    )
    nb_copro = int(row_copro['nb']) if row_copro else 0
    total_copro = int(row_copro['total']) if row_copro else 0

    from db.fiscal._commun import sort_categorie, SORT_NON_DEDUCTIBLE  # noqa: PLC0415
    lignes_recup = fetchall(
        f"""
        SELECT categorie, montant
        FROM depenses
        WHERE id_bien = ?
          AND categorie != ?
          AND COALESCE(recuperable, 0) = 1
          AND strftime('%Y', date_depense) IN ({placeholders})
          AND COALESCE(archive, 0) = 0
        """,
        (id_bien, CATEGORIE_DEPENSE_REGULARISATION, *annees_str),
    )
    lignes_recup = [r for r in lignes_recup
                    if sort_categorie(r['categorie'], regle_teom=False, pour_deduction=False)[0] != SORT_NON_DEDUCTIBLE]
    nb_recuperable = len(lignes_recup)
    total_recuperable = sum(int(r['montant'] or 0) for r in lignes_recup)

    return {
        'nb':                nb_copro + nb_recuperable,
        'total':             total_copro + total_recuperable,
        'annees':            [int(a) for a in annees_str],
        'nb_copro':          nb_copro,
        'total_copro':       total_copro,
        'nb_recuperable':    nb_recuperable,
        'total_recuperable': total_recuperable,
    }

def generer_depense_pour_regularisation(id_reg):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale  # noqa: PLC0415
    from db.constats_charges import proposer_depart, date_fr  # noqa: PLC0415
    from db.fiscal._commun import euros_fr  # noqa: PLC0415

    reg = get_regularisation(id_reg)
    if not reg:
        return False, "Régularisation introuvable.", None

    if int(reg.get('archive') or 0) == 1:
        return False, (
            "Cette régularisation est archivée — aucune déduction n'en est tirée."
        ), None

    if (reg.get('statut') or '') != 'Régularisé':
        return False, (
            "La régularisation doit être au statut « Régularisé » avant d'en tirer une déduction."
        ), None

    depart = date_depart_fiscale(reg.get('id_locataire'))
    if not depart:
        return False, (
            "Aucune dépense déductible n'est générée : un locataire en place n'ouvre aucune déduction. Le "
            "complément de charges refacturé au locataire n'est pas une charge du bailleur ; seules les charges "
            "non remboursées au 31 décembre de l'année du départ se déduisent (BOFiP BOI-RFPI-BASE-20-40 §30)."
        ), None

    annee_depart = int(depart[:4])
    proposition = proposer_depart(reg.get('id_locataire'), annee_depart)['proposition']

    fin_message = (f"(proposition : {euros_fr(proposition)} ; vous validez le montant retenu, 0,00 € si rien n'est à déduire)."
                   if proposition is not None else
                   "(aucune proposition pour un bien géré par une agence ; vous validez le montant retenu, 0,00 € si rien "
                   "n'est à déduire).")
    return False, (
        f"Aucune dépense n'est générée : ce locataire est parti le {date_fr(depart)}. La déduction se constate en "
        f"{annee_depart}, sur la carte « Charges non récupérées (ligne 225) » de la déclaration 2072 de la société "
        + fin_message
    ), None

def _ligne_sommes_dues(loc, sommes):
    """Documentation retirée de la version publique."""
    mois = sorted({m.mois for m in sommes['mois_loyer']})
    mois_restitution = sorted({m.mois for m in sommes['restitutions']})
    if mois:
        mois_concernes = ', '.join(mois)
    elif sommes['arriere_ouverture'] > 0:
        mois_concernes = 'arriéré antérieur'
    elif (sommes['regularisation'] or {}).get('montant', 0) > 0:
        mois_concernes = f"régularisation des charges de {sommes['regularisation']['annee']}"
    else:
        mois_concernes = 'somme à restituer'
    return {
        **{cle: loc[cle] for cle in loc.keys()},
        'nb_mois': sommes['nb_mois'],
        'montant_du': sommes['total_du'],
        'mois_concernes': mois_concernes,
        'mois_liste': mois,
        'mois_restitution': mois_restitution,
        'plus_ancien': sommes['plus_ancien'],
        'arriere_ouverture': sommes['arriere_ouverture'],
        'loyers_charges': sommes['loyers_charges'],
        'total_restitution': sommes['total_restitution'],
        'depot_a_verifier': sommes['depot_a_verifier'],
        'regul_retenue': sommes['regul_retenue'],
    }

def _sql_perimetre_relance():
    """Documentation retirée de la version publique."""
    return f"COALESCE(b.gestion_deleguee, 0) = 0 AND {_sql_mode_suivi_locatif()}"

def ids_locataires_perimetre_relance(conn=None):
    """Documentation retirée de la version publique."""
    requete = f"""
        SELECT l.id_locataire FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE {_sql_perimetre_relance()}"""
    if conn is None:
        with get_db_context() as connexion:
            return {ligne[0] for ligne in connexion.execute(requete).fetchall()}
    return {ligne[0] for ligne in conn.execute(requete).fetchall()}

def _dernier_mois_reclame(loc, dernier_mois_echu=None):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    from db.operations import get_date_sortie_effective
    from db.ventilation_loyers import dernier_mois_exigible
    echu = dernier_mois_echu or dernier_mois_exigible(loc)
    if loc is None or loc['statut_locataire'] != 'Sorti':
        return echu
    depart = _date_bail_lisible(get_date_sortie_effective(loc['id_locataire']))
    entree = _date_bail_lisible(loc['date_entree_bail'])
    if depart is None or (entree and depart < entree):
        return echu
    return min(echu, max(depart.isoformat(), analyser_fin_bail(dict(loc), avec_points=False)['fin'] or '')[:7])

def _regularisation_du_depart(id_locataire, depart):
    """Documentation retirée de la version publique."""
    from db.operations import date_depart_fiscale
    from services.annees_regularisation import regularisation_reclamee
    sortie = ({'depart': depart.isoformat(), 'motif': None, 'date_fin': None}
              if date_depart_fiscale(id_locataire) else None)
    try:
        return regularisation_reclamee(id_locataire, depart.year, sortie)
    except RefusMetier as refus:
        logging.warning('Relance sans la régularisation (%s) : %s', id_locataire, refus)
        return None, ''

def _avec_le_depot(conn, loc, depart, sommes):
    """Documentation retirée de la version publique."""
    sommes = {**sommes, 'parti': depart is not None, 'total_avant_depot': sommes['total_du'], 'regularisation': None, 'depot_deduit': 0,
              'depot': None, 'depot_a_verifier': '', 'regul_retenue': ''}
    if depart is None:
        return sommes
    from db.depot_garantie import deduire_depot, lire_depot, question_du_solde
    regularisation, regul_retenue = _regularisation_du_depart(loc['id_locataire'], depart)
    loyers = sommes['total_du']
    du = loyers - sommes['credit'] + (regularisation['montant'] if regularisation else 0)
    sommes.update(regularisation=regularisation, regul_retenue=regul_retenue, total_avant_depot=max(0, du), total_du=max(0, du))
    if du > 0:
        depot = lire_depot(conn, loc)
        deduit = deduire_depot(depot, du) or 0
        a_verifier = depot['diagnostic']
        if regularisation and deduit < du and not a_verifier:
            a_verifier = question_du_solde(depot['ligne'], loyers, {**regularisation, 'montant_regul': regularisation['montant']})
        sommes.update(depot_deduit=deduit, depot=depot, depot_a_verifier=a_verifier or '', total_du=max(0, du - deduit))
    if not sommes['total_du']:
        sommes.update(mois_loyer=(), restitutions=(), restitutions_detail=[], nb_mois=0, plus_ancien=None)
    return sommes

def _sommes_reclamees(conn, id_locataire, dernier_mois_echu=None):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import dernier_jour_du, loyers_dus
    from db.operations import get_date_sortie_effective
    from db.ventilation_loyers import dernier_mois_exigible, sommes_dues, sommes_dues_locataire, ventiler_paiements
    loc = conn.execute("SELECT * FROM locataires WHERE id_locataire = ?", (id_locataire,)).fetchone()
    sorti_le = None
    if loc is not None and loc['statut_locataire'] == 'Sorti':
        depart = _date_bail_lisible(get_date_sortie_effective(id_locataire))
        entree = _date_bail_lisible(loc['date_entree_bail'])
        if depart and not (entree and depart < entree):
            sorti_le = depart
            loyers = conn.execute("SELECT f.* FROM flux_financiers f WHERE f.id_locataire = ? AND f.archive = 0",
                                  (id_locataire,)).fetchall()
            try:
                dus = loyers_dus(id_locataire, loyers, depart.isoformat(), conn=conn)
            except RefusMetier as refus:
                logging.warning('Relance sur les loyers non ramenés (%s) : %s', id_locataire, refus)
            else:
                ventilation = ventiler_paiements(dus, int(loc['solde_ouverture'] or 0), mois_reprise=loc['mois_reprise'])
                echu = dernier_mois_echu or dernier_mois_exigible(loc)
                if not dernier_mois_echu and any((f['mois_facturation'] or '') > echu for f in dus):
                    echu = dernier_mois_exigible(loc, dernier_du=dernier_jour_du(id_locataire, depart.isoformat(), conn=conn)['date'])
                return _avec_le_depot(conn, loc, sorti_le, sommes_dues(ventilation, echu))
    sommes = sommes_dues_locataire(id_locataire, conn=conn,
                                   dernier_mois_echu=_dernier_mois_reclame(loc, dernier_mois_echu))
    return None if sommes is None else _avec_le_depot(conn, loc, sorti_le, sommes)

def lister_sommes_dues(id_societe=None, *, perimetre_relance=True, dernier_mois_echu=None, avec_regul_retenue=False):
    """Documentation retirée de la version publique."""
    filtre = ""
    params = []
    if perimetre_relance:
        filtre += f" AND {_sql_perimetre_relance()}"
    if id_societe:
        filtre += " AND b.id_societe = ?"
        params.append(id_societe)
    lignes = []
    with get_db_context() as conn:
        locataires = conn.execute(f"""
            SELECT l.id_locataire, l.identite_complete, l.email_contact,
                   b.adresse_complete, s.nom_societe, s.adresse_siege, s.representant_legal,
                   {_sql_mode_suivi_effectif()} AS mode_suivi
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE (COALESCE(l.solde_ouverture, 0) <> 0
                   OR EXISTS (SELECT 1 FROM flux_financiers f
                              WHERE f.id_locataire = l.id_locataire AND {sql_flux_vivant('f')}))
              {filtre}
        """, params).fetchall()
        for loc in locataires:
            sommes = _sommes_reclamees(conn, loc['id_locataire'], dernier_mois_echu)
            if sommes is not None and (sommes['total_du'] > 0 or (avec_regul_retenue and sommes['regul_retenue'])):
                lignes.append(_ligne_sommes_dues(loc, sommes))
    lignes.sort(key=lambda r: (-r['montant_du'], r['identite_complete'] or '', r['id_locataire']))
    return lignes

def sommes_dues_suivies(id_locataire, *, dernier_mois_echu=None):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        suivi = conn.execute(f"""
            SELECT 1 FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE l.id_locataire = ? AND {_sql_mode_suivi_locatif()}
        """, (id_locataire,)).fetchone()
        if suivi is None:
            return None
        return _sommes_reclamees(conn, id_locataire, dernier_mois_echu)

def get_impayes(id_societe=None, *, avec_regul_retenue=False):
    """Documentation retirée de la version publique."""
    return lister_sommes_dues(id_societe, avec_regul_retenue=avec_regul_retenue)

def calculer_prorata_loyer(locataire, mois_str):
    """Documentation retirée de la version publique."""
    import calendar as _cal
    from datetime import date as _date

    loyer_base, charges = get_montants_appel_locataire(locataire)

    try:
        annee, mois = int(mois_str[:4]), int(mois_str[5:7])
    except (ValueError, IndexError, TypeError):
        return {'appliquer': False}

    jours_total        = _cal.monthrange(annee, mois)[1]

    premier_jour, dernier_jour, mentions = 1, jours_total, []
    raison, date_ref = 'dernier_mois', ''

    date_entree_str = locataire.get('date_entree_bail') or ''
    if date_entree_str:
        try:
            date_entree = _date.fromisoformat(date_entree_str)
            if date_entree.year == annee and date_entree.month == mois and date_entree.day > 1:
                premier_jour, raison, date_ref = date_entree.day, 'premier_mois', date_entree_str
                mentions.append(f"entrée le {date_entree.strftime('%d/%m/%Y')}")
        except (ValueError, TypeError):
            pass

    from db.gestion import analyser_fin_bail
    analyse_fin = analyser_fin_bail(locataire, avec_points=False)
    date_sortie_str = analyse_fin['fin']

    libelle_fin = {'conge_locataire': 'fin de préavis', 'sortie': 'sortie'}.get(analyse_fin['cause'], 'fin du bail')
    if date_sortie_str:
        try:
            date_sortie = _date.fromisoformat(date_sortie_str)

            if date_sortie.year == annee and date_sortie.month == mois and premier_jour <= date_sortie.day < jours_total:
                dernier_jour, date_ref = date_sortie.day, date_ref or date_sortie_str
                mentions.append(f"{libelle_fin} le {date_sortie.strftime('%d/%m/%Y')}")
        except (ValueError, TypeError):
            pass

    if not mentions:
        return {'appliquer': False}
    jours_occupes = dernier_jour - premier_jour + 1
    coeff         = jours_occupes / jours_total
    return {
        'appliquer':        True,
        'raison':           raison,
        'jours_occupes':    jours_occupes,
        'jours_total':      jours_total,
        'premier_jour':     premier_jour,
        'dernier_jour':     dernier_jour,
        'date_ref':         date_ref,
        'coeff':            round(coeff, 6),
        'loyer_prorata':    int(round(loyer_base * coeff)),
        'charges_prorata':  int(round(charges    * coeff)),
        'total_prorata':    int(round(loyer_base * coeff)) + int(round(charges * coeff)),
        'detail':           f"{jours_occupes}/{jours_total} jours ({', '.join(mentions)})",
    }

def date_saisie_affichee(texte):
    """Documentation retirée de la version publique."""
    try:
        return date.fromisoformat(texte).strftime('%d/%m/%Y')
    except (TypeError, ValueError):
        return str(texte)

def fiche_de_sortie(fiche, date_sortie):
    """Documentation retirée de la version publique."""
    return dict(fiche, statut_locataire='Sorti', date_expiration_bail=date_sortie.isoformat(),
                date_conge_locataire='', date_conge_bailleur='')

def _fin_a_creer(conn, loc, date_sortie):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import calcul_dernier_jour
    from db.gestion import contexte_bail_locataire
    from db.loyer_du_bail import fiche_pour_mois
    from db.revision_irl import est_regime_commercial
    contexte = contexte_bail_locataire(loc)
    try:
        au_depart = fiche_pour_mois(conn, loc, date_sortie.strftime('%Y-%m'))
    except RefusMetier:
        au_depart = loc
    conge = bool(str(loc.get('date_conge_locataire') or '').strip()) and not est_regime_commercial(contexte['regime'])
    return date.fromisoformat(calcul_dernier_jour(au_depart, contexte, date_sortie.isoformat())[0]), conge

def fiche_du_loyer_a_creer(fiche, mois, date_sortie, jour_du, conge):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    if conge and (mois == jour_du.strftime('%Y-%m') or fiche['statut_locataire'] == 'Sorti'):
        return _fiche_arretee_au(fiche, jour_du)
    if fiche['statut_locataire'] == 'Sorti':
        return fiche_de_sortie(fiche, date_sortie)
    analyse = analyser_fin_bail(fiche, avec_points=False)
    if analyse['cause'] in ('conge_locataire', 'terme_borne_preavis', 'conge_bailleur') and analyse['fin'][:7] >= mois:
        return fiche
    return fiche_de_sortie(fiche, date(int(mois[:4]), 12, 31))

def montants_appel_du_mois(locataire, mois):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    loc = dict(locataire)
    entree = loc.get('date_entree_bail') or ''

    analyse = analyser_fin_bail(loc, avec_points=False)
    fin = analyse['fin']
    if entree[:7] and mois < entree[:7]:
        return {'raison': 'avant_entree', 'date': entree[:10], 'cause': 'entree'}
    if fin[:7] and mois > fin[:7]:
        return {'raison': 'apres_fin', 'date': fin, 'cause': analyse['cause']}
    prorata = calculer_prorata_loyer(loc, mois)
    if prorata.get('appliquer'):
        loyer, charges = prorata['loyer_prorata'], prorata['charges_prorata']
        note = f"Prorata {prorata['detail']}"
    else:

        loyer, charges = get_montants_appel_locataire(loc)
        note = 'Généré automatiquement'
    return {'raison': None, 'loyer': loyer, 'charges': charges, 'total': loyer + charges, 'note': note,
            'prorata': prorata}

def _fiche_arretee_au(fiche, jour_du):
    """Documentation retirée de la version publique."""
    from db.gestion import analyser_fin_bail
    actif = dict(fiche, statut_locataire='Actif')
    if analyser_fin_bail(actif, avec_points=False)['fin'] == jour_du.isoformat():
        return actif
    return dict(fiche_de_sortie(fiche, jour_du), id_locataire=None)

def _depart_enregistre(id_locataire):
    """Documentation retirée de la version publique."""
    from db.operations import get_date_sortie_effective
    return _date_bail_lisible(get_date_sortie_effective(id_locataire)) or _depart_du_sorti(id_locataire)

def mois_sans_loyer_avant_sortie(id_locataire, date_sortie_str, *, motif=None, date_fin=None):
    """Documentation retirée de la version publique."""
    from db.loyer_du_bail import fiche_pour_mois
    from db.quittances_presentation import mois_en_lettres
    etat = {'manquants': [], 'annules': [], 'avant_premier': None, 'refus': None}
    try:
        date_sortie = date.fromisoformat(date_sortie_str)
    except (TypeError, ValueError):
        return etat
    with get_db_context() as conn:
        loc = conn.execute(f"""
            SELECT l.*, {_sql_mode_suivi_effectif()} AS mode_suivi,
                   b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
                   b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
                   s.forme_juridique AS bail_forme_juridique
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE l.id_locataire = ? AND COALESCE(l.archive, 0) = 0
              AND COALESCE(b.gestion_deleguee, 0) = 0 AND {_sql_mode_suivi_locatif()}
        """, (id_locataire,)).fetchone()
        if not loc:
            return etat
        loc = dict(loc)
        if motif is not None:
            loc.update(motif_fin_loyer=motif, date_fin_loyer=date_fin or '')
        flux = {r['mois_facturation']: r['archive'] for r in conn.execute(
            "SELECT mois_facturation, archive FROM flux_financiers WHERE id_locataire = ?", (id_locataire,)).fetchall()}
        if loc['statut_locataire'] == 'Sorti':
            date_sortie = _depart_enregistre(id_locataire) or date_sortie
        jour_du, conge = _fin_a_creer(conn, loc, date_sortie)
        dernier = jour_du.strftime('%Y-%m')
        debut = max(str(loc.get('date_entree_bail') or '')[:7], str(loc.get('mois_reprise') or '')[:7], mois_plancher())
        premier = min([*flux, date_sortie.strftime('%Y-%m')])
        if flux and premier > debut:
            etat['avant_premier'] = f"Aucun loyer n'est enregistré avant {mois_en_lettres(premier)}."
        mois, contextes = max(debut, premier), {}
        while mois <= dernier:
            annee, numero = int(mois[:4]), int(mois[5:7])
            if mois in flux:
                if int(flux[mois] or 0) == 1:
                    etat['annules'].append({'mois': mois, 'libelle': mois_en_lettres(mois)})
            else:
                try:
                    fiche = fiche_du_loyer_a_creer(fiche_pour_mois(conn, loc, mois), mois, date_sortie, jour_du, conge)
                except RefusMetier as refus:
                    etat['refus'] = message_pour_utilisateur(refus)
                    break
                appel = montants_appel_du_mois(fiche, mois)
                if appel['raison'] is None:
                    loyer, charges = appel['loyer'], appel['charges']
                    tva = _tva_du_mois(conn, dict(fiche, id_locataire=id_locataire), mois, loyer, charges,
                                       contextes)[0][1]
                    jours_total = calendar.monthrange(annee, numero)[1]
                    etat['manquants'].append({
                        'mois': mois, 'libelle': mois_en_lettres(mois), 'loyer': loyer, 'charges': charges,
                        'tva': tva or 0, 'total': loyer + charges + (tva or 0),

                        'entier': (not conge and loc['statut_locataire'] != 'Sorti'
                                   and appel['prorata'].get('dernier_jour', jours_total) == jours_total),
                        'jours': appel['prorata'].get('jours_occupes', jours_total), 'jours_total': jours_total})
            mois = f'{annee + numero // 12:04d}-{numero % 12 + 1:02d}'
    if jour_du > date_sortie:
        for manquant in etat['manquants']:
            if manquant['mois'] >= date_sortie.strftime('%Y-%m'):
                manquant['pourquoi'] = (
                    f"Le locataire doit le loyer jusqu'au {jour_du:%d/%m/%Y} : {manquant['libelle']} n'est pas créé. "
                    "Créez-le, ou écartez-le s'il n'est pas dû.")
    return etat

def generer_flux_mensuels(mois, avec_detail=False, avec_annules=False, avec_avant_reprise=False, bilan=None, sortie=None):
    """Documentation retirée de la version publique."""

    if not re.match(r'^\d{4}-\d{2}$', mois):
        raise ValueError(f"Format mois_facturation invalide : {mois!r}, attendu YYYY-MM")
    if mois < mois_plancher():
        raise ValueError(f"Generation mensuelle interdite avant {mois_plancher()} (DEC-020).")

    from db.tva_saisie import journaliser_figement
    from db.loyer_du_bail import appliquer_renouvellements_echus, fiche_pour_mois
    contextes_par_societe = {}
    tva_non_calculee = []
    with get_db_context(commit=True) as conn:
        fiches_refusees = []
        renouvellements = [] if sortie else appliquer_renouvellements_echus(conn, refus=fiches_refusees)
        locataires = conn.execute(f"""
            SELECT l.*, {_sql_mode_suivi_effectif()} AS mode_suivi,
                   b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
                   b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
                   s.forme_juridique AS bail_forme_juridique
            FROM locataires l
            LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE {"l.id_locataire = ?" if sortie else "l.statut_locataire = 'Actif'"}
              AND COALESCE(l.archive, 0) = 0
              AND COALESCE(b.gestion_deleguee, 0) = 0
              AND {_sql_mode_suivi_locatif()}
        """, (sortie['id_locataire'],) if sortie else ()).fetchall()
        nb_crees = nb_existants = nb_bail_expire = 0
        ignores = []
        annules = []
        avant_reprise = []
        refus_bail = []
        for loc in locataires:

            existant = conn.execute("""
                SELECT id_transaction, archive FROM flux_financiers
                WHERE id_locataire=? AND mois_facturation=?
            """, (loc['id_locataire'], mois)).fetchone()
            if existant:
                if _flux_est_annule(existant):
                    annules.append({'id_locataire': loc['id_locataire'],
                                    'identite_complete': loc['identite_complete'] or loc['id_locataire'],
                                    'id_transaction': existant['id_transaction']})
                else:
                    nb_existants += 1
                continue

            base = dict(loc)
            if sortie and sortie.get('motif') is not None:
                base.update(motif_fin_loyer=sortie['motif'], date_fin_loyer=sortie.get('date_fin') or '')
            try:
                loc_dict = fiche_pour_mois(conn, base, mois)
            except RefusMetier as refus:
                refus_bail.append({'id_locataire': loc['id_locataire'],
                                   'identite_complete': loc['identite_complete'] or loc['id_locataire'],
                                   'raison': message_pour_utilisateur(refus)})
                continue
            if sortie:
                depart = date.fromisoformat(sortie['date_sortie'])
                if loc_dict['statut_locataire'] == 'Sorti':
                    depart = _depart_enregistre(loc['id_locataire']) or depart
                loc_dict = fiche_du_loyer_a_creer(loc_dict, mois, depart, *_fin_a_creer(conn, base, depart))
            aucun_loyer = bool(sortie and sortie.get('aucun_loyer'))

            appel = montants_appel_du_mois(loc_dict, mois)
            if appel['raison'] == 'avant_entree':
                logging.warning(
                    "[generer_flux] Flux ignoré : %s mois=%s antérieur à date_entree=%s",
                    loc['id_locataire'], mois, appel['date'][:7]
                )
                continue
            if appel['raison'] == 'apres_fin':
                logging.warning(
                    "[generer_flux] Flux ignoré (bail expiré) : %s mois=%s postérieur à date_fin=%s",
                    loc['id_locataire'], mois, appel['date'][:7]
                )

                nb_bail_expire += 1
                continue

            loyer, charges, total, note = appel['loyer'], appel['charges'], appel['total'], appel['note']
            if aucun_loyer:
                loyer, charges, total, note = 0, 0, 0, 'Aucun loyer dû'

            report = calculer_solde_chaine_independant(loc['id_locataire'], avant_mois=mois, conn=conn)
            if report is None:

                avant_reprise.append({'id_locataire': loc['id_locataire'],
                                      'identite_complete': loc_dict.get('identite_complete') or loc['id_locataire'],
                                      'mois_reprise': loc_dict.get('mois_reprise')})
                continue

            flux_anterieur = conn.execute(
                "SELECT f.mois_facturation FROM flux_financiers f JOIN locataires l ON l.id_locataire = f.id_locataire "
                "WHERE f.id_locataire = ? AND " + sql_flux_du_compte('f', 'l')
                + " AND f.mois_facturation < ? ORDER BY f.mois_facturation DESC LIMIT 1",
                (loc['id_locataire'], mois)).fetchone()

            origine_report = flux_anterieur['mois_facturation'] if flux_anterieur else _LIBELLE_ORIGINE_OUVERTURE

            total_non_ecrete = total + report
            total_ajuste = max(0, total_non_ecrete)

            triplet, raison_sans_tva, _comprise, raison_bien = _tva_du_mois(
                conn, dict(loc_dict, id_locataire=loc['id_locataire']), mois, loyer, charges, contextes_par_societe)
            taux_fige, tva_figee, base_figee = triplet
            porte_reste = getattr(triplet, 'porte_reste', False)

            id_t  = f"Q-{mois}-{loc['id_locataire']}"
            num_q = id_t
            try:
                conn.execute("""
                    INSERT INTO flux_financiers
                        (id_transaction, mois_facturation, id_locataire,
                         loyer_hc_appele, charges_appelees, total_appele,
                         total_encaisse_reel, date_encaissement, solde_comptable,
                         statut_paiement, type_document, numero_quittance,
                         notes_paiement, rapproche, report_mois_precedent,
                         taux_tva_pdm, tva_appelee, tva_base_ht)
                    VALUES (?,?,?, ?,?,?, ?,?,?, ?,?,?, ?,?,?, ?,?,?)
                """, (id_t, mois, loc['id_locataire'],
                      loyer, charges, total_ajuste,
                      0, '', calculer_solde_comptable(total_non_ecrete, 0), 'En attente', 'Quittance', num_q,
                      _notes_apres_report(note, report, origine_report),
                      0, report, taux_fige, tva_figee, base_figee))
            except sqlite3.IntegrityError as exc:

                logging.warning(
                    "[generer_flux] Conflit id_transaction ignoré (locataire sauté) : "
                    "%s mois=%s (%s)", loc['id_locataire'], mois, exc
                )
                ignores.append({
                    'id_locataire': loc['id_locataire'],
                    'identite_complete': loc_dict.get('identite_complete') or loc['id_locataire'],

                    'raison': "l'identifiant du loyer est déjà pris par un autre loyer",
                    'id_transaction': id_t,
                })
                continue
            nb_crees += 1
            if raison_sans_tva:
                tva_non_calculee.append({'id_locataire': loc['id_locataire'],
                                         'identite_complete': loc_dict.get('identite_complete') or loc['id_locataire'],
                                         'raison': raison_sans_tva, 'raison_bien': raison_bien})
            if porte_reste:
                journaliser_figement(conn, id_t, loc['id_locataire'], mois, True)

            recaler_chaine_locataire(loc['id_locataire'], conn, cause=f"génération du mois {mois}")
    if bilan is not None:
        bilan.update(renouvellements=renouvellements, refus_bail=refus_bail, tva_non_calculee=tva_non_calculee,
                     fiches_refusees=fiches_refusees)
    if avec_avant_reprise:
        return nb_crees, nb_existants, nb_bail_expire, ignores, annules, avant_reprise
    if avec_annules:
        return nb_crees, nb_existants, nb_bail_expire, ignores, annules
    if avec_detail:
        return nb_crees, nb_existants, nb_bail_expire, ignores
    return nb_crees, nb_existants, nb_bail_expire

def _contexte_tva_du_locataire(conn, loc, contextes_par_societe):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import CONTEXTE_SANS_BIEN, contextes_tva_societe
    id_bien, id_societe = loc.get('id_bien_affecte'), loc.get('bail_id_societe')
    if not id_bien or not id_societe:
        return CONTEXTE_SANS_BIEN
    if id_societe not in contextes_par_societe:
        contextes_par_societe[id_societe] = contextes_tva_societe(conn, id_societe)
    return contextes_par_societe[id_societe].get(id_bien, CONTEXTE_SANS_BIEN)

_RAISONS_SANS_TVA = {
    ('a_renseigner', 'taux'): "le taux de TVA n'est pas renseigné sur la fiche du bien",
    ('a_renseigner', 'nature'): "la fiche du bien ne dit pas si le loyer est saisi hors taxe ou TVA comprise",
    ('a_renseigner', 'contradiction'): "les réglages de TVA de la fiche du bien se contredisent",
    ('a_renseigner', 'taux_illisible'): "le taux de TVA de la fiche du bien est illisible",
    ('a_renseigner_bail', 'regularisation'): "le bail ne dit pas si les provisions sur charges sont régularisées chaque année",
    ('a_renseigner_bail', 'impots'): "la part d'impôts refacturés n'est pas renseignée dans le bail (mettez 0 s'il n'y en a pas)",
    ('impots_incoherents', None): "la part d'impôts refacturés du bail dépasse les provisions sur charges, ou elle est négative",
    ('bloque_forfait_ttc', None): "le loyer est saisi TVA comprise avec des charges au forfait, un cas que le logiciel ne calcule pas",
    ('bloque_ttc_charges', None): ("le loyer est saisi TVA comprise avec des charges ou des impôts refacturés, un cas que le "
                                   "logiciel ne calcule pas"),
}
_RAISON_REGLAGE_ILLISIBLE = "un réglage de TVA du bail est illisible"

def _tva_du_mois(conn, loc, mois, loyer, charges, contextes_par_societe):
    """Documentation retirée de la version publique."""
    from db.fiscal.tva_echeance import (A_RENSEIGNER, NATURE_TTC, TAXE, figement_tva, parametres_bail_tva,
                                        tva_echeance)
    from db.quittances_tva import _bail_habitation_sans_tva
    from db.tva_saisie import tva_avec_reste
    contexte = echeance = None
    try:
        contexte = _contexte_tva_du_locataire(conn, loc, contextes_par_societe)
        bail = parametres_bail_tva(conn, loc['id_locataire'], charges)

        triplet = tva_avec_reste(conn, loc['id_locataire'], mois, figement_tva(loyer, charges, contexte, **bail), locataire=loc)
        echeance = tva_echeance(loyer, charges, 0, contexte, **bail)
    except ValueError as exc:
        logging.warning("[generer_flux] TVA non calculée (réglage du bail illisible) : %s mois=%s (%s)",
                        loc['id_locataire'], mois, exc)
        triplet = (None, 0, None)
    comprise = echeance.tva if echeance is not None and echeance.nature == NATURE_TTC else 0
    raison = raison_bien = None
    if triplet[0] is None and loyer:
        soumis = contexte is None or (contexte.statut in (TAXE, A_RENSEIGNER)
                                      and not _bail_habitation_sans_tva(conn, loc.get('id_bien_affecte'), []))
        if soumis:
            cle = (echeance.statut, echeance.motif) if echeance is not None else None
            raison = _RAISONS_SANS_TVA.get(cle, _RAISON_REGLAGE_ILLISIBLE)
            if echeance is not None and echeance.statut == A_RENSEIGNER:
                raison_bien = loc.get('id_bien_affecte')
    return triplet, raison, comprise, raison_bien

def _flux_est_annule(flux):
    """Documentation retirée de la version publique."""
    return int(flux['archive'] or 0) == 1

def preview_flux_mensuels(mois):
    """Documentation retirée de la version publique."""
    result, exclus = _apercu_flux_mensuels(mois)
    return result, len(exclus)

def preview_flux_exclus(mois):
    """Documentation retirée de la version publique."""
    return _apercu_flux_mensuels(mois)[1]

def preavis_non_appeles(mois):
    """Documentation retirée de la version publique."""
    rows = fetchall(f"""
        SELECT l.*, b.regime_location AS bail_regime, b.type_lot AS bail_type_lot, b.zone_tendue AS bail_zone_tendue,
               b.id_societe AS bail_id_societe, s.forme_juridique AS bail_forme_juridique
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE l.statut_locataire='En préavis'
          AND COALESCE(l.archive, 0) = 0
          AND COALESCE(b.gestion_deleguee, 0) = 0
          AND {_sql_mode_suivi_locatif()}
          AND NOT EXISTS (SELECT 1 FROM flux_financiers f WHERE f.id_locataire=l.id_locataire
                          AND f.mois_facturation=? AND COALESCE(f.archive, 0) = 0)
        ORDER BY l.identite_complete
    """, (mois,))
    from db.loyer_du_bail import fiche_pour_mois
    locataires = []
    with get_db_context() as conn:
        for r in rows:
            if mois_avant_reprise(mois, r['mois_reprise']):
                continue
            try:
                if montants_appel_du_mois(fiche_pour_mois(conn, dict(r), mois), mois)['raison'] is not None:
                    continue
            except RefusMetier:
                pass
            locataires.append({'id_locataire': r['id_locataire'], 'nom': r['identite_complete'] or r['id_locataire']})
    if not locataires:
        return None
    debut = f"{len(locataires)} locataire(s) « En préavis » sans loyer créé : "
    fin = ". Laissez Actif et saisissez la date du congé."
    return {'debut': debut, 'locataires': locataires, 'fin': fin,
            'phrase': debut + ', '.join(l['nom'] for l in locataires) + fin}

def _apercu_flux_mensuels(mois):
    from db.gestion import analyser_fin_bail
    rows = fetchall(f"""
        SELECT l.id_locataire, l.identite_complete, b.adresse_complete,
               l.loyer_hc_bail, l.loyer_hc_indexe, l.charges_bail, l.charges_actuelles,
               l.date_entree_bail, l.date_expiration_bail,
               l.statut_locataire, l.renouvellement_tacite, l.id_bien_affecte,
               l.date_conge_locataire, l.date_conge_bailleur, l.motif_fin_loyer, l.date_fin_loyer,
               l.logement_au_depart, l.suivants_connus, l.fin_bail_a_la_sortie, l.periodicite_avis,
               b.regime_location AS bail_regime, b.type_lot AS bail_type_lot,
               b.zone_tendue AS bail_zone_tendue, b.id_societe AS bail_id_societe,
               s.forme_juridique AS bail_forme_juridique,
               {_sql_mode_suivi_effectif()} AS mode_suivi,
               f.id_transaction AS flux_existant, f.archive AS flux_archive, l.mois_reprise AS reprise_locataire
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        LEFT JOIN flux_financiers f
               ON f.id_locataire=l.id_locataire AND f.mois_facturation=?
        WHERE l.statut_locataire='Actif'
          AND COALESCE(l.archive, 0) = 0
          AND COALESCE(b.gestion_deleguee, 0) = 0
          AND {_sql_mode_suivi_locatif()}
        ORDER BY l.identite_complete
    """, (mois,))

    result = []
    exclus = []
    from db.loyer_du_bail import fiche_pour_mois
    contextes_par_societe = {}
    with get_db_context() as conn:
        for r in rows:

            d = dict(r)

            d['flux_annule'] = None
            if d.get('flux_existant') and _flux_est_annule({'archive': d.get('flux_archive')}):
                d['flux_annule'], d['flux_existant'] = d['flux_existant'], None

            d['flux_avant_reprise'] = None
            if not d.get('flux_existant') and not d.get('flux_annule') and mois_avant_reprise(mois, d.get('reprise_locataire')):
                d['flux_avant_reprise'] = d['reprise_locataire']
            d['refus_bail'] = None
            bail_illisible = False
            try:
                d = fiche_pour_mois(conn, d, mois)
            except RefusMetier as refus:
                bail_illisible = True
                if not (d.get('flux_existant') or d['flux_annule'] or d['flux_avant_reprise']):
                    d.update(refus_bail=message_pour_utilisateur(refus), points=[], flux_pas_commence=None)
                    result.append(d)
                    continue

            analyse_fin = analyser_fin_bail(d)
            date_fin_bail = analyse_fin['fin'][:7]
            if date_fin_bail and mois > date_fin_bail:
                exclus.append({'id_locataire': d['id_locataire'], 'identite_complete': d['identite_complete'],
                               'fin': analyse_fin['fin'], 'cause': analyse_fin['cause'],
                               'points': analyse_fin['points']})
                continue
            d['points'] = analyse_fin['points']
            appel = montants_appel_du_mois(d, mois)
            loyer_plein, charges_plein = get_montants_appel_locataire(d)
            if appel['raison'] is None:
                d['prorata'] = appel['prorata']
                d['loyer_affiche'], d['charges_affiche'], d['total_affiche'] = appel['loyer'], appel['charges'], appel['total']
            else:
                d['prorata'] = {'appliquer': False}
                d['loyer_affiche'], d['charges_affiche'], d['total_affiche'] = loyer_plein, charges_plein, loyer_plein + charges_plein

            d['flux_pas_commence'] = None
            if appel['raison'] == 'avant_entree' and not (d.get('flux_existant') or d['flux_annule'] or d['flux_avant_reprise']):
                d['flux_pas_commence'] = date_saisie_affichee(appel['date'])

            d['tva'], d['tva_comprise'], d['tva_raison'], d['raison_bien'] = 0, 0, None, None
            if appel['raison'] is None and not (bail_illisible or mois_avant_reprise(mois, d.get('reprise_locataire'))):
                triplet, d['tva_raison'], d['tva_comprise'], d['raison_bien'] = _tva_du_mois(
                    conn, d, mois, appel['loyer'], appel['charges'], contextes_par_societe)
                d['tva'] = triplet[1]
                d['total_affiche'] += d['tva']
            d['tva_ligne'] = bool(d['tva'] or d['tva_comprise'] or d['tva_raison'])

            d['loyer'], d['charges_bail'], d['total'] = loyer_plein, charges_plein, loyer_plein + charges_plein
            result.append(d)
    return result, exclus

def get_echeances(mois=None, id_societe=None):
    """Documentation retirée de la version publique."""
    echeances = []
    from services.controle_bascule import alerte_pertinente_pour_mode_suivi

    def _visible(row, categorie, type_signal):
        return alerte_pertinente_pour_mode_suivi(
            row.get('mode_suivi') or 'suivi_complet',
            categorie,
            type_signal,
        )

    ventilations = {}
    with get_db_context() as conn:
        flux = conn.execute(f"""
            SELECT f.id_transaction, f.id_locataire, f.mois_facturation,
                   l.identite_complete, b.adresse_complete,
                   b.id_bien AS id_bien, b.id_societe AS id_societe,
                   {_sql_mode_suivi_effectif()} AS mode_suivi
            FROM flux_financiers f
            LEFT JOIN locataires l ON f.id_locataire=l.id_locataire
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            LEFT JOIN societes s ON b.id_societe=s.id_societe
            WHERE f.archive = 0
              AND COALESCE(b.gestion_deleguee, 0) = 0
            ORDER BY f.mois_facturation
        """).fetchall()
        for r in flux:
            if r['id_locataire'] not in ventilations:
                ventilations[r['id_locataire']] = ventiler_chaine_locataire(r['id_locataire'], conn=conn)
            ventilation = ventilations[r['id_locataire']]
            ligne = next((m for m in ventilation.mois if m.id_transaction == r['id_transaction']), None) \
                if ventilation is not None else None
            if ligne is None or ligne.reste_loyer <= 0:
                continue
            d = {'type_echeance': 'flux', 'date_echeance': r['mois_facturation'],
                 'libelle': r['identite_complete'], 'sous_libelle': r['adresse_complete'],
                 'montant': ligne.reste_loyer, 'id_ref': r['id_locataire'], 'route': 'relances_liste',
                 'id_transaction': r['id_transaction'], 'id_bien': r['id_bien'],
                 'id_societe': r['id_societe'], 'mode_suivi': r['mode_suivi']}
            if _visible(d, 'loyers', 'relance'):
                echeances.append(d)

    baux = fetchall(f"""
        SELECT 'bail' AS type_echeance,
               l.date_expiration_bail AS date_echeance,
               l.identite_complete AS libelle,
               b.adresse_complete AS sous_libelle,
               l.loyer_hc_bail AS montant,
               l.id_locataire AS id_ref,
               'alertes_bail' AS route,
               NULL AS id_transaction,
               b.id_bien AS id_bien,
               b.id_societe AS id_societe,
               {_sql_mode_suivi_effectif()} AS mode_suivi
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE l.statut_locataire='Actif'
          AND l.date_expiration_bail != ''
          AND l.date_expiration_bail <= date('now','+90 days')
        ORDER BY l.date_expiration_bail
    """)
    echeances.extend([d for d in (dict(r) for r in baux) if _visible(d, 'baux', 'bail')])

    docs = fetchall("""
        SELECT 'document' AS type_echeance,
               d.date_expiration AS date_echeance,
               d.type_document AS libelle,
               d.type_entite AS type_entite,
               CASE d.type_entite
                 WHEN 'locataire' THEN l.identite_complete
                 WHEN 'bien'      THEN b_bien.adresse_complete
               END AS sous_libelle,
               NULL AS montant,
               d.id_document AS id_ref,
               'documents_liste' AS route,
               NULL AS id_transaction,
               COALESCE(b_bien.id_bien, b_loc.id_bien) AS id_bien,
               COALESCE(b_bien.id_societe, b_loc.id_societe) AS id_societe,
               COALESCE(NULLIF(b_bien.mode_suivi_override, ''),
                        NULLIF(b_loc.mode_suivi_override, ''),
                        s_bien.mode_suivi_defaut,
                        s_loc.mode_suivi_defaut,
                        'suivi_complet') AS mode_suivi
        FROM documents d
        LEFT JOIN locataires l     ON d.type_entite='locataire' AND d.id_entite=l.id_locataire
        LEFT JOIN biens      b_bien ON d.type_entite='bien'      AND d.id_entite=b_bien.id_bien
        LEFT JOIN biens      b_loc  ON d.type_entite='locataire' AND b_loc.id_bien=l.id_bien_affecte
        LEFT JOIN societes   s_bien ON b_bien.id_societe=s_bien.id_societe
        LEFT JOIN societes   s_loc  ON b_loc.id_societe=s_loc.id_societe
        WHERE d.date_expiration != ''
          AND d.date_expiration <= date('now','+60 days')
        ORDER BY d.date_expiration
    """)
    for r in docs:
        d = dict(r)
        type_signal = 'document_locataire' if d.get('type_entite') == 'locataire' else 'document'
        if _visible(d, 'documents', type_signal):

            from db.alertes import _label_humain_type_niveau3
            d['libelle'] = _label_humain_type_niveau3(d.get('libelle')) if d.get('libelle') else d.get('libelle')
            echeances.append(d)

    travaux = fetchall(f"""
        SELECT 'travaux' AS type_echeance,
               t.date_fin AS date_echeance,
               t.description AS libelle,
               b.adresse_complete AS sous_libelle,
               t.montant_ttc AS montant,
               t.id_travaux AS id_ref,
               'travaux_liste' AS route,
               NULL AS id_transaction,
               b.id_bien AS id_bien,
               b.id_societe AS id_societe,
               {_sql_mode_suivi_effectif()} AS mode_suivi
        FROM travaux t
        LEFT JOIN biens b ON t.id_bien=b.id_bien
        LEFT JOIN societes s ON b.id_societe=s.id_societe
        WHERE t.statut IN ('En cours','Planifié')
          AND t.date_fin != ''
          AND t.date_fin <= date('now','+30 days')
        ORDER BY t.date_fin
    """)
    echeances.extend([d for d in (dict(r) for r in travaux) if _visible(d, 'travaux', 'travaux')])

    echeances.sort(key=lambda x: x['date_echeance'] or '')

    if id_societe:
        echeances = [e for e in echeances if (e.get('id_societe') or '') == id_societe]

    return echeances

def _flux_avec_document_paiement(mois=None, ordre="f.mois_facturation DESC", ventilations=None):
    """Documentation retirée de la version publique."""
    if ventilations is None:
        ventilations = {}
    filtre_mois = "AND f.mois_facturation = ? " if mois else ""
    with get_db_context() as conn:
        lignes = conn.execute(f"""
            SELECT f.id_transaction, f.id_locataire, f.mois_facturation, f.numero_quittance,
                   f.loyer_hc_appele, f.charges_appelees, f.total_encaisse_reel, f.date_encaissement,
                   l.identite_complete, l.email_contact, l.consentement_email, b.adresse_complete,
                   b.id_societe,
                   {_sql_mode_suivi_effectif()} AS mode_suivi
            FROM flux_financiers f
            LEFT JOIN locataires l ON f.id_locataire=l.id_locataire
            LEFT JOIN biens b ON l.id_bien_affecte=b.id_bien
            LEFT JOIN societes s ON b.id_societe=s.id_societe
            WHERE f.archive = 0
              {filtre_mois}AND {_sql_mode_suivi_locatif()}
            ORDER BY {ordre}
        """, (mois,) if mois else ()).fetchall()
        retenus = []
        for ligne in lignes:
            flux = dict(ligne)
            id_locataire = flux['id_locataire']
            if id_locataire not in ventilations:
                ventilations[id_locataire] = ventiler_chaine_locataire(id_locataire, conn=conn)
            document = _document_depuis_ventilation(ventilations[id_locataire], flux['id_transaction'],
                                                    mois=flux['mois_facturation'])
            if document['code'] != 'aucun':
                if mois:
                    from db.quittances_tva import tva_document_flux
                    document = {**document, **tva_document_flux(conn, flux, document)}
                flux['document_paiement'] = document
                retenus.append(flux)
    return retenus

def get_quittances_liste(ventilations=None):
    """Documentation retirée de la version publique."""
    return _flux_avec_document_paiement(ventilations=ventilations)

def get_quittances_unifiees(id_societe=None, ventilations=None):
    """Documentation retirée de la version publique."""
    from db.gestion_deleguee import get_quittances_importees

    generees_raw = get_quittances_liste(ventilations)
    generees = []
    for q in generees_raw:
        if id_societe and (q.get('id_societe') or '') != id_societe:
            continue

        document_paiement = q['document_paiement']
        statut_affiche = document_paiement['statut']
        generees.append({
            'source':            'generee',
            'cle_tri':           q.get('mois_facturation', ''),

            'libelle_numero':    numero_affiche_flux(q) or q.get('id_transaction', ''),
            'mois_affiche':      q.get('mois_facturation', ''),
            'locataire_affiche': q.get('identite_complete') or '—',
            'adresse_affiche':   q.get('adresse_complete', ''),
            'total_affiche':     document_paiement['appele'],
            'encaisse_affiche':  document_paiement['paye'],
            'statut_affiche':    statut_affiche,
            'type_document_paiement': document_paiement['code'],
            'libelle_document_paiement': document_paiement['libelle'],
            'id_ref':            q.get('id_transaction', ''),
            'emetteur_affiche':  '',
            'email_contact':     q.get('email_contact', ''),
            'id_locataire':      q.get('id_locataire', ''),
            'mode_suivi':        q.get('mode_suivi', 'suivi_complet'),
        })

    importees_raw = get_quittances_importees(id_societe=id_societe)
    importees = []
    for qi in importees_raw:
        mode_suivi = qi.get('mode_suivi') or (
            mode_suivi_effectif(id_bien=qi.get('id_bien')) if qi.get('id_bien') else 'suivi_complet'
        )
        if not mode_suivi_locatif_operationnel(mode_suivi):
            continue
        mt = qi.get('montant_total')
        importees.append({
            'source':            'importee',
            'cle_tri':           qi.get('mois_couvert', ''),
            'libelle_numero':    qi.get('numero_externe', '') or qi.get('id_quittance_importee', ''),
            'mois_affiche':      qi.get('mois_couvert', ''),
            'locataire_affiche': qi.get('identite_complete') or '—',
            'adresse_affiche':   qi.get('adresse_complete', ''),
            'total_affiche':     mt if mt else None,
            'encaisse_affiche':  mt if mt else None,
            'statut_affiche':    'Archivée',
            'id_ref':            qi.get('id_quittance_importee', ''),
            'emetteur_affiche':  qi.get('emetteur', '') or '',
            'mode_suivi':        mode_suivi,

            'fichier_pdf_chemin':      qi.get('fichier_pdf_chemin', ''),
            'fichier_pdf_nom_affiche': qi.get('fichier_pdf_nom_affiche', ''),
            'emetteur':          qi.get('emetteur', ''),
        })

    unifiees = generees + importees
    unifiees.sort(key=lambda r: r.get('cle_tri', ''), reverse=True)
    return unifiees

def get_quittances_envoi_mois(mois, ventilations=None):
    """Documentation retirée de la version publique."""
    return _flux_avec_document_paiement(mois, ordre="l.identite_complete", ventilations=ventilations)

def get_avis_envoi_mois(mois):
    """Documentation retirée de la version publique."""
    return fetchall(f"""
        SELECT l.id_locataire, l.identite_complete, l.email_contact,
               l.consentement_email,
               l.loyer_hc_bail, l.loyer_hc_indexe, l.charges_bail, l.charges_actuelles,
               COALESCE(l.solde_report, 0) AS solde_report,
               COALESCE(l.loyer_hc_indexe, l.loyer_hc_bail, 0) AS loyer_hc,
               COALESCE(l.charges_actuelles, l.charges_bail, 0) AS charges,
               COALESCE(l.loyer_hc_indexe, l.loyer_hc_bail, 0)
                   + COALESCE(l.charges_actuelles, l.charges_bail, 0) AS total,
               b.adresse_complete, s.nom_societe,
               l.id_bien_affecte, l.statut_locataire, l.archive, l.date_entree_bail, l.date_expiration_bail,
               l.renouvellement_tacite, l.date_conge_locataire, l.date_conge_bailleur, l.motif_fin_loyer, l.date_fin_loyer,
               l.logement_au_depart, l.suivants_connus, l.fin_bail_a_la_sortie,
               b.regime_location AS bail_regime, b.type_lot AS bail_type_lot, b.zone_tendue AS bail_zone_tendue,
               b.id_societe AS bail_id_societe, s.forme_juridique AS bail_forme_juridique,
               {_sql_mode_suivi_effectif()} AS mode_suivi
        FROM locataires l
        LEFT JOIN biens b ON l.id_bien_affecte = b.id_bien
        LEFT JOIN societes s ON b.id_societe = s.id_societe
        WHERE l.statut_locataire = 'Actif'
          AND l.archive = 0
          AND COALESCE(b.gestion_deleguee, 0) = 0
          AND {_sql_mode_suivi_locatif()}
        ORDER BY l.identite_complete
    """, ())

def lignes_flux_impayes(sommes):
    """Documentation retirée de la version publique."""
    return [{'mois_facturation': m.mois, 'id_transaction': m.id_transaction, 'appele_propre': m.appele_propre,
             'impute': m.impute, 'encaisse_rattache': m.encaisse_rattache, 'reste_loyer': m.reste_loyer}
            for m in sommes['mois_loyer']]

def get_flux_impayes_locataire(id_locataire):
    """Documentation retirée de la version publique."""
    sommes = sommes_dues_suivies(id_locataire)
    return lignes_flux_impayes(sommes) if sommes is not None else []

def calculer_total_encaisse_effectif_flux(flux, total_details=None):
    """Documentation retirée de la version publique."""
    total_encaisse_reel = int((flux or {}).get('total_encaisse_reel') or 0)
    total_details = int(total_details or 0)
    return max(total_encaisse_reel, total_details)

class _ResultatPaiementDetail(str):
    """Documentation retirée de la version publique."""

    def __new__(cls, statut, trop_percu_cents=0, doublon_possible=False, ecart_repris=None):
        obj = str.__new__(cls, statut)
        obj.trop_percu_cents = trop_percu_cents

        obj.doublon_possible = doublon_possible

        obj.ecart_repris = ecart_repris
        obj.textes_declarations = []
        return obj

class RefusPaiement(RefusMetier):
    """Documentation retirée de la version publique."""

class RefusSoumissionPaiement(RefusPaiement):
    """Documentation retirée de la version publique."""

LIBELLE_CREATION_LOYER = 'Création du loyer'
LIBELLE_REPRIS_A_SA_DATE = 'Repris à sa date'

LIBELLE_MARQUER_PAYE = 'Marquer payé'
_NOTE_REPRIS_A_SA_DATE = "Paiement déjà enregistré sur le loyer, repris à sa date"
_NOTE_DATE_PAR_LE_BAILLEUR = "Paiement déjà enregistré sur le loyer, daté par le bailleur"

def date_encaissement_prouvee(mois_facturation, date_encaissement):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import annee_depuis_mois, date_iso_canonique
    date_iso = date_iso_canonique(date_encaissement)
    if date_iso is None:
        return None
    annee_mois = annee_depuis_mois(mois_facturation)
    if annee_mois is None or int(date_iso[:4]) == annee_mois:
        return date_iso
    return None

def _date_ecart_repriseable(mois_facturation, date_encaissement, aujourdhui=None):
    """Documentation retirée de la version publique."""
    date_iso = date_encaissement_prouvee(mois_facturation, date_encaissement)
    if date_iso is None:
        return None
    limite = (aujourdhui or date.today()).isoformat()
    if date_iso > limite:
        return None
    return date_iso

TYPE_ACTION_ENCAISSE_MODIFIE = 'encaisse_modifie_sans_date'

def _encaisse_modifie_sans_date(conn, id_transaction):
    """Documentation retirée de la version publique."""
    ligne = conn.execute(
        "SELECT 1 FROM journal_audit WHERE type_action = ? AND entite_id = ? LIMIT 1",
        (TYPE_ACTION_ENCAISSE_MODIFIE, str(id_transaction))).fetchone()
    return ligne is not None

def tracer_encaisse_modifie_sans_date(id_transaction, encaisse_avant, encaisse_apres):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        _journaliser_paiement_detail(
            conn.execute, TYPE_ACTION_ENCAISSE_MODIFIE, id_transaction,
            f"Encaissé du flux {id_transaction} changé de {int(encaisse_avant) / 100:.2f} € à "
            f"{int(encaisse_apres) / 100:.2f} € sans nouveau paiement daté : le montant ajouté n'a pas "
            f"de date confirmée (à dater dans « Détail paiements »)",
            f"total_encaisse_reel={int(encaisse_avant)}, nb_details=0",
            f"total_encaisse_reel={int(encaisse_apres)}, nb_details=0")

def _date_fr(date_iso):
    """Documentation retirée de la version publique."""
    texte = str(date_iso or '')
    if len(texte) == 10 and texte[4] == '-' and texte[7] == '-':
        return f'{texte[8:10]}/{texte[5:7]}/{texte[:4]}'
    return texte

def _date_iso_ou_none(valeur):
    """Documentation retirée de la version publique."""
    from db.fiscal.encaissements import date_iso_canonique
    return date_iso_canonique(valeur)

def _journaliser_paiement_detail(executer, type_action, id_transaction, description, avant, apres):
    """Documentation retirée de la version publique."""
    executer(
        "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, "
        "detail_avant, detail_apres) VALUES (?, ?, ?, ?, ?, ?)",
        (type_action, 'flux_paiements_details', str(id_transaction), description, avant, apres))

def ecrire_detail_encaissement_saisi(id_transaction, date_paiement, montant, reference=LIBELLE_CREATION_LOYER):
    """Documentation retirée de la version publique."""
    date_iso = _date_iso_ou_none(date_paiement)
    if int(montant or 0) <= 0 or date_iso is None:
        return False
    with get_db_context(commit=True) as conn:
        existants = conn.execute(
            "SELECT COUNT(*) AS nb FROM flux_paiements_details WHERE id_transaction = ?",
            (id_transaction,)).fetchone()['nb']
        if existants:
            return False
        flux = conn.execute("SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?",
                            (id_transaction,)).fetchone()
        encaisse = int((flux['total_encaisse_reel'] if flux else 0) or 0)
        conn.execute(
            "INSERT INTO flux_paiements_details "
            "(id_transaction, date_paiement, montant_paye, mode_paiement, reference_paiement, notes) "
            "VALUES (?, ?, ?, '', ?, '')", (id_transaction, date_iso, int(montant), reference))
        _journaliser_paiement_detail(
            conn.execute, 'paiement_detail_cree', id_transaction,
            f"Paiement de {int(montant) / 100:.2f} € daté du {date_iso} écrit en détail sur le flux "
            f"{id_transaction} ({reference})",
            f"total_encaisse_reel={encaisse}, nb_details=0, somme_details=0",
            f"total_encaisse_reel={encaisse}, nb_details=1, somme_details={int(montant)}")
    return True

def ajouter_paiement_detail(id_transaction, date_paiement, montant, mode='', reference='', notes='',
                             autoriser_trop_percu=False, autoriser_date_future=False, _connexion=None,
                             soumission=None, reponses=None):
    """Documentation retirée de la version publique."""
    if _connexion is None:

        import json
        contenu = json.dumps([id_transaction, date_paiement, montant, mode, reference, notes],
                             ensure_ascii=False, separators=(',', ':'))
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            if soumission:
                precedent = conn.execute('SELECT * FROM soumissions_paiement WHERE jeton=?', (soumission,)).fetchone()
                if precedent:
                    if precedent['contenu'] != contenu:
                        raise RefusSoumissionPaiement('Cette demande est déjà enregistrée avec d’autres données. Rechargez la page pour un nouveau paiement.')
                    return _ResultatPaiementDetail(precedent['statut'], precedent['trop_percu_cents'])
            with garde_du_loyer(conn, id_transaction, reponses) as garde:
                resultat = ajouter_paiement_detail(
                    id_transaction, date_paiement, montant, mode, reference, notes,
                    autoriser_trop_percu=autoriser_trop_percu, autoriser_date_future=autoriser_date_future,
                    _connexion=conn)

                statut_relu = _recaler_chaine_du_flux(
                    conn, id_transaction, f"paiement enregistré sur le flux {id_transaction}")
                resultat = _ResultatPaiementDetail(statut_relu, resultat.trop_percu_cents, resultat.doublon_possible,
                                                   resultat.ecart_repris)
                if soumission:
                    conn.execute('INSERT INTO soumissions_paiement(jeton,contenu,statut,trop_percu_cents) VALUES (?,?,?,?)',
                                 (soumission, contenu, str(resultat), resultat.trop_percu_cents))
            resultat.textes_declarations = garde.textes
            return resultat

    def lire(sql, params):
        if _connexion is None:
            return fetchone(sql, params)
        row = _connexion.execute(sql, params).fetchone()
        return dict(row) if row else None
    executer = execute if _connexion is None else _connexion.execute

    flux = lire("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,))
    if not flux:
        raise RefusPaiement("Cette ligne de paiement est introuvable : rechargez la page.")

    verifier_paiement_flux(id_transaction, _connexion)
    if int(flux.get('rapproche') or 0) == 1:
        raise RefusPaiement(
            "Impossible d'ajouter un détail de paiement sur une ligne de paiement déjà rapprochée."
        )

    if (not autoriser_date_future) and date_paiement and date_paiement > date.today().isoformat():
        raise RefusPaiement(
            f"La date d'encaissement ({_date_fr(date_paiement)}) ne peut pas être dans le futur."
        )

    row = lire("""
        SELECT COALESCE(SUM(montant_paye), 0) as total
        FROM flux_paiements_details WHERE id_transaction = ?
    """, (id_transaction,))
    total_details = int(row['total'] if row else 0)
    total_deja_encaisse = calculer_total_encaisse_effectif_flux(flux, total_details)

    base_fraiche = base_fraiche_flux(_connexion, flux)
    total_appele = max(0, base_fraiche)
    reste_avant_insertion = total_appele - total_deja_encaisse

    if (not autoriser_trop_percu) and montant > reste_avant_insertion:
        from helpers import montant_fr
        raise RefusPaiement(
            "Le montant saisi dépasse le solde restant de la ligne de paiement. "
            f"Reste autorisé : {montant_fr(max(reste_avant_insertion, 0))}."
        )

    existants = [(int(r['montant_paye']), r['date_paiement'])
                 for r in (_connexion.execute(
                     "SELECT montant_paye, date_paiement FROM flux_paiements_details "
                     "WHERE id_transaction = ? ORDER BY id", (id_transaction,)).fetchall())]
    encaisse_stocke = int(flux.get('total_encaisse_reel') or 0)
    ecart = encaisse_stocke - total_details
    date_enc_flux = flux.get('date_encaissement')
    ecart_repris = None

    date_ecart = None
    if ecart > 0 and not existants:
        date_ecart = _date_ecart_repriseable(flux.get('mois_facturation'), date_enc_flux)
        if date_ecart and _encaisse_modifie_sans_date(_connexion, id_transaction):
            date_ecart = None
    if date_ecart:
        executer("""
            INSERT INTO flux_paiements_details
                (id_transaction, date_paiement, montant_paye, mode_paiement, reference_paiement, notes)
            VALUES (?, ?, ?, '', ?, ?)
        """, (id_transaction, date_ecart, ecart, LIBELLE_REPRIS_A_SA_DATE, _NOTE_REPRIS_A_SA_DATE))
        existants.append((ecart, date_ecart))
        ecart_repris = (ecart, date_ecart)
        _journaliser_paiement_detail(
            executer, 'paiement_repris_a_sa_date', id_transaction,
            f"Paiement de {ecart / 100:.2f} € déjà enregistré sur le flux {id_transaction} repris à sa "
            f"date ({date_ecart}) avant le paiement de {montant / 100:.2f} € du {date_paiement}",
            f"total_encaisse_reel={encaisse_stocke}, nb_details=0, somme_details=0",
            f"total_encaisse_reel={encaisse_stocke}, nb_details=1, somme_details={ecart}")

    comparables = list(existants)
    if ecart > 0 and not ecart_repris and date_enc_flux:
        comparables.append((ecart, str(date_enc_flux)[:10]))
    doublon_possible = (int(montant), str(date_paiement)[:10]) in [
        (m, str(d or '')[:10]) for m, d in comparables]
    if doublon_possible:
        _journaliser_paiement_detail(
            executer, 'paiement_doublon_possible', id_transaction,
            f"Paiement de {montant / 100:.2f} € daté du {date_paiement} : même montant et même date "
            f"qu'un paiement déjà enregistré sur le flux {id_transaction} — doublon à vérifier",
            f"total_encaisse_reel={encaisse_stocke}, nb_details={len(existants)}",
            f"total_encaisse_reel={total_deja_encaisse + montant}, nb_details={len(existants) + 1}")

    executer("""
        INSERT INTO flux_paiements_details
            (id_transaction, date_paiement, montant_paye, mode_paiement, reference_paiement, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (id_transaction, date_paiement, montant, mode, reference, notes))

    dates_valides = [d for d in (_date_iso_ou_none(d) for _m, d in existants + [(montant, date_paiement)]) if d]
    date_encaissement_flux = max(dates_valides) if dates_valides else date_paiement

    total = total_deja_encaisse + montant

    statut = _statut_du_cache(flux.get('statut_paiement'), base_fraiche, total)

    executer("""
        UPDATE flux_financiers
        SET total_encaisse_reel = ?,
            date_encaissement = ?
        WHERE id_transaction = ?
    """, (total, date_encaissement_flux, id_transaction))

    trop_percu_cents = max(0, total - total_appele)
    return _ResultatPaiementDetail(statut, trop_percu_cents, doublon_possible, ecart_repris)

class RefusGestePaiement(ValueError):
    """Documentation retirée de la version publique."""

_MOTIF_LIGNE_BANQUE = re.compile(r'^Rapprochement (?:auto|manuel) #(.+)$')
MSG_FLUX_RAPPROCHE = ("Ce loyer est rapproché d'une ligne bancaire : annulez d'abord le rapprochement "
                      "(« Modifier », puis « Annuler le rapprochement »), puis corrigez le paiement.")

def _flux_pour_geste(conn, id_transaction, *, date_seule=False):
    """Documentation retirée de la version publique."""
    ligne = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if not ligne:
        raise RefusGestePaiement("Loyer introuvable.")
    flux = dict(ligne)
    if int(flux.get('archive') or 0) == 1:
        raise RefusGestePaiement("Ce loyer est archivé : restaurez-le depuis Archives (onglet Loyers annulés) avant de corriger un de ses paiements.")
    if int(flux.get('rapproche') or 0) == 1:
        raise RefusGestePaiement(MSG_FLUX_RAPPROCHE)

    refus_reprise = None if date_seule else refus_paiement_flux(id_transaction, conn)
    if refus_reprise:
        raise RefusGestePaiement(refus_reprise)
    return flux

def _details_du_flux(conn, id_transaction):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM flux_paiements_details WHERE id_transaction = ? ORDER BY id", (id_transaction,)).fetchall()]

def _ligne_de_banque_liee(conn, id_transaction, detail):
    """Documentation retirée de la version publique."""
    m = _MOTIF_LIGNE_BANQUE.match(str(detail.get('reference_paiement') or ''))
    if not m:
        return False
    return conn.execute(
        "SELECT 1 FROM releve_bancaire WHERE id_ligne = ? AND (id_transaction_matched = ? OR id_transaction = ?)",
        (m.group(1), id_transaction, id_transaction)).fetchone() is not None

def ids_details_de_banque(id_transaction):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return {d['id'] for d in _details_du_flux(conn, id_transaction)
                if _ligne_de_banque_liee(conn, id_transaction, d)}

def _etat_pour_journal(encaisse, details):
    return (f"total_encaisse_reel={int(encaisse)}, nb_details={len(details)}, "
            f"somme_details={sum(int(d['montant_paye'] or 0) for d in details)}")

def _resynchroniser_flux(conn, flux, encaisse, details):
    """Documentation retirée de la version publique."""
    encaisse = int(encaisse)
    dates = [d for d in (_date_iso_ou_none(x['date_paiement']) for x in details) if d]
    if dates:
        date_enc = max(dates)
    else:

        date_enc = None
        if encaisse > 0 and not _encaisse_modifie_sans_date(conn, flux['id_transaction']):
            _journaliser_paiement_detail(
                conn.execute, TYPE_ACTION_ENCAISSE_MODIFIE, flux['id_transaction'],
                f"Plus aucun paiement daté sur le flux {flux['id_transaction']} : l'encaissé restant de "
                f"{encaisse / 100:.2f} € n'a pas de date confirmée (à dater dans « Détail paiements »)",
                f"total_encaisse_reel={encaisse}, nb_details=0",
                f"total_encaisse_reel={encaisse}, nb_details=0, date_encaissement=NULL")

    conn.execute("UPDATE flux_financiers SET total_encaisse_reel = ?, date_encaissement = ? WHERE id_transaction = ?",
                 (encaisse, date_enc, flux['id_transaction']))
    return _recaler_chaine_du_flux(conn, flux['id_transaction'], f"geste sur un paiement du flux {flux['id_transaction']}")

def _resultat_geste(conn, flux, encaisse_avant, encaisse_apres, statut):
    """Documentation retirée de la version publique."""
    from types import SimpleNamespace
    appele = max(0, base_fraiche_flux(conn, flux))
    return SimpleNamespace(
        encaisse_avant=int(encaisse_avant), encaisse_apres=int(encaisse_apres), statut=statut,
        trop_percu_cents=max(0, int(encaisse_apres) - appele),
        doublon_possible=False, textes_declarations=[])

def _valider_montant_et_date(montant, date_paiement):
    montant = int(montant or 0)
    if montant <= 0:
        raise RefusGestePaiement("Le montant doit être positif.")
    date_iso = _date_iso_ou_none(date_paiement)
    if date_iso is None:
        raise RefusGestePaiement("La date du paiement est obligatoire (jour, mois et année valides).")
    return montant, date_iso

def corriger_paiement_detail(id_transaction, id_detail, montant, date_paiement, reponses=None):
    """Documentation retirée de la version publique."""
    montant, date_iso = _valider_montant_et_date(montant, date_paiement)
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        flux = _flux_pour_geste(conn, id_transaction)
        with garde_du_loyer(conn, id_transaction, reponses) as garde:
            details = _details_du_flux(conn, id_transaction)
            ligne = next((d for d in details if d['id'] == id_detail), None)
            if ligne is None:
                raise RefusGestePaiement("Ce paiement n'existe plus sur ce loyer. Rechargez la page.")
            if _ligne_de_banque_liee(conn, id_transaction, ligne):
                raise RefusGestePaiement("Cette ligne vient de la banque : annulez d'abord le rapprochement, "
                                         "puis corrigez le paiement.")
            encaisse_avant = int(flux.get('total_encaisse_reel') or 0)
            ecart_avant = encaisse_avant - sum(int(d['montant_paye'] or 0) for d in details)
            conn.execute(
                "UPDATE flux_paiements_details SET montant_paye = ?, date_paiement = ? "
                "WHERE id = ? AND id_transaction = ?", (montant, date_iso, id_detail, id_transaction))
            apres = [dict(d, montant_paye=montant, date_paiement=date_iso) if d['id'] == id_detail else d
                     for d in details]
            encaisse_apres = sum(int(d['montant_paye'] or 0) for d in apres) + max(ecart_avant, 0)
            statut = _resynchroniser_flux(conn, flux, encaisse_apres, apres)
            _journaliser_paiement_detail(
                conn.execute, 'paiement_detail_corrige', id_transaction,
                f"Paiement détaillé du flux {id_transaction} corrigé : "
                f"{int(ligne['montant_paye']) / 100:.2f} € du {ligne['date_paiement']} -> "
                f"{montant / 100:.2f} € du {date_iso}",
                f"montant={int(ligne['montant_paye'])}, date={ligne['date_paiement']}, "
                + _etat_pour_journal(encaisse_avant, details),
                f"montant={montant}, date={date_iso}, " + _etat_pour_journal(encaisse_apres, apres))
            resultat = _resultat_geste(conn, flux, encaisse_avant, encaisse_apres, statut)
        resultat.textes_declarations = garde.textes
        return resultat

def supprimer_paiement_detail(id_transaction, id_detail, _connexion=None, reponses=None):
    """Documentation retirée de la version publique."""
    from contextlib import nullcontext
    with (get_db_context(commit=True) if _connexion is None else nullcontext(_connexion)) as conn:
        if _connexion is None:
            conn.execute('BEGIN IMMEDIATE')
        flux = _flux_pour_geste(conn, id_transaction)

        with (garde_du_loyer(conn, id_transaction, reponses) if _connexion is None else nullcontext(None)) as garde:
            details = _details_du_flux(conn, id_transaction)
            ligne = next((d for d in details if d['id'] == id_detail), None)
            if ligne is None:
                raise RefusGestePaiement("Ce paiement n'existe plus sur ce loyer. Rechargez la page.")
            if _ligne_de_banque_liee(conn, id_transaction, ligne):
                raise RefusGestePaiement("Cette ligne vient de la banque : annulez d'abord le rapprochement, "
                                         "puis supprimez le paiement.")
            encaisse_avant = int(flux.get('total_encaisse_reel') or 0)
            ecart_avant = encaisse_avant - sum(int(d['montant_paye'] or 0) for d in details)
            conn.execute("DELETE FROM flux_paiements_details WHERE id = ? AND id_transaction = ?",
                         (id_detail, id_transaction))
            apres = [d for d in details if d['id'] != id_detail]
            encaisse_apres = sum(int(d['montant_paye'] or 0) for d in apres) + max(ecart_avant, 0)
            statut = _resynchroniser_flux(conn, flux, encaisse_apres, apres)
            _journaliser_paiement_detail(
                conn.execute, 'paiement_detail_supprime', id_transaction,
                f"Paiement détaillé de {int(ligne['montant_paye']) / 100:.2f} € du {ligne['date_paiement']} "
                f"supprimé du flux {id_transaction}",
                f"montant={int(ligne['montant_paye'])}, date={ligne['date_paiement']}, "
                + _etat_pour_journal(encaisse_avant, details),
                _etat_pour_journal(encaisse_apres, apres))
            resultat = _resultat_geste(conn, flux, encaisse_avant, encaisse_apres, statut)
        resultat.textes_declarations = garde.textes if garde is not None else []
        return resultat

def dater_ecart_flux(id_transaction, montant_affiche, date_paiement, reponses=None):
    """Documentation retirée de la version publique."""
    montant_affiche, date_iso = _valider_montant_et_date(montant_affiche, date_paiement)
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        flux = _flux_pour_geste(conn, id_transaction, date_seule=True)
        with garde_du_loyer(conn, id_transaction, reponses) as garde:
            details = _details_du_flux(conn, id_transaction)
            encaisse = int(flux.get('total_encaisse_reel') or 0)
            ecart = encaisse - sum(int(d['montant_paye'] or 0) for d in details)
            if ecart <= 0:
                raise RefusGestePaiement("Ce loyer n'a aucun paiement sans date confirmée. Rechargez la page.")
            if montant_affiche != ecart:
                raise RefusGestePaiement(
                    f"Le paiement sans date confirmée est maintenant de {ecart / 100:.2f} € (la page montrait "
                    f"{montant_affiche / 100:.2f} €). Rechargez la page.")

            doublon_possible = any(
                int(d['montant_paye'] or 0) == ecart and str(d['date_paiement'] or '')[:10] == date_iso
                for d in details)
            conn.execute(
                "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement, "
                "reference_paiement, notes) VALUES (?, ?, ?, '', ?, ?)",
                (id_transaction, date_iso, ecart, LIBELLE_REPRIS_A_SA_DATE, _NOTE_DATE_PAR_LE_BAILLEUR))
            apres = _details_du_flux(conn, id_transaction)
            statut = _resynchroniser_flux(conn, flux, encaisse, apres)
            _journaliser_paiement_detail(
                conn.execute, 'paiement_ecart_date', id_transaction,
                f"Paiement de {ecart / 100:.2f} € du flux {id_transaction}, sans date confirmée, daté du "
                f"{date_iso} par le bailleur (l'encaissé ne change pas)",
                _etat_pour_journal(encaisse, details), _etat_pour_journal(encaisse, apres))
            if doublon_possible:
                _journaliser_paiement_detail(
                    conn.execute, 'paiement_doublon_possible', id_transaction,
                    f"Paiement de {ecart / 100:.2f} € daté du {date_iso} : même montant et même date "
                    f"qu'un paiement déjà enregistré sur le flux {id_transaction} — doublon à vérifier",
                    _etat_pour_journal(encaisse, details), _etat_pour_journal(encaisse, apres))
            resultat = _resultat_geste(conn, flux, encaisse, encaisse, statut)
            resultat.doublon_possible = doublon_possible
        resultat.textes_declarations = garde.textes
        return resultat

MSG_RECALAGE_ENCAISSE_NEGATIF = ("L'encaissé de ce loyer est négatif : c'est une somme que le locataire doit restituer "
                                 "(remboursement au-delà de son crédit), pas un écart de paiements. Le recalage "
                                 "l'effacerait. Cette somme s'éteint quand le locataire la rembourse : enregistrez son "
                                 "paiement sur ce loyer.")
MSG_RECALAGE_RIEN_A_RECALER = ("L'encaissé de ce loyer n'est pas inférieur à la somme de ses paiements : "
                               "rien à recaler. S'il reste un paiement sans date confirmée, datez-le.")

def refus_recalage_encaisse(encaisse, somme_details):
    """Documentation retirée de la version publique."""
    if int(encaisse or 0) < 0:
        return MSG_RECALAGE_ENCAISSE_NEGATIF
    if int(encaisse or 0) >= int(somme_details or 0):
        return MSG_RECALAGE_RIEN_A_RECALER
    return None

def recaler_encaisse_sur_paiements(id_transaction, reponses=None):
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        conn.execute('BEGIN IMMEDIATE')
        flux = _flux_pour_geste(conn, id_transaction)
        with garde_du_loyer(conn, id_transaction, reponses) as garde:
            details = _details_du_flux(conn, id_transaction)
            encaisse_avant = int(flux.get('total_encaisse_reel') or 0)
            somme = sum(int(d['montant_paye'] or 0) for d in details)
            refus = refus_recalage_encaisse(encaisse_avant, somme)
            if refus:
                raise RefusGestePaiement(refus)
            statut = _resynchroniser_flux(conn, flux, somme, details)
            _journaliser_paiement_detail(
                conn.execute, 'paiement_encaisse_recale', id_transaction,
                f"Encaissé du flux {id_transaction} recalé de {encaisse_avant / 100:.2f} € à {somme / 100:.2f} € "
                f"(somme des paiements détaillés)",
                _etat_pour_journal(encaisse_avant, details), _etat_pour_journal(somme, details))
            resultat = _resultat_geste(conn, flux, encaisse_avant, somme, statut)
        resultat.textes_declarations = garde.textes
        return resultat

class RefusRapprochementManuel(RefusMetier):
    """Documentation retirée de la version publique."""

def _detail_marquer_paye_seul(conn, id_transaction, flux):
    """Documentation retirée de la version publique."""
    details = _details_du_flux(conn, id_transaction)
    encaisse = int(flux.get('total_encaisse_reel') or 0)
    if (len(details) == 1
            and details[0].get('reference_paiement') == LIBELLE_MARQUER_PAYE
            and int(details[0]['montant_paye'] or 0) == encaisse):
        return details, details[0]
    return details, None

def _remplacer_detail_marquer_paye(conn, id_transaction, details_avant, detail, encaisse_avant, id_ligne,
                                   montant, date_banque, reference):
    """Documentation retirée de la version publique."""
    conn.execute("DELETE FROM flux_paiements_details WHERE id = ? AND id_transaction = ?",
                 (detail['id'], id_transaction))

    conn.execute("UPDATE flux_financiers SET total_encaisse_reel = 0 WHERE id_transaction = ?",
                 (id_transaction,))
    resultat = ajouter_paiement_detail(id_transaction, date_banque, montant, mode='Virement bancaire',
                                       reference=reference, autoriser_trop_percu=True, _connexion=conn)
    trop_percu_cents = int(getattr(resultat, 'trop_percu_cents', 0) or 0)
    details_apres = _details_du_flux(conn, id_transaction)
    _journaliser_paiement_detail(
        conn.execute, 'paiement_marquer_paye_remplace', id_transaction,
        f"Paiement « Marquer payé » de {int(detail['montant_paye']) / 100:.2f} € du "
        f"{detail['date_paiement']} remplacé par la ligne bancaire {id_ligne} : "
        f"{montant / 100:.2f} € du {date_banque}"
        + (f" (trop-perçu de {trop_percu_cents / 100:.2f} €)" if trop_percu_cents else ""),
        f"montant={int(detail['montant_paye'])}, date={detail['date_paiement']}, "
        + _etat_pour_journal(encaisse_avant, details_avant),
        f"montant={montant}, date={date_banque}, " + _etat_pour_journal(montant, details_apres))
    return trop_percu_cents

_SQL_LOYERS_DU_MOIS_RECLAMANT_LE_MONTANT = """
    SELECT f.id_transaction, f.mois_facturation
    FROM flux_financiers f
    JOIN locataires l ON l.id_locataire = f.id_locataire
    JOIN biens b ON b.id_bien = l.id_bien_affecte
    WHERE b.id_societe = (SELECT b0.id_societe FROM flux_financiers f0
                          JOIN locataires l0 ON l0.id_locataire = f0.id_locataire
                          JOIN biens b0 ON b0.id_bien = l0.id_bien_affecte
                          WHERE f0.id_transaction = ?)
      AND f.mois_facturation = ? AND f.id_transaction != ?
      AND COALESCE(f.rapproche, 0) = 0 AND COALESCE(f.archive, 0) = 0
      AND """ + sql_appel_propre('f') + """ - COALESCE(f.total_encaisse_reel, 0) = ?"""

def _autre_loyer_du_mois_de_la_banque(conn, id_transaction, mois_banque, montant):
    """Documentation retirée de la version publique."""
    from db.rapprochement_loyers import restes_une_fois_reparti
    reclamants = conn.execute(_SQL_LOYERS_DU_MOIS_RECLAMANT_LE_MONTANT,
                              (id_transaction, mois_banque, id_transaction, int(montant))).fetchall()
    if not reclamants:
        return None
    loyer = conn.execute("SELECT id_locataire, mois_facturation FROM flux_financiers WHERE id_transaction = ?",
                         (id_transaction,)).fetchone()
    couverts = restes_une_fois_reparti(conn, loyer['id_locataire'], loyer['mois_facturation'] or '', mois_banque)
    return next((r for r in reclamants if couverts.get(r['id_transaction'], 1) > 0), None)

def _note_marquer_paye_conteste(conn, flux, detail, montant, date_banque):
    """Documentation retirée de la version publique."""
    mois_banque, mois_flux = date_banque[:7], str(flux.get('mois_facturation') or '')[:7]
    if mois_banque == mois_flux:
        return ''
    if not _autre_loyer_du_mois_de_la_banque(conn, flux['id_transaction'], mois_banque, montant):
        return ''
    return (f"Ligne bancaire du {_date_fr(date_banque)} ({_eur_fr(montant)}) rapprochée au loyer de {mois_flux} "
            f"SANS reprendre la date de « Marquer payé » du {_date_fr(detail['date_paiement'])} : un loyer de "
            f"{mois_banque} non payé attend aussi ce montant. Vérifiez à quel loyer correspond la ligne.")

def candidat_conteste_par_autre_mois(conn, id_transaction, montant, date_operation):
    """Documentation retirée de la version publique."""
    date_banque = _date_iso_ou_none(date_operation)
    if date_banque is None or int(montant or 0) <= 0:
        return ''
    ligne = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if not ligne:
        return ''
    mois_banque, mois_flux = date_banque[:7], str(dict(ligne).get('mois_facturation') or '')[:7]
    if mois_banque == mois_flux:
        return ''
    if not _autre_loyer_du_mois_de_la_banque(conn, id_transaction, mois_banque, montant):
        return ''
    return (f"Ligne bancaire du {_date_fr(date_banque)} ({_eur_fr(montant)}) NON rapprochée au loyer de {mois_flux} : "
            f"un loyer de {mois_banque} non payé attend aussi ce montant. Rapprochez cette ligne à la main avec le "
            "bon loyer.")

def loyers_non_payes_reclamant_le_montant(conn, id_societe, date_operation, montant):
    """Documentation retirée de la version publique."""
    date_banque = _date_iso_ou_none(date_operation)
    if date_banque is None or not id_societe or int(montant or 0) <= 0:
        return []
    annee, mois = int(date_banque[:4]), int(date_banque[5:7])
    voisins = []
    for delta in (-1, 0, 1):
        m = mois + delta
        a = annee + (m - 1) // 12
        m = (m - 1) % 12 + 1
        voisins.append(f"{a:04d}-{m:02d}")
    lignes = conn.execute(
        """SELECT f.mois_facturation
           FROM flux_financiers f
           JOIN locataires l ON l.id_locataire = f.id_locataire
           JOIN biens b ON b.id_bien = l.id_bien_affecte
           WHERE b.id_societe = ? AND f.mois_facturation IN (?, ?, ?)
             AND COALESCE(f.rapproche, 0) = 0 AND COALESCE(f.archive, 0) = 0
             AND """ + sql_appel_propre('f') + """ - COALESCE(f.total_encaisse_reel, 0) = ?
           ORDER BY f.mois_facturation""",
        (id_societe, *voisins, int(montant))).fetchall()
    return [r['mois_facturation'] for r in lignes]

class ResultatRemplacementAuto:
    """Documentation retirée de la version publique."""
    __slots__ = ('statut', 'note')

    def __init__(self, statut, note=''):
        self.statut, self.note = statut, note

    def __bool__(self):
        return self.statut == 'remplace'

def _eur_fr(centimes):
    return f"{int(centimes) / 100:.2f}".replace('.', ',') + ' €'

def remplacer_marquer_paye_par_banque_auto(conn, id_transaction, id_ligne, montant, date_operation):
    """Documentation retirée de la version publique."""
    date_banque = _date_iso_ou_none(date_operation)
    if date_banque is None or date_banque > date.today().isoformat() or int(montant or 0) <= 0:
        return ResultatRemplacementAuto('aucun')
    ligne = conn.execute("SELECT * FROM flux_financiers WHERE id_transaction = ?", (id_transaction,)).fetchone()
    if not ligne:
        return ResultatRemplacementAuto('aucun')
    flux = dict(ligne)
    if int(flux.get('rapproche') or 0) == 1 or int(flux.get('archive') or 0) == 1:
        return ResultatRemplacementAuto('aucun')
    details_avant, detail = _detail_marquer_paye_seul(conn, id_transaction, flux)
    if detail is None or int(detail['montant_paye'] or 0) != int(montant):
        return ResultatRemplacementAuto('aucun')
    ligne_txt = f"Ligne bancaire du {_date_fr(date_banque)} ({_eur_fr(montant)})"
    note_conteste = _note_marquer_paye_conteste(conn, flux, detail, int(montant), date_banque)
    if note_conteste:
        return ResultatRemplacementAuto('mois_conteste', note_conteste)
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute("SAVEPOINT k1_marquer_paye_auto")
    try:
        _remplacer_detail_marquer_paye(
            conn, id_transaction, details_avant, detail, int(flux.get('total_encaisse_reel') or 0), id_ligne,
            int(montant), date_banque, f'Rapprochement auto #{id_ligne}')

        recaler_chaine_locataire(flux.get('id_locataire'), conn,
                                 cause=f"rapprochement automatique du flux {id_transaction} (remplacement de « Marquer payé »)")
    except Exception as exc:
        conn.execute("ROLLBACK TO SAVEPOINT k1_marquer_paye_auto")
        conn.execute("RELEASE SAVEPOINT k1_marquer_paye_auto")
        import logging
        logging.warning("Remplacement automatique de « Marquer payé » par la banque %s -> %s abandonné : %s",
                        id_ligne, id_transaction, exc)
        return ResultatRemplacementAuto(
            'abandonne',
            f"{ligne_txt} : la date de la banque n'a pas pu remplacer celle de « Marquer payé » "
            "(erreur technique, rien n'est modifié) ; la date du bailleur est conservée.")
    conn.execute("RELEASE SAVEPOINT k1_marquer_paye_auto")
    annee_avant, annee_apres = str(detail['date_paiement'] or '')[:4], date_banque[:4]
    note = ''
    if annee_avant != annee_apres:
        note = (f"{ligne_txt} : paiement « Marquer payé » du {_date_fr(detail['date_paiement'])} daté du "
                f"{_date_fr(date_banque)} (date de la banque) : recette déplacée de {annee_avant} vers {annee_apres}.")
    return ResultatRemplacementAuto('remplace', note)

def rapprocher_ligne_bancaire_manuellement(id_ligne, id_transaction, choix='', part_hors_loyer=0, ecrire_la_part=None):
    """Documentation retirée de la version publique."""
    if bool(part_hors_loyer) != (ecrire_la_part is not None):
        raise RefusRapprochementManuel("Le rapprochement n'a pas été enregistré : une part du virement est sans écriture.")
    with get_db_context(commit=True) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:

            from db.rapprochement_loyers import preparer_rapprochement
            from db.fiscal._commun import euros_fr
            proposition = preparer_rapprochement(conn, id_ligne, id_transaction, choix, part_hors_loyer)
            if 'refus' in proposition:
                raise RefusRapprochementManuel(proposition['refus'])
            if ecrire_la_part is not None:
                ecrire_la_part(conn)
            ligne = dict(conn.execute("SELECT * FROM releve_bancaire WHERE id_ligne=?", (id_ligne,)).fetchone())
            flux = dict(conn.execute("SELECT * FROM flux_financiers WHERE id_transaction=?", (id_transaction,)).fetchone())
            montant = int(ligne.get('montant') or 0) - part_hors_loyer
            date_banque = _date_iso_ou_none(ligne.get('date_operation'))
            mode = proposition['mode']
            paiement_cree = mode in ('ajoute', 'remplace')
            detail_remplace = None
            trop_percu_cents = 0
            if mode == 'remplace':

                details_avant, detail_remplace = _detail_marquer_paye_seul(conn, id_transaction, flux)
                trop_percu_cents = _remplacer_detail_marquer_paye(
                    conn, id_transaction, details_avant, detail_remplace, int(flux.get('total_encaisse_reel') or 0),
                    id_ligne, montant, date_banque, f'Rapprochement manuel #{id_ligne}')
            elif mode == 'ajoute':

                conn.execute("UPDATE flux_financiers SET rapproche=0 WHERE id_transaction=?", (id_transaction,))
                ajouter_paiement_detail(id_transaction, date_banque, montant, mode='Virement bancaire',
                                        reference=f'Rapprochement manuel #{id_ligne}', autoriser_trop_percu=True,
                                        _connexion=conn)
            conn.execute("""UPDATE releve_bancaire SET statut='Rapproché',
                            id_transaction=?, id_transaction_matched=?, score_confiance=NULL
                            WHERE id_ligne=? AND id_societe=?""",
                         (id_transaction,id_transaction,id_ligne,ligne['id_societe']))
            conn.execute("UPDATE flux_financiers SET rapproche=1 WHERE id_transaction=?",(id_transaction,))
            if mode == 'rattache':
                conn.execute(
                    "INSERT INTO journal_audit (type_action, entite_type, entite_id, description, detail_avant, "
                    "detail_apres) VALUES (?, ?, ?, ?, ?, ?)",

                    ('ligne_rattachee', 'releve_bancaire', str(id_ligne),
                     f"Ligne bancaire {id_ligne} rattachée aux paiements déjà saisis du loyer {id_transaction} ("
                     + ', '.join(f"{r['libelle']} {euros_fr(r['montant'])}" for r in proposition['repartition'])
                     + ") : aucun paiement ajouté", "statut=Non rapproché",
                     f"statut=Rapproché, id_transaction={id_transaction}, "
                     f"paiements={','.join(str(i) for i in proposition['details_vises'])}"))

            if mode != 'sans_paiement' and flux.get('id_locataire'):
                recaler_chaine_locataire(
                    flux['id_locataire'], conn, cause=f"rapprochement manuel de la ligne {id_ligne} au flux {id_transaction}")
        except RefusRapprochementManuel:
            raise
        except ValueError as exc:

            raise RefusRapprochementManuel(message_pour_utilisateur(exc)) from exc
        except Exception as exc:

            raise RefusRapprochementManuel("Le rapprochement n'a pas été enregistré : la transaction a été abandonnée.") from exc

    return {'id_societe':ligne['id_societe'], 'id_ligne':id_ligne,
            'id_transaction':id_transaction, 'paiement_cree':paiement_cree,
            'paiement_sans_date':False,

            'detail_remplace': detail_remplace, 'trop_percu_cents': trop_percu_cents,

            'proposition': proposition}

def get_paiements_detail(id_transaction):
    """Documentation retirée de la version publique."""
    return fetchall("""
        SELECT * FROM flux_paiements_details
        WHERE id_transaction = ?
        ORDER BY date_paiement ASC
    """, (id_transaction,))

def deduire_trimestre_irl(date_str, type_indice='IRL'):
    """Documentation retirée de la version publique."""
    if not date_str:
        return None
    try:
        d = date.fromisoformat(str(date_str)[:10])
    except (ValueError, TypeError):
        return None

    mois = d.month
    annee = d.year

    if mois <= 3:
        trimestre_cible = 'T1'
    elif mois <= 6:
        trimestre_cible = 'T2'
    elif mois <= 9:
        trimestre_cible = 'T3'
    else:
        trimestre_cible = 'T4'

    try:
        type_indice_upper = (type_indice or 'IRL').strip().upper()
        if type_indice_upper in ('ILC', 'ILAT', 'ICC'):

            row = fetchone(
                """SELECT trimestre, annee FROM indices_ilc_ilat
                   WHERE type_indice = ?
                     AND (annee < ? OR (annee = ? AND trimestre <= ?))
                   ORDER BY annee DESC, trimestre DESC
                   LIMIT 1""",
                (type_indice_upper, annee, annee, trimestre_cible)
            )
        else:

            row = fetchone(
                """SELECT trimestre, annee FROM indices_irl
                   WHERE type_indice = 'IRL'
                     AND (annee < ? OR (annee = ? AND trimestre <= ?))
                   ORDER BY annee DESC, trimestre DESC
                   LIMIT 1""",
                (annee, annee, trimestre_cible)
            )
        if row:
            return f"{row['trimestre']}-{row['annee']}"
        return None
    except Exception as e:  # noqa : capturer tout problème de BDD
        logging.warning(f"deduire_trimestre_irl : erreur lors de la recherche en base — {e}")
        return None
