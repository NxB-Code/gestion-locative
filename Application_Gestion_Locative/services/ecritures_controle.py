# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
from __future__ import annotations

import os

from db.frais_avances import LIBELLE_PAYE, frais_payes_de_la_periode, libelle_du_frais_paye
from db.plancher import annee_plancher
from db.regularisation_paiements import libelle_du_paiement, paiements_de_la_periode
from db.ventilation_loyers import sql_tva_figee
from services import export_depenses_comptable as edc
from services.comptabilite_categorisation import CODE_AUTRE_NON_RECUP, deduire_categorie_depense
from services.comptabilite_controle import _safe_int, parts_encaissees_des_flux

NATURE_LOYER = 'Loyer encaissé'
NATURE_PROVISION = 'Provision sur charges'
NATURE_TVA = 'TVA sur loyers'
NATURE_TRAVAUX = 'Travaux (module Travaux)'
NATURE_HONORAIRES = 'Honoraires gestionnaire'
NATURE_REGULARISATION = 'Régularisation de charges payée'
SANS_BIEN = '(sans bien)'
SEPARATEUR = ' › '

_NATURE_PAR_TYPE_CSV = {
    'loyer_encaisse': NATURE_LOYER,
    'provision_charges_encaissee': NATURE_PROVISION,
    'tva_loyer_encaissee': NATURE_TVA,
    'honoraires_gestionnaire': NATURE_HONORAIRES,
    'honoraires_gestionnaire_deductibles': NATURE_HONORAIRES,
}

_EXT_IMAGES = ('.jpg', '.jpeg', '.png', '.gif', '.webp')

def analytique_texte(entite, bien, nature):
    """Documentation retirée de la version publique."""
    return SEPARATEUR.join((
        (entite or '').strip() or '(sans entité)',
        (bien or '').strip() or SANS_BIEN,
        (nature or '').strip() or '(sans nature)',
    ))

def nature_pour_csv(type_op, cat_lib):
    """Documentation retirée de la version publique."""
    return _NATURE_PAR_TYPE_CSV.get(type_op) or cat_lib

def _type_fichier(nom):
    ext = os.path.splitext((nom or '').lower())[1]
    if ext == '.pdf':
        return 'pdf'
    if ext in _EXT_IMAGES:
        return 'image'
    return 'autre'

def _piece_document(conn, id_document, origine='', famille_route=None):
    """Documentation retirée de la version publique."""
    from services.depense_document import etat_piece
    row = conn.execute("SELECT * FROM documents WHERE id_document = ?", (id_document,)).fetchone()
    if not row:
        return None
    doc = dict(row)
    if famille_route is None:
        depot = doc.get('type_entite') in ('depense', 'ligne_bancaire') and doc.get('type_document') == 'Pièce justificative'
        famille_route = 'piece' if depot else 'document'
    chemin, alerte = etat_piece(doc)
    nom = doc.get('nom_affiche') or doc.get('nom_fichier') or doc['id_document']

    return {'id_document': doc['id_document'], 'nom': nom, 'famille': famille_route, 'origine': origine,
            'accessible': bool(chemin), 'alerte': alerte, 'type_fichier': _type_fichier(chemin or nom)}

def _piece_flux(conn, id_document, nom, origine=''):
    """Documentation retirée de la version publique."""
    from helpers import chemin_document_confine
    from routes.flux import UPLOAD_DIR_FLUX
    row = conn.execute("SELECT chemin_fichier, nom_fichier FROM documents_flux WHERE id_document = ?",
                       (id_document,)).fetchone()
    nom = (row['nom_fichier'] if row else '') or nom or str(id_document)
    chemin = None
    alerte = 'Pièce introuvable'
    if row:
        try:
            chemin = chemin_document_confine(row['chemin_fichier'], racine=UPLOAD_DIR_FLUX, autoriser_absolu=True)
            alerte = '' if os.path.isfile(chemin) else 'Fichier absent ou inaccessible'
        except ValueError:
            alerte = 'Chemin du justificatif non autorisé'
    return {'id_document': id_document, 'nom': nom, 'famille': 'flux', 'origine': origine,
            'accessible': bool(chemin) and not alerte, 'alerte': alerte, 'type_fichier': _type_fichier(nom)}

def _qualifier(conn, brutes, origine_defaut=''):
    """Documentation retirée de la version publique."""
    vues, resultat = set(), []
    for p in brutes:
        origine = p.get('origine') or origine_defaut
        if p['famille'] == 'flux':
            piece = _piece_flux(conn, p['id_document'], p.get('nom'), origine)
        else:
            piece = _piece_document(conn, p['id_document'], origine)
        if piece and (piece['famille'], piece['id_document']) not in vues:
            vues.add((piece['famille'], piece['id_document']))
            resultat.append(piece)
    return resultat

def _pieces_depense(conn, d):
    """Documentation retirée de la version publique."""
    from db.pieces_operations import pieces_visibles
    pieces = _qualifier(conn, pieces_visibles('depense', d['id_depense'], conn=conn))
    principale = (d.get('id_document_principal') or '').strip()
    origine = 'pièce principale'
    if not principale and (d.get('id_facture_repartie') or '').strip():
        entete = conn.execute("SELECT id_document_principal FROM factures_reparties WHERE id_facture = ?",
                              (d['id_facture_repartie'],)).fetchone()
        principale = ((entete['id_document_principal'] if entete else '') or '').strip()
        origine = 'pièce de la facture répartie'
    if principale:
        piece = _piece_document(conn, principale, origine=origine, famille_route='document')
        if piece and not any(p['id_document'] == piece['id_document'] for p in pieces):
            pieces.insert(0, piece)
    return pieces

def _pieces_travail(conn, id_travaux):
    """Documentation retirée de la version publique."""
    ids = [r['id_document'] for r in conn.execute(
        "SELECT id_document FROM documents WHERE type_entite = 'travaux' AND id_entite = ? "
        "AND COALESCE(archive, 0) = 0 AND COALESCE(statut, '') NOT IN ('Archivé', 'Archive') "
        "ORDER BY id_document", (id_travaux,))]
    pieces = []
    for ident in ids:
        piece = _piece_document(conn, ident, famille_route='document')
        if piece:
            pieces.append(piece)
    return pieces

def _pieces_flux(conn, id_transaction):
    """Documentation retirée de la version publique."""
    from db.pieces_operations import pieces_visibles
    brutes = [dict(id_document=r['id_document'], nom=r['nom_fichier'], famille='flux', origine='')
              for r in conn.execute(
                  "SELECT id_document, nom_fichier FROM documents_flux "
                  "WHERE id_transaction = ? AND COALESCE(archive, 0) = 0 ORDER BY id_document", (id_transaction,))]
    for ligne in conn.execute(
            "SELECT id_ligne FROM releve_bancaire WHERE id_transaction_matched = ? ORDER BY id_ligne",
            (id_transaction,)).fetchall():
        brutes += pieces_visibles('ligne_bancaire', ligne['id_ligne'], conn=conn)
    return _qualifier(conn, brutes)

def _date_fr(iso):
    """Documentation retirée de la version publique."""
    iso = (iso or '').strip()
    if len(iso) >= 10 and iso[4] == '-' and iso[7] == '-':
        return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
    if len(iso) == 7 and iso[4] == '-':
        return f"{iso[5:7]}/{iso[:4]}"
    return iso

def _ecriture(cle, type_op, date, libelle, sens, montant, entite, id_bien, bien, code, nature, ligne_fiscale='',
              deductible=None, pieces=None, **plus):
    ligne = {
        'cle': cle, 'type': type_op, 'date': date or '', 'date_fr': _date_fr(date),
        'libelle': libelle, 'sens': sens,
        'montant_centimes': int(montant or 0),
        'entite': entite, 'id_bien': id_bien or '', 'bien': (bien or '').strip() or SANS_BIEN,
        'code_nature': code, 'nature': nature, 'ligne_fiscale': ligne_fiscale or '',
        'deductible_centimes': deductible, 'pieces': pieces or [],
        'analytique': analytique_texte(entite, bien, nature),
    }
    ligne.update(plus)
    return ligne

def _ecritures_loyers(conn, id_societe, annee, id_bien, entite):
    sql = f"""
        SELECT f.id_transaction, f.mois_facturation, f.date_encaissement,
               f.loyer_hc_appele, f.charges_appelees, f.remise_base, f.remise_taxe, f.total_encaisse_reel,
               {sql_tva_figee('f')},
               loc.id_bien_affecte AS id_bien, loc.identite_complete AS locataire,
               b.adresse_complete AS bien_adresse
        FROM flux_financiers f
        LEFT JOIN locataires loc ON f.id_locataire = loc.id_locataire
        LEFT JOIN biens      b   ON loc.id_bien_affecte = b.id_bien
        WHERE b.id_societe = ?
          AND substr(f.mois_facturation, 1, 4) = ?
          AND CAST(substr(f.mois_facturation, 1, 4) AS INTEGER) >= ?
          AND (f.archive = 0 OR f.archive IS NULL)
    """
    params = [id_societe, f"{int(annee):04d}", annee_plancher(conn)]
    if id_bien:
        sql += " AND loc.id_bien_affecte = ?"
        params.append(id_bien)
    sql += " ORDER BY f.mois_facturation, f.id_transaction"
    lignes = []
    flux = conn.execute(sql, params).fetchall()
    encaisses = parts_encaissees_des_flux(flux, conn=conn)
    for r in flux:
        part_loyer, part_charges, part_tva = encaisses[r['id_transaction']]
        if not part_loyer and not part_charges and not part_tva:
            continue
        pieces = _pieces_flux(conn, r['id_transaction'])
        date = r['date_encaissement'] or r['mois_facturation'] or ''
        mois = (r['mois_facturation'] or '')[:7]
        locataire = (r['locataire'] or '').strip()
        for sens_type, part, code, nature, mot in (
                ('loyer', part_loyer, 'LOY_ENC', NATURE_LOYER, 'Loyer'),
                ('provision', part_charges, 'PROV_CHARGES', NATURE_PROVISION, 'Provision sur charges'),
                ('tva', part_tva, 'TVA_LOY', NATURE_TVA, 'TVA sur loyer')):
            if not part:
                continue
            lignes.append(_ecriture(
                f"{sens_type}:{r['id_transaction']}", sens_type, date,
                f"{mot} {mois}" + (f" - {locataire}" if locataire else ''), 'entrant', part, entite,
                r['id_bien'], r['bien_adresse'] or r['id_bien'], code, nature,
                pieces=[dict(p) for p in pieces], id_transaction=r['id_transaction']))
    return lignes

def _ecritures_regularisations(conn, id_societe, annee, id_bien, entite):
    """Documentation retirée de la version publique."""
    from db.pieces_operations import pieces_visibles
    if int(annee) < annee_plancher(conn):
        return []
    lignes = []
    for p in paiements_de_la_periode(f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31", id_societe, id_bien, conn):
        pieces = (_qualifier(conn, pieces_visibles('ligne_bancaire', p['id_ligne_bancaire'], conn=conn))
                  if p['id_ligne_bancaire'] else [])
        lignes.append(_ecriture(
            f"regularisation:{p['id']}", 'regularisation', p['date_paiement'], libelle_du_paiement(p),
            'entrant' if p['sens'] == 'recu' else 'sortant', p['montant'], entite, p['id_bien'], p['bien'] or p['id_bien'],
            'REGUL_CHARGES', NATURE_REGULARISATION, pieces=pieces))
    return lignes

def _ecritures_frais(conn, id_societe, annee, id_bien, entite):
    """Documentation retirée de la version publique."""
    from db.pieces_operations import pieces_visibles
    if int(annee) < annee_plancher(conn):
        return []
    lignes = []
    for f in frais_payes_de_la_periode(f"{int(annee):04d}-01-01", f"{int(annee):04d}-12-31", id_societe, id_bien, conn):
        pieces = (_qualifier(conn, pieces_visibles('ligne_bancaire', f['id_ligne_bancaire'], conn=conn))
                  if f['id_ligne_bancaire'] else [])
        lignes.append(_ecriture(
            f"frais:{f['id']}", 'frais_avance', f['date_paiement'], libelle_du_frais_paye(f), 'entrant', f['montant'], entite,
            f['id_bien'], f['bien'] or f['id_bien'], 'FRAIS_AVANCES', LIBELLE_PAYE, pieces=pieces))
    return lignes

def _ecritures_fiscales(conn, id_societe, annee, id_bien, entite):
    """Documentation retirée de la version publique."""
    lues = edc.lire_lignes_fiscales(conn, id_societe, annee, id_bien)
    libelles = {r['code']: r['libelle'] for r in conn.execute(
        "SELECT code, libelle FROM categories_comptables").fetchall()}
    lignes = []
    for d in lues['depenses']:
        code = deduire_categorie_depense(d)
        nature = libelles.get(code, code)
        if code == CODE_AUTRE_NON_RECUP and d['etat'] in (edc.ETAT_A_CLASSER, edc.ETAT_NON_DEDUCTIBLE):
            nature = d['ligne_fiscale']
        libelle = (d.get('libelle') or '').strip()
        if (d.get('fournisseur') or '').strip():
            libelle = f"{libelle} - {d['fournisseur'].strip()}".strip(' -')
        lignes.append(_ecriture(
            f"depense:{d['id_depense']}", 'depense', d.get('date_depense') or '', libelle, 'sortant',
            _safe_int(d.get('montant')), entite, d.get('id_bien'), d.get('bien_adresse') or d.get('id_bien'),
            code, nature, d['ligne_fiscale'], d['deductible'], _pieces_depense(conn, d), id_depense=d['id_depense']))
    for t in lues['travaux']:
        description = (t.get('description') or '').strip() or t['id_travaux']
        if (t.get('prestataire') or '').strip():
            description = f"{description} - {t['prestataire'].strip()}"
        lignes.append(_ecriture(
            f"travaux:{t['id_travaux']}", 'travaux', t.get('rattachement') or '', description,
            'sortant' if t['deductible_centimes'] else 'information', _safe_int(t.get('montant_ttc')), entite,
            t.get('id_bien'), t.get('bien_adresse') or t.get('id_bien'), 'TRAVAUX', NATURE_TRAVAUX,
            t['ligne_fiscale'], t['deductible_centimes'], _pieces_travail(conn, t['id_travaux']),
            id_travaux=t['id_travaux']))
    lignes += _ecritures_honoraires(conn, id_societe, annee, id_bien, entite,
                                    {h['id_versement']: h for h in lues['honoraires']})
    return lignes, lues

def _ecritures_honoraires(conn, id_societe, annee, id_bien, entite, deduits):
    """Documentation retirée de la version publique."""
    from db.gestion_deleguee import annee_du_versement
    sql = """
        SELECT v.id_versement, v.id_bien, v.date_versement, v.periode_debut, v.periode_fin, v.honoraires_gestionnaire,
               v.pdf_cr_chemin, b.adresse_complete AS bien_adresse
        FROM versements_gestionnaire v
        JOIN biens b ON v.id_bien = b.id_bien
        WHERE b.id_societe = ?
          AND substr(v.date_versement, 1, 4) = ?
          AND CAST(substr(v.date_versement, 1, 4) AS INTEGER) >= ?
    """
    params = [id_societe, f"{int(annee):04d}", annee_plancher(conn)]
    if id_bien:
        sql += " AND v.id_bien = ?"
        params.append(id_bien)
    sql += " ORDER BY v.date_versement, v.id_versement"
    lignes, vus = [], set()
    for v in conn.execute(sql, params).fetchall():
        vus.add(v['id_versement'])
        montant = _safe_int(v['honoraires_gestionnaire'])
        if not montant:
            continue
        h = deduits.get(v['id_versement']) or {}
        ligne_fiscale = h.get('ligne_fiscale', '')
        annee_fiscale = annee_du_versement(dict(v))['annee']
        if not h and annee_fiscale and annee_fiscale != int(annee):
            ligne_fiscale = f"année fiscale {annee_fiscale} (période du versement)"
        lignes.append(_ecriture(
            f"honoraires:{v['id_versement']}", 'honoraires', v['date_versement'] or '',
            f"Honoraires du versement {v['id_versement']}", 'sortant', montant, entite, v['id_bien'],
            v['bien_adresse'] or v['id_bien'], 'FRAIS_GESTION', NATURE_HONORAIRES, ligne_fiscale,
            h.get('deductible'), [], id_versement=v['id_versement'],

            cr_joint=bool((v['pdf_cr_chemin'] or '').strip())))

    for id_versement, h in deduits.items():
        if id_versement in vus:
            continue
        v = conn.execute("SELECT date_versement, pdf_cr_chemin FROM versements_gestionnaire WHERE id_versement = ?",
                         (id_versement,)).fetchone()
        verse = _date_fr(v['date_versement']) if v else ''
        lignes.append(_ecriture(
            f"honoraires:{id_versement}", 'honoraires', h['date'],
            f"Honoraires du versement {id_versement}" + (f" (versé le {verse})" if verse else '')
            + f" : déduits en {annee}", 'information', 0, entite, h['id_bien'], h['bien_adresse'] or h['id_bien'],
            'FRAIS_GESTION', NATURE_HONORAIRES, h['ligne_fiscale'], h['deductible'], [], id_versement=id_versement,
            cr_joint=bool(v and (v['pdf_cr_chemin'] or '').strip())))
    return lignes

def lire_ecritures(conn, id_societe, annee, id_bien=None):
    """Documentation retirée de la version publique."""
    soc = conn.execute("SELECT nom_societe FROM societes WHERE id_societe = ?", (id_societe,)).fetchone()
    entite = ((soc['nom_societe'] if soc else '') or '').strip() or id_societe
    fiscales, lues = _ecritures_fiscales(conn, id_societe, annee, id_bien, entite)
    lignes = (_ecritures_loyers(conn, id_societe, annee, id_bien, entite)
              + _ecritures_regularisations(conn, id_societe, annee, id_bien, entite)
              + _ecritures_frais(conn, id_societe, annee, id_bien, entite) + fiscales)
    lignes.sort(key=lambda x: (x['date'], x['type'], x['libelle'], x['cle']))
    return {'entite': entite, 'lignes': lignes,
            'note_periode': edc.note_periode(lues, annee, annee_plancher(conn))}

CLE_SANS_BIEN = '_sans_bien'

def cle_bien(ligne):
    return ligne['id_bien'] or CLE_SANS_BIEN

def filtrer(lignes, bien='', nature=''):
    """Documentation retirée de la version publique."""
    return [l for l in lignes
            if (not bien or cle_bien(l) == bien) and (not nature or l['nature'] == nature)]

def _cumul():
    return {'nb': 0, 'entrees': 0, 'sorties': 0}

def _ajouter(cumul, ligne):
    cumul['nb'] += 1
    if ligne['sens'] == 'entrant':
        cumul['entrees'] += ligne['montant_centimes']
    elif ligne['sens'] == 'sortant':
        cumul['sorties'] += ligne['montant_centimes']

    cumul['net'] = cumul['entrees'] - cumul['sorties']

def sous_totaux(lignes):
    """Documentation retirée de la version publique."""
    total = _cumul()
    total['net'] = 0
    axes = {'bien': {}, 'nature': {}}
    for l in lignes:
        _ajouter(total, l)
        for axe, cle, libelle in (('bien', cle_bien(l), l['bien']), ('nature', l['nature'], l['nature'])):
            if cle not in axes[axe]:
                axes[axe][cle] = dict(_cumul(), net=0, cle=cle, libelle=libelle)
            _ajouter(axes[axe][cle], l)
    return {
        'total': total,
        'bien': sorted(axes['bien'].values(), key=lambda x: x['libelle']),
        'nature': sorted(axes['nature'].values(), key=lambda x: x['libelle']),
    }
