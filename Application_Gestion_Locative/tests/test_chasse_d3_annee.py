"""Documentation retirée de la version publique."""
from tests.test_chasse_d1_ajout_rattachements import _champs, _ouvrir, _saisir, _sql, parc  # noqa: F401

def _ajouter(client, **champs):
    donnees, action, _page = _ouvrir(client, '/documents/ajouter')
    _saisir(donnees, type_document='Autre', **champs)
    assert client.post(action, data=donnees).status_code == 302

def _annee(db, nom):
    return _sql(db, "SELECT annee_document FROM documents WHERE nom_fichier = ?", (nom,))[0][0]

def _renvoyer(client, db, nom, **champs):
    ident = _sql(db, "SELECT id_document FROM documents WHERE nom_fichier = ?", (nom,))[0][0]
    donnees, action, _page = _ouvrir(client, f'/documents/{ident}/modifier')
    _saisir(donnees, **champs)
    assert client.post(action, data=donnees).status_code == 302

def test_ajout_date_l_annee_badge_et_filtre(parc, db_test):
    _ajouter(parc, nom_fichier='Releve fictif', date_emission='2027-01-15')
    assert str(_annee(db_test, 'Releve fictif')) == '2027'
    assert 'Sans date' not in _ligne_de_la_liste(parc, 'Releve fictif')
    trouve = parc.get('/recherche/documents?q=Releve&annee=2027').get_data(as_text=True)
    assert 'Releve fictif' in trouve

def _ligne_de_la_liste(client, nom):
    from bs4 import BeautifulSoup
    page = BeautifulSoup(client.get('/documents').get_data(as_text=True), 'html.parser')
    lignes = [tr.get_text(' ') for tr in page.select('tr') if nom in str(tr)]
    assert lignes, nom
    return lignes[0]

def test_ajout_sans_date_reste_sans_annee(parc, db_test):
    _ajouter(parc, nom_fichier='Sans jour')
    assert _annee(db_test, 'Sans jour') in (None, '')
    assert 'Sans date' in _ligne_de_la_liste(parc, 'Sans jour')

def test_un_renvoi_tel_quel_garde_l_annee_posee_a_la_main(parc, db_test):
    _ajouter(parc, nom_fichier='Ancien', date_emission='2026-05-02')
    _sql(db_test, "UPDATE documents SET annee_document = 2019 WHERE nom_fichier = 'Ancien'")
    _renvoyer(parc, db_test, 'Ancien', notes='Relu')
    assert str(_annee(db_test, 'Ancien')) == '2019'

def test_annee_illisible_ne_leve_jamais():
    from routes.documents import _annee_de_la_date
    assert [_annee_de_la_date(d) for d in ('2026-05-02', '²²²²-01-01', 'abcd', '', None)] == [2026, None, None, None, None]

def test_date_changee_puis_videe(parc, db_test):
    _ajouter(parc, nom_fichier='Piece', date_emission='2026-05-02')
    _renvoyer(parc, db_test, 'Piece', date_emission='2027-03-01')
    assert str(_annee(db_test, 'Piece')) == '2027'
    _renvoyer(parc, db_test, 'Piece', date_emission='')
    assert _annee(db_test, 'Piece') in (None, '')
