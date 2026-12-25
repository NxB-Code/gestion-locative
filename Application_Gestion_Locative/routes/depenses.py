"""Documentation retirée de la version publique."""
from flask import Blueprint, request, redirect, render_template, url_for, flash, abort, send_file, send_from_directory, current_app
from routes.locatif._vues_contextuelles import render_operations as _render_operations, flash_resultat_a_verifier

from database import (
    get_depenses, get_depense, get_stats_depenses, get_annees_depenses,
    get_societes, get_biens, get_bien, execute, enregistrer_action, fetchone,
    backup_db, CATEGORIES_DEPENSES, get_db_context,
)
from db.biens_prets_gratuits import lire_prets_gratuits
from services.refus_metier import RefusMetier, message_pour_utilisateur
from helpers import paginer, safe_int, safe_float, save_uploaded_file, allowed_file, OCR_UPLOAD_DIR, EXTENSIONS_OCR, TYPES_DOCUMENT_OCR, euros_to_cents, euros_to_cents_ou_none
import os, re, logging, sqlite3, json
from datetime import date, datetime, timedelta
from helpers_flash import flash_db_error
from services.rapprochement_propositions import (
    compter_depenses_sans_bien,
    proposer_rattachement_bien_depense,
)

from services.depense_document import valider_piece, contexte_pieces, etat_piece
from db.operations import FILTRE_SANS_CATEGORIE
from db.plancher import date_plancher, libelle_plancher
from db.depenses_teom import lire_part_teom_du_formulaire, categories_rangees_en_227, est_rangee_en_227
from db.depenses_rattachement import lire_saisie_rattachement, valeurs_a_ecrire, NOMS_COLONNES
from db.constats_charges import refus_recuperable
from db.factures_reparties import parts_pour_liste, refus_geste_part
from db.frais_avances import depenses_avec_frais, refus_geste_frais
from db.doublons_depenses import controler_depense, numero_requis, paires_doublons_possibles
from db.fiscal._commun import sort_categorie, SORT_CASE, societe_assujettie
from db.fiscal.amortissements import _REGIMES_AMORTISSABLES
from db.fiscal.moteur_ir import depenses_travaux_a_confirmer
from db.fiscal.par_regime import regime_lu_par_la_synthese
from db.nature_travaux import (
    NATURES_TRAVAUX, AIDE_NATURE, AIDE_NATURE_CAS_LIMITES, est_amelioration_hors_habitation, NatureInvalide, lire_nature_du_formulaire, est_construction, libelle_nature,
)
from services.ecart_pret_depose import instantane_societe, messages as messages_ecart_depose
from helpers import montant_fr

from services.navigation_unifiee import destination_navigation, est_navigation_unifiee, reponse_navigation, rediriger_localement, signer_retour

MESSAGE_MONTANT_REQUIS = "Le montant de la dépense est requis."

def render_operations(template, **contexte):
    """Documentation retirée de la version publique."""
    if request.method == 'GET':
        contexte.setdefault('operations_retour_token', signer_retour(request.full_path))
    if template == 'depense_form.html':
        contexte.update(contexte_pieces((contexte.get('depense') or {}).get('id_document_principal')))

        contexte['categories_227'] = categories_rangees_en_227(contexte.get('categories') or [])

        contexte['bloc_teom_visible'] = est_rangee_en_227((contexte.get('depense') or {}).get('categorie') or '')

        contexte.update(_contexte_travail_paye(contexte))
        contexte.update(_contexte_nature_travaux(contexte))

        enregistree = _depense_enregistree(contexte)
        contexte['biens'] = _biens_avec_l_enregistre(contexte.get('biens'), enregistree)
        contexte.update(_contexte_rattachement(contexte.get('depense') or {}, contexte, enregistree))
        if 'part_teom_saisie' not in contexte:
            enregistree = (contexte.get('depense') or {}).get('part_teom')
            if isinstance(enregistree, int):
                contexte['part_teom_saisie'] = '%d.%02d' % (enregistree // 100, enregistree % 100)
            else:
                contexte['part_teom_saisie'] = enregistree if isinstance(enregistree, str) else ''
    if template in ('depenses_liste.html', 'depense_form.html'):
        from db.pieces_operations import pieces_de
        if template == 'depenses_liste.html':
            ids = [d.get('id_depense') for d in (contexte.get('depenses') or [])]
        else:
            ids = [(contexte.get('depense') or {}).get('id_depense')]
        if template == 'depenses_liste.html':
            try:
                contexte['frais_demandes'] = depenses_avec_frais(ids)
            except Exception:
                logging.exception("Frais demandés à un locataire non lus")
                contexte['frais_demandes'] = None
        try:
            contexte['pieces_operations'] = pieces_de('depense', ids)
        except Exception:
            logging.exception("Pièces des dépenses non lues")
            contexte['pieces_operations'] = {}

        try:
            with get_db_context() as conn_parts:
                contexte['parts_reparties'] = parts_pour_liste(conn_parts, ids)
        except Exception:
            logging.exception("Parts de factures réparties non lues")
            contexte['parts_reparties'] = {}
    etat = contexte.get('carte_etat_saisie')

    if etat in ('refus', 'a_verifier') and not contexte.get('controle_doublons'):
        reponse = reponse_navigation(etat, destination=contexte.get('carte_verification_url'))
        if reponse is not None:
            return reponse
    return _render_operations(template, **contexte)

def _retour_navigation(defaut):
    destination = destination_navigation(defaut)
    return reponse_navigation('succes', destination=destination) or redirect(destination)

bp = Blueprint('depenses', __name__)

def _bien_appartient_societe(id_bien: str, id_societe: str, enregistree=None) -> bool:
    """Documentation retirée de la version publique."""
    id_bien = (id_bien or '').strip()
    id_societe = (id_societe or '').strip()
    if not id_bien or not id_societe:
        return True
    row = fetchone(
        "SELECT COALESCE(archive, 0) AS archive FROM biens WHERE id_bien = ? AND id_societe = ?",
        (id_bien, id_societe),
    )
    if not row:
        return False
    return row['archive'] == 0 or ((enregistree or {}).get('id_bien') or '').strip() == id_bien

def _depense_enregistree(contexte):
    """Documentation retirée de la version publique."""
    id_depense = (contexte.get('depense') or {}).get('id_depense')
    if contexte.get('action') != 'modifier' or not id_depense:
        return {}
    return get_depense(id_depense) or {}

def _biens_avec_l_enregistre(biens, enregistree):
    """Documentation retirée de la version publique."""
    id_bien = (enregistree.get('id_bien') or '').strip()
    if not id_bien or any(b['id_bien'] == id_bien for b in biens or []):
        return biens
    bien = get_bien(id_bien)
    return list(biens or []) + ([{**bien, 'hors_liste': True}] if bien else [])

def _coche(form, nom):
    """Documentation retirée de la version publique."""
    return (form.get(nom) or '').strip() in ('1', 'on')

def _lien_depense(d):
    """Documentation retirée de la version publique."""
    if d.get('id_facture_repartie'):
        url = url_for('factures_reparties.facture_etat', id_facture=d['id_facture_repartie'])
    else:
        url = url_for('depenses.depense_modifier', id_depense=d['id_depense'])
    date_fr = _date_fr(d.get('date_depense') or '')
    texte = ' · '.join(x for x in ((d.get('libelle') or d.get('fournisseur') or d['id_depense'])[:40], date_fr,
                                   montant_fr(int(d.get('montant') or 0)), d.get('id_societe') or '') if x)
    return {'url': url, 'texte': texte, 'id': d['id_depense']}

def _controle_doublons(conn, form, montant, *, exempter_numero=False, avant=None, exclure_ids=(), exclure_factures=()):
    """Documentation retirée de la version publique."""
    return controler_depense(
        conn, fournisseur=form.get('fournisseur'), reference=form.get('reference'), montant=montant,
        date_depense=form.get('date_depense'), categorie=form.get('categorie'),
        sans_numero=_coche(form, 'sans_numero'), autre_facture_ok=_coche(form, 'autre_facture_ok'),
        exempter_numero=exempter_numero, avant=avant, exclure_ids=exclure_ids, exclure_factures=exclure_factures,
        id_societe=form.get('id_societe') or (avant or {}).get('id_societe'))

def _refus_doublons(controle, form):
    """Documentation retirée de la version publique."""
    facture = numero_requis(form.get('categorie'))
    if controle['doublon']:
        flash("Cette facture est déjà enregistrée (même fournisseur, même numéro, même montant) : la saisir deux fois la "
              "déduirait deux fois. Rien n'a été enregistré. Si c'est une autre facture, corrigez le numéro.", 'warning')
    if controle['numero_manquant']:
        flash("Le numéro de facture est requis pour cette catégorie : saisissez-le, ou cochez « Pièce sans numéro "
              "(ticket, prélèvement) ».", 'warning')
    if controle.get('meme_numero') and not controle['doublon']:
        if facture:
            flash("Une facture de ce fournisseur porte déjà ce numéro, pour un autre montant : s'il s'agit d'un autre "
                  "paiement de la même facture (acompte, solde), cochez « Autre paiement de la même facture » pour "
                  "l'enregistrer ; sinon corrigez le numéro.", 'warning')
        else:
            flash("Une dépense de ce fournisseur porte déjà cette référence : si ce n'est pas la même pièce (échéance, "
                  "contrat, police), cochez « Ce n'est pas la même pièce » pour l'enregistrer.", 'warning')
    if controle['probables'] and not controle['doublon']:
        flash("Une dépense semble identique (même fournisseur, même montant, à 5 jours près) : cochez « C'est bien une "
              "autre facture » pour l'enregistrer.", 'warning')
    if controle.get('identiques') and not controle['doublon']:
        flash("Une dépense de même date et de même montant est déjà enregistrée pour cette société. Si c'est bien une "
              "autre dépense, cochez « C'est bien une autre facture », puis enregistrez.", 'warning')
    return {'identiques': [_lien_depense(d) for d in controle.get('identiques') or []],
            'doublon': [_lien_depense(d) for d in controle['doublon']],
            'meme_numero': [_lien_depense(d) for d in controle.get('meme_numero') or []],
            'libelle_meme_numero': ("Autre paiement de la même facture (acompte, solde)" if facture
                                    else "Ce n'est pas la même pièce (échéance, contrat, police)"),
            'probables': [_lien_depense(d) for d in controle['probables']],
            'numero_manquant': controle['numero_manquant'], 'sans_numero_coche': _coche(form, 'sans_numero')}

CHOIX_AUCUN_TRAVAIL = '__aucun__'
MSG_RETIRER_LIEN = "Retirez d'abord le travail payé."

def _est_categorie_travaux(categorie):
    """Documentation retirée de la version publique."""
    return sort_categorie(categorie) == (SORT_CASE, '224')

def _societes_ir(societes):
    """Documentation retirée de la version publique."""
    return [s.get('id_societe') for s in (societes or []) if regime_lu_par_la_synthese(s) == 'IR']

def _contexte_nature_travaux(contexte):
    """Documentation retirée de la version publique."""
    dep = contexte.get('depense') or {}
    societes_ir = _societes_ir(contexte.get('societes'))
    id_societe = (dep.get('id_societe') or contexte.get('pre_societe') or '')
    return {
        'natures_travaux': NATURES_TRAVAUX,
        'aide_nature': AIDE_NATURE,
        'aide_nature_cas_limites': AIDE_NATURE_CAS_LIMITES,
        'societes_ir': societes_ir,
        'nature_selectionnee': dep.get('nature_travaux') or '',
        'bloc_nature_visible': bool(_est_categorie_travaux(dep.get('categorie') or '') and id_societe in societes_ir),
    }

def _nature_a_renseigner(d, societes_ir):
    """Documentation retirée de la version publique."""
    return bool(_est_categorie_travaux(d.get('categorie') or '') and d.get('id_societe') in societes_ir
                and not (d.get('nature_travaux') or '').strip() and not d.get('recuperable'))

def _nature_exclue(d, societes_ir):
    """Documentation retirée de la version publique."""
    return bool(_est_categorie_travaux(d.get('categorie') or '') and d.get('id_societe') in societes_ir
                and est_construction(d.get('nature_travaux')) and not d.get('recuperable'))

def _nature_hors_habitation(d, societes_ir, usages_biens):
    """Documentation retirée de la version publique."""
    return bool(_est_categorie_travaux(d.get('categorie') or '') and d.get('id_societe') in societes_ir
                and est_amelioration_hors_habitation(d.get('nature_travaux'), usages_biens.get(d.get('id_bien')))
                and not d.get('recuperable'))

def _annee_iso(texte):
    brut = (texte or '').strip()
    return int(brut[:4]) if len(brut) >= 4 and brut[:4].isdigit() else None

def _photos_ecart_depense(couples):
    """Documentation retirée de la version publique."""
    par_societe = {}
    for id_societe, date_depense in couples:
        if (id_societe or '').strip():
            par_societe.setdefault(id_societe, set()).add(_annee_iso(date_depense))
    return [instantane_societe(i, annees) for i, annees in par_societe.items()]

def _flasher_ecarts(photos):
    """Documentation retirée de la version publique."""
    plusieurs = len(photos) > 1
    for photo in photos:
        textes = messages_ecart_depose(photo)
        prefixe = ''
        if plusieurs and textes:
            with get_db_context() as conn:
                ligne = conn.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (photo['id_societe'],)).fetchone()
            prefixe = f"{(ligne[0] if ligne and ligne[0] else photo['id_societe'])} : "
        for texte in textes:
            flash(prefixe + texte, 'warning')

def _montant_saisi_en_centimes(saisie):
    """Documentation retirée de la version publique."""
    brut = (saisie or '').strip()
    if not brut:
        return 0, None
    centimes = euros_to_cents_ou_none(brut)
    if centimes is None:
        from helpers import avec_raison
        return None, avec_raison(f"Montant illisible : « {brut[:40]} » n'est pas un montant en euros ; "
                      "saisissez par exemple 123,45.", brut)
    return centimes, None

def _lien_demande(form):
    """Documentation retirée de la version publique."""
    if 'id_travaux' not in form:
        return None
    brut = (form.get('id_travaux') or '').strip()
    if brut == CHOIX_AUCUN_TRAVAIL:
        return (None, 1)
    if not brut:
        return (None, 0)
    return (brut, 0)

def _date_iso_lisible(conn, texte):
    """Documentation retirée de la version publique."""
    texte = (texte or '').strip()
    return bool(texte) and conn.execute("SELECT strftime('%Y', ?)", (texte,)).fetchone()[0] is not None

def _date_lisible(texte):
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        return _date_iso_lisible(conn, texte)

def _refus_lien_travail(conn, d, id_travaux):
    """Documentation retirée de la version publique."""
    if int(d.get('archive') or 0):
        return "Cette dépense est archivée : elle ne peut pas payer un travail.", ''
    t = conn.execute(
        "SELECT t.id_bien, t.deductible, COALESCE(t.archive, 0) AS archive, b.id_societe "
        "FROM travaux t LEFT JOIN biens b ON b.id_bien = t.id_bien WHERE t.id_travaux = ?", (id_travaux,)).fetchone()
    if not t or t['archive']:
        return "Ce travail n'existe pas ou est archivé.", ''
    if int(t['deductible'] or 0) != 1:
        return "Ce travail n'est pas déductible : une dépense ne peut pas le payer.", ''
    id_societe = (d.get('id_societe') or '').strip()
    if not id_societe or (t['id_societe'] or '') != id_societe:
        return "Ce travail est d'une autre société que la dépense.", ''
    id_bien = (d.get('id_bien') or '').strip()
    if id_bien and id_bien != t['id_bien']:
        return "Ce travail est d'un autre bien que la dépense.", ''
    if not _est_categorie_travaux(d.get('categorie') or ''):
        return "Seule une dépense de travaux (entretien, réparation, amélioration) peut payer un travail.", ''
    if safe_int(d.get('recuperable'), 0) == 1:
        return "Une dépense récupérable sur le locataire ne paie pas un travail déductible.", ''
    if not _date_iso_lisible(conn, d.get('date_depense')):
        return "La date de la dépense est requise pour la lier à un travail.", ''
    return None, t['id_bien']

def _date_fr(iso):
    iso = (iso or '').strip()
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if len(iso) >= 10 and iso[4] == '-' else iso

def _travaux_proposables(conn, id_societe=None, id_bien=None):
    """Documentation retirée de la version publique."""
    sql = ("SELECT t.id_travaux, t.id_bien, t.description, t.montant_ttc, t.amortissable, b.id_societe, s.regime_fiscal, "
           "COALESCE(NULLIF(TRIM(t.date_paiement), ''), NULLIF(TRIM(t.date_fin), ''), NULLIF(TRIM(t.date_debut), ''), '') "
           "AS date_ref, "
           "(SELECT COUNT(*) FROM depenses dl WHERE dl.id_travaux = t.id_travaux AND COALESCE(dl.archive, 0) = 0) "
           "AS nb_lies "
           "FROM travaux t JOIN biens b ON b.id_bien = t.id_bien LEFT JOIN societes s ON s.id_societe = b.id_societe "
           "WHERE COALESCE(t.archive, 0) = 0 AND t.deductible = 1 AND COALESCE(t.statut, '') <> 'Annulé'")
    params = []
    if id_societe is not None:
        sql += " AND b.id_societe = ?"
        params.append(id_societe)
    if id_bien:
        sql += " AND t.id_bien = ?"
        params.append(id_bien)
    sql += " ORDER BY (nb_lies > 0), t.id_bien, date_ref, t.id_travaux"
    return [_travail_pour_menu(r) for r in conn.execute(sql, params).fetchall()]

def _travail_pour_menu(r):
    """Documentation retirée de la version publique."""
    immobilise = (int(r['amortissable'] or 0) == 1
                  and (r['regime_fiscal'] or '').strip() in _REGIMES_AMORTISSABLES)
    morceaux = [r['id_bien'], (r['description'] or '').strip()[:40] or r['id_travaux'],
                montant_fr(int(r['montant_ttc'] or 0))]
    if r['date_ref']:
        morceaux.append(_date_fr(r['date_ref']))
    return {'id': r['id_travaux'], 'id_bien': r['id_bien'], 'montant': int(r['montant_ttc'] or 0),
            'date_ref': r['date_ref'], 'nb_lies': r['nb_lies'], 'immobilise': immobilise,
            'label': ' · '.join(morceaux) + (' (immobilisé)' if immobilise else '')}

def _travail_probable(d, travaux):
    """Documentation retirée de la version publique."""
    try:
        date_dep = date.fromisoformat((d.get('date_depense') or '').strip()[:10])
    except ValueError:
        return None
    id_bien = (d.get('id_bien') or '').strip()
    probables = []
    for t in travaux:
        if t['nb_lies'] or (id_bien and t['id_bien'] != id_bien) or t['montant'] != int(d.get('montant') or 0):
            continue
        try:
            date_t = date.fromisoformat((t['date_ref'] or '').strip()[:10])
        except ValueError:
            continue
        if abs((date_dep - date_t).days) <= 60:
            probables.append(t['id'])
    return probables[0] if len(probables) == 1 else None

def _contexte_travail_paye(contexte):
    """Documentation retirée de la version publique."""
    dep = contexte.get('depense') or {}
    categories = contexte.get('categories') or []
    choix = dep.get('id_travaux')
    if choix == CHOIX_AUCUN_TRAVAIL or (choix is None and safe_int(dep.get('sans_travail'), 0)):
        selection = CHOIX_AUCUN_TRAVAIL
    else:
        selection = str(choix).strip() if choix else ''
    with get_db_context() as conn:
        if contexte.get('action') == 'modifier':
            travaux = _travaux_proposables(conn, (dep.get('id_societe') or '').strip(),
                                           (dep.get('id_bien') or '').strip())
        else:
            travaux = _travaux_proposables(conn)
        if selection and selection != CHOIX_AUCUN_TRAVAIL and selection not in {t['id'] for t in travaux}:

            r = conn.execute(
                "SELECT t.id_travaux, t.id_bien, t.description, t.montant_ttc, t.amortissable, b.id_societe, "
                "s.regime_fiscal, COALESCE(NULLIF(TRIM(t.date_paiement), ''), NULLIF(TRIM(t.date_fin), ''), "
                "NULLIF(TRIM(t.date_debut), ''), '') AS date_ref, 0 AS nb_lies "
                "FROM travaux t LEFT JOIN biens b ON b.id_bien = t.id_bien "
                "LEFT JOIN societes s ON s.id_societe = b.id_societe WHERE t.id_travaux = ?", (selection,)).fetchone()
            if r:
                travaux.append(_travail_pour_menu(r))
    return {
        'travaux_choix': travaux,
        'travail_selectionne': selection,

        'bloc_travail_visible': (_est_categorie_travaux(dep.get('categorie') or '')
                                 or selection not in ('', CHOIX_AUCUN_TRAVAIL)),
        'categories_224': [c for c in categories if _est_categorie_travaux(c)],
        'choix_aucun_travail': CHOIX_AUCUN_TRAVAIL,
    }

def _ids_depenses_bien_prete(depenses):
    """Documentation retirée de la version publique."""
    couples = {((d.get('id_societe') or ''), (d.get('date_depense') or '')[:4]) for d in depenses
               if d.get('id_bien') and (d.get('date_depense') or '')[:4].isdigit()}
    prets_entiers = set()
    if couples:
        with get_db_context() as conn:
            for id_societe, annee in couples:
                if not id_societe:
                    continue
                prets_entiers.update(
                    (id_societe, annee, id_bien)
                    for id_bien, pret in lire_prets_gratuits(conn, id_societe, annee).items() if pret['annee_entiere'])
    return {d.get('id_depense') for d in depenses
            if ((d.get('id_societe') or ''), (d.get('date_depense') or '')[:4], d.get('id_bien')) in prets_entiers}

def _usages_biens_des_depenses(depenses):
    """Documentation retirée de la version publique."""
    ids = sorted({d.get('id_bien') for d in depenses if d.get('id_bien')})
    if not ids:
        return {}
    with get_db_context() as conn:
        return {r['id_bien']: r['usage_bien'] for r in conn.execute(
            "SELECT id_bien, usage_bien FROM biens WHERE id_bien IN (" + ", ".join("?" * len(ids)) + ")", ids).fetchall()}

@bp.route('/depenses')
def depenses_liste():
    from services.retour_carte import preparer_retour_carte
    preparer_retour_carte()
    id_societe = request.args.get('id_societe', '')
    id_bien    = request.args.get('id_bien', '')
    categorie  = request.args.get('categorie', '')
    annee      = request.args.get('annee', '')
    recherche  = request.args.get('q', '').strip()
    sans_bien  = request.args.get('sans_bien', '') == '1'
    page       = safe_int(request.args.get('page'), 1)
    societes = get_societes()

    lien_travaux = False
    annee_lien = safe_int(annee, 0)
    if (request.args.get('a_faire') == 'lien_travaux' and id_societe
            and any(s.get('id_societe') == id_societe for s in societes) and 2000 <= annee_lien <= 2100):
        lien_travaux = True
    if lien_travaux:

        with get_db_context() as conn:
            a_confirmer = depenses_travaux_a_confirmer(conn, id_societe, annee_lien)
        par_id = {d.get('id_depense'): d for d in get_depenses(id_societe, None, None, None)}
        depenses_all = [par_id[p['id_depense']] for p in a_confirmer['depenses'] if p['id_depense'] in par_id]
        id_bien = categorie = recherche = ''
        sans_bien = False
    else:
        depenses_all = get_depenses(
            id_societe or None, id_bien or None,
            categorie or None, annee or None
        )
    societes_ir = set(_societes_ir(societes))
    nature_a_faire = (request.args.get('a_faire') == 'nature_travaux' and not lien_travaux and id_societe
                      and any(s.get('id_societe') == id_societe for s in societes) and 2000 <= annee_lien <= 2100)
    if nature_a_faire:
        depenses_all = [d for d in depenses_all if _nature_a_renseigner(d, societes_ir)]
    stats    = get_stats_depenses(id_societe or None, annee or None)
    biens    = get_biens(id_societe or None)
    annees   = get_annees_depenses()
    if not annees:
        annees = [str(date.today().year)]
    nb_sans_bien = compter_depenses_sans_bien(id_societe or None)
    if sans_bien:
        depenses_all = [
            d for d in depenses_all
            if not (d.get('id_bien') or '').strip()

            and not (not (d.get('montant') or 0) and d.get('id_facture_repartie'))
        ]
    if recherche:
        r = recherche.lower()
        depenses_all = [d for d in depenses_all
                        if r in (d.get('libelle') or '').lower()
                        or r in (d.get('fournisseur') or '').lower()
                        or r in (d.get('categorie') or '').lower()
                        or r in (d.get('reference') or '').lower()]
    depenses, pg = paginer(depenses_all, page, par_page=25)
    usages_biens = _usages_biens_des_depenses(depenses)
    suggestions_biens = {}
    if sans_bien:
        suggestions_biens = {
            d.get('id_depense'): proposer_rattachement_bien_depense(d)
            for d in depenses
            if d.get('id_depense')
        }
    depenses_recherche_args = {
        'id_societe': id_societe,
        'id_bien': id_bien,
        'categorie': categorie,
        'annee': annee,
    }
    if sans_bien:
        depenses_recherche_args['sans_bien'] = '1'
    depenses_recherche_args = {
        k: v for k, v in depenses_recherche_args.items() if v
    }
    depenses_pagination_args = dict(depenses_recherche_args)
    if recherche:
        depenses_pagination_args['q'] = recherche
    if nature_a_faire:
        depenses_pagination_args['a_faire'] = 'nature_travaux'
    travaux_par_depense = {}
    if lien_travaux:
        depenses_pagination_args = {'id_societe': id_societe, 'annee': annee_lien, 'a_faire': 'lien_travaux'}
        with get_db_context() as conn:
            proposables = _travaux_proposables(conn, id_societe)
        for d in depenses:
            bien_d = (d.get('id_bien') or '').strip()
            options = [t for t in proposables if not bien_d or t['id_bien'] == bien_d]
            travaux_par_depense[d.get('id_depense')] = {
                'options': options, 'suggere': _travail_probable(d, options)}
    return render_operations('depenses_liste.html',
                           lien_travaux=lien_travaux, annee_lien=annee_lien,
                           travaux_par_depense=travaux_par_depense,
                           choix_aucun_travail=CHOIX_AUCUN_TRAVAIL,
                           depenses=depenses, stats=stats, pg=pg,
                           depenses_bien_prete=_ids_depenses_bien_prete(depenses),
                           depenses_nature_a_renseigner={d.get('id_depense') for d in depenses
                                                         if _nature_a_renseigner(d, societes_ir)},
                           depenses_construction={d.get('id_depense') for d in depenses
                                                  if _nature_exclue(d, societes_ir)},
                           depenses_hors_habitation={d.get('id_depense') for d in depenses
                                                     if _nature_hors_habitation(d, societes_ir, usages_biens)},
                           total_filtre=sum(d.get('montant') or 0 for d in depenses_all),
                           nb_filtre=len(depenses_all),
                           societes=societes, biens=biens,
                           annees=annees, categories=CATEGORIES_DEPENSES,
                           filtre_societe=id_societe, filtre_bien=id_bien,
                           filtre_categorie=categorie, filtre_annee=annee,
                           sans_categorie_valeur=FILTRE_SANS_CATEGORIE,
                           recherche=recherche,
                           sans_bien=sans_bien,
                           nb_sans_bien=nb_sans_bien,
                           suggestions_biens=suggestions_biens,
                           depenses_recherche_args=depenses_recherche_args,
                           depenses_pagination_args=depenses_pagination_args,
                           placeholder="Rechercher une dépense…")

@bp.route('/depenses/doublons-possibles')
def depenses_doublons_possibles():
    """Documentation retirée de la version publique."""
    with get_db_context() as conn:
        paires = paires_doublons_possibles(conn)
    for p in paires:
        p['lien_a'], p['lien_b'] = _lien_depense(p['a']), _lien_depense(p['b'])
    return render_operations('depenses_doublons.html', paires=paires)

def _nom_du_payeur(id_locataire):
    """Documentation retirée de la version publique."""
    from db.paye_par_locataire import nom_du_locataire
    return nom_du_locataire(id_locataire) if id_locataire else ''

def _contexte_rattachement(d, contexte, enregistree=None):
    """Documentation retirée de la version publique."""
    enregistree = enregistree or {}
    payeur = (enregistree.get('id_associe_payeur') or '') if enregistree.get('paye_par') == 'associe' else ''
    with get_db_context() as conn:
        assujettie = societe_assujettie(conn, d.get('id_societe') or contexte.get('pre_societe') or '')
        associes = [dict(r) for r in conn.execute(
            "SELECT a.id_associe, a.nom_complet, a.id_societe, s.nom_societe, "
            "CASE WHEN COALESCE(a.statut, 'Actif') = 'Actif' THEN '' ELSE 'sorti' END AS depart FROM associes a "
            "LEFT JOIN societes s ON s.id_societe = a.id_societe "
            "WHERE COALESCE(a.statut, 'Actif') = 'Actif' OR a.id_associe = ? "
            "ORDER BY s.nom_societe, a.nom_complet", (payeur,)).fetchall()]
    if payeur and not any(a['id_associe'] == payeur for a in associes):
        associes.append({'id_associe': payeur, 'nom_complet': 'Associé', 'id_societe': enregistree.get('id_societe'),
                         'nom_societe': enregistree.get('id_societe'), 'depart': 'supprimé de la société'})
    societe = (d.get('id_societe') or contexte.get('pre_societe') or '')
    if societe:
        associes = [a for a in associes if a['id_societe'] == societe]
    choix = d.get('paye_par_choix')
    if choix is None and not enregistree and contexte.get('pre_paye_par'):
        choix = contexte['pre_paye_par']
    if choix is None:
        choix = ('associe:' + str(d.get('id_associe_payeur') or '')) if d.get('paye_par') == 'associe' else (d.get('paye_par') or '')
    tva = d.get('montant_tva_deductible')
    if isinstance(tva, int):
        tva = '%d,%02d' % (tva // 100, tva % 100)
    return {'associes_choix': associes, 'pre_societe_connue': bool(societe), 'paye_par_choix_courant': choix,
            'tva_deductible_saisie': tva or '',
            'rattachement_ouvert': any(d.get(nom) for nom in NOMS_COLONNES) or bool(choix) or assujettie}

def _etat_depense_pour_garde(dep, f=None, montant=None, saisie=None, id_depense=None):
    """Documentation retirée de la version publique."""
    if f is None:
        return dict(dep)
    etat = {'id_depense': id_depense or (dep or {}).get('id_depense'),
            'id_societe': f.get('id_societe', ''), 'id_bien': f.get('id_bien', ''), 'categorie': f.get('categorie', ''),
            'date_depense': f.get('date_depense', ''), 'montant': montant, 'archive': safe_int(f.get('archive'), 0),
            'recuperable': safe_int(f.get('recuperable'), 0)}
    etat.update(saisie or {})
    return etat

def _refus_frais(dep, debut):
    """Documentation retirée de la version publique."""
    from markupsafe import Markup
    return Markup('{debut} : cette dépense est demandée à un locataire. <a href="{url}" class="alert-link">Ouvrez la demande</a> '
                  "et annulez-la d'abord. Rien n'a été modifié.").format(
        debut=debut, url=url_for('frais_avances.frais_depense', id_depense=dep['id_depense']))

def _refuser_de_modifier_un_frais(dep):
    """Documentation retirée de la version publique."""
    phrase = _refus_frais(dep, 'Modification refusée')
    if not est_navigation_unifiee():
        flash(phrase, 'warning')
        return None
    bloc = render_template('_navigation_refus_lien.html', action=request.path, libelle='Ouvrir la demande',
                           url=url_for('frais_avances.frais_depense', id_depense=dep['id_depense']),
                           nav_formulaire=request.form.get('nav_formulaire') or request.headers.get('X-Nav-Formulaire', ''))
    return reponse_navigation('refus', messages=[phrase.striptags()], formulaire_html=bloc)

def _garde_depense(conn, avant, apres, form):
    """Documentation retirée de la version publique."""
    from db import garde_exercice_clos as garde
    from db import journal_clotures as jc
    from db.fiscal._commun import faits_de_depense
    from db.garde_gestes import cle_selon_societes, decision_avec_reponses, verifier_cles_uniques
    faits_avant = faits_de_depense(conn, avant) if avant else []
    faits_apres = faits_de_depense(conn, apres) if apres else []
    aujourdhui = jc.aujourdhui_defaut()
    cle = cle_selon_societes(garde.declarations_touchees(conn, faits_avant, faits_apres, aujourdhui))
    decision = decision_avec_reponses(conn, faits_avant, faits_apres, form, aujourdhui, cle=cle)
    verifier_cles_uniques(decision['touchees'], cle)
    decision['cle'] = cle
    return decision

def _journaliser_garde(conn, decision):
    """Documentation retirée de la version publique."""
    from db.depenses_rattachement import regime_de_la_societe, texte_suite_charge
    from db.garde_gestes import journaliser_decision
    return journaliser_decision(
        conn, decision, lambda t, rep: texte_suite_charge(t, rep, regime_de_la_societe(conn, t['id_societe'])),
        cle=decision['cle'])

def _textes_exercice_verrouille(conn, id_societe, faits):
    """Documentation retirée de la version publique."""
    from db import journal_clotures as jc
    textes = []
    for jour in sorted({f['date'] for f in faits}):
        for ex in conn.execute("SELECT id_exercice FROM exercices_comptables WHERE id_societe = ? AND date_debut <= ? "
                               "AND date_fin >= ? AND COALESCE(archive, 0) = 0", (id_societe, jour, jour)).fetchall():
            etat = jc.etat_exercice(conn, ex[0])['etat']
            if etat in ('verrouille', 'arrete'):
                texte = jc.message_si_verrouille(conn, ex[0], restauration=False)
            elif etat == 'herite':
                texte = jc.message_exercice_verrouille(conn, ex[0], restauration=False)
            else:
                texte = None
            if texte and texte not in textes:
                textes.append(texte)
    return textes

def _refus_plancher_depense(date_dep):
    """Documentation retirée de la version publique."""
    if date_dep and date_dep < date_plancher():
        return f"La base démarre au {libelle_plancher()}. Les dépenses antérieures ne sont pas acceptées."
    return ''

def _page_question_depense(conn, decision, avant, apres, titre_geste, url_annuler=None):
    """Documentation retirée de la version publique."""
    from db.depenses_rattachement import phrase_geste_charge, question_charge
    from db.fiscal._commun import faits_de_depense
    from services.question_exercice_declare import (_noms_si_plusieurs_societes, champs_postes, construire_questions,
                                                    nav_formulaire_pose, reponse_a_la_question)
    faits = (faits_de_depense(conn, avant) if avant else []) + (faits_de_depense(conn, apres) if apres else [])
    id_societe = (apres or avant or {}).get('id_societe', '')

    questions = construire_questions(decision, question_charge, phrase_geste_charge, decision['cle'],
                                     noms_societes=_noms_si_plusieurs_societes(conn, decision))
    page = render_operations('depense_exercice_declare.html', questions=questions, champs=champs_postes(),
                             textes_cpt4b=_textes_exercice_verrouille(conn, id_societe, faits),
                             action_url=request.full_path.rstrip('?'), titre_geste=titre_geste,
                             url_annuler=url_annuler or url_for('depenses.depenses_liste'),
                             nav_formulaire=nav_formulaire_pose())
    return reponse_a_la_question(page)

@bp.route('/depenses/ajouter', methods=['GET', 'POST'])
def depense_ajouter():
    import uuid
    from services.retour_carte import preparer_retour_carte, url_retour_carte, bien_depense_carte, preparer_creation_depense_carte
    carte = preparer_retour_carte('societe', 'id_societe')
    id_creation_carte = preparer_creation_depense_carte()
    societes = get_societes()
    biens    = get_biens()

    pre_montant   = request.args.get('montant', '')
    pre_libelle   = request.args.get('libelle', '')
    pre_date      = request.args.get('date', '')
    pre_societe   = carte['parent'] if carte else request.args.get('id_societe', '')
    pre_bien = (request.args.get('id_bien') or '').strip()
    if pre_bien and (not pre_societe or not _bien_appartient_societe(pre_bien, pre_societe)):
        if pre_societe:
            flash("Le bien n'est pas disponible dans la société choisie. Sélectionnez un rattachement valide.", 'warning')
        pre_bien = ''
    pre_id_ligne  = request.args.get('id_ligne', '')

    pre_piece, pre_reference, docrec_messages, docrec_depense = '', '', [], None
    id_depuis_document = (request.args.get('depuis_document') or '').strip()
    if request.method == 'GET' and id_depuis_document:
        from services.depense_document import preremplissage_depuis_document
        prop = preremplissage_depuis_document(id_depuis_document)
        docrec_messages, docrec_depense = prop['messages'], prop['depense_existante']

        pre_montant = pre_libelle = pre_date = pre_bien = ''
        pre_societe = carte['parent'] if carte else ''
        if not docrec_depense and prop['champs']:
            c = prop['champs']
            pre_montant, pre_libelle = c.get('montant', ''), c.get('libelle', '')
            pre_bien, pre_piece = c.get('id_bien', ''), c.get('id_document_principal', '')
            pre_reference = c.get('reference', '')
            pre_societe = c.get('id_societe', '') or pre_societe

    if request.method == 'POST':
        f = request.form

        def _reafficher_formulaire(etat='refus', **plus):
            """Documentation retirée de la version publique."""
            dep_form = dict(f)
            try:
                dep_form['recuperable'] = int(dep_form.get('recuperable', 0) or 0)
            except (TypeError, ValueError):
                dep_form['recuperable'] = 0
            return render_operations('depense_form.html', carte_etat_saisie=etat,
                                   carte_verification_url=(url_for('depenses.depense_modifier', id_depense=id_dep) if etat == 'a_verifier' else None),
                                   societes=societes, biens=biens,
                                   categories=CATEGORIES_DEPENSES,
                                   action='ajouter', depense=dep_form,
                                   pre_montant=f.get('montant', ''),
                                   pre_libelle=f.get('libelle', ''),
                                   pre_date=f.get('date_depense', ''),
                                   pre_societe=f.get('id_societe', ''),
                                   pre_id_ligne=f.get('id_ligne_bancaire', ''), **plus)

        if carte and (not carte['valide'] or not bien_depense_carte(f.get('id_bien', ''), f.get('id_societe', ''))):
            return _reafficher_formulaire()
        id_dep = id_creation_carte or f"DEP-{uuid.uuid4().hex[:10].upper()}"
        montant, refus_montant = _montant_saisi_en_centimes(f.get('montant'))
        if refus_montant:
            flash(refus_montant, "danger")
            return _reafficher_formulaire()
        if montant < 0:
            flash("Le montant d'une dépense ne peut pas être négatif.", "danger")
            return _reafficher_formulaire()
        if montant == 0:
            flash(MESSAGE_MONTANT_REQUIS, "warning")
            return _reafficher_formulaire()

        date_dep = f.get('date_depense', '')
        if not _date_lisible(date_dep):
            flash("La date de paiement est requise : saisissez la date à laquelle la dépense a été payée (elle fixe "
                  "l'année de déduction). La dépense n'a pas été enregistrée.", "warning")
            return _reafficher_formulaire()
        refus_plancher = _refus_plancher_depense(date_dep)
        if refus_plancher:
            flash(refus_plancher, "danger")
            return _reafficher_formulaire()
        if not _bien_appartient_societe(f.get('id_bien', ''), f.get('id_societe', '')):
            flash("Le bien sélectionné n'appartient pas à la société — à vérifier.", "warning")
            return _reafficher_formulaire()

        if (f.get('categorie') or '').strip() and f.get('categorie', '') not in CATEGORIES_DEPENSES:
            flash("Catégorie inconnue : choisissez une catégorie de la liste. La dépense n'a pas été enregistrée.", "danger")
            return _reafficher_formulaire()

        refus_recup = refus_recuperable(f.get('categorie', ''), f.get('recuperable', 0))
        if refus_recup:
            flash(refus_recup, "warning")
            return _reafficher_formulaire()
        try:
            nature = lire_nature_du_formulaire(f, '')
        except NatureInvalide as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _reafficher_formulaire()
        try:
            recuperable = int(f.get('recuperable', 0))

            part_teom = lire_part_teom_du_formulaire(f, montant)
            id_ligne_bk = f.get('id_ligne_bancaire', '').strip()
            piece = (f.get('id_document_principal') or '').strip() or None

            with get_db_context() as conn_lecture:
                saisie_r = lire_saisie_rattachement(f, montant, conn_lecture, f.get('id_societe', ''),
                                                    f.get('categorie', ''), id_ligne_bk)
            photos_ecart = _photos_ecart_depense([(f.get('id_societe', ''), f.get('date_depense', ''))])
            textes_garde = []
            with get_db_context(commit=True) as conn:
                conn.execute('BEGIN IMMEDIATE')

                controle = _controle_doublons(conn, f, montant, exempter_numero=bool(id_ligne_bk))
                if controle['bloque']:
                    return _reafficher_formulaire(controle_doublons=_refus_doublons(controle, f))

                lien = _lien_demande(f)
                id_bien_ecrit = f.get('id_bien', '')
                if lien and lien[0]:
                    refus_lien, bien_du_travail = _refus_lien_travail(conn, {
                        'id_societe': f.get('id_societe', ''), 'id_bien': id_bien_ecrit,
                        'categorie': f.get('categorie', ''), 'recuperable': recuperable,
                        'date_depense': f.get('date_depense', ''), 'archive': 0}, lien[0])
                    if refus_lien:
                        flash(refus_lien, "warning")
                        return _reafficher_formulaire()
                    if not (id_bien_ecrit or '').strip():
                        id_bien_ecrit = bien_du_travail
                valider_piece(conn, piece, f.get('id_societe', ''), id_bien_ecrit)

                def _garde_creation():
                    """Documentation retirée de la version publique."""
                    apres = _etat_depense_pour_garde(None, f, montant, saisie_r, id_dep)
                    decision = _garde_depense(conn, None, apres, f)
                    if decision['manque']:
                        conn.rollback()
                        return _page_question_depense(conn, decision, None, apres, "enregistrer cette dépense")
                    textes_garde.extend(_journaliser_garde(conn, decision))
                    return None
                if id_ligne_bk:

                    ligne = conn.execute(
                        "SELECT id_societe, statut, id_transaction, id_transaction_matched FROM releve_bancaire WHERE id_ligne=?",
                        (id_ligne_bk,),
                    ).fetchone()
                    if (not ligne or ligne['id_societe'] != f.get('id_societe', '')
                            or (ligne['statut'] or '').startswith('Rapproché')
                            or ligne['id_transaction'] or ligne['id_transaction_matched']):
                        flash("Ligne bancaire indisponible, déjà rapprochée ou d'une autre société. Aucune dépense créée.", 'warning')
                        return _reafficher_formulaire()
                    page_question = _garde_creation()
                    if page_question is not None:
                        return page_question
                    conn.execute("""
                        INSERT INTO depenses
                        (id_depense, date_depense, categorie, sous_categorie, libelle,
                         montant, id_societe, id_bien, fournisseur, reference, notes,
                         rapproche, id_ligne_bancaire, recuperable, id_document_principal, part_teom,
                         date_service, fin_service, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom,
                         montant_tva_deductible, nature_travaux)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        id_dep,
                        f.get('date_depense', ''),
                        f.get('categorie', ''),
                        f.get('sous_categorie', ''),
                        f.get('libelle', ''),
                        montant,
                        f.get('id_societe', ''),
                        f.get('id_bien', ''),
                        f.get('fournisseur', ''),
                        f.get('reference', ''),
                        f.get('notes', ''),
                        0,
                        f.get('id_ligne_bancaire', ''),
                        recuperable,
                        piece,
                        part_teom,
                        *valeurs_a_ecrire(saisie_r),
                        nature,
                    ))
                    conn.execute("""UPDATE releve_bancaire
                                   SET statut='Rapproché', id_transaction=?, id_transaction_matched=?, score_confiance=NULL
                                   WHERE id_ligne=?""", (id_dep, id_dep, id_ligne_bk))
                    conn.execute("UPDATE depenses SET rapproche=1 WHERE id_depense=?", (id_dep,))
                else:
                    page_question = _garde_creation()
                    if page_question is not None:
                        return page_question
                    conn.execute("""
                        INSERT INTO depenses
                        (id_depense, date_depense, categorie, sous_categorie, libelle,
                         montant, id_societe, id_bien, fournisseur, reference, notes,
                         rapproche, id_ligne_bancaire, recuperable, id_document_principal, part_teom,
                         date_service, fin_service, paye_par, id_associe_payeur, payeur_libelle, facture_au_nom,
                         montant_tva_deductible, nature_travaux)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (
                        id_dep,
                        f.get('date_depense', ''),
                        f.get('categorie', ''),
                        f.get('sous_categorie', ''),
                        f.get('libelle', ''),
                        montant,
                        f.get('id_societe', ''),
                        f.get('id_bien', ''),
                        f.get('fournisseur', ''),
                        f.get('reference', ''),
                        f.get('notes', ''),
                        0,
                        f.get('id_ligne_bancaire', ''),
                        recuperable,
                        piece,
                        part_teom,
                        *valeurs_a_ecrire(saisie_r),
                        nature,
                    ))
                if lien and (lien[0] or lien[1]):
                    conn.execute("UPDATE depenses SET id_travaux = ?, sans_travail = ?, id_bien = ? "
                                 "WHERE id_depense = ?", (lien[0], lien[1], id_bien_ecrit, id_dep))
            if lien and lien[0]:
                enregistrer_action('LIER_TRAVAIL', 'depense', id_dep,
                                   f"Travail payé : {lien[0]} (bien {id_bien_ecrit or '—'})",
                                   ip_source=request.remote_addr)
            if nature:
                enregistrer_action('creation', 'depense', id_dep, f"Nature des travaux : {libelle_nature(nature)}",
                                   detail_apres=nature, ip_source=request.remote_addr)
            for texte_garde in textes_garde:
                flash(texte_garde, 'warning')
            _flasher_ecarts(photos_ecart)
            if id_ligne_bk:
                flash('Dépense créée et ligne bancaire rapprochée.', 'success')
                return _retour_navigation(url_for('rapprochement.rapprochement', id_societe=f.get('id_societe', '')))
            flash('Dépense enregistrée.', 'success')
            return _retour_navigation(url_retour_carte() or url_for('depenses.depenses_liste'))
        except ValueError as e:
            flash(message_pour_utilisateur(e), 'warning')
            return _reafficher_formulaire()
        except Exception as e:
            logging.error("Erreur enregistrement dépense : %s", e, exc_info=True)
            flash_resultat_a_verifier()
            return _reafficher_formulaire('a_verifier')

    return render_operations('depense_form.html',
                           societes=societes, biens=biens,
                           categories=CATEGORIES_DEPENSES,
                           action='ajouter', depense=None,
                           pre_bien=pre_bien,
                           pre_montant=pre_montant, pre_libelle=pre_libelle,
                           pre_date=pre_date, pre_societe=pre_societe,
                           pre_id_ligne=pre_id_ligne, pre_piece=pre_piece, pre_reference=pre_reference,
                           pre_paye_par='tiers' if request.args.get('paye_par') == 'tiers' else '',
                           pre_payeur=_nom_du_payeur(request.args.get('id_locataire')),
                           docrec_messages=docrec_messages, docrec_depense=docrec_depense)

@bp.route('/depenses/<id_depense>/modifier', methods=['GET', 'POST'])
def depense_modifier(id_depense):
    from services.retour_carte import preparer_retour_carte, url_retour_carte
    carte = preparer_retour_carte()
    dep      = get_depense(id_depense)
    societes = get_societes()
    biens    = get_biens()
    if not dep:
        abort(404)

    ancienne = (dep.get('categorie') or '').strip()
    categories_choix = CATEGORIES_DEPENSES + ([dep['categorie']] if ancienne and dep['categorie'] not in CATEGORIES_DEPENSES else [])
    def _refus_carte(etat='refus', **plus):
        saisie = {**dep, **request.form.to_dict(flat=True), 'id_depense': id_depense}
        saisie['recuperable'] = safe_int(saisie.get('recuperable'), 0)
        return render_operations('depense_form.html', carte_etat_saisie=etat,
                                   carte_verification_url=(url_for('depenses.depense_modifier', id_depense=id_depense) if etat == 'a_verifier' else None), societes=societes, biens=biens,
                               categories=categories_choix, action='modifier', depense=saisie,
                               pre_montant=request.form.get('montant', ''),
                               pre_libelle=request.form.get('libelle', ''),
                               pre_date=request.form.get('date_depense', ''),
                               pre_societe=request.form.get('id_societe', ''), pre_id_ligne='', **plus)
    if request.method == 'POST':

        refus_part = refus_geste_part(dep, request.form)
        if refus_part:
            flash(refus_part, "warning")
            return _refus_carte()
        if refus_geste_frais(dep, request.form):
            return _refuser_de_modifier_un_frais(dep) or _refus_carte()
        f = {**dep, **request.form.to_dict(flat=True)}
        if 'montant' in request.form:
            montant, refus_montant = _montant_saisi_en_centimes(request.form['montant'])
            if refus_montant:
                flash(refus_montant, "danger")
                return _refus_carte()
            if montant == 0:

                flash(MESSAGE_MONTANT_REQUIS, "warning")
                return _refus_carte()
        else:
            montant = dep['montant']
        if montant < 0:
            flash("Le montant d'une dépense ne peut pas être négatif.", "danger")
            return _refus_carte()

        date_dep_m = f.get('date_depense', '')
        if 'date_depense' in request.form and date_dep_m and date_dep_m < date_plancher():
            flash(f"La base démarre au {libelle_plancher()}. Les dépenses antérieures ne sont pas acceptées.", "danger")
            return _refus_carte()
        if not _bien_appartient_societe(f.get('id_bien', ''), f.get('id_societe', ''), dep):
            flash("Le bien sélectionné n'appartient pas à la société — à vérifier.", "warning")
            return _refus_carte()
        if ((f.get('categorie') or '').strip() and f.get('categorie') not in categories_choix
                and f.get('categorie') != dep.get('categorie')):
            flash("Catégorie inconnue : choisissez une catégorie de la liste. La dépense n'a pas été modifiée.", "danger")
            return _refus_carte()
        refus_recup = refus_recuperable(f.get('categorie', ''), f.get('recuperable', 0))
        if refus_recup:
            flash(refus_recup, "warning")
            return _refus_carte()
        try:
            nature_m = lire_nature_du_formulaire(request.form, dep.get('nature_travaux') or '')
        except NatureInvalide as exc:
            flash(message_pour_utilisateur(exc), "danger")
            return _refus_carte()

        id_travaux_avant = (dep.get('id_travaux') or '').strip()
        lien = _lien_demande(request.form)
        if lien is None:
            lien = (id_travaux_avant or None, safe_int(dep.get('sans_travail'), 0))
        if id_travaux_avant and lien[0]:

            if ((f.get('id_societe') or '').strip() != (dep.get('id_societe') or '').strip()
                    or (f.get('id_bien') or '').strip() != (dep.get('id_bien') or '').strip()
                    or (f.get('categorie') != dep.get('categorie') and not _est_categorie_travaux(f.get('categorie') or ''))
                    or safe_int(f.get('recuperable'), 0) == 1
                    or not _date_lisible(f.get('date_depense'))):
                flash(MSG_RETIRER_LIEN, "warning")
                return _refus_carte()
        lie_sans_bien = bool(lien[0] and lien[0] != id_travaux_avant and not (f.get('id_bien') or '').strip())
        if lie_sans_bien and not current_app.config.get('TESTING'):
            try:
                backup_db()
            except Exception as exc:
                logging.error("Sauvegarde avant lien travail impossible: %s", exc)
                flash("Sauvegarde impossible : lien non appliqué.", "danger")
                return _refus_carte()
        try:
            recuperable_m = int(f.get('recuperable', 0))

            saisie_teom = {'categorie': f.get('categorie', '')}
            if 'part_teom' in request.form:
                saisie_teom['part_teom'] = request.form['part_teom']
            part_teom_m = lire_part_teom_du_formulaire(saisie_teom, montant, conservee=dep.get('part_teom'))
            if dep.get('part_teom') is not None and part_teom_m is None and 'part_teom' not in request.form \
                    and est_rangee_en_227(f.get('categorie', '')):
                flash("La part TEOM enregistrée dépassait le nouveau montant : elle est effacée. "
                      "Ressaisissez « Dont TEOM » (0,00 € s'il n'y en a pas).", 'warning')

            with get_db_context() as conn_lecture:
                saisie_m = lire_saisie_rattachement(request.form, montant, conn_lecture, f.get('id_societe', ''),
                                                    f.get('categorie', ''), dep.get('id_ligne_bancaire'), dep_existante=dep)
            photos_ecart = _photos_ecart_depense([(dep.get('id_societe'), dep.get('date_depense')),
                                                  (f.get('id_societe', ''), f.get('date_depense', ''))])
            textes_garde = []
            with get_db_context(commit=True) as conn:
                conn.execute('BEGIN IMMEDIATE')
                actuel = conn.execute('SELECT * FROM depenses WHERE id_depense=?', (id_depense,)).fetchone()
                if dict(actuel) != dep:
                    raise RefusMetier('La dépense a changé depuis son ouverture. Rechargez-la avant de réessayer.')

                controle = _controle_doublons(
                    conn, f, montant, avant=dep, exclure_ids=(id_depense,),
                    exclure_factures=((dep.get('id_facture_repartie'),) if dep.get('id_facture_repartie') else ()))
                if controle['bloque']:
                    return _refus_carte(controle_doublons=_refus_doublons(controle, f))
                piece = (f.get('id_document_principal') or '').strip() or None
                id_bien_ecrit = f.get('id_bien', '')
                if lien[0] and lien[0] != id_travaux_avant:

                    refus_lien, bien_du_travail = _refus_lien_travail(conn, {
                        'id_societe': f.get('id_societe', ''), 'id_bien': id_bien_ecrit,
                        'categorie': f.get('categorie', ''), 'recuperable': recuperable_m,
                        'date_depense': f.get('date_depense', ''), 'archive': dep.get('archive')}, lien[0])
                    if refus_lien:
                        raise RefusMetier(refus_lien)
                    if not (id_bien_ecrit or '').strip():
                        id_bien_ecrit = bien_du_travail
                valider_piece(conn, piece, f.get('id_societe', ''), id_bien_ecrit,
                              ancien=dep.get('id_document_principal'))

                apres = _etat_depense_pour_garde(dep, f, montant, saisie_m, id_depense)
                apres['recuperable'] = recuperable_m
                apres['archive'] = safe_int(dep.get('archive'), 0)
                decision = _garde_depense(conn, dep, apres, request.form)
                if decision['manque']:
                    conn.rollback()
                    return _page_question_depense(conn, decision, dep, apres, 'modifier cette dépense')
                textes_garde.extend(_journaliser_garde(conn, decision))
                conn.execute("""
                    UPDATE depenses SET
                        date_depense=?, categorie=?, sous_categorie=?, libelle=?,
                        montant=?, id_societe=?, id_bien=?, fournisseur=?,
                        reference=?, notes=?, recuperable=?, id_document_principal=?, part_teom=?,
                        id_travaux=?, sans_travail=?,
                        date_service=?, fin_service=?, paye_par=?, id_associe_payeur=?, payeur_libelle=?,
                        facture_au_nom=?, montant_tva_deductible=?, nature_travaux=?
                    WHERE id_depense=?
                """, (
                    f.get('date_depense', ''),
                    f.get('categorie', ''),
                    f.get('sous_categorie', ''),
                    f.get('libelle', ''),
                    montant,
                    f.get('id_societe', ''),
                    id_bien_ecrit,
                    f.get('fournisseur', ''),
                    f.get('reference', ''),
                    f.get('notes', ''),
                    recuperable_m,
                    piece,
                    part_teom_m,
                    lien[0], lien[1],
                    *valeurs_a_ecrire(saisie_m),
                    nature_m,
                    id_depense,
                ))
            if (lien[0] or '') != id_travaux_avant or (not lien[0] and lien[1] != safe_int(dep.get('sans_travail'), 0)):
                enregistrer_action('LIER_TRAVAIL', 'depense', id_depense,
                                   f"Travail payé : {id_travaux_avant or ('aucun' if safe_int(dep.get('sans_travail'), 0) else 'à préciser')}"
                                   f" -> {lien[0] or ('aucun' if lien[1] else 'à préciser')} (bien {id_bien_ecrit or '—'})",
                                   ip_source=request.remote_addr)
            if nature_m != (dep.get('nature_travaux') or ''):
                enregistrer_action('modification', 'depense', id_depense,
                                   f"Nature des travaux : {libelle_nature(dep.get('nature_travaux'))} -> {libelle_nature(nature_m)}",
                                   detail_avant=dep.get('nature_travaux') or '', detail_apres=nature_m,
                                   ip_source=request.remote_addr)
            for texte_garde in textes_garde:
                flash(texte_garde, 'warning')
            _flasher_ecarts(photos_ecart)
            flash('Dépense modifiée.', 'success')
            return _retour_navigation(url_retour_carte() or url_for('depenses.depenses_liste'))
        except ValueError as e:
            flash(message_pour_utilisateur(e), 'warning')
            return _refus_carte()
        except Exception as e:
            logging.error("Erreur enregistrement dépense : %s", e, exc_info=True)
            flash_resultat_a_verifier()
            return _refus_carte('a_verifier')

    return render_operations('depense_form.html',
                           societes=societes, biens=biens,
                           categories=categories_choix,
                           action='modifier', depense=dep,
                           pre_montant='', pre_libelle='',
                           pre_date='', pre_societe='', pre_id_ligne='')

@bp.route('/depenses/<id_depense>/rattacher-bien', methods=['POST'])
def depense_rattacher_bien(id_depense):
    """Documentation retirée de la version publique."""
    id_bien = (request.form.get('id_bien') or '').strip()
    validation = request.form.get('validation_humaine') == '1'

    redirect_args = {
        'sans_bien': '1',
        'id_societe': request.form.get('retour_id_societe', ''),
        'categorie': request.form.get('retour_categorie', ''),
        'annee': request.form.get('retour_annee', ''),
        'q': request.form.get('retour_q', ''),
    }
    redirect_args = {k: v for k, v in redirect_args.items() if v}

    def _retour():
        return redirect(destination_navigation(url_for('depenses.depenses_liste', **redirect_args)))

    if not validation:
        flash("Validation humaine explicite requise pour rattacher un bien.", "warning")
        return _retour()
    if not id_bien:
        flash("Sélectionnez un bien avant de continuer.", "warning")
        return _retour()

    dep = get_depense(id_depense)
    if not dep:
        abort(404)
    refus_part = refus_geste_part(dep, geste='rattacher')
    if refus_part:
        flash(refus_part, "warning")
        return _retour()
    if (dep.get('id_bien') or '').strip():
        flash("Cette depense est deja rattachee a un bien.", "warning")
        return _retour()

    id_societe = (dep.get('id_societe') or '').strip()
    if not id_societe:
        flash("Dépense sans société résolue — à vérifier.", "warning")
        return _retour()
    if not _bien_appartient_societe(id_bien, id_societe):
        flash("Le bien sélectionné n'appartient pas à la société de la dépense — à décider.", "warning")
        return _retour()

    proposition = proposer_rattachement_bien_depense(dep)
    candidat = proposition.get('candidat') or {}
    if proposition.get('statut') != 'pret' or candidat.get('id_bien') != id_bien:
        flash("Le candidat n'est pas une proposition univoque de la file assistée — à vérifier.", "warning")
        return _retour()

    montant_avant = int(dep.get('montant') or 0)
    if not current_app.config.get('TESTING'):
        try:
            backup_db()
        except Exception as exc:
            logging.error("Sauvegarde avant rattachement bien impossible: %s", exc)
            flash("Sauvegarde impossible: rattachement non applique.", "danger")
            return _retour()

    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            actuel = conn.execute('SELECT * FROM depenses WHERE id_depense=?', (id_depense,)).fetchone()
            valider_piece(conn, actuel['id_document_principal'], id_societe, id_bien,
                          ancien=actuel['id_document_principal'])
            conn.execute(
                """
                UPDATE depenses
                SET id_bien = ?
                WHERE id_depense = ?
                  AND id_societe = ?
                  AND COALESCE(id_bien, '') = ''
                  AND montant = ?
                """,
                (id_bien, id_depense, id_societe, montant_avant),
            )
        dep_apres = get_depense(id_depense)
        if not dep_apres or (dep_apres.get('id_bien') or '') != id_bien:
            flash("Rattachement non appliqué, dépense modifiée entre-temps — à vérifier.", "warning")
            return _retour()
        if int(dep_apres.get('montant') or 0) != montant_avant:
            logging.critical("SP-08 montant modifie pendant rattachement %s", id_depense)
            flash("Alerte integrite: montant modifie pendant le rattachement.", "danger")
            return _retour()
        enregistrer_action(
            'RATTACHER_BIEN',
            'depense',
            id_depense,
            f"Rattachement bien valide humainement: {id_bien}; {proposition.get('raison') or ''}",
            ip_source=request.remote_addr,
        )
        flash("Bien rattache a la depense apres validation humaine.", "success")
    except ValueError as e:
        flash(message_pour_utilisateur(e), 'warning')
    except sqlite3.OperationalError as e:
        logging.error("Erreur rattachement bien depense %s: %s", id_depense, e)
        flash("Erreur technique. Veuillez reessayer.", "danger")
    except Exception as e:
        logging.critical("Erreur inattendue rattachement bien depense %s: %s", id_depense, e, exc_info=True)
        flash("Operation impossible. Veuillez reessayer.", "danger")
    return _retour()

@bp.route('/depenses/<id_depense>/travail-paye', methods=['POST'])
def depense_travail_paye(id_depense):
    """Documentation retirée de la version publique."""
    retour_args = {
        'id_societe': request.form.get('retour_id_societe', ''),
        'annee': request.form.get('retour_annee', ''),
        'a_faire': 'lien_travaux',
    }
    retour_args = {k: v for k, v in retour_args.items() if v}

    def _retour():
        return redirect(destination_navigation(url_for('depenses.depenses_liste', **retour_args)))

    dep = get_depense(id_depense)
    if not dep:
        abort(404)
    lien = _lien_demande(request.form)
    if lien is None:
        flash("Choisissez un travail ou « Aucun travail » avant d'enregistrer.", "warning")
        return _retour()
    ancien = (dep.get('id_travaux') or '').strip()
    if not lien[0] and not lien[1] and not ancien and not safe_int(dep.get('sans_travail'), 0):
        flash("Choisissez un travail ou « Aucun travail » avant d'enregistrer.", "warning")
        return _retour()
    montant_avant = int(dep.get('montant') or 0)
    sans_bien = not (dep.get('id_bien') or '').strip()
    if lien[0] and sans_bien and not current_app.config.get('TESTING'):
        try:
            backup_db()
        except Exception as exc:
            logging.error("Sauvegarde avant lien travail impossible: %s", exc)
            flash("Sauvegarde impossible : lien non appliqué.", "danger")
            return _retour()
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            actuel = conn.execute('SELECT * FROM depenses WHERE id_depense=?', (id_depense,)).fetchone()
            if not actuel or dict(actuel) != dep:
                raise RefusMetier("La dépense a changé depuis l'ouverture de la liste. Rechargez-la avant de réessayer.")
            if int(actuel['archive'] or 0):
                raise RefusMetier("Cette dépense est archivée : elle ne peut pas payer un travail.")
            id_bien = actuel['id_bien'] or ''
            if lien[0]:
                refus, bien_du_travail = _refus_lien_travail(conn, dict(actuel), lien[0])
                if refus:
                    raise RefusMetier(refus)
                if not id_bien.strip():
                    id_bien = bien_du_travail
                    valider_piece(conn, actuel['id_document_principal'], actuel['id_societe'], id_bien,
                                  ancien=actuel['id_document_principal'])

            conn.execute(
                """UPDATE depenses
                   SET id_travaux = ?, sans_travail = ?,
                       id_bien = CASE WHEN COALESCE(TRIM(id_bien), '') = '' THEN ? ELSE id_bien END
                   WHERE id_depense = ? AND id_societe = ? AND montant = ?""",
                (lien[0], lien[1], id_bien, id_depense, actuel['id_societe'], montant_avant))
        apres = get_depense(id_depense)
        if (not apres or (apres.get('id_travaux') or '') != (lien[0] or '')
                or safe_int(apres.get('sans_travail'), 0) != lien[1]
                or (lien[0] and sans_bien and (apres.get('id_bien') or '') != id_bien)):
            flash("Lien non appliqué, dépense modifiée entre-temps — à vérifier.", "warning")
            return _retour()
        if int(apres.get('montant') or 0) != montant_avant:
            logging.critical("224-c montant modifie pendant le lien travail %s", id_depense)
            flash("Alerte integrite: montant modifie pendant l'enregistrement.", "danger")
            return _retour()
        enregistrer_action('LIER_TRAVAIL', 'depense', id_depense,
                           f"Travail payé : {ancien or '—'} -> {lien[0] or ('aucun' if lien[1] else 'à préciser')} "
                           f"(bien {id_bien or '—'})", ip_source=request.remote_addr)
        flash("Travail payé enregistré.", "success")
    except ValueError as e:
        flash(message_pour_utilisateur(e), 'warning')
    except sqlite3.OperationalError as e:
        logging.error("Erreur lien travail depense %s: %s", id_depense, e)
        flash("Erreur technique. Veuillez reessayer.", "danger")
    except Exception as e:
        logging.critical("Erreur inattendue lien travail depense %s: %s", id_depense, e, exc_info=True)
        flash("Operation impossible. Veuillez reessayer.", "danger")
    return _retour()

def _lien_banque_coherent(conn, dep, id_depense):
    """Documentation retirée de la version publique."""
    ligne_id = dep['id_ligne_bancaire'] or ''
    lignes = conn.execute("""SELECT * FROM releve_bancaire
        WHERE id_ligne=? OR id_transaction=? OR id_transaction_matched=?""",
        (ligne_id, id_depense, id_depense)).fetchall()
    coherent = not lignes and not ligne_id and not dep['rapproche']
    if ligne_id and len(lignes) == 1:
        ligne = lignes[0]
        liens = {v for v in (ligne['id_transaction'], ligne['id_transaction_matched']) if v}
        coherent = (ligne['id_ligne'] == ligne_id
                    and ligne['id_societe'] == dep['id_societe']
                    and liens == {id_depense} and bool(dep['rapproche'])
                    and (ligne['statut'] or '').startswith('Rapproché'))
        if conn.execute("""SELECT 1 FROM depenses WHERE id_ligne_bancaire=?
            AND id_depense<>? AND COALESCE(archive,0)=0 LIMIT 1""",
            (ligne_id, id_depense)).fetchone():
            coherent = False
    return ligne_id, coherent

def _refus_lien_incoherent(conn, dep, id_depense, debut):
    """Documentation retirée de la version publique."""
    from markupsafe import Markup
    ligne_id = (dep['id_ligne_bancaire'] or '').strip()
    existe = bool(ligne_id) and conn.execute("SELECT 1 FROM releve_bancaire WHERE id_ligne=?", (ligne_id,)).fetchone() is not None
    fiche = url_for('depenses.depense_modifier', id_depense=id_depense)
    if existe:
        banque = url_for('rapprochement.rapprochement', id_ligne=ligne_id)
        suite = Markup('Ouvrez <a href="{fiche}" class="alert-link">la fiche de cette dépense</a> et '
                       '<a href="{banque}" class="alert-link">la ligne du relevé bancaire</a> '
                       'pour voir laquelle des deux est à corriger.')
    else:
        banque = url_for('rapprochement.rapprochement', id_societe=dep['id_societe'])
        suite = Markup('Ouvrez <a href="{fiche}" class="alert-link">la fiche de cette dépense</a> et '
                       '<a href="{banque}" class="alert-link">le relevé bancaire de la société</a> '
                       'pour retrouver la ligne qui la désigne.')
    return Markup('{debut} : le lien entre cette dépense et la banque est incohérent. {suite} Rien n\'a été modifié.').format(
        debut=debut, suite=suite.format(fiche=fiche, banque=banque))

@bp.route('/depenses/<id_depense>/annuler-rapprochement', methods=['POST'])
def depense_annuler_rapprochement(id_depense):
    """Documentation retirée de la version publique."""
    retour = destination_navigation(url_for('depenses.depenses_liste'))
    dep = get_depense(id_depense)
    if not dep:
        abort(404)
    refus_part = refus_geste_part(dep, geste='supprimer')
    if refus_part:
        flash(refus_part + " Rien n'a été modifié.", 'warning')
        return redirect(retour)
    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            dep = conn.execute('SELECT * FROM depenses WHERE id_depense=?', (id_depense,)).fetchone()
            if not dep:
                abort(404)
            if dep['archive']:
                flash("Cette dépense est archivée : il n'y a plus de rapprochement à annuler. Rien n'a été modifié.", 'warning')
                return redirect(retour)
            ligne_id, coherent = _lien_banque_coherent(conn, dep, id_depense)
            if not coherent:
                flash(_refus_lien_incoherent(conn, dep, id_depense, 'Annulation refusée'), 'warning')
                return redirect(retour)
            if not ligne_id:
                flash("Cette dépense n'est pas rapprochée : il n'y a rien à annuler. Rien n'a été modifié.", 'warning')
                return redirect(retour)
            statut_avant = conn.execute("SELECT statut FROM releve_bancaire WHERE id_ligne=?", (ligne_id,)).fetchone()['statut']
            from db.rapprochement_loyers import SCORE_LIEN_ANNULE
            conn.execute("""UPDATE releve_bancaire SET statut='Non rapproché', id_transaction='',
                id_transaction_matched='', score_confiance=? WHERE id_ligne=?""", (SCORE_LIEN_ANNULE, ligne_id))
            conn.execute("UPDATE depenses SET rapproche=0, id_ligne_bancaire='' WHERE id_depense=?", (id_depense,))
            conn.execute("""INSERT INTO journal_audit
                (type_action, entite_type, entite_id, description, detail_avant,
                 detail_apres, ip_source, est_automatique, id_societe)
                VALUES ('ANNULER_RAPPROCHEMENT','depense',?,'Rapprochement bancaire annulé (dépense conservée)',?,?,?,0,?)""",
                (id_depense,
                 json.dumps({'rapproche': dep['rapproche'], 'id_ligne_bancaire': ligne_id, 'statut_ligne': statut_avant}),
                 json.dumps({'rapproche': 0, 'id_ligne_bancaire': '', 'statut_ligne': 'Non rapproché'}),
                 request.remote_addr, dep['id_societe']))
    except sqlite3.Error:
        logging.exception('Annulation du rapprochement d une dépense annulée : %s', id_depense)
        flash("L'annulation a échoué ; la dépense et la banque restent inchangées. Vous pouvez réessayer.", 'danger')
        return redirect(retour)
    flash("Rapprochement annulé. La ligne du relevé est de nouveau à traiter ; la dépense reste enregistrée, inchangée.",
          'success')
    return redirect(retour)

@bp.route('/depenses/<id_depense>/supprimer', methods=['POST'])
def depense_supprimer(id_depense):

    refus_part = refus_geste_part(get_depense(id_depense), geste='supprimer')
    if refus_part:
        flash(refus_part, 'warning')
        return redirect(destination_navigation(url_for('depenses.depenses_liste')))
    if refus_geste_frais(get_depense(id_depense), geste='supprimer'):
        flash(_refus_frais(get_depense(id_depense), 'Archivage refusé'), 'warning')
        return rediriger_localement(destination_navigation(url_for('depenses.depenses_liste')), url_for('depenses.depenses_liste'))

    try:
        with get_db_context(commit=True) as conn:
            conn.execute('BEGIN IMMEDIATE')
            dep = conn.execute('SELECT * FROM depenses WHERE id_depense=?',
                               (id_depense,)).fetchone()
            if not dep:
                abort(404)
            if dep['archive']:
                flash('Dépense déjà archivée.', 'info')
                return redirect(destination_navigation(url_for('depenses.depenses_liste')))
            ligne_id, coherent = _lien_banque_coherent(conn, dep, id_depense)
            if not coherent:
                flash(_refus_lien_incoherent(conn, dep, id_depense, 'Archivage refusé'), 'warning')
                return redirect(destination_navigation(url_for('depenses.depenses_liste')))

            decision = _garde_depense(conn, dict(dep), None, request.form)
            if decision['manque']:
                conn.rollback()
                return _page_question_depense(conn, decision, dict(dep), None, 'archiver cette dépense')
            textes_garde = _journaliser_garde(conn, decision)
            if ligne_id:
                conn.execute("""UPDATE releve_bancaire SET statut='Non rapproché',
                    id_transaction='', id_transaction_matched='' WHERE id_ligne=?""", (ligne_id,))

            colonnes = {r[1] for r in conn.execute('PRAGMA table_info(depenses)')}
            if 'date_archive' in colonnes:
                conn.execute("""UPDATE depenses SET archive=1, date_archive=?,
                    rapproche=0, id_ligne_bancaire='' WHERE id_depense=?""",
                    (datetime.now().isoformat(), id_depense))
            else:
                conn.execute("""UPDATE depenses SET archive=1, rapproche=0,
                    id_ligne_bancaire='' WHERE id_depense=?""", (id_depense,))
            conn.execute("""INSERT INTO journal_audit
                (type_action, entite_type, entite_id, description, detail_avant,
                 detail_apres, ip_source, est_automatique, id_societe)
                VALUES ('ARCHIVER','depense',?,'Dépense archivée',?,?,?,0,?)""",
                (id_depense,
                 json.dumps({'archive': 0, 'rapproche': dep['rapproche'], 'id_ligne_bancaire': ligne_id}),
                 json.dumps({'archive': 1, 'rapproche': 0, 'id_ligne_bancaire': ''}),
                 request.remote_addr, dep['id_societe']))
    except sqlite3.Error:
        logging.exception('Archivage dépense annulé : %s', id_depense)
        flash("L’archivage a échoué ; la dépense et la banque restent inchangées. Vous pouvez réessayer.", 'danger')
        return redirect(destination_navigation(url_for('depenses.depenses_liste')))
    for texte_garde in textes_garde:
        flash(texte_garde, 'warning')
    flash('Dépense archivée.', 'success')
    return redirect(destination_navigation(url_for('depenses.depenses_liste')))

@bp.route('/depenses/<id_depense>/piece')
def depense_piece(id_depense):
    """Documentation retirée de la version publique."""
    dep = get_depense(id_depense)
    if not dep or not dep.get('id_document_principal'):
        abort(404, description='Aucune pièce associée à cette dépense.')
    doc = fetchone('SELECT * FROM documents WHERE id_document=?', (dep['id_document_principal'],))
    chemin, alerte = etat_piece(doc)
    if not chemin:
        abort(404, description=alerte)
    from routes.documents import reponse_piece_jointe
    return reponse_piece_jointe(chemin, doc.get('nom_affiche') or doc.get('nom_fichier'), telechargement=True)

@bp.route('/pieces/<type_entite>/<id_entite>/deposer', methods=['POST'])
def piece_operation_deposer(type_entite, id_entite):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    defaut = request.form.get('retour') or url_for('depenses.depenses_liste')
    if type_entite not in po.TYPES_OPERATION:
        abort(404)
    try:
        po.deposer_piece(type_entite, id_entite, request.files.get('fichier'))
    except po.OperationIntrouvable:
        abort(404, description="Opération introuvable : aucune pièce enregistrée.")
    except po.DepotRefuse as exc:
        flash(f"Pièce non enregistrée : {message_pour_utilisateur(exc)}", 'warning')
        return rediriger_localement(destination_navigation(defaut), url_for('depenses.depenses_liste'))
    except Exception:
        logging.exception("Dépôt de pièce à vérifier (%s %s)", type_entite, id_entite)
        flash("Le dépôt de la pièce a échoué ; rien n'a été enregistré. Vous pouvez réessayer.", 'danger')
        return rediriger_localement(destination_navigation(defaut), url_for('depenses.depenses_liste'))
    flash('Pièce enregistrée.', 'success')
    return rediriger_localement(destination_navigation(defaut), url_for('depenses.depenses_liste'))

@bp.route('/pieces/<id_document>')
def piece_operation_lire(id_document):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    from helpers import reponse_piece_jointe
    try:
        chemin, nom = po.piece_lisible(id_document)
    except PermissionError:
        abort(403, description='Chemin de la pièce non autorisé.')
    except LookupError:
        abort(404, description='Pièce introuvable, archivée ou fichier absent.')
    return reponse_piece_jointe(chemin, nom)

@bp.route('/pieces/<id_document>/retirer', methods=['POST'])
def piece_operation_retirer(id_document):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    defaut = request.form.get('retour') or url_for('depenses.depenses_liste')
    if po.retirer_piece(id_document):
        flash('Pièce retirée de la liste (le fichier est conservé).', 'success')
    else:
        flash('Pièce introuvable ou déjà retirée.', 'warning')
    return rediriger_localement(destination_navigation(defaut), url_for('depenses.depenses_liste'))
