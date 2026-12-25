"""Documentation retirée de la version publique."""
from __future__ import annotations

import csv
import io
import logging
import re
from decimal import Decimal
from urllib.parse import urlsplit, parse_qs, urlencode
from datetime import datetime

from flask import (
    Blueprint, render_template, request, abort, jsonify, redirect, send_file,
    url_for, flash,
)

from db.core import (
    fetchall, fetchone,
    MODE_SUIVI_DEFAUT, normaliser_mode_suivi, impact_mode_suivi,
)
from services.alimentation_pre_comptabilite import rattacher_releve_bancaire_controle
from services.comptabilite_controle import synthese_entite, synthese_bien, dashboard_global
from db.fiscal.tva_echeance import TvaIllisible
from db.frais_avances import LIBELLE_PAYE, frais_payes_de_la_periode, libelle_du_frais_paye
from db.plancher import annee_plancher
from db.regularisation_paiements import libelle_du_paiement, paiements_de_la_periode
from services.cockpit_pre_comptabilite import construire_cockpit_entite
from services.comptes_exercices import (
    RefusCreationExercice,
    creer_compte_provisoire,
    creer_exercice_suivant,
    exercice_creable,
    lire_socle_entite,
    message_exercice_cree,
    modifier_exercice_comptable,
)
from services.couverture_navigation import (
    DOMAINE_BANCAIRE,
    DOMAINE_LOCATIF,
    DOMAINE_PATRIMONIAL,
    construire_couverture_navigation,
    domaine_actif,
    message_domaine,
    statut_domaine,
)
from services.regles_pre_comptabilite import (
    appliquer_suggestion_releve,
    creer_regle_depuis_releve_rattache,
)

from services.navigation_unifiee import est_navigation_unifiee, reponse_navigation, destination_navigation
from services.carte_interne import est_carte_interne, refus_carte_interne, verification_carte_interne
from services.refus_metier import MESSAGE_ERREUR_INTERNE, message_pour_utilisateur

bp = Blueprint('comptabilite', __name__)

def _vc05_retour_compta(fallback):
    """Documentation retirée de la version publique."""
    brut=request.form.get('retour_liste') or request.args.get('retour_liste') or ''
    parsed=urlsplit(brut)
    endpoints=('comptabilite.hub_comptabilite','comptabilite.rapprochements_liste',
               'comptabilite.alertes','comptabilite.comptabilite_controle_vue')
    endpoint=next((e for e in endpoints if parsed.path.rstrip('/')==url_for(e).rstrip('/')),None)
    if parsed.scheme or parsed.netloc or not endpoint:
        return fallback
    query=parse_qs(parsed.query)
    permis=('id_societe','id_bien','annee','onglet','statut','type_origine','page')
    return url_for(endpoint,**{k:query[k][0] for k in permis if query.get(k)})

def _vc05_refus(message, suffixe=''):
    """Documentation retirée de la version publique."""
    if est_navigation_unifiee():
        return reponse_navigation('refus', messages=[message])
    action=url_for(request.endpoint, **(request.view_args or {}))
    return refus_carte_interne('vc05-'+action+suffixe, action, message)

def _vc05_incertain(retour, message=None, suffixe=''):
    action=url_for(request.endpoint, **(request.view_args or {}))
    message=message or ("Résultat à vérifier : l'opération peut être enregistrée en tout ou partie. "
                       "Consultez les données enregistrées avant une nouvelle saisie ; ne répétez pas cet envoi.")
    if est_navigation_unifiee():
        return reponse_navigation('a_verifier', destination=retour, messages=[message])
    if est_carte_interne():
        return verification_carte_interne('vc05-'+action+suffixe,action,message,retour)
    flash(message,'warning')
    return redirect(retour)

def _vc05_cibles(id_societe=None, id_bien=None):
    """Documentation retirée de la version publique."""
    if id_bien:
        bien=fetchone("SELECT id_bien,id_societe FROM biens WHERE id_bien=?",(id_bien,))
        if not bien:
            abort(404, description="Bien introuvable dans ce contexte.")
        if id_societe and id_societe != bien.get('id_societe'):
            abort(400, description="Le bien demandé n'appartient pas à cette société. Choisissez un bien de cette société.")
        id_societe=id_societe or bien.get('id_societe')
    if id_societe and not fetchone("SELECT id_societe FROM societes WHERE id_societe=?",(id_societe,)):
        abort(404, description="Société introuvable dans ce contexte.")
    return id_societe,id_bien

def _contexte_ecritures(id_societe, annee, id_bien=None):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return None
    from db.core import get_db_context
    from services import ecritures_controle as ec
    filtre_bien = (request.args.get('an_bien') or '').strip()
    filtre_nature = (request.args.get('an_nature') or '').strip()
    try:
        with get_db_context() as conn:
            lues = ec.lire_ecritures(conn, id_societe, annee, id_bien)
    except Exception:
        logging.exception("comptabilite : écritures de %s (%s) illisibles", id_societe, annee)
        return {'erreur': "Les écritures n'ont pas pu être lues : les totaux ci-dessus restent valables. "
                          "Rechargez la page ; si le message revient, le détail est dans le journal du logiciel."}
    toutes = lues['lignes']
    lignes = ec.filtrer(toutes, filtre_bien, filtre_nature)
    libelles_biens, libelles_natures = {}, set()

    champs = [(k, v) for k, v in request.args.items() if k not in ('an_bien', 'an_nature')]
    for l in toutes:
        libelles_biens[ec.cle_bien(l)] = l['bien']
        libelles_natures.add(l['nature'])
    return {
        'erreur': '', 'entite': lues['entite'], 'note_periode': lues['note_periode'],
        'lignes': lignes, 'nb_total': len(toutes), 'totaux': ec.sous_totaux(lignes),
        'filtre_bien': filtre_bien, 'filtre_nature': filtre_nature,
        'choix_biens': sorted(libelles_biens.items(), key=lambda kv: kv[1]),
        'choix_natures': sorted(libelles_natures),
        'champs_caches': champs,

        'base_lien': request.path + '?' + urlencode(champs),
    }

def _vc05_contexte(titre, annee='', id_societe=None, id_bien=None, retour=None, fixer=False):
    """Documentation retirée de la version publique."""
    chemin=[]
    societe=fetchone("SELECT id_societe,nom_societe FROM societes WHERE id_societe=?",(id_societe,)) if id_societe else None
    bien=fetchone("SELECT id_bien,adresse_complete FROM biens WHERE id_bien=?",(id_bien,)) if id_bien else None
    if societe:
        chemin.append(societe.get('nom_societe') or societe['id_societe'])
    if bien:
        chemin.append(bien.get('adresse_complete') or bien['id_bien'])
    scope = {'niveau': 'bien' if bien else 'societe' if societe else 'global',
             'libelle': ' → '.join(chemin) if chemin else 'Toutes les sociétés'}
    if 'vue globale' in titre:
        scope = {'niveau': 'global', 'libelle': 'Détail de société et comparatif de toutes les sociétés'}
    return {'nav_scope':scope, 'fiche_mode':'lecture', 'fiche_contexte':{'titre':titre,'chemin':chemin,
        'periode':str(annee or ''),'retour_url':retour or url_for('comptabilite.hub_comptabilite'),
        'retour_libelle':'Retour à la liste'}, 'vc05_societe':societe, 'vc05_bien':bien,
        'vc05_societe_fixe':bool(fixer and societe), 'vc05_bien_fixe':bool(fixer and bien)}

def _societes_actives():
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall(
            "SELECT id_societe, nom_societe "
            "FROM societes "
            "WHERE (archive = 0 OR archive IS NULL) "
            "ORDER BY nom_societe"
        ) or []
        return [dict(r) for r in rows]
    except Exception as exc:
        from helpers import log_exception_visible
        info = log_exception_visible(
            "routes/comptabilite.py:_societes_actives", exc,
        )
        try:
            flash(
                "Impossible de charger la liste des sociétés (erreur technique, "
                f"référence {info['identifiant']}) — la liste affichée peut être "
                "incomplète ou vide sans que ce soit la réalité. Réessayez ou "
                "consultez le journal.",
                'danger',
            )
        except RuntimeError:
            pass
        return []

def _confirmation_metier_recue() -> bool:
    return request.form.get("confirmation_metier") == "1"

def _biens_de_societe(id_societe: str):
    """Documentation retirée de la version publique."""
    if not id_societe:
        return []
    try:
        rows = fetchall(
            "SELECT id_bien, adresse_complete "
            "FROM biens "
            "WHERE id_societe = ? "
            "  AND (archive = 0 OR archive IS NULL) "
            "ORDER BY adresse_complete",
            (id_societe,),
        ) or []
        return [dict(r) for r in rows]
    except Exception as exc:
        from helpers import log_exception_visible
        info = log_exception_visible(
            "routes/comptabilite.py:_biens_de_societe", exc,
        )
        try:
            flash(
                "Impossible de charger la liste des biens de cette société "
                f"(erreur technique, référence {info['identifiant']}) — la liste "
                "affichée peut être incomplète ou vide sans que ce soit la "
                "réalité. Réessayez ou consultez le journal.",
                'danger',
            )
        except RuntimeError:
            pass
        return []

def _biens_groupes_par_societe():
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall(
            """
            SELECT b.id_bien, b.adresse_complete, b.id_societe,
                   s.nom_societe
            FROM biens b
            LEFT JOIN societes s ON b.id_societe = s.id_societe
            WHERE (b.archive = 0 OR b.archive IS NULL)
              AND (s.archive = 0 OR s.archive IS NULL)
            ORDER BY s.nom_societe, b.id_bien
            """
        ) or []
    except Exception:
        rows = []
    groupes = {}
    for r in rows:
        d = dict(r)
        ids = d.get('id_societe') or ''
        if ids not in groupes:
            groupes[ids] = {
                'id_societe':   ids,
                'nom_societe':  (d.get('nom_societe') or '').strip() or ids,
                'biens':        [],
            }
        groupes[ids]['biens'].append({
            'id_bien': d.get('id_bien') or '',
            'libelle': d.get('id_bien') or '',
            'adresse': (d.get('adresse_complete') or '').strip(),
        })
    return sorted(groupes.values(), key=lambda x: x.get('nom_societe', ''))

def _annees_disponibles():
    """Documentation retirée de la version publique."""
    annee_courante = datetime.now().year
    return list(range(annee_plancher(), annee_courante + 2))

def _safe_int_arg(value, default):
    """Documentation retirée de la version publique."""
    if value is None or value == '':
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

_MODE_SUIVI_UI_LABELS = {
    'suivi_complet': 'Suivi complet bailleur',
    'suivi_locatif_limite': 'Suivi locatif allégé',
    'suivi_bancaire': 'Suivi bancaire',
    'suivi_patrimonial_veille': 'Suivi patrimonial / veille',
}

def _contexte_mode_suivi_ui(id_societe: str | None):
    mode = MODE_SUIVI_DEFAUT
    if id_societe:
        try:
            row = fetchone(
                "SELECT mode_suivi_defaut FROM societes WHERE id_societe=?",
                (id_societe,),
            )
            if row and row.get('mode_suivi_defaut'):
                mode = row.get('mode_suivi_defaut')
        except Exception:
            mode = MODE_SUIVI_DEFAUT
    try:
        impact = impact_mode_suivi(normaliser_mode_suivi(mode))
    except ValueError:
        impact = impact_mode_suivi(MODE_SUIVI_DEFAUT)
    mode = impact['mode']
    couverture_navigation = construire_couverture_navigation(
        ids_societes=[id_societe] if id_societe else None,
    )
    return {
        'mode_suivi_ui': mode,
        'mode_suivi_ui_label': impact['label'],
        'mode_suivi_ui_resume': impact['resume'],
        'mode_suivi_badge': {
            'mode': mode,
            'label': impact['label'],
            'source': 'Mode société' if id_societe else 'Mode par défaut',
            'title': impact['resume'],
        },
        'mode_suivi_ui_locatif': mode in ('suivi_complet', 'suivi_locatif_limite'),
        'mode_suivi_ui_bancaire': mode == 'suivi_bancaire',
        'mode_suivi_ui_patrimonial': mode == 'suivi_patrimonial_veille',
        'couverture_navigation': couverture_navigation,
        'couverture_locatif_active': domaine_actif(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_active': domaine_actif(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_active': domaine_actif(couverture_navigation, DOMAINE_PATRIMONIAL),
        'couverture_locatif_statut': statut_domaine(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_statut': statut_domaine(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_statut': statut_domaine(couverture_navigation, DOMAINE_PATRIMONIAL),
        'couverture_locatif_message': message_domaine(couverture_navigation, DOMAINE_LOCATIF),
        'couverture_bancaire_message': message_domaine(couverture_navigation, DOMAINE_BANCAIRE),
        'couverture_patrimonial_message': message_domaine(couverture_navigation, DOMAINE_PATRIMONIAL),
    }

@bp.route('/comptabilite-controle')
def comptabilite_controle_vue():
    """Documentation retirée de la version publique."""
    id_societe = (request.args.get('id_societe') or '').strip()
    annee      = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    id_bien    = (request.args.get('id_bien') or '').strip() or None

    if annee < annee_plancher():
        annee = annee_plancher()

    id_societe,id_bien = _vc05_cibles(id_societe,id_bien)

    societes = _societes_actives()
    biens    = _biens_de_societe(id_societe) if id_societe else []
    annees   = _annees_disponibles()

    synthese = None
    if id_societe:
        try:
            synthese = synthese_entite(id_societe, annee, id_bien)
        except TvaIllisible:
            raise
        except Exception as exc:

            import logging as _log
            _log.warning("comptabilite_controle_vue : synthese_entite a echoue : %s", exc)
            synthese = None

    return render_template(
        'comptabilite_controle.html',
        **_vc05_contexte('Vue comptable de contrôle',annee,id_societe,id_bien,fixer=bool(id_societe or id_bien)),
        societes=societes,
        biens=biens,
        annees=annees,
        filtre_id_societe=id_societe,
        filtre_annee=annee,
        filtre_id_bien=id_bien or '',
        synthese=synthese,
        ecritures=_contexte_ecritures(id_societe, annee, id_bien) if synthese else None,
    )

_CSV_HEADER = [
    'date_iso',
    'type_operation',
    'categorie_code',
    'categorie_libelle',
    'libelle',
    'sens',
    'montant_centimes',
    'id_bien',
    'libelle_bien',
    'id_locataire',
    'id_tiers',
    'type_tiers',
    'statut_rapprochement',
    'lien_document',

    'montant_deductible_centimes',
    'ligne_fiscale',

    'analytique',
]

def _avec_analytique(ligne, entite):
    """Documentation retirée de la version publique."""
    from services.ecritures_controle import analytique_texte, nature_pour_csv
    i_type, i_cat_lib, i_bien = (_CSV_HEADER.index(c) for c in ('type_operation', 'categorie_libelle', 'libelle_bien'))
    return list(ligne) + [analytique_texte(entite, ligne[i_bien], nature_pour_csv(ligne[i_type], ligne[i_cat_lib]))]

def _ligne_csv(date_iso='', type_op='', cat_code='', cat_lib='', libelle='',
                sens='', montant_centimes=0, id_bien='', libelle_bien='',
                id_locataire='', id_tiers='', type_tiers='',
                statut_rappr='', lien_doc='', montant_deductible=None, ligne_fiscale=''):
    """Documentation retirée de la version publique."""
    return [
        date_iso or '',
        type_op or '',
        cat_code or '',
        cat_lib or '',
        libelle or '',
        sens or '',
        str(int(montant_centimes or 0)),
        id_bien or '',
        libelle_bien or '',
        id_locataire or '',
        id_tiers or '',
        type_tiers or '',
        statut_rappr or '',
        lien_doc or '',
        '' if montant_deductible is None else str(int(montant_deductible)),
        ligne_fiscale or '',
    ]

def lignes_csv_depenses_travaux(id_societe, annee, id_bien=None):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from services.comptabilite_categorisation import deduire_categorie_depense, CODE_AUTRE_NON_RECUP
    from services import export_depenses_comptable as edc
    with get_db_context() as conn:
        lues = edc.lire_lignes_fiscales(conn, id_societe, annee, id_bien)
        libelles = {r['code']: r['libelle'] for r in conn.execute(
            "SELECT code, libelle FROM categories_comptables").fetchall()}
        note = edc.note_periode(lues, annee, annee_plancher(conn))
    lignes = []
    if note:

        lignes.append(_ligne_csv(type_op='information_periode', cat_code='INFO_PERIODE', cat_lib='Période du fichier',
                                 libelle=note, sens='information', montant_centimes=0))
    for d in lues['depenses']:
        code = deduire_categorie_depense(d)
        libelle_cat = libelles.get(code, code)
        if code == CODE_AUTRE_NON_RECUP and d['etat'] in (edc.ETAT_A_CLASSER, edc.ETAT_NON_DEDUCTIBLE):
            libelle_cat = d['ligne_fiscale']
        libelle = (d.get('libelle') or '').strip()
        if (d.get('fournisseur') or '').strip():
            libelle = f"{libelle} - {d['fournisseur'].strip()}".strip(' -')
        lignes.append(_ligne_csv(
            date_iso=d.get('date_depense') or '',
            type_op='depense',
            cat_code=code, cat_lib=libelle_cat, libelle=libelle,
            sens='sortant',
            montant_centimes=int(d.get('montant') or 0),
            id_bien=d.get('id_bien') or '', libelle_bien=d.get('bien_adresse') or d.get('id_bien') or '',
            statut_rappr='rapproche' if int(d.get('rapproche') or 0) else 'non_rapproche',
            lien_doc=d.get('id_ligne_bancaire') or '',
            montant_deductible=d['deductible'], ligne_fiscale=d['ligne_fiscale'],
        ))
    for t in lues['travaux']:
        description = (t.get('description') or '').strip() or t['id_travaux']
        if (t.get('prestataire') or '').strip():
            description = f"{description} - {t['prestataire'].strip()}"
        lignes.append(_ligne_csv(
            date_iso=t.get('rattachement') or '', type_op='travaux', cat_code='TRAVAUX',
            cat_lib='Travaux (module Travaux)', libelle=description,
            sens='sortant' if t['deductible_centimes'] else 'information',
            montant_centimes=int(t.get('montant_ttc') or 0),
            id_bien=t.get('id_bien') or '', libelle_bien=t.get('bien_adresse') or t.get('id_bien') or '',
            lien_doc=t['id_travaux'],
            montant_deductible=t['deductible_centimes'], ligne_fiscale=t['ligne_fiscale'],
        ))
    ajustement = lues['ajustement_emprunt']
    if ajustement:
        lignes.append(_ligne_csv(
            type_op='interets_emprunt_tableau', cat_code='EMPRUNT_TABLEAU', cat_lib="Intérêts d'emprunt (tableau)",
            libelle=ajustement['libelle'], sens='information', montant_centimes=0,
            montant_deductible=ajustement['montant'], ligne_fiscale=ajustement['ligne_fiscale'],
        ))

    for h in lues['honoraires']:
        lignes.append(_ligne_csv(
            date_iso=h['date'], type_op='honoraires_gestionnaire_deductibles', cat_code='HONORAIRES_DEDUCTIBLES',
            cat_lib='Honoraires gestionnaire (versement)', libelle=f"Honoraires du versement {h['id_versement']}",
            sens='information', montant_centimes=0, id_bien=h['id_bien'],
            libelle_bien=h['bien_adresse'] or h['id_bien'], lien_doc=h['id_versement'],
            montant_deductible=h['deductible'], ligne_fiscale=h['ligne_fiscale'],
        ))
    lignes.sort(key=lambda x: (x[0], x[1], x[4]))
    return lignes

@bp.route('/comptabilite-controle/export.csv')
def comptabilite_controle_export_csv():
    """Documentation retirée de la version publique."""
    id_societe = (request.args.get('id_societe') or '').strip()
    annee      = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    id_bien    = (request.args.get('id_bien') or '').strip() or None

    id_societe,id_bien = _vc05_cibles(id_societe,id_bien)

    if not id_societe:
        abort(400, description="Parametre id_societe obligatoire pour l'export CSV.")
    if annee < annee_plancher():
        annee = annee_plancher()

    try:
        synthese = synthese_entite(id_societe, annee, id_bien)
    except TvaIllisible:
        raise
    except Exception as exc:
        import logging as _log
        _log.warning("export_csv : synthese_entite a echoue : %s", exc)
        synthese = None

    output = io.StringIO()

    output.write('﻿')
    writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(_CSV_HEADER)
    soc_csv = fetchone("SELECT nom_societe FROM societes WHERE id_societe = ?", (id_societe,)) or {}
    entite_csv = (soc_csv.get('nom_societe') or '').strip() or id_societe

    def ecrire(ligne):
        """Documentation retirée de la version publique."""
        writer.writerow(_avec_analytique(ligne, entite_csv))

    if synthese:

        for r in synthese.get('A_regularisations', []) or []:
            ecrire(_ligne_csv(
                date_iso='',
                type_op='regularisation',
                cat_code='REGUL_CHARGES',
                cat_lib='Regularisation de charges',
                libelle=f"Regularisation {r.get('id_reg', '')}",
                sens='mixte',
                montant_centimes=int(r.get('total_decompte_syndic', 0) or 0),
                id_bien=(r.get('bien') or {}).get('id_bien', ''),
                libelle_bien=(r.get('bien') or {}).get('libelle', ''),
                id_locataire=(r.get('locataire') or {}).get('id_locataire', ''),
                id_tiers=(r.get('syndic') or {}).get('id_syndic', '') or (r.get('gestionnaire') or {}).get('id_gestionnaire', ''),
                type_tiers='syndic' if (r.get('syndic') or {}).get('id_syndic') else ('gestionnaire' if (r.get('gestionnaire') or {}).get('id_gestionnaire') else ''),
                statut_rappr=r.get('statut_rapprochement', ''),
                lien_doc=r.get('lien_rapprochement', ''),
            ))

        for det in (synthese.get('B_revenus_locatifs') or {}).get('detail_par_bien', []) or []:
            ecrire(_ligne_csv(
                type_op='loyer_encaisse',
                cat_code='LOY_ENC',
                cat_lib='Loyer encaisse',
                libelle='Loyers factures sur l annee : part encaissee a ce jour',
                sens='entrant',
                montant_centimes=int(det.get('loyers_encaisses', 0) or 0),
                id_bien=det.get('id_bien', ''),
                libelle_bien=det.get('libelle', ''),
            ))
            ecrire(_ligne_csv(
                type_op='provision_charges_encaissee',
                cat_code='PROV_CHARGES',
                cat_lib='Provision sur charges',
                libelle='Provisions facturees sur l annee : part encaissee a ce jour',
                sens='entrant',
                montant_centimes=int(det.get('provisions_encaissees', 0) or 0),
                id_bien=det.get('id_bien', ''),
                libelle_bien=det.get('libelle', ''),
            ))
            if det.get('tva_attendue') or det.get('tva_encaissee'):
                ecrire(_ligne_csv(
                    type_op='tva_loyer_encaissee',
                    cat_code='TVA_LOY',
                    cat_lib='TVA sur loyers',
                    libelle='TVA facturee sur l annee : part encaissee a ce jour',
                    sens='entrant',
                    montant_centimes=int(det.get('tva_encaissee', 0) or 0),
                    id_bien=det.get('id_bien', ''),
                    libelle_bien=det.get('libelle', ''),
                ))

        from services.ecritures_controle import NATURE_REGULARISATION
        for p in paiements_de_la_periode(f'{annee:04d}-01-01', f'{annee:04d}-12-31', id_societe, id_bien):
            ecrire(_ligne_csv(
                date_iso=p['date_paiement'], type_op='regularisation_payee', cat_code='REGUL_CHARGES',
                cat_lib=NATURE_REGULARISATION, libelle=libelle_du_paiement(p),
                sens='entrant' if p['sens'] == 'recu' else 'sortant', montant_centimes=p['montant'],
                id_bien=p['id_bien'], libelle_bien=p['bien'] or p['id_bien'], id_locataire=p['id_locataire'],
                statut_rappr='rapproche' if p['id_ligne_bancaire'] else 'non_rapproche',
                lien_doc=p['id_ligne_bancaire'] or '',
            ))

        for f in frais_payes_de_la_periode(f'{annee:04d}-01-01', f'{annee:04d}-12-31', id_societe, id_bien):
            ecrire(_ligne_csv(
                date_iso=f['date_paiement'], type_op='frais_avance_rembourse', cat_code='FRAIS_AVANCES',
                cat_lib=LIBELLE_PAYE, libelle=libelle_du_frais_paye(f), sens='entrant', montant_centimes=f['montant'],
                id_bien=f['id_bien'], libelle_bien=f['bien'] or f['id_bien'], id_locataire=f['id_locataire'],
                statut_rappr='rapproche' if f['id_ligne_bancaire'] else 'non_rapproche',
                lien_doc=f['id_ligne_bancaire'] or '',
            ))

        for g in (synthese.get('D_paiements_tiers') or {}).get('gestionnaires', []) or []:
            ecrire(_ligne_csv(
                type_op='honoraires_gestionnaire',
                cat_code='FRAIS_GESTION',
                cat_lib='Honoraires gestionnaire',
                libelle=f"Honoraires gestionnaire {g.get('nom', '')}",
                sens='sortant',
                montant_centimes=int(g.get('honoraires_centimes', 0) or 0),
                id_tiers=g.get('id_gestionnaire', ''),
                type_tiers='gestionnaire',
            ))

    for ligne in lignes_csv_depenses_travaux(id_societe, annee, id_bien):
        ecrire(ligne)

    nom_fichier = f"comptabilite_controle_{id_societe}_{annee}"
    if id_bien:
        nom_fichier += f"_{id_bien}"
    nom_fichier += ".csv"

    return send_file(io.BytesIO(output.getvalue().encode('utf-8')), mimetype='text/csv', as_attachment=True, download_name=nom_fichier)

@bp.route('/parametres/categories-comptables')
def categories_comptables_lecture():
    """Documentation retirée de la version publique."""
    try:
        rows = fetchall(
            "SELECT code, libelle, sens, recuperable_default, ordre_affichage, actif, notes "
            "FROM categories_comptables "
            "ORDER BY ordre_affichage, code"
        ) or []
        categories = [dict(r) for r in rows]
    except Exception:
        categories = []
    return render_template('categories_comptables.html',
        **_vc05_contexte('Catégories comptables — référentiel commun'), categories=categories)

def _etats_cloture_socle(id_societe, socle):
    """Documentation retirée de la version publique."""
    if not socle:
        return {}
    from db.core import get_db_context
    from db import journal_clotures as jc
    from services.registre_cpt import registre_exige
    try:
        with get_db_context() as conn:
            if not registre_exige(conn, id_societe):
                return {}
            etats = {}
            for e in socle['exercices']:
                etat = jc.etat_exercice(conn, e['id_exercice'])
                etats[e['id_exercice']] = {'etat': etat['etat'],
                                           'arrete_fr': jc.fr(etat['arrete']['date_arrete']) if etat['arrete'] else ''}
            return etats
    except Exception:
        logging.exception("comptabilite.socle_comptes_exercices : etat de cloture de %s illisible", id_societe)
        return {}

@bp.route('/comptabilite/socle', methods=['GET'])
def socle_comptes_exercices():
    """Documentation retirée de la version publique."""
    societes = _societes_actives()
    id_societe = (request.args.get('id_societe') or '').strip()

    _vc05_cibles(id_societe)
    socle = None
    erreur_socle = ''
    if id_societe:
        try:
            socle = lire_socle_entite(id_societe)
        except Exception as exc:
            logging.warning("comptabilite.socle_comptes_exercices : %s", exc)
            socle = None
            erreur_socle = (
                "Les comptes et exercices n'ont pas pu être lus. "
                "Rechargez la page ; si le message revient, le détail est dans le journal du logiciel."
            )

    creable = None
    if socle:
        try:
            creable = exercice_creable(id_societe)
        except Exception as exc:
            logging.warning("comptabilite.socle_comptes_exercices : exercice a creer %s", exc)

    lignes_releve = []
    pieces_lignes = {}
    if socle:
        try:
            from db.pieces_operations import pieces_de
            lignes_releve = [dict(r) for r in fetchall(
                "SELECT id_ligne, date_operation, libelle, montant, sens, statut "
                "FROM releve_bancaire WHERE id_societe = ? "
                "ORDER BY date_operation DESC, id_ligne DESC LIMIT 100", (id_societe,))]
            pieces_lignes = pieces_de('ligne_bancaire', [l['id_ligne'] for l in lignes_releve])
        except Exception as exc:
            logging.warning("comptabilite.socle_comptes_exercices : pieces des lignes %s", exc)

    return render_template(
        'comptabilite_socle.html',
        **_vc05_contexte('Comptes et exercices',id_societe=id_societe,fixer=bool(id_societe)),
        etat_cloture=_etats_cloture_socle(id_societe, socle),
        societes=societes,
        filtre_id_societe=id_societe,
        socle=socle,
        creable=creable,
        erreur_socle=erreur_socle,
        lignes_releve=lignes_releve,
        pieces_lignes=pieces_lignes,
    )

def _refuser_creation(message, retour, categorie='danger'):
    """Documentation retirée de la version publique."""
    if est_carte_interne() or est_navigation_unifiee():
        return _vc05_refus(message)
    flash(message, categorie)
    return redirect(retour)

def _terminer_creation(message, retour):
    """Documentation retirée de la version publique."""
    flash(message, 'success')
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=retour)
    return redirect(retour)

@bp.route('/comptabilite/socle/<id_societe>/initialiser-2026', methods=['POST'])
def socle_creer_exercice(id_societe):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    retour = url_for('comptabilite.socle_comptes_exercices', id_societe=id_societe)
    if not _confirmation_metier_recue():
        return _refuser_creation(
            "Création non effectuée : confirmez d'abord la création de l'exercice.", retour, 'warning')
    try:
        resultat = creer_exercice_suivant(id_societe, request.form.get('annee'))
    except RefusCreationExercice as exc:
        return _refuser_creation(exc.message, retour)
    except Exception as exc:
        logging.error("Création de l'exercice suivant à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(retour)
    return _terminer_creation(message_exercice_cree(resultat), retour)

@bp.route('/comptabilite/socle/<id_societe>/compte-provisoire', methods=['POST'])
def socle_creer_compte_provisoire(id_societe):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    retour = url_for('comptabilite.socle_comptes_exercices', id_societe=id_societe)
    if not _confirmation_metier_recue():
        return _refuser_creation(
            "Création non effectuée : confirmez d'abord l'ajout du compte bancaire provisoire.", retour, 'warning')
    try:
        creer_compte_provisoire(id_societe)
    except RefusCreationExercice as exc:
        return _refuser_creation(exc.message, retour)
    except Exception as exc:
        logging.error("Création du compte provisoire à vérifier : %s", exc, exc_info=True)
        return _vc05_incertain(retour)
    return _terminer_creation("Compte bancaire provisoire créé : complétez-le avec la banque et la référence.", retour)

@bp.route('/comptabilite/socle/<id_societe>/exercice/<id_exercice>/modifier', methods=['POST'])
def socle_modifier_exercice(id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    id_exercice = (id_exercice or '').strip()
    date_debut = (request.form.get('date_debut') or '').strip()
    date_fin = (request.form.get('date_fin') or '').strip()
    statut = (request.form.get('statut') or '').strip()
    regime_fiscal = (request.form.get('regime_fiscal') or '').strip()

    retour=url_for('comptabilite.socle_comptes_exercices',id_societe=id_societe)
    if (est_carte_interne() or est_navigation_unifiee()):
        from services.comptes_exercices import valider_exercice_comptable
        try:
            valider_exercice_comptable(id_societe=id_societe,date_debut=date_debut,date_fin=date_fin,
                                      statut=statut,id_exercice_exclu=id_exercice)
        except ValueError as exc:
            return _vc05_refus(message_pour_utilisateur(exc))
        if not fetchone("SELECT id_exercice FROM exercices_comptables WHERE id_exercice=? AND id_societe=? AND COALESCE(archive,0)=0",(id_exercice,id_societe)):
            return _vc05_refus("Exercice introuvable pour cette société.")
    try:
        modifier_exercice_comptable(
            id_societe=id_societe,
            id_exercice=id_exercice,
            date_debut=date_debut,
            date_fin=date_fin,
            statut=statut,
            regime_fiscal=regime_fiscal,
        )
        flash(
            f"Exercice {id_exercice} mis a jour ({date_debut} -> {date_fin}, statut {statut}).",
            "success",
        )
    except ValueError as exc:

        flash(message_pour_utilisateur(exc), "danger")
        return redirect(retour)
    except Exception as exc:
        logging.error("Modification d'exercice à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(retour)

    destination = url_for('comptabilite.socle_comptes_exercices', id_societe=id_societe)
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

def _maintenant_cloture():
    """Documentation retirée de la version publique."""
    maintenant = datetime.now().replace(microsecond=0)
    return maintenant.date().isoformat(), maintenant.isoformat(timespec='seconds')

def _cibles_cloture(id_societe):
    """Documentation retirée de la version publique."""
    _vc05_cibles(id_societe)
    ligne = fetchone("SELECT archive FROM societes WHERE id_societe=?", (id_societe,))
    if ligne and ligne.get('archive'):
        abort(404, description="Société introuvable dans ce contexte.")

def _lien_issue(issue):
    """Documentation retirée de la version publique."""
    if not issue:
        return None
    libelle, endpoint, parametres = issue
    try:
        return {'libelle': libelle, 'url': url_for(endpoint, **parametres)}
    except Exception:
        logging.warning("comptabilite.exercice_cloture : lien d'issue %s illisible", endpoint)
        return None

def _date_arrete_saisie(texte):
    """Documentation retirée de la version publique."""
    texte = (texte or '').strip()
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', texte)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else texte

def _rendre_cloture(id_societe, id_exercice, saisie=None, refus=None, statut=200):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db import journal_clotures as jc
    from helpers import montant_fr
    from modules import module_actif
    from routes.copro import montant_global
    from services import cloture_exercice as cl
    saisie = saisie or {}
    aujourdhui, _maintenant = _maintenant_cloture()
    with get_db_context() as conn:
        societe = jc.une(conn, "SELECT id_societe, nom_societe FROM societes WHERE id_societe = ?", (id_societe,))
        etat = jc.etat_exercice(conn, id_exercice)
        ex = etat['exercice']
        if societe is None or ex is None or ex['id_societe'] != id_societe or ex.get('archive'):
            abort(404, description="Exercice introuvable pour cette société.")
        registre = cl.etat_registre(conn, id_exercice)
        jeton = cl.jeton_etat(conn, id_exercice)
        conditions = []
        tardif = None
        if etat['etat'] in ('ouvert', 'a_verifier'):
            conditions = [c for c in cl.conditions_verrouillage(conn, id_societe, id_exercice, aujourdhui)]
            tardif = cl.avertissement_tardif(conn, id_exercice, aujourdhui)
        obstacles = jc.obstacles_levee(conn, id_exercice, aujourdhui, id_societe) if etat['etat'] == 'verrouille' else []
        correction = jc.message_exercice_verrouille(conn, id_exercice, aujourdhui) if etat['etat'] in (
            'verrouille', 'arrete') else ''
        historique = list(etat['journal'])
        lien_liste = None
        if module_actif('compta_ailleurs'):
            lien_liste = url_for('comptabilite_import.cloture_liste', id_societe=id_societe, id_exercice=id_exercice)
    conditions = [{'code': c.code, 'ok': c.ok, 'message': c.texte, 'lien': _lien_issue(c.issue)} for c in conditions]
    bloquantes = [c for c in conditions if not c['ok']]
    for ligne in historique:
        ligne['jour_fr'] = jc.fr(ligne['horodatage'][:10])
        ligne['heure'] = ligne['horodatage'][11:16]
        ligne['arrete_fr'] = jc.fr(ligne['date_arrete']) if ligne['date_arrete'] else ''
    verrou = etat['verrouillage']
    return render_template(
        'comptabilite_exercice_cloture.html',
        **_vc05_contexte('Clôture de l\'exercice', id_societe=id_societe, fixer=True),
        societe=societe, exercice=ex, etat=etat['etat'], verrou=verrou, arrete=etat['arrete'], historique=historique,
        conditions=conditions, bloquantes=bloquantes, tardif=tardif, obstacle=obstacles[0] if obstacles else None,
        lien_obstacle=_lien_issue(obstacles[0].issue) if obstacles else None, correction=correction,
        jeton=jeton, nb_ecritures=registre['nb'], total_global=montant_global(registre['total_debit']),
        total_exact=montant_fr(registre['total_debit']), lien_liste=lien_liste,
        debut_fr=jc.fr(ex['date_debut']), fin_fr=jc.fr(ex['date_fin']),
        verrou_jour=jc.fr(verrou['horodatage'][:10]) if verrou else '',
        verrou_heure=verrou['horodatage'][11:16] if verrou else '',
        arrete_jour=jc.fr(etat['arrete']['date_arrete']) if etat['arrete'] else '',
        saisie=saisie, refus=refus), statut

@bp.route('/comptabilite/socle/<id_societe>/exercice/<id_exercice>/cloture', methods=['GET'])
def exercice_cloture(id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    id_societe = (id_societe or '').strip()
    id_exercice = (id_exercice or '').strip()
    _cibles_cloture(id_societe)
    return _rendre_cloture(id_societe, id_exercice)

_GESTES_CLOTURE = ('verrouiller', 'arreter', 'lever')

@bp.route('/comptabilite/socle/<id_societe>/exercice/<id_exercice>/cloture', methods=['POST'])
def exercice_cloture_ecrire(id_societe, id_exercice):
    """Documentation retirée de la version publique."""
    from services import cloture_exercice as cl
    id_societe = (id_societe or '').strip()
    id_exercice = (id_exercice or '').strip()
    geste = (request.form.get('geste') or '').strip()
    if geste not in _GESTES_CLOTURE:
        abort(400, description="Geste de clôture inconnu.")
    _cibles_cloture(id_societe)
    saisie = {'geste': geste, 'initiales': (request.form.get('initiales') or '').strip(),
              'date_arrete': (request.form.get('date_arrete') or '').strip(),
              'motif': (request.form.get('motif') or '').strip(),
              'confirme': _case_cochee('confirme'),
              'accuse_ecritures_cloture': _case_cochee('accuse_ecritures_cloture'),
              'accuse_exercice_vide': _case_cochee('accuse_exercice_vide'),
              'confirme_arrete': _case_cochee('confirme_arrete')}
    jeton = request.form.get('jeton') or ''
    aujourdhui, maintenant = _maintenant_cloture()
    retour = url_for('comptabilite.exercice_cloture', id_societe=id_societe, id_exercice=id_exercice)
    try:
        if geste == 'verrouiller':
            resultat = cl.verrouiller_saisie(
                id_societe, id_exercice, initiales=saisie['initiales'], confirme=saisie['confirme'],
                accuse_ecritures_cloture=saisie['accuse_ecritures_cloture'],
                accuse_exercice_vide=saisie['accuse_exercice_vide'],
                date_arrete=_date_arrete_saisie(saisie['date_arrete']), confirme_arrete=saisie['confirme_arrete'],
                jeton=jeton, aujourdhui=aujourdhui, maintenant=maintenant)
            message = f"Saisie verrouillée. Sauvegarde vérifiée : {resultat['sauvegarde']['nom']}."
            if resultat['arrete']:
                jour = resultat['arrete']
                message += f" Arrêté des comptes enregistré au {jour[8:10]}/{jour[5:7]}/{jour[:4]} : le verrou est définitif."
            for avertissement in resultat['avertissements']:
                flash(avertissement, 'warning')
        elif geste == 'arreter':
            resultat = cl.enregistrer_arrete(
                id_societe, id_exercice, date_arrete=_date_arrete_saisie(saisie['date_arrete']),
                initiales=saisie['initiales'], confirme_arrete=saisie['confirme_arrete'], jeton=jeton,
                aujourdhui=aujourdhui, maintenant=maintenant)
            jour = resultat['arrete']
            message = (f"Arrêté des comptes enregistré au {jour[8:10]}/{jour[5:7]}/{jour[:4]} : le verrou est "
                       "définitif.")
        else:
            resultat = cl.lever_verrou(
                id_societe, id_exercice, motif=saisie['motif'], initiales=saisie['initiales'],
                confirme=saisie['confirme'], jeton=jeton, aujourdhui=aujourdhui, maintenant=maintenant)
            message = f"Verrou levé. Sauvegarde vérifiée : {resultat['sauvegarde']['nom']}."
    except cl.ClotureRefusee as exc:
        return _rendre_cloture(id_societe, id_exercice, saisie=saisie,
                               refus={'message': str(exc), 'lien': _lien_issue(exc.issue)}, statut=422)
    except Exception as exc:
        logging.error("Cloture d'exercice (%s, %s) : %s", id_societe, id_exercice, exc, exc_info=True)
        return _vc05_incertain(retour)
    flash(message, 'success')
    return redirect(retour)

def _aujourdhui_declarations():
    """Documentation retirée de la version publique."""
    from datetime import date
    return date.today().isoformat()

def _case_cochee(nom):
    """Documentation retirée de la version publique."""
    return request.form.getlist(nom)[-1:] == ['1']

def _date_saisie_en_iso(texte):
    """Documentation retirée de la version publique."""
    from db.declarations_deposees import RefusDeclaration, date_iso
    texte = (texte or '').strip()
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', texte)
    try:
        return date_iso(f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else texte)
    except ValueError:
        raise RefusDeclaration("Une date est illisible : saisissez-la au format JJ/MM/AAAA.") from None

def _euros_entiers(centimes):
    """Documentation retirée de la version publique."""
    centimes = int(centimes or 0)
    euros = (abs(centimes) + 50) // 100
    if centimes and not euros:
        return 'moins de 1 €'
    return ('-' if centimes < 0 else '') + f"{euros:,}".replace(',', ' ') + ' €'

def _rendre_declarations(id_societe, saisie=None, erreur='', statut=200):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db import declarations_deposees as dd
    saisie = saisie or {}
    aujourdhui = _aujourdhui_declarations()
    voir_archives = request.args.get('archives') == '1'
    propositions, depots, avant_depot, probleme = [], [], [], ''
    if id_societe:
        try:
            with get_db_context() as conn:
                propositions = dd.periodes_proposees(conn, id_societe, aujourdhui)
                depots = dd.lister(conn, id_societe, avec_archives=voir_archives)
                avant_depot = dd.changements_avant_depot(conn, id_societe)
        except Exception:
            logging.exception("comptabilite : declarations deposees de %s illisibles", id_societe)
            probleme = ("Les déclarations déposées n'ont pas pu être lues. Rechargez la page ; si le message revient, "
                        "le détail est dans le journal du logiciel.")
    for d in depots:
        d['periode_libelle'] = dd.libelle_periode(d['periode_debut'], d['periode_fin'])
        d['date_depot_fr'] = dd.date_fr(d['date_depot'])
    for p in propositions:
        p['valeur'] = f"{p['nature']}|{p['debut']}|{p['fin']}"
    for c in avant_depot:
        c['periode_libelle'] = dd.libelle_periode(c['periode_debut'], c['periode_fin'])
        c['montant'] = _euros_entiers(c['delta_centimes'])
        c['reponse_fr'] = dd.date_fr(str(c['reponse_le'])[:10])
        c['date_depot_fr'] = dd.date_fr(c['date_depot'])
    return render_template(
        'comptabilite_declarations.html',
        **_vc05_contexte('Déclarations déposées', id_societe=id_societe, fixer=bool(id_societe)),
        societes=_societes_actives(), filtre_id_societe=id_societe, propositions=propositions, depots=depots,
        avant_depot=avant_depot, voir_archives=voir_archives, saisie=saisie, erreur=erreur, probleme=probleme,
        aujourdhui=aujourdhui), statut

@bp.route('/comptabilite/declarations', methods=['GET'])
def declarations_deposees_vue():
    """Documentation retirée de la version publique."""
    id_societe = (request.args.get('id_societe') or '').strip()
    _vc05_cibles(id_societe)
    return _rendre_declarations(id_societe)

@bp.route('/comptabilite/echeances', methods=['GET'])
def calendrier_echeances():
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db import echeances as ech
    id_societe = (request.args.get('id_societe') or '').strip()
    _vc05_cibles(id_societe)
    aujourdhui = _aujourdhui_declarations()
    demande = (request.args.get('millesime') or '').strip()
    message = ''
    lisible = bool(re.fullmatch(r'[0-9]{4}', demande))
    millesime = _safe_int_arg(demande if lisible else '', int(aujourdhui[:4]))
    if demande and not lisible:
        message = "Millésime illisible : choisissez une année dans la liste."
    donnees, probleme = None, ''
    try:
        with get_db_context() as conn:
            donnees = ech.calendrier(conn, millesime, aujourdhui, id_societe=id_societe or None)
    except Exception:
        logging.error("comptabilite : calendrier des échéances (%s, %s) illisible", millesime, id_societe, exc_info=True)
        probleme = "Le calendrier n'a pas pu être lu : le détail est dans le journal du logiciel."
    millesimes = sorted(set(donnees['millesime_liste'] if donnees else []) | {millesime})
    return render_template(
        'comptabilite_echeances.html',
        **_vc05_contexte('Calendrier des échéances', annee=millesime, id_societe=id_societe or None),
        societes=_societes_actives(), filtre_id_societe=id_societe, millesime=millesime, millesimes=millesimes,
        donnees=donnees, probleme=probleme, message=message, aujourdhui=aujourdhui)

def _annee_das2(demande, aujourdhui):
    """Documentation retirée de la version publique."""
    demande = (demande or '').strip()
    defaut = int(aujourdhui[:4]) - 1
    if not demande:
        return defaut, ''
    if not re.fullmatch(r'[0-9]{4}', demande):
        return defaut, "Année illisible : choisissez une année dans la liste."
    return _safe_int_arg(demande, defaut), ''

def _rendre_das2(id_societe, annee_demandee, saisie=None, erreur='', erreur_societe='', statut=200):
    """Documentation retirée de la version publique."""
    from db import das2
    from db.core import get_db_context
    from db.fiscal._commun import euros_fr
    aujourdhui = _aujourdhui_declarations()
    annee, message = _annee_das2(annee_demandee, aujourdhui)
    if erreur:
        message = ''
    donnees, historiques, probleme = None, {}, ''
    try:
        with get_db_context() as conn:
            donnees = das2.cumul_das2(conn, annee, aujourdhui, id_societe=id_societe or None)
            for e in donnees['entites']:
                historiques[e['id_societe']] = [t for t in das2.traces_das2(conn, e['id_societe']) if int(t['archive'])]
        for e in donnees['entites']:
            for t in historiques[e['id_societe']]:
                t['libelle'] = das2.libelle_trace(dict(t, archive=0), t['annee'])
    except Exception:
        logging.error("comptabilite : honoraires versés (DAS2) de %s (%s) illisibles", annee, id_societe, exc_info=True)
        donnees = None
        probleme = "Les honoraires n'ont pas pu être lus : le détail est dans le journal du logiciel."
    annees = sorted(set(donnees['annees_etablies'] if donnees else []) | {annee})

    noter_possible = bool(donnees) and annee < int(aujourdhui[:4]) and donnees['seuil'] is not None
    return render_template(
        'comptabilite_das2.html',
        **_vc05_contexte('Honoraires versés (DAS2)', annee=annee, id_societe=id_societe or None),
        societes=_societes_actives(), filtre_id_societe=id_societe, annee=annee, annees=annees, donnees=donnees,
        historiques=historiques, probleme=probleme, message=message, aujourdhui=aujourdhui, saisie=saisie or {},
        erreur=erreur, erreur_societe=erreur_societe, noter_possible=noter_possible, euros_fr=euros_fr), statut

@bp.route('/comptabilite/das2', methods=['GET'])
def das2_honoraires():
    """Documentation retirée de la version publique."""
    id_societe = (request.args.get('id_societe') or '').strip()
    _vc05_cibles(id_societe)
    return _rendre_das2(id_societe, request.args.get('annee'))

def _ecrire_das2(id_societe, annee_demandee, geste, saisie=None):
    """Documentation retirée de la version publique."""
    from db import das2
    from db.core import get_db_context
    retour = url_for('comptabilite.das2_honoraires', id_societe=id_societe,
                     annee=_annee_das2(annee_demandee, _aujourdhui_declarations())[0])
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            message, annee = geste(conn, das2)
    except das2.RefusDas2 as exc:
        return _rendre_das2(id_societe, annee_demandee, saisie=saisie, erreur=str(exc), erreur_societe=id_societe)
    except Exception as exc:
        logging.error("DAS2 (%s) : %s", id_societe, exc, exc_info=True)
        return _vc05_incertain(retour)
    flash(message, 'success')
    return redirect(url_for('comptabilite.das2_honoraires', id_societe=id_societe, annee=annee))

@bp.route('/comptabilite/das2/<id_societe>/noter', methods=['POST'])
def das2_noter(id_societe):
    """Documentation retirée de la version publique."""
    _vc05_cibles(id_societe)
    saisie = {'annee': (request.form.get('annee') or '').strip(), 'etat': (request.form.get('etat') or '').strip(),
              'date_depot': (request.form.get('date_depot') or '').strip(), 'note': (request.form.get('note') or '').strip()}

    def geste(conn, das2):
        das2.noter_depot(conn, id_societe, saisie['annee'], saisie['etat'], saisie['date_depot'], saisie['note'],
                         _aujourdhui_declarations())
        annee_notee = _safe_int_arg(saisie['annee'], 0)
        return f"DAS2 de {annee_notee} notée.", annee_notee
    return _ecrire_das2(id_societe, saisie['annee'], geste, saisie)

@bp.route('/comptabilite/das2/<id_societe>/<int:id_depot>/archiver', methods=['POST'])
def das2_archiver(id_societe, id_depot):
    """Documentation retirée de la version publique."""
    _vc05_cibles(id_societe)
    annee_page = (request.form.get('annee') or '').strip()

    def geste(conn, das2):
        trace = next((t for t in das2.traces_das2(conn, id_societe) if t['id'] == id_depot), None)
        if trace is None:
            raise das2.RefusDas2("Trace introuvable : rouvrez la page des honoraires versés.")
        das2.archiver_depot(conn, id_depot)
        return f"Trace archivée : la DAS2 de {trace['annee']} n'est plus notée.", trace['annee']
    return _ecrire_das2(id_societe, annee_page, geste, {})

def _ecrire_declarations(id_societe, geste, saisie=None):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db import declarations_deposees as dd
    retour = url_for('comptabilite.declarations_deposees_vue', id_societe=id_societe)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            message = geste(conn, dd)

            from db.retours_restauration import reevaluer_a_verifier
            reevaluer_a_verifier(conn, id_societe)

        from db import journal_externe
        journal_externe.consigner()
    except dd.RefusDeclaration as exc:
        return _rendre_declarations(id_societe, saisie=saisie, erreur=str(exc))
    except Exception as exc:
        logging.error("Declarations deposees (%s) : %s", id_societe, exc, exc_info=True)
        return _vc05_incertain(retour)
    flash(message, 'success')
    return redirect(retour)

@bp.route('/comptabilite/declarations/<id_societe>/ajouter', methods=['POST'])
def declarations_deposees_ajouter(id_societe):
    _vc05_cibles(id_societe)
    saisie = {'periode': (request.form.get('periode') or '').strip(),
              'date_depot': (request.form.get('date_depot') or '').strip(),
              'date_estimee': _case_cochee('date_estimee'),
              'rectificative': _case_cochee('rectificative'),
              'note': (request.form.get('note') or '').strip()}

    def geste(conn, dd):
        propose = {f"{p['nature']}|{p['debut']}|{p['fin']}": p
                   for p in dd.periodes_proposees(conn, id_societe, _aujourdhui_declarations())}
        if saisie['periode'] not in propose:
            raise dd.RefusDeclaration("Choisissez une déclaration dans la liste : les périodes sont proposées par le "
                                      "logiciel, elles ne se tapent pas.")
        p = propose[saisie['periode']]
        dd.ajouter(conn, id_societe, p['nature'], p['debut'], p['fin'], _date_saisie_en_iso(saisie['date_depot']),
                   date_estimee=saisie['date_estimee'], rectificative=saisie['rectificative'], note=saisie['note'],
                   aujourdhui=_aujourdhui_declarations())
        return f"Dépôt enregistré : {p['nature']} {p['libelle']}."
    return _ecrire_declarations(id_societe, geste, saisie)

@bp.route('/comptabilite/declarations/<id_societe>/<int:id_depot>/corriger', methods=['POST'])
def declarations_deposees_corriger(id_societe, id_depot):
    _vc05_cibles(id_societe)
    saisie = {'corriger_id': id_depot, 'date_depot': (request.form.get('date_depot') or '').strip(),
              'date_estimee': _case_cochee('date_estimee'),
              'rectificative': _case_cochee('rectificative'),
              'note': (request.form.get('note') or '').strip()}

    def geste(conn, dd):
        existant = dd.depot(conn, id_depot)
        if not existant or existant['id_societe'] != id_societe:
            raise dd.RefusDeclaration("Dépôt introuvable pour cette société : rouvrez la liste.")
        dd.corriger(conn, id_depot, _date_saisie_en_iso(saisie['date_depot']), date_estimee=saisie['date_estimee'],
                    rectificative=saisie['rectificative'], note=saisie['note'], aujourdhui=_aujourdhui_declarations())
        return "Dépôt corrigé."
    return _ecrire_declarations(id_societe, geste, saisie)

@bp.route('/comptabilite/declarations/<id_societe>/<int:id_depot>/archiver', methods=['POST'])
def declarations_deposees_archiver(id_societe, id_depot):
    _vc05_cibles(id_societe)

    def geste(conn, dd):
        existant = dd.depot(conn, id_depot)
        if not existant or existant['id_societe'] != id_societe:
            raise dd.RefusDeclaration("Dépôt introuvable pour cette société : rouvrez la liste.")
        dd.archiver(conn, id_depot)
        return "Dépôt archivé (il reste consultable)."
    return _ecrire_declarations(id_societe, geste)

@bp.route('/comptabilite/declarations/<id_societe>/deposees-jusqu-au', methods=['POST'])
def declarations_deposees_jusqu_au(id_societe):
    _vc05_cibles(id_societe)
    saisie = {'jusqu_au': (request.form.get('jusqu_au') or '').strip()}

    def geste(conn, dd):
        jour = _date_saisie_en_iso(saisie['jusqu_au'])
        crees = dd.deposer_jusqu_au(conn, id_societe, jour, aujourdhui=_aujourdhui_declarations())
        if not crees:
            return "Rien à ajouter : toutes les périodes finies avant cette date ont déjà un dépôt."
        return (f"{len(crees)} dépôt(s) ajouté(s) à la date limite légale (date estimée, à corriger si vous "
                "connaissez la vraie date).")
    return _ecrire_declarations(id_societe, geste, saisie)

@bp.route('/comptabilite/cockpit', methods=['GET'])
def cockpit_pre_comptabilite_hub():
    """Documentation retirée de la version publique."""
    societes = _societes_actives()
    annee = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()

    id_societe = (request.args.get('id_societe') or '').strip()
    if id_societe:
        return redirect(url_for(
            'comptabilite.cockpit_pre_comptabilite',
            id_societe=id_societe,
            annee=annee,
        ), code=302)

    return render_template(
        'comptabilite_cockpit.html',
        **_vc05_contexte('Cockpit — choisir une entité',annee),
        societes=societes,
        annees=_annees_disponibles(),
        filtre_id_societe='',
        filtre_annee=annee,
        filtre_id_exercice='',
        cockpit=None,
        erreur_cockpit='',
        **_contexte_mode_suivi_ui(None),
    )

@bp.route('/comptabilite/cockpit/<id_societe>', methods=['GET'])
def cockpit_pre_comptabilite(id_societe):
    """Documentation retirée de la version publique."""
    annee = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()
    id_exercice = (request.args.get('id_exercice') or '').strip() or None

    _vc05_cibles(id_societe)
    if id_exercice and not fetchone(
            'SELECT id_exercice FROM exercices_comptables WHERE id_exercice=? AND id_societe=? AND COALESCE(archive,0)=0',
            (id_exercice,id_societe)):
        abort(404, description="Exercice introuvable dans cette société.")
    cockpit = None
    erreur_cockpit = ''
    try:
        cockpit = construire_cockpit_entite(id_societe, annee, id_exercice)
    except Exception as exc:
        logging.warning("comptabilite.cockpit_pre_comptabilite : %s", exc)
        erreur_cockpit = (
            "Erreur de lecture du cockpit pre-comptabilite. "
            "Les controles n'ont pas pu etre charges."
        )

    return render_template(
        'comptabilite_cockpit.html',
        **_vc05_contexte('Contrôles avant clôture',annee,id_societe,fixer=True),
        societes=_societes_actives(),
        annees=_annees_disponibles(),
        filtre_id_societe=id_societe,
        filtre_annee=annee,
        filtre_id_exercice=id_exercice or '',
        cockpit=cockpit,
        erreur_cockpit=erreur_cockpit,
        **_contexte_mode_suivi_ui(id_societe),
    )

@bp.route('/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/rattacher', methods=['POST'])
def cockpit_rattacher_releve_bancaire(id_societe, id_ligne):
    """Documentation retirée de la version publique."""
    annee = _safe_int_arg(request.form.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()
    filtre_id_exercice = (request.form.get('filtre_id_exercice') or '').strip()
    id_compte = (request.form.get('id_compte') or '').strip()
    id_exercice = (request.form.get('id_exercice_rattachement') or '').strip()
    memoriser_regle = request.form.get('memoriser_regle') == '1'
    mot_cle_regle = (request.form.get('mot_cle_regle') or '').strip()

    try:
        resultat = rattacher_releve_bancaire_controle(
            id_societe,
            id_ligne,
            id_compte,
            id_exercice,
        )
        if resultat.get('ok'):
            flash("Mouvement bancaire rattaché au compte et à l'exercice.", "success")
            if memoriser_regle:
                regle = creer_regle_depuis_releve_rattache(
                    id_societe,
                    id_ligne,
                    id_compte,
                    mot_cle_regle,
                    cree_par="cockpit",
                )
                if regle.get("ok") and regle.get("cree"):
                    flash("Règle de suggestion enregistrée : elle sera proposée pour les mouvements semblables.", "success")
                elif regle.get("ok"):
                    flash("Cette règle de suggestion existe déjà.", "info")
                else:
                    erreurs_regle = "; ".join(regle.get("erreurs") or ["règle refusée"])
                    flash(f"Règle non enregistrée : {erreurs_regle}.", "warning")
        else:
            erreurs = "; ".join(resultat.get('erreurs') or ["rattachement refusé"])
            if (est_carte_interne() or est_navigation_unifiee()):
                return _vc05_refus(erreurs)
            flash(f"Rattachement refusé : {erreurs}.", "warning")
    except Exception as exc:
        logging.error("Rattachement/suggestion bancaire à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(url_for('rapprochement.rapprochement',id_societe=id_societe,id_ligne=id_ligne))

    params = {"annee": annee}
    if filtre_id_exercice:
        params["id_exercice"] = filtre_id_exercice
    destination = url_for(
        'comptabilite.cockpit_pre_comptabilite',
        id_societe=id_societe,
        **params,
    )
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/comptabilite/cockpit/<id_societe>/releve/<id_ligne>/suggestion/appliquer', methods=['POST'])
def cockpit_appliquer_suggestion_releve_bancaire(id_societe, id_ligne):
    """Documentation retirée de la version publique."""
    annee = _safe_int_arg(request.form.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()
    filtre_id_exercice = (request.form.get('filtre_id_exercice') or '').strip()
    id_regle = (request.form.get('id_regle') or '').strip()

    if not _confirmation_metier_recue():
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus("Suggestion non appliquée : confirmez-la d'abord ; elle rattache et classe le mouvement bancaire.",suffixe='')
        flash(
            "Suggestion non appliquée : confirmez-la d'abord ; elle rattache et classe le mouvement bancaire.",
            "warning",
        )
        params = {"annee": annee}
        if filtre_id_exercice:
            params["id_exercice"] = filtre_id_exercice
        return redirect(url_for(
            'comptabilite.cockpit_pre_comptabilite',
            id_societe=id_societe,
            **params,
        ))

    try:
        resultat = appliquer_suggestion_releve(id_societe, id_ligne, id_regle)
        if resultat.get("ok"):
            flash("Suggestion appliquée.", "success")
        else:
            erreurs = "; ".join(resultat.get("erreurs") or ["suggestion refusée"])
            if (est_carte_interne() or est_navigation_unifiee()):
                return _vc05_refus(erreurs)
            flash(f"Suggestion refusée : {erreurs}.", "warning")
    except Exception as exc:
        logging.error("Rattachement/suggestion bancaire à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(url_for('rapprochement.rapprochement',id_societe=id_societe,id_ligne=id_ligne))

    params = {"annee": annee}
    if filtre_id_exercice:
        params["id_exercice"] = filtre_id_exercice
    destination = url_for(
        'comptabilite.cockpit_pre_comptabilite',
        id_societe=id_societe,
        **params,
    )
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

def _import_p5_07l():
    """Documentation retirée de la version publique."""
    from services.rapprochement_propositions import (
        proposer_pour_origine, libelle_origine, _lire_origine,
        diagnostiquer_origine_rapprochement, controler_coherence_origine_flux,
    )
    from services.rapprochement_engine import (
        TYPES_ORIGINE_VALIDES, TYPES_FLUX_VALIDES, _extraire_montant_origine,
    )
    from db.rapprochement_regularisation import (
        creer_rapprochement_generique,
        get_rapprochements_par_origine,
        supprimer_rapprochement_generique,
        STATUTS_VALIDES,
        texte_refus_coherence,
        TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI,
        TEXTE_REFUS_LIGNE_NON_CHOISIE,
    )
    return {
        'texte_refus_coherence':            texte_refus_coherence,
        'TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI': TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI,
        'TEXTE_REFUS_LIGNE_NON_CHOISIE':    TEXTE_REFUS_LIGNE_NON_CHOISIE,
        'proposer_pour_origine':            proposer_pour_origine,
        'libelle_origine':                  libelle_origine,
        '_lire_origine':                    _lire_origine,
        'diagnostiquer_origine_rapprochement': diagnostiquer_origine_rapprochement,
        'controler_coherence_origine_flux': controler_coherence_origine_flux,
        'TYPES_ORIGINE_VALIDES':            TYPES_ORIGINE_VALIDES,
        'TYPES_FLUX_VALIDES':               TYPES_FLUX_VALIDES,
        'creer_rapprochement_generique':    creer_rapprochement_generique,
        'get_rapprochements_par_origine':   get_rapprochements_par_origine,
        'supprimer_rapprochement_generique': supprimer_rapprochement_generique,
        'STATUTS_VALIDES':                  STATUTS_VALIDES,
        '_extraire_montant_origine':        _extraire_montant_origine,
    }

_LIBELLES_TYPE_FLUX_SAISIE = (
    ('releve_bancaire', 'Ligne du relevé bancaire'),
    ('depense', 'Dépense'),
    ('flux_financier', 'Loyer'),
    ('versement_gestionnaire', 'Versement du gestionnaire'),
    ('quittance_importee', 'Quittance importée'),
)
_ORIGINES_SANS_GARDE_LIGNE_LIBRE = ('regularisation',)

def _import_lignes_libres():
    """Documentation retirée de la version publique."""
    from services.rapprochement_propositions import ligne_releve_libre
    return ligne_releve_libre

def _euros_en_centimes(saisie):
    """Documentation retirée de la version publique."""
    from helpers import euros_saisis_en_centimes
    return euros_saisis_en_centimes(saisie)

def _entier_strict(saisie):
    """Documentation retirée de la version publique."""
    brut = (saisie or '').strip()
    if not re.fullmatch(r'-?\d+(\.0*)?', brut):
        raise ValueError("entier invalide")
    return int(Decimal(brut))

@bp.route('/rapprochement/<type_origine>/<id_origine>', methods=['GET'])
def rapprochement_generique_vue(type_origine, id_origine):
    """Documentation retirée de la version publique."""
    deps = _import_p5_07l()
    if type_origine not in deps['TYPES_ORIGINE_VALIDES']:
        abort(404)

    origine = deps['_lire_origine'](type_origine, id_origine)
    if not origine:
        abort(404)

    rapprochements = deps['get_rapprochements_par_origine'](type_origine, id_origine)
    libelle = deps['libelle_origine'](type_origine, origine)

    retour_liste=_vc05_retour_compta(url_for('comptabilite.rapprochements_liste'))

    if type_origine == 'regularisation':

        from db.core import fetchone as _fo
        reg_full = _fo(
            """
            SELECT rc.*, l.identite_complete
            FROM regularisations_charges rc
            LEFT JOIN locataires l ON l.id_locataire = rc.id_locataire
            WHERE rc.id_reg = ?
            """,
            (id_origine,),
        ) or origine
        from services.mention_decompte import avertissement_de_la_regularisation
        return render_template(
            'regularisation_rapprochement.html',
            reg=reg_full,
            rapprochements=rapprochements,
            statuts_rapprochement=sorted(deps['STATUTS_VALIDES']),
            types_flux=sorted(deps['TYPES_FLUX_VALIDES']),
            avertissement_regularisation=avertissement_de_la_regularisation(reg_full),
        )

    try:
        montant_attendu_origine = deps['_extraire_montant_origine'](origine, type_origine)
    except Exception as exc:
        logging.warning(
            "rapprochement_generique_vue(%s, %s) : montant attendu indisponible : %s",
            type_origine, id_origine, exc,
        )
        montant_attendu_origine = 0

    from services import rapprochement_propositions as _prop
    carte_origine = _prop.decrire_origine(type_origine, origine)
    id_societe_origine = (deps['diagnostiquer_origine_rapprochement'](
        type_origine, id_origine, origine=origine).get('id_societe') or '')
    lignes_candidates = []
    try:
        lignes_candidates = _prop.lister_lignes_candidates(
            carte_origine.get('sens'), id_societe_origine, carte_origine.get('date'),
            montant_attendu_origine,
        )
    except Exception as exc:
        logging.error("rapprochement_generique_vue(%s, %s) : lignes candidates indisponibles : %s",
                      type_origine, id_origine, exc, exc_info=True)

    from db.rapprochement_regularisation import MESSAGE_MONTANT_ILLISIBLE_EUROS
    return render_template(
        'rapprochement_generique.html',
        refus_montant_illisible=MESSAGE_MONTANT_ILLISIBLE_EUROS,
        **_vc05_contexte('Rapprochement — '+libelle,origine.get('annee') or origine.get('mois_facturation') or '',retour=retour_liste),
        vc05_retour_liste=retour_liste,
        type_origine=type_origine,
        id_origine=id_origine,
        origine=origine,
        libelle_origine=libelle,
        rapprochements=rapprochements,
        statuts_rapprochement=sorted(deps['STATUTS_VALIDES']),
        types_flux=sorted(deps['TYPES_FLUX_VALIDES']),
        montant_attendu_origine=montant_attendu_origine,
        carte_origine=carte_origine,
        lignes_candidates=lignes_candidates,
        id_societe_origine=id_societe_origine,
        types_flux_saisie=[(v, l) for v, l in _LIBELLES_TYPE_FLUX_SAISIE if v in deps['TYPES_FLUX_VALIDES']],
        libelles_type_flux=dict(_LIBELLES_TYPE_FLUX_SAISIE),
    )

@bp.route('/rapprochement/<type_origine>/<id_origine>/proposer', methods=['POST'])
def rapprochement_generique_proposer(type_origine, id_origine):
    """Documentation retirée de la version publique."""
    deps = _import_p5_07l()
    if type_origine not in deps['TYPES_ORIGINE_VALIDES']:
        return jsonify({'erreur': 'type_origine invalide', 'candidats': []}), 400

    origine = deps['_lire_origine'](type_origine, id_origine)
    if not origine:

        refus = deps['texte_refus_coherence']({'statut': 'a_verifier', 'message': 'origine introuvable'})
        return jsonify({'erreur': refus, 'candidats': []}), 404
    diag_origine = deps['diagnostiquer_origine_rapprochement'](
        type_origine,
        id_origine,
        origine=origine,
    )
    if not diag_origine.get('ok'):
        return jsonify({
            'erreur': deps['texte_refus_coherence'](diag_origine),
            'statut': diag_origine.get('statut') or 'a_verifier',
            'candidats': [],
        }), 422

    try:
        candidats = deps['proposer_pour_origine'](type_origine, id_origine)
    except Exception:
        logging.exception(
            "rapprochement_generique_proposer(%s, %s)",
            type_origine, id_origine,
        )
        return jsonify({'erreur': MESSAGE_ERREUR_INTERNE, 'candidats': []}), 500
    return jsonify({'candidats': candidats, 'nb': len(candidats)})

@bp.route('/rapprochement/<type_origine>/<id_origine>/creer', methods=['POST'])
def rapprochement_generique_creer(type_origine, id_origine):
    """Documentation retirée de la version publique."""
    deps = _import_p5_07l()
    if type_origine not in deps['TYPES_ORIGINE_VALIDES']:
        abort(404)

    type_flux        = (request.form.get('type_flux') or '').strip()
    id_flux          = (request.form.get('id_flux') or '').strip()
    montant_str      = request.form.get('montant_centimes') or '0'
    montant_euros    = (request.form.get('montant_euros') or '').strip()
    methode          = (request.form.get('methode') or 'manuel').strip()
    notes            = (request.form.get('notes') or '').strip()
    score_str        = request.form.get('score_confiance') or '0'

    suffixe='-manuel' if methode == 'manuel' else '-'+type_flux+'-'+id_flux
    retour=url_for('comptabilite.rapprochement_generique_vue',type_origine=type_origine,id_origine=id_origine,retour_liste=_vc05_retour_compta(url_for('comptabilite.rapprochements_liste')))

    try:
        montant_centimes = _euros_en_centimes(montant_euros) if montant_euros else _entier_strict(montant_str)
        score            = max(0, min(100, _entier_strict(score_str)))
    except (ValueError, TypeError):
        from db.rapprochement_regularisation import MESSAGE_MONTANT_ILLISIBLE_EUROS
        from helpers import avec_raison, centimes_saisis_ou_none
        refus_saisie = "Montant ou score invalide."
        if montant_euros and centimes_saisis_ou_none(montant_euros) is None:
            refus_saisie = avec_raison(MESSAGE_MONTANT_ILLISIBLE_EUROS, montant_euros)
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus(refus_saisie,suffixe=suffixe)
        flash(refus_saisie, 'danger')
        return redirect(url_for(
            'comptabilite.rapprochement_generique_vue',
            type_origine=type_origine, id_origine=id_origine,
        ))

    refus_ligne = ''
    if not type_flux:
        refus_ligne = deps['TEXTE_REFUS_TYPE_LIGNE_NON_CHOISI']
    elif not id_flux:
        refus_ligne = deps['TEXTE_REFUS_LIGNE_NON_CHOISIE']
    else:
        diag = deps['controler_coherence_origine_flux'](
            type_origine=type_origine,
            id_origine=id_origine,
            type_flux=type_flux,
            id_flux=id_flux,
        )
        if not diag.get('ok'):
            refus_ligne = deps['texte_refus_coherence'](diag)
    if refus_ligne:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus(refus_ligne,suffixe=suffixe)
        flash(refus_ligne, 'warning')
        return redirect(url_for(
            'comptabilite.rapprochement_generique_vue',
            type_origine=type_origine, id_origine=id_origine,
        ))

    from db.rapprochement_regularisation import METHODES_VALIDES
    erreur_validation=''
    if montant_centimes < 0:
        erreur_validation="Le montant du rapprochement doit être positif."
    elif methode not in METHODES_VALIDES:
        erreur_validation="Méthode de rapprochement invalide."
    elif fetchone("SELECT id_rapprochement FROM rapprochements WHERE id_origine=? AND type_flux=? AND id_flux=?",(id_origine,type_flux,id_flux)):
        erreur_validation="Un rapprochement existe déjà pour cette origine et ce flux."
    elif (type_flux == 'releve_bancaire' and type_origine not in _ORIGINES_SANS_GARDE_LIGNE_LIBRE
          and not _import_lignes_libres()(id_flux)):
        erreur_validation=("Cette ligne du relevé bancaire est déjà rapprochée. "
                           "Choisissez une autre ligne, ou supprimez d'abord le rapprochement existant.")
    if erreur_validation:
        if (est_carte_interne() or est_navigation_unifiee()):
            return _vc05_refus(erreur_validation,suffixe=suffixe)
        flash(erreur_validation,'warning')
        return redirect(retour)

    try:
        id_rappr = deps['creer_rapprochement_generique'](
            type_origine=type_origine,
            id_origine=id_origine,
            type_flux=type_flux,
            id_flux=id_flux,
            montant_centimes=montant_centimes,
            methode=methode,
            score=score,
            notes=notes,
        )
        flash(f"Rapprochement #{id_rappr} cree.", 'success')
    except Exception as exc:
        logging.error("Création du rapprochement à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(retour,suffixe=suffixe)

    destination = retour
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

@bp.route('/rapprochement/<type_origine>/<id_origine>/supprimer', methods=['POST'])
def rapprochement_generique_supprimer(type_origine, id_origine):
    """Documentation retirée de la version publique."""
    deps = _import_p5_07l()
    if type_origine not in deps['TYPES_ORIGINE_VALIDES']:
        abort(404)

    type_flux = (request.form.get('type_flux') or '').strip()
    id_flux   = (request.form.get('id_flux') or '').strip()

    suffixe='-'+type_flux+'-'+id_flux
    retour=url_for('comptabilite.rapprochement_generique_vue',type_origine=type_origine,id_origine=id_origine,retour_liste=_vc05_retour_compta(url_for('comptabilite.rapprochements_liste')))
    try:
        ok = deps['supprimer_rapprochement_generique'](
            type_origine=type_origine,
            id_origine=id_origine,
            type_flux=type_flux,
            id_flux=id_flux,
        )
        if ok:
            flash("Rapprochement supprime.", 'success')
        else:
            if (est_carte_interne() or est_navigation_unifiee()):
                return _vc05_refus("Rapprochement introuvable.",suffixe=suffixe)
            flash("Rapprochement introuvable.", 'warning')
    except Exception as exc:
        logging.error("Suppression du rapprochement à vérifier : %s",exc,exc_info=True)
        return _vc05_incertain(retour,suffixe=suffixe)
    destination = retour
    if est_navigation_unifiee():
        return reponse_navigation('succes', destination=destination)
    return redirect(destination)

_ONGLETS_HUB_VALIDES = ('vue-ensemble', 'par-entite', 'par-bien', 'a-verifier')

def _contexte_onglet_vue_ensemble(annee):
    """Documentation retirée de la version publique."""
    try:
        data = dashboard_global(annee)
    except TvaIllisible:
        raise
    except Exception as exc:
        logging.warning("comptabilite.hub_comptabilite[vue-ensemble] : dashboard_global a echoue : %s", exc)
        data = {
            'annee': annee,
            'entites': [],
            'totaux': {'total_revenus_centimes': 0, 'total_depenses_centimes': 0, 'solde_centimes': 0},
            'indicateurs_globaux': {'nb_regul_a_rapprocher': 0, 'nb_flux_non_rapproches': 0, 'nb_alertes_total': 0},
        }
    return {
        'annee': annee,
        'annees': _annees_disponibles(),
        'data': data,
    }

def _contexte_onglet_par_entite(annee, id_societe, id_bien):
    """Documentation retirée de la version publique."""
    societes = _societes_actives()
    biens    = _biens_de_societe(id_societe) if id_societe else []
    annees   = _annees_disponibles()

    synthese = None
    if id_societe:
        try:
            synthese = synthese_entite(id_societe, annee, id_bien)
        except TvaIllisible:
            raise
        except Exception as exc:
            logging.warning("comptabilite.hub_comptabilite[par-entite] : synthese_entite a echoue : %s", exc)
            synthese = None

    return {
        'societes': societes,
        'biens': biens,
        'annees': annees,
        'filtre_id_societe': id_societe,
        'filtre_annee': annee,
        'filtre_id_bien': id_bien or '',
        'synthese': synthese,
        'ecritures': _contexte_ecritures(id_societe, annee, id_bien) if synthese else None,
    }

def _societe_du_bien(id_bien):
    """Documentation retirée de la version publique."""
    bien = fetchone("SELECT id_societe FROM biens WHERE id_bien=?", (id_bien,)) if id_bien else None
    return (bien or {}).get('id_societe') or ''

def _contexte_onglet_par_bien(annee, id_bien):
    """Documentation retirée de la version publique."""
    if not id_bien:
        return {
            'groupes_biens': _biens_groupes_par_societe(),
            'annees': _annees_disponibles(),
            'annee': annee,
            'synthese': None,
            'id_bien': '',
            'bien_introuvable': False,
        }

    synthese = None
    try:
        synthese = synthese_bien(id_bien, annee)
    except TvaIllisible:
        raise
    except Exception as exc:
        logging.warning("comptabilite.hub_comptabilite[par-bien] : synthese_bien a echoue : %s", exc)
        synthese = None

    bien_introuvable = synthese is not None and synthese.get('bien') is None

    return {
        'groupes_biens': _biens_groupes_par_societe(),
        'synthese': synthese,
        'annee': annee,
        'annees': _annees_disponibles(),
        'id_bien': id_bien,
        'bien_introuvable': bien_introuvable,
        'ecritures': (_contexte_ecritures(_societe_du_bien(id_bien), annee, id_bien)
                      if synthese and synthese.get('bien') else None),
    }

def _contexte_onglet_a_verifier(annee, id_societe):
    """Documentation retirée de la version publique."""
    try:
        from services.comptabilite_alertes import (
            loyers_non_encaisses, flux_non_rapproches,
            regul_sans_justificatif, paiements_tiers_sans_document,
            ecarts_de_montant,
        )
        alertes_data = {
            'loyers_non_encaisses':         loyers_non_encaisses(id_societe, annee) or [],
            'flux_non_rapproches':          flux_non_rapproches(id_societe, annee) or [],
            'regul_sans_justificatif':      regul_sans_justificatif(id_societe, annee) or [],
            'paiements_tiers_sans_document': paiements_tiers_sans_document(id_societe, annee) or [],
            'ecarts_de_montant':            ecarts_de_montant(id_societe, annee) or [],
            'erreur_technique':             False,
            'message_technique':            '',
        }
        alertes_data['totaux_centimes'] = {
            cle: _total_centimes_alertes(alertes_data[cle], cle_montant)
            for cle, cle_montant in _CLES_MONTANT_ALERTES.items()
        }
    except Exception as exc:
        logging.exception("comptabilite.hub_comptabilite[a-verifier] : %s", exc)
        alertes_data = {
            'loyers_non_encaisses':         [],
            'flux_non_rapproches':          [],
            'regul_sans_justificatif':      [],
            'paiements_tiers_sans_document': [],
            'ecarts_de_montant':            [],
            'totaux_centimes':              {cle: 0 for cle in _CLES_MONTANT_ALERTES},
            'erreur_technique':             True,
            'message_technique': (
                "Erreur technique lors du calcul des alertes — à vérifier "
                f"({exc.__class__.__name__})."
            ),
        }
    return {
        'societes': _societes_actives(),
        'annees': _annees_disponibles(),
        'filtre_id_societe': id_societe or '',
        'filtre_annee': annee,
        'alertes': alertes_data,
    }

@bp.route('/comptabilite/', methods=['GET'])
@bp.route('/comptabilite', methods=['GET'])
def hub_comptabilite():
    """Documentation retirée de la version publique."""
    onglet = (request.args.get('onglet') or 'vue-ensemble').strip()
    if onglet not in _ONGLETS_HUB_VALIDES:
        onglet = 'vue-ensemble'

    annee      = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()
    id_societe = (request.args.get('id_societe') or '').strip()
    id_bien    = (request.args.get('id_bien') or '').strip()

    id_societe,id_bien = _vc05_cibles(id_societe,id_bien)
    contexte = {}

    if onglet == 'vue-ensemble':
        contexte.update(_contexte_onglet_vue_ensemble(annee))
        contexte['alertes'] = _contexte_onglet_a_verifier(annee, id_societe or None)['alertes']
    elif onglet == 'par-entite':
        contexte.update(_contexte_onglet_par_entite(annee, id_societe, id_bien or None))
        contexte['alertes'] = _contexte_onglet_a_verifier(annee, id_societe or None)['alertes']
    elif onglet == 'par-bien':
        contexte.update(_contexte_onglet_par_bien(annee, id_bien))
        contexte['alertes'] = _contexte_onglet_a_verifier(annee, id_societe or None)['alertes']
    elif onglet == 'a-verifier':
        contexte.update(_contexte_onglet_a_verifier(annee, id_societe or None))

    return render_template(
        'comptabilite_hub.html',
        **_vc05_contexte('Comptabilité — toutes entités' if onglet == 'vue-ensemble' else 'Comptabilité — '+onglet.replace('-',' '),annee,id_societe if onglet != 'vue-ensemble' else None,id_bien if onglet in ('par-entite','par-bien') else None,fixer=onglet != 'vue-ensemble' and bool(id_societe or id_bien)),
        onglet_actif=onglet,
        **contexte,
    )

def dashboard():
    """Documentation retirée de la version publique."""
    return hub_comptabilite()

bp.add_url_rule('/comptabilite', endpoint='dashboard', view_func=dashboard, methods=['GET'])

@bp.route('/comptabilite/entite/', methods=['GET'])
@bp.route('/comptabilite/entite', methods=['GET'])
def vue_entite_hub():
    """Documentation retirée de la version publique."""
    societes = _societes_actives()
    annees   = _annees_disponibles()
    annee    = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()

    id_societe = (request.args.get('id_societe') or '').strip()
    if id_societe:
        return redirect(url_for(
            'comptabilite.vue_entite',
            id_societe=id_societe, annee=annee,
        ), code=302)

    return render_template(
        'comptabilite_entite_hub.html',
        **_vc05_contexte('Comptabilité — choisir une entité',annee),
        societes=societes,
        annees=annees,
        annee=annee,
    )

@bp.route('/comptabilite/entite/<id_societe>', methods=['GET'])
def vue_entite(id_societe):
    """Documentation retirée de la version publique."""
    annee   = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    id_bien = (request.args.get('id_bien') or '').strip() or None
    if annee < annee_plancher():
        annee = annee_plancher()

    id_societe,id_bien = _vc05_cibles(id_societe,id_bien)

    societes = _societes_actives()
    biens    = _biens_de_societe(id_societe) if id_societe else []
    annees   = _annees_disponibles()

    synthese = None
    if id_societe:
        try:
            synthese = synthese_entite(id_societe, annee, id_bien)
        except TvaIllisible:
            raise
        except Exception as exc:
            logging.warning("comptabilite.vue_entite : synthese_entite a echoue : %s", exc)
            synthese = None

    return render_template(
        'comptabilite_controle.html',
        **_vc05_contexte('Comptabilité de l’entité',annee,id_societe,id_bien,fixer=True),
        societes=societes,
        biens=biens,
        annees=annees,
        filtre_id_societe=id_societe,
        filtre_annee=annee,
        filtre_id_bien=id_bien or '',
        synthese=synthese,
        ecritures=_contexte_ecritures(id_societe, annee, id_bien) if synthese else None,
    )

_CLES_MONTANT_ALERTES = {
    'loyers_non_encaisses':          'ecart_centimes',
    'flux_non_rapproches':           'montant_centimes',
    'regul_sans_justificatif':       'ecart_centimes',
    'paiements_tiers_sans_document': 'montant_centimes',
    'ecarts_de_montant':             'ecart_centimes',
}

def _total_centimes_alertes(lignes, cle_montant):
    """Documentation retirée de la version publique."""
    total = 0
    for ligne in (lignes or []):
        try:
            total += abs(int(ligne.get(cle_montant) or 0))
        except (TypeError, ValueError):
            continue
    return total

@bp.route('/comptabilite/alertes', methods=['GET'])
def alertes():
    """Documentation retirée de la version publique."""
    id_societe = (request.args.get('id_societe') or '').strip() or None
    annee      = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()

    _vc05_cibles(id_societe)

    try:
        from services.comptabilite_alertes import (
            loyers_non_encaisses, flux_non_rapproches,
            regul_sans_justificatif, paiements_tiers_sans_document,
            ecarts_de_montant,
        )
        alertes_data = {
            'loyers_non_encaisses':         loyers_non_encaisses(id_societe, annee) or [],
            'flux_non_rapproches':          flux_non_rapproches(id_societe, annee) or [],
            'regul_sans_justificatif':      regul_sans_justificatif(id_societe, annee) or [],
            'paiements_tiers_sans_document': paiements_tiers_sans_document(id_societe, annee) or [],
            'ecarts_de_montant':            ecarts_de_montant(id_societe, annee) or [],
            'erreur_technique':             False,
            'message_technique':            '',
        }

        alertes_data['totaux_centimes'] = {
            cle: _total_centimes_alertes(alertes_data[cle], cle_montant)
            for cle, cle_montant in _CLES_MONTANT_ALERTES.items()
        }
    except Exception as exc:
        logging.exception("comptabilite.alertes : %s", exc)
        alertes_data = {
            'loyers_non_encaisses':         [],
            'flux_non_rapproches':          [],
            'regul_sans_justificatif':      [],
            'paiements_tiers_sans_document': [],
            'ecarts_de_montant':            [],
            'totaux_centimes':              {cle: 0 for cle in _CLES_MONTANT_ALERTES},
            'erreur_technique':             True,
            'message_technique': (
                "Erreur technique lors du calcul des alertes — à vérifier "
                f"({exc.__class__.__name__})."
            ),
        }

    return render_template(
        'comptabilite_alertes.html',
        **_vc05_contexte('Alertes et contrôles' if id_societe else 'Alertes et contrôles — toutes entités',annee,id_societe,fixer=bool(id_societe)),
        societes=_societes_actives(),
        annees=_annees_disponibles(),
        filtre_id_societe=id_societe or '',
        filtre_annee=annee,
        alertes=alertes_data,
    )

_PAGE_SIZE_RAPPR_LISTE = 50
_TYPES_ORIGINE_PAGE = (
    'regularisation', 'flux_loyer_attendu', 'appel_fonds_syndic',
    'honoraires_gestionnaire', 'document',
)
_STATUTS_PAGE = (
    'non_rapproche', 'rapprochement_propose', 'rapproche_partiel',
    'rapproche_total', 'ecart_a_verifier', 'ignore',
)

@bp.route('/comptabilite/rapprochements', methods=['GET'])
def rapprochements_liste():
    """Documentation retirée de la version publique."""
    type_origine_f = (request.args.get('type_origine') or '').strip()
    statut_f       = (request.args.get('statut') or '').strip()
    id_societe_f   = (request.args.get('id_societe') or '').strip()
    annee_f        = _safe_int_arg(request.args.get('annee'), 0) or None
    page           = max(1, _safe_int_arg(request.args.get('page'), 1))

    _vc05_cibles(id_societe_f)

    if type_origine_f and type_origine_f not in _TYPES_ORIGINE_PAGE:
        if est_carte_interne():
            abort(400, description="Type d'origine inconnu : le filtre n'a pas été élargi.")
        type_origine_f = ''
    if statut_f and statut_f not in _STATUTS_PAGE:
        if est_carte_interne():
            abort(400, description="Statut inconnu : le filtre n'a pas été élargi.")
        statut_f = ''

    sql = """
        SELECT id_rapprochement, type_origine, id_origine,
               type_flux, id_flux, montant_centimes, statut, methode,
               score_confiance, date_rapprochement
        FROM rapprochements
        WHERE 1=1
    """
    params = []
    if type_origine_f:
        sql += " AND type_origine = ?"
        params.append(type_origine_f)
    if statut_f:
        sql += " AND statut = ?"
        params.append(statut_f)
    sql += " ORDER BY id_rapprochement DESC"

    try:
        rows = fetchall(sql, tuple(params)) or []
    except Exception:
        rows = []

    rows_filtres = _filtrer_rapprochements_par_societe_et_annee(
        [dict(r) for r in rows], id_societe_f or None, annee_f,
    )

    total = len(rows_filtres)
    nb_pages = max(1, (total + _PAGE_SIZE_RAPPR_LISTE - 1) // _PAGE_SIZE_RAPPR_LISTE)
    if page > nb_pages:
        page = nb_pages
    debut = (page - 1) * _PAGE_SIZE_RAPPR_LISTE
    page_rows = rows_filtres[debut:debut + _PAGE_SIZE_RAPPR_LISTE]

    for r in page_rows:
        r['libelle_origine'] = _libelle_origine_court(r.get('type_origine'), r.get('id_origine'))

    try:
        from services.comptabilite_alertes import flux_non_rapproches
        flux_a_rapprocher = flux_non_rapproches(id_societe_f or None, annee_f) or []
    except Exception as exc:
        logging.warning("comptabilite.rapprochements_liste.flux_non_rapproches : %s", exc)
        flux_a_rapprocher = []

    return render_template(
        'comptabilite_rapprochements_liste.html',
        vc05_retour_liste=url_for('comptabilite.rapprochements_liste',id_societe=id_societe_f,annee=annee_f or '',statut=statut_f,type_origine=type_origine_f,page=page),
        **_vc05_contexte('Rapprochements' if id_societe_f else 'Rapprochements — toutes entités',annee_f,id_societe_f,fixer=bool(id_societe_f)),
        rappr=page_rows,
        flux_a_rapprocher=flux_a_rapprocher,
        societes=_societes_actives(),
        annees=_annees_disponibles(),
        types_origine=_TYPES_ORIGINE_PAGE,
        statuts=_STATUTS_PAGE,
        filtre_type_origine=type_origine_f,
        filtre_statut=statut_f,
        filtre_id_societe=id_societe_f,
        filtre_annee=annee_f or '',
        page=page,
        nb_pages=nb_pages,
        total=total,
        page_size=_PAGE_SIZE_RAPPR_LISTE,
    )

def _filtrer_rapprochements_par_societe_et_annee(rows, id_societe, annee):
    """Documentation retirée de la version publique."""
    if not rows:
        return []
    if not id_societe and not annee:
        return rows

    par_type = {}
    for r in rows:
        to = r.get('type_origine') or ''
        ido = r.get('id_origine') or ''
        if not ido:
            continue
        par_type.setdefault(to, set()).add(ido)

    map_meta = {}

    def _bulk(type_origine, sql, params):
        try:
            rs = fetchall(sql, params) or []
        except Exception:
            rs = []
        return rs

    if 'regularisation' in par_type:
        ids = list(par_type['regularisation'])
        ph = ','.join('?' for _ in ids)
        rs = _bulk('regularisation',
            f"SELECT r.id_reg, r.annee, b.id_societe "
            f"FROM regularisations_charges r "
            f"LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire "
            f"LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
            f"WHERE r.id_reg IN ({ph})",
            tuple(ids),
        )
        for x in rs:
            xd = dict(x)
            map_meta[('regularisation', xd.get('id_reg'))] = {
                'id_societe': xd.get('id_societe') or '',
                'annee': int(xd.get('annee') or 0),
            }

    if 'flux_loyer_attendu' in par_type:
        ids = list(par_type['flux_loyer_attendu'])
        ph = ','.join('?' for _ in ids)
        rs = _bulk('flux_loyer_attendu',
            f"SELECT f.id_transaction, f.mois_facturation, b.id_societe "
            f"FROM flux_financiers f "
            f"LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire "
            f"LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
            f"WHERE f.id_transaction IN ({ph})",
            tuple(ids),
        )
        for x in rs:
            xd = dict(x)
            mf = (xd.get('mois_facturation') or '')[:4]
            map_meta[('flux_loyer_attendu', xd.get('id_transaction'))] = {
                'id_societe': xd.get('id_societe') or '',
                'annee': int(mf) if mf.isdigit() else 0,
            }

    if 'appel_fonds_syndic' in par_type:
        ids = list(par_type['appel_fonds_syndic'])
        ph = ','.join('?' for _ in ids)
        rs = _bulk('appel_fonds_syndic',
            f"SELECT id_depense, date_depense, id_societe "
            f"FROM depenses WHERE id_depense IN ({ph})",
            tuple(ids),
        )
        for x in rs:
            xd = dict(x)
            dd = (xd.get('date_depense') or '')[:4]
            map_meta[('appel_fonds_syndic', xd.get('id_depense'))] = {
                'id_societe': xd.get('id_societe') or '',
                'annee': int(dd) if dd.isdigit() else 0,
            }

    if 'honoraires_gestionnaire' in par_type:
        ids = list(par_type['honoraires_gestionnaire'])
        ph = ','.join('?' for _ in ids)
        rs = _bulk('honoraires_gestionnaire',
            f"SELECT v.id_versement, v.date_versement, b.id_societe "
            f"FROM versements_gestionnaire v "
            f"LEFT JOIN biens b ON v.id_bien = b.id_bien "
            f"WHERE v.id_versement IN ({ph})",
            tuple(ids),
        )
        for x in rs:
            xd = dict(x)
            dv = (xd.get('date_versement') or '')[:4]
            map_meta[('honoraires_gestionnaire', xd.get('id_versement'))] = {
                'id_societe': xd.get('id_societe') or '',
                'annee': int(dv) if dv.isdigit() else 0,
            }

    if 'document' in par_type:
        from services.rapprochement_propositions import resoudre_societes_document
        ids = list(par_type['document'])
        ph = ','.join('?' for _ in ids)
        rs = _bulk('document',
            f"SELECT id_document, annee_document FROM documents "
            f"WHERE id_document IN ({ph})",
            tuple(ids),
        )
        for x in rs:
            xd = dict(x)
            diag_doc = resoudre_societes_document(xd.get('id_document') or '')
            map_meta[('document', xd.get('id_document'))] = {
                'id_societe': (diag_doc.get('id_societe') or ''),
                'annee': int(xd.get('annee_document') or 0),
            }

    out = []
    for r in rows:
        cle = (r.get('type_origine') or '', r.get('id_origine') or '')
        meta = map_meta.get(cle)
        if id_societe and (not meta or not meta.get('id_societe') or meta['id_societe'] != id_societe):
            continue
        if annee and meta and meta.get('annee') and meta['annee'] != annee:
            continue
        out.append(r)
    return out

def _libelle_origine_court(type_origine, id_origine):
    """Documentation retirée de la version publique."""
    if not type_origine or not id_origine:
        return ''
    base = f"{type_origine}: {id_origine}"
    try:
        if type_origine == 'regularisation':
            row = fetchone(
                "SELECT r.annee, loc.identite_complete, b.adresse_complete "
                "FROM regularisations_charges r "
                "LEFT JOIN locataires loc ON r.id_locataire = loc.id_locataire "
                "LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien "
                "WHERE r.id_reg = ?",
                (id_origine,),
            )
            if row:
                d = dict(row)
                return f"Regul {d.get('annee') or ''} — {(d.get('identite_complete') or '').strip()}"
        elif type_origine == 'flux_loyer_attendu':
            row = fetchone(
                "SELECT f.mois_facturation, loc.identite_complete "
                "FROM flux_financiers f "
                "LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire "
                "WHERE f.id_transaction = ?",
                (id_origine,),
            )
            if row:
                d = dict(row)
                return f"Loyer {d.get('mois_facturation') or ''} — {(d.get('identite_complete') or '').strip()}"
        elif type_origine == 'appel_fonds_syndic':
            row = fetchone(
                "SELECT date_depense, libelle, fournisseur FROM depenses WHERE id_depense = ?",
                (id_origine,),
            )
            if row:
                d = dict(row)
                lib = (d.get('libelle') or d.get('fournisseur') or '').strip()
                return f"AF {d.get('date_depense') or ''} — {lib}"
        elif type_origine == 'honoraires_gestionnaire':
            row = fetchone(
                "SELECT date_versement, gestionnaire_nom FROM versements_gestionnaire "
                "WHERE id_versement = ?",
                (id_origine,),
            )
            if row:
                d = dict(row)
                return f"Versement {d.get('date_versement') or ''} — {(d.get('gestionnaire_nom') or '').strip()}"
        elif type_origine == 'document':
            row = fetchone(
                "SELECT nom_affiche, type_document FROM documents WHERE id_document = ?",
                (id_origine,),
            )
            if row:
                d = dict(row)
                return f"Doc {d.get('type_document') or ''} — {(d.get('nom_affiche') or '').strip()}"
    except Exception:
        import logging as _log_12d  # noqa: PLC0415
        _log_12d.error("Exception avalee silencieusement (routes/comptabilite.py:_libelle_origine_court) — dette 12d", exc_info=True)
        pass
    return base

@bp.route('/regularisations/<id_reg>/rapprochement', methods=['GET'])
def alias_rapprochement_regul_pluriel(id_reg):
    """Documentation retirée de la version publique."""
    return redirect(url_for(
        'comptabilite.rapprochement_generique_vue',
        type_origine='regularisation',
        id_origine=id_reg,
    ), code=302)

@bp.route('/comptabilite/bien/', methods=['GET'])
@bp.route('/comptabilite/bien', methods=['GET'])
def vue_bien_hub():
    """Documentation retirée de la version publique."""
    annee = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()

    id_bien = (request.args.get('id_bien') or '').strip()
    if id_bien:
        return redirect(url_for(
            'comptabilite.vue_bien',
            id_bien=id_bien, annee=annee,
        ), code=302)

    return render_template(
        'comptabilite_bien_hub.html',
        **_vc05_contexte('Comptabilité — choisir un bien',annee),
        groupes_biens=_biens_groupes_par_societe(),
        annees=_annees_disponibles(),
        annee=annee,
    )

@bp.route('/comptabilite/bien/<id_bien>', methods=['GET'])
def vue_bien(id_bien):
    """Documentation retirée de la version publique."""
    annee = _safe_int_arg(request.args.get('annee'), datetime.now().year)
    if annee < annee_plancher():
        annee = annee_plancher()

    id_societe,_ = _vc05_cibles(id_bien=id_bien)
    synthese = None
    try:
        synthese = synthese_bien(id_bien, annee)
    except TvaIllisible:
        raise
    except Exception as exc:
        logging.warning("comptabilite.vue_bien : synthese_bien a echoue : %s", exc)
        synthese = None

    bien_introuvable = synthese is not None and synthese.get('bien') is None

    return render_template(
        'comptabilite_bien.html',
        **_vc05_contexte('Comptabilité du bien',annee,id_societe,id_bien,fixer=True),
        synthese=synthese,
        annee=annee,
        annees=_annees_disponibles(),
        id_bien=id_bien,
        bien_introuvable=bien_introuvable,
        ecritures=(_contexte_ecritures(id_societe, annee, id_bien)
                   if synthese and synthese.get('bien') else None),
    )
