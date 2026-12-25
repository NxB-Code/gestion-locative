"""Documentation retirée de la version publique."""
from datetime import date

from bs4 import BeautifulSoup
from dateutil.relativedelta import relativedelta

from tests.test_tvaloy_l4b_saisie import _formulaire, _semer, _sql, _triplet

def _mois(decalage):
    return (date.today().replace(day=1) + relativedelta(months=decalage)).strftime('%Y-%m')

def _loyer_enregistre(app, db, loc, decalage):
    """Documentation retirée de la version publique."""
    id_t = f'CH1-{loc}'
    reponse = app.post('/flux/ajouter', data=_formulaire(id_t, loc, '1000.00', '80.00', mois=_mois(0)))
    assert reponse.status_code in (200, 302)
    _sql_ecrire(db, "UPDATE flux_financiers SET mois_facturation = ? WHERE id_transaction = ?", (_mois(decalage), id_t))
    return id_t

def _sql_ecrire(db, requete, params):
    import sqlite3
    c = sqlite3.connect(db)
    c.execute(requete, params)
    c.commit()
    c.close()

def _lu(db, id_t):
    return _sql(db, "SELECT mois_facturation, loyer_hc_appele FROM flux_financiers WHERE id_transaction = ?", (id_t,))[0]

def _modifier(app, id_t, loc, mois, loyer='1200.00'):
    return app.post(f'/flux/{id_t}/modifier', data=_formulaire(id_t, loc, loyer, '80.00', mois=mois))

def test_montant_seul_enregistre_et_tva_comme_un_loyer_du_mois_courant(db_test, app_test):
    futur, courant = _semer(db_test), _semer(db_test, '2')
    id_futur = _loyer_enregistre(app_test, db_test, futur, 2)
    id_courant = _loyer_enregistre(app_test, db_test, courant, 0)
    avant = _triplet(db_test, futur, _mois(2))
    assert _modifier(app_test, id_futur, futur, _mois(2)).status_code in (200, 302)
    assert _modifier(app_test, id_courant, courant, _mois(0)).status_code in (200, 302)
    assert _lu(db_test, id_futur) == (_mois(2), 120000)
    assert _triplet(db_test, futur, _mois(2)) == _triplet(db_test, courant, _mois(0)) != avant

def test_passage_vers_un_autre_mois_futur_meme_plus_proche_refuse(db_test, app_test):
    loc = _semer(db_test)
    id_t = _loyer_enregistre(app_test, db_test, loc, 3)
    _modifier(app_test, id_t, loc, _mois(3), loyer='1100.00')
    assert _lu(db_test, id_t) == (_mois(3), 110000)
    for autre in (_mois(2), _mois(4)):
        reponse = _modifier(app_test, id_t, loc, autre)
        assert autre in BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text()
        assert _lu(db_test, id_t) == (_mois(3), 110000)

def test_creation_d_un_mois_futur_toujours_refusee(db_test, app_test):
    loc = _semer(db_test)
    id_t = _loyer_enregistre(app_test, db_test, loc, 2)
    _modifier(app_test, id_t, loc, _mois(2), loyer='1100.00')
    assert _lu(db_test, id_t) == (_mois(2), 110000)
    app_test.post('/flux/ajouter', data=_formulaire('CH1-NEUF', loc, '1000.00', '80.00', mois=_mois(1)))
    assert _sql(db_test, "SELECT COUNT(*) FROM flux_financiers WHERE id_transaction = 'CH1-NEUF'") == [(0,)]

def test_le_champ_du_mois_laisse_passer_la_valeur_enregistree(db_test, app_test):
    futur, courant = _semer(db_test), _semer(db_test, '2')
    id_futur = _loyer_enregistre(app_test, db_test, futur, 2)
    id_courant = _loyer_enregistre(app_test, db_test, courant, 0)

    def maximum(url):
        page = BeautifulSoup(app_test.get(url).get_data(as_text=True), 'html.parser')
        return page.select_one('#mois_facturation')['max']

    assert maximum(f'/flux/{id_futur}/modifier') == _mois(2)
    assert maximum(f'/flux/{id_courant}/modifier') == _mois(0)
    assert maximum('/flux/ajouter') == _mois(0)
