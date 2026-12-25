# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import io
import re
import sqlite3
from pathlib import Path

import pytest

from db import copro_controle as cc
from tests import aides_html

RACINE = Path(__file__).resolve().parent.parent
SOC = 'SOC-SYC1'
MOTS_INTERDITS = re.compile(r"\b(erreur du syndic|indu|indus|illégal|illégale|illégaux|mise en demeure)\b", re.I)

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

def texte(page):
    sans = re.sub(r"<[^>]+>", " ", sans_script(page))
    return re.sub(r'\s+', ' ', html.unescape(sans).replace(' ', ' ').replace(' ', ' ')).strip()

def plat(phrase):
    """Documentation retirée de la version publique."""
    return phrase.replace('\xa0', ' ').replace('\u202f', ' ')

def bloc(page, debut, fin):
    """Documentation retirée de la version publique."""
    page = sans_script(page)
    i = page.index(f'data-testid="{debut}"')
    return page[i:page.index(f'data-testid="{fin}"', i)]

def amorce(db):
    c = ouvrir(db)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) VALUES (?, 'SCI Test C1', 'IR', 0, '123456789')", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) VALUES ('BIEN-C1', ?, 'Adresse fictive', 'Loué', 45.0, 0)", (SOC,))
    c.execute("INSERT INTO syndics (id_syndic, nom) VALUES ('SYN-C1', 'Syndic Test')")
    for ident, date, libelle, montant, sens in (('RB-1', '2025-02-03', 'PRLV SYNDIC TEST', -35_000, 'credit'),
                                                ('RB-2', '2025-08-10', 'PRLV SYNDIC TEST', -10_000, 'credit'),
                                                ('RB-3', '2025-03-01', 'VIR LOCATAIRE', 70_000, 'debit')):
        c.execute("INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) VALUES (?, ?, ?, ?, ?, ?)",
                  (ident, date, libelle, montant, sens, SOC))
    c.commit()
    c.close()

def semer(db):
    amorce(db)
    c = ouvrir(db)
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence du Parc', adresse='Adresse fictive', id_syndic='SYN-C1', id_societe=SOC)
    ids['cG'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    ids['cA'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Ascenseur', type='speciale', total_tantiemes=500)
    ids['lot'] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='12', designation='Appartement', id_bien='BIEN-C1')
    cc.definir_tantiemes(c, ids['lot'], ids['cG'], 100)
    cc.definir_tantiemes(c, ids['lot'], ids['cA'], 50)
    for cle, debut, fin in (('exo', '2025-01-01', '2025-12-31'), ('exo26', '2026-01-01', '2026-12-31')):
        ids[cle] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut=debut, date_fin=fin, nb_appels=4)
        cc.definir_budget_ligne(c, ids[cle], ids['cG'], 1_000_000)
        cc.definir_budget_ligne(c, ids[cle], ids['cA'], 400_000)
    ids['autre'] = cc.creer_copropriete(c, nom='Autre résidence')
    ids['autre_exo'] = cc.creer_exercice(c, id_copro=ids['autre'], date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4)
    c.commit()
    c.close()
    return ids

@pytest.fixture
def syc(app_test, db_test):
    return app_test, db_test, semer(db_test)

def poster_appel(client, ids, rang, exig, g, a, exo='exo'):
    d = {'id_exercice': str(ids[exo]), 'rang': str(rang), 'date_exigibilite': exig,
         'total_annonce_centimes': euros(g + a), f"cle_{ids['cG']}": euros(g), f"cle_{ids['cA']}": euros(a)}
    r = client.post(f"/copro/lot/{ids['lot']}/appel/nouveau?exercice={ids[exo]}", data=d)
    assert r.status_code == 302, corps(r)[:400]

def poster_paiement(client, ids, date, montant, debit=None):
    d = {'id_lot': str(ids['lot']), 'date_paiement': date, 'montant_centimes': euros(montant)}
    if debit:
        d['id_releve_bancaire'] = debit
    r = client.post('/copro/creer/paiement', data=d)
    assert r.status_code == 302, corps(r)[:400]

def poster_releve(client, ids, date, solde):
    r = client.post('/copro/creer/releve', data={'id_lot': str(ids['lot']), 'date_arrete': date,
                                                 'solde_annonce_centimes': euros(solde)})
    assert r.status_code == 302, corps(r)[:400]

def saisir_lot(client, ids, annonce, date_releve='2025-08-31', entre=None):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_paiement(client, ids, '2025-02-03', 35_000, debit='RB-1')
    poster_releve(client, ids, '2025-03-01', 0)
    poster_appel(client, ids, 2, '2025-04-01', 25_300, 10_000)
    poster_paiement(client, ids, '2025-05-01', 20_000)
    poster_appel(client, ids, 3, '2025-07-01', 10_000, 25_000)
    if entre:
        entre()
    poster_releve(client, ids, date_releve, annonce)

def saisir_propre(client, ids, avec_p2=False):
    """Documentation retirée de la version publique."""
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    poster_paiement(client, ids, '2025-02-03', 35_000, debit='RB-1')
    poster_appel(client, ids, 2, '2025-04-01', 25_000, 10_000)
    poster_releve(client, ids, '2025-04-30', 35_000)
    if avec_p2:
        poster_paiement(client, ids, '2025-05-15', 35_000)

def lignes_attendues(annonce):
    """Documentation retirée de la version publique."""
    return [('appel', 35_000, 35_000, 0, None, None, 35_000, 35_000),
            ('paiement', None, None, None, 35_000, None, 0, 0),
            ('releve', None, None, None, None, 0, 0, 0),
            ('appel', 35_300, 35_000, 300, None, None, 35_300, 35_000),
            ('paiement', None, None, None, 20_000, None, 15_300, 15_000),
            ('appel', 35_000, 35_000, 0, None, None, 50_300, 50_000),
            ('releve', None, None, None, None, annonce, 50_300, 50_000)]

def lire_lignes(page):
    """Documentation retirée de la version publique."""
    page = sans_script(page)
    sortie = []
    for m in re.finditer(r'(?s)<tr data-testid="ligne-compte-(\d+)" data-type="(\w+)">(.*?)</tr>', page):
        ligne = {'type': m.group(2)}
        for col in ('appele', 'recalcule', 'ecart', 'paiement', 'syndic', 'recu', 'recalcule-cumule'):
            mm = re.search(r'data-col="%s"(?: data-centimes="(-?\d+)")?' % col, m.group(3))
            assert mm, f"colonne {col} absente"
            ligne[col] = int(mm.group(1)) if mm.group(1) else None
        sortie.append(ligne)
    return sortie

def tuples(lignes):
    return [(l['type'], l['appele'], l['recalcule'], l['ecart'], l['paiement'], l['syndic'], l['recu'], l['recalcule-cumule'])
            for l in lignes]

def empreinte(db):
    c = ouvrir(db)
    try:
        sortie = {}
        for (nom,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY name").fetchall():
            try:
                sortie[nom] = [tuple(r) for r in c.execute(f'SELECT * FROM "{nom}"').fetchall()]
            except sqlite3.DatabaseError:
                sortie[nom] = None
        return sortie
    finally:
        c.close()

def conclusion_du_moteur(db, id_lot, periode=None):
    c = ouvrir(db)
    try:
        res = cc.controler_lot_sql(c, id_lot)
        debits = [p for p in cc.proposer_paiements(c, id_lot) if p['correspond_syndic']]
    finally:
        c.close()
    return res, cc.conclusion_compte(res['compte'], res['appels'], debits, periode)

def test_oracle_lignes_et_soldes_cumules_a_la_main(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    assert tuples(lire_lignes(page)) == lignes_attendues(40_300)

    assert 'Débit bancaire du 03/02/2025 : PRLV SYNDIC TEST' in texte(bloc(page, 'table-compte-lot', 'conclusion-compte'))
    sous = page[page.index('data-testid="bloc-debits-non-saisis"'):]
    assert sous.count('data-testid="debit-non-saisi"') == 1 and 'data-centimes="10000"' in sous
    assert '10/08/2025' in texte(sous) and '100,00 €' in texte(sous)

    assert page.count('data-testid="calcul-appel-') == 3

    m = re.search(r'(?s)<details [^>]*data-testid="calcul-appel-\d+">\s*<summary>[^<]*du 01/07/2025.*?</details>', sans_script(page))
    assert m, "détail de l'appel 3 absent"
    ecarts = {}
    for tr in re.findall(r'(?s)<tr><td>.*?</tr>', m.group(0)):
        cellules = [texte(td) for td in re.findall(r'(?s)<td[^>]*>(.*?)</td>', tr)]
        ecarts[cellules[0]] = cellules[3]
    assert ecarts.get('Générale') == '-150,00 €' and ecarts.get('Ascenseur') == '+150,00 €', ecarts

@pytest.mark.parametrize('annonce, ecart, a, b, c', [
    (40_300, -9_700, 300, -10_000, 0),
    (45_300, -4_700, 300, 0, -5_000),
    (52_300, 2_300, 300, 0, 2_000),
    (50_300, 300, 300, 0, 0),
])
def test_ventilation_a_b_c_somme_et_page(syc, annonce, ecart, a, b, c):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, annonce)
    _res, concl = conclusion_du_moteur(db, ids['lot'])
    assert concl['ecart_centimes'] == ecart
    assert concl['parts'] == {'appels': a, 'banque': b, 'inexplique': c}
    assert a + b + c == ecart
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    phrase = texte(bloc(page, 'conclusion-releve', 'conclusion-paiements'))
    assert f"Écart de {eur(ecart)} au relevé du 31/08/2025, dont :" in phrase
    for code, valeur, mot in (('appels', a, 'appels différents du calcul'), ('banque', b, 'payé en banque mais non saisi'),
                              ('inexplique', c, 'à faire justifier par le syndic')):
        m = re.search(r'<li data-testid="part-%s">(.*?)</li>' % code, sans_script(page), re.S)
        if valeur == 0:
            assert m is None, f"part {code} nulle affichée"
        else:
            assert m and mot in texte(m.group(1)) and sg(valeur) in texte(m.group(1))
    if b:
        assert 'PRLV SYNDIC TEST' in texte(re.search(r'<li data-testid="part-banque">(.*?)</li>', page, re.S).group(1))
    assert 'conforme' not in phrase

def test_conclusion_conforme_et_reste_du(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_propre(client, ids)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    concl = texte(bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis'))
    assert 'Le relevé du syndic du 30/04/2025 est conforme (solde seul : aucune écriture saisie).' in concl
    assert 'Reste dû : 350,00 €' in concl
    assert 'Écart de' not in concl and 'dont :' not in concl and '<li data-testid="part-' not in sans_script(page)

def test_conforme_a_sa_date_si_des_mouvements_suivent(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_propre(client, ids, avec_p2=True)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    concl = texte(bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis'))
    assert ('Relevé du 30/04 conforme à sa date (solde seul : aucune écriture saisie) ; mouvements postérieurs non encore relevés.'
            in concl)
    assert 'Le relevé du syndic du 30/04/2025 est conforme.' not in concl
    assert 'Vous êtes à jour de vos paiements' in concl and 'Reste dû' not in concl

def test_aucun_releve_rien_a_comparer(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    poster_appel(client, ids, 1, '2025-01-01', 25_000, 10_000)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    assert 'Aucun relevé du syndic saisi : rien à comparer.' in texte(page)
    assert 'conforme' not in texte(bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis'))

def test_sur_ou_rien_base_manquante(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc

    def appel_sans_base():
        r = client.post('/copro/creer/appel', data={'id_lot': str(ids['lot']), 'id_exercice': '', 'date_exigibilite': '2025-10-01',
                                                    'total_annonce_centimes': '100,00'})
        assert r.status_code == 302, corps(r)[:400]
    saisir_lot(client, ids, 40_300, date_releve='2025-11-30', entre=appel_sans_base)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    concl = texte(bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis'))
    assert 'Contrôle incomplet : 1 appel(s) sans base de calcul (appel hors budget du 01/10/2025)' in concl
    assert 'conforme' not in concl and 'à jour' not in concl and 'Reste dû' not in concl
    assert 'base manquante' in texte(bloc(page, 'table-compte-lot', 'conclusion-compte'))

def test_parite_avec_le_moteur_et_ecran_controle(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    derniere = lire_lignes(corps(client.get(f"/copro/lot/{ids['lot']}/compte")))[-1]
    c = ouvrir(db)
    try:
        compte = cc.controler_lot_sql(c, ids['lot'])['compte']
    finally:
        c.close()
    assert (derniere['recu'], derniere['recalcule-cumule']) == (compte['solde_recu_centimes'], compte['solde_recalcule_centimes'])
    assert (compte['solde_recu_centimes'], compte['solde_recalcule_centimes']) == (50_300, 50_000)
    controle = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={ids['exo']}"))

    for testid, centimes, vu in (('tuile-solde-recu', 50_300, '503 €'), ('tuile-solde-recalcule', 50_000, '500 €')):
        m = re.search(r'data-testid="%s"><div class="sy-valeur">(.*?)</div>' % testid, controle, re.S)
        assert m and f'data-val="{centimes}"' in m.group(1) and texte(m.group(1)) == vu, testid
    m = re.search(r'<a class="([^"]*)" data-testid="suivi-compte" href="([^"]*)"', controle)
    assert m and 'btn-outline-secondary' in m.group(1) and 'btn-primary' not in m.group(1)
    assert m.group(2).startswith(f"/copro/lot/{ids['lot']}/compte")

def test_filtre_exercice_soldes_a_la_veille_et_derniere_ligne_identique(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    poster_appel(client, ids, 1, '2026-01-01', 25_000, 10_000, exo='exo26')
    base = f"/copro/lot/{ids['lot']}/compte"
    tout = lire_lignes(corps(client.get(base)))
    assert tuples(tout)[:7] == lignes_attendues(40_300) and tuples(tout)[7] == ('appel', 35_000, 35_000, 0, None, None, 85_300, 85_000)
    page26 = corps(client.get(f"{base}?exercice={ids['exo26']}"))
    lignes26 = lire_lignes(page26)
    assert tuples(lignes26) == [('appel', 35_000, 35_000, 0, None, None, 85_300, 85_000)]
    assert re.search(r'data-testid="debut-solde-recu" data-centimes="50300"', page26)
    assert re.search(r'data-testid="debut-solde-recalcule" data-centimes="50000"', page26)
    assert 'Solde au début de la période' in texte(page26)
    assert lignes26[-1] == tout[-1]
    assert 'Aucun relevé du syndic pour cette période : rien à comparer.' in texte(page26)
    assert 'conforme' not in texte(bloc(page26, 'conclusion-compte', 'bloc-debits-non-saisis'))
    page25 = corps(client.get(f"{base}?exercice={ids['exo']}"))
    assert tuples(lire_lignes(page25)) == lignes_attendues(40_300)
    assert re.search(r'data-testid="debut-solde-recu" data-centimes="0"', page25)
    assert 'Solde au début de la période' not in texte(corps(client.get(base)))
    assert f"Écart de {eur(-9_700)} au relevé du 31/08/2025" in texte(page25)

def test_export_classeur_nombres_egaux_a_la_page(syc):
    """Documentation retirée de la version publique."""
    openpyxl = pytest.importorskip('openpyxl')
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    r = client.get(f"/copro/lot/{ids['lot']}/compte.xlsx")
    assert r.status_code == 200
    assert f"compte_copro_lot{ids['lot']}.xlsx" in r.headers.get('Content-Disposition', '')
    ws = openpyxl.load_workbook(io.BytesIO(r.data)).active
    lignes = list(ws.iter_rows(values_only=True))
    debut = next(i for i, l in enumerate(lignes) if l[0] == 'Date')
    donnees = []
    for l in lignes[debut + 1:]:
        if l[0] in (None, ''):
            break
        donnees.append(l)
    assert len(donnees) == 7
    page_lignes = lire_lignes(page)
    colonnes = {'appele': 2, 'recalcule': 3, 'ecart': 4, 'paiement': 5, 'syndic': 7, 'recu': 8, 'recalcule-cumule': 9}
    for ligne_page, ligne_xl, attendu in zip(page_lignes, donnees, lignes_attendues(40_300)):
        for col, idx in colonnes.items():
            valeur, cents_page = ligne_xl[idx], ligne_page[col]
            if cents_page is None:
                assert valeur in (None, ''), (col, valeur)
            else:
                assert isinstance(valeur, (int, float)) and not isinstance(valeur, bool), f"{col} en texte : {valeur!r}"
                assert round(valeur * 100) == cents_page
    assert [round(l[colonnes['recu']] * 100) for l in donnees] == [t[6] for t in lignes_attendues(40_300)]
    cellules = [plat(str(v)) for l in lignes for v in l if v not in (None, '')]
    assert any(f"Écart de {eur(-9_700)} au relevé du 31/08/2025, dont :" in v for v in cellules)
    assert any('Reste dû' in v or 'à jour de vos paiements' in v for v in cellules)
    apres = next(i for i, l in enumerate(lignes) if l[0] == 'Débits au syndic non enregistrés comme paiements')
    assert round(lignes[apres + 1][2] * 100) == 10_000

def test_garde_404_lecture_seule_exercice_etranger(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    assert client.get('/copro/lot/999999/compte').status_code == 404
    assert client.get('/copro/lot/999999/compte.xlsx').status_code == 404
    avant = empreinte(db)
    base = f"/copro/lot/{ids['lot']}/compte"
    sans_filtre = corps(client.get(base))
    r = client.get(f"{base}?exercice={ids['autre_exo']}")
    assert r.status_code == 200
    page = corps(r)
    assert 'n’appartient pas à la copropriété de ce lot' in texte(page)
    assert tuples(lire_lignes(page)) == lignes_attendues(40_300) and 'Solde au début de la période' not in texte(page)
    assert client.get(f"{base}.xlsx?exercice={ids['autre_exo']}").status_code == 200
    assert client.get(f"{base}?exercice=abc").status_code == 200
    assert empreinte(db) == avant
    assert sans_filtre

def test_ecran_epure_sans_mot_interne_ni_bouton_plein(syc):
    """Documentation retirée de la version publique."""
    client, db, ids = syc
    saisir_lot(client, ids, 40_300)
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    zone = page[page.index('data-testid="barre-exercice"'):page.index('data-testid="table-debits"')]
    assert 'btn-primary' not in zone
    t = texte(zone)
    assert not re.search(r'\bNone\b|\bstatut\b|centimes|id_', t)
    assert not MOTS_INTERDITS.search(t)
    for libelle in ('Libellé', 'Solde reçu cumulé', 'Solde recalculé cumulé', 'Écart', 'Appelé par le syndic', 'Exporter vers Excel'):
        assert libelle in t, libelle
    for montant in (35_300, 50_300, 40_300, 15_000):
        assert eur(montant) in t, montant
    gabarit = (RACINE / 'templates' / 'copro' / 'compte.html').read_text(encoding='utf-8')
    assert not MOTS_INTERDITS.search(gabarit) and 'btn-primary' not in gabarit

def faux_compte(annonce, recu=50_300, recalcule=50_000, date='2025-08-31', solde_jour=None, evenements=()):
    return {'releves': [{'id_releve': 1, 'date_arrete': date, 'solde_annonce_centimes': annonce, 'solde_recu_centimes': recu,
                         'solde_recalcule_centimes': recalcule, 'ecart_releve_centimes': annonce - recu, 'est_report_initial': False}],
            'evenements': list(evenements), 'incomplet': False, 'date_solde': '2025-12-31',
            'solde_recalcule_centimes': recalcule if solde_jour is None else solde_jour}

def debit(ident, date, montant):
    return {'id_ligne': ident, 'date_operation': date, 'libelle': 'PRLV SYNDIC', 'montant_centimes': montant, 'correspond_syndic': True}

@pytest.mark.parametrize('debits, parts', [
    ([debit('D1', '2025-08-10', 10_000)], (300, -10_000, 0)),
    ([debit('D1', '2025-08-01', 4_000), debit('D2', '2025-08-10', 6_000)], (300, -10_000, 0)),
    ([debit('D1', '2025-08-10', 4_000), debit('D2', '2025-08-11', 7_000)], (300, 0, -10_000)),
    ([debit('D1', '2025-09-05', 10_000)], (300, 0, -10_000)),
    ([debit('D1', '2025-08-10', 10_100)], (300, 0, -10_000)),
    ([debit('D1', '2025-08-05', 10_000), debit('D2', '2025-08-10', 10_000)], (300, 0, -10_000)),
    ([], (300, 0, -10_000)),
])
def test_part_b_exacte_sinon_absente(debits, parts):
    """Documentation retirée de la version publique."""
    concl = cc.conclusion_compte(faux_compte(40_300), [], debits)
    assert concl['ecart_centimes'] == -9_700
    assert (concl['parts']['appels'], concl['parts']['banque'], concl['parts']['inexplique']) == parts
    assert sum(parts) == -9_700

def test_part_b_jamais_sur_un_reste_positif():
    """Documentation retirée de la version publique."""
    concl = cc.conclusion_compte(faux_compte(60_300), [], [debit('D1', '2025-08-10', 10_000)])
    assert concl['ecart_centimes'] == 10_300
    assert (concl['parts']['appels'], concl['parts']['banque'], concl['parts']['inexplique']) == (300, 0, 10_000)

def test_phrases_des_paiements_pures():
    """Documentation retirée de la version publique."""
    assert 'Reste dû : 350,00 €' in plat(cc.conclusion_compte(faux_compte(0, 0, 35_000, solde_jour=35_000), [])['phrase_paiements'])
    nul = cc.conclusion_compte(faux_compte(0, 0, 0, solde_jour=0), [])
    assert 'Vous êtes à jour de vos paiements' in nul['phrase_paiements'] and nul['a_jour'] and 'avance' not in nul['phrase_paiements']
    avance = plat(cc.conclusion_compte(faux_compte(0, 0, 0, solde_jour=-5_000), [])['phrase_paiements'])
    assert 'Vous êtes à jour de vos paiements' in avance and 'avance de 50,00 €' in avance
    incomplet = faux_compte(0, 0, None)
    incomplet['incomplet'] = True
    c = cc.conclusion_compte(incomplet, [{'id_appel': 1, 'rang': 2, 'date_exigibilite': '2025-04-01', 'attendu_total_centimes': None}])
    assert 'Contrôle incomplet' in c['phrase_paiements'] and 'à jour' not in c['phrase_paiements']
    assert 'Contrôle incomplet : 1 appel(s) sans base de calcul (appel n° 2 du 01/04/2025)' in c['phrase_releve'] and not c['conforme']
