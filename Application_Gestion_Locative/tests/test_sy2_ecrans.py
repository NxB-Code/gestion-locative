# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import hashlib
import html
import re
import sqlite3
from pathlib import Path

import pytest

from db import copro_controle as cc
from helpers import montant_fr

RACINE = Path(__file__).resolve().parent.parent
NBSP = ' '
SOC = 'SOC-SY2'

def ouvrir(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def empreinte_table(c, nom):
    """Documentation retirée de la version publique."""
    lignes = sorted(repr(tuple(r)) for r in c.execute(f'SELECT * FROM "{nom}"'))
    return hashlib.sha256('\n'.join(lignes).encode('utf-8')).hexdigest()

def tables(db, module):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    try:
        noms = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' "
                                        "ESCAPE '\\' ORDER BY name").fetchall()]
        sortie = {}
        for n in noms:
            if n.startswith('copro_') != module:
                continue
            try:
                nombre = c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
                sortie[n] = nombre if module else (nombre, empreinte_table(c, n))
            except sqlite3.DatabaseError:
                sortie[n] = None
        return sortie
    finally:
        c.close()

def amorce(db):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) VALUES (?, 'SCI Test SY2', 'IR', 0, '123456789')", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) VALUES ('BIEN-SY2', ?, '3 rue du Parc', 'Loué', 45.0, 0)", (SOC,))
    c.execute("INSERT INTO syndics (id_syndic, nom) VALUES ('SYN-1', 'Syndicex Test')")
    c.execute("INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier) VALUES ('DOC-1', 'syndic', 'SYN-1', 'Appel de fonds', 'appel.pdf')")
    for ident, libelle, montant, sens in (('RB-1', 'PRLV SYNDICEX TEST', -50_000, 'credit'), ('RB-2', 'VIR LOCATAIRE', 70_000, 'debit')):
        c.execute("INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) VALUES (?, '2025-02-03', ?, ?, ?, ?)",
                  (ident, libelle, montant, sens, SOC))
    c.commit()
    c.close()

def semer(db):
    """Documentation retirée de la version publique."""
    amorce(db)
    c = ouvrir(db)
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence du Parc', adresse='3 rue du Parc', id_syndic='SYN-1', id_societe=SOC)
    ids['lot'] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='12', designation='Appartement', id_bien='BIEN-SY2')
    ids['cle'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    cc.definir_tantiemes(c, ids['lot'], ids['cle'], 100)
    ids['exo'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4,
                                   fonds_travaux_annuel_centimes=120_000)
    cc.definir_budget_ligne(c, ids['exo'], ids['cle'], 1_000_000)
    ids['travaux'] = cc.creer_travaux(c, id_copro=ids['copro'], date_ag='2025-03-01', objet='Ravalement',
                                      montant_vote_centimes=1_000_003, id_cle=ids['cle'])
    cc.definir_echeance(c, ids['travaux'], 1, '2025-04-01', 1, 3)
    for rang, exig, budget, ft in ((1, '2025-01-01', 25_500, 3_000), (2, '2025-04-01', 25_000, 3_000 + 123_456)):
        a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=ids['exo'], rang=rang, date_exigibilite=exig,
                           total_annonce_centimes=budget + ft, id_document='DOC-1' if rang == 1 else None)
        cc.creer_appel_ligne(c, id_appel=a, nature='budget', id_cle=ids['cle'], libelle='Provision', montant_centimes=budget)
        cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', libelle='Fonds de travaux', montant_centimes=ft)
        ids[f'appel{rang}'] = a
    c.commit()
    c.close()
    return ids

@pytest.fixture
def base(app_test, db_test):
    return app_test, db_test, semer(db_test)

@pytest.fixture
def vide(app_test, db_test):
    return app_test, db_test

def texte_cellule(fragment):
    """Documentation retirée de la version publique."""
    sans_balises = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r'\s+', ' ', html.unescape(sans_balises).replace(NBSP, ' ')).strip()

def cellule(page, testid):
    trouve = re.search(r'<td\b[^>]*data-testid="%s"[^>]*>(.*?)</td>' % re.escape(testid), page, re.S)
    assert trouve, f'cellule {testid} introuvable'
    return trouve.group(1)

def corps(reponse):
    return reponse.get_data(as_text=True)

def test_get_base_vide_synthese_et_404_des_ressources_absentes(vide):
    client, _ = vide
    r = client.get('/copro/')
    assert r.status_code == 200
    assert 'data-testid="synthese-vide"' in corps(r) and 'Nouvelle copropriété' in corps(r)
    for url in ('/copro/999', '/copro/lot/999', '/copro/lot/999?exercice=tous', '/copro/lot/abc',
                '/copro/lot/999/modifier', '/copro/lot/999/modifier'):
        assert client.get(url).status_code == 404, url

def test_get_base_remplie_chaque_page_repond_200(base):
    client, _, ids = base
    urls = ['/copro/', f"/copro/{ids['copro']}", f"/copro/lot/{ids['lot']}", f"/copro/lot/{ids['lot']}?exercice={ids['exo']}",
            f"/copro/lot/{ids['lot']}?exercice=tous", f"/copro/lot/{ids['lot']}?exercice=abc", f"/copro/lot/{ids['lot']}?exercice=99999"]
    urls += [f"/copro/{e}/{ids[k]}/modifier" for e, k in (('copropriete', 'copro'), ('lot', 'lot'), ('cle', 'cle'), ('exercice', 'exo'),
                                                          ('travaux', 'travaux'), ('appel', 'appel1'))]
    for url in urls:
        r = client.get(url)
        assert r.status_code == 200, url
        assert 'data-testid="copro-erreur"' not in corps(r)

def test_get_copropriete_sans_lot_et_lot_sans_appel_repondent_200(vide):
    client, db = vide
    amorce(db)
    c = ouvrir(db)
    copro = cc.creer_copropriete(c, nom='Vide')
    lot = cc.creer_lot(c, id_copro=copro, numero_lot='1')
    c.commit()
    c.close()
    assert 'aucun lot saisi' not in corps(client.get('/copro/'))
    r = client.get(f'/copro/lot/{lot}')
    assert r.status_code == 200 and 'data-testid="appels-vides"' in corps(r)
    assert client.get(f'/copro/{copro}').status_code == 200
    c = ouvrir(db)
    cc.supprimer_lot(c, lot)
    c.commit()
    c.close()
    assert 'aucun lot saisi' in corps(client.get('/copro/'))

def test_get_synthese_une_ligne_par_lot_avec_pastille_ecart(base):
    client, _, ids = base
    page = corps(client.get('/copro/'))
    assert f'data-testid="ligne-lot-{ids["lot"]}"' in page
    statut = cellule(page, f'statut-lot-{ids["lot"]}')
    assert 'data-statut="ECART"' in statut and texte_cellule(statut) == 'Écart'
    assert 'class="table table-hover align-middle mb-0 sortable"' in page
    assert len(re.findall(r'<th data-col="\d+"', page)) >= 10

def test_get_la_page_controle_propose_les_debits_bancaires_et_pas_les_credits(base):
    client, _, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    options = re.findall(r'<option value="(RB-[^"]+)"', page)
    assert options == ['RB-1']
    assert 'data-montant="500,00"' in page

def poster(client, db, url, data, temoin, attendu=1):
    """Documentation retirée de la version publique."""
    hors_avant, mod_avant = tables(db, False), tables(db, True)
    r = client.post(url, data=data)
    assert r.status_code == 302, (url, corps(r)[:400])
    hors_apres, mod_apres = tables(db, False), tables(db, True)
    assert hors_apres == hors_avant, [k for k in hors_avant if hors_avant[k] != hors_apres.get(k)]
    assert mod_apres[temoin] - mod_avant[temoin] == attendu, (url, temoin)
    return r

def test_post_creation_de_chaque_objet_temoin_d_ecriture(vide):
    client, db = vide
    amorce(db)
    assert tables(db, False)['biens'][0] == 1 and tables(db, False)['releve_bancaire'][0] == 2
    r = poster(client, db, '/copro/creer/copropriete', {'nom': 'Résidence B', 'adresse': '1 rue X', 'id_syndic': 'SYN-1',
                                                         'id_societe': SOC, 'mois_debut_exercice': '1'}, 'copro_coproprietes')
    id_copro = int(r.headers['Location'].rstrip('/').split('/')[-1])
    poster(client, db, '/copro/creer/lot', {'id_copro': id_copro, 'numero_lot': '7', 'designation': 'Cave', 'id_bien': 'BIEN-SY2'}, 'copro_lots')
    c = ouvrir(db)
    id_lot = c.execute("SELECT id_lot FROM copro_lots").fetchone()[0]
    c.close()
    poster(client, db, '/copro/creer/cle', {'id_copro': id_copro, 'libelle': 'Générale', 'type': 'generale', 'total_tantiemes': '1000'}, 'copro_cles')
    c = ouvrir(db)
    id_cle = c.execute("SELECT id_cle FROM copro_cles").fetchone()[0]
    c.close()
    poster(client, db, f'/copro/{id_copro}/tantiemes', {f't_{id_lot}_{id_cle}': '0'}, 'copro_tantiemes')
    c = ouvrir(db)
    assert c.execute("SELECT tantiemes FROM copro_tantiemes").fetchone()[0] == 0
    c.close()
    poster(client, db, '/copro/creer/exercice', {'id_copro': id_copro, 'date_debut': '2025-01-01', 'date_fin': '2025-12-31',
                                                  'statut_budget': 'vote', 'nb_appels': '4',
                                                  'fonds_travaux_annuel_centimes': '1 200,00', 'comptes_approuves': ''}, 'copro_exercices')
    c = ouvrir(db)
    id_exo = c.execute("SELECT id_exercice FROM copro_exercices").fetchone()[0]
    assert c.execute("SELECT fonds_travaux_annuel_centimes, comptes_approuves FROM copro_exercices").fetchone()[:] == (120_000, None)
    c.close()
    poster(client, db, f'/copro/exercice/{id_exo}/budget', {f'vote_{id_cle}': '10 000,00', f'reel_{id_cle}': '', f'produits_{id_cle}': ''},
           'copro_budget_lignes')
    c = ouvrir(db)
    assert c.execute("SELECT montant_vote_centimes FROM copro_budget_lignes").fetchone()[0] == 1_000_000
    c.close()
    poster(client, db, '/copro/creer/travaux', {'id_copro': id_copro, 'date_ag': '2025-03-01', 'numero_resolution': '12',
                                                 'objet': 'Toiture', 'montant_vote_centimes': '30 000,00', 'id_cle': id_cle}, 'copro_travaux')
    c = ouvrir(db)
    id_tr = c.execute("SELECT id_travaux FROM copro_travaux").fetchone()[0]
    c.close()
    poster(client, db, f'/copro/travaux/{id_tr}/echeance', {'rang': '1', 'date_exigibilite': '2025-04-01', 'fraction': '1/3'},
           'copro_travaux_echeances')
    r = poster(client, db, '/copro/creer/appel', {'id_lot': id_lot, 'id_exercice': id_exo, 'rang': '1', 'date_exigibilite': '2025-01-01',
                                                   'total_annonce_centimes': '250,00', 'retour_exercice': id_exo}, 'copro_appels')
    assert r.headers['Location'].endswith(f'/copro/lot/{id_lot}?exercice={id_exo}')
    c = ouvrir(db)
    id_appel = c.execute("SELECT id_appel FROM copro_appels").fetchone()[0]
    c.close()
    poster(client, db, '/copro/creer/appel_ligne', {'id_appel': id_appel, 'nature': 'budget', 'id_cle': id_cle,
                                                     'montant_centimes': '250,00', 'retour_exercice': id_exo}, 'copro_appel_lignes')
    poster(client, db, '/copro/creer/paiement', {'id_lot': id_lot, 'date_paiement': '2025-02-03', 'montant_centimes': '500,00',
                                                  'id_releve_bancaire': 'RB-1'}, 'copro_paiements')
    poster(client, db, '/copro/creer/releve', {'id_lot': id_lot, 'date_arrete': '2025-03-01', 'solde_annonce_centimes': '-250,00',
                                                'id_document': 'DOC-1'}, 'copro_releves')
    poster(client, db, '/copro/piece/lier', {'objet': 'copro', 'id_objet': id_copro, 'role': 'reglement', 'id_document': 'DOC-1'},
           'copro_pieces')
    poster(client, db, f'/copro/copropriete/{id_copro}/modifier', {'nom': 'Résidence B (modifiée)', 'adresse': '1 rue X',
                                                                    'mois_debut_exercice': '1'}, 'copro_coproprietes', 0)
    c = ouvrir(db)
    assert c.execute("SELECT nom FROM copro_coproprietes").fetchone()[0] == 'Résidence B (modifiée)'
    c.close()

    avant = (tables(db, False), tables(db, True))
    for url in ('/copro/', f'/copro/{id_copro}', f'/copro/lot/{id_lot}'):
        assert client.get(url).status_code == 200
    assert (tables(db, False), tables(db, True)) == avant

    poster(client, db, f'/copro/piece/delier', {'objet': 'copro', 'id_objet': id_copro, 'role': 'reglement', 'id_document': 'DOC-1'},
           'copro_pieces', -1)
    poster(client, db, f'/copro/paiement/{1}/supprimer', {}, 'copro_paiements', -1)
    poster(client, db, f'/copro/travaux/{id_tr}/echeance/1/supprimer', {}, 'copro_travaux_echeances', -1)
    poster(client, db, f'/copro/appel/{id_appel}/supprimer', {}, 'copro_appels', -1)
    poster(client, db, f'/copro/copropriete/{id_copro}/supprimer', {}, 'copro_coproprietes', -1)
    assert set(tables(db, True).values()) == {0}

def test_post_modification_et_suppression_d_un_lot_et_d_une_cle_inutilisee(base):
    client, db, ids = base
    poster(client, db, f"/copro/lot/{ids['lot']}/modifier",
           {'numero_lot': '12', 'designation': 'Appartement T3', 'id_bien': 'BIEN-SY2', 'date_fin_propriete': '2025-06-30'},
           'copro_lots', 0)
    c = ouvrir(db)
    assert c.execute("SELECT designation, date_fin_propriete FROM copro_lots").fetchone()[:] == ('Appartement T3', '2025-06-30')
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert 'data-code="imputation_mutation"' in page

def _refus_cas():
    return [
        ('copropriete_sans_nom', lambda i: ('/copro/creer/copropriete', {'nom': ' ', 'adresse': 'ZZ-sentinelle'}), 'à renseigner', 'ZZ-sentinelle'),
        ('copropriete_syndic_inconnu', lambda i: ('/copro/creer/copropriete', {'nom': 'X', 'id_syndic': 'SYN-INCONNU'}), 'introuvable', None),
        ('lot_en_double', lambda i: ('/copro/creer/lot', {'id_copro': i['copro'], 'numero_lot': '12', 'designation': 'ZZ-sentinelle'}), 'existe déjà', 'ZZ-sentinelle'),
        ('lot_date_invalide', lambda i: ('/copro/creer/lot', {'id_copro': i['copro'], 'numero_lot': '99', 'date_debut_propriete': '2025-02-30'}), 'inexistante', None),
        ('cle_total_zero', lambda i: ('/copro/creer/cle', {'id_copro': i['copro'], 'libelle': 'ZZ-sentinelle', 'type': 'generale', 'total_tantiemes': '0'}), 'strictement positif', 'ZZ-sentinelle'),
        ('cle_total_negatif', lambda i: ('/copro/creer/cle', {'id_copro': i['copro'], 'libelle': 'Y', 'type': 'generale', 'total_tantiemes': '-3'}), 'strictement positif', None),
        ('tantieme_vide', lambda i: (f"/copro/{i['copro']}/tantiemes", {f"t_{i['lot']}_{i['cle']}": ''}), 'Saisie explicite', None),
        ('tantiemes_superieurs_au_total', lambda i: (f"/copro/{i['copro']}/tantiemes", {f"t_{i['lot']}_{i['cle']}": '1001'}), 'supérieurs au total', None),
        ('tantieme_negatif', lambda i: (f"/copro/{i['copro']}/tantiemes", {f"t_{i['lot']}_{i['cle']}": '-1'}), 'minimum', None),
        ('exercice_chevauche', lambda i: ('/copro/creer/exercice', {'id_copro': i['copro'], 'date_debut': '2025-06-01', 'date_fin': '2026-05-31', 'statut_budget': 'vote'}), 'chevauche', None),
        ('exercice_date_inexistante', lambda i: ('/copro/creer/exercice', {'id_copro': i['copro'], 'date_debut': '2026-02-30', 'date_fin': '2026-12-31', 'statut_budget': 'vote'}), 'inexistante', None),
        ('exercice_fin_avant_debut', lambda i: ('/copro/creer/exercice', {'id_copro': i['copro'], 'date_debut': '2026-12-31', 'date_fin': '2026-01-01', 'statut_budget': 'vote'}), 'précède', None),
        ('exercice_montant_illisible', lambda i: ('/copro/creer/exercice', {'id_copro': i['copro'], 'date_debut': '2026-01-01', 'date_fin': '2026-12-31', 'statut_budget': 'vote', 'fonds_travaux_annuel_centimes': 'beaucoup'}), 'illisible', None),
        ('budget_negatif', lambda i: (f"/copro/exercice/{i['exo']}/budget", {f"vote_{i['cle']}": '-5,00'}), 'minimum', None),
        ('budget_illisible', lambda i: (f"/copro/exercice/{i['exo']}/budget", {f"vote_{i['cle']}": 'abc'}), 'illisible', None),
        ('budget_reel_sans_vote', lambda i: (f"/copro/exercice/{i['exo']}/budget", {f"vote_{i['cle']}": '', f"reel_{i['cle']}": '10,00'}), 'à renseigner', None),
        ('travaux_montant_nul', lambda i: ('/copro/creer/travaux', {'id_copro': i['copro'], 'date_ag': '2025-03-01', 'objet': 'ZZ-sentinelle', 'montant_vote_centimes': '0', 'id_cle': i['cle']}), 'strictement positif', 'ZZ-sentinelle'),
        ('echeance_fraction_illisible', lambda i: (f"/copro/travaux/{i['travaux']}/echeance", {'rang': '2', 'date_exigibilite': '2025-07-01', 'fraction': 'un tiers'}), 'Fraction illisible', None),
        ('echeance_somme_superieure_a_1', lambda i: (f"/copro/travaux/{i['travaux']}/echeance", {'rang': '2', 'date_exigibilite': '2025-07-01', 'fraction': '4/3'}), 'dépasserait 1', None),
        ('appel_rang_hors_exercice', lambda i: ('/copro/creer/appel', {'id_lot': i['lot'], 'id_exercice': i['exo'], 'rang': '5', 'date_exigibilite': '2025-10-01', 'total_annonce_centimes': '1,00'}), 'ne prévoit que', None),
        ('appel_date_invalide', lambda i: ('/copro/creer/appel', {'id_lot': i['lot'], 'date_exigibilite': '2025-13-01', 'total_annonce_centimes': '1,00', 'notes': 'ZZ-sentinelle'}), 'inexistante', 'ZZ-sentinelle'),
        ('appel_document_inconnu', lambda i: ('/copro/creer/appel', {'id_lot': i['lot'], 'date_exigibilite': '2025-10-01', 'total_annonce_centimes': '1,00', 'id_document': 'DOC-INCONNU'}), 'introuvable', None),
        ('ligne_budget_sans_cle', lambda i: ('/copro/creer/appel_ligne', {'id_appel': i['appel1'], 'nature': 'budget', 'montant_centimes': '1,00'}), 'doit porter sa clé', None),
        ('paiement_negatif', lambda i: ('/copro/creer/paiement', {'id_lot': i['lot'], 'date_paiement': '2025-02-03', 'montant_centimes': '-5,00'}), 'strictement positif', None),
        ('paiement_sur_un_credit', lambda i: ('/copro/creer/paiement', {'id_lot': i['lot'], 'date_paiement': '2025-02-03', 'montant_centimes': '700,00', 'id_releve_bancaire': 'RB-2'}), 'Seul un débit', None),
        ('releve_date_invalide', lambda i: ('/copro/creer/releve', {'id_lot': i['lot'], 'date_arrete': '31/12/2025', 'solde_annonce_centimes': '0'}), 'invalide', None),
        ('piece_document_inconnu', lambda i: ('/copro/piece/lier', {'objet': 'copro', 'id_objet': i['copro'], 'role': 'reglement', 'id_document': 'DOC-INCONNU'}), 'introuvable', None),
        ('piece_sans_document', lambda i: ('/copro/piece/lier', {'objet': 'copro', 'id_objet': i['copro'], 'role': 'reglement', 'id_document': ''}), 'à renseigner', None),
        ('cle_encore_utilisee', lambda i: (f"/copro/cle/{i['cle']}/supprimer", {}), 'encore utilisée', None),
        ('exercice_avec_appels', lambda i: (f"/copro/exercice/{i['exo']}/supprimer", {}), 'porte des appels', None),
        ('travaux_repris_par_une_ligne', lambda i: (f"/copro/travaux/{i['travaux']}/supprimer", {}), None, None),
    ]

@pytest.mark.parametrize('nom,fabrique,fragment,sentinelle', [c for c in _refus_cas() if c[2]], ids=[c[0] for c in _refus_cas() if c[2]])
def test_refus_message_francais_formulaire_rempli_et_aucune_ecriture(base, nom, fabrique, fragment, sentinelle):
    client, db, ids = base
    url, data = fabrique(ids)
    avant = (tables(db, False), tables(db, True))
    r = client.post(url, data=data)
    assert r.status_code == 422, (nom, r.status_code)
    page = corps(r)
    m = re.search(r'data-testid="copro-erreur">(.*?)</div>', page, re.S)
    assert m and fragment in m.group(1), (nom, m and m.group(1))
    assert (tables(db, False), tables(db, True)) == avant
    if sentinelle:
        assert f'value="{sentinelle}"' in page

def test_refus_parent_inexistant_404_et_entite_inconnue_404(base):
    client, db, ids = base
    avant = (tables(db, False), tables(db, True))
    assert client.post('/copro/creer/lot', data={'id_copro': '99999', 'numero_lot': '1'}).status_code == 404
    assert client.post('/copro/creer/lot', data={'id_copro': 'abc', 'numero_lot': '1'}).status_code == 404
    assert client.post('/copro/creer/inconnu', data={}).status_code == 404
    assert client.post('/copro/inconnu/1/supprimer', data={}).status_code == 404
    assert client.post('/copro/piece/lier', data={'objet': 'inconnu', 'id_objet': '1'}).status_code == 404
    assert (tables(db, False), tables(db, True)) == avant

def test_refus_meme_mouvement_bancaire_deux_fois(base):
    client, db, ids = base
    poster(client, db, '/copro/creer/paiement', {'id_lot': ids['lot'], 'date_paiement': '2025-02-03', 'montant_centimes': '500,00',
                                                  'id_releve_bancaire': 'RB-1'}, 'copro_paiements')
    avant = (tables(db, False), tables(db, True))
    r = client.post('/copro/creer/paiement', data={'id_lot': ids['lot'], 'date_paiement': '2025-02-04', 'montant_centimes': '500,00',
                                                    'id_releve_bancaire': 'RB-1'})
    assert r.status_code == 422 and 'déjà utilisé' in corps(r)
    assert (tables(db, False), tables(db, True)) == avant

    assert re.findall(r'<option value="(RB-[^"]+)"', corps(client.get(f"/copro/lot/{ids['lot']}"))) == []

def test_refus_le_refus_d_une_grille_ne_laisse_aucune_ecriture_partielle(base):
    """Documentation retirée de la version publique."""
    client, db, ids = base
    c = ouvrir(db)
    lot2 = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='13')
    c.commit()
    c.close()
    avant = tables(db, True)
    r = client.post(f"/copro/{ids['copro']}/tantiemes", data={f"t_{ids['lot']}_{ids['cle']}": '450', f"t_{lot2}_{ids['cle']}": '600'})
    assert r.status_code == 422 and 'dépasseraient' in corps(r)
    assert tables(db, True) == avant
    c = ouvrir(db)
    assert c.execute("SELECT tantiemes FROM copro_tantiemes WHERE id_lot = ?", (ids['lot'],)).fetchone()[0] == 100
    c.close()

def test_tantiemes_la_grille_impose_une_saisie_explicite_pour_chaque_case(base):
    client, db, ids = base
    c = ouvrir(db)
    lot2 = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='13')
    c.commit()
    c.close()
    avant = tables(db, True)
    r = client.post(f"/copro/{ids['copro']}/tantiemes", data={f"t_{ids['lot']}_{ids['cle']}": '100'})
    assert r.status_code == 422 and 'Saisie explicite' in corps(r) and 'lot 13' in corps(r)
    assert tables(db, True) == avant
    poster(client, db, f"/copro/{ids['copro']}/tantiemes", {f"t_{ids['lot']}_{ids['cle']}": '100', f"t_{lot2}_{ids['cle']}": '0'},
           'copro_tantiemes')

def test_tantiemes_echange_de_valeurs_entre_deux_lots_accepte(base):
    """Documentation retirée de la version publique."""
    client, db, ids = base
    c = ouvrir(db)
    lot2 = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='13')
    cc.definir_tantiemes(c, lot2, ids['cle'], 900)
    c.commit()
    c.close()
    poster(client, db, f"/copro/{ids['copro']}/tantiemes", {f"t_{ids['lot']}_{ids['cle']}": '900', f"t_{lot2}_{ids['cle']}": '100'},
           'copro_tantiemes', 0)
    c = ouvrir(db)
    assert dict(c.execute("SELECT id_lot, tantiemes FROM copro_tantiemes").fetchall()) == {ids['lot']: 900, lot2: 100}
    c.close()

def test_cellule_ecart_provisionnel_et_definitif_rendus_dans_la_cellule_de_leur_ligne(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    prov, defi = cellule(page, f"ecart-appel-{ids['appel1']}"), cellule(page, f"ecart-appel-{ids['appel2']}")

    assert 'sy-ecart-provisionnel' in prov and 'sy-ecart-definitif' not in prov
    assert 'data-nature="provisionnel"' in prov
    assert texte_cellule(prov) == f'+5,00 € {cc.MENTION_PROVISIONNEL}'

    assert 'sy-ecart-definitif' in defi and 'sy-ecart-provisionnel' not in defi
    assert 'data-nature="definitif"' in defi
    assert texte_cellule(defi) == '+1 234,56 €'
    assert cc.MENTION_PROVISIONNEL not in texte_cellule(defi)

    for rang, cle in (('appel1', 'ECART'), ('appel2', 'ECART')):
        assert f'data-statut="{cle}"' in cellule(page, f"statut-appel-{ids[rang]}")

    source = (RACINE / 'templates' / 'copro' / 'controle.html').read_text(encoding='utf-8')

    lignes_appels = source.split('data-testid="bloc-appels"')[1].split('data-testid="bloc-regularisation-')[0]
    assert cc.MENTION_PROVISIONNEL not in source and 'régularisation' not in lignes_appels
    assert 'sy-ecart-provisionnel' not in source and 'sy-ecart-definitif' not in lignes_appels
    assert "sy-ecart-{{ 'arrondi' if arrondi else (a.nature_ecart or 'provisionnel') }}" in lignes_appels
    assert "{% set arrondi = a.statut == 'ARRONDI' or (a.statut == 'A_VERIFIER' and a.decision == 'ARRONDI') %}" in lignes_appels

def test_cellule_reçu_attendu_au_centime_et_methode(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert texte_cellule(cellule(page, f"recu-appel-{ids['appel1']}")) == '285,00 €'
    assert texte_cellule(cellule(page, f"attendu-appel-{ids['appel1']}")) == '280,00 €'
    assert texte_cellule(cellule(page, f"recu-appel-{ids['appel2']}")) == '1 514,56 €'
    assert texte_cellule(cellule(page, f"attendu-appel-{ids['appel2']}")) == '280,00 €'

def test_cellule_ecart_aucun_ecart_sur_un_appel_conforme(base):
    client, db, ids = base
    c = ouvrir(db)
    a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=ids['exo'], rang=3, date_exigibilite='2025-07-01', total_annonce_centimes=28_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='budget', id_cle=ids['cle'], montant_centimes=25_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', montant_centimes=3_000)
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert texte_cellule(cellule(page, f'ecart-appel-{a}')) == '0,00 €'
    assert 'sy-ecart' not in cellule(page, f'ecart-appel-{a}')
    assert 'data-statut="CONFORME"' in cellule(page, f'statut-appel-{a}')

def test_constat_comptes_non_approuves_pour_un_exercice_clos_depuis_plus_de_six_mois(base):
    """Documentation retirée de la version publique."""
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    m = re.search(r'<li data-code="comptes_non_approuves">(.*?)</li>', page, re.S)
    assert m and texte_cellule(m.group(1)) == "Constat de date : comptes de l'exercice clos le 31/12/2025 non approuvés à ce jour."
    c = ouvrir(db)
    cc.modifier_exercice(c, ids['exo'], comptes_approuves=1)
    c.commit()
    c.close()
    assert 'comptes_non_approuves' not in corps(client.get(f"/copro/lot/{ids['lot']}"))

def test_bandeaux_f18_replie_et_bandeau_d_ecart_ouvert(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    aide = re.search(r'<details class="gl-aide[^"]*"([^>]*)>(.*?)</details>', page, re.S)
    assert aide and 'open' not in aide.group(1)
    assert 'Le contrôle porte sur l’application des tantièmes et des votes, pas sur l’opportunité d’une dépense approuvée en AG.' in aide.group(2)
    bandeau = re.search(r'<div class="sy-bandeau-ecart"[^>]*data-testid="bandeau-ecart">(.*?)</div>', page, re.S)
    assert bandeau and 'ecart_appel' in bandeau.group(1)
    assert 'À faire justifier' in bandeau.group(1)

def bloc_pieces_manquantes(page):
    return page[page.index('data-testid="bloc-pieces"'):page.index('data-testid="bloc-saisie"')]

def test_detail_par_cle_au_clic(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    debut = page.index('id="detail-appel-%d"' % ids['appel2'])
    detail = page[debut:page.index('</details>', debut)]
    assert 'Fonds de travaux' in detail and 'Provision' in detail
    assert texte_cellule(re.search(r'<td class="text-end sy-montant">[^<]*</td>', detail).group(0)) == '250,00 €'

def test_pieces_manquantes_listees_avec_leur_fondement_et_le_geste_pour_relier(base):
    client, db, ids = base
    zone = bloc_pieces_manquantes(corps(client.get(f"/copro/lot/{ids['lot']}")))
    manques = set(re.findall(r'data-testid="piece-(\w+)-(\d+)-(\w+)"', zone))
    assert ('copro', str(ids['copro']), 'reglement') in manques
    assert ('exercice', str(ids['exo']), 'pv_budget') in manques
    assert ('appel', str(ids['appel2']), 'avis') in manques
    assert ('appel', str(ids['appel1']), 'avis') not in manques
    assert ('travaux', str(ids['travaux']), 'pv_travaux') not in manques
    assert 'loi 65-557 art. 10 al. 3' in zone and 'name="id_document"' in zone

def test_piece_reliee_n_est_plus_manquante_puis_redevient_manquante_quand_elle_est_deliee(base):
    client, db, ids = base
    marque = 'piece-copro-%d-reglement' % ids['copro']
    assert marque in bloc_pieces_manquantes(corps(client.get(f"/copro/lot/{ids['lot']}")))
    donnees = {'objet': 'copro', 'id_objet': ids['copro'], 'role': 'reglement', 'id_document': 'DOC-1', 'retour_exercice': ids['exo']}
    r = poster(client, db, '/copro/piece/lier', donnees, 'copro_pieces')
    assert r.headers['Location'].endswith('/copro/%d' % ids['copro'])
    assert marque not in bloc_pieces_manquantes(corps(client.get(f"/copro/lot/{ids['lot']}")))
    poster(client, db, '/copro/piece/delier', donnees, 'copro_pieces', -1)
    assert marque in bloc_pieces_manquantes(corps(client.get(f"/copro/lot/{ids['lot']}")))

def _sans_centimes(centimes):
    euros = (abs(centimes) + 50) // 100
    return ('-' if centimes < 0 else '') + f'{euros:,}'.replace(',', NBSP) + NBSP + '€'

def _montant_de_cellule(page, testid):
    fragment = cellule(page, testid)
    m = re.search(r'<span class="sy-montant" data-val="(-?\d+)" title="([^"]*)">([^<]*)</span>', fragment)
    assert m, fragment
    return int(m.group(1)), m.group(2), m.group(3)

def test_synthese_montants_sans_centimes_et_title_exact(base):
    client, db, ids = base
    page = corps(client.get('/copro/'))
    exact_defini = 123_456
    exact_net = 500 + 123_456
    val, titre, texte = _montant_de_cellule(page, f"a-justifier-{ids['lot']}")
    assert val == exact_defini
    assert montant_fr(exact_defini) == f'1{NBSP}234,56{NBSP}€'
    assert titre == (f'1{NBSP}234,56{NBSP}€ — dont 1{NBSP}234,56{NBSP}€ en défaveur, 0,00{NBSP}€ en faveur de la SCI')
    assert texte == _sans_centimes(exact_defini) == f'1{NBSP}235{NBSP}€'
    assert ',' not in texte
    val, titre, texte = _montant_de_cellule(page, f"ecart-net-{ids['lot']}")
    assert (val, titre, texte) == (exact_net, montant_fr(exact_net), _sans_centimes(exact_net))
    assert texte == f'1{NBSP}240{NBSP}€' and titre == f'1{NBSP}239,56{NBSP}€'

    m = re.search(r'data-testid="tuile-a-justifier">.*?title="([^"]*)">([^<]*)</span>', page, re.S)
    assert m.group(1).startswith(montant_fr(exact_defini)) and m.group(2) == _sans_centimes(exact_defini)

def test_synthese_le_detail_des_appels_garde_ses_centimes(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert re.fullmatch(r'\d[\d ]*,\d{2} €', texte_cellule(cellule(page, f"recu-appel-{ids['appel2']}")))

def test_synthese_pastille_et_solde_incomplet_quand_un_appel_n_a_pas_de_base(base):
    client, db, ids = base
    c = ouvrir(db)
    c.execute("DELETE FROM copro_tantiemes")
    c.commit()
    c.close()
    page = corps(client.get('/copro/'))
    assert 'incomplet' in texte_cellule(cellule(page, f"solde-recalcule-{ids['lot']}"))
    assert 'data-statut="BASE_MANQUANTE"' in cellule(page, f"statut-lot-{ids['lot']}")

GABARITS = sorted((RACINE / 'templates' / 'copro').glob('*.html'))

def test_gabarits_aucune_couleur_en_dur_roles_gl_seulement():
    assert len(GABARITS) >= 7
    for g in GABARITS:
        texte = g.read_text(encoding='utf-8')
        zones = re.findall(r'<style\b[^>]*>(.*?)</style>', texte, re.S) + re.findall(r'style="([^"]*)"', texte)
        for zone in zones:
            assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(', zone), (g.name, zone[:80])
            for valeur in re.findall(r'(?:color|background(?:-color)?|border(?:-[a-z]+)?-color)\s*:\s*([^;}]+)', zone):
                assert valeur.strip().startswith('var(--gl-'), (g.name, valeur)

        assert not re.search(r'\b(?:bg|text)-(?:danger|success|warning|primary|info)\b', texte), g.name
    style = (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    assert 'var(--gl-attention)' in style and 'var(--gl-erreur)' in style

def test_gabarits_classes_provisionnel_et_definitif_lisent_les_bons_roles():
    style = (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    def regle(selecteur):
        m = re.search(r'(?:^|[\s,}])' + re.escape(selecteur) + r'\s*(?:,[^{]*)?\{([^}]*)\}', style) or \
            re.search(r'[^{}]*' + re.escape(selecteur) + r'[^{}]*\{([^}]*)\}', style)
        return m.group(1)
    assert 'var(--gl-attention)' in regle('.sy-ecart-provisionnel') and 'var(--gl-sur-attention)' in regle('.sy-ecart-provisionnel')
    assert 'var(--gl-erreur)' in regle('.sy-ecart-definitif') and 'var(--gl-sur-erreur)' in regle('.sy-ecart-definitif')

def test_csrf_chaque_formulaire_post_porte_le_jeton(base):
    client, db, ids = base
    total = 0
    for url in ('/copro/', f"/copro/{ids['copro']}", f"/copro/lot/{ids['lot']}", f"/copro/lot/{ids['lot']}/modifier",
                f"/copro/{'lot'}/{ids['lot']}/modifier", f"/copro/exercice/{ids['exo']}/modifier"):
        page = corps(client.get(url))
        for form in re.findall(r'<form\b[^>]*method="post"[^>]*>(.*?)</form>', page, re.S):
            total += 1
            assert re.search(r'<input type="hidden" name="csrf_token" value="[^"]+">', form), (url, form[:120])
    assert total >= 25

def test_csrf_actif_un_post_sans_jeton_est_refuse_et_avec_jeton_accepte(base):
    client, db, ids = base
    client.application.config['WTF_CSRF_ENABLED'] = True
    try:
        avant = (tables(db, False), tables(db, True))
        r = client.post('/copro/creer/copropriete', data={'nom': 'Sans jeton'})
        assert r.status_code == 400
        assert (tables(db, False), tables(db, True)) == avant
        page = corps(client.get('/copro/'))
        jeton = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        r = client.post('/copro/creer/copropriete', data={'nom': 'Avec jeton', 'csrf_token': jeton})
        assert r.status_code == 302
        assert tables(db, True)['copro_coproprietes'] == avant[1]['copro_coproprietes'] + 1
    finally:
        client.application.config['WTF_CSRF_ENABLED'] = False

MOTS_INTERDITS = re.compile(r"\b(erreur du syndic|indu|indus|illégal|illégale|illégaux|mise en demeure)\b", re.I)

def test_gabarits_vocabulaire_aucun_mot_interdit():
    for g in GABARITS + [RACINE / 'routes' / 'copro.py']:
        assert not MOTS_INTERDITS.search(g.read_text(encoding='utf-8')), g.name

def test_gabarits_vocabulaire_du_rendu(base):
    client, db, ids = base
    for url in ('/copro/', f"/copro/{ids['copro']}", f"/copro/lot/{ids['lot']}"):
        page = corps(client.get(url))
        zone = page[page.index('id="contenu-principal"'):]
        assert not MOTS_INTERDITS.search(re.sub(r'<[^>]+>', ' ', zone)), url

def test_navigation_entree_dans_banque_et_depenses_et_espace_finances():
    import navigation
    assert navigation.espace_endpoint('copro.synthese') == 'finances'
    assert navigation.espace_endpoint('copro.controle') == 'finances'
    finances = [g for g in navigation.GROUPES if g[0] == 'finances'][0]
    assert ('controle_syndic', 'Contrôle du syndic', 'copro.synthese') == finances[2][-1][:3]
    sous = dict(navigation.SOUS_GROUPES['finances'])
    assert 'controle_syndic' in sous['Banque et dépenses']

def test_navigation_le_lien_figure_dans_la_section_banque_et_depenses_de_l_espace_finances(base):
    client, db, ids = base
    page = corps(client.get('/espace/finances?vue=fonctions'))
    section = page[page.index('Banque et dépenses'):page.index('<h2>Comptabilité</h2>')]
    lien = re.search(r'<a href="(/copro/[^"]*)" data-navid="controle_syndic" data-navlabel="Contrôle du syndic">', section)
    assert lien
    assert client.get(lien.group(1)).status_code == 200

def test_fiche_syndic_porte_le_bouton_controler_les_appels(base):
    client, db, ids = base
    r = client.get('/syndics/SYN-1')
    assert r.status_code == 200
    assert re.search(r'<a class="btn btn-sm btn-outline-secondary me-2" href="/copro/">Contrôler les appels</a>', corps(r))
