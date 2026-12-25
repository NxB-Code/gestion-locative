# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

from db import copro_controle as cc
from db.copro_controle import CoproInvalide
from tests.test_sy2_ecrans import NBSP, amorce, cellule, corps, ouvrir, semer, tables, texte_cellule

RACINE = Path(__file__).resolve().parent.parent
SOC, AUTRE_SOC = 'SOC-R2', 'SOC-R2-AUTRE'

@pytest.fixture
def conn(db_test):
    c = sqlite3.connect(db_test)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    for id_soc in (SOC, AUTRE_SOC):
        c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) "
                  "VALUES (?, ?, 'IR', 0, '123456789')", (id_soc, 'SCI ' + id_soc))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, statut_bien, surface_m2, archive) "
              "VALUES ('BIEN-R2', ?, 'Adresse', 'Loué', 45.0, 0)", (SOC,))
    for ident, soc, montant in (('RB-A', SOC, -50_000), ('RB-B', AUTRE_SOC, -9_000)):
        c.execute("INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe) "
                  "VALUES (?, '2025-02-03', 'PRLV', ?, 'debit', ?)", (ident, montant, soc))
    c.commit()
    yield c
    c.close()

@pytest.fixture
def base(app_test, db_test):
    return app_test, db_test, semer(db_test)

def _copro(conn, societe=SOC):
    copro = cc.creer_copropriete(conn, nom='C', id_societe=societe)
    lot = cc.creer_lot(conn, id_copro=copro, numero_lot='1')
    cle = cc.creer_cle(conn, id_copro=copro, libelle='Générale', type='generale', total_tantiemes=1000)
    cc.definir_tantiemes(conn, lot, cle, 100)
    exo = cc.creer_exercice(conn, id_copro=copro, date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4)
    cc.definir_budget_ligne(conn, exo, cle, 1_000_000)
    return copro, lot, cle, exo

@pytest.mark.parametrize('action', [
    lambda c, s: cc.creer_cle(c, id_copro=s[0], libelle='G', type='generale', total_tantiemes='99999999999999999999'),
    lambda c, s: cc.creer_cle(c, id_copro=s[0], libelle='G', type='generale', total_tantiemes=10 ** 9 + 1),
    lambda c, s: cc.creer_releve(c, id_lot=s[1], date_arrete='2025-01-01', solde_annonce_centimes=10 ** 12 + 1),
    lambda c, s: cc.creer_releve(c, id_lot=s[1], date_arrete='2025-01-01', solde_annonce_centimes=-(10 ** 12 + 1)),
    lambda c, s: cc.creer_appel(c, id_lot=s[1], date_exigibilite='2025-05-01', total_annonce_centimes='9' * 22),
    lambda c, s: cc.definir_budget_ligne(c, s[3], s[2], 10 ** 12 + 1),
    lambda c, s: cc.definir_tantiemes(c, s[1], s[2], 10 ** 9 + 1),
    lambda c, s: cc.creer_exercice(c, id_copro=s[0], date_debut='2027-01-01', date_fin='2027-12-31', fonds_travaux_annuel_centimes=10 ** 13),
], ids=['entier_geant', 'entier_borne_plus_1', 'montant_borne_plus_1', 'montant_borne_moins_1', 'montant_22_chiffres',
        'budget_borne', 'tantiemes_borne', 'fonds_travaux_borne'])
def test_i8_valeur_hors_bornes_est_un_refus_lisible_et_non_une_exception_de_base(conn, action):
    s = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        action(conn, s)
    assert 'hors limites' in str(exc.value)

def test_i8_les_bornes_elles_memes_sont_acceptees(conn):
    s = _copro(conn)
    cc.creer_releve(conn, id_lot=s[1], date_arrete='2025-01-01', solde_annonce_centimes=10 ** 12)
    cc.creer_releve(conn, id_lot=s[1], date_arrete='2025-01-02', solde_annonce_centimes=-(10 ** 12))
    cc.creer_cle(conn, id_copro=s[0], libelle='Max', type='speciale', total_tantiemes=10 ** 9)

@pytest.mark.parametrize('brut', ['1_000', '１０００', '١٠٠٠', '1e3', '0x10', '1.000', '--5', '+-5', '5-', '12 a'],
                         ids=['soulignes', 'pleine_chasse', 'arabe', 'exposant', 'hexa', 'point', 'double_signe', 'signes',
                              'signe_final', 'lettre'])
def test_i8_m7_seuls_les_chiffres_ascii_un_signe_et_des_espaces_sont_acceptes(conn, brut):
    s = _copro(conn)
    with pytest.raises(CoproInvalide):
        cc.creer_releve(conn, id_lot=s[1], date_arrete='2025-01-01', solde_annonce_centimes=brut)

@pytest.mark.parametrize('brut,attendu', [('1 000', 1000), (' -250 ', -250), ('+7', 7), ('- 12', -12), ('1 000', 1000)])
def test_i8_les_espaces_et_le_signe_restent_acceptes(conn, brut, attendu):
    s = _copro(conn)
    cc.creer_releve(conn, id_lot=s[1], date_arrete='2025-01-01', solde_annonce_centimes=brut)
    assert conn.execute("SELECT solde_annonce_centimes FROM copro_releves").fetchone()[0] == attendu

@pytest.mark.parametrize('date', ['２０２５-01-01', '2025-０1-01', '٢٠٢٥-01-01', '2025-1-1', '2025/01/01', '2025-01-01x', '0000-01-01'],
                         ids=['pleine_chasse', 'mois_pleine_chasse', 'arabe', 'sans_zero', 'barres', 'suffixe', 'annee_zero'])
def test_i8_date_en_chiffres_non_ascii_ou_mal_formee_est_refusee_en_francais(conn, date):
    s = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        cc.creer_releve(conn, id_lot=s[1], date_arrete=date, solde_annonce_centimes=0)
    assert 'date' in str(exc.value).lower()

def test_i8_route_les_saisies_hors_bornes_donnent_422_en_francais_sans_ecriture(base, monkeypatch):
    client, db, ids = base
    monkeypatch.setitem(client.application.config, 'PROPAGATE_EXCEPTIONS', True)
    cas = [
        ('/copro/creer/cle', {'id_copro': ids['copro'], 'libelle': 'Géante', 'type': 'generale',
                              'total_tantiemes': '99999999999999999999'}, 'hors limites'),
        ('/copro/creer/releve', {'id_lot': ids['lot'], 'date_arrete': '２０２５-01-01', 'solde_annonce_centimes': '0'}, 'invalide'),
        ('/copro/creer/appel', {'id_lot': ids['lot'], 'date_exigibilite': '2025-05-01', 'total_annonce_centimes': '9' * 22},
         'montant illisible'),
        ('/copro/creer/exercice', {'id_copro': ids['copro'], 'date_debut': '2027-01-01', 'date_fin': '2027-12-31',
                                   'statut_budget': 'vote', 'nb_appels': '１２'}, "pas un nombre entier"),
        (f"/copro/travaux/{ids['travaux']}/echeance", {'rang': '2', 'date_exigibilite': '2025-07-01', 'fraction': '²/3'},
         'Fraction illisible'),
        (f"/copro/travaux/{ids['travaux']}/echeance", {'rang': '2', 'date_exigibilite': '2025-07-01', 'fraction': '1/' + '9' * 30},
         'hors limites'),
        (f"/copro/{ids['copro']}/tantiemes", {f"t_{ids['lot']}_{ids['cle']}": '9' * 20}, 'hors limites'),
    ]
    for url, data, fragment in cas:
        avant = (tables(db, False), tables(db, True))
        r = client.post(url, data=data)
        assert r.status_code == 422, (url, r.status_code)
        m = re.search(r'data-testid="copro-erreur">(.*?)</div>', corps(r), re.S)
        assert m and fragment in m.group(1), (url, m and m.group(1))
        assert (tables(db, False), tables(db, True)) == avant, url

@pytest.mark.parametrize('exception', [sqlite3.IntegrityError('CHECK constraint failed: x'), OverflowError('too large')],
                         ids=['contrainte_de_base', 'entier_trop_grand'])
def test_i8_route_une_erreur_de_base_residuelle_est_ramenee_a_un_422_en_francais(base, monkeypatch, exception):
    client, db, ids = base

    def casse(*a, **k):
        raise exception
    monkeypatch.setattr(cc, 'creer', casse)
    r = client.post('/copro/creer/cle', data={'id_copro': ids['copro'], 'libelle': 'Z', 'type': 'generale', 'total_tantiemes': '10'})
    assert r.status_code == 422 and 'Saisie refusée' in corps(r)

def test_i7_le_temoin_voit_une_reecriture_qui_garde_le_meme_nombre_de_lignes(base):
    client, db, ids = base
    avant = tables(db, False)
    c = ouvrir(db)
    c.execute("UPDATE releve_bancaire SET libelle = libelle || '*'")
    c.commit()
    c.close()
    apres = tables(db, False)
    assert apres['releve_bancaire'][0] == avant['releve_bancaire'][0]
    assert apres['releve_bancaire'][1] != avant['releve_bancaire'][1] and apres != avant
    assert {k: v for k, v in apres.items() if k != 'releve_bancaire'} == {k: v for k, v in avant.items() if k != 'releve_bancaire'}

def test_i1_la_colonne_existe_dans_la_creation_de_la_migration(conn):
    assert 'id_exercice_regularise' in {r[1] for r in conn.execute("PRAGMA table_info(copro_appel_lignes)")}
    assert 'id_exercice_regularise' in cc._ENTITES['appel_ligne'][2]

def test_i1_ligne_de_regularisation_garde_son_exercice_les_autres_natures_l_ignorent(conn):
    copro, lot, cle, exo = _copro(conn)
    a = cc.creer_appel(conn, id_lot=lot, date_exigibilite='2026-06-15', total_annonce_centimes=10_000)
    reg = cc.creer_appel_ligne(conn, id_appel=a, nature='regularisation', montant_centimes=10_000, id_exercice_regularise=exo)
    autre = cc.creer_appel_ligne(conn, id_appel=a, nature='frais', montant_centimes=5, id_exercice_regularise=exo)
    lire = lambda i: conn.execute("SELECT id_exercice_regularise FROM copro_appel_lignes WHERE id_ligne = ?", (i,)).fetchone()[0]
    assert lire(reg) == exo and lire(autre) is None

def test_i1_l_exercice_regularise_doit_etre_celui_de_la_copropriete_du_lot(conn):
    copro, lot, cle, exo = _copro(conn)
    copro2, _lot2, _cle2, exo2 = _copro(conn)
    a = cc.creer_appel(conn, id_lot=lot, date_exigibilite='2026-06-15', total_annonce_centimes=1)
    with pytest.raises(CoproInvalide):
        cc.creer_appel_ligne(conn, id_appel=a, nature='regularisation', montant_centimes=1, id_exercice_regularise=exo2)
    with pytest.raises(CoproInvalide):
        cc.creer_appel_ligne(conn, id_appel=a, nature='regularisation', montant_centimes=1, id_exercice_regularise=99999)

def test_i1_supprimer_l_exercice_designe_vide_la_designation(conn):
    copro, lot, cle, exo = _copro(conn)
    exo2 = cc.creer_exercice(conn, id_copro=copro, date_debut='2026-01-01', date_fin='2026-12-31')
    a = cc.creer_appel(conn, id_lot=lot, date_exigibilite='2027-06-15', total_annonce_centimes=1)
    l = cc.creer_appel_ligne(conn, id_appel=a, nature='regularisation', montant_centimes=1, id_exercice_regularise=exo2)
    cc.supprimer_exercice(conn, exo2)
    assert conn.execute("SELECT id_exercice_regularise FROM copro_appel_lignes WHERE id_ligne = ?", (l,)).fetchone()[0] is None

def test_i1_de_bout_en_bout_regularisation_sur_appel_hors_budget_est_conforme(conn):
    """Documentation retirée de la version publique."""
    copro, lot, cle, e1 = _copro(conn)
    cc.modifier_exercice(conn, e1, comptes_approuves=1)
    cc.definir_budget_ligne(conn, e1, cle, 1_000_000, 1_100_000)
    e2 = cc.creer_exercice(conn, id_copro=copro, date_debut='2026-01-01', date_fin='2026-12-31', nb_appels=4)
    cc.definir_budget_ligne(conn, e2, cle, 1_000_000)
    for exo, annee in ((e1, 2025), (e2, 2026)):
        for rang in range(1, 5):
            a = cc.creer_appel(conn, id_lot=lot, id_exercice=exo, rang=rang, date_exigibilite=f'{annee}-{3 * rang - 2:02d}-01',
                               total_annonce_centimes=25_000)
            cc.creer_appel_ligne(conn, id_appel=a, nature='budget', id_cle=cle, montant_centimes=25_000)
    hors = cc.creer_appel(conn, id_lot=lot, date_exigibilite='2026-06-15', total_annonce_centimes=10_000)
    cc.creer_appel_ligne(conn, id_appel=hors, nature='regularisation', libelle='Régul. 2025', montant_centimes=10_000)
    res = cc.controler_lot_sql(conn, lot, '2026-11-01')
    r = [x for x in res['regularisations'] if x['id_exercice'] == e1][0]
    assert r['statut'] == cc.CONFORME and r['recu_centimes'] == r['attendu_centimes'] == 10_000
    assert res['synthese']['a_justifier_centimes'] == 0

def test_i1_le_formulaire_de_ligne_propose_par_defaut_le_dernier_exercice_clos_avant_l_exigibilite(base):
    client, db, ids = base
    c = ouvrir(db)
    e24 = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2024-01-01', date_fin='2024-12-31')
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    select = re.search(r'<select[^>]*id="sy-ligne-%d-id_exercice_regularise"[^>]*>(.*?)</select>' % ids['appel1'], page, re.S).group(1)
    assert re.search(r'value="%d"\s+selected' % e24, select) and 'Selon la date' in select

    client.post('/copro/creer/appel_ligne', data={'id_appel': ids['appel1'], 'nature': 'regularisation', 'montant_centimes': '1,00',
                                                  'id_exercice_regularise': e24})
    client.post('/copro/creer/appel_ligne', data={'id_appel': ids['appel1'], 'nature': 'frais', 'montant_centimes': '1,00',
                                                  'id_exercice_regularise': e24})
    c = ouvrir(db)
    lignes = dict(c.execute("SELECT nature, id_exercice_regularise FROM copro_appel_lignes WHERE nature IN ('regularisation', 'frais')").fetchall())
    c.close()
    assert lignes == {'regularisation': e24, 'frais': None}

def test_b1_un_second_appel_du_meme_rang_est_accepte_avec_un_avertissement(base):
    client, db, ids = base
    donnees = {'id_lot': ids['lot'], 'id_exercice': ids['exo'], 'rang': '1', 'date_exigibilite': '2025-01-15',
               'total_annonce_centimes': '1,00'}
    r = client.post('/copro/creer/appel', data=donnees, follow_redirects=True)
    assert r.status_code == 200 and 'un appel de même rang existe déjà' in corps(r)
    assert tables(db, True)['copro_appels'] == 3
    r = client.post('/copro/creer/appel', data=dict(donnees, rang='3', date_exigibilite='2025-07-01'), follow_redirects=True)
    assert r.status_code == 200 and 'un appel de même rang existe déjà' not in corps(r)

def test_b1_sur_base_un_appel_saisi_deux_fois_est_un_doublon_et_le_solde_recalcule_l_ignore(conn):
    copro, lot, cle, exo = _copro(conn)
    cc.modifier_exercice(conn, exo, fonds_travaux_annuel_centimes=120_000)
    for jour in ('2025-01-01', '2025-01-15'):
        a = cc.creer_appel(conn, id_lot=lot, id_exercice=exo, rang=1, date_exigibilite=jour, total_annonce_centimes=28_000)
        cc.creer_appel_ligne(conn, id_appel=a, nature='budget', id_cle=cle, montant_centimes=25_000)
        cc.creer_appel_ligne(conn, id_appel=a, nature='fonds_travaux', montant_centimes=3_000)
    res = cc.controler_lot_sql(conn, lot, '2025-03-01')
    assert [(r['statut'], r['doublon']) for r in res['appels']] == [(cc.CONFORME, False), (cc.ECART, True)]
    assert res['synthese']['a_justifier_centimes'] == 3_000 and res['compte']['effet_erreurs_centimes'] == 28_000
    assert cc.appels_meme_rang(conn, res['appels'][0]['id_appel'])[0]['id_appel'] == res['appels'][1]['id_appel']

def test_m2_la_date_d_emission_ne_peut_pas_suivre_la_date_d_exigibilite(conn):
    copro, lot, cle, exo = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        cc.creer_appel(conn, id_lot=lot, date_emission='2025-02-01', date_exigibilite='2025-01-01', total_annonce_centimes=1)
    assert 'émission' in str(exc.value)
    cc.creer_appel(conn, id_lot=lot, date_emission='2025-01-01', date_exigibilite='2025-01-01', total_annonce_centimes=1)
    cc.creer_appel(conn, id_lot=lot, date_emission='2024-12-10', date_exigibilite='2025-01-01', total_annonce_centimes=1)

def test_m6_le_montant_du_paiement_est_celui_du_debit(conn):
    copro, lot, cle, exo = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=5_000_00, id_releve_bancaire='RB-A')
    assert 'doit être celui du débit' in str(exc.value) and '500,00' in str(exc.value)
    with pytest.raises(CoproInvalide):
        cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=49_999, id_releve_bancaire='RB-A')
    assert conn.execute("SELECT COUNT(*) FROM copro_paiements").fetchone()[0] == 0
    cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=50_000, id_releve_bancaire='RB-A')
    cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-04', montant_centimes=1_234)

def test_m6_le_debit_doit_appartenir_a_la_societe_du_lot(conn):
    copro, lot, cle, exo = _copro(conn)
    with pytest.raises(CoproInvalide) as exc:
        cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=9_000, id_releve_bancaire='RB-B')
    assert 'société du lot' in str(exc.value)

def test_m6_societe_du_lot_inconnue_aucun_debit_n_est_propose_ni_accepte(conn):
    copro, lot, cle, exo = _copro(conn, societe=None)
    assert cc.proposer_paiements(conn, lot) == []
    for ident, montant in (('RB-A', 50_000), ('RB-B', 9_000)):
        with pytest.raises(CoproInvalide) as exc:
            cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=montant, id_releve_bancaire=ident)
        assert 'Société du lot inconnue' in str(exc.value)

    cc.modifier_lot(conn, lot, id_bien='BIEN-R2')
    assert [p['id_ligne'] for p in cc.proposer_paiements(conn, lot)] == ['RB-A']
    cc.creer_paiement(conn, id_lot=lot, date_paiement='2025-02-03', montant_centimes=50_000, id_releve_bancaire='RB-A')

def test_m6_route_paiement_d_un_autre_montant_que_le_debit_est_refuse(base):
    client, db, ids = base
    avant = (tables(db, False), tables(db, True))
    r = client.post('/copro/creer/paiement', data={'id_lot': ids['lot'], 'date_paiement': '2025-02-03', 'montant_centimes': '100,00',
                                                    'id_releve_bancaire': 'RB-1'})
    assert r.status_code == 422 and 'doit être celui du débit' in corps(r)
    assert (tables(db, False), tables(db, True)) == avant

def _tuile(page, testid='tuile-a-justifier'):
    m = re.search(r'data-testid="%s">(.*?)</div></div>' % testid, page, re.S)
    return texte_cellule(m.group(1)), re.search(r'title="([^"]*)"', m.group(1)).group(1).replace(NBSP, ' ')

def test_b3_le_survol_donne_la_repartition_en_defaveur_et_en_faveur(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    texte, titre = _tuile(page)
    assert texte.startswith('1 235 €')
    assert titre == '1 234,56 € — dont 1 234,56 € en défaveur, 0,00 € en faveur de la SCI'

    c = ouvrir(db)
    a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=ids['exo'], rang=3, date_exigibilite='2025-07-01', total_annonce_centimes=25_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='budget', id_cle=ids['cle'], montant_centimes=25_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', montant_centimes=0)
    c.commit()
    c.close()
    texte, titre = _tuile(corps(client.get(f"/copro/lot/{ids['lot']}")))
    assert titre == '1 264,56 € — dont 1 234,56 € en défaveur, 30,00 € en faveur de la SCI'
    synth = corps(client.get('/copro/'))
    m = re.search(r'data-testid="tuile-a-justifier">.*?title="([^"]*)"', synth, re.S)
    assert 'dont' in m.group(1) and 'en faveur de la SCI' in m.group(1)

def test_i9_bandeau_a_faire_justifier_et_bandeau_des_ecarts_de_provision_sont_separes(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    justifier = re.search(r'<div class="sy-bandeau-ecart"[^>]*data-testid="bandeau-ecart">(.*?)</div>', page, re.S).group(1)
    provision = re.search(r'<div class="sy-bandeau-provision"[^>]*data-testid="bandeau-provision">(.*?)</div>', page, re.S).group(1)
    assert 'À faire justifier' in justifier and 'Écarts de provision, rattrapés à la régularisation' in provision
    assert f'data-code="ecart_appel"' in justifier and justifier.count('<li') == 1
    assert 'écart de 1 234,56 €' in texte_cellule(justifier)
    assert provision.count('<li') == 1 and '5,00 €' in texte_cellule(provision)
    assert 'à faire justifier' not in texte_cellule(provision)
    assert 'sy-bandeau-provision' in (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    style = (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    assert re.search(r'\.sy-bandeau-provision\s*\{[^}]*var\(--gl-attention\)', style)
    assert re.search(r'\.sy-bandeau-ecart\s*\{[^}]*var\(--gl-erreur\)', style)

def test_i9_la_pastille_d_un_ecart_provisionnel_est_en_attention_et_celle_d_un_ecart_definitif_en_erreur(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    prov, defi = cellule(page, f"statut-appel-{ids['appel1']}"), cellule(page, f"statut-appel-{ids['appel2']}")
    assert 'sy-pastille-verifier' in prov and 'sy-pastille-ecart' not in prov and 'data-statut="ECART"' in prov
    assert 'sy-pastille-ecart' in defi and 'sy-pastille-verifier' not in defi and texte_cellule(defi) == 'Écart'
    assert texte_cellule(prov) == 'Écart'

def test_i10_la_cellule_d_ecart_d_un_appel_a_verifier_dont_la_decision_est_arrondi_n_est_pas_rouge(conn, app_test, db_test):
    """Documentation retirée de la version publique."""
    ids = semer(db_test)
    c = ouvrir(db_test)
    a = cc.creer_appel(c, id_lot=ids['lot'], id_exercice=ids['exo'], rang=3, date_exigibilite='2025-07-01', total_annonce_centimes=1)
    cc.creer_appel_ligne(c, id_appel=a, nature='budget', id_cle=ids['cle'], montant_centimes=25_000)
    cc.creer_appel_ligne(c, id_appel=a, nature='fonds_travaux', montant_centimes=3_001)
    cc.creer_appel_ligne(c, id_appel=a, nature='frais', libelle='Frais', montant_centimes=1_500)
    c.commit()
    c.close()
    page = corps(app_test.get(f"/copro/lot/{ids['lot']}"))
    cell = cellule(page, f'ecart-appel-{a}')
    assert 'sy-ecart-arrondi' in cell and 'sy-ecart-definitif' not in cell and texte_cellule(cell) == '+0,01 €'
    statut = cellule(page, f'statut-appel-{a}')
    assert 'data-statut="A_VERIFIER"' in statut and 'lignes recalculées : arrondi' in texte_cellule(statut)
    ligne_ft = re.search(r'data-testid="statut-ligne-%d-2">(.*?)</td>' % a, page, re.S).group(1)
    assert 'data-statut="ARRONDI"' in ligne_ft

def test_m5_le_filtre_d_exercice_s_applique_aux_tuiles_et_aux_bandeaux(base):
    client, db, ids = base
    c = ouvrir(db)
    e2 = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31')
    c.commit()
    c.close()
    page2 = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={e2}"))
    assert 'data-testid="appels-vides"' in page2
    assert 'data-testid="bandeau-ecart"' not in page2 and 'data-testid="bandeau-provision"' not in page2
    assert _tuile(page2)[0].startswith('0 €') and re.search(r'data-testid="tuile-ecarts"><div class="sy-valeur">0</div>', page2)
    page1 = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={ids['exo']}"))
    assert 'data-testid="bandeau-ecart"' in page1 and _tuile(page1)[0].startswith('1 235 €')
    tous = corps(client.get(f"/copro/lot/{ids['lot']}?exercice=tous"))
    assert _tuile(tous)[0].startswith('1 235 €') and re.search(r'data-testid="tuile-ecarts"><div class="sy-valeur">2</div>', tous)

def test_m5_un_releve_n_entre_que_dans_l_exercice_dont_il_porte_la_date(base):
    client, db, ids = base
    c = ouvrir(db)
    e2 = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31')
    cc.creer_releve(c, id_lot=ids['lot'], date_arrete='2026-03-31', solde_annonce_centimes=777_000)
    c.commit()
    c.close()
    p2026 = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={e2}"))
    p2025 = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={ids['exo']}"))

    assert _tuile(p2026)[0].startswith('5 970 €') and _tuile(p2025)[0].startswith('1 235 €')
    assert 'data-code="solde_divergent"' in p2026 and 'data-code="solde_divergent"' not in p2025

def test_m4_le_refus_d_une_ligne_rouvre_le_detail_de_son_appel_et_son_formulaire_rempli(base):
    client, db, ids = base
    r = client.post('/copro/creer/appel_ligne', data={'id_appel': ids['appel1'], 'nature': 'budget', 'libelle': 'ZZ-sentinelle',
                                                     'montant_centimes': '1,00', 'retour_exercice': ids['exo']})
    page = corps(r)
    assert r.status_code == 422 and 'doit porter sa clé' in page
    assert re.search(r'<details class="sy-detail" id="detail-appel-%d"[^>]*\bopen\b' % ids['appel1'], page)
    assert not re.search(r'<details class="sy-detail" id="detail-appel-%d"[^>]*\bopen\b' % ids['appel2'], page)
    assert re.search(r'<details class="mt-2"\s+open>', page)
    assert 'value="ZZ-sentinelle"' in page and 'value="1,00"' in page

def test_b2_l_ecran_dit_quels_rangs_manquent_et_ne_montre_aucun_ecart(base):
    client, db, ids = base
    c = ouvrir(db)
    c.execute("UPDATE copro_budget_lignes SET charges_reelles_centimes = 1100000 WHERE id_exercice = ?", (ids['exo'],))
    cc.modifier_exercice(c, ids['exo'], comptes_approuves=1)
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    m = re.search(r'data-testid="raison-regul-%d">(.*?)</p>' % ids['exo'], page, re.S)
    assert m and texte_cellule(m.group(1)) == ("Appels manquants : rangs 3, 4 (provisions reçues inconnues) ; si le syndic n'a "
                                               "émis que 2 appel(s), indiquez 2 appel(s) sur l'exercice.")
    assert f'data-testid="ecart-regul-{ids["exo"]}"' not in page

def _visible(page):
    zone = page[page.index('id="contenu-principal"'):]
    zone = re.sub(r'<(script|style)\b.*?</\1>', ' ', zone, flags=re.S)
    return texte_cellule(zone)

def test_ecran_le_fil_d_ariane_est_remplace_par_un_lien_de_retour_vers_la_synthese(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert '<ol class="breadcrumb' not in page and 'Patrimoine' not in page[page.index('id="contenu-principal"'):]
    m = re.search(r'data-testid="retour-synthese"><a href="([^"]*)"[^>]*>.*?Retour à la synthèse</a>', page, re.S)
    assert m and m.group(1) == '/copro/'

def test_ecran_entetes_de_tableau_en_casse_normale_sur_tout_le_module(base):
    client, db, ids = base
    style = (RACINE / 'templates' / 'copro' / '_style.html').read_text(encoding='utf-8')
    assert re.search(r'#contenu-principal table th\s*\{[^}]*text-transform:\s*none', style)
    for url in (f"/copro/lot/{ids['lot']}", f"/copro/{ids['copro']}", '/copro/'):
        assert '.sy-formulaire' in corps(client.get(url))
        assert 'text-transform:none' in corps(client.get(url))

def test_ecran_aucune_date_iso_visible_les_dates_sont_en_jj_mm_aaaa(base):
    client, db, ids = base
    for url in (f"/copro/lot/{ids['lot']}", f"/copro/{ids['copro']}", '/copro/'):
        visible = _visible(corps(client.get(url)))
        assert not re.search(r'\b\d{4}-\d{2}-\d{2}\b', visible), (url, re.findall(r'.{30}\b\d{4}-\d{2}-\d{2}\b', visible)[:3])
    visible = _visible(corps(client.get(f"/copro/lot/{ids['lot']}")))
    assert 'clos le 31/12/2025' in visible and 'appel du 01/04/2025' in visible

def test_ecran_une_erreur_de_saisie_affiche_aussi_ses_dates_en_francais(base):
    client, db, ids = base
    r = client.post('/copro/creer/exercice', data={'id_copro': ids['copro'], 'date_debut': '2025-06-01', 'date_fin': '2026-05-31',
                                                    'statut_budget': 'vote'})
    visible = _visible(corps(r))
    assert r.status_code == 422 and 'du 01/01/2025 au 31/12/2025' in visible

def test_ecran_pieces_manquantes_courtes_le_fondement_est_au_survol(base):
    client, db, ids = base
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    zone = page[page.index('data-testid="bloc-pieces"'):page.index('data-testid="bloc-saisie"')]
    assert 'loi 65-557 art. 10 al. 3' in zone and 'title="loi 65-557 art. 10 al. 3' in zone
    assert 'loi 65-557' not in texte_cellule(zone)

@pytest.mark.parametrize('url', ['lot', 'copro', 'synthese'])
def test_ecran_un_seul_bouton_plein_par_zone(base, url):
    client, db, ids = base
    chemin = {'lot': f"/copro/lot/{ids['lot']}", 'copro': f"/copro/{ids['copro']}", 'synthese': '/copro/'}[url]
    page = corps(client.get(chemin))
    zone = page[page.index('id="contenu-principal"'):]
    zone = zone[:zone.index('data-confirmation-annuler')]
    attendu = {'lot': 1, 'copro': 3, 'synthese': 1}[url]
    assert len(re.findall(r'class="[^"]*\bbtn-primary\b[^"]*"', zone)) == attendu, url

def test_ecran_le_compte_ne_repete_ni_tuiles_ni_montants_et_separe_montants_et_soldes(base):
    client, db, ids = base
    c = ouvrir(db)
    cc.creer_paiement(c, id_lot=ids['lot'], date_paiement='2025-02-03', montant_centimes=50_000, id_releve_bancaire='RB-1')
    cc.creer_releve(c, id_lot=ids['lot'], date_arrete='2025-03-01', solde_annonce_centimes=123_456)
    c.commit()
    c.close()
    page = corps(client.get(f"/copro/lot/{ids['lot']}"))
    assert page.count('solde d’après les appels reçus') == 1 and 'compte-solde-recu' not in page
    entete = re.search(r'data-testid="table-compte"><thead[^>]*><tr>(.*?)</tr>', page, re.S).group(1)
    assert re.findall(r'<th[^>]*>([^<]*)</th>', entete)[:4] == ['Date', 'Mouvement', 'Montant', 'Solde annoncé']
    lignes = re.findall(r'<tr><td>([^<]*)</td>\s*<td>(.*?)</td>\s*<td class="text-end sy-montant">(.*?)</td>\s*'
                        r'<td class="text-end sy-montant">(.*?)</td>', page[page.index('table-compte'):], re.S)
    par_type = {texte_cellule(m): (texte_cellule(montant), texte_cellule(solde)) for _d, m, montant, solde in lignes}
    assert par_type['Relevé du syndic'] == ('—', '1 234,56 €')
    assert par_type['Paiement'] == ('-500,00 €', '—')
