# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import copy
import html
import io
import logging
import re
import sqlite3
from pathlib import Path

import pytest

from db import copro_controle as cc
from db import schema
from tests import aides_html

RACINE = Path(__file__).resolve().parent.parent
SOC = 'SOC-SYC2'
MOTS_INTERDITS = re.compile(r"\b(erreur du syndic|indu|indus|illégal|illégale|illégaux|mise en demeure)\b", re.I)
MOTS_INTERNES = re.compile(r"\b(statut|None|centimes|id_[a-z]+)\b")

def ouvrir(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def euros(centimes):
    signe, centimes = ('-' if centimes < 0 else ''), abs(centimes)
    return f"{signe}{centimes // 100},{centimes % 100:02d}"

def eur(centimes):
    """Documentation retirée de la version publique."""
    return f"{'−' if centimes < 0 else ''}{abs(centimes) // 100},{abs(centimes) % 100:02d} €"

def sg(centimes):
    return ('+' if centimes > 0 else '') + eur(centimes)

def corps(reponse):
    return reponse.get_data(as_text=True)

def sans_script(page):
    return aides_html.sans_scripts(page)

def plat(phrase):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', phrase.replace('\xa0', ' ').replace(' ', ' ')).strip()

def texte(page):
    sans = re.sub(r"<[^>]+>", " ", sans_script(page))
    return plat(html.unescape(sans))

def bloc(page, debut, fin):
    page = sans_script(page)
    i = page.index(f'data-testid="{debut}"')
    return page[i:page.index(f'data-testid="{fin}"', i)]

def depli(page, id_releve):
    """Documentation retirée de la version publique."""
    m = re.search(r'(?s)<details[^>]*data-testid="ecritures-releve-%d".*?</details>' % id_releve, sans_script(page))
    assert m, f"dépli du relevé {id_releve} absent"
    return m.group(0)

def etats(page, id_releve):
    """Documentation retirée de la version publique."""
    sortie = []
    for m in re.finditer(r'(?s)<tr data-testid="ecriture-(\d+)" data-etat="(\w+)" data-date="([0-9-]+)">(.*?)</tr>',
                         depli(page, id_releve)):
        cause = re.search(r'(?s)data-col="cause">(.*?)</td>', m.group(4))
        assert cause, "colonne cause absente"
        sortie.append((m.group(3), m.group(2), texte(cause.group(1))))
    return sortie

def liste(page, id_releve, code):
    """Documentation retirée de la version publique."""
    return [(m.group(1), int(m.group(2))) for m in re.finditer(
        r'<li data-testid="%s" data-date="([0-9-]+)" data-centimes="(-?\d+)"' % code, depli(page, id_releve))]

def amorce(db):
    c = ouvrir(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) VALUES (?, 'SCI Test C2', 'IR', 0, '123456789')", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) VALUES ('BIEN-C2', ?, 'Adresse fictive', 'Loué', 45.0, 0)", (SOC,))
    c.execute("INSERT INTO syndics (id_syndic, nom) VALUES ('SYN-C2', 'Syndic Test')")
    for ident, date, libelle, montant, sens in (('RB-1', '2025-02-03', 'PRLV SYNDIC TEST', -35_000, 'credit'),
                                                ('RB-2', '2025-08-10', 'PRLV SYNDIC TEST', -10_000, 'credit')):
        c.execute("INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) VALUES (?, ?, ?, ?, ?, ?)",
                  (ident, date, libelle, montant, sens, SOC))
    c.commit()
    c.close()

def semer(db):
    amorce(db)
    c = ouvrir(db)
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence du Parc', adresse='Adresse fictive', id_syndic='SYN-C2', id_societe=SOC)
    ids['cG'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    ids['cA'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Ascenseur', type='speciale', total_tantiemes=500)
    ids['lot'] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='12', designation='Appartement', id_bien='BIEN-C2')
    cc.definir_tantiemes(c, ids['lot'], ids['cG'], 100)
    cc.definir_tantiemes(c, ids['lot'], ids['cA'], 50)
    ids['exo'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4)
    cc.definir_budget_ligne(c, ids['exo'], ids['cG'], 1_000_000)
    cc.definir_budget_ligne(c, ids['exo'], ids['cA'], 400_000)
    c.commit()
    c.close()
    return ids

@pytest.fixture
def syc(app_test, db_test):
    return app_test, db_test, semer(db_test)

def poster_appel(client, ids, rang, exig, g, a, emission=None):
    d = {'id_exercice': str(ids['exo']), 'rang': str(rang), 'date_exigibilite': exig,
         'total_annonce_centimes': euros(g + a), f"cle_{ids['cG']}": euros(g), f"cle_{ids['cA']}": euros(a)}
    if emission:
        d['date_emission'] = emission
    r = client.post(f"/copro/lot/{ids['lot']}/appel/nouveau?exercice={ids['exo']}", data=d)
    assert r.status_code == 302, corps(r)[:400]

def poster_paiement(client, ids, date, montant, debit=None):
    d = {'id_lot': str(ids['lot']), 'date_paiement': date, 'montant_centimes': euros(montant)}
    if debit:
        d['id_releve_bancaire'] = debit
    r = client.post('/copro/creer/paiement', data=d)
    assert r.status_code == 302, corps(r)[:400]

def poster_releve(client, db, ids, date, solde):
    r = client.post('/copro/creer/releve', data={'id_lot': str(ids['lot']), 'date_arrete': date,
                                                 'solde_annonce_centimes': euros(solde)})
    assert r.status_code == 302, corps(r)[:400]
    c = ouvrir(db)
    try:
        return c.execute("SELECT id_releve FROM copro_releves WHERE id_lot = ? AND date_arrete = ?",
                         (ids['lot'], date)).fetchone()[0]
    finally:
        c.close()

def poster_ecritures(client, id_releve, date_arrete, annonce, lignes, precedent='0', confirme=None, nb=None, geste=None):
    """Documentation retirée de la version publique."""
    d = {'date_arrete': date_arrete, 'solde_annonce_centimes': euros(annonce), 'solde_precedent_centimes': precedent,
         'nb_lignes': str(nb or max(10, len(lignes)))}
    for i, (date, libelle, debit, credit) in enumerate(lignes, 1):
        d[f'e{i}_date'], d[f'e{i}_libelle'] = date, libelle
        d[f'e{i}_debit'] = '' if debit is None else euros(debit)
        d[f'e{i}_credit'] = '' if credit is None else euros(credit)
    if confirme:
        d['somme_confirmee'] = confirme
    if geste:
        d['geste'] = geste
    return client.post(f'/copro/releve/{id_releve}/ecritures', data=d)

ECRITURES_ORACLE = [('2025-04-01', 'Appel 2e trimestre', 35_000, None), ('2025-05-03', 'Règlement', None, 20_000),
                    ('2025-07-01', 'Appel 3e trimestre', 35_000, None), ('2025-08-12', 'Règlement', None, 10_000),
                    ('2025-08-20', 'Frais de relance', 1_200, None)]
ETATS_ORACLE = [('2025-04-01', 'ecart', "Appel n° 2 : 350,00 € au relevé contre 353,00 € sur l'avis"),
                ('2025-05-03', 'pointee', 'Paiement du 01/05/2025'),
                ('2025-07-01', 'pointee', 'Appel n° 3'),
                ('2025-08-12', 'ecart', 'payé en banque, non saisi comme paiement dans le logiciel'),
                ('2025-08-20', 'a_justifier', 'aucun appel saisi ne correspond')]

def saisir_lot(client, db, ids, avec_ecritures=True):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_paiement(client, ids, '2025-02-03', 35_000, debit='RB-1')
    poster_releve(client, db, ids, '2025-03-01', 0)
    poster_appel(client, ids, 2, '2025-04-01', 25_300, 10_000)
    poster_paiement(client, ids, '2025-05-01', 20_000)
    poster_paiement(client, ids, '2025-06-15', 5_000)
    poster_appel(client, ids, 3, '2025-07-01', 10_000, 25_000)
    id2 = poster_releve(client, db, ids, '2025-08-31', 41_200)
    if avec_ecritures:
        r = poster_ecritures(client, id2, '2025-08-31', 41_200, ECRITURES_ORACLE, precedent='0')
        assert r.status_code == 302, corps(r)[:600]
    return id2

def page_compte(client, ids, suite=''):
    return corps(client.get(f"/copro/lot/{ids['lot']}/compte{suite}"))

def lire_lignes(page):
    page = sans_script(page)
    sortie = []
    for m in re.finditer(r'(?s)<tr data-testid="ligne-compte-(\d+)" data-type="(\w+)">(.*?)</tr>', page):
        ligne = {'type': m.group(2)}
        for col in ('appele', 'recalcule', 'ecart', 'paiement', 'syndic', 'recu', 'recalcule-cumule'):
            mm = re.search(r'data-col="%s"(?: data-centimes="(-?\d+)")?' % col, m.group(3))
            assert mm, f"colonne {col} absente"
            ligne[col] = int(mm.group(1)) if mm.group(1) else None
        sortie.append(ligne)
    return [(l['type'], l['appele'], l['recalcule'], l['ecart'], l['paiement'], l['syndic'], l['recu'], l['recalcule-cumule'])
            for l in sortie]

def empreinte(db, exclure=()):
    c = ouvrir(db)
    try:
        sortie = {}
        for (nom,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY name").fetchall():
            if nom not in exclure:
                sortie[nom] = [tuple(r) for r in c.execute(f'SELECT * FROM "{nom}"').fetchall()]
        return sortie
    finally:
        c.close()

def ecritures_en_base(db, id_releve):
    c = ouvrir(db)
    try:
        return [tuple(r) for r in c.execute(
            "SELECT date_ecriture, libelle, debit_centimes, credit_centimes FROM copro_releve_lignes WHERE id_releve = ? "
            "ORDER BY id_ecriture", (id_releve,)).fetchall()]
    finally:
        c.close()

def test_oracle_etat_et_cause_de_chaque_ecriture_a_la_main(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = saisir_lot(client, db, ids)
    page = page_compte(client, ids)
    assert etats(page, id2) == [(d, e, plat(c)) for d, e, c in ETATS_ORACLE]
    assert liste(page, id2, 'paiement-absent') == [('2025-06-15', 5_000)]
    assert liste(page, id2, 'paiement-hors-periode') == [('2025-02-03', 35_000)]
    assert liste(page, id2, 'appel-absent') == []
    verdict = re.search(r'(?s)data-testid="conclusion-ecritures">(.*?)</p>', sans_script(page))
    assert texte(verdict.group(1)) == "1 écriture(s) à justifier, 1 paiement(s) absent(s) du relevé, 2 écriture(s) en écart."
    assert 'Paiement absent du relevé du syndic' in texte(depli(page, id2))
    assert 'paiement non imputé ?' in texte(depli(page, id2))

def test_oracle_la_somme_du_solde_et_les_parts_restent_celles_du_moteur(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, db, ids)
    page = page_compte(client, ids)

    phrase = texte(bloc(page, 'conclusion-releve', 'conclusion-ecritures'))
    assert f"Écart de {eur(-3_800)} au relevé du 31/08/2025, dont :" in phrase
    li = {code: texte(m) for code, m in re.findall(r'<li data-testid="part-(\w+)">(.*?)</li>', sans_script(page), re.S)}
    assert f"appels différents du calcul : {sg(300)}" in li['appels']
    assert 'banque' not in li
    assert sg(-4_100) in li['inexplique']

    detail = texte(re.search(r'(?s)data-testid="detail-inexplique">(.*?)</div>', sans_script(page)).group(1))
    assert detail.startswith('Éléments à faire justifier (sans effet sur le montant) :')
    assert 'écriture du 20/08/2025 à justifier' in detail and eur(1_200) in detail
    assert 'paiement du 15/06/2025 absent du relevé' in detail and eur(5_000) in detail
    assert 'écriture du' not in li['inexplique'] and 'absent du relevé' not in li['inexplique']

    assert lire_lignes(page) == [
        ('appel', 35_000, 35_000, 0, None, None, 35_000, 35_000),
        ('paiement', None, None, None, 35_000, None, 0, 0),
        ('releve', None, None, None, None, 0, 0, 0),
        ('appel', 35_300, 35_000, 300, None, None, 35_300, 35_000),
        ('paiement', None, None, None, 20_000, None, 15_300, 15_000),
        ('paiement', None, None, None, 5_000, None, 10_300, 10_000),
        ('appel', 35_000, 35_000, 0, None, None, 45_300, 45_000),
        ('releve', None, None, None, None, 41_200, 45_300, 45_000)]

def test_oracle_export_excel_seconde_feuille(syc):
    """Documentation retirée de la version publique."""
    from openpyxl import load_workbook
    client, db, ids = syc
    saisir_lot(client, db, ids)
    r = client.get(f"/copro/lot/{ids['lot']}/compte.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ['Compte du lot', 'Écritures du syndic']
    lignes = [tuple(c.value for c in row) for row in wb['Écritures du syndic'].iter_rows()]
    en_tete = next(i for i, l in enumerate(lignes) if l[:2] == ('Relevé du', 'Date'))
    attendu = [('31/08/2025', '01/04/2025', 'Appel 2e trimestre', 350.0, None, 'Écart'),
               ('31/08/2025', '03/05/2025', 'Règlement', None, 200.0, 'Pointée'),
               ('31/08/2025', '01/07/2025', 'Appel 3e trimestre', 350.0, None, 'Pointée'),
               ('31/08/2025', '12/08/2025', 'Règlement', None, 100.0, 'Écart'),
               ('31/08/2025', '20/08/2025', 'Frais de relance', 12.0, None, 'À justifier')]
    reel = lignes[en_tete + 1:en_tete + 6]
    assert [l[:6] for l in reel] == attendu
    assert [plat(l[6]) for l in reel] == [plat(c) for _d, _e, c in ETATS_ORACLE]

    assert all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) for l in reel for v in l[3:5])

def test_deux_appels_du_meme_jour_face_a_un_debit_egal_a_leur_total(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 10_000, 10_000)
    poster_appel(client, ids, 2, '2025-04-01', 10_000, 5_000)
    id2 = poster_releve(client, db, ids, '2025-04-30', 35_000)
    assert poster_ecritures(client, id2, '2025-04-30', 35_000, [('2025-04-01', 'Appels du trimestre', 35_000, None)]).status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id2) == [('2025-04-01', 'pointee', 'pointés par le total du 01/04')]
    assert liste(page, id2, 'appel-absent') == []
    assert 'Toutes les écritures du relevé sont pointées.' in texte(page)

def test_deux_debits_du_meme_jour_dont_le_total_differe_passent_un_a_un(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 10_000, 10_000)
    poster_appel(client, ids, 2, '2025-04-01', 10_000, 5_000)
    id2 = poster_releve(client, db, ids, '2025-04-30', 30_000)
    r = poster_ecritures(client, id2, '2025-04-30', 30_000, [('2025-04-01', 'Appel A', 20_000, None), ('2025-04-01', 'Appel B', 10_000, None)])
    assert r.status_code == 302
    assert etats(page_compte(client, ids), id2) == [
        ('2025-04-01', 'pointee', 'Appel n° 1'),
        ('2025-04-01', 'ecart', "Appel n° 2 : 100,00 € au relevé contre 150,00 € sur l'avis")]

def test_periode_du_releve_exclut_l_arrete_precedent_et_inclut_l_arrete(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    for date, montant in (('2025-03-31', 10_000), ('2025-04-01', 11_000), ('2025-04-30', 12_000), ('2025-05-01', 13_000)):
        poster_paiement(client, ids, date, montant)
    id2 = poster_releve(client, db, ids, '2025-04-30', 1_000)
    assert poster_ecritures(client, id2, '2025-04-30', 1_000, [('2025-04-15', 'Frais', 1_000, None)]).status_code == 302
    page = page_compte(client, ids)
    assert liste(page, id2, 'paiement-absent') == [('2025-04-01', 11_000), ('2025-04-30', 12_000)]
    assert liste(page, id2, 'paiement-hors-periode') == [('2025-03-31', 10_000)]
    assert '2025-05-01' not in depli(page, id2)

def test_hors_periode_borne_a_la_fenetre_et_pointable(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    for date, montant in (('2025-02-28', 7_000), ('2025-03-01', 8_000), ('2025-03-25', 9_000)):
        poster_paiement(client, ids, date, montant)
    id2 = poster_releve(client, db, ids, '2025-04-30', 0)
    r = poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-05', 'Règlement', None, 9_000)], precedent='')
    assert r.status_code == 302, corps(r)[:400]
    page = page_compte(client, ids)
    assert etats(page, id2) == [('2025-04-05', 'pointee', 'Paiement du 25/03/2025')]
    assert liste(page, id2, 'paiement-hors-periode') == [('2025-03-01', 8_000)]
    assert liste(page, id2, 'paiement-absent') == []
    assert '2025-02-28' not in depli(page, id2)

def test_paiement_pointe_par_un_releve_anterieur_jamais_repointe(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-02-28', 0)
    poster_paiement(client, ids, '2025-03-25', 9_000)
    id1 = poster_releve(client, db, ids, '2025-03-31', 0)
    id2 = poster_releve(client, db, ids, '2025-04-30', 0)
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-28', 'Règlement', None, 9_000)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-05', 'Règlement', None, 9_000)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id1) == [('2025-03-28', 'pointee', 'Paiement du 25/03/2025')]
    assert etats(page, id2) == [('2025-04-05', 'a_justifier', 'aucun paiement saisi ne correspond')]
    assert liste(page, id2, 'paiement-hors-periode') == []
    assert liste(page, id2, 'paiement-absent') == []

def test_paiement_posterieur_a_l_arrete_jamais_pris_par_le_releve_anterieur(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-02-28', 0)
    poster_paiement(client, ids, '2025-04-02', 9_000)
    id1 = poster_releve(client, db, ids, '2025-03-31', 0)
    id2 = poster_releve(client, db, ids, '2025-04-30', 0)
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-30', 'Règlement', None, 9_000)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-05', 'Règlement', None, 9_000)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id1) == [('2025-03-30', 'a_justifier', 'aucun paiement saisi ne correspond')]
    assert liste(page, id1, 'paiement-absent') == [] and liste(page, id1, 'paiement-hors-periode') == []
    assert etats(page, id2) == [('2025-04-05', 'pointee', 'Paiement du 02/04/2025')]
    assert liste(page, id2, 'paiement-absent') == [] and liste(page, id2, 'paiement-hors-periode') == []

def _appel_a_cheval(client, db, ids):
    """Documentation retirée de la version publique."""
    poster_releve(client, db, ids, '2025-02-28', 0)
    poster_appel(client, ids, 1, '2025-04-01', 30_000, 5_000, emission='2025-03-01')
    return poster_releve(client, db, ids, '2025-03-31', 0), poster_releve(client, db, ids, '2025-04-30', 0)

def test_appel_pointe_par_un_releve_anterieur_jamais_repointe(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id1, id2 = _appel_a_cheval(client, db, ids)
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-02', 'Appel T2', 35_000, None)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-02', 'Appel T2', 35_000, None)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id1) == [('2025-03-02', 'pointee', 'Appel n° 1')]
    assert etats(page, id2) == [('2025-04-02', 'a_justifier', 'aucun appel saisi ne correspond')]
    assert liste(page, id2, 'appel-absent') == []

def test_appel_pris_au_releve_anterieur_jamais_dit_absent(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id1, id2 = _appel_a_cheval(client, db, ids)
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-02', 'Appel T2', 35_000, None)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-15', 'Frais', 1_000, None)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id1) == [('2025-03-02', 'pointee', 'Appel n° 1')]
    assert etats(page, id2) == [('2025-04-15', 'a_justifier', 'aucun appel saisi ne correspond')]
    assert liste(page, id2, 'appel-absent') == []

def test_appel_jamais_debite_absent_au_seul_releve_de_son_exigibilite(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id1, id2 = _appel_a_cheval(client, db, ids)
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-15', 'Divers', None, 1_000)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-04-15', 'Divers', None, 1_000)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert liste(page, id1, 'appel-absent') == []
    assert liste(page, id2, 'appel-absent') == [('2025-04-01', 35_000)]

def test_total_du_meme_jour_ne_reprend_pas_un_appel_pris_au_releve_anterieur(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id1, id2 = _appel_a_cheval(client, db, ids)
    poster_appel(client, ids, 2, '2025-04-01', 15_000, 5_000, emission='2025-03-01')
    assert poster_ecritures(client, id1, '2025-03-31', 0, [('2025-03-02', 'Appel T2', 35_000, None)], precedent='').status_code == 302
    assert poster_ecritures(client, id2, '2025-04-30', 0, [('2025-03-01', 'Appel T2', 35_000, None),
                                                           ('2025-03-01', 'Appel travaux', 20_000, None)], precedent='').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id1) == [('2025-03-02', 'pointee', 'Appel n° 1')]
    assert etats(page, id2) == [('2025-03-01', 'a_justifier', 'aucun appel saisi ne correspond'),
                                ('2025-03-01', 'pointee', 'Appel n° 2')]
    assert liste(page, id2, 'appel-absent') == []

def test_deux_appels_de_meme_montant_a_10_et_20_jours_sont_pointes_chacun_une_fois(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-11', 25_000, 10_000)
    poster_appel(client, ids, 2, '2025-04-21', 25_000, 10_000)
    id2 = poster_releve(client, db, ids, '2025-04-30', 70_000)
    r = poster_ecritures(client, id2, '2025-04-30', 70_000, [('2025-04-01', 'Appel', 35_000, None), ('2025-04-01', 'Appel', 35_000, None)])
    assert r.status_code == 302
    assert etats(page_compte(client, ids), id2) == [('2025-04-01', 'pointee', 'Appel n° 1'), ('2025-04-01', 'pointee', 'Appel n° 2')]

def test_deux_appels_a_15_jours_de_part_et_d_autre_restent_a_justifier_sans_etre_consommes(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 25_000, 10_000)
    poster_appel(client, ids, 2, '2025-05-01', 25_000, 10_000)
    id2 = poster_releve(client, db, ids, '2025-05-31', 35_000)
    assert poster_ecritures(client, id2, '2025-05-31', 35_000, [('2025-04-16', 'Appel', 35_000, None)]).status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id2) == [('2025-04-16', 'a_justifier', 'plusieurs appels possibles : Appel n° 1, Appel n° 2')]
    assert liste(page, id2, 'appel-absent') == [('2025-04-01', 35_000), ('2025-05-01', 35_000)]

def test_debit_sans_appel_de_meme_montant_face_a_deux_appels_dans_la_fenetre_reste_a_justifier(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 25_000, 10_000)
    poster_appel(client, ids, 2, '2025-05-01', 25_000, 15_000)
    id2 = poster_releve(client, db, ids, '2025-05-31', 30_000)
    assert poster_ecritures(client, id2, '2025-05-31', 30_000, [('2025-04-10', 'Appel', 30_000, None)]).status_code == 302
    page = page_compte(client, ids)
    assert etats(page, id2) == [('2025-04-10', 'a_justifier', 'plusieurs appels possibles : Appel n° 1, Appel n° 2')]
    assert liste(page, id2, 'appel-absent') == [('2025-04-01', 35_000), ('2025-05-01', 40_000)]

@pytest.mark.parametrize('date_ecriture, date_appel, attendu', [
    ('2025-04-01', '2025-05-02', ('pointee', 'Appel n° 1')),
    ('2025-04-01', '2025-05-03', ('a_justifier', 'aucun appel saisi ne correspond')),
    ('2025-05-02', '2025-04-01', ('pointee', 'Appel n° 1')),
    ('2025-05-03', '2025-04-01', ('a_justifier', 'aucun appel saisi ne correspond')),
])
def test_bornes_de_31_et_32_jours(syc, date_ecriture, date_appel, attendu):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, date_appel, 25_000, 10_000)
    id2 = poster_releve(client, db, ids, '2025-05-31', 35_000)
    assert poster_ecritures(client, id2, '2025-05-31', 35_000, [(date_ecriture, 'Appel', 35_000, None)]).status_code == 302
    assert etats(page_compte(client, ids), id2) == [(date_ecriture, attendu[0], attendu[1])]

def _e(i, date, debit=0, credit=0):
    return {'id_ecriture': i, 'date_ecriture': date, 'libelle': '', 'debit_centimes': debit, 'credit_centimes': credit}

def _a(i, rang, exig, total, emission=None):
    return {'id_appel': i, 'rang': rang, 'date_emission': emission, 'date_exigibilite': exig, 'total_annonce_centimes': total}

def _p(i, date, montant):
    return {'id_paiement': i, 'date_paiement': date, 'montant_centimes': montant}

def _sortie(res):
    return [(l['id_ecriture'], l['etat'], plat(l['cause'])) for l in res['ecritures']]

def test_fonction_pure_fenetre_nommee_et_credits_a_31_et_32_jours():
    """Documentation retirée de la version publique."""
    assert cc.FENETRE_POINTAGE_JOURS == 31
    res = cc.pointer_releve([_e(1, '2025-04-01', credit=20_000)], [], [_p(1, '2025-05-02', 20_000)], [], '2025-04-01', '2025-06-30')
    assert _sortie(res) == [(1, 'pointee', 'Paiement du 02/05/2025')]
    res = cc.pointer_releve([_e(1, '2025-04-01', credit=20_000)], [], [_p(1, '2025-05-03', 20_000)], [], '2025-04-01', '2025-06-30')
    assert _sortie(res) == [(1, 'a_justifier', 'aucun paiement saisi ne correspond')]

def test_fonction_pure_debit_et_credit_ne_se_croisent_pas():
    """Documentation retirée de la version publique."""
    res = cc.pointer_releve([_e(1, '2025-04-01', debit=20_000)], [], [_p(1, '2025-04-01', 20_000)], [], '2025-04-01', '2025-04-30')
    assert _sortie(res) == [(1, 'a_justifier', 'aucun appel saisi ne correspond')]
    assert [p['id_paiement'] for p in res['paiements_absents']] == [1]
    res = cc.pointer_releve([_e(1, '2025-04-01', credit=35_000)], [_a(1, 1, '2025-04-01', 35_000)], [], [], '2025-04-01', '2025-04-30')
    assert _sortie(res) == [(1, 'a_justifier', 'aucun paiement saisi ne correspond')]
    assert [a['id_appel'] for a in res['appels_absents']] == [1]

def test_fonction_pure_un_appel_n_est_jamais_pointe_deux_fois():
    """Documentation retirée de la version publique."""
    res = cc.pointer_releve([_e(1, '2025-04-01', debit=35_000), _e(2, '2025-04-02', debit=35_000)],
                            [_a(1, 1, '2025-04-01', 35_000)], [], [], '2025-04-01', '2025-04-30')
    assert _sortie(res) == [(1, 'pointee', 'Appel n° 1'), (2, 'a_justifier', 'aucun appel saisi ne correspond')]

def test_fonction_pure_credit_et_debit_bancaire_non_saisi():
    """Documentation retirée de la version publique."""
    debit = {'id_ligne': 'RB-9', 'date_operation': '2025-04-10', 'libelle': 'PRLV SYNDIC', 'montant_centimes': 10_000}
    res = cc.pointer_releve([_e(1, '2025-04-12', credit=10_000)], [], [], [debit], '2025-04-01', '2025-04-30')
    assert _sortie(res) == [(1, 'ecart', 'payé en banque, non saisi comme paiement dans le logiciel')]
    autre = dict(debit, id_ligne='RB-10', date_operation='2025-04-14')
    res = cc.pointer_releve([_e(1, '2025-04-12', credit=10_000)], [], [], [debit, autre], '2025-04-01', '2025-04-30')
    assert _sortie(res)[0][:2] == (1, 'a_justifier')

def _releve_simple(client, db, ids):
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 25_000, 10_000)
    return poster_releve(client, db, ids, '2025-04-30', 5_000)

def test_somme_differente_refus_422_qui_cite_les_cinq_montants_et_n_ecrit_rien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    avant = empreinte(db)
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, [('2025-04-01', 'Appel du trimestre', 10_000, None)], precedent='0')
    assert r.status_code == 422
    page = corps(r)
    assert ("Le solde précédent (0,00 €) plus les écritures (100,00 € au débit, 0,00 € au crédit) donne 100,00 €, et non le solde "
            "imprimé 50,00 €. Vérifiez la saisie, ou cochez la case.") in texte(page)
    case = bloc(page, 'case-somme-ecritures', 'form-ecritures-fin')
    assert 'name="somme_confirmee" value="10000:5000"' in case
    assert '100,00 €' in texte(case) and '50,00 €' in texte(case)
    assert 'value="Appel du trimestre"' in page and 'value="2025-04-01"' in page
    assert empreinte(db) == avant

def test_case_cochee_enregistre_et_l_alerte_apparait_a_l_ecran_controle(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    lignes = [('2025-04-01', 'Appel du trimestre', 10_000, None)]
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, lignes, precedent='0', confirme='9999:5000')
    assert r.status_code == 422 and ecritures_en_base(db, id2) == []
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, lignes, precedent='0', confirme='10000:5000')
    assert r.status_code == 302
    assert ecritures_en_base(db, id2) == [('2025-04-01', 'Appel du trimestre', 10_000, 0)]
    controle = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert 'data-code="releve_ecritures_incoherentes"' in controle

    r = poster_ecritures(client, id2, '2025-04-30', 5_000, [('2025-04-01', 'Appel du trimestre', 20_000, None)], precedent='0',
                         confirme='10000:5000')
    assert r.status_code == 422
    assert ecritures_en_base(db, id2) == [('2025-04-01', 'Appel du trimestre', 10_000, 0)]

def test_sans_solde_precedent_aucun_refus_mais_le_releve_n_est_jamais_conforme(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 25_000, 10_000)
    id2 = poster_releve(client, db, ids, '2025-04-30', 35_000)
    lignes = [('2025-04-01', 'Appel du trimestre', 35_000, None)]
    assert 'conforme' in texte(bloc(page_compte(client, ids), 'conclusion-releve', 'conclusion-paiements'))
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, [('2025-04-01', 'Appel du trimestre', 99_999, None)], precedent='')
    assert r.status_code == 302

    m = re.search(r'(?s)data-testid="message-solde-precedent">(.*?)</p>', corps(client.get(f'/copro/releve/{id2}/ecritures')))
    assert m and "Solde précédent non saisi : la somme des écritures n'est pas vérifiée" in texte(m.group(1))

    assert 'data-code="releve_ecritures_incoherentes"' not in corps(client.get(f"/copro/lot/{ids['lot']}"))
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, lignes, precedent='')
    assert r.status_code == 302
    page = page_compte(client, ids)
    phrase = texte(bloc(page, 'conclusion-releve', 'conclusion-paiements'))
    assert 'écritures non vérifiées : solde précédent non saisi' in phrase and 'conforme' not in phrase
    assert 'data-code="releve_ecritures_incoherentes"' not in corps(client.get(f"/copro/lot/{ids['lot']}"))
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, lignes, precedent='0')
    assert r.status_code == 302
    page = page_compte(client, ids)
    assert 'Le relevé du syndic du 30/04/2025 est conforme.' in texte(bloc(page, 'conclusion-releve', 'conclusion-paiements'))
    assert 'Toutes les écritures du relevé sont pointées.' in texte(page)

    assert re.search(r'name="solde_precedent_centimes"[^>]*value="0,00"', corps(client.get(f'/copro/releve/{id2}/ecritures')))

def test_ecriture_refusee_aucune_ecriture_de_plus_et_toutes_les_valeurs_reaffichees(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    bonne = [('2025-04-01', 'Appel du trimestre', 5_000, None)]
    assert poster_ecritures(client, id2, '2025-04-30', 5_000, bonne).status_code == 302
    avant = empreinte(db)
    lignes = [('2025-04-01', 'Première', 1_000, None), ('2025-04-02', 'Deuxième', None, 1_000), ('', '', None, None),
              ('2025-04-03', 'Quatrième', 1_000, 1_000)]
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, lignes)
    assert r.status_code == 422
    page = corps(r)
    assert 'Écriture n° 4 :' in texte(page)
    for valeur in ('Première', 'Deuxième', 'Quatrième'):
        assert f'value="{valeur}"' in page
    assert empreinte(db) == avant
    for fautive, mot in ((('2025-04-05', 'Sans date', None, None), 'Écriture n° 1 :'),
                         (('', 'Sans date', 1_000, None), 'Écriture n° 1 :')):
        r = poster_ecritures(client, id2, '2025-04-30', 5_000, [fautive])
        assert r.status_code == 422 and mot in texte(corps(r))
    assert empreinte(db) == avant

    r = poster_ecritures(client, id2, '2025-04-30', 3_000, [('2025-04-01', 'A', 1_000, None), ('', '', None, None),
                                                          ('2025-04-02', 'B', 1_000, None), ('2025-04-03', 'C', 1_000, None)])
    assert r.status_code == 302 and len(ecritures_en_base(db, id2)) == 3

def test_ajouter_des_lignes_sans_javascript_et_plafond_de_200(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    avant = empreinte(db)
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, [], nb=10, geste='ajouter')
    page = corps(r)
    assert r.status_code == 200 and 'name="e20_date"' in page and 'name="e21_date"' not in page
    assert empreinte(db) == avant
    assert corps(client.get(f'/copro/releve/{id2}/ecritures')).count('name="e10_date"') == 1
    assert 'name="e11_date"' not in corps(client.get(f'/copro/releve/{id2}/ecritures'))
    lignes = [('2025-04-01', f'L{i}', 1, None) for i in range(201)]

    r = poster_ecritures(client, id2, '2025-04-30', 201, lignes, nb=201)
    assert r.status_code == 422 and ecritures_en_base(db, id2) == []
    assert 'Au plus 200 écritures par relevé (201 saisies).' in texte(corps(r))

def test_remplacement_exact_pieces_intactes_et_suppression_en_cascade(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    c = ouvrir(db)
    c.execute("INSERT INTO copro_pieces (objet, id_objet, role, id_document) VALUES ('releve', ?, 'releve', 'DOC-C2')", (id2,))
    c.commit()
    c.close()

    def pieces_du_releve():
        c = ouvrir(db)
        try:
            return c.execute("SELECT COUNT(*) FROM copro_pieces WHERE objet = 'releve' AND id_objet = ?", (id2,)).fetchone()[0]
        finally:
            c.close()
    assert poster_ecritures(client, id2, '2025-04-30', 3_000, [('2025-04-01', 'A', 1_000, None), ('2025-04-02', 'B', 1_000, None),
                                                              ('2025-04-03', 'C', 1_000, None)]).status_code == 302
    assert len(ecritures_en_base(db, id2)) == 3
    assert pieces_du_releve() == 1
    avant = empreinte(db, exclure=('copro_releve_lignes', 'copro_releves'))
    assert poster_ecritures(client, id2, '2025-04-30', 1_500, [('2025-04-10', 'D', None, 500), ('2025-04-11', 'E', 2_000, None)]
                            ).status_code == 302
    assert ecritures_en_base(db, id2) == [('2025-04-10', 'D', 0, 500), ('2025-04-11', 'E', 2_000, 0)]
    assert empreinte(db, exclure=('copro_releve_lignes', 'copro_releves')) == avant
    assert pieces_du_releve() == 1

    r = client.post(f'/copro/releve/{id2}/modifier', data={'date_arrete': '2025-04-30', 'solde_annonce_centimes': '15,00', 'id_document': ''})
    assert r.status_code == 302
    c = ouvrir(db)
    assert c.execute("SELECT solde_precedent_centimes FROM copro_releves WHERE id_releve = ?", (id2,)).fetchone()[0] == 0
    c.close()
    r = client.post(f'/copro/releve/{id2}/supprimer')
    assert r.status_code == 302
    assert ecritures_en_base(db, id2) == []
    c = ouvrir(db)
    assert c.execute("SELECT COUNT(*) FROM copro_releve_lignes").fetchone()[0] == 0
    c.close()

ID_MIGRATION = '20261210_copro_releve_lignes'

PRESENTES = ('ID_MIGRATION_CPT2_REMISE', 'MIGRATION_ID_IR4', 'ID_MIGRATION_DEC5_RELEVES', 'MIGRATION_ID_IR4B',
             'ID_MIGRATION_ENT_REPRISE_RATTACHEMENT', 'MIGRATION_ID_REG1', 'ID_MIGRATION_FONC1B_COMMUNICATIONS',
             'ID_MIGRATION_FONC1B_BIENS_BAUX')

def test_migration_inscrite_une_fois_apres_toutes_les_entrees_presentes():
    """Documentation retirée de la version publique."""
    ids = [m[0] for m in schema.MIGRATIONS_VERSIONNEES]
    assert ids.count(ID_MIGRATION) == 1 and cc.MIGRATION_ID_RELEVE_LIGNES == ID_MIGRATION
    rang = ids.index(ID_MIGRATION)
    entree = schema.MIGRATIONS_VERSIONNEES[rang]
    assert entree[1] is cc.migrer_copro_releve_lignes and entree[2] is False
    for nom in PRESENTES:
        assert ids.index(getattr(schema, nom)) < rang, nom
    assert ids.index(cc.MIGRATION_ID) < rang

def test_base_neuve_table_colonne_zero_ligne_et_trace(db_test):
    """Documentation retirée de la version publique."""
    c = ouvrir(db_test)
    try:
        colonnes = [r[1] for r in c.execute("PRAGMA table_info(copro_releve_lignes)").fetchall()]
        assert colonnes == ['id_ecriture', 'id_releve', 'date_ecriture', 'libelle', 'debit_centimes', 'credit_centimes']
        assert 'solde_precedent_centimes' in [r[1] for r in c.execute("PRAGMA table_info(copro_releves)").fetchall()]
        assert c.execute("SELECT COUNT(*) FROM copro_releve_lignes").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (ID_MIGRATION,)).fetchone()[0] == 1

        c.execute("INSERT INTO copro_coproprietes (nom) VALUES ('X')")
        c.execute("INSERT INTO copro_lots (id_copro, numero_lot) VALUES (1, '1')")
        c.execute("INSERT INTO copro_releves (id_lot, date_arrete, solde_annonce_centimes) VALUES (1, '2025-01-31', 0)")
        for valeurs in (('2025-01-05', 100, 100), ('2025-01-05', 0, 0), ('2025-01-05', -5, 100), ('2025-01-05', 100, -5),
                        ('05/01/2025', 100, 0)):
            with pytest.raises(sqlite3.IntegrityError):
                c.execute("INSERT INTO copro_releve_lignes (id_releve, date_ecriture, debit_centimes, credit_centimes) VALUES (1, ?, ?, ?)", valeurs)
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO copro_releve_lignes (id_releve, date_ecriture, debit_centimes) VALUES (99, '2025-01-05', 100)")
        assert c.execute("SELECT solde_precedent_centimes FROM copro_releves").fetchone()[0] is None
    finally:
        c.rollback()
        c.close()

def test_migration_rejouee_ne_change_rien(db_test):
    """Documentation retirée de la version publique."""
    c = ouvrir(db_test)
    try:
        avant_sql = c.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()
    finally:
        c.close()
    avant = empreinte(db_test, exclure=('schema_migrations',))
    c = ouvrir(db_test)
    try:
        cc.migrer_copro_releve_lignes(c)
        cc.migrer_copro_releve_lignes(c)
        schema._appliquer_migrations_versionnees(c)
        c.commit()
        apres_sql = c.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()
    finally:
        c.close()
    assert [tuple(r) for r in apres_sql] == [tuple(r) for r in avant_sql]
    assert empreinte(db_test, exclure=('schema_migrations',)) == avant

def test_copie_fictive_d_avant_la_migration_colonne_ajoutee_null_aucune_ligne_modifiee(tmp_path, monkeypatch):
    """Documentation retirée de la version publique."""
    chemin = tmp_path / 'avant_c2.db'
    c = sqlite3.connect(chemin)
    monkeypatch.setattr(schema, 'MIGRATIONS_VERSIONNEES', [(cc.MIGRATION_ID, cc.migrer_copro_controle, False)])
    schema._appliquer_migrations_versionnees(c)
    c.execute("INSERT INTO copro_coproprietes (nom) VALUES ('Fictive')")
    c.execute("INSERT INTO copro_lots (id_copro, numero_lot) VALUES (1, '1')")
    c.execute("INSERT INTO copro_releves (id_lot, date_arrete, solde_annonce_centimes) VALUES (1, '2025-03-01', 0), (1, '2025-08-31', 12345)")
    c.commit()
    assert 'solde_precedent_centimes' not in [r[1] for r in c.execute("PRAGMA table_info(copro_releves)").fetchall()]
    tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' AND name <> 'schema_migrations'").fetchall()]
    colonnes = {t: [r[1] for r in c.execute(f'PRAGMA table_info("{t}")').fetchall()] for t in tables}
    avant = {t: c.execute(f'SELECT {", ".join(colonnes[t])} FROM "{t}"').fetchall() for t in tables}
    monkeypatch.setattr(schema, 'MIGRATIONS_VERSIONNEES', [(cc.MIGRATION_ID, cc.migrer_copro_controle, False),
                                                           (ID_MIGRATION, cc.migrer_copro_releve_lignes, False)])
    schema._appliquer_migrations_versionnees(c)
    c.commit()
    for t in tables:
        assert c.execute(f'SELECT {", ".join(colonnes[t])} FROM "{t}"').fetchall() == avant[t], t
    assert [r[0] for r in c.execute("SELECT solde_precedent_centimes FROM copro_releves ORDER BY id_releve").fetchall()] == [None, None]
    assert c.execute("SELECT COUNT(*) FROM copro_releve_lignes").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (ID_MIGRATION,)).fetchone()[0] == 1
    c.close()

def test_sans_ecriture_la_page_compte_et_l_ecran_controle_sont_ceux_de_c1(syc):
    """Documentation retirée de la version publique."""
    from openpyxl import load_workbook
    client, db, ids = syc
    saisir_lot(client, db, ids, avec_ecritures=False)
    page = page_compte(client, ids)
    assert 'data-testid="ecritures-releve-' not in page and 'data-testid="conclusion-ecritures"' not in page

    phrase = texte(bloc(page, 'conclusion-releve', 'conclusion-paiements').split('>', 1)[1])
    assert phrase.startswith(f"Écart de {eur(-3_800)} au relevé du 31/08/2025, dont :")
    for zone in (bloc(page, 'table-compte-lot', 'conclusion-compte'), bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')):
        assert 'écriture' not in texte(zone).replace('Saisir les écritures', '').lower()
    controle = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert 'écriture' not in texte(bloc(controle, 'bloc-compte', 'bloc-pieces')).replace('Saisir les écritures', '').lower()
    assert 'data-code="releve_ecritures_incoherentes"' not in controle
    assert controle.count('data-testid="saisir-ecritures-') == 2 and page.count('data-testid="saisir-ecritures-') == 2
    wb = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
    assert wb.sheetnames == ['Compte du lot']

def test_garde_404_et_ecran_de_saisie(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    assert client.get('/copro/releve/99999/ecritures').status_code == 404
    assert client.post('/copro/releve/99999/ecritures', data={'date_arrete': '2025-01-01'}).status_code == 404
    id2 = _releve_simple(client, db, ids)
    page = corps(client.get(f'/copro/releve/{id2}/ecritures'))
    assert all(f'name="e{i}_date"' in page for i in range(1, 11)) and 'name="e11_date"' not in page
    assert "Solde précédent non saisi : la somme des écritures n'est pas vérifiée" in texte(page)
    zone = bloc(page, 'form-ecritures', 'form-ecritures-fin')
    assert len(re.findall(r'class="[^"]*\bbtn-primary\b', zone)) == 1
    assert 'Enregistrer les écritures' in texte(zone)
    vu = texte(aides_html.sans_elements(page, ('style',)))
    assert not MOTS_INTERDITS.search(vu) and not MOTS_INTERNES.search(vu)
    assert not re.search(r'style="[^"]*#[0-9a-fA-F]{3,6}', page.split('data-testid="form-ecritures"')[1])

def test_ecrans_avec_ecritures_vocabulaire_et_aucun_bouton_plein_neuf(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, db, ids)
    page = page_compte(client, ids)
    vu = texte(page)
    assert not MOTS_INTERDITS.search(vu)
    assert not MOTS_INTERNES.search(texte(depli(page, 2)))
    assert 'btn-primary' not in depli(page, 2) and 'btn-primary' not in bloc(page, 'table-compte-lot', 'conclusion-compte')
    ancres = re.findall(r'<a[^>]*data-testid="saisir-ecritures-\d+"[^>]*>', corps(client.get(f"/copro/lot/{ids['lot']}")) + page)
    assert len(ancres) == 4
    for ancre in ancres:
        assert 'btn-primary' not in ancre and 'btn-outline-secondary' in ancre

CAUSE_BANQUE = 'payé en banque, non saisi comme paiement dans le logiciel'
CAUSE_AUCUN = 'aucun paiement saisi ne correspond'
TITRE_DETAIL = 'Éléments à faire justifier (sans effet sur le montant) :'
PHRASE_SOMME_DIFFERE = 'La somme des écritures diffère du solde imprimé : à vérifier.'
PHRASE_NON_VERIFIEES = 'Écritures non vérifiées : solde précédent non saisi.'
PHRASE_SANS_ECRITURE = 'Aucune écriture saisie : seule la somme est vérifiée.'
PRECISION = '(solde seul : aucune écriture saisie)'

def ajouter_debit_banque(db, ident, date, montant):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) "
              "VALUES (?, ?, 'PRLV SYNDIC TEST', ?, 'credit', ?)", (ident, date, -montant, SOC))
    c.commit()
    c.close()

def second_lot(db, ids):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    lot_b = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='13', designation='Second appartement')
    cc.definir_tantiemes(c, lot_b, ids['cG'], 100)
    cc.definir_tantiemes(c, lot_b, ids['cA'], 50)
    c.commit()
    c.close()
    return dict(ids, lot=lot_b)

def element(page, testid, balise='p'):
    """Documentation retirée de la version publique."""
    m = re.search(r'(?s)<%s\b[^>]*data-testid="%s"[^>]*>(.*?)</%s>' % (balise, testid, balise), sans_script(page))
    assert m, f"élément {testid} absent"
    return texte(m.group(1))

def releve_propre(client, db, ids):
    """Documentation retirée de la version publique."""
    poster_releve(client, db, ids, '2025-03-31', 0)
    poster_appel(client, ids, 1, '2025-04-01', 25_000, 10_000)
    return poster_releve(client, db, ids, '2025-04-30', 35_000)

def test_prod1_fonction_pure_debits_pris_transmis_et_rendus():
    """Documentation retirée de la version publique."""
    debit = {'id_ligne': 'RB-9', 'date_operation': '2025-04-10', 'libelle': 'PRLV SYNDIC', 'montant_centimes': 10_000}
    res = cc.pointer_releve([_e(1, '2025-04-12', credit=10_000)], [], [], [debit], '2025-04-01', '2025-04-30')
    assert _sortie(res) == [(1, 'ecart', CAUSE_BANQUE)] and res['debits_pris'] == ['RB-9']
    res = cc.pointer_releve([_e(1, '2025-04-12', credit=10_000)], [], [], [debit], '2025-04-01', '2025-04-30',
                            deja_pris_debits={'RB-9'})
    assert _sortie(res) == [(1, 'a_justifier', CAUSE_AUCUN)] and res['debits_pris'] == ['RB-9']

def test_prod1_un_debit_n_explique_qu_une_ecriture_d_un_releve_a_l_autre(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    r1 = poster_releve(client, db, ids, '2025-08-15', -10_000)
    r2 = poster_releve(client, db, ids, '2025-08-31', -20_000)
    assert poster_ecritures(client, r1, '2025-08-15', -10_000, [('2025-08-12', 'Règlement', None, 10_000)],
                            precedent='0').status_code == 302
    assert poster_ecritures(client, r2, '2025-08-31', -20_000, [('2025-08-20', 'Règlement', None, 10_000)],
                            precedent='-100,00').status_code == 302
    page = page_compte(client, ids)
    assert etats(page, r1) == [('2025-08-12', 'ecart', CAUSE_BANQUE)]
    assert etats(page, r2) == [('2025-08-20', 'a_justifier', CAUSE_AUCUN)]

def test_prod1bis_un_debit_n_explique_qu_une_ecriture_dans_toute_la_societe(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    ra = poster_releve(client, db, ids, '2025-08-15', -10_000)
    rb = poster_releve(client, db, ids_b, '2025-08-31', -10_000)
    assert poster_ecritures(client, ra, '2025-08-15', -10_000, [('2025-08-12', 'Règlement', None, 10_000)],
                            precedent='0').status_code == 302
    assert poster_ecritures(client, rb, '2025-08-31', -10_000, [('2025-08-20', 'Règlement', None, 10_000)],
                            precedent='0').status_code == 302
    assert etats(page_compte(client, ids), ra) == [('2025-08-12', 'ecart', CAUSE_BANQUE)]
    assert etats(page_compte(client, ids_b), rb) == [('2025-08-20', 'a_justifier', CAUSE_AUCUN)]

@pytest.mark.parametrize('date_debit, etat, cause', [('2024-12-30', 'a_justifier', CAUSE_AUCUN),
                                                     ('2024-12-31', 'a_justifier', CAUSE_AUCUN),
                                                     ('2025-01-01', 'ecart', CAUSE_BANQUE)])
def test_prod1ter_debit_d_avant_le_report_initial_jamais_pris_pour_pointer(syc, date_debit, etat, cause):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2024-12-31', 80_000)
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    id2 = poster_releve(client, db, ids, '2025-01-31', 85_000)
    ajouter_debit_banque(db, 'RB-3', date_debit, 30_000)
    r = poster_ecritures(client, id2, '2025-01-31', 85_000, [('2025-01-05', 'Règlement', None, 30_000)], precedent='')
    assert r.status_code == 302
    assert etats(page_compte(client, ids), id2) == [('2025-01-05', etat, cause)]

def test_prod1ter_la_borne_du_report_d_un_autre_lot_vaut_aussi_pour_le_partage_des_debits(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_releve(client, db, ids_b, '2024-12-31', 80_000)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-01-15', 85_000)
    ra = poster_releve(client, db, ids, '2025-01-31', -30_000)
    ajouter_debit_banque(db, 'RB-3', '2024-12-30', 30_000)
    assert poster_ecritures(client, rb, '2025-01-15', 85_000, [('2025-01-05', 'Règlement', None, 30_000)],
                            precedent='').status_code == 302
    assert poster_ecritures(client, ra, '2025-01-31', -30_000, [('2025-01-02', 'Règlement', None, 30_000)],
                            precedent='0').status_code == 302
    assert etats(page_compte(client, ids), ra) == [('2025-01-02', 'ecart', CAUSE_BANQUE)]
    assert etats(page_compte(client, ids_b), rb) == [('2025-01-05', 'a_justifier', CAUSE_AUCUN)]

def releve_prod2(client, db, ids):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    id_r = poster_releve(client, db, ids, '2025-04-30', 120_000)
    lignes = [('2025-04-01', 'Appel du trimestre', 50_000, None), ('2025-04-10', 'Règlement', None, 30_000)]
    assert poster_ecritures(client, id_r, '2025-04-30', 120_000, lignes, precedent='1000,00').status_code == 302
    return id_r

def modifier_releve_ordinaire(client, ids, id_r, solde, confirme=None):
    d = {'id_lot': str(ids['lot']), 'date_arrete': '2025-04-30', 'solde_annonce_centimes': solde, 'id_document': ''}
    if confirme:
        d['somme_confirmee'] = confirme
    return client.post(f'/copro/releve/{id_r}/modifier', data=d)

def test_prod2_modification_ordinaire_refusee_sans_la_case_et_rien_n_est_ecrit(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_prod2(client, db, ids)
    avant = empreinte(db)
    r = modifier_releve_ordinaire(client, ids, id_r, '1250,00')
    assert r.status_code == 422
    page = corps(r)
    assert 'name="somme_confirmee" value="120000:125000"' in page
    assert f'action="/copro/releve/{id_r}/ecritures"' in page
    vu = texte(page)
    assert '1 250,00 €' in vu and '1 200,00 €' in vu

    assert ('Le solde précédent (1 000,00 €) plus les écritures (500,00 € au débit, 300,00 € au crédit) donne 1 200,00 €, '
            'et non le solde imprimé 1 250,00 €.') in vu
    assert 'value="1250,00"' in page and 'value="Appel du trimestre"' in page
    assert empreinte(db) == avant
    r = modifier_releve_ordinaire(client, ids, id_r, '1250,00', confirme='120000:125001')
    assert r.status_code == 422 and empreinte(db) == avant

def test_couple_confirme_porte_le_solde_precedent(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_prod2(client, db, ids)
    lignes = [('2025-04-01', 'Appel du trimestre', 50_000, None), ('2025-04-10', 'Règlement', None, 30_000)]
    r = poster_ecritures(client, id_r, '2025-04-30', 120_000, lignes, precedent='10,00')
    assert r.status_code == 422 and 'name="somme_confirmee" value="21000:120000"' in corps(r)
    assert poster_ecritures(client, id_r, '2025-04-30', 120_000, lignes, precedent='10,00', confirme='21000:120000').status_code == 302
    avant = empreinte(db)
    r = poster_ecritures(client, id_r, '2025-04-30', 120_000, lignes, precedent='20,00', confirme='21000:120000')
    assert r.status_code == 422 and 'name="somme_confirmee" value="22000:120000"' in corps(r)
    assert empreinte(db) == avant

def test_prod2_modification_ordinaire_avec_le_bon_couple_enregistre_et_l_alerte_est_neutre(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_prod2(client, db, ids)
    r = modifier_releve_ordinaire(client, ids, id_r, '1250,00', confirme='120000:125000')
    assert r.status_code == 302
    controle = corps(client.get(f"/copro/lot/{ids['lot']}"))
    m = re.search(r'(?s)<li data-code="releve_ecritures_incoherentes">(.*?)</li>', controle)
    assert m, "alerte absente"
    alerte = texte(m.group(1))
    assert alerte.endswith('et non le solde imprimé 1 250,00 € : à vérifier.') and 'confirmée' not in alerte
    assert 'donne 1 200,00 €' in alerte
    assert element(page_compte(client, ids), 'conclusion-verification') == PHRASE_SOMME_DIFFERE

def test_prod2_creation_d_un_releve_ecrit_un_precedent_null_et_ne_refuse_rien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    r = client.post('/copro/creer/releve', data={'id_lot': str(ids['lot']), 'date_arrete': '2025-03-31',
                                                 'solde_annonce_centimes': '10,00', 'solde_precedent_centimes': '5,00'})
    assert r.status_code == 302
    r = client.post(f"/copro/lot/{ids['lot']}/releve/nouveau", data={'date_arrete': '2025-04-30', 'solde_annonce_centimes': '20,00',
                                                                    'solde_precedent_centimes': '5,00'})
    assert r.status_code == 302
    c = ouvrir(db)
    try:
        assert [tuple(x) for x in c.execute("SELECT date_arrete, solde_precedent_centimes FROM copro_releves "
                                            "ORDER BY date_arrete").fetchall()] == [('2025-03-31', None), ('2025-04-30', None)]
    finally:
        c.close()

def _compte_prod3():
    """Documentation retirée de la version publique."""
    base = {'solde_annonce_centimes': 80_000, 'solde_recu_centimes': 80_000, 'solde_recalcule_centimes': 80_000,
            'ecart_releve_centimes': 0, 'est_report_initial': True, 'verifie': False, 'lecture': 'exigibilite'}
    releves = [dict(base, id_releve=1, date_arrete='2024-12-31'),
               dict(base, id_releve=2, date_arrete='2025-03-31', solde_annonce_centimes=85_000, solde_recu_centimes=115_000,
                    solde_recalcule_centimes=115_000, ecart_releve_centimes=-30_000, est_report_initial=False, verifie=True)]
    return {'releves': releves, 'evenements': [], 'incomplet': False, 'solde_recalcule_centimes': 115_000,
            'date_solde': '2025-03-31'}

DEBITS_PROD3 = [('2024-12-31', 0), ('2025-01-01', -30_000), ('2023-12-15', 0)]

@pytest.mark.parametrize('date_debit, banque', DEBITS_PROD3)
def test_prod3_fonction_pure_banque_ne_prend_que_les_debits_apres_le_report(date_debit, banque):
    """Documentation retirée de la version publique."""
    debit = {'id_ligne': 'RB-3', 'date_operation': date_debit, 'libelle': 'PRLV SYNDIC', 'montant_centimes': 30_000}
    res = cc.conclusion_compte(_compte_prod3(), [], [debit])
    assert res['parts'] == {'appels': 0, 'banque': banque, 'inexplique': -30_000 - banque}

@pytest.mark.parametrize('date_debit, banque', DEBITS_PROD3)
def test_prod3_vrai_chemin_banque_ne_prend_que_les_debits_apres_le_report(syc, date_debit, banque):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_releve(client, db, ids, '2024-12-31', 80_000)
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_releve(client, db, ids, '2025-03-31', 85_000)
    ajouter_debit_banque(db, 'RB-3', date_debit, 30_000)
    page = page_compte(client, ids)
    li = {code: texte(m) for code, m in re.findall(r'<li data-testid="part-(\w+)">(.*?)</li>', sans_script(page), re.S)}
    if banque:
        assert '−300,00 €' in li['banque'] and 'inexplique' not in li
    else:
        assert 'banque' not in li and '−300,00 €' in li['inexplique']

ELEMENTS_CONCLUSION = re.compile(r'(?s)<(p|li|div)\b[^>]*data-testid="(conclusion-releve|part-\w+|detail-inexplique|conclusion-ecritures|'
                                 r'conclusion-verification|conclusion-paiements)"[^>]*>(.*?)</\1>')

def conclusion_ecran(page):
    """Documentation retirée de la version publique."""
    zone = bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')
    return [(m.group(2), texte(m.group(3))) for m in ELEMENTS_CONCLUSION.finditer(zone)]

def conclusion_classeur(client, ids):
    """Documentation retirée de la version publique."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
    colonne = [row[0] for row in wb['Compte du lot'].iter_rows(values_only=True)]
    sortie = []
    for valeur in colonne[colonne.index('Conclusion') + 1:]:
        if valeur is None:
            break
        sortie.append(plat(str(valeur)))
    return sortie

def etats_classeur(client, ids):
    """Documentation retirée de la version publique."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
    return [(ligne[5], ligne[6]) for ligne in wb['Écritures du syndic'].iter_rows(min_row=2, values_only=True) if ligne[5]]

def test_prod4_export_jumeau_de_l_ecran_oracle_et_detail_de_t1(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, db, ids)
    ecran = conclusion_ecran(page_compte(client, ids))
    assert [code for code, _t in ecran] == ['conclusion-releve', 'part-appels', 'part-inexplique', 'detail-inexplique',
                                            'conclusion-ecritures', 'conclusion-paiements']
    classeur = conclusion_classeur(client, ids)
    assert classeur == [t for _c, t in ecran]
    textes = dict(ecran)
    assert textes['detail-inexplique'].startswith(TITRE_DETAIL) and TITRE_DETAIL not in textes['part-inexplique']
    assert 'écriture du 20/08/2025 à justifier' not in textes['part-inexplique']
    assert classeur[3].startswith(TITRE_DETAIL) and TITRE_DETAIL not in classeur[2]

@pytest.mark.parametrize('precedent, confirme, phrase', [('', None, PHRASE_NON_VERIFIEES),
                                                         ('0', '35000:5000', PHRASE_SOMME_DIFFERE)])
def test_prod4_export_porte_la_phrase_de_verification_sous_ses_deux_formes(syc, precedent, confirme, phrase):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = _releve_simple(client, db, ids)
    r = poster_ecritures(client, id2, '2025-04-30', 5_000, [('2025-04-01', 'Appel du trimestre', 35_000, None)],
                         precedent=precedent, confirme=confirme)
    assert r.status_code == 302, corps(r)[:400]
    ecran = conclusion_ecran(page_compte(client, ids))
    assert [code for code, _t in ecran] == ['conclusion-releve', 'part-inexplique', 'conclusion-ecritures',
                                            'conclusion-verification', 'conclusion-paiements']
    assert dict(ecran)['conclusion-verification'] == phrase
    assert conclusion_classeur(client, ids) == [t for _c, t in ecran]

def test_prod5_i_zero_ecriture_et_precedent_different_alerte_et_non_conforme(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = releve_propre(client, db, ids)
    avant = empreinte(db)
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, [], precedent='10,00')
    assert r.status_code == 422 and empreinte(db) == avant
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, [], precedent='10,00', confirme='1000:35000')
    assert r.status_code == 302
    assert '<li data-code="releve_ecritures_incoherentes">' in corps(client.get(f"/copro/lot/{ids['lot']}"))
    page = page_compte(client, ids)
    assert element(page, 'conclusion-releve') == ("Relevé du syndic du 30/04/2025 : solde identique au calcul ; la somme des "
                                                  "écritures diffère du solde imprimé.")
    assert element(page, 'conclusion-verification') == PHRASE_SOMME_DIFFERE

def test_prod5_ibis_zero_ecriture_aucun_pointage_ligne_a_ligne(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = releve_propre(client, db, ids)
    assert poster_ecritures(client, id2, '2025-04-30', 35_000, [], precedent='10,00', confirme='1000:35000').status_code == 302
    for precedent_egal in (False, True):
        if precedent_egal:
            assert poster_ecritures(client, id2, '2025-04-30', 35_000, [], precedent='350,00').status_code == 302
        page = page_compte(client, ids)
        assert element(page, 'conclusion-ecritures') == PHRASE_SANS_ECRITURE
        assert 'data-testid="ecritures-releve-' not in page
        for code in ('paiement-absent', 'appel-absent', 'paiement-hors-periode'):
            assert f'data-testid="{code}"' not in page
        assert 'Toutes les écritures du relevé sont pointées' not in texte(page)
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
        assert wb.sheetnames == ['Compte du lot']
    assert element(page, 'conclusion-releve') == 'Le relevé du syndic du 30/04/2025 est conforme.'
    assert 'data-code="releve_ecritures_incoherentes"' not in corps(client.get(f"/copro/lot/{ids['lot']}"))

def test_prod5_ii_la_precision_solde_seul_a_l_ecran_et_dans_le_classeur(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = releve_propre(client, db, ids)
    attendu = f"Le relevé du syndic du 30/04/2025 est conforme {PRECISION}."
    assert element(page_compte(client, ids), 'conclusion-releve') == attendu
    assert conclusion_classeur(client, ids)[0] == attendu
    poster_paiement(client, ids, '2025-05-15', 35_000)
    attendu = f"Relevé du 30/04 conforme à sa date {PRECISION} ; mouvements postérieurs non encore relevés."
    assert element(page_compte(client, ids), 'conclusion-releve') == attendu
    assert conclusion_classeur(client, ids)[0] == attendu
    r = poster_ecritures(client, id2, '2025-04-30', 35_000, [('2025-04-01', 'Appel du trimestre', 35_000, None)], precedent='0')
    assert r.status_code == 302
    attendu = "Relevé du 30/04 conforme à sa date ; mouvements postérieurs non encore relevés."
    assert element(page_compte(client, ids), 'conclusion-releve') == attendu
    assert conclusion_classeur(client, ids)[0] == attendu

def test_prod5_iii_le_message_de_l_ecran_de_saisie_dit_la_regle_vraie(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = releve_propre(client, db, ids)
    page = corps(client.get(f'/copro/releve/{id2}/ecritures'))
    assert element(page, 'message-solde-precedent') == ("Solde précédent non saisi : la somme des écritures n'est pas vérifiée. "
                                                        "Sans écriture saisie, le relevé n'est comparé que par son solde.")

PHRASE_PIECE = "Le changement de pièce n'est pas enregistré : refaites-le après avoir confirmé la somme."

PHRASE_RESERVE = "Le lot n° 13 (Résidence du Parc) a une ligne illisible : les lignes « payé en banque » de ce compte sont à vérifier."
PHRASE_REFUS_1300 = ('Le solde précédent (1 000,00 €) plus les écritures (500,00 € au débit, 300,00 € au crédit) donne 1 200,00 €, '
                     'et non le solde imprimé 1 300,00 €.')

def ajouter_document(db):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier) "
              "VALUES ('DOC-S1', 'syndic', 'SYN-C2', 'Relevé de compte', 'releve.pdf')")
    c.commit()
    c.close()

def releve_a_ecart_confirme(client, db, ids):
    """Documentation retirée de la version publique."""
    id_r = releve_prod2(client, db, ids)
    ajouter_document(db)
    assert modifier_releve_ordinaire(client, ids, id_r, '1250,00', confirme='120000:125000').status_code == 302
    return id_r

def modifier_champs(client, ids, id_r, date='2025-04-30', solde='1250,00', piece='', confirme=None):
    """Documentation retirée de la version publique."""
    d = {'id_lot': str(ids['lot']), 'date_arrete': date, 'solde_annonce_centimes': solde, 'id_document': piece}
    if confirme:
        d['somme_confirmee'] = confirme
    return client.post(f'/copro/releve/{id_r}/modifier', data=d)

def champs_releve(db, id_r):
    c = ouvrir(db)
    try:
        return tuple(c.execute("SELECT date_arrete, solde_annonce_centimes, id_document FROM copro_releves WHERE id_releve = ?",
                               (id_r,)).fetchone())
    finally:
        c.close()

def test_c1_la_piece_seule_d_un_releve_a_ecart_confirme_s_enregistre(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, piece='DOC-S1').status_code == 302
    assert champs_releve(db, id_r) == ('2025-04-30', 125_000, 'DOC-S1')

def test_c1_la_date_seule_d_un_releve_a_ecart_confirme_s_enregistre(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, date='2025-04-29').status_code == 302
    assert champs_releve(db, id_r) == ('2025-04-29', 125_000, None)

def test_c1_la_date_et_la_piece_ensemble_s_enregistrent(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, date='2025-04-29', piece='DOC-S1').status_code == 302
    assert champs_releve(db, id_r) == ('2025-04-29', 125_000, 'DOC-S1')

def test_c1_un_solde_change_sans_la_case_est_refuse_avec_la_phrase_de_la_piece_nouvelle(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    avant = empreinte(db)
    r = modifier_champs(client, ids, id_r, solde='1300,00', piece='DOC-S1')
    assert r.status_code == 422
    erreur = element(corps(r), 'copro-erreur', 'div')
    assert PHRASE_REFUS_1300 in erreur and erreur.endswith(PHRASE_PIECE)
    assert empreinte(db) == avant and champs_releve(db, id_r) == ('2025-04-30', 125_000, None)

def test_c1_un_solde_change_sans_piece_nouvelle_ne_porte_pas_la_phrase_de_la_piece(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    avant = empreinte(db)
    r = modifier_champs(client, ids, id_r, solde='1300,00')
    assert r.status_code == 422
    erreur = element(corps(r), 'copro-erreur', 'div')
    assert PHRASE_REFUS_1300 in erreur and PHRASE_PIECE not in erreur and 'pièce' not in erreur
    assert empreinte(db) == avant

def test_c1_une_piece_deja_en_base_et_resaisie_a_l_identique_n_est_pas_un_changement(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, piece='DOC-S1').status_code == 302
    avant = empreinte(db)
    r = modifier_champs(client, ids, id_r, solde='1300,00', piece='DOC-S1')
    assert r.status_code == 422
    erreur = element(corps(r), 'copro-erreur', 'div')
    assert PHRASE_REFUS_1300 in erreur and PHRASE_PIECE not in erreur
    assert empreinte(db) == avant

def test_c1_une_piece_retiree_est_un_changement_et_reste_en_base_sur_refus(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, piece='DOC-S1').status_code == 302
    avant = empreinte(db)
    r = modifier_champs(client, ids, id_r, solde='1300,00', piece='')
    assert r.status_code == 422
    erreur = element(corps(r), 'copro-erreur', 'div')
    assert PHRASE_REFUS_1300 in erreur and erreur.endswith(PHRASE_PIECE)
    assert empreinte(db) == avant and champs_releve(db, id_r)[2] == 'DOC-S1'

def test_c1_le_refus_de_l_ecran_des_ecritures_ne_porte_pas_la_phrase_de_la_piece(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_prod2(client, db, ids)
    lignes = [('2025-04-01', 'Appel du trimestre', 50_000, None), ('2025-04-10', 'Règlement', None, 30_000)]
    r = poster_ecritures(client, id_r, '2025-04-30', 125_000, lignes, precedent='1000,00')
    assert r.status_code == 422
    erreur = element(corps(r), 'copro-erreur', 'div')
    assert 'et non le solde imprimé 1 250,00 €' in erreur and PHRASE_PIECE not in erreur and 'pièce' not in erreur

def test_c1_un_solde_change_avec_la_case_du_nouveau_couple_s_enregistre_avec_la_piece(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id_r = releve_a_ecart_confirme(client, db, ids)
    assert modifier_champs(client, ids, id_r, solde='1300,00', piece='DOC-S1', confirme='120000:130000').status_code == 302
    assert champs_releve(db, id_r) == ('2025-04-30', 130_000, 'DOC-S1')

def test_c3_les_releves_de_la_societe_sont_parcourus_par_date_d_arrete_pas_lot_par_lot(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    assert ids_b['lot'] > ids['lot']
    ajouter_debit_banque(db, 'RB-77', '2025-08-01', 7_700)
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    ra = poster_releve(client, db, ids, '2025-08-15', -7_700)
    rb = poster_releve(client, db, ids_b, '2025-08-05', -7_700)
    assert poster_ecritures(client, ra, '2025-08-15', -7_700, [('2025-08-12', 'Règlement', None, 7_700)],
                            precedent='0').status_code == 302
    assert poster_ecritures(client, rb, '2025-08-05', -7_700, [('2025-08-03', 'Règlement', None, 7_700)],
                            precedent='0').status_code == 302
    assert etats(page_compte(client, ids_b), rb) == [('2025-08-03', 'ecart', CAUSE_BANQUE)]
    assert etats(page_compte(client, ids), ra) == [('2025-08-12', 'a_justifier', CAUSE_AUCUN)]

def troisieme_lot(db, ids):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    lot_c = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='14', designation='Troisième appartement')
    cc.definir_tantiemes(c, lot_c, ids['cG'], 100)
    cc.definir_tantiemes(c, lot_c, ids['cA'], 50)
    c.commit()
    c.close()
    return dict(ids, lot=lot_c)

def semis_s(client, db, ids_lot, montant, date_ecriture):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids_lot, 1, '2025-01-01', 25_000, 10_000)
    id_r = poster_releve(client, db, ids_lot, '2025-08-31', -montant)
    assert poster_ecritures(client, id_r, '2025-08-31', -montant, [(date_ecriture, 'Règlement', None, montant)],
                            precedent='0').status_code == 302
    return id_r

def deplacer_debit(db, ident, date):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("UPDATE releve_bancaire SET date_operation = ? WHERE id_ligne = ?", (date, ident))
    c.commit()
    c.close()

def corrompre_paiements(db, id_lot):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    c.execute("UPDATE copro_paiements SET montant_centimes = 'abc' WHERE id_lot = ?", (id_lot,))
    c.commit()
    c.close()

def page_et_classeur_200(client, ids):
    """Documentation retirée de la version publique."""
    r = client.get(f"/copro/lot/{ids['lot']}/compte")
    assert r.status_code == 200, corps(r)[:300]
    assert client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").status_code == 200
    page = corps(r)
    ecran = [t for _c, t in conclusion_ecran(page)]
    assert ecran
    return page, ecran, conclusion_classeur(client, ids)

def assert_reserve_presente(page, ecran, classeur, lot_lien=None, phrase=PHRASE_RESERVE):
    """Documentation retirée de la version publique."""
    zone = bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')
    assert zone.count('data-testid="reserve-partage-debits"') == 1
    assert element(page, 'reserve-partage-debits').startswith(phrase)
    if lot_lien is not None:
        assert f'href="/copro/lot/{lot_lien}/compte"' in zone
    assert zone.index('data-testid="conclusion-paiements"') < zone.index('data-testid="reserve-partage-debits"')
    assert classeur == ecran + [phrase]

def test_c4_un_autre_lot_illisible_ne_fait_pas_tomber_la_page_et_porte_la_reserve(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    poster_paiement(client, ids_b, '2025-03-01', 5_000)
    corrompre_paiements(db, ids_b['lot'])
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', 'payé en banque, à vérifier : voir la note sous la conclusion')]
    assert_reserve_presente(page, ecran, classeur, lot_lien=ids_b['lot'])

def test_c4_le_lot_illisible_qui_precede_le_lot_affiche_ne_decale_pas_le_pointage(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    ids_c = troisieme_lot(db, ids)
    assert ids['lot'] < ids_b['lot'] < ids_c['lot']
    poster_paiement(client, ids, '2025-03-01', 5_000)
    corrompre_paiements(db, ids['lot'])
    rb = semis_s(client, db, ids_b, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    semis_s(client, db, ids_c, 7_700, '2025-08-25')
    ajouter_debit_banque(db, 'RB-77', '2025-08-23', 7_700)
    page, ecran, classeur = page_et_classeur_200(client, ids_b)
    assert etats(page, rb) == [('2025-08-20', 'a_verifier', 'payé en banque, à vérifier : voir la note sous la conclusion')]

    assert_reserve_presente(page, ecran, classeur, lot_lien=ids['lot'], phrase=PHRASE_RESERVE.replace('n° 13', 'n° 12'))

def test_c4_pointages_lots_en_echec_sur_l_ensemble_repli_sur_le_seul_lot_affiche(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    rb = semis_s(client, db, ids_b, 7_700, '2025-08-25')
    c = ouvrir(db)
    c.execute("UPDATE copro_releve_lignes SET date_ecriture = '2025-02-30' "
              "WHERE id_releve IN (SELECT id_releve FROM copro_releves WHERE id_lot = ?)", (ids_b['lot'],))
    c.commit()
    c.close()
    assert rb
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', 'payé en banque, à vérifier : voir la note sous la conclusion')]
    assert_reserve_presente(page, ecran, classeur, lot_lien=ids_b['lot'])

def test_c4_sans_lot_defaillant_aucune_reserve(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    semis_s(client, db, ids_b, 7_700, '2025-08-25')
    ajouter_debit_banque(db, 'RB-77', '2025-08-23', 7_700)
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert 'data-testid="reserve-partage-debits"' not in sans_script(page)
    assert PHRASE_RESERVE not in classeur and classeur == ecran
    assert etats(page, ra) == [('2025-08-20', 'ecart', CAUSE_BANQUE)]

CAUSE_VERIFIER = 'payé en banque, à vérifier : voir la note sous la conclusion'
PHRASE_IMPOSSIBLE = ("Les autres lots de la société n'ont pas pu être comparés à ce compte : "
                     "les lignes « payé en banque » sont à vérifier.")
DEBUTS_PART_B = ("paiement peut-être payé en banque, à vérifier : −450,00 € (débit du 03/02/2025, PRLV SYNDIC TEST ; "
                 "débit du 18/08/2025, PRLV SYNDIC TEST) : ")
MOTIF_RESERVE = 'voir la note sous la conclusion'
PHRASE_ECRITURES_VERIFIER = '0 écriture(s) à justifier, 0 paiement(s) absent(s) du relevé, 1 écriture(s) à vérifier.'
PHRASE_TOTAUX = "À vérifier : les montants de ce lot ne sont pas calculés tant qu'une ligne est illisible."
PHRASE_SYNTHESE = 'Ligne illisible : ouvrez le lot pour la corriger.'

PHRASE_SYNTHESE_NC = 'Lot non contrôlé : ouvrez le lot pour voir la donnée en cause.'
PHRASE_RESERVE_NC = ("Le lot n° 13 (Résidence du Parc) n'a pas pu être contrôlé : les lignes « payé en banque » de ce compte sont "
                     "à vérifier.")
PHRASE_LOT_NC = ("Ce lot n'a pas pu être contrôlé : une donnée de ce lot ou de sa copropriété ne se lit pas "
                 "(tantièmes, exercice, budget ou travaux).")
PHRASE_RENVOI = 'se règle par la suppression proposée sur la ligne du montant illisible'
PHRASE_TOTAUX_NC = "À vérifier : les montants de ce lot ne sont pas calculés tant que la donnée en cause ne se lit pas."

def une_valeur(db, sql, params=()):
    c = ouvrir(db)
    try:
        ligne = c.execute(sql, params).fetchone()
        return ligne[0] if ligne else None
    finally:
        c.close()

def executer(db, sql, params=()):
    c = ouvrir(db)
    c.execute(sql, params)
    c.commit()
    c.close()

def semis_rival(client, db, ids_lot):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids_lot, 1, '2025-01-01', 25_000, 10_000)
    id_r = poster_releve(client, db, ids_lot, '2025-08-15', -10_000)
    assert poster_ecritures(client, id_r, '2025-08-15', -10_000, [('2025-08-12', 'Règlement', None, 10_000)],
                            precedent='0').status_code == 302
    return id_r

def semis_concurrence(client, db, ids):
    """Documentation retirée de la version publique."""
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    rb = semis_rival(client, db, ids_b)
    poster_paiement(client, ids_b, '2025-03-01', 5_000)
    return ids_b, ra, rb

def champs_formulaire(page, action):
    """Documentation retirée de la version publique."""
    m = re.search(r'(?s)<form\b[^>]*\saction="%s"[^>]*>(.*?)</form>' % re.escape(action), sans_script(page))
    assert m, f"formulaire {action} absent"
    dedans, sortie = m.group(1), {}
    for balise in re.findall(r'<input\b[^>]*>', dedans):
        nom = re.search(r'\sname="([^"]*)"', balise)
        genre = re.search(r'\stype="([^"]*)"', balise)
        genre = genre.group(1) if genre else 'text'
        if not nom or genre in ('submit', 'button') or (genre in ('checkbox', 'radio') and ' checked' not in balise):
            continue
        valeur = re.search(r'\svalue="([^"]*)"', balise)
        sortie[nom.group(1)] = html.unescape(valeur.group(1)) if valeur else ''
    for nom, options in re.findall(r'(?s)<select\b[^>]*\sname="([^"]*)"[^>]*>(.*?)</select>', dedans):
        balises = re.findall(r'<option\b([^>]*)>', options)
        choix = next((b for b in balises if 'selected' in b), balises[0] if balises else '')
        valeur = re.search(r'\svalue="([^"]*)"', choix)
        sortie[nom] = html.unescape(valeur.group(1)) if valeur else ''
    for nom, contenu in re.findall(r'(?s)<textarea\b[^>]*\sname="([^"]*)"[^>]*>(.*?)</textarea>', dedans):
        sortie[nom] = html.unescape(contenu)
    return sortie

def test_sy_c2d_d1_un_debit_revendique_par_un_autre_lot_rend_la_part_b_a_verifier(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b, ra, rb = semis_concurrence(client, db, ids)
    page = page_compte(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_justifier', CAUSE_AUCUN)]
    ecran = conclusion_ecran(page)
    codes = [c for c, _t in ecran]
    assert 'part-banque_a_verifier' in codes and 'part-banque' not in codes
    assert dict(ecran)['part-banque_a_verifier'] == DEBUTS_PART_B + "ce débit est aussi rapproché d'une écriture du lot n° 13"
    assert conclusion_classeur(client, ids) == [t for _c, t in ecran]
    assert 'data-testid="reserve-partage-debits"' not in sans_script(page)
    assert etats(page_compte(client, ids_b), rb) == [('2025-08-12', 'ecart', CAUSE_BANQUE)]

def test_sy_c2d_d1_sous_reserve_les_lignes_payees_en_banque_passent_a_verifier(syc, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    ids_b, ra, rb = semis_concurrence(client, db, ids)
    corrompre_paiements(db, ids_b['lot'])
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', CAUSE_VERIFIER)]
    codes = dict(conclusion_ecran(page))
    assert 'part-banque' not in codes and codes['part-banque_a_verifier'] == DEBUTS_PART_B + MOTIF_RESERVE
    assert codes['conclusion-ecritures'] == PHRASE_ECRITURES_VERIFIER
    assert '0 pointée(s), 0 en écart, 0 à justifier, 1 à vérifier' in texte(depli(page, ra))
    assert_reserve_presente(page, ecran, classeur, lot_lien=ids_b['lot'])
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
    lignes = [r for r in wb['Écritures du syndic'].iter_rows(values_only=True) if r[2] == 'Règlement']
    assert len(lignes) == 1 and lignes[0][5] == 'À vérifier' and plat(lignes[0][6]) == CAUSE_VERIFIER
    messages = [r.getMessage() for r in caplog.records]
    assert any(str(ids_b['lot']) in m and 'montant' in m for m in messages)
    assert not any('abc' in m for m in messages)

def _ecriture(i, etat, cause):
    return {'id_ecriture': i, 'date_ecriture': '2025-08-1%d' % i, 'libelle': '', 'debit_centimes': 0, 'credit_centimes': 100,
            'etat': etat, 'cause': cause}

def test_sy_c2d_d1_marquer_a_verifier_ne_change_que_les_ecarts_payes_en_banque_et_rend_une_copie():
    """Documentation retirée de la version publique."""
    p = {'ecritures': [_ecriture(1, 'ecart', CAUSE_BANQUE), _ecriture(2, 'ecart', 'Appel n° 2 : 350,00 € au relevé contre 353,00 € sur l\'avis'),
                       _ecriture(3, 'pointee', 'Paiement du 01/05/2025')],
         'nb_pointees': 1, 'nb_ecarts': 2, 'nb_a_justifier': 0}
    entree = {7: p}
    avant = copy.deepcopy(entree)
    sortie = cc.marquer_a_verifier(entree)
    assert entree == avant
    assert [(e['etat'], e['cause']) for e in sortie[7]['ecritures']] == [
        ('a_verifier', CAUSE_VERIFIER), ('ecart', 'Appel n° 2 : 350,00 € au relevé contre 353,00 € sur l\'avis'),
        ('pointee', 'Paiement du 01/05/2025')]
    assert (sortie[7]['nb_pointees'], sortie[7]['nb_ecarts'], sortie[7]['nb_a_verifier']) == (1, 1, 1)
    assert cc.LIBELLES_ETAT['a_verifier'] == 'À vérifier'

def _semis_c_sain_b_date_impossible(client, db, ids, corrompre=True):
    """Documentation retirée de la version publique."""
    ids_b = second_lot(db, ids)
    ids_c = troisieme_lot(db, ids)
    rc = semis_rival(client, db, ids_c)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    assert poster_ecritures(client, rb, '2025-07-31', -3_000, [('2025-07-10', 'Règlement', None, 3_000)],
                            precedent='0').status_code == 302
    if corrompre:
        executer(db, "UPDATE copro_releve_lignes SET date_ecriture = '2025-02-30' WHERE id_releve = ?", (rb,))
    return ids_b, ids_c, ra, rb, rc

def _verifier_c_sain_non_exclu(client, db, ids, ids_b, ids_c, ra, rc, phrase=PHRASE_RESERVE):
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_justifier', CAUSE_AUCUN)]
    assert_reserve_presente(page, ecran, classeur, lot_lien=ids_b['lot'], phrase=phrase)
    assert dict(conclusion_ecran(page))['part-banque_a_verifier'] == (
        DEBUTS_PART_B + "ce débit est aussi rapproché d'une écriture du lot n° 14")

    assert etats(page_compte(client, ids_c), rc) == [('2025-08-12', 'a_verifier', CAUSE_VERIFIER)]

def test_sy_c2d_d2_une_date_impossible_ne_fait_pas_sortir_un_lot_sain_du_partage(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b, ids_c, ra, rb, rc = _semis_c_sain_b_date_impossible(client, db, ids)
    _verifier_c_sain_non_exclu(client, db, ids, ids_b, ids_c, ra, rc)

def test_sy_c2d_d2_le_pointage_seul_de_chaque_lot_met_de_cote_le_seul_lot_fautif(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b, ids_c, ra, rb, rc = _semis_c_sain_b_date_impossible(client, db, ids, corrompre=False)
    vrai = cc.pointages_lots

    def faux(lots):
        if any(d['lot']['id_lot'] == ids_b['lot'] for d, _debits in lots):
            raise ValueError('pointage forcé en échec')
        return vrai(lots)
    monkeypatch.setattr(cc, 'pointages_lots', faux)

    _verifier_c_sain_non_exclu(client, db, ids, ids_b, ids_c, ra, rc, phrase=PHRASE_RESERVE_NC)

def test_sy_c2d_d2_repli_sur_l_ensemble_dit_que_les_autres_lots_n_ont_pas_pu_etre_comparés(syc, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    semis_s(client, db, ids_b, 7_700, '2025-08-25')
    ajouter_debit_banque(db, 'RB-77', '2025-08-23', 7_700)
    vrai = cc.pointages_lots

    def faux(lots):
        if len(lots) > 1:
            raise ValueError('ensemble forcé en échec')
        return vrai(lots)
    monkeypatch.setattr(cc, 'pointages_lots', faux)
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', CAUSE_VERIFIER)]
    zone = bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')
    assert zone.count('data-testid="reserve-partage-debits"') == 1
    assert element(page, 'reserve-partage-debits') == PHRASE_IMPOSSIBLE and '<a ' not in zone[zone.index('reserve-partage-debits'):]
    assert classeur == ecran + [PHRASE_IMPOSSIBLE]
    assert any('ValueError' in r.getMessage() for r in caplog.records)

def _lot_b_qui_echoue_a_la_lecture(client, db, ids, monkeypatch, exception):
    ids_b = second_lot(db, ids)
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    semis_s(client, db, ids_b, 7_700, '2025-08-25')
    vrai = cc.controler_lot_sql

    def faux(conn, id_lot, date_ref=None):
        if id_lot == ids_b['lot']:
            raise exception('lecture forcée en échec')
        return vrai(conn, id_lot, date_ref)
    monkeypatch.setattr(cc, 'controler_lot_sql', faux)
    return ids_b, ra

def test_sy_c2d_d2_une_valueerror_a_la_lecture_d_un_autre_lot_est_rattrapee_et_journalisee(syc, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    ids_b, ra = _lot_b_qui_echoue_a_la_lecture(client, db, ids, monkeypatch, ValueError)
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', CAUSE_VERIFIER)]

    assert_reserve_presente(page, ecran, classeur, lot_lien=ids_b['lot'], phrase=PHRASE_RESERVE_NC)
    assert any(str(ids_b['lot']) in r.getMessage() and 'ValueError' in r.getMessage() for r in caplog.records)

def test_sy_c2d_d2_une_autre_erreur_remonte(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    _lot_b_qui_echoue_a_la_lecture(client, db, ids, monkeypatch, RuntimeError)
    with pytest.raises(RuntimeError):
        client.get(f"/copro/lot/{ids['lot']}/compte")

def _semis_synthese(client, db, ids):
    """Documentation retirée de la version publique."""
    ids_b = second_lot(db, ids)
    poster_appel(client, ids, 1, '2025-01-01', 25_300, 10_000)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_300, 10_000)
    poster_paiement(client, ids_b, '2025-03-01', 5_000)
    return ids_b

def _verifier_synthese(client, ids, ids_b, phrase=PHRASE_SYNTHESE):
    r = client.get('/copro/')
    assert r.status_code == 200, corps(r)[:300]
    page = sans_script(corps(r))
    a, b = ids['lot'], ids_b['lot']
    assert f'data-val="ECART" data-testid="statut-lot-{a}"' in page
    assert f'data-val="A_VERIFIER" data-testid="statut-lot-{b}"' in page
    assert element(page, f'lot-illisible-{b}', 'td') == phrase
    ligne_b = re.search(r'(?s)<tr data-testid="ligne-lot-%d">(.*?)</tr>' % b, page).group(1)
    assert f'href="/copro/lot/{b}"' in ligne_b and f'data-testid="ecart-net-{b}"' not in ligne_b
    assert f'data-testid="ecart-net-{a}"' in page

    assert element(page, 'tuile-ecarts', 'div') == 'À vérifier'
    assert element(page, 'tuile-a-justifier', 'div') == 'À vérifier'
    assert element(page, 'tuile-lots', 'div') == '2'
    assert element(page, 'tuile-lots-legende', 'div') == 'lot(s) suivis, dont 1 à vérifier'
    for tuile in ('tuile-ecarts', 'tuile-a-justifier'):
        assert 'sy-tuile-ecart' not in re.search(r'<div class="([^"]*)" data-testid="%s"' % tuile, page).group(1)

def test_sy_c2d_synthese_un_lot_illisible_n_empeche_pas_la_synthese(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = _semis_synthese(client, db, ids)
    corrompre_paiements(db, ids_b['lot'])
    _verifier_synthese(client, ids, ids_b)

def test_sy_c2d_synthese_le_moteur_n_est_jamais_appele_sur_un_lot_illisible(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = _semis_synthese(client, db, ids)
    corrompre_paiements(db, ids_b['lot'])
    vrai = cc.controler_lot_sql

    def garde(conn, id_lot, date_ref=None):
        if id_lot == ids_b['lot']:
            raise RuntimeError('moteur appelé sur un lot illisible')
        return vrai(conn, id_lot, date_ref)
    monkeypatch.setattr(cc, 'controler_lot_sql', garde)
    _verifier_synthese(client, ids, ids_b)

def test_sy_c2d_synthese_une_valueerror_d_un_lot_est_rattrapee(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = _semis_synthese(client, db, ids)
    vrai = cc.controler_lot_sql

    def faux(conn, id_lot, date_ref=None):
        if id_lot == ids_b['lot']:
            raise ValueError('lecture forcée en échec')
        return vrai(conn, id_lot, date_ref)
    monkeypatch.setattr(cc, 'controler_lot_sql', faux)

    _verifier_synthese(client, ids, ids_b, phrase=PHRASE_SYNTHESE_NC)

def test_sy_c2d_synthese_une_autre_erreur_remonte(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = _semis_synthese(client, db, ids)
    vrai = cc.controler_lot_sql

    def faux(conn, id_lot, date_ref=None):
        if id_lot == ids_b['lot']:
            raise RuntimeError('erreur de programme')
        return vrai(conn, id_lot, date_ref)
    monkeypatch.setattr(cc, 'controler_lot_sql', faux)
    with pytest.raises(RuntimeError):
        client.get('/copro/')

def test_sy_c2d_d4_lignes_illisibles_detection_sur_base_semee(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    id2 = saisir_lot(client, db, ids)
    ouvert = ouvrir(db)
    try:
        assert cc.lignes_illisibles(ouvert, ids['lot']) == []
        executer(db, "UPDATE copro_appels SET date_emission = NULL")
        executer(db, "UPDATE copro_releves SET solde_precedent_centimes = NULL")
        assert cc.lignes_illisibles(ouvert, ids['lot']) == []
        executer(db, "UPDATE copro_paiements SET montant_centimes = 'abc' WHERE id_paiement = "
                     "(SELECT MIN(id_paiement) FROM copro_paiements)")
        res = cc.lignes_illisibles(ouvert, ids['lot'])
        assert [(l['objet'], l['champ']) for l in res] == [('paiement', 'montant')]
        assert set(res[0]) >= {'objet', 'id', 'id_releve', 'date', 'rang', 'champ'} and res[0]['date'] == '2025-02-03'
        executer(db, "UPDATE copro_paiements SET montant_centimes = 35000 WHERE montant_centimes = 'abc'")
        executer(db, "UPDATE copro_releve_lignes SET date_ecriture = '2025-02-30' WHERE id_releve = ?", (id2,))
        res = cc.lignes_illisibles(ouvert, ids['lot'])
        assert {(l['objet'], l['champ']) for l in res} == {('ecriture', 'date')} and all(l['id_releve'] == id2 for l in res)
        executer(db, "UPDATE copro_releve_lignes SET date_ecriture = '2025-04-01' WHERE id_releve = ?", (id2,))
        executer(db, "UPDATE copro_appels SET total_annonce_centimes = 'abc' WHERE rang = 1")
        executer(db, "UPDATE copro_releves SET date_arrete = '2025-02-30' WHERE id_releve = ?", (id2,))
        assert {(l['objet'], l['champ']) for l in cc.lignes_illisibles(ouvert, ids['lot'])} == {('appel', 'montant'),
                                                                                              ('releve', 'date')}

        executer(db, "UPDATE copro_appels SET total_annonce_centimes = 35000 WHERE rang = 1")
        executer(db, "UPDATE copro_releves SET date_arrete = '2025-06-30' WHERE id_releve = ?", (id2,))
        assert cc.lignes_illisibles(ouvert, ids['lot']) == []
        for valeur in ('abc', 1250.5):
            executer(db, "UPDATE copro_appel_lignes SET montant_centimes = ? WHERE id_ligne = (SELECT MIN(id_ligne) "
                         "FROM copro_appel_lignes)", (valeur,))
            res = cc.lignes_illisibles(ouvert, ids['lot'])
            assert [(l['objet'], l['champ'], l['rang']) for l in res] == [('appel_ligne', 'montant', 1)], valeur
    finally:
        ouvert.close()

def test_sy_c2d_d4_ligne_d_appel_illisible_page_debout_geste_le_plus_fin(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    ia = une_valeur(db, "SELECT id_appel FROM copro_appels WHERE id_lot = ?", (ids_b['lot'],))
    il = une_valeur(db, "SELECT MIN(id_ligne) FROM copro_appel_lignes WHERE id_appel = ?", (ia,))
    executer(db, "UPDATE copro_appel_lignes SET montant_centimes = 'abc' WHERE id_ligne = ?", (il,))
    for url in (f"/copro/lot/{ids_b['lot']}", f"/copro/lot/{ids_b['lot']}/compte"):
        r = client.get(url)
        assert r.status_code == 200, corps(r)[:300]
        ligne = element(corps(r), f'ligne-illisible-appel_ligne-{il}', 'tr')
        assert ligne == ("Ligne de l'appel n° 1 montant illisible Supprimer cette ligne d'appel "
                         "puis ajoutez-la de nouveau sur la page du lot")
    assert client.get(f"/copro/lot/{ids_b['lot']}/compte.xlsx").status_code == 302
    assert element(sans_script(corps(client.get('/copro/'))), f"lot-illisible-{ids_b['lot']}", 'td') == PHRASE_SYNTHESE
    champs = champs_formulaire(corps(r), f"/copro/appel_ligne/{il}/supprimer")
    assert client.post(f"/copro/appel_ligne/{il}/supprimer", data=champs).status_code == 302
    assert une_valeur(db, "SELECT COUNT(*) FROM copro_appel_lignes WHERE id_ligne = ?", (il,)) == 0
    assert une_valeur(db, "SELECT COUNT(*) FROM copro_appel_lignes WHERE id_appel = ?", (ia,)) == 1
    r = client.get(f"/copro/lot/{ids_b['lot']}")
    assert r.status_code == 200 and 'data-testid="lignes-illisibles"' not in corps(r)

def test_sy_c2d_d4_ecriture_a_montant_illisible_la_phrase_dit_que_tout_le_releve_part(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    assert poster_ecritures(client, rb, '2025-07-31', -3_000, [('2025-07-10', 'Règlement', None, 2_000),
                                                                ('2025-07-20', 'Règlement 2', None, 1_000)],
                            precedent='0').status_code == 302
    ide = une_valeur(db, "SELECT MIN(id_ecriture) FROM copro_releve_lignes WHERE id_releve = ?", (rb,))
    executer(db, "UPDATE copro_releve_lignes SET credit_centimes = 'abc' WHERE id_ecriture = ?", (ide,))
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte")
    assert r.status_code == 200, corps(r)[:300]
    assert element(corps(r), f'ligne-illisible-ecriture-{ide}', 'tr') == (
        "Écriture du relevé du 31/07/2025 montant illisible Supprimer ce relevé "
        "supprime le relevé du 31/07/2025 et toutes ses écritures, à saisir de nouveau")
    assert f'href="/copro/releve/{rb}/ecritures"' not in corps(r)
    champs = champs_formulaire(corps(r), f"/copro/releve/{rb}/supprimer")
    assert client.post(f"/copro/releve/{rb}/supprimer", data=champs).status_code == 302
    assert une_valeur(db, "SELECT COUNT(*) FROM copro_releves WHERE id_releve = ?", (rb,)) == 0
    assert une_valeur(db, "SELECT COUNT(*) FROM copro_releve_lignes WHERE id_releve = ?", (rb,)) == 0
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte")
    assert r.status_code == 200 and 'data-testid="lignes-illisibles"' not in corps(r)

def test_sy_c2d_d4_paiement_illisible_page_debout_geste_de_suppression(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_paiement(client, ids_b, '2025-03-01', 5_000)
    corrompre_paiements(db, ids_b['lot'])
    pid = une_valeur(db, "SELECT id_paiement FROM copro_paiements WHERE id_lot = ?", (ids_b['lot'],))
    for url in (f"/copro/lot/{ids_b['lot']}", f"/copro/lot/{ids_b['lot']}/compte"):
        r = client.get(url)
        assert r.status_code == 200, corps(r)[:300]
        page = corps(r)
        assert element(page, 'lot-illisible-titre', 'h2') == 'Lot n° 13 — Résidence du Parc'
        assert element(page, 'totaux-a-verifier') == PHRASE_TOTAUX
        ligne = element(page, f'ligne-illisible-paiement-{pid}', 'tr')
        assert 'Paiement du 01/03/2025' in ligne and 'montant illisible' in ligne
        assert 'Supprimer ce paiement' in ligne and 'puis saisissez-le de nouveau' in ligne
        assert 'data-testid="table-compte-lot"' not in page
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte.xlsx")
    assert r.status_code == 302 and r.headers['Location'].endswith(f"/copro/lot/{ids_b['lot']}/compte")
    champs = champs_formulaire(page, f"/copro/paiement/{pid}/supprimer")
    assert 'csrf_token' in champs
    assert client.post(f"/copro/paiement/{pid}/supprimer", data=champs).status_code == 302
    assert une_valeur(db, "SELECT COUNT(*) FROM copro_paiements WHERE id_paiement = ?", (pid,)) == 0
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte")
    assert r.status_code == 200 and 'data-testid="lignes-illisibles"' not in corps(r)

def test_sy_c2d_d4_ecriture_a_date_impossible_geste_vers_l_ecran_des_ecritures(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    assert poster_ecritures(client, rb, '2025-07-31', -3_000, [('2025-07-10', 'Règlement', None, 3_000)],
                            precedent='0').status_code == 302
    ide = une_valeur(db, "SELECT id_ecriture FROM copro_releve_lignes WHERE id_releve = ?", (rb,))
    executer(db, "UPDATE copro_releve_lignes SET date_ecriture = '2025-02-30' WHERE id_releve = ?", (rb,))
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte")
    assert r.status_code == 200, corps(r)[:300]
    ligne = element(corps(r), f'ligne-illisible-ecriture-{ide}', 'tr')
    assert 'date illisible' in ligne and 'Écriture du relevé du 31/07/2025' in ligne
    assert f'href="/copro/releve/{rb}/ecritures"' in corps(r) and 'Corriger les écritures' in ligne
    ecran = client.get(f"/copro/releve/{rb}/ecritures")
    assert ecran.status_code == 200
    champs = champs_formulaire(corps(ecran), f"/copro/releve/{rb}/ecritures")
    assert champs['e1_date'] == '2025-02-30'
    champs['e1_date'] = '2025-07-10'
    assert client.post(f"/copro/releve/{rb}/ecritures", data=champs).status_code == 302
    r = client.get(f"/copro/lot/{ids_b['lot']}/compte")
    assert r.status_code == 200 and 'data-testid="lignes-illisibles"' not in corps(r)

def test_sy_c2d_d4_releve_et_appel_illisibles_geste_choisi_par_la_nature_du_champ(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    ia = une_valeur(db, "SELECT id_appel FROM copro_appels WHERE id_lot = ?", (ids_b['lot'],))
    page_url = f"/copro/lot/{ids_b['lot']}/compte"

    executer(db, "UPDATE copro_releves SET solde_annonce_centimes = 'abc' WHERE id_releve = ?", (rb,))
    executer(db, "UPDATE copro_appels SET total_annonce_centimes = 'abc' WHERE id_appel = ?", (ia,))
    page = corps(client.get(page_url))
    assert f'action="/copro/releve/{rb}/supprimer"' in page and f'action="/copro/appel/{ia}/supprimer"' in page
    assert f'href="/copro/releve/{rb}/modifier"' not in page and f'href="/copro/appel/{ia}/modifier"' not in page

    executer(db, "UPDATE copro_releves SET solde_annonce_centimes = -3000, date_arrete = '2025-02-30' WHERE id_releve = ?", (rb,))
    executer(db, "UPDATE copro_appels SET total_annonce_centimes = 35000, date_exigibilite = '2025-02-30' WHERE id_appel = ?", (ia,))
    page = corps(client.get(page_url))

    r = client.get(f"/copro/lot/{ids_b['lot']}/compte.xlsx")
    assert r.status_code == 302 and r.headers['Location'].endswith(page_url)

    assert f'href="/copro/releve/{rb}/modifier"' in re.search(
        r'(?s)<tr data-testid="ligne-illisible-releve-%d">(.*?)</tr>' % rb, page).group(1)
    assert f'href="/copro/appel/{ia}/modifier"' in re.search(
        r'(?s)<tr data-testid="ligne-illisible-appel-%d">(.*?)</tr>' % ia, page).group(1)
    for entite, ident, nom in (('releve', rb, 'date_arrete'), ('appel', ia, 'date_exigibilite')):
        ecran = client.get(f"/copro/{entite}/{ident}/modifier")
        assert ecran.status_code == 200, corps(ecran)[:300]
        champs = champs_formulaire(corps(ecran), f"/copro/{entite}/{ident}/modifier")
        assert champs[nom] == '2025-02-30'
        champs[nom] = '2025-07-31' if entite == 'releve' else '2025-01-01'
        assert client.post(f"/copro/{entite}/{ident}/modifier", data=champs).status_code == 302
    r = client.get(page_url)
    assert r.status_code == 200 and 'data-testid="lignes-illisibles"' not in corps(r)

def _page_copro_200(client, ids):
    r = client.get(f"/copro/{ids['copro']}")
    assert r.status_code == 200, corps(r)[:300]
    return corps(r)

def _messages(caplog):
    return [r.getMessage() for r in caplog.records]

def test_sy_c2d_r2_e_l_ecran_de_la_copropriete_s_ouvre_avec_un_tantieme_illisible(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    executer(db, "UPDATE copro_tantiemes SET tantiemes = 'abc' WHERE id_lot = ?", (ids['lot'],))
    page = _page_copro_200(client, ids)
    assert 'value="abc"' in bloc(page, 'bloc-tantiemes', 'bloc-exercices')

def test_sy_c2d_r2_e_l_ecran_de_la_copropriete_s_ouvre_avec_un_fonds_de_travaux_illisible(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    executer(db, "UPDATE copro_exercices SET fonds_travaux_annuel_centimes = 'abc' WHERE id_copro = ?", (ids['copro'],))
    page = _page_copro_200(client, ids)
    assert 'data-testid="exercice-%d"' % ids['exo'] in page

    assert 'Fonds de travaux : illisible' in texte(page) and 'Fonds de travaux : 0,00' not in texte(page)

def test_sy_c2d_r2_e_l_ecran_de_la_copropriete_montre_un_montant_de_travaux_illisible(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    executer(db, "INSERT INTO copro_travaux (id_copro, date_ag, objet, montant_vote_centimes, id_cle) "
                 "VALUES (?, '2025-03-01', 'Toiture fictive', 'abc', ?)", (ids['copro'], ids['cG']))
    page = _page_copro_200(client, ids)
    suite = page[page.index('Toiture fictive'):]
    assert re.search(r'<span class="sy-montant">([^<]*)</span>', suite).group(1) == 'illisible'

def test_sy_c2d_r2_e_l_ecran_de_la_copropriete_s_ouvre_avec_une_ligne_de_budget_illisible(syc, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    executer(db, "UPDATE copro_budget_lignes SET montant_vote_centimes = 'abc' WHERE id_exercice = ?", (ids['exo'],))
    page = _page_copro_200(client, ids)
    for cle in (ids['cG'], ids['cA']):
        champ = re.search(r'<input\b[^>]*\sname="vote_%d"[^>]*>' % cle, sans_script(page)).group(0)
        assert 'value="abc"' in champ
    assert any(str(ids['exo']) in m and 'budget' in m for m in _messages(caplog))
    assert not any('abc' in m for m in _messages(caplog))
    action = f"/copro/exercice/{ids['exo']}/budget"
    champs = champs_formulaire(page, action)
    champs[f"vote_{ids['cG']}"], champs[f"vote_{ids['cA']}"] = '10000,00', '4000,00'
    assert client.post(action, data=champs).status_code == 302
    sql = "SELECT montant_vote_centimes FROM copro_budget_lignes WHERE id_exercice = ? AND id_cle = ?"
    assert une_valeur(db, sql, (ids['exo'], ids['cG'])) == 1_000_000
    assert une_valeur(db, sql, (ids['exo'], ids['cA'])) == 400_000
    assert 'value="abc"' not in _page_copro_200(client, ids)

def _verifier_lot_non_controle(client, ids):
    """Documentation retirée de la version publique."""
    lot = ids['lot']
    for url in (f"/copro/lot/{lot}", f"/copro/lot/{lot}/compte"):
        r = client.get(url)
        assert r.status_code == 200, corps(r)[:300]
        page = corps(r)
        assert element(page, 'lot-non-controle') == PHRASE_LOT_NC
        assert element(page, 'lot-non-controle-lien', 'a') == 'Ouvrir la copropriété'
        assert 'href="/copro/%d"' % ids['copro'] in page
        assert element(page, 'totaux-a-verifier') == PHRASE_TOTAUX_NC
        assert 'data-testid="lignes-illisibles"' not in page and 'data-testid="table-compte-lot"' not in page
    r = client.get(f"/copro/lot/{lot}/compte.xlsx")
    assert r.status_code == 302 and r.headers['Location'].endswith(f"/copro/lot/{lot}/compte")

def test_sy_c2d_r2_tantiemes_illisibles_d_un_autre_lot_le_lot_est_non_controle_jamais_ligne_illisible(syc, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    ids_b = _semis_synthese(client, db, ids)
    b = ids_b['lot']
    executer(db, "UPDATE copro_tantiemes SET tantiemes = 'abc' WHERE id_lot = ?", (b,))
    r = client.get('/copro/')
    assert r.status_code == 200, corps(r)[:300]
    assert element(sans_script(corps(r)), f'lot-illisible-{b}', 'td') == PHRASE_SYNTHESE_NC
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert_reserve_presente(page, ecran, classeur, lot_lien=b, phrase=PHRASE_RESERVE_NC)
    _verifier_lot_non_controle(client, ids_b)
    assert any(f"lot {b} non contrôlé" in m for m in _messages(caplog))
    assert not any('abc' in m for m in _messages(caplog))

def _verifier_donnee_de_la_copropriete_illisible(client, db, ids, sql, params):
    """Documentation retirée de la version publique."""
    ids_b = _semis_synthese(client, db, ids)
    executer(db, sql, params)
    r = client.get('/copro/')
    assert r.status_code == 200, corps(r)[:300]
    for lot in (ids['lot'], ids_b['lot']):
        assert element(sans_script(corps(r)), f'lot-illisible-{lot}', 'td') == PHRASE_SYNTHESE_NC
    _verifier_lot_non_controle(client, ids)

def test_sy_c2d_r2_fonds_de_travaux_illisible_le_lot_affiche_ne_tombe_pas(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    _verifier_donnee_de_la_copropriete_illisible(
        client, db, ids, "UPDATE copro_exercices SET fonds_travaux_annuel_centimes = 'abc' WHERE id_copro = ?", (ids['copro'],))

def test_sy_c2d_r2_ligne_de_budget_illisible_le_lot_affiche_ne_tombe_pas(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    _verifier_donnee_de_la_copropriete_illisible(
        client, db, ids, "UPDATE copro_budget_lignes SET montant_vote_centimes = 'abc' WHERE id_exercice = ?", (ids['exo'],))

def test_sy_c2d_r2_une_autre_erreur_remonte_sur_le_lot_affiche(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    vrai = cc.controler_lot_sql

    def faux(conn, id_lot, date_ref=None):
        if id_lot == ids['lot']:
            raise RuntimeError('erreur de programme')
        return vrai(conn, id_lot, date_ref)
    monkeypatch.setattr(cc, 'controler_lot_sql', faux)
    with pytest.raises(RuntimeError):
        client.get(f"/copro/lot/{ids['lot']}")
    with pytest.raises(RuntimeError):
        client.get(f"/copro/lot/{ids['lot']}/compte")

def _ligne_html(page, cle):
    m = re.search(r'(?s)<tr data-testid="ligne-illisible-%s">(.*?)</tr>' % re.escape(cle), sans_script(page))
    assert m, f"ligne {cle} absente"
    return m.group(1)

def _page_compte_de(client, ids):
    r = client.get(f"/copro/lot/{ids['lot']}/compte")
    assert r.status_code == 200, corps(r)[:300]
    return corps(r)

def test_sy_c2d_r2_releve_a_date_et_montant_illisibles_la_date_n_offre_aucun_lien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    executer(db, "UPDATE copro_releves SET date_arrete = '2025-02-30', solde_annonce_centimes = 'abc' WHERE id_releve = ?", (rb,))
    page = _page_compte_de(client, ids_b)
    date, montant = _ligne_html(page, f'releve-{rb}'), _ligne_html(page, f'releve-{rb}-montant')
    assert 'href=' not in date and PHRASE_RENVOI in texte(date)
    assert f'action="/copro/releve/{rb}/supprimer"' in montant
    assert page.index(f'ligne-illisible-releve-{rb}"') < page.index(f'ligne-illisible-releve-{rb}-montant"')

def test_sy_c2d_r2_ecritures_a_date_et_montant_illisibles_la_date_n_offre_aucun_lien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    assert poster_ecritures(client, rb, '2025-07-31', -3_000, [('2025-07-10', 'Règlement', None, 2_000),
                                                                ('2025-07-20', 'Règlement 2', None, 1_000)],
                            precedent='0').status_code == 302
    ide1 = une_valeur(db, "SELECT MIN(id_ecriture) FROM copro_releve_lignes WHERE id_releve = ?", (rb,))
    ide2 = une_valeur(db, "SELECT MAX(id_ecriture) FROM copro_releve_lignes WHERE id_releve = ?", (rb,))
    assert ide1 < ide2
    executer(db, "UPDATE copro_releve_lignes SET date_ecriture = '2025-02-30' WHERE id_ecriture = ?", (ide1,))
    executer(db, "UPDATE copro_releve_lignes SET credit_centimes = 'abc' WHERE id_ecriture = ?", (ide2,))
    page = _page_compte_de(client, ids_b)
    date, montant = _ligne_html(page, f'ecriture-{ide1}'), _ligne_html(page, f'ecriture-{ide2}')
    assert 'href=' not in date and PHRASE_RENVOI in texte(date)
    assert f'action="/copro/releve/{rb}/supprimer"' in montant
    assert page.index(f'ligne-illisible-ecriture-{ide1}"') < page.index(f'ligne-illisible-ecriture-{ide2}"')

def test_sy_c2d_r2_appel_a_date_et_montant_illisibles_la_date_n_offre_aucun_lien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    ia = une_valeur(db, "SELECT id_appel FROM copro_appels WHERE id_lot = ?", (ids_b['lot'],))
    executer(db, "UPDATE copro_appels SET date_exigibilite = '2025-02-30', total_annonce_centimes = 'abc' WHERE id_appel = ?", (ia,))
    page = _page_compte_de(client, ids_b)
    date, montant = _ligne_html(page, f'appel-{ia}'), _ligne_html(page, f'appel-{ia}-montant')
    assert 'href=' not in date and PHRASE_RENVOI in texte(date)
    assert f'action="/copro/appel/{ia}/supprimer"' in montant
    assert page.index(f'ligne-illisible-appel-{ia}"') < page.index(f'ligne-illisible-appel-{ia}-montant"')

def test_sy_c2d_r2_temoin_releve_a_date_impossible_seule_garde_son_lien_corriger(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ids_b = second_lot(db, ids)
    poster_appel(client, ids_b, 1, '2025-01-01', 25_000, 10_000)
    rb = poster_releve(client, db, ids_b, '2025-07-31', -3_000)
    executer(db, "UPDATE copro_releves SET date_arrete = '2025-02-30' WHERE id_releve = ?", (rb,))
    date = _ligne_html(_page_compte_de(client, ids_b), f'releve-{rb}')
    assert f'href="/copro/releve/{rb}/modifier"' in date and 'Corriger' in texte(date) and PHRASE_RENVOI not in texte(date)
    assert client.get(f"/copro/releve/{rb}/modifier").status_code == 200

def test_sy_c2d_r2_deux_lots_sains_en_ecart_les_tuiles_restent_chiffrees(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    _semis_synthese(client, db, ids)
    r = client.get('/copro/')
    assert r.status_code == 200, corps(r)[:300]
    page = sans_script(corps(r))
    assert element(page, 'tuile-ecarts', 'div') == '2'
    assert element(page, 'tuile-lots', 'div') == '2'
    assert element(page, 'tuile-lots-legende', 'div') == 'lot(s) suivis'
    for tuile in ('tuile-ecarts', 'tuile-a-justifier', 'tuile-lots', 'tuile-lots-legende'):
        assert 'vérifier' not in element(page, tuile, 'div')
    assert 'sy-tuile-ecart' in re.search(r'<div class="([^"]*)" data-testid="tuile-ecarts"', page).group(1)

PHRASE_RESERVE_DEBIT = ("Le débit bancaire « PRLV SYNDIC TEST » de 100,00 € a une date illisible : il n'est rapproché d'aucune "
                        "écriture, et les lignes « payé en banque » de ce compte sont à vérifier. Supprimez-le sur l'écran du "
                        "relevé bancaire, puis importez de nouveau ce relevé avec une date lisible.")

PART_DEBIT_ILLISIBLE = ("paiement peut-être payé en banque, à vérifier : −450,00 € (un débit bancaire à date illisible peut "
                        "l'expliquer) : voir la note sous la conclusion")
PART_INEXPLIQUE_450 = "reste à faire justifier par le syndic (paiement non imputé ou appel non vu ?) : −450,00 €"

def test_sy_c2d_r3_g_un_debit_a_date_illisible_n_est_jamais_rapproche_le_compte_le_dit_et_le_geste_existe(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '18/08/2025')
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_verifier', CAUSE_VERIFIER)]
    assert ('part-banque_a_verifier', PART_DEBIT_ILLISIBLE) in conclusion_ecran(page)
    assert not any(t.startswith('reste à faire justifier par le syndic') for t in ecran)
    assert not any('part-banque' == c for c, _t in conclusion_ecran(page))
    assert_reserve_presente(page, ecran, classeur, phrase=PHRASE_RESERVE_DEBIT)
    assert etats_classeur(client, ids) == [('À vérifier', CAUSE_VERIFIER)]
    assert not any("débit du 18/08/2025" in t for _c, t in conclusion_ecran(page))
    zone = bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')
    reserve = re.search(r'(?s)<p\b[^>]*data-testid="reserve-partage-debits"[^>]*>(.*?)</p>', zone).group(1)
    lien = re.search(r'<a href="([^"]*)"', reserve)
    assert lien and html.unescape(lien.group(1)) == '/rapprochement?id_ligne=RB-2'
    assert texte(reserve).endswith('Ouvrir ce débit')
    suite = client.get(html.unescape(lien.group(1)))
    assert suite.status_code == 200, corps(suite)[:300]
    assert 'action="/rapprochement/RB-2/supprimer"' in corps(suite)
    assert client.get(f"/copro/lot/{ids['lot']}").status_code == 200

def test_sy_c2d_r3_g_debits_pointables_ecarte_une_date_au_format_inconnu():
    """Documentation retirée de la version publique."""
    debits = [{'id_ligne': 'RB-1', 'date_operation': '2025-04-10', 'montant_centimes': 100},
              {'id_ligne': 'RB-2', 'date_operation': '31/12/2024', 'montant_centimes': 200},
              {'id_ligne': 'RB-3', 'date_operation': '2025-02-30', 'montant_centimes': 300}]
    avec_report = {'releves': [{'est_report_initial': True, 'date_arrete': '2025-03-31'}]}
    assert [x['id_ligne'] for x in cc.debits_pointables(avec_report, debits)] == ['RB-1']
    assert [x['id_ligne'] for x in cc.debits_pointables({'releves': []}, debits)] == ['RB-1']

def test_sy_c2d_r3_g_debits_a_date_illisible_fonction_pure():
    """Documentation retirée de la version publique."""
    debits = [{'id_ligne': 'RB-1', 'date_operation': '2025-08-10', 'montant_centimes': 100},
              {'id_ligne': 'RB-5', 'date_operation': '18/08/2025', 'montant_centimes': 200},
              {'id_ligne': 'RB-3', 'date_operation': '', 'montant_centimes': 300}]
    assert [x['id_ligne'] for x in cc.debits_a_date_illisible(debits)] == ['RB-3', 'RB-5']
    assert cc.debits_a_date_illisible(debits[:1]) == []

def test_sy_c2d_r3_g_temoin_un_debit_a_date_lisible_ne_porte_aucune_reserve_de_date(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    deplacer_debit(db, 'RB-2', '2025-08-18')
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert 'data-testid="reserve-partage-debits"' not in sans_script(page)
    assert classeur == ecran
    assert etats(page, ra) == [('2025-08-20', 'ecart', CAUSE_BANQUE)]

def test_sy_c2d_r3_f_echeancier_illisible_l_ecran_de_la_copropriete_s_ouvre(syc, caplog):
    """Documentation retirée de la version publique."""
    caplog.set_level(logging.WARNING)
    client, db, ids = syc
    executer(db, "INSERT INTO copro_travaux (id_copro, date_ag, numero_resolution, objet, montant_vote_centimes, id_cle) "
                 "VALUES (?, '2025-03-01', '5', 'Ravalement de façade', 100000, ?)", (ids['copro'], ids['cG']))
    it = une_valeur(db, "SELECT MAX(id_travaux) FROM copro_travaux")
    executer(db, "INSERT INTO copro_travaux_echeances (id_travaux, rang, date_exigibilite, fraction_num, fraction_den) "
                 "VALUES (?, 1, '2025-06-01', 'abc', 1)", (it,))
    page = _page_copro_200(client, ids)
    assert 'échéancier illisible' in texte(bloc(page, f'travaux-{it}', f'form-echeance-{it}'))
    assert any('échéancier' in m and f'travaux {it} ' in m for m in _messages(caplog))
    assert not any('abc' in m for m in _messages(caplog))

def test_sy_c2d_r4_1a_temoin_un_debit_illisible_d_un_autre_montant_ne_change_rien(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    ra = semis_s(client, db, ids, 10_000, '2025-08-20')
    executer(db, "UPDATE releve_bancaire SET montant = -7700, date_operation = '18/08/2025' WHERE id_ligne = 'RB-2'")
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert etats(page, ra) == [('2025-08-20', 'a_justifier', CAUSE_AUCUN)]
    assert classeur[:len(ecran)] == ecran and etats_classeur(client, ids) == [('À justifier', CAUSE_AUCUN)]
    codes = conclusion_ecran(page)
    assert ('part-inexplique', PART_INEXPLIQUE_450) in codes
    assert not any(c in ('part-banque_a_verifier', 'part-banque') for c, _t in codes)

def _ecriture_r4(etat, cause, credit):
    return {'etat': etat, 'cause': cause, 'credit_centimes': credit, 'debit_centimes': 0}

def test_sy_c2d_r4_1a_fonction_pure_marque_la_ligne_que_le_debit_illisible_explique():
    """Documentation retirée de la version publique."""
    ecritures = [_ecriture_r4('a_justifier', 'aucun paiement saisi ne correspond', 10_000),
                 _ecriture_r4('a_justifier', 'aucun paiement saisi ne correspond', 20_000),
                 _ecriture_r4('a_justifier', 'plusieurs paiements saisis correspondent', 10_000)]
    pointages = {7: {'ecritures': ecritures, 'nb_a_justifier': 3, 'nb_ecarts': 0, 'nb_a_verifier': 0}}
    avant = copy.deepcopy(pointages)
    debit = {'id_ligne': 'RB-9', 'date_operation': '18/08/2025', 'montant_centimes': 10_000, 'libelle': 'PRLV'}
    sortie = cc.marquer_debits_illisibles(pointages, [debit])
    assert pointages == avant
    assert [(e['etat'], e['cause']) for e in sortie[7]['ecritures']] == [
        ('a_verifier', 'payé en banque, à vérifier : voir la note sous la conclusion'),
        ('a_justifier', 'aucun paiement saisi ne correspond'),
        ('a_justifier', 'plusieurs paiements saisis correspondent')]
    assert (sortie[7]['nb_a_justifier'], sortie[7]['nb_a_verifier'], sortie[7]['nb_ecarts']) == (2, 1, 0)
    assert cc.marquer_debits_illisibles(pointages, []) == pointages

def _compte_a_la_main(reste):
    """Documentation retirée de la version publique."""
    releve = {'est_report_initial': False, 'date_arrete': '2025-08-31', 'id_releve': 1, 'solde_recalcule_centimes': 0,
              'solde_annonce_centimes': reste, 'solde_recu_centimes': 0, 'ecart_releve_centimes': reste}
    return {'releves': [releve], 'evenements': [], 'solde_recalcule_centimes': 0, 'incomplet': False, 'date_solde': '2025-08-31'}

def test_sy_c2d_r4_1b_fonction_pure_un_ensemble_avec_un_debit_illisible_rend_la_part_a_verifier():
    """Documentation retirée de la version publique."""
    rb1 = {'id_ligne': 'RB-1', 'date_operation': '2025-02-03', 'montant_centimes': 35_000, 'libelle': 'PRLV'}
    rb2 = {'id_ligne': 'RB-2', 'date_operation': '18/08/2025', 'montant_centimes': 10_000, 'libelle': 'PRLV'}
    rb3 = {'id_ligne': 'RB-3', 'date_operation': '2025-08-10', 'montant_centimes': 10_000, 'libelle': 'PRLV'}
    compte = _compte_a_la_main(-45_000)
    for debits in ([rb1, rb2], [rb1, rb2, rb3]):
        c = cc.conclusion_compte(compte, [], debits)
        assert c['parts']['banque'] == 0 and c['parts']['banque_a_verifier'] == -45_000 and c['parts']['inexplique'] == 0
        assert c['debits_banque'] == []

        assert [(k, plat(t)) for k, t in c['lignes_parts']] == [('banque_a_verifier', PART_DEBIT_ILLISIBLE)]
        assert '2025' not in c['lignes_parts'][0][1] and '/' not in c['lignes_parts'][0][1]
    faux = dict(rb2, montant_centimes=7_700)
    c = cc.conclusion_compte(compte, [], [rb1, faux])
    assert c['parts']['inexplique'] == -45_000 and 'banque_a_verifier' not in c['parts']
    assert [(k, plat(t)) for k, t in c['lignes_parts']] == [('inexplique', PART_INEXPLIQUE_450)]

def test_sy_c2d_r4_3_une_erreur_de_programme_dans_les_options_remonte_sur_la_page_du_lot(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc

    def faux(conn):
        raise TypeError('erreur de programme')
    monkeypatch.setattr('routes.copro._options_communes', faux)
    with pytest.raises(TypeError):
        client.get(f"/copro/lot/{ids['lot']}")

def test_sy_c2d_r4_3_une_erreur_de_programme_dans_les_debits_rattaches_remonte_sur_la_page_compte(syc, monkeypatch):
    """Documentation retirée de la version publique."""
    client, db, ids = syc

    def faux(*args, **kwargs):
        raise TypeError('erreur de programme')
    monkeypatch.setattr(cc, 'debits_rattaches', faux)
    with pytest.raises(TypeError):
        client.get(f"/copro/lot/{ids['lot']}/compte")

PHRASE_ECRITURES_AU_MOINS_3 = ("au moins 3 écriture(s) à justifier (3 parmi les 4 à vérifier), 0 paiement(s) absent(s) du relevé, "
                               "4 écriture(s) à vérifier.")

def test_sy_c2d_r6_1_quatre_ecritures_de_meme_montant_un_seul_debit_illisible_au_moins_trois_a_justifier(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    id_r = poster_releve(client, db, ids, '2025-08-31', -40_000)
    lignes = [(d, 'Règlement', None, 10_000) for d in ('2025-02-20', '2025-04-20', '2025-06-20', '2025-08-20')]
    assert poster_ecritures(client, id_r, '2025-08-31', -40_000, lignes, precedent='0').status_code == 302
    deplacer_debit(db, 'RB-2', '18/08/2025')
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert [e for _d, e, _c in etats(page, id_r)] == ['a_verifier'] * 4
    resume = re.search(rf'(?s)data-testid="ecritures-releve-{id_r}">\s*<summary>(.*?)</summary>', page).group(1)
    assert texte(resume) == ("Écritures du relevé du 31/08/2025 : 0 pointée(s), 0 en écart, au moins 3 à justifier "
                             "(3 parmi les 4 à vérifier), 4 à vérifier")
    assert ('conclusion-ecritures', PHRASE_ECRITURES_AU_MOINS_3) in conclusion_ecran(page)
    assert PHRASE_ECRITURES_AU_MOINS_3 in classeur
    assert etats_classeur(client, ids) == [('À vérifier', CAUSE_VERIFIER)] * 4

def test_sy_c2d_r7_1_deux_a_justifier_et_au_moins_trois_parmi_les_verifier_font_au_moins_cinq(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    id_r = poster_releve(client, db, ids, '2025-08-31', -53_086)
    lignes = [(d, 'Règlement', None, 10_000) for d in ('2025-02-20', '2025-04-20', '2025-06-20', '2025-08-20')]
    lignes += [(d, 'Règlement', None, 6_543) for d in ('2025-03-20', '2025-05-20')]
    assert poster_ecritures(client, id_r, '2025-08-31', -53_086, sorted(lignes), precedent='0').status_code == 302
    deplacer_debit(db, 'RB-2', '18/08/2025')
    page, ecran, classeur = page_et_classeur_200(client, ids)
    assert sorted(e for _d, e, _c in etats(page, id_r)) == ['a_justifier'] * 2 + ['a_verifier'] * 4
    resume = re.search(rf'(?s)data-testid="ecritures-releve-{id_r}">\s*<summary>(.*?)</summary>', page).group(1)
    assert texte(resume) == ("Écritures du relevé du 31/08/2025 : 0 pointée(s), 0 en écart, au moins 5 à justifier "
                             "(3 parmi les 4 à vérifier), 4 à vérifier")
    phrase = ("au moins 5 écriture(s) à justifier (3 parmi les 4 à vérifier), 0 paiement(s) absent(s) du relevé, "
              "4 écriture(s) à vérifier.")
    assert ('conclusion-ecritures', phrase) in conclusion_ecran(page)
    assert phrase in classeur
    assert sorted(etats_classeur(client, ids)) == [('À justifier', CAUSE_AUCUN)] * 2 + [('À vérifier', CAUSE_VERIFIER)] * 4

def _ecr_r6(credit, debit=0):
    return {'etat': 'a_justifier', 'cause': 'aucun paiement saisi ne correspond', 'credit_centimes': credit, 'debit_centimes': debit}

def test_sy_c2d_r6_1_fonction_pure_un_debit_n_explique_qu_une_ecriture():
    """Documentation retirée de la version publique."""
    pointages = {7: {'ecritures': [_ecr_r6(10_000)] * 4 + [_ecr_r6(20_000)], 'nb_a_justifier': 5, 'nb_ecarts': 0, 'nb_a_verifier': 0}}

    def debit(montant):
        return {'id_ligne': 'RB-9', 'date_operation': '18/08/2025', 'montant_centimes': montant, 'libelle': 'PRLV'}
    sortie = cc.marquer_debits_illisibles(pointages, [debit(10_000), debit(10_000), debit(20_000), debit(20_000)])
    assert (sortie[7]['nb_a_justifier'], sortie[7]['nb_a_verifier'], sortie[7]['nb_a_justifier_au_moins']) == (0, 5, 2)
    sortie = cc.marquer_debits_illisibles(pointages, [debit(10_000)])
    assert (sortie[7]['nb_a_justifier'], sortie[7]['nb_a_verifier'], sortie[7]['nb_a_justifier_au_moins']) == (1, 4, 3)
    sortie = cc.marquer_debits_illisibles(pointages, [debit(20_000)])
    assert (sortie[7]['nb_a_justifier'], sortie[7]['nb_a_verifier']) == (4, 1) and 'nb_a_justifier_au_moins' not in sortie[7]

def test_sy_c2d_r6_5_un_debit_illisible_a_zero_ne_marque_pas_une_ecriture_sans_credit():
    """Documentation retirée de la version publique."""
    pointages = {7: {'ecritures': [_ecr_r6(0, debit=5_000)], 'nb_a_justifier': 1, 'nb_ecarts': 0, 'nb_a_verifier': 0}}
    nul = {'id_ligne': 'RB-9', 'date_operation': '18/08/2025', 'montant_centimes': 0, 'libelle': 'PRLV'}
    assert cc.marquer_debits_illisibles(pointages, [nul]) == pointages

def test_sy_c2d_r6_5_un_debit_illisible_nul_ou_negatif_ne_complete_aucun_ensemble():
    """Documentation retirée de la version publique."""
    compte = _compte_a_la_main(-45_000)
    rb1 = {'id_ligne': 'RB-1', 'date_operation': '2025-02-03', 'montant_centimes': 50_000, 'libelle': 'PRLV'}
    negatif = {'id_ligne': 'RB-2', 'date_operation': '18/08/2025', 'montant_centimes': -5_000, 'libelle': 'PRLV'}
    c = cc.conclusion_compte(compte, [], [rb1, negatif])
    assert c['parts']['inexplique'] == -45_000 and 'banque_a_verifier' not in c['parts']
    rb3 = {'id_ligne': 'RB-3', 'date_operation': '2025-08-10', 'montant_centimes': 45_000, 'libelle': 'PRLV'}
    c = cc.conclusion_compte(compte, [], [rb3, dict(negatif, montant_centimes=0)])
    assert c['parts']['banque'] == -45_000 and 'banque_a_verifier' not in c['parts']
    assert [x['id_ligne'] for x in c['debits_banque']] == ['RB-3']
