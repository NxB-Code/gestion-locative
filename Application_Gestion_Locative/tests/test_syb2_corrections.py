# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re

import pytest

from db import copro_controle as cc
from tests.test_syb_appel_complet import (semer, ouvrir, euros, corps, texte, compte, dernier_appel, url_nouveau, saisie,
                                          creer_appel_en_base)

@pytest.fixture
def syb(app_test, db_test):
    return app_test, db_test, semer(db_test)

def colonnes(db, id_appel):
    c = ouvrir(db)
    try:
        return sorted(tuple((k, r[k]) for k in r.keys() if k != 'id_ligne')
                      for r in c.execute("SELECT * FROM copro_appel_lignes WHERE id_appel = ?", (id_appel,)))
    finally:
        c.close()

def libelle_case(page):
    m = re.search(r'<label[^>]*for="grille-total-confirme"[^>]*>(.*?)</label>', page, re.S)
    return texte(m.group(1)) if m else None

def valeur_case(page):
    m = re.search(r'<input[^>]*id="grille-total-confirme"[^>]*>', page)
    if not m:
        return None, None
    v = re.search(r'value="([^"]*)"', m.group(0))
    return (v.group(1) if v else None), ('checked' in m.group(0))

def formulaire_rempli(page):
    """Documentation retirée de la version publique."""
    form = re.search(r'<form method="post".*?</form>', page, re.S).group(0)
    champs = {}
    for m in re.finditer(r'<input\b[^>]*>', form):
        nom = re.search(r'name="([^"]+)"', m.group(0))
        if not nom or 'type="checkbox"' in m.group(0):
            continue
        v = re.search(r'value="([^"]*)"', m.group(0))
        champs[nom.group(1)] = v.group(1) if v else ''
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', form, re.S):
        sel = re.search(r'<option value="([^"]*)"[^>]*selected', m.group(2))
        champs[m.group(1)] = sel.group(1) if sel else ''
    champs.pop('csrf_token', None)
    return champs

def test_confirmation_liee_aux_deux_montants_en_trois_envois(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    avant = compte(db, 'copro_appels')
    d = saisie(ids, 1, '2025-01-01', g=25_001, a=10_000, total=34_001)
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 422
    assert valeur_case(corps(r)) == ('35001:34001', False)
    d2 = dict(d, total_confirme='35001:34001', l1_nature='autre', l1_libelle='Frais', l1_montant='12,5O')
    r = client.post(url_nouveau(ids), data=d2)
    assert r.status_code == 422 and 'Frais' in texte(corps(r))
    d3 = dict(d, total_confirme='35001:34001')
    d3[f"cle_{ids['cG']}"] = euros(40_000)
    r = client.post(url_nouveau(ids), data=d3)
    assert r.status_code == 422, 'écart de 500,00 / 340,01 jamais confirmé'
    page = corps(r)
    assert valeur_case(page) == ('50000:34001', False)
    assert '500,00' in libelle_case(page) and '340,01' in libelle_case(page) and '350,01' not in libelle_case(page)
    assert compte(db, 'copro_appels') == avant
    r = client.post(url_nouveau(ids), data=dict(d3, total_confirme='50000:34001'))
    assert r.status_code == 302, texte(corps(r))[:300]
    assert compte(db, 'copro_appels') == avant + 1

@pytest.mark.parametrize('confirmation', ['1', '30000:25000', '25001:30000'])
def test_confirmation_en_modification_seul_le_couple_exact_leve_le_refus(syb, confirmation):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    avant = colonnes(db, a)
    d = saisie(ids, 1, '2025-01-01', g=30_000, total=25_001, total_confirme=confirmation)
    r = client.post(f'/copro/appel/{a}/grille', data=d)
    assert r.status_code == 422 and colonnes(db, a) == avant
    r = client.post(f'/copro/appel/{a}/grille', data=dict(d, total_confirme='30000:25001'))
    assert r.status_code == 302, texte(corps(r))[:300]
    assert [dict(t)['montant_centimes'] for t in colonnes(db, a)] == [30_000]

@pytest.mark.parametrize('confirmation', ['1', 'on', '35001:34000', '34001:35001', 'abc:def', ''])
def test_confirmation_autre_que_le_couple_exact_refusee(syb, confirmation):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    avant = compte(db, 'copro_appels')
    d = saisie(ids, 1, '2025-01-01', g=25_001, a=10_000, total=34_001, total_confirme=confirmation)
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 422 and compte(db, 'copro_appels') == avant

def test_confirmation_moteur_exige_le_couple(syb):
    """Documentation retirée de la version publique."""
    _client, db, ids = syb
    valeurs = {'id_lot': ids['lotA'], 'id_exercice': ids['exo'], 'rang': 1, 'date_exigibilite': '2025-01-01',
               'total_annonce_centimes': 34_001}
    lignes = [{'_nom': 'Générale', 'nature': 'budget', 'id_cle': ids['cG'], 'libelle': 'Générale', 'montant_centimes': 35_001}]
    for faux in (True, (35_001, 34_000), (34_001, 35_001)):
        c = ouvrir(db)
        try:
            with pytest.raises(cc.TotalImprimeDifferent):
                cc.creer_appel_complet(c, dict(valeurs), [dict(l) for l in lignes], faux)
        finally:
            c.close()
    c = ouvrir(db)
    try:
        cc.creer_appel_complet(c, dict(valeurs), [dict(l) for l in lignes], (35_001, 34_001))
        c.commit()
    finally:
        c.close()
    assert compte(db, 'copro_appels') == 1

@pytest.mark.parametrize('exercice', ['exo', 'hors'])
def test_fonds_travaux_saisissable_en_ligne_libre_sans_fonds_annuel(syb, exercice):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    url = url_nouveau(ids) if exercice == 'exo' else f"/copro/lot/{ids['lotA']}/appel/nouveau?exercice=hors"
    page = corps(client.get(url))
    assert re.search(r'<select[^>]*name="l1_nature"[^>]*>.*?<option value="fonds_travaux"', page, re.S)
    d = saisie(ids, 1, '2025-01-01', g=25_001, total=25_001 + 4_820, l1_nature='fonds_travaux', l1_id_cle=str(ids['cA']),
               l1_libelle='Fonds de travaux', l1_montant='48,20')
    if exercice == 'hors':
        d['id_exercice'], d['hors_budget'], d['rang'] = '', '1', ''
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 302, texte(corps(r))[:400]
    lignes = {(dict(t)['nature'], dict(t)['id_cle'], dict(t)['montant_centimes']) for t in colonnes(db, dernier_appel(db))}
    assert ('fonds_travaux', ids['cA'], 4_820) in lignes

def test_fonds_travaux_ligne_excedentaire_va_dans_les_libres_et_appel_montrable(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    c = ouvrir(db)
    a = cc.creer_appel(c, id_lot=ids['lotA'], id_exercice=ids['exo26'], rang=1, date_exigibilite='2026-01-01',
                       total_annonce_centimes=1_500)
    cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', id_cle=ids['cA'], libelle='FT', montant_centimes=1_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', id_cle=ids['cG'], libelle='FT complément',
                         montant_centimes=500)
    c.commit()
    c.close()
    avant = colonnes(db, a)
    page = corps(client.get(f'/copro/appel/{a}/grille'))
    assert 'data-testid="grille-impossible"' not in page
    champs = formulaire_rempli(page)
    assert champs['ft_montant'] == '10,00'
    assert (champs['l1_nature'], champs['l1_id_cle'], champs['l1_montant']) == ('fonds_travaux', str(ids['cG']), '5,00')
    r = client.post(f'/copro/appel/{a}/grille', data=champs)
    assert r.status_code == 302, texte(corps(r))[:400]
    assert colonnes(db, a) == avant

def test_exercice_sans_choix_demande_le_choix_sans_formulaire(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    ctl = corps(client.get(f"/copro/lot/{ids['lotA']}?exercice=tous"))
    lien = re.search(r'<a\b[^>]*data-testid="action-principale"[^>]*href="([^"]+)"', ctl).group(1)
    r = client.get(lien.replace('&amp;', '&'))
    assert r.status_code == 200
    page = corps(r)
    assert 'data-testid="form-appel-grille"' not in page
    assert "Choisissez l’exercice de l’appel" in page.replace("'", '’')
    assert re.search(r'<option value="hors"[^>]*>Hors budget</option>', page)
    assert re.search(r'<option value="%d"' % ids['exo'], page)

def test_exercice_hors_budget_explicite_ouvre_la_grille(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    page = corps(client.get(f"/copro/lot/{ids['lotA']}/appel/nouveau?exercice=hors"))
    assert 'data-testid="form-appel-grille"' in page and 'hors budget' in texte(page)
    assert re.search(r'name="hors_budget" value="1"', page)

def test_exercice_post_sans_exercice_ni_hors_budget_refuse_avec_issue(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    avant = compte(db, 'copro_appels')
    d = saisie(ids, 1, '2025-01-01', g=25_001)
    d['id_exercice'], d['rang'] = '', ''
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 422
    page = corps(r)
    erreur = re.search(r'data-testid="copro-erreur">(.*?)</div>', page, re.S)
    assert erreur and "Choisissez l’exercice de l’appel" in texte(erreur.group(1)).replace("'", '’')
    assert re.search(r'<option value="hors"', page) and re.search(r'<option value="%d"' % ids['exo'], page)
    assert compte(db, 'copro_appels') == avant

def test_exercice_post_hors_budget_explicite_ecrit_sans_exercice(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    d = saisie(ids, 1, '2025-01-01', g=25_001, hors_budget='1')
    d['id_exercice'], d['rang'] = '', ''
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 302, texte(corps(r))[:400]
    c = ouvrir(db)
    try:
        assert c.execute("SELECT id_exercice FROM copro_appels WHERE id_appel = ?", (dernier_appel(db),)).fetchone()[0] is None
    finally:
        c.close()

def test_modification_total_different_sans_case_rien_change(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    avant = colonnes(db, a)
    r = client.post(f'/copro/appel/{a}/grille', data=saisie(ids, 1, '2025-02-01', g=30_000, total=25_001))
    assert r.status_code == 422
    assert colonnes(db, a) == avant
    c = ouvrir(db)
    try:
        assert c.execute("SELECT date_exigibilite FROM copro_appels WHERE id_appel = ?", (a,)).fetchone()[0] == '2025-01-01'
    finally:
        c.close()

def test_modification_fonction_seule_annule_sa_transaction(syb):
    """Documentation retirée de la version publique."""
    _client, db, ids = syb
    a = creer_appel_en_base(db, ids, lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    c = ouvrir(db)
    try:
        valeurs = {'id_lot': ids['lotA'], 'id_exercice': ids['exo'], 'rang': 1, 'date_exigibilite': '2025-01-01',
                   'total_annonce_centimes': 25_001}
        lignes = [{'_nom': 'Générale', 'nature': 'budget', 'id_cle': ids['cG'], 'libelle': 'Générale',
                   'montant_centimes': 30_000}]
        with pytest.raises(cc.TotalImprimeDifferent):
            cc.remplacer_lignes_appel(c, a, valeurs, lignes)
        vues = [tuple(r) for r in c.execute("SELECT nature, id_cle, montant_centimes FROM copro_appel_lignes "
                                             "WHERE id_appel = ?", (a,))]
        assert vues == [('budget', ids['cG'], 25_001)]
    finally:
        c.close()

def test_ligne_negative_ecrite_au_centime_et_aide_euros_juste(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    assert euros(-1) == '-0,01' and euros(-1_250) == '-12,50' and euros(1_250) == '12,50'
    d = saisie(ids, 1, '2025-01-01', g=25_001, total=25_001 - 1_250, l1_nature='regularisation', l1_libelle='Crédit',
               l1_montant=euros(-1_250))
    r = client.post(url_nouveau(ids), data=d)
    assert r.status_code == 302, texte(corps(r))[:400]
    montants = sorted(dict(t)['montant_centimes'] for t in colonnes(db, dernier_appel(db)))
    assert montants == [-1_250, 25_001]

def test_doublon_rang_averti_apres_modification_en_grille(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    creer_appel_en_base(db, ids, rang=1, lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    b = creer_appel_en_base(db, ids, rang=2, exig='2025-04-01', lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    r = client.post(f'/copro/appel/{b}/grille', data=saisie(ids, 1, '2025-04-01', g=25_001), follow_redirects=True)
    assert r.status_code == 200 and 'même rang existe déjà' in texte(corps(r))

def test_doublon_rang_averti_apres_modifier_l_appel(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    creer_appel_en_base(db, ids, rang=1, lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    b = creer_appel_en_base(db, ids, rang=2, exig='2025-04-01', lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    r = client.post(f'/copro/appel/{b}/modifier', data={
        'id_lot': str(ids['lotA']), 'id_exercice': str(ids['exo']), 'rang': '1', 'date_exigibilite': '2025-04-01',
        'total_annonce_centimes': euros(25_001)}, follow_redirects=True)
    assert r.status_code == 200 and 'même rang existe déjà' in texte(corps(r))

def test_doublon_rang_pas_d_avertissement_sans_doublon(syb):
    """Documentation retirée de la version publique."""
    client, db, ids = syb
    b = creer_appel_en_base(db, ids, rang=2, exig='2025-04-01', lignes=(('budget', ids['cG'], 25_001, 'Générale'),))
    r = client.post(f'/copro/appel/{b}/grille', data=saisie(ids, 2, '2025-04-01', g=25_001), follow_redirects=True)
    assert r.status_code == 200 and 'même rang existe déjà' not in texte(corps(r))
