"""Documentation retirée de la version publique."""
import io
import re

import pytest
from openpyxl import load_workbook

from db import copro_controle as cc
from tests.test_syc1_suivi_compte import (amorce, bloc, corps, euros, lire_lignes, ouvrir, poster_paiement, poster_releve,
                                          sans_script, texte, tuples, SOC)
from tests.test_syc2_ecritures_releve import poster_ecritures

ATTENDU = 37_525
CONFORME = 'Le relevé du syndic du 31/03/2025 est conforme (solde seul : aucune écriture saisie).'

@pytest.fixture
def lot(app_test, db_test):
    amorce(db_test)
    c = ouvrir(db_test)
    ids = {}
    ids['copro'] = cc.creer_copropriete(c, nom='Résidence fictive', adresse='Adresse fictive', id_syndic='SYN-C1',
                                        id_societe=SOC)
    ids['cG'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Générale', type='generale', total_tantiemes=1000)
    ids['sans_budget'] = cc.creer_cle(c, id_copro=ids['copro'], libelle='Ascenseur', type='speciale', total_tantiemes=1000)
    ids['lot'] = cc.creer_lot(c, id_copro=ids['copro'], numero_lot='7', designation='Appartement', id_bien='BIEN-C1')
    cc.definir_tantiemes(c, ids['lot'], ids['cG'], 1000)
    cc.definir_tantiemes(c, ids['lot'], ids['sans_budget'], 1000)
    ids['exo'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2025-01-01', date_fin='2025-12-31', nb_appels=4)
    cc.definir_budget_ligne(c, ids['exo'], ids['cG'], 4 * ATTENDU)
    c.commit()
    c.close()
    return app_test, db_test, ids

def _poster_appel(client, ids, rang, exigibilite, total, emission='', cle='cG', exo='exo'):
    d = {'id_exercice': str(ids[exo]), 'rang': str(rang), 'date_emission': emission, 'date_exigibilite': exigibilite,
         'total_annonce_centimes': euros(total), f"cle_{ids[cle]}": euros(total)}
    r = client.post(f"/copro/lot/{ids['lot']}/appel/nouveau?exercice={ids[exo]}", data=d)
    assert r.status_code == 302, corps(r)[:400]

def _saisir(client, ids, releve, total_2=ATTENDU, emission='2025-03-10', cle_2='cG'):
    _poster_appel(client, ids, 1, '2025-01-01', ATTENDU)
    poster_paiement(client, ids, '2025-01-15', ATTENDU)
    _poster_appel(client, ids, 2, '2025-04-01', total_2, emission=emission, cle=cle_2)
    poster_releve(client, ids, '2025-03-31', releve)

def _pages(client, ids):
    """Documentation retirée de la version publique."""
    compte = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    conclusion = texte(bloc(compte, 'conclusion-compte', 'bloc-debits-non-saisis'))
    controle = corps(client.get(f"/copro/lot/{ids['lot']}?exercice={ids['exo']}"))
    return compte, conclusion, controle

def _parts(page):
    return {code: texte(contenu) for code, contenu in
            re.findall(r'(?s)<li data-testid="part-([a-z_]+)">(.*?)</li>', sans_script(page))}

def _ecarts_de_releve(controle):
    return [texte(p) for p in re.findall(r'(?s)<p [^>]*data-testid="ecart-releve-\d+">(.*?)</p>', sans_script(controle))]

def _solde_au_jour(db, ids, jour='2025-04-01'):
    """Documentation retirée de la version publique."""
    c = ouvrir(db)
    try:
        compte = cc.controler_lot_sql(c, ids['lot'], jour)['compte']
    finally:
        c.close()
    return compte['date_solde'], compte['solde_recu_centimes'], compte['solde_recalcule_centimes']

def test_la_date_d_emission_est_enregistree_par_la_route(lot):
    client, db, ids = lot
    _saisir(client, ids, ATTENDU)
    c = ouvrir(db)
    try:
        appels = cc.controler_lot_sql(c, ids['lot'])['appels']
    finally:
        c.close()
    assert sorted(a.get('date_emission') or '' for a in appels) == ['', '2025-03-10']
    assert [a['attendu_total_centimes'] for a in appels] == [ATTENDU, ATTENDU]

def test_releve_qui_compte_l_appel_emis_est_conforme(lot):
    client, db, ids = lot
    _saisir(client, ids, ATTENDU)
    compte, conclusion, controle = _pages(client, ids)

    assert CONFORME in conclusion
    assert 'postérieurs' not in conclusion and 'Écart de' not in conclusion and _parts(compte) == {}
    assert tuples(lire_lignes(compte)) == [
        ('appel', ATTENDU, ATTENDU, 0, None, None, ATTENDU, ATTENDU),
        ('paiement', None, None, None, ATTENDU, None, 0, 0),
        ('releve', None, None, None, None, ATTENDU, ATTENDU, ATTENDU),
        ('appel', ATTENDU, ATTENDU, 0, None, None, ATTENDU, ATTENDU)]
    assert _ecarts_de_releve(controle) == []
    assert 'concorde avec les appels comptés à leur date d’émission' in texte(controle)
    assert _solde_au_jour(db, ids) == ('2025-04-01', ATTENDU, ATTENDU)

def test_un_paiement_posterieur_reste_annonce(lot):
    """Documentation retirée de la version publique."""
    client, _db, ids = lot
    _saisir(client, ids, ATTENDU)
    poster_paiement(client, ids, '2025-05-15', ATTENDU)
    _compte, conclusion, _controle = _pages(client, ids)

    assert ('Relevé du 31/03 conforme à sa date (solde seul : aucune écriture saisie) ; mouvements postérieurs non encore '
            'relevés.') in conclusion

def test_appel_different_du_calcul_ecart_de_cinq_euros(lot):
    client, db, ids = lot
    _saisir(client, ids, 38_025, total_2=38_025)
    compte, conclusion, controle = _pages(client, ids)

    assert 'Écart de 5,00 € au relevé du 31/03/2025, dont :' in conclusion
    parts = _parts(compte)
    assert list(parts) == ['appels'] and '+5,00 €' in parts['appels']
    releve = lire_lignes(compte)[2]
    assert (releve['recu'], releve['recalcule-cumule']) == (38_025, ATTENDU)
    assert _ecarts_de_releve(controle) == []
    assert _solde_au_jour(db, ids) == ('2025-04-01', 38_025, ATTENDU)

def test_appel_emis_sans_base_rend_le_releve_incomplet_et_il_est_nomme(lot):
    client, db, ids = lot
    _saisir(client, ids, ATTENDU, cle_2='sans_budget')
    compte, conclusion, _controle = _pages(client, ids)

    assert ('Contrôle incomplet : 1 appel(s) sans base de calcul (appel n° 2 du 01/04/2025). Le relevé du syndic du '
            '31/03/2025 ne peut pas être comparé au calcul.') in conclusion
    assert 'est conforme' not in conclusion and 'Écart de' not in conclusion
    releve = lire_lignes(compte)[2]
    assert (releve['recu'], releve['recalcule-cumule']) == (ATTENDU, None)
    assert _solde_au_jour(db, ids) == ('2025-04-01', ATTENDU, None)

def test_syndic_qui_compte_a_l_exigibilite(lot):
    client, db, ids = lot
    _saisir(client, ids, 0)
    compte, conclusion, controle = _pages(client, ids)

    assert ('Relevé du 31/03 conforme à sa date (solde seul : aucune écriture saisie) ; mouvements postérieurs non encore '
            'relevés.') in conclusion
    releve = lire_lignes(compte)[2]
    assert (releve['recu'], releve['recalcule-cumule']) == (0, 0)
    assert _ecarts_de_releve(controle) == []
    assert _solde_au_jour(db, ids) == ('2025-04-01', ATTENDU, ATTENDU)

def test_sans_date_d_emission_l_ecart_reste(lot):
    client, db, ids = lot
    _saisir(client, ids, ATTENDU, emission='')
    compte, conclusion, controle = _pages(client, ids)

    assert 'Écart de 375,25 € au relevé du 31/03/2025, dont :' in conclusion
    assert list(_parts(compte)) == ['inexplique']
    assert len(_ecarts_de_releve(controle)) == 1
    assert _solde_au_jour(db, ids) == ('2025-04-01', ATTENDU, ATTENDU)

def test_un_centime_de_trop_n_est_jamais_arrondi(lot):
    client, db, ids = lot
    _saisir(client, ids, ATTENDU + 1)
    compte, conclusion, controle = _pages(client, ids)

    ecarts = _ecarts_de_releve(controle)
    assert len(ecarts) == 1 and '0,01' in ecarts[0]
    assert 'Écart de 0,01 € au relevé du 31/03/2025, dont :' in conclusion
    parts = _parts(compte)
    assert list(parts) == ['inexplique'] and '+0,01 €' in parts['inexplique']
    assert _solde_au_jour(db, ids) == ('2025-04-01', ATTENDU, ATTENDU)

QUESTION = ("Le relevé du 20/12/2025 comprend-il déjà l'appel de 375,25 € exigible le 01/01/2026 ? S'il le comprend : "
            "0,00 € dû. Sinon : 375,25 € dus. Saisissez les écritures de ce relevé pour trancher.")

def _premier_releve(lot, emission='2025-12-15'):
    client, db, ids = lot
    c = ouvrir(db)
    ids['exo26'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31', nb_appels=4)
    cc.definir_budget_ligne(c, ids['exo26'], ids['cG'], 4 * ATTENDU)
    c.commit()
    c.close()
    _poster_appel(client, ids, 1, '2026-01-01', ATTENDU, emission=emission, exo='exo26')
    poster_releve(client, ids, '2025-12-20', ATTENDU)
    poster_paiement(client, ids, '2026-01-05', ATTENDU)

def _id_releve(db, date):
    c = ouvrir(db)
    try:
        return c.execute("SELECT id_releve FROM copro_releves WHERE date_arrete = ?", (date,)).fetchone()[0]
    finally:
        c.close()

def _ecritures(client, db, lignes, precedent):
    """Documentation retirée de la version publique."""
    r = poster_ecritures(client, _id_releve(db, '2025-12-20'), '2025-12-20', ATTENDU, lignes,
                         precedent='' if precedent is None else euros(precedent))
    assert r.status_code == 302, corps(r)[:600]

def _conclusion(client, ids):
    page = corps(client.get(f"/copro/lot/{ids['lot']}/compte"))
    return texte(bloc(page, 'conclusion-compte', 'bloc-debits-non-saisis')), page

def _assert_question(conclusion, question=QUESTION):
    assert question in conclusion
    assert 'Reste dû' not in conclusion and 'à jour' not in conclusion and 'conforme' not in conclusion

DEBIT_APPEL = ('2025-12-15', 'Appel 1er trimestre', ATTENDU, None)
FRAIS = [('2025-12-01', 'Frais divers', 10_000, None), ('2025-12-02', 'Règlement', None, 10_000)]

def test_p2_sans_preuve_la_question_sur_chaque_page(lot):
    client, db, ids = lot
    _premier_releve(lot)

    conclusion, compte = _conclusion(client, ids)
    _assert_question(conclusion)
    assert 'href="/copro/releve/%d/ecritures"' % _id_releve(db, '2025-12-20') in compte
    assert tuples(lire_lignes(compte)) == [
        ('releve', None, None, None, None, ATTENDU, ATTENDU, ATTENDU),
        ('appel', ATTENDU, ATTENDU, 0, None, None, None, None),
        ('paiement', None, None, None, ATTENDU, None, None, None)]

    controle = corps(client.get(f"/copro/lot/{ids['lot']}?exercice=tous"))
    assert QUESTION in texte(controle)
    for tuile in ('tuile-solde-recu', 'tuile-solde-recalcule'):
        valeur = re.search(r'(?s)data-testid="%s"><div class="sy-valeur">(.*?)</div>' % tuile, controle).group(1)
        assert texte(valeur) == 'à vérifier', tuile
    assert 'data-testid="ecart-releve-' not in controle

    synthese = corps(client.get('/copro/'))
    assert 'data-val="%s" data-testid="statut-lot-%d"' % (cc.A_VERIFIER, ids['lot']) in synthese
    cellule = re.search(r'(?s)data-testid="solde-recalcule-%d">(.*?)</td>' % ids['lot'], synthese).group(1)
    assert texte(cellule) == 'à vérifier'

    classeur = load_workbook(io.BytesIO(client.get(f"/copro/lot/{ids['lot']}/compte.xlsx").data))
    cellules = [str(v).replace('\u202f', ' ').replace('\xa0', ' ') for ligne in classeur.active.iter_rows(values_only=True)
                for v in ligne if v is not None]
    assert QUESTION in cellules and 'à vérifier' in cellules
    assert not any('Reste dû' in v or 'à jour' in v for v in cellules)

def test_p2_les_ecritures_portent_l_appel_il_est_compris(lot):
    client, db, ids = lot
    _premier_releve(lot)
    _ecritures(client, db, [DEBIT_APPEL], precedent=0)

    conclusion, compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'Vous êtes à jour de vos paiements' in conclusion
    lignes = lire_lignes(compte)
    assert (lignes[-1]['recu'], lignes[-1]['recalcule-cumule']) == (0, 0)
    assert 'déjà compris dans le premier relevé' in texte(compte)

def test_p2_ecritures_completes_sans_l_appel_il_n_est_pas_compris(lot):
    client, db, ids = lot
    _premier_releve(lot)
    _ecritures(client, db, FRAIS, precedent=ATTENDU)

    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'Reste dû : 375,25 €' in conclusion

def test_p2_ecritures_incompletes_sans_l_appel_la_question_reste(lot):
    client, db, ids = lot
    _premier_releve(lot)
    _ecritures(client, db, FRAIS, precedent=None)

    _assert_question(_conclusion(client, ids)[0])

@pytest.mark.parametrize('avant', [[], [('2025-12-01', 'Frais divers', 500, None)]])
def test_p2_l_appel_debite_pour_un_autre_montant_ne_prouve_rien(lot, avant):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    _premier_releve(lot)
    lignes = avant + [('2025-12-15', 'Appel 1er trimestre', 37_000, None)]
    _ecritures(client, db, lignes, precedent=ATTENDU - sum(ligne[2] for ligne in lignes))

    _assert_question(_conclusion(client, ids)[0])

@pytest.mark.parametrize('precedent, attendu', [(None, None), (0, 'Reste dû : 375,25 €')])
def test_p2_un_debit_d_un_trimestre_plus_ancien_ne_prouve_rien(lot, precedent, attendu):
    client, db, ids = lot
    _premier_releve(lot)
    _ecritures(client, db, [('2025-10-01', 'Appel 4e trimestre', ATTENDU, None)], precedent=precedent)

    conclusion, _compte = _conclusion(client, ids)
    if attendu is None:
        _assert_question(conclusion)
    else:
        assert attendu in conclusion and 'à jour' not in conclusion

@pytest.mark.parametrize('annonce, attendu', [(0, 'Vous êtes à jour de vos paiements'),
                                              (ATTENDU, 'Reste dû : 375,25 €')])
def test_p2_un_releve_posterieur_qui_concorde_tranche(lot, annonce, attendu):
    client, _db, ids = lot
    _premier_releve(lot)
    poster_releve(client, ids, '2026-03-31', annonce)

    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and attendu in conclusion
    assert 'Le relevé du syndic du 31/03/2026 est conforme (solde seul : aucune écriture saisie).' in conclusion

def test_p2_un_releve_posterieur_qui_ne_concorde_pas_laisse_la_question(lot):
    client, _db, ids = lot
    _premier_releve(lot)
    poster_releve(client, ids, '2026-03-31', 10_000)

    conclusion, _compte = _conclusion(client, ids)
    _assert_question(conclusion)
    assert 'Dans les deux cas, le relevé du 31/03/2026 diffère du calcul.' in conclusion
    controle = corps(client.get(f"/copro/lot/{ids['lot']}?exercice=tous"))
    assert 'data-testid="ecart-releve-' not in controle

def test_p2_preuves_contraires_la_question_reste(lot):
    client, db, ids = lot
    _premier_releve(lot)
    _ecritures(client, db, [DEBIT_APPEL], precedent=0)
    poster_releve(client, ids, '2026-03-31', ATTENDU)

    _assert_question(_conclusion(client, ids)[0])

def test_p2_deux_appels_sans_preuve_tous_ou_aucun(lot):
    client, _db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', ATTENDU, emission='2025-12-10', exo='exo26')

    _assert_question(_conclusion(client, ids)[0], (
        "Le relevé du 20/12/2025 comprend-il déjà les appels de 375,25 € exigible le 01/01/2026 et de 375,25 € exigible le "
        "01/04/2026 ? S'il les comprend tous : 0,00 € dû. S'il n'en comprend aucun : 750,50 € dus."))

def test_p2_deux_appels_un_seul_prouve_par_les_ecritures(lot):
    client, db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', ATTENDU, emission='2025-12-10', exo='exo26')
    _ecritures(client, db, [DEBIT_APPEL], precedent=None)

    _assert_question(_conclusion(client, ids)[0], (
        "Le relevé du 20/12/2025 comprend-il déjà l'appel de 375,25 € exigible le 01/04/2026 ? S'il le comprend : 0,00 € dû. "
        "Sinon : 375,25 € dus."))

@pytest.mark.parametrize('jour', ['2025-12-15', '2025-12-14'])
def test_p2_un_debit_qui_peut_etre_l_un_ou_l_autre_ne_prouve_rien(lot, jour):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', ATTENDU, emission='2025-12-15', exo='exo26')
    _ecritures(client, db, [(jour,) + DEBIT_APPEL[1:]], precedent=0)

    _assert_question(_conclusion(client, ids)[0], (
        "Le relevé du 20/12/2025 comprend-il déjà les appels de 375,25 € exigible le 01/01/2026 et de 375,25 € exigible le "
        "01/04/2026 ? S'il les comprend tous : 0,00 € dû. S'il n'en comprend aucun : 750,50 € dus."))

def _etats(db, ids):
    c = ouvrir(db)
    try:
        return cc.controler_lot_sql(c, ids['lot'])['compte'].get('premier_releve')
    finally:
        c.close()

@pytest.mark.parametrize('ecritures', [False, True])
def test_p2_un_releve_ne_dit_rien_d_un_appel_exigible_plus_tard(lot, ecritures):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', ATTENDU, emission='2025-12-15', exo='exo26')
    if ecritures:
        _ecritures(client, db, [DEBIT_APPEL], precedent=0)
    poster_releve(client, ids, '2026-03-31', 0)

    conclusion, _compte = _conclusion(client, ids)
    _assert_question(conclusion, (
        "Le relevé du 20/12/2025 comprend-il déjà l'appel de 375,25 € exigible le 01/04/2026 ? S'il le comprend : 0,00 € dû. "
        "Sinon : 375,25 € dus."))
    assert sorted(_etats(db, ids).values()) == ['compris', 'doute']

    poster_releve(client, ids, '2026-06-30', ATTENDU)
    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'Reste dû : 375,25 €' in conclusion
    assert sorted(_etats(db, ids).values()) == ['compris', 'non_compris']

def test_p2_les_ecritures_de_deux_appels_ne_sont_pas_contredites_par_un_releve_juste(lot):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', 30_000, emission='2025-12-16', exo='exo26')
    _ecritures(client, db, [DEBIT_APPEL], precedent=0)
    poster_releve(client, ids, '2026-03-31', 0)

    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'à jour' not in conclusion
    assert sorted(_etats(db, ids).values()) == ['compris', 'non_compris']

def test_p2_deux_releves_posterieurs_contraires_laissent_la_question(lot):
    client, _db, ids = lot
    _premier_releve(lot)
    poster_releve(client, ids, '2026-02-28', 0)
    poster_releve(client, ids, '2026-03-31', ATTENDU)

    assert 'comprend-il déjà' in _conclusion(client, ids)[0]

def test_p2_deux_releves_contraires_gardent_l_appel_prouve(lot):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    _premier_releve(lot)
    _poster_appel(client, ids, 2, '2026-04-01', 30_000, emission='2025-12-16', exo='exo26')
    _ecritures(client, db, [DEBIT_APPEL], precedent=None)
    poster_releve(client, ids, '2026-06-30', 0)
    poster_releve(client, ids, '2026-09-30', 30_000)

    assert "comprend-il déjà l'appel de 300,00 € exigible le 01/04/2026" in _conclusion(client, ids)[0]
    assert sorted(_etats(db, ids).values()) == ['compris', 'doute']

@pytest.mark.parametrize('precedent, tranche', [(0, True), (None, False)])
def test_p2_premier_releve_sans_mouvement(lot, precedent, tranche):
    """Documentation retirée de la version publique."""
    client, db, ids = lot
    c = ouvrir(db)
    ids['exo26'] = cc.creer_exercice(c, id_copro=ids['copro'], date_debut='2026-01-01', date_fin='2026-12-31', nb_appels=4)
    cc.definir_budget_ligne(c, ids['exo26'], ids['cG'], 4 * ATTENDU)
    c.commit()
    c.close()
    _poster_appel(client, ids, 1, '2026-01-01', ATTENDU, emission='2025-12-15', exo='exo26')
    poster_releve(client, ids, '2025-12-20', 0)
    poster_paiement(client, ids, '2026-01-05', ATTENDU)
    r = poster_ecritures(client, _id_releve(db, '2025-12-20'), '2025-12-20', 0, [],
                         precedent='' if precedent is None else euros(precedent))
    assert r.status_code == 302, corps(r)[:600]

    conclusion, _compte = _conclusion(client, ids)
    assert ('comprend-il' not in conclusion and 'Vous êtes à jour de vos paiements' in conclusion) is tranche
    if tranche:
        poster_releve(client, ids, '2026-03-31', -ATTENDU)
        assert 'comprend-il déjà' in _conclusion(client, ids)[0]

@pytest.mark.parametrize('emission', ['', '2025-12-22'])
def test_p2_temoin_sans_appel_en_doute(lot, emission):
    """Documentation retirée de la version publique."""
    client, _db, ids = lot
    _premier_releve(lot, emission=emission)

    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'Reste dû : 375,25 €' in conclusion

def test_p2_temoin_appel_exigible_avant_l_arrete_aucun_report(lot):
    client, _db, ids = lot
    _poster_appel(client, ids, 1, '2025-12-15', ATTENDU, emission='2025-12-10')
    poster_releve(client, ids, '2025-12-20', ATTENDU)
    poster_paiement(client, ids, '2026-01-05', ATTENDU)

    conclusion, _compte = _conclusion(client, ids)
    assert 'comprend-il' not in conclusion and 'conforme à sa date' in conclusion
    assert 'Vous êtes à jour de vos paiements' in conclusion
