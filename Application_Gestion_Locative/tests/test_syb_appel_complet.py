# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from pathlib import Path

import pytest

from db import copro_controle as cc
from tests import aides_html

RACINE = Path(__file__).resolve().parent.parent
SOC = 'SOC-SYB'
EXERCICE_DEBUT, EXERCICE_FIN = '2025-01-01', '2025-12-31'

def ouvrir(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def euros(centimes):
    signe, centimes = ('-' if centimes < 0 else ''), abs(centimes)
    return f"{signe}{centimes // 100},{centimes % 100:02d}"

def corps(reponse):
    return reponse.get_data(as_text=True)

def texte(page):
    """Documentation retirée de la version publique."""
    sans = re.sub(r"<[^>]+>", " ", page)
    return re.sub(r'\s+', ' ', html.unescape(sans).replace(' ', ' ').replace(' ', ' ')).strip()

def semer(db):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("INSERT INTO syndics (id_syndic, nom) VALUES ('SYN-B', 'Syndic Test')")
    for ident in ('DOC-1', 'DOC-2'):
        c.execute("INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier) "
                  "VALUES (?, 'syndic', 'SYN-B', 'Appel de fonds', ?)", (ident, ident + '.pdf'))
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence Tamarix', adresse='1 rue Tamarix', id_syndic='SYN-B')
    ids['cG'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    ids['cA'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Ascenseur', type='speciale', total_tantiemes=500)
    for nom, numero in (('lotA', '12'), ('lotB', '13')):
        ids[nom] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot=numero, designation='Appartement')
        cc.definir_tantiemes(c, ids[nom], ids['cG'], 100)
        cc.definir_tantiemes(c, ids[nom], ids['cA'], 50)
    ids['exo'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut=EXERCICE_DEBUT, date_fin=EXERCICE_FIN, nb_appels=4)

    cc.definir_budget_ligne(c, ids['exo'], ids['cG'], 1_000_020)
    cc.definir_budget_ligne(c, ids['exo'], ids['cA'], 400_000)
    ids['exo26'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31', nb_appels=4,
                                     fonds_travaux_annuel_centimes=120_000, id_cle_fonds_travaux=ids['cA'])
    ids['autre'] = cc.creer_copropriete(c, nom='Autre résidence')
    ids['autre_cle'] = cc.creer_cle(c, id_copro=ids['autre'], libelle='Autre clé', type='generale', total_tantiemes=100)
    ids['autre_exo'] = cc.creer_exercice(c, id_copro=ids['autre'], date_debut=EXERCICE_DEBUT, date_fin=EXERCICE_FIN, nb_appels=4)
    ids['autre_travaux'] = cc.creer_travaux(c, id_copro=ids['autre'], date_ag='2025-03-01', objet='Toiture',
                                            montant_vote_centimes=100_000, id_cle=ids['autre_cle'])
    c.commit()
    c.close()
    return ids

@pytest.fixture
def syb(app_test, db_test):
    return app_test, db_test, semer(db_test)

def compte(db, table, where='1=1', params=()):
    c = ouvrir(db)
    try:
        return c.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}", params).fetchone()[0]
    finally:
        c.close()

def lignes_en_base(db, id_appel):
    c = ouvrir(db)
    try:
        return [(r['nature'], r['id_cle'], r['montant_centimes'], r['libelle'])
                for r in c.execute("SELECT * FROM copro_appel_lignes WHERE id_appel = ? ORDER BY id_ligne", (id_appel,))]
    finally:
        c.close()

def dernier_appel(db):
    c = ouvrir(db)
    try:
        return c.execute("SELECT MAX(id_appel) FROM copro_appels").fetchone()[0]
    finally:
        c.close()

def creer_appel_en_base(db, ids, rang=1, lignes=(), total=None, exig='2025-01-01', id_lot=None, id_document=None):
    c = ouvrir(db)
    a = cc.creer_appel(c, id_lot=id_lot or ids['lotA'], id_exercice=ids['exo'], rang=rang, date_exigibilite=exig,
                       total_annonce_centimes=total if total is not None else sum(m for _n, _k, m, _l in lignes),
                       id_document=id_document)
    for nature, id_cle, montant, libelle in lignes:
        cc.creer_appel_ligne(c, id_appel=a, nature=nature, id_cle=id_cle, libelle=libelle, montant_centimes=montant)
    c.commit()
    c.close()
    return a

def url_nouveau(ids, lot='lotA', exercice='exo'):
    return f"/copro/lot/{ids[lot]}/appel/nouveau?exercice={ids[exercice]}"

def saisie(ids, rang, exig, g=None, a=None, total=None, exercice='exo', **plus):
    """Documentation retirée de la version publique."""
    somme = (g or 0) + (a or 0)
    d = {'id_exercice': str(ids[exercice]), 'rang': str(rang), 'date_exigibilite': exig,
         'total_annonce_centimes': euros(somme if total is None else total)}
    if g is not None:
        d[f"cle_{ids['cG']}"] = euros(g)
    if a is not None:
        d[f"cle_{ids['cA']}"] = euros(a)
    d.update(plus)
    return d

APPELS_MESURE = (
    (1, '2025-01-01', 25_001, 10_000),
    (2, '2025-04-01', 25_001 + 300, 10_000),
    (3, '2025-07-01', 25_001 + 10_000, None),
    (4, '2025-10-01', 25_000, 10_000),
)

def saisir_par_ecrans_actuels(client, db, ids, lot):
    for rang, exig, g, a in APPELS_MESURE:
        r = client.post('/copro/creer/appel', data={
            'id_lot': str(ids[lot]), 'id_exercice': str(ids['exo']), 'rang': str(rang), 'date_exigibilite': exig,
            'total_annonce_centimes': euros(g + (a or 0))})
        assert r.status_code == 302, corps(r)[:300]
        id_appel = dernier_appel(db)
        for cle, libelle, montant in ((ids['cG'], 'Générale', g), (ids['cA'], 'Ascenseur', a)):
            if montant is None:
                continue
            r = client.post('/copro/creer/appel_ligne', data={
                'id_appel': str(id_appel), 'nature': 'budget', 'id_cle': str(cle), 'libelle': libelle,
                'montant_centimes': euros(montant)})
            assert r.status_code == 302, corps(r)[:300]

def saisir_par_grille(client, ids, lot):
    for rang, exig, g, a in APPELS_MESURE:
        r = client.post(url_nouveau(ids, lot), data=saisie(ids, rang, exig, g=g, a=a))
        assert r.status_code == 302, corps(r)[:300]

def resume_controle(db, id_lot):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    try:
        res = cc.controler_lot_sql(c, id_lot, date_ref='2026-12-31')
    finally:
        c.close()
    sortie = {}
    for a in res['appels']:
        detail = sorted(((l['libelle'], l['kind'], l['recu_centimes'], l['attendu_centimes'], l['ecart_centimes'], l['statut'])
                         for l in a['lignes']), key=lambda t: str(t[:2]))
        sortie[a['rang']] = (a['statut'], a['ecart_centimes'], detail)
    return sortie

def statuts_ecran(client, db, ids, id_lot):
    """Documentation retirée de la version publique."""
    page = corps(client.get(f"/copro/lot/{id_lot}?exercice={ids['exo']}"))
    c = ouvrir(db)
    try:
        appels = c.execute("SELECT id_appel, rang FROM copro_appels WHERE id_lot = ? ORDER BY rang", (id_lot,)).fetchall()
    finally:
        c.close()
    sortie = []
    for a in appels:
        m = re.search(r'<td\b[^>]*data-testid="statut-appel-%d"[^>]*>(.*?)</td>' % a['id_appel'], page, re.S)
        assert m, f"statut de l'appel {a['id_appel']} introuvable"
        sortie.append((a['rang'], texte(m.group(1))))
    return sortie

def test_parite_grille_et_ecrans_actuels_meme_controle(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    saisir_par_ecrans_actuels(client, db, ids, 'lotA')
    saisir_par_grille(client, ids, 'lotB')
    a, b = resume_controle(db, ids['lotA']), resume_controle(db, ids['lotB'])
    assert sorted(a) == sorted(b) == [1, 2, 3, 4]
    assert a == b

    assert a[2][0] == cc.ECART and a[2][1] not in (0, None)
    assert a[1][0] != cc.ECART
    assert len({a[r][0] for r in a}) >= 2 or a[3][0] == cc.ECART
    assert all(len(a[r][2]) >= 1 for r in a)

def test_parite_texte_de_l_ecran_controle_identique(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    saisir_par_ecrans_actuels(client, db, ids, 'lotA')
    saisir_par_grille(client, ids, 'lotB')
    ecran_a = statuts_ecran(client, db, ids, ids['lotA'])
    ecran_b = statuts_ecran(client, db, ids, ids['lotB'])
    assert ecran_a == ecran_b and len(ecran_a) == 4
    assert all(t for _r, t in ecran_a)

def test_lignes_en_base_egales_aux_lignes_saisies_vide_ignore_zero_garde(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    donnees = saisie(ids, 1, '2025-01-01', g=25_001, a=0, total=25_001 + 1_250)
    donnees.update({'nb_libres': '3',
                    'l1_nature': 'frais', 'l1_libelle': 'Frais de relance', 'l1_montant': '12,50',
                    'l2_nature': 'avance', 'l2_libelle': 'Avance sans montant', 'l2_montant': '',
                    'l3_nature': '', 'l3_montant': ''})
    r = client.post(url_nouveau(ids), data=donnees)
    assert r.status_code == 302, corps(r)[:300]
    lignes = lignes_en_base(db, dernier_appel(db))

    assert sorted(lignes, key=repr) == sorted([('budget', ids['cG'], 25_001, 'Générale'), ('budget', ids['cA'], 0, 'Ascenseur'),
                                               ('frais', None, 1_250, 'Frais de relance')], key=repr)

    r = client.post(url_nouveau(ids), data=saisie(ids, 2, '2025-04-01', g=25_001))
    assert r.status_code == 302
    assert lignes_en_base(db, dernier_appel(db)) == [('budget', ids['cG'], 25_001, 'Générale')]

REFUS = {
    'cle_autre_copro': ({'l1_nature': 'autre', 'l1_id_cle': 'AUTRE_CLE', 'l1_libelle': 'Ligne fautive', 'l1_montant': '5,00'},
                        'Ligne Ligne fautive'),
    'travaux_autre_copro': ({'l1_nature': 'travaux', 'l1_id_travaux': 'AUTRE_TRAVAUX', 'l1_libelle': 'Ligne fautive',
                             'l1_montant': '5,00'}, 'Ligne Ligne fautive'),
    'budget_sans_cle': ({'l1_nature': 'budget', 'l1_libelle': 'Ligne fautive', 'l1_montant': '5,00'}, 'Ligne Ligne fautive'),
    'montant_illisible': ({f'cle_CA': 'abc'}, 'Ligne Ascenseur'),
}

@pytest.mark.parametrize('cas', sorted(REFUS))
def test_atomicite_une_ligne_refusee_rien_ecrit_et_tout_reaffiche(syb, cas):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    plus, nom = REFUS[cas]
    plus = {k.replace('CA', str(ids['cA'])): v.replace('AUTRE_CLE', str(ids['autre_cle'])).replace(
        'AUTRE_TRAVAUX', str(ids['autre_travaux'])) for k, v in plus.items()}
    donnees = saisie(ids, 1, '2025-01-01', g=25_001, date_emission='2024-12-20', notes='Note du bailleur',
                     id_document='DOC-1')
    donnees.update({'nb_libres': '3', 'l2_nature': 'frais', 'l2_libelle': 'Frais conservés', 'l2_montant': '7,00'})
    donnees.update(plus)
    avant = (compte(db, 'copro_appels'), compte(db, 'copro_appel_lignes'))
    r = client.post(url_nouveau(ids), data=donnees)
    assert r.status_code == 422, corps(r)[:300]
    assert (compte(db, 'copro_appels'), compte(db, 'copro_appel_lignes')) == avant
    page = corps(r)
    assert nom in texte(page)
    for cle, valeur in donnees.items():
        if cle in ('l1_nature', 'l2_nature'):
            if valeur == 'budget':
                continue
            assert re.search(r'value="%s"[^>]*selected' % re.escape(valeur), page), (cle, valeur)
        elif cle in ('id_exercice',):
            continue
        elif cle == 'id_document' or valeur:
            assert html.escape(valeur) in page, (cle, valeur)

def test_total_different_refuse_sans_la_case_et_libelle_aux_deux_montants(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    donnees = saisie(ids, 1, '2025-01-01', g=25_001, a=10_000, total=34_001)
    avant = (compte(db, 'copro_appels'), compte(db, 'copro_appel_lignes'))
    r = client.post(url_nouveau(ids), data=donnees)
    assert r.status_code == 422
    assert (compte(db, 'copro_appels'), compte(db, 'copro_appel_lignes')) == avant
    t = texte(corps(r))
    assert 'La somme des lignes (350,01 €) diffère du total imprimé (340,01 €).' in t
    assert 'Vérifiez la saisie, ou cochez la case' in t
    assert 'La somme des lignes est 350,01 € et le total imprimé sur l\'avis est bien 340,01 €' in t
    assert re.search(r'<input[^>]*type="checkbox"[^>]*name="total_confirme"|<input[^>]*name="total_confirme"[^>]*type="checkbox"',
                     corps(r))

@pytest.mark.parametrize('case_cochee', [False, True])
def test_total_imprime_obligatoire_refus_422_sans_erreur_et_rien_ecrit(syb, case_cochee):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    avant, avant_lignes = compte(db, 'copro_appels'), compte(db, 'copro_appel_lignes')
    donnees = saisie(ids, 1, '2025-01-01', g=25_001, total=25_001)
    donnees['total_annonce_centimes'] = ''
    if case_cochee:
        donnees['total_confirme'] = '1'
    r = client.post(url_nouveau(ids), data=donnees)
    assert r.status_code == 422, r.status_code
    assert 'Total annoncé' in html.unescape(corps(r))
    assert compte(db, 'copro_appels') == avant and compte(db, 'copro_appel_lignes') == avant_lignes

def test_total_different_avec_la_case_ecrit_et_le_controle_le_signale(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    donnees = saisie(ids, 1, '2025-01-01', g=25_001, a=10_000, total=34_001,
                     total_confirme='35001:34001')
    r = client.post(url_nouveau(ids), data=donnees)
    assert r.status_code == 302, corps(r)[:300]
    id_appel = dernier_appel(db)
    assert len(lignes_en_base(db, id_appel)) == 2
    page = corps(client.get(f"/copro/lot/{ids['lotA']}?exercice={ids['exo']}"))
    assert 'data-code="total_imprime_incoherent"' in page

def pieces(db):
    c = ouvrir(db)
    try:
        return sorted(tuple(r) for r in c.execute("SELECT * FROM copro_pieces"))
    finally:
        c.close()

def test_grille_remplace_exactement_les_lignes_sans_toucher_les_pieces(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=[('budget', ids['cG'], 25_001, 'Générale'),
                                             ('budget', ids['cA'], 10_000, 'Ascenseur')], id_document='DOC-1')
    c = ouvrir(db)
    cc.lier_piece(c, 'appel', a, 'avis', 'DOC-2')
    c.commit()
    c.close()
    avant_pieces = pieces(db)
    assert avant_pieces
    r = client.get(f"/copro/appel/{a}/grille")
    assert r.status_code == 200
    page = corps(r)
    assert 'value="250,01"' in page and 'value="100,00"' in page and 'value="2025-01-01"' in page
    donnees = saisie(ids, 1, '2025-01-01', g=26_000, total=26_000 + 500, id_document='DOC-1')
    donnees.update({'nb_libres': '3', 'l1_nature': 'frais', 'l1_libelle': 'Frais', 'l1_montant': '5,00'})
    r = client.post(f"/copro/appel/{a}/grille", data=donnees)
    assert r.status_code == 302, corps(r)[:300]
    assert lignes_en_base(db, a) == [('budget', ids['cG'], 26_000, 'Générale'), ('frais', None, 500, 'Frais')]
    assert pieces(db) == avant_pieces
    assert compte(db, 'copro_appels', 'id_appel = ?', (a,)) == 1

def test_grille_garde_le_libelle_deja_saisi_d_une_ligne_par_cle(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=[('budget', ids['cG'], 25_001, 'Provision personnalisée T1')])
    page = corps(client.get(f"/copro/appel/{a}/grille"))
    cache = re.search(rf'name="cle_{ids["cG"]}_libelle" value="([^"]*)"', page)
    assert cache and cache.group(1) == 'Provision personnalisée T1'
    donnees = saisie(ids, 1, '2025-01-01', g=26_000, total=26_000)
    donnees[f"cle_{ids['cG']}_libelle"] = cache.group(1)
    r = client.post(f"/copro/appel/{a}/grille", data=donnees)
    assert r.status_code == 302, corps(r)[:300]
    assert lignes_en_base(db, a) == [('budget', ids['cG'], 26_000, 'Provision personnalisée T1')]

def test_grille_refus_d_une_ligne_laisse_les_anciennes_lignes_intactes(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=[('budget', ids['cG'], 25_001, 'Générale'),
                                             ('budget', ids['cA'], 10_000, 'Ascenseur')])
    avant = lignes_en_base(db, a)
    donnees = saisie(ids, 1, '2025-01-01', g=1_000, a=2_000)
    donnees.update({'nb_libres': '3', 'l1_nature': 'autre', 'l1_id_cle': str(ids['autre_cle']), 'l1_libelle': 'Fautive',
                    'l1_montant': '1,00'})
    r = client.post(f"/copro/appel/{a}/grille", data=donnees)
    assert r.status_code == 422
    assert lignes_en_base(db, a) == avant
    assert 'Ligne Fautive' in texte(corps(r))

def test_grille_lignes_non_montrables_message_lien_et_rien_supprime(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=[('budget', ids['cG'], 20_000, 'Générale'), ('budget', ids['cG'], 5_001, 'Rappel'),
                                             ('budget', ids['cA'], 10_000, 'Ascenseur')])
    avant = lignes_en_base(db, a)
    page = corps(client.get(f"/copro/appel/{a}/grille"))
    assert 'Cet appel a des lignes que la grille ne sait pas montrer : modifiez-les ligne par ligne' in texte(page)
    assert 'data-testid="form-appel-grille"' not in page
    lien = re.search(r'data-testid="lien-ligne-a-ligne"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*data-testid="lien-ligne-a-ligne"', page)
    assert lien, 'lien vers l\'écran ligne par ligne absent'
    cible = html.unescape(lien.group(1) or lien.group(2))
    r = client.post(f"/copro/appel/{a}/grille", data=saisie(ids, 1, '2025-01-01', g=1_000))
    assert r.status_code in (200, 422)
    assert lignes_en_base(db, a) == avant
    assert client.get(cible).status_code == 200

def test_grille_lien_vers_l_ecran_ligne_par_ligne_suivi_et_ouvert(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=[('budget', ids['cG'], 25_001, 'Générale'), ('frais', None, 1_234, 'Frais spéciaux')])
    page = corps(client.get(f"/copro/lot/{ids['lotA']}?exercice={ids['exo']}"))
    m = re.search(r'<a\b[^>]*data-testid="modifier-grille-%d"[^>]*href="([^"]+)"|<a\b[^>]*href="([^"]+)"[^>]*data-testid="modifier-grille-%d"'
                  % (a, a), page)
    assert m, '« Modifier en grille » absent de l\'écran Contrôle'
    grille = html.unescape(m.group(1) or m.group(2))
    assert grille.endswith(f"/copro/appel/{a}/grille")
    r = client.get(grille)
    assert r.status_code == 200
    lien = re.search(r'data-testid="lien-ligne-a-ligne"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*data-testid="lien-ligne-a-ligne"', corps(r))
    assert lien, 'lien ligne par ligne absent de la grille'
    r = client.get(html.unescape(lien.group(1) or lien.group(2)))
    assert r.status_code == 200
    t = corps(r)
    assert f'id="detail-appel-{a}"' in t and 'Frais spéciaux' in t

def test_fonds_de_travaux_present_seulement_si_l_exercice_en_a_un_et_porte_sa_cle(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    sans = corps(client.get(url_nouveau(ids, exercice='exo')))
    avec = corps(client.get(url_nouveau(ids, exercice='exo26')))
    assert 'name="ft_montant"' not in sans
    assert 'name="ft_montant"' in avec
    donnees = saisie(ids, 1, '2026-01-01', g=25_001, exercice='exo26', ft_montant='300,00', total=25_001 + 30_000)
    r = client.post(url_nouveau(ids, exercice='exo26'), data=donnees)
    assert r.status_code == 302, corps(r)[:300]
    assert lignes_en_base(db, dernier_appel(db)) == [('budget', ids['cG'], 25_001, 'Générale'),
                                                     ('fonds_travaux', ids['cA'], 30_000, 'Fonds de travaux')]

def test_defauts_rang_propose_et_dates_jamais_preremplies(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    page = corps(client.get(url_nouveau(ids)))
    assert re.search(r'name="rang"[^>]*value="1"', page)
    for champ in ('date_emission', 'date_exigibilite'):
        assert re.search(r'name="%s"[^>]*value=""' % champ, page), champ
    creer_appel_en_base(db, ids, rang=1, lignes=[('budget', ids['cG'], 25_001, 'Générale')])
    page = corps(client.get(url_nouveau(ids)))
    assert re.search(r'name="rang"[^>]*value="2"', page)
    assert re.search(r'name="date_exigibilite"[^>]*value=""', page)

def test_garde_404_exercice_etranger_et_rang_au_dela(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    assert client.get('/copro/lot/99999/appel/nouveau').status_code == 404
    assert client.post('/copro/lot/99999/appel/nouveau', data={}).status_code == 404
    assert client.get('/copro/appel/99999/grille').status_code == 404
    assert client.post('/copro/appel/99999/grille', data={}).status_code == 404
    avant = compte(db, 'copro_appels')
    etranger = saisie(ids, 1, '2025-01-01', g=25_001)
    etranger['id_exercice'] = str(ids['autre_exo'])
    r = client.post(url_nouveau(ids), data=etranger)
    assert r.status_code == 422 and "n'appartient pas à la copropriété" in texte(corps(r)).replace('’', "'")
    r = client.post(url_nouveau(ids), data=saisie(ids, 5, '2025-01-01', g=25_001))
    assert r.status_code == 422 and 'Rang 5 : cet exercice ne prévoit que 4 appels.' in texte(corps(r))
    assert compte(db, 'copro_appels') == avant

def test_garde_csrf_exige_comme_ailleurs(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    client.application.config['WTF_CSRF_ENABLED'] = True
    try:
        avant = compte(db, 'copro_appels')
        r = client.post(url_nouveau(ids), data=saisie(ids, 1, '2025-01-01', g=25_001))
        assert r.status_code == 400
        assert compte(db, 'copro_appels') == avant
        page = corps(client.get(url_nouveau(ids)))
        jeton = re.search(r'name="csrf_token" value="([^"]+)"', page)
        assert jeton, 'jeton absent du formulaire'
        r = client.post(url_nouveau(ids), data=dict(saisie(ids, 1, '2025-01-01', g=25_001), csrf_token=jeton.group(1)))
        assert r.status_code == 302
        assert compte(db, 'copro_appels') == avant + 1
    finally:
        client.application.config['WTF_CSRF_ENABLED'] = False

def test_ecran_un_seul_bouton_plein_roles_gl_et_aucune_couleur_en_dur(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    page = corps(client.get(f"/copro/lot/{ids['lotA']}?exercice={ids['exo']}"))
    debut = page.index('data-testid="bloc-saisie"')
    zone = page[debut:page.index('<script>', debut)]
    assert zone.count('btn-primary') == 1
    assert re.search(r'<a\b[^>]*btn-primary[^>]*href="[^"]*/appel/nouveau[^"]*"[^>]*>\s*Saisir un appel|'
                     r'<a\b[^>]*href="[^"]*/appel/nouveau[^"]*"[^>]*btn-primary[^>]*>\s*Saisir un appel', zone)
    gabarit = (RACINE / 'templates' / 'copro' / 'appel_grille.html').read_text(encoding='utf-8')
    assert gabarit.count('btn-primary') == 1
    assert not re.search(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgb\(|style="[^"]*color', gabarit)
    visible = aides_html.sans_scripts(corps(client.get(url_nouveau(ids))))
    assert not re.search(r'\b(id_cle|SQL|JSON|NULL|None)\b', texte(visible))
