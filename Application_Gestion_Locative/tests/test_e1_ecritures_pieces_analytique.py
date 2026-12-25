# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import csv
import io
import re
import sqlite3
from urllib.parse import quote

import pytest

SOC, AUTRE_SOC = 'E1-S', 'E1-AUTRE'
B1, B2 = 'E1-B1', 'E1-B2'
ASSURANCE = 'Assurance bien / PNO'
ENTETE_16 = [
    'date_iso', 'type_operation', 'categorie_code', 'categorie_libelle', 'libelle', 'sens', 'montant_centimes',
    'id_bien', 'libelle_bien', 'id_locataire', 'id_tiers', 'type_tiers', 'statut_rapprochement', 'lien_document',
    'montant_deductible_centimes', 'ligne_fiscale',
]
SORTIES = 33333 + 120000 + 7777 + 40000 + 5555 + 150000 + 12000 + 8000
ENTREES = 60000 + 5000 + 37500 + 2500

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(requete, params)]
        conn.commit()
        return rows
    finally:
        conn.close()

def _inserer(db, table, **champs):
    _sql(db, f"INSERT INTO {table} ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})",
         tuple(champs.values()))

def _fichier(racine, relatif, contenu=b'%PDF-1.4 piece'):
    cible = racine / relatif
    cible.parent.mkdir(parents=True, exist_ok=True)
    cible.write_bytes(contenu)

def _piece(db, ident, type_entite, id_entite, chemin, nom, **plus):
    champs = dict(id_document=ident, type_entite=type_entite, id_entite=id_entite,
                  type_document='Pièce justificative', nom_fichier=nom, statut='Valide', chemin_fichier=chemin,
                  nom_affiche=nom, archive=0, date_indexation='2026-01-01')
    champs.update(plus)
    _inserer(db, 'documents', **champs)

@pytest.fixture
def monde(app_test, db_test, tmp_path, monkeypatch):
    import helpers
    import routes.flux as routes_flux
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    monkeypatch.setattr(helpers, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(routes_flux, 'UPLOAD_DIR_FLUX', str(uploads / 'flux'))
    d = db_test
    for soc in (SOC, AUTRE_SOC):
        _inserer(d, 'societes', id_societe=soc, nom_societe='SCI ' + soc, regime_fiscal='IR', archive=0,
                 siren='123456789', forme_juridique='SCI', date_cloture_exercice='31/12')
    for bien, soc in ((B1, SOC), (B2, SOC), ('E1-B9', AUTRE_SOC)):
        _inserer(d, 'biens', id_bien=bien, id_societe=soc, adresse_complete='Adresse ' + bien, loyer_hc_base=70000,
                 charges_base=5000, surface_m2=40, statut_bien='Loué', archive=0)

    def dep(ident, date, categorie, montant, bien, soc=SOC, **plus):
        champs = dict(id_depense=ident, date_depense=date, categorie=categorie, libelle='Libellé ' + ident,
                      montant=montant, id_societe=soc, id_bien=bien, fournisseur='Fournisseur ' + ident,
                      reference='FAC-' + ident, recuperable=0, archive=0)
        champs.update(plus)
        _inserer(d, 'depenses', **champs)

    dep('E1-D1', '2026-03-10', 'Assurance', 33333, B1, rapproche=1, id_ligne_bancaire='E1-L1')
    dep('E1-D2', '2026-03-12', 'Taxe foncière', 120000, B1, id_document_principal='E1-DOC-P')
    dep('E1-D3', '2026-04-02', 'Assurance', 7777, B2)
    dep('E1-D4', '2026-05-05', 'Charges de copropriété', 40000, B2)
    dep('E1-D5', '2026-06-01', 'Autre', 5555, None)
    dep('E1-D6', '2025-06-01', 'Assurance', 9999, B1)
    dep('E1-D9', '2026-03-10', 'Assurance', 11111, 'E1-B9', soc=AUTRE_SOC)
    _inserer(d, 'releve_bancaire', id_ligne='E1-L1', date_operation='2026-03-10', libelle='PRLV ASSUR', montant=33333,
             sens='debit', id_societe=SOC, statut='Rapproché')
    _inserer(d, 'releve_bancaire', id_ligne='E1-L2', date_operation='2026-03-05', libelle='VIR LOYER', montant=65000,
             sens='credit', id_societe=SOC, id_transaction_matched='E1-F1', statut='Rapproché')

    _fichier(uploads, 'pieces/2026/d1.pdf')
    _piece(d, 'PJ-D1', 'depense', 'E1-D1', 'pieces/2026/d1.pdf', 'facture-assurance.pdf')
    _fichier(uploads, 'pieces/2026/l1.png', b'\x89PNG')
    _piece(d, 'PJ-L1', 'ligne_bancaire', 'E1-L1', 'pieces/2026/l1.png', 'releve-assurance.png')
    _fichier(uploads, 'pieces/2026/l2.pdf')
    _piece(d, 'PJ-L2', 'ligne_bancaire', 'E1-L2', 'pieces/2026/l2.pdf', 'releve-loyer.pdf')
    _fichier(uploads, 'pieces/2026/d3a.pdf')
    _piece(d, 'PJ-D3-ARCH', 'depense', 'E1-D3', 'pieces/2026/d3a.pdf', 'archivee.pdf', statut='Archivé', archive=1)
    _piece(d, 'PJ-D4-HORS', 'depense', 'E1-D4', '../hors-zone.pdf', 'hors-zone.pdf')
    _fichier(uploads, 'pieces/2025/d6.pdf')
    _piece(d, 'PJ-D6', 'depense', 'E1-D6', 'pieces/2025/d6.pdf', 'ancienne.pdf')
    _fichier(uploads, 'pieces/2026/d9.pdf')
    _piece(d, 'PJ-D9', 'depense', 'E1-D9', 'pieces/2026/d9.pdf', 'autre-societe.pdf')

    _fichier(uploads, 'principales/p.pdf')
    _piece(d, 'E1-DOC-P', 'bien', B1, 'principales/p.pdf', 'avis-taxe-fonciere.pdf', type_document='taxe_fonciere')

    for ident, bien, montant, plus in (
            ('E1-T1', B1, 150000, dict(date_debut='2026-09-01', date_fin='2026-10-15', date_paiement='2026-10-20')),
            ('E1-T2', B2, 33000, dict(date_debut='2026-02-01', date_fin='2026-02-02', date_paiement='2026-02-02',
                                      deductible=0))):
        champs = dict(id_travaux=ident, id_bien=bien, description='Travail ' + ident, prestataire='Artisan',
                      montant_ht=montant, montant_ttc=montant, type_travaux='Entretien', statut='Terminé',
                      deductible=1, archive=0, date_debut='', date_fin='', date_paiement='')
        champs.update(plus)
        _inserer(d, 'travaux', **champs)
    _fichier(uploads, 'travaux/t1.pdf')
    _piece(d, 'E1-DOC-T1', 'travaux', 'E1-T1', 'travaux/t1.pdf', 'facture-travaux.pdf', type_document='facture_travaux')

    for loc, bien in (('E1-LOC1', B1), ('E1-LOC2', B2)):
        _inserer(d, 'locataires', id_locataire=loc, id_bien_affecte=bien, identite_complete='Locataire ' + loc)
    for ident, loc, mois, loyer, charges, encaisse in (
            ('E1-F1', 'E1-LOC1', '2026-03', 60000, 5000, 65000),
            ('E1-F2', 'E1-LOC2', '2026-04', 50000, 3333, 40000)):
        _inserer(d, 'flux_financiers', id_transaction=ident, id_locataire=loc, mois_facturation=mois,
                 loyer_hc_appele=loyer, charges_appelees=charges, total_appele=loyer + charges,
                 total_encaisse_reel=encaisse, archive=0)
    _fichier(uploads, 'flux/avis.pdf')
    _inserer(d, 'documents_flux', id_transaction='E1-F1', nom_fichier='avis-loyer.pdf', chemin_fichier='avis.pdf')

    _inserer(d, 'documents_flux', id_transaction='E1-F2', nom_fichier='hors-zone.pdf', chemin_fichier='../hors-flux.pdf')

    _inserer(d, 'versements_gestionnaire', id_versement='E1-V1', id_bien=B1, date_versement='2026-05-31',
             honoraires_gestionnaire=12000, pdf_cr_chemin='versements/cr.pdf')
    _inserer(d, 'versements_gestionnaire', id_versement='E1-V2', id_bien=B2, date_versement='2026-06-30',
             honoraires_gestionnaire=8000)

    _inserer(d, 'versements_gestionnaire', id_versement='E1-V4', id_bien=B1, date_versement='2027-01-05',
             periode_debut='2026-12-01', periode_fin='2026-12-31', honoraires_gestionnaire=7777)
    _inserer(d, 'versements_gestionnaire', id_versement='E1-V3', id_bien=B1, date_versement='2027-01-05',
             honoraires_gestionnaire=9999)
    return {'db': d, 'client': app_test, 'uploads': uploads}

URL = f'/comptabilite-controle?id_societe={SOC}&annee=2026'

def _page(monde, url=URL):
    rep = monde['client'].get(url)
    assert rep.status_code == 200, (url, rep.status_code)
    return rep.get_data(as_text=True)

def _lignes(html):
    """Documentation retirée de la version publique."""
    resultat = {}
    for m in re.finditer(r'<tr data-testid="ecriture-ligne" data-cle="([^"]+)"(.*?)</tr>', html, re.S):
        assert m.group(1) not in resultat, 'écriture en double : ' + m.group(1)
        resultat[m.group(1)] = m.group(2)
    return resultat

def _pieces_de(ligne_html):
    """Documentation retirée de la version publique."""
    return set(re.findall(r'data-piece="([^"]+)"', ligne_html))

def _csv(monde, url=f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026'):
    rep = monde['client'].get(url)
    assert rep.status_code == 200
    return list(csv.reader(io.StringIO(rep.get_data(as_text=True).lstrip('﻿')), delimiter=';'))

def test_chaque_ligne_a_ses_pieces_et_seulement_les_siennes(monde):
    lignes = _lignes(_page(monde))
    id_flux = _sql(monde['db'], "SELECT id_document FROM documents_flux WHERE id_transaction = 'E1-F1'")[0]['id_document']
    attendu = {
        'depense:E1-D1': {'piece:PJ-D1', 'piece:PJ-L1'},
        'depense:E1-D2': {'document:E1-DOC-P'},
        'depense:E1-D3': set(),
        'depense:E1-D4': set(),
        'depense:E1-D5': set(),
        'travaux:E1-T1': {'document:E1-DOC-T1'},
        'travaux:E1-T2': set(),
        'loyer:E1-F1': {f'flux:{id_flux}', 'piece:PJ-L2'},
        'provision:E1-F1': {f'flux:{id_flux}', 'piece:PJ-L2'},
        'loyer:E1-F2': set(),
        'provision:E1-F2': set(),
        'honoraires:E1-V1': set(),
        'honoraires:E1-V2': set(),
        'honoraires:E1-V4': set(),
    }
    assert set(lignes) == set(attendu), set(lignes) ^ set(attendu)
    for cle, pieces in attendu.items():
        assert _pieces_de(lignes[cle]) == pieces, cle

def test_les_pieces_d_une_autre_ligne_d_une_autre_annee_ou_d_une_autre_societe_n_apparaissent_pas(monde):
    page = _page(monde)
    for etrangere in ('PJ-D6', 'PJ-D9', 'PJ-D3-ARCH', 'ancienne.pdf', 'autre-societe.pdf', 'archivee.pdf'):
        assert etrangere not in page, etrangere

    assert 'piece:PJ-D1' in page

def test_les_liens_d_apercu_sont_les_routes_existantes_et_ces_routes_servent_le_fichier(monde):
    lignes = _lignes(_page(monde))
    id_flux = _sql(monde['db'], "SELECT id_document FROM documents_flux WHERE id_transaction = 'E1-F1'")[0]['id_document']
    attendus = {
        ('depense:E1-D1', 'piece:PJ-D1'): ('/pieces/PJ-D1', 'application/pdf'),
        ('depense:E1-D1', 'piece:PJ-L1'): ('/pieces/PJ-L1', 'image/png'),
        ('depense:E1-D2', 'document:E1-DOC-P'): ('/documents/E1-DOC-P/telecharger', 'application/pdf'),
        ('travaux:E1-T1', 'document:E1-DOC-T1'): ('/documents/E1-DOC-T1/telecharger', 'application/pdf'),
        ('loyer:E1-F1', f'flux:{id_flux}'): (f'/flux/document/{id_flux}', 'application/pdf'),
    }
    for (cle, piece), (route, type_mime) in attendus.items():
        m = re.search(r'<a [^>]*href="([^"]+)"[^>]*data-piece="' + re.escape(piece) + '"', lignes[cle])
        assert m and m.group(1) == route, (cle, piece, m and m.group(1))
        rep = monde['client'].get(route)
        assert rep.status_code == 200 and rep.mimetype == type_mime, (route, rep.status_code, rep.mimetype)
        assert 'inline' in (rep.headers.get('Content-Disposition') or 'inline'), route

def test_aucune_piece_hors_liste_blanche_n_a_de_lien(monde):
    html = _page(monde)
    ligne = _lignes(html)['depense:E1-D4']
    assert 'href' not in ligne.split('data-testid="ecriture-pieces"')[1].split('</td>')[0]
    assert 'data-piece-indisponible="piece:PJ-D4-HORS"' in ligne
    assert 'sans-piece' not in ligne
    assert 'hors-zone' not in re.sub(r'title="[^"]*"', '', ligne)

    assert monde['client'].get('/pieces/PJ-D4-HORS').status_code == 403

def test_une_ligne_sans_piece_porte_la_marque_discrete_et_pas_les_autres(monde):
    lignes = _lignes(_page(monde))
    sans = {c for c, h in lignes.items() if 'data-testid="sans-piece"' in h}

    assert sans == {'depense:E1-D3', 'depense:E1-D5', 'travaux:E1-T2', 'honoraires:E1-V2', 'honoraires:E1-V4'}

def test_un_justificatif_de_loyer_hors_du_dossier_des_flux_est_indisponible_sans_lien(monde):
    id_flux = _sql(monde['db'], "SELECT id_document FROM documents_flux WHERE id_transaction = 'E1-F2'")[0]['id_document']
    lignes = _lignes(_page(monde))
    for cle in ('loyer:E1-F2', 'provision:E1-F2'):
        zone = lignes[cle].split('data-testid="ecriture-pieces"')[1].split('</td>')[0]
        assert f'data-piece-indisponible="flux:{id_flux}"' in zone and 'href' not in zone and 'data-piece=' not in zone
    assert monde['client'].get(f'/flux/document/{id_flux}').status_code == 403

def test_une_piece_principale_archivee_ou_au_fichier_absent_est_indisponible(monde):
    from db.core import get_db_context
    from services.ecritures_controle import _piece_document
    _inserer(monde['db'], 'documents', id_document='E1-DOC-ARCH', type_entite='bien', id_entite=B1,
             type_document='taxe_fonciere', nom_fichier='a.pdf', statut='Archive', chemin_fichier='principales/p.pdf',
             nom_affiche='archivee.pdf', archive=1)
    _inserer(monde['db'], 'documents', id_document='E1-DOC-ABS', type_entite='bien', id_entite=B1,
             type_document='taxe_fonciere', nom_fichier='b.pdf', statut='Valide', chemin_fichier='principales/absent.pdf',
             nom_affiche='absente.pdf', archive=0)
    with get_db_context() as conn:
        archivee = _piece_document(conn, 'E1-DOC-ARCH', famille_route='document')
        absente = _piece_document(conn, 'E1-DOC-ABS', famille_route='document')
        ok = _piece_document(conn, 'E1-DOC-P', famille_route='document')
        inconnue = _piece_document(conn, 'E1-DOC-NULLE', famille_route='document')
    assert not archivee['accessible'] and 'archiv' in archivee['alerte'].lower()
    assert not absente['accessible'] and absente['alerte']
    assert ok['accessible'] and not ok['alerte']
    assert inconnue is None

def test_le_compte_rendu_du_gestionnaire_renvoie_a_la_fiche_du_versement(monde):
    ligne = _lignes(_page(monde))['honoraires:E1-V1']
    assert 'data-testid="cr-fiche-versement"' in ligne and '/gestion-deleguee/versement/E1-V1/modifier' in ligne
    assert 'sans-piece' not in ligne

def _axe(html, axe):
    """Documentation retirée de la version publique."""
    bloc = re.search(r'<table class="table table-sm align-middle mb-0" data-axe="' + axe + '">(.*?)</table>', html, re.S)
    assert bloc, axe
    resultat = {}
    for m in re.finditer(r'<tr data-axe-cle="([^"]*)">(.*?)</tr>', bloc.group(1), re.S):
        valeurs = re.findall(r'data-champ="[a-z]+">\s*(-?[\d  ]+,\d{2}) €', m.group(2))
        resultat[m.group(1)] = tuple(int(re.sub(r'[^\d-]', '', v)) for v in valeurs)
    return resultat

def test_l_analytique_de_chaque_ligne_est_entite_bien_nature(monde):
    from services.ecritures_controle import lire_ecritures
    from db.core import get_db_context
    with get_db_context() as conn:
        lignes = {l['cle']: l for l in lire_ecritures(conn, SOC, 2026)['lignes']}
    assert lignes['depense:E1-D1']['analytique'] == f'SCI {SOC} › Adresse {B1} › {ASSURANCE}'
    assert lignes['depense:E1-D3']['analytique'] == f'SCI {SOC} › Adresse {B2} › {ASSURANCE}'
    assert lignes['depense:E1-D5']['analytique'].startswith(f'SCI {SOC} › (sans bien) › ')
    assert lignes['loyer:E1-F1']['analytique'] == f'SCI {SOC} › Adresse {B1} › Loyer encaissé'
    assert lignes['provision:E1-F2']['analytique'] == f'SCI {SOC} › Adresse {B2} › Provision sur charges'
    assert lignes['travaux:E1-T1']['analytique'] == f'SCI {SOC} › Adresse {B1} › Travaux (module Travaux)'
    assert lignes['honoraires:E1-V2']['analytique'] == f'SCI {SOC} › Adresse {B2} › Honoraires gestionnaire'

    assert lignes['depense:E1-D1']['ligne_fiscale'] and lignes['depense:E1-D1']['ligne_fiscale'] != lignes['depense:E1-D2']['ligne_fiscale']

    assert {l['entite'] for l in lignes.values()} == {f'SCI {SOC}'}

def test_les_sous_totaux_par_bien_et_par_nature_sont_justes_au_centime(monde):
    html = _page(monde)
    par_bien = _axe(html, 'bien')

    assert par_bien == {
        B1: (65000, 33333 + 120000 + 150000 + 12000, 65000 - 315333),
        B2: (40000, 7777 + 40000 + 8000, 40000 - 55777),
        '_sans_bien': (0, 5555, -5555),
    }
    par_nature = _axe(html, 'nature')
    assert par_nature['Loyer encaissé'] == (97500, 0, 97500)
    assert par_nature['Provision sur charges'] == (7500, 0, 7500)
    assert par_nature[ASSURANCE] == (0, 33333 + 7777, -41110)
    assert par_nature['Honoraires gestionnaire'] == (0, 20000, -20000)
    assert par_nature['Travaux (module Travaux)'] == (0, 150000, -150000)

def test_chaque_axe_partitionne_les_memes_lignes_somme_des_sous_totaux_egale_total(monde):
    from services.ecritures_controle import lire_ecritures, sous_totaux
    from db.core import get_db_context
    with get_db_context() as conn:
        lignes = lire_ecritures(conn, SOC, 2026)['lignes']
    t = sous_totaux(lignes)
    assert (t['total']['entrees'], t['total']['sorties']) == (ENTREES, SORTIES)
    assert t['total']['net'] == ENTREES - SORTIES and t['total']['nb'] == len(lignes)
    for axe in ('bien', 'nature'):
        assert sum(s['entrees'] for s in t[axe]) == ENTREES, axe
        assert sum(s['sorties'] for s in t[axe]) == SORTIES, axe
        assert sum(s['nb'] for s in t[axe]) == len(lignes), axe
        assert sum(s['net'] for s in t[axe]) == ENTREES - SORTIES, axe

def test_les_totaux_des_ecritures_egalent_la_synthese_et_le_csv(monde):
    """Documentation retirée de la version publique."""
    from services.comptabilite_controle import synthese_entite
    from services.ecritures_controle import lire_ecritures, sous_totaux
    from db.core import get_db_context
    with get_db_context() as conn:
        t = sous_totaux(lire_ecritures(conn, SOC, 2026)['lignes'])['total']
    b = synthese_entite(SOC, 2026)['B_revenus_locatifs']
    assert t['entrees'] == b['loyers_encaisses_centimes'] + b['provisions_encaissees'] == ENTREES
    lignes = _csv(monde)[1:]
    assert t['entrees'] == sum(int(l[6]) for l in lignes if l[5] == 'entrant')
    assert t['sorties'] == sum(int(l[6]) for l in lignes if l[5] == 'sortant') == SORTIES

def test_filtre_par_bien_ne_garde_que_ce_bien_et_recalcule_les_sous_totaux(monde):
    html = _page(monde, URL + f'&an_bien={B2}')
    lignes = _lignes(html)
    assert set(lignes) == {'depense:E1-D3', 'depense:E1-D4', 'travaux:E1-T2', 'loyer:E1-F2', 'provision:E1-F2',
                           'honoraires:E1-V2'}
    assert _axe(html, 'bien') == {B2: (40000, 55777, -15777)}

def test_filtre_par_nature_et_sans_bien(monde):
    lignes = _lignes(_page(monde, URL + f'&an_nature={quote(ASSURANCE)}'))
    assert set(lignes) == {'depense:E1-D1', 'depense:E1-D3'}
    assert set(_lignes(_page(monde, URL + '&an_bien=_sans_bien'))) == {'depense:E1-D5'}

    assert set(_lignes(_page(monde, URL + f'&an_bien={B1}&an_nature={quote(ASSURANCE)}'))) == {'depense:E1-D1'}
    vide = _page(monde, URL + '&an_nature=Inconnue')
    assert not _lignes(vide) and 'data-testid="ecritures-vide"' in vide

def test_le_formulaire_de_filtre_garde_la_societe_l_annee_et_le_filtre_choisi(monde):
    html = _page(monde, URL + f'&an_bien={B2}')
    form = re.search(r'<form method="get"[^>]*data-testid="ecritures-filtres">(.*?)</form>', html, re.S).group(1)
    cachés = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)">', form))
    assert cachés == {'id_societe': SOC, 'annee': '2026'}
    assert f'<option value="{B2}" selected>' in form

@pytest.mark.parametrize('url,attendu', [
    (f'/comptabilite-controle?id_societe={SOC}&annee=2026', 14),
    (f'/comptabilite/entite/{SOC}?annee=2026', 14),
    (f'/comptabilite/?onglet=par-entite&id_societe={SOC}&annee=2026', 14),
    (f'/comptabilite/bien/{B2}?annee=2026', 6),
    (f'/comptabilite/?onglet=par-bien&id_bien={B2}&annee=2026', 6),
], ids=['controle', 'entite', 'hub-entite', 'bien', 'hub-bien'])
def test_les_ecrans_comptables_listent_les_ecritures_de_leur_perimetre(monde, url, attendu):
    html = _page(monde, url)
    lignes = _lignes(html)
    assert len(lignes) == attendu
    assert 'data-testid="apercu-piece-modal"' in html and 'js/apercu_piece.js' in html
    if 'bien' in url:
        assert all(c.split(':')[1] in ('E1-D3', 'E1-D4', 'E1-T2', 'E1-F2', 'E1-V2') for c in lignes)

def test_sans_societe_choisie_il_n_y_a_pas_de_carte_ecritures(monde):
    html = _page(monde, '/comptabilite-controle?annee=2026')
    assert 'data-testid="ecritures-controle"' not in html

def test_une_panne_de_lecture_est_dite_et_les_totaux_restent(monde, monkeypatch):
    import services.ecritures_controle as ec

    def boum(*a, **k):
        raise RuntimeError('panne simulée')
    monkeypatch.setattr(ec, 'lire_ecritures', boum)
    html = _page(monde)
    assert 'data-testid="ecritures-erreur"' in html and not _lignes(html)
    assert 'Solde entité' in html

def test_csv_la_colonne_analytique_est_en_fin_et_l_ordre_existant_ne_bouge_pas(monde):
    lignes = _csv(monde)
    entete, corps = lignes[0], lignes[1:]
    assert entete == ENTETE_16 + ['analytique']
    assert all(len(l) == 17 for l in corps) and corps
    par_type = {}
    for l in corps:
        par_type.setdefault(l[1], []).append(l)
    assert {l[16] for l in par_type['loyer_encaisse']} == {
        f'SCI {SOC} › Adresse {B1} › Loyer encaissé', f'SCI {SOC} › Adresse {B2} › Loyer encaissé'}
    assert {l[16] for l in par_type['provision_charges_encaissee']} == {
        f'SCI {SOC} › Adresse {B1} › Provision sur charges', f'SCI {SOC} › Adresse {B2} › Provision sur charges'}
    assert {l[16] for l in par_type['travaux']} == {
        f'SCI {SOC} › Adresse {B1} › Travaux (module Travaux)', f'SCI {SOC} › Adresse {B2} › Travaux (module Travaux)'}
    d1 = [l for l in par_type['depense'] if l[4].startswith('Libellé E1-D1')][0]
    assert d1[16] == f'SCI {SOC} › Adresse {B1} › {ASSURANCE}'
    d5 = [l for l in par_type['depense'] if l[4].startswith('Libellé E1-D5')][0]
    assert d5[16].startswith(f'SCI {SOC} › (sans bien) › ')

    assert {l[16].rsplit(' › ', 1)[1] for l in corps if l[1].startswith('honoraires_gestionnaire')} <= {'Honoraires gestionnaire'}

def test_csv_les_colonnes_existantes_gardent_leurs_valeurs(monde):
    """Documentation retirée de la version publique."""
    corps = _csv(monde)[1:]
    d2 = [l for l in corps if l[1] == 'depense' and l[4].startswith('Libellé E1-D2')][0]
    assert d2[:8] == ['2026-03-12', 'depense', d2[2], d2[3], 'Libellé E1-D2 - Fournisseur E1-D2', 'sortant',
                      '120000', B1]
    assert d2[8] == 'Adresse ' + B1 and d2[15]

def test_csv_filtre_par_bien_garde_la_colonne(monde):
    entete = _csv(monde, f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026&id_bien={B2}')[0]
    assert entete[-1] == 'analytique' and len(entete) == 17

AVANCE = "avance pour compte d'autrui (non déductible)"

def _facture_repartie(monde):
    """Documentation retirée de la version publique."""
    d = monde['db']

    _inserer(d, 'factures_reparties', id_facture='E1-FR0', date_paiement='2026-06-01', categorie='Assurance',
             montant_total=1000, id_societe_payeuse=SOC, cle='montants', id_document_principal='E1-DOC-T1')
    _inserer(d, 'factures_reparties', id_facture='E1-FR1', date_paiement='2026-07-01', categorie='Assurance',
             montant_total=200000, id_societe_payeuse=SOC, cle='montants', id_document_principal='E1-DOC-P')
    _inserer(d, 'factures_reparties', id_facture='E1-FR9', date_paiement='2026-08-01', categorie='Assurance',
             montant_total=1000, id_societe_payeuse=SOC, cle='montants', id_document_principal='PJ-D9')
    base = dict(date_depense='2026-07-01', libelle='Assurance commune', id_facture_repartie='E1-FR1', recuperable=0,
                archive=0, fournisseur='Assureur', reference='FR-1')
    _inserer(d, 'depenses', id_depense='E1-DP0', categorie="Avance pour compte d'autrui (non déductible)", montant=0,
             id_societe=SOC, id_bien=None, rang_repartition=0, **base)
    _inserer(d, 'depenses', id_depense='E1-DP1', categorie='Assurance', montant=100000, id_societe=SOC, id_bien=B1,
             rang_repartition=1, **base)
    _inserer(d, 'depenses', id_depense='E1-DP2', categorie='Assurance', montant=100000, id_societe=AUTRE_SOC,
             id_bien='E1-B9', rang_repartition=2, **base)

def test_a1_une_facture_repartie_montre_la_piece_de_son_entete_sur_chaque_part(monde):
    _facture_repartie(monde)
    chez_soc = _lignes(_page(monde))
    chez_autre = _lignes(_page(monde, f'/comptabilite-controle?id_societe={AUTRE_SOC}&annee=2026'))

    assert _pieces_de(chez_soc['depense:E1-DP1']) == {'document:E1-DOC-P'}
    assert _pieces_de(chez_soc['depense:E1-DP0']) == {'document:E1-DOC-P'}
    assert _pieces_de(chez_autre['depense:E1-DP2']) == {'document:E1-DOC-P'}
    assert chez_autre['depense:E1-DP2'].count('data-piece="document:E1-DOC-P"') == 1
    assert _sql(monde['db'], "SELECT id_document_principal AS p FROM depenses WHERE id_depense = 'E1-DP1'")[0]['p'] is None

    assert _pieces_de(chez_soc['depense:E1-D3']) == set() and 'sans-piece' in chez_soc['depense:E1-D3']
    _sql(monde['db'], "UPDATE factures_reparties SET id_document_principal = NULL WHERE id_facture = 'E1-FR1'")
    sans_entete = _lignes(_page(monde))
    assert _pieces_de(sans_entete['depense:E1-DP1']) == set() and 'sans-piece' in sans_entete['depense:E1-DP1']

def test_a3_la_part_nulle_est_une_avance_pour_compte_d_autrui_pas_un_choix_du_bailleur(monde):
    _facture_repartie(monde)
    _inserer(monde['db'], 'depenses', id_depense='E1-DX', date_depense='2026-07-02', libelle='Distribution',
             categorie='Distribution aux associés (non déductible)', montant=4242, id_societe=SOC, id_bien=B1,
             recuperable=0, archive=0)
    from services.ecritures_controle import lire_ecritures
    from db.core import get_db_context
    with get_db_context() as conn:
        lignes = {l['cle']: l for l in lire_ecritures(conn, SOC, 2026)['lignes']}
    nulle, choix = lignes['depense:E1-DP0'], lignes['depense:E1-DX']
    assert nulle['nature'] == AVANCE and nulle['ligne_fiscale'] == AVANCE and nulle['montant_centimes'] == 0
    assert nulle['analytique'] == f'SCI {SOC} › (sans bien) › {AVANCE}'

    assert choix['nature'] == choix['ligne_fiscale'] == 'non déductible (choix du bailleur)'
    corps = _csv(monde)[1:]
    ligne_nulle = [l for l in corps if l[1] == 'depense' and l[4].startswith('Assurance commune')][0]
    assert ligne_nulle[3] == AVANCE and ligne_nulle[15] == AVANCE and ligne_nulle[6] == '0'
    assert ligne_nulle[16] == f'SCI {SOC} › (sans bien) › {AVANCE}'
    ligne_choix = [l for l in corps if l[1] == 'depense' and l[4].startswith('Distribution')][0]
    assert ligne_choix[3] == ligne_choix[15] == 'non déductible (choix du bailleur)'

    assert sum(int(l[6]) for l in corps if l[5] == 'sortant') == SORTIES + 100000 + 4242

def test_a2_un_honoraire_verse_en_janvier_pour_decembre_est_deduit_et_montre_dans_l_annee_fiscale(monde):
    from services.ecritures_controle import lire_ecritures, sous_totaux
    from db.core import get_db_context
    with get_db_context() as conn:
        en_2026 = {l['cle']: l for l in lire_ecritures(conn, SOC, 2026)['lignes']}
        en_2027 = {l['cle']: l for l in lire_ecritures(conn, SOC, 2027)['lignes']}
        total_2026 = sous_totaux(list(en_2026.values()))['total']

    info = en_2026['honoraires:E1-V4']
    assert info['sens'] == 'information' and info['montant_centimes'] == 0 and info['deductible_centimes'] == 7777
    assert info['ligne_fiscale'] and 'déduits en 2026' in info['libelle'] and '05/01/2027' in info['libelle']
    assert total_2026['sorties'] == SORTIES

    sortie = en_2027['honoraires:E1-V4']
    assert sortie['sens'] == 'sortant' and sortie['montant_centimes'] == 7777
    assert '2026' in sortie['ligne_fiscale'] and 'année fiscale' in sortie['ligne_fiscale']
    assert en_2027['honoraires:E1-V3']['sens'] == 'sortant' and 'année fiscale' not in en_2027['honoraires:E1-V3']['ligne_fiscale']
    assert 'honoraires:E1-V1' not in en_2027

    csv_2026 = _csv(monde)[1:]
    assert any(l[1] == 'honoraires_gestionnaire_deductibles' and 'E1-V4' in l[4] and l[14] == '7777' for l in csv_2026)

def test_a4_ma_un_justificatif_de_loyer_archive_n_est_pas_montre(monde):
    _fichier(monde['uploads'], 'flux/archive.pdf')
    _inserer(monde['db'], 'documents_flux', id_transaction='E1-F1', nom_fichier='ancien-avis.pdf',
             chemin_fichier='archive.pdf', archive=1)
    page = _page(monde)
    assert 'ancien-avis.pdf' not in page
    assert len(_pieces_de(_lignes(page)['loyer:E1-F1'])) == 2

def test_a4_mf_un_justificatif_de_loyer_dont_le_fichier_est_absent_est_indisponible(monde):
    _inserer(monde['db'], 'documents_flux', id_transaction='E1-F1', nom_fichier='perdu.pdf', chemin_fichier='perdu.pdf')
    id_perdu = _sql(monde['db'], "SELECT id_document FROM documents_flux WHERE nom_fichier = 'perdu.pdf'")[0]['id_document']
    ligne = _lignes(_page(monde))['loyer:E1-F1']
    zone = ligne.split('data-testid="ecriture-pieces"')[1].split('</td>')[0]
    assert f'data-piece-indisponible="flux:{id_perdu}"' in zone
    assert f'data-piece="flux:{id_perdu}"' not in zone and f'/flux/document/{id_perdu}' not in zone
    assert len(_pieces_de(ligne)) == 2

def test_a4_mh_des_documents_de_travaux_archives_ne_sont_pas_montres(monde):
    _fichier(monde['uploads'], 'travaux/t1b.pdf')
    _fichier(monde['uploads'], 'travaux/t1c.pdf')

    _piece(monde['db'], 'E1-DOC-T1-ARCH', 'travaux', 'E1-T1', 'travaux/t1b.pdf', 'archive-seule.pdf',
           type_document='facture_travaux', archive=1)
    _piece(monde['db'], 'E1-DOC-T1-STAT', 'travaux', 'E1-T1', 'travaux/t1c.pdf', 'statut-seul.pdf',
           type_document='facture_travaux', statut='Archivé', archive=0)
    ligne = _lignes(_page(monde))['travaux:E1-T1']
    assert _pieces_de(ligne) == {'document:E1-DOC-T1'}
    assert 'E1-DOC-T1-ARCH' not in ligne and 'E1-DOC-T1-STAT' not in ligne

def test_a4_mg_une_piece_principale_qui_est_aussi_une_piece_deposee_n_apparait_qu_une_fois(monde):
    _sql(monde['db'], "UPDATE depenses SET id_document_principal = 'PJ-D1' WHERE id_depense = 'E1-D1'")
    ligne = _lignes(_page(monde))['depense:E1-D1']
    assert _pieces_de(ligne) == {'piece:PJ-D1', 'piece:PJ-L1'}
    assert ligne.count('data-apercu-piece=') == 2
