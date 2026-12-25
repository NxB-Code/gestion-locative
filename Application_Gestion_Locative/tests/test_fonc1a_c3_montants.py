"""Documentation retirée de la version publique."""
import pytest

from tests.test_fonc1a_montant_euros import REG, _alertes, _poster_manuel, _rapprochements, _semis

PHRASE_PROPOSITION = ("Cette proposition n'a pas pu être lue. Rien n'a été enregistré. "
                      "Relancez la recherche de propositions, ou saisissez le montant vous-même en euros.")
PHRASE_MONTANT = "Montant illisible : écrivez-le en euros, par exemple 150 ou 150,25. Rien n'a été enregistré."

VALIDES = [('150', 15000), ('150,25', 15025), ('150.5', 15050), ('0,29', 29), ('0.57', 57), ('4,35', 435), ('1,15', 115),
           ('8,95', 895), ('1 234,57', 123457), ('1 234,57', 123457), ('1 234,57 €', 123457), ('€12', 1200),
           ('0', 0), ('0,01', 1), ('00,10', 10), ('12,3', 1230), (' 7 ', 700), ('1 500', 150000),
           ('99999999,99', 9999999999),
           ('1.234,57', 123457), ('1,234.57', 123457), ('150.', 15000), (',5', 50), ('.5', 50)]
REFUSEES = ['', ' ', '€', '12,345', '-0,01', '-5', '+5', 'abc', '1\t2', '1e3',
            '12,34,5', '0x10', 'NaN', 'Infinity', '1_000', '١٥٠', '１５０']

def _proposer(app, montant_centimes, score='85'):
    return app.post(f'/regularisation/{REG}/rapprochement/creer', data={
        'type_flux': 'depense', 'id_flux': 'DEP-G1', 'montant_centimes': montant_centimes, 'methode': 'automatique',
        'score_confiance': score})

def _alertes_de(app, reponse):
    return _alertes(app.get(reponse.headers['Location'])) if reponse.status_code == 302 else _alertes(reponse)

def test_c3_lecture_borne_de_12_chiffres_pour_une_proposition():
    from db.rapprochement_regularisation import lire_montant_et_score
    assert lire_montant_et_score({'montant_centimes': '9' * 12}) == (10 ** 12 - 1, 0, '')
    centimes, _, refus = lire_montant_et_score({'montant_centimes': '9' * 13})
    assert refus == PHRASE_PROPOSITION and centimes == 0

@pytest.mark.parametrize('score, attendu', [('85', 85), ('85.5', 85), (' 100 ', 100), ('250', 100), ('-5', 0), ('0', 0), ('', 0)])
def test_c3_lecture_du_score_borne_a_0_100(score, attendu):
    from db.rapprochement_regularisation import lire_montant_et_score
    assert lire_montant_et_score({'montant_centimes': '15000', 'score_confiance': score}) == (15000, attendu, '')

@pytest.mark.parametrize('score', ['1e999', 'inf', 'nan', 'abc', '9' * 5000, '8.5.5', '--5', '1_0'])
def test_c3_lecture_d_un_score_illisible_refuse_sans_lever(score):
    from db.rapprochement_regularisation import lire_montant_et_score
    assert lire_montant_et_score({'montant_centimes': '15000', 'score_confiance': score})[2] == PHRASE_PROPOSITION

def test_c3_lecture_d_un_montant_manuel_trop_grand_refuse():
    from db.rapprochement_regularisation import lire_montant_et_score
    assert lire_montant_et_score({'montant': '9' * 5000})[2] == PHRASE_MONTANT
    assert lire_montant_et_score({'montant': '9' * 11})[2] == PHRASE_MONTANT

@pytest.mark.parametrize('brut', ['9' * 5000, '9' * 13])
def test_c3_proposition_enorme_refusee_sans_erreur_500(app_test, db_test, brut):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = _proposer(app_test, brut)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_PROPOSITION]

@pytest.mark.parametrize('score', ['1e999', '9' * 5000, 'abc'])
def test_c3_score_illisible_refuse_sans_erreur_500(app_test, db_test, score):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = _proposer(app_test, '15000', score=score)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_PROPOSITION]

def test_c3_proposition_valide_toujours_ecrite_a_l_identique(app_test, db_test):
    _semis(db_test)
    r = _proposer(app_test, '15000', score='85.5')
    assert r.status_code == 302
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', 15000, 'automatique', 85, '')]

def test_c3_montant_manuel_enorme_refuse_sans_erreur_500(app_test, db_test):
    _semis(db_test)
    r = _poster_manuel(app_test, '9' * 5000)
    assert r.status_code == 200
    assert _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_MONTANT]

def test_c3_plus_aucune_phrase_montant_ou_score_invalide(app_test, db_test):
    _semis(db_test)
    textes = []
    for brut in ('abc', '-5', ''):
        textes += _alertes_de(app_test, _proposer(app_test, brut))
    assert textes and all('Montant ou score invalide' not in t and 'invalide' not in t for t in textes)

def test_c3_proposition_negative_refusee_dans_la_route_avec_la_phrase_de_la_route(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semis(db_test)
    r = _proposer(app_test, '-5')
    assert r.status_code == 200 and _rapprochements(db_test) == []
    assert _alertes(r) == [PHRASE_PROPOSITION]

@pytest.mark.parametrize('saisie, centimes', [v for v in VALIDES if v[1] != 0])
def test_c3_table_valides_par_la_route(app_test, db_test, saisie, centimes):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 302, _alertes(r)
    assert _rapprochements(db_test) == [(REG, 'depense', 'DEP-G1', centimes, 'manuel', 0, "décompte D'A.")]

@pytest.mark.parametrize('saisie', REFUSEES)
def test_c3_table_refusees_par_la_route(app_test, db_test, saisie):
    _semis(db_test)
    r = _poster_manuel(app_test, saisie)
    assert r.status_code == 200 and _rapprochements(db_test) == []
    suite = ' Deux chiffres au plus après la virgule.' if saisie == '12,345' else ''
    assert _alertes(r) == [PHRASE_MONTANT + suite]

