"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date

import pytest

from db.core import get_db_context
from db.fiscal import deficits_is
from db.fiscal.deficits_is import lire_deficits_is_initial
from db.schema import MIGRATIONS_VERSIONNEES, MIGRATION_ID_DEFICITS_IS, _appliquer_migrations_versionnees, \
    _migrer_deficits_is_initial
from tests.test_bic_a_recettes_dues import _societe, _sql

SLX = 'SLX'
URL = '/societes/{}/deficits_is/enregistrer'

def _is(db, id_soc=SLX, cloture='30/06', regime='IS'):
    _societe(db, id_soc, regime)
    _sql(db, "UPDATE societes SET date_cloture_exercice = ?, forme_juridique = 'SCI' WHERE id_societe = ?",
         (cloture, id_soc))

def _horloge(monkeypatch, jour):
    monkeypatch.setattr(deficits_is, 'aujourdhui', lambda: jour)

def _lignes(db):
    return _sql(db, "SELECT id_societe, exercice_reference, montant_centimes, note FROM deficits_is_initial "
                    "ORDER BY id_societe")

def _poster(client, id_soc, montant, exercice, note='', suivre=False):
    return client.post(URL.format(id_soc), data={
        'deficits_is_montant': montant, 'deficits_is_exercice': exercice, 'deficits_is_note': note,
    }, follow_redirects=suivre)

def test_v1_frontiere_le_jour_de_la_cloture_l_exercice_n_est_pas_clos(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _is(db_test)
    _horloge(monkeypatch, date(2026, 6, 30))
    r = _poster(app_test, SLX, '50000,00', '2026', suivre=True)
    assert r.status_code == 200 and 'pas encore clos' in r.get_data(as_text=True)
    assert _lignes(db_test) == []
    _horloge(monkeypatch, date(2026, 7, 1))
    r = _poster(app_test, SLX, '50000,00', '2026')
    assert r.status_code == 302
    assert _lignes(db_test) == [(SLX, 2026, 5000000, '')]
    assert lire_deficits_is_initial(SLX)['date_saisie'] == '2026-07-01'

def test_v1_frontiere_non_regression_cloture_au_31_12(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _is(db_test, 'SOCDEC', cloture='31/12')
    _horloge(monkeypatch, date(2026, 12, 31))
    _poster(app_test, 'SOCDEC', '10,00', '2026')
    assert _lignes(db_test) == []
    _horloge(monkeypatch, date(2027, 1, 1))
    _poster(app_test, 'SOCDEC', '10,00', '2026')
    assert _lignes(db_test) == [('SOCDEC', 2026, 1000, '')]

def test_v1_frontiere_un_exercice_futur_est_refuse_meme_loin(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _is(db_test)
    _horloge(monkeypatch, date(2026, 10, 27))
    _poster(app_test, SLX, '10,00', '2030')
    assert _lignes(db_test) == []
    _poster(app_test, SLX, '10,00', '2026')
    assert _lignes(db_test) == [(SLX, 2026, 1000, '')]

@pytest.mark.parametrize('exercice', ['', 'abc', '1989', '20x6'])
def test_v1_frontiere_exercice_illisible_ou_trop_ancien_est_refuse(app_test, db_test, monkeypatch, exercice):
    """Documentation retirée de la version publique."""
    _is(db_test)
    _horloge(monkeypatch, date(2026, 10, 27))
    _poster(app_test, SLX, '10,00', exercice)
    assert _lignes(db_test) == []

@pytest.mark.parametrize('montant', ['100,00', ''])
def test_v2_garde_de_regime_un_poste_direct_sur_une_societe_lmnp_ne_touche_a_rien(app_test, db_test, monkeypatch, montant):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test, 'SOCLMNP', regime='LMNP')
    _is(db_test)
    _sql(db_test, "INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes, note) "
                  "VALUES ('SOCLMNP', 2024, 777, 'ancien')")
    r = _poster(app_test, 'SOCLMNP', montant, '2025', 'autre')
    assert r.status_code == 302
    assert _lignes(db_test) == [('SOCLMNP', 2024, 777, 'ancien')]

    _sql(db_test, "INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes, note) "
                  "VALUES ('SLX', 2024, 5, 'ancien')")
    _poster(app_test, SLX, montant, '2025', 'autre')
    attendu = [('SLX', 2025, 10000, 'autre')] if montant else []
    assert [l for l in _lignes(db_test) if l[0] == 'SLX'] == attendu

def test_v2_societe_introuvable_est_un_404(app_test, db_test):
    assert _poster(app_test, 'INCONNUE', '1,00', '2025').status_code == 404

@pytest.mark.parametrize('illisible', ['abc', '12abc', 'nan', 'inf', '-5,00', '1 234,5 €'])
def test_v3_montant_illisible_ou_negatif_est_refuse_et_l_ancienne_valeur_reste(app_test, db_test, monkeypatch, illisible):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test)
    _sql(db_test, "INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes, note) "
                  "VALUES ('SLX', 2024, 12345, 'avant')")
    r = _poster(app_test, SLX, illisible, '2025', 'apres')
    assert r.status_code == 302
    assert _lignes(db_test) == [('SLX', 2024, 12345, 'avant')]
    _poster(app_test, SLX, '200,00', '2025', 'apres')
    assert _lignes(db_test) == [('SLX', 2025, 20000, 'apres')]

@pytest.mark.parametrize('zero', ['0', '0,00', '0.00'])
def test_v4_zero_est_une_saisie_reelle_distincte_de_rien(app_test, db_test, monkeypatch, zero):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test)
    assert lire_deficits_is_initial(SLX) is None
    _poster(app_test, SLX, zero, '2025')
    assert _sql(db_test, "SELECT COUNT(*) FROM deficits_is_initial") == [(1,)]
    assert _lignes(db_test) == [(SLX, 2025, 0, '')]
    assert lire_deficits_is_initial(SLX)['montant_centimes'] == 0

def test_v4_montant_vide_supprime_la_saisie(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test)
    _poster(app_test, SLX, '10,00', '2025')
    assert len(_lignes(db_test)) == 1
    _poster(app_test, SLX, '', '2025')
    assert _lignes(db_test) == []

def _formulaires_deficits(html, id_soc):
    """Documentation retirée de la version publique."""
    resultat = []
    for corps in re.findall(r'<form[^>]*action="/societes/%s/deficits_is/enregistrer"[^>]*>(.*?)</form>'
                            % re.escape(id_soc), html, re.S):
        champs = {}
        for balise in re.findall(r'<input[^>]*>', corps):
            nom = re.search(r'name="([^"]+)"', balise)
            valeur = re.search(r'value="([^"]*)"', balise)
            if nom:
                champs[nom.group(1)] = valeur.group(1) if valeur else ''
        for sel in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', corps, re.S):
            options = re.findall(r'<option value="([^"]*)"\s*(selected)?[^>]*>([^<]*)</option>', sel[1])
            champs[sel[0]] = next((o[0] for o in options if o[1]), options[0][0] if options else '')
        resultat.append(champs)
    return resultat

def test_ecran_le_bloc_est_a_l_is_seulement_et_poste_le_formulaire_rendu(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test)
    _is(db_test, 'SOCLMNP', regime='LMNP')
    html = app_test.get('/societes/SOCLMNP/modifier').get_data(as_text=True)
    assert 'data-testid="societe-deficits-is"' not in html
    html = app_test.get(f'/societes/{SLX}/modifier').get_data(as_text=True)
    assert 'data-testid="societe-deficits-is"' in html and "Stock d'ouverture non renseigné" in html
    assert 'Déficits restant à reporter à la clôture' in html and "d'après la 2058-B de cet exercice" in html
    formulaires = _formulaires_deficits(html, SLX)
    assert len(formulaires) == 1
    assert set(formulaires[0]) == {'csrf_token', 'deficits_is_montant', 'deficits_is_exercice', 'deficits_is_note'}
    options = re.findall(r'<option value="(\d+)"[^>]*>(Exercice clos le [^<]+)</option>',
                         re.search(r'<select[^>]*deficits_is_exercice.*?</select>', html, re.S).group(0))
    assert [o[0] for o in options] == [str(a) for a in range(2026, 2016, -1)]
    assert options[0][1] == 'Exercice clos le 30/06/2026'
    donnees = dict(formulaires[0], deficits_is_montant='123456,00', deficits_is_note='liasse 2023 (2058-B ligne YK)',
                   deficits_is_exercice='2025')
    assert app_test.post(URL.format(SLX), data=donnees).status_code == 302
    assert _lignes(db_test) == [(SLX, 2025, 12345600, 'liasse 2023 (2058-B ligne YK)')]
    html = app_test.get(f'/societes/{SLX}/modifier').get_data(as_text=True)
    assert "Stock d'ouverture non renseigné" not in html
    formulaires = _formulaires_deficits(html, SLX)
    assert len(formulaires) == 2
    assert formulaires[0]['deficits_is_montant'] == '123456.00' and formulaires[0]['deficits_is_exercice'] == '2025'
    assert formulaires[0]['deficits_is_note'] == 'liasse 2023 (2058-B ligne YK)'
    assert 'deficits_is_montant' not in formulaires[1]
    assert app_test.post(URL.format(SLX), data=dict(formulaires[1])).status_code == 302
    assert _lignes(db_test) == []

def test_ecran_un_exercice_saisi_plus_ancien_que_la_fenetre_reste_choisissable(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _horloge(monkeypatch, date(2026, 10, 27))
    _is(db_test)
    _sql(db_test, "INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes) VALUES ('SLX', 2012, 9)")
    html = app_test.get(f'/societes/{SLX}/modifier').get_data(as_text=True)
    assert _formulaires_deficits(html, SLX)[0]['deficits_is_exercice'] == '2012'

def _instantane(db, exclure=()):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        objets = sorted(conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master "
                                     "WHERE name NOT LIKE 'sqlite_%'").fetchall(), key=lambda o: (o[0], o[1]))
        objets = [o for o in objets if o[2] not in exclure and o[1] not in exclure]
        contenu = {}
        for n in [o[1] for o in objets if o[0] == 'table']:
            contenu[n] = conn.execute(f'SELECT * FROM "{n}"').fetchall()
        return objets, contenu
    finally:
        conn.close()

def test_v5_migration_registre_derniere_entree_non_tolerante():
    """Documentation retirée de la version publique."""
    assert MIGRATION_ID_DEFICITS_IS == '20261026_deficits_is_initial'
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert ids.count('20261026_deficits_is_initial') == 1
    rang = ids.index('20261026_deficits_is_initial')
    entree = MIGRATIONS_VERSIONNEES[rang]
    assert entree[1] is _migrer_deficits_is_initial and entree[2] is False
    assert ids[rang + 1:rang + 3] == ['20261027_factures_reparties', '20261028_copro_controle_appels']

def test_v5_migration_deux_passages_ne_changent_rien_et_ne_touchent_aucune_autre_table(db_test):
    """Documentation retirée de la version publique."""
    _is(db_test)
    _sql(db_test, "DROP TABLE deficits_is_initial")
    _sql(db_test, "DELETE FROM schema_migrations WHERE id = ?", (MIGRATION_ID_DEFICITS_IS,))
    avant = _instantane(db_test, exclure=('deficits_is_initial', 'schema_migrations'))
    conn = sqlite3.connect(db_test)
    try:
        _appliquer_migrations_versionnees(conn)
        conn.commit()
    finally:
        conn.close()
    assert _instantane(db_test, exclure=('deficits_is_initial', 'schema_migrations')) == avant
    assert _sql(db_test, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (MIGRATION_ID_DEFICITS_IS,)) == [(1,)]
    assert _sql(db_test, "SELECT COUNT(*) FROM deficits_is_initial") == [(0,)]
    colonnes = {r[1]: r for r in _sql(db_test, "PRAGMA table_info(deficits_is_initial)")}
    assert colonnes['id_societe'][5] == 1
    assert set(colonnes) =={'id_societe', 'exercice_reference', 'montant_centimes', 'origine', 'note', 'date_saisie'}
    complet = _instantane(db_test)
    conn = sqlite3.connect(db_test)
    try:
        _appliquer_migrations_versionnees(conn)
        _migrer_deficits_is_initial(conn)
        conn.commit()
    finally:
        conn.close()
    assert _instantane(db_test) == complet
    assert _sql(db_test, "SELECT COUNT(*) FROM schema_migrations WHERE id = ?", (MIGRATION_ID_DEFICITS_IS,)) == [(1,)]

def test_v5_migration_la_contrainte_refuse_un_montant_negatif_et_un_second_enregistrement(db_test):
    """Documentation retirée de la version publique."""
    _is(db_test)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute("INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes) VALUES ('SLX', 2025, 0)")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes) VALUES ('SLX', 2024, 1)")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO deficits_is_initial (id_societe, exercice_reference, montant_centimes) VALUES ('Z', 2024, -1)")
    finally:
        conn.close()
