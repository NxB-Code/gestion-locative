"""Documentation retirée de la version publique."""
import html as html_lib
import re
import sqlite3

import pytest

from db.biens_immeubles import enregistrer_rattachement
from tests.ir4_outils import (
    N, SOC, bien, fiche_get, fiche_poster, journal_rattachement, rattacher, semer_x, sql,
)

MSG_G1 = "Un bien ne peut pas être rattaché à lui-même : choisissez son logement principal, ou laissez le champ vide."
MSG_G2 = "Le logement principal indiqué n'existe pas : choisissez un bien de la liste, ou laissez le champ vide."
MSG_G3 = "Le logement principal indiqué est archivé : choisissez-en un autre, ou laissez le champ vide."
MSG_G4 = ("Le logement principal indiqué n'appartient pas à la même entité que ce bien : choisissez un bien de la même entité, "
          "ou laissez le champ vide.")
MSG_SANS_EFFET = ("Ce rattachement est sans effet : le logement principal n'existe plus, n'est plus de la même entité, ou est "
                  "lui-même rattaché. Choisissez-en un autre ou videz le champ.")
CHAMP = 'id_bien_principal'

@pytest.fixture
def fiche(app_test, db_test):
    """Documentation retirée de la version publique."""
    semer_x(db_test)
    for id_bien in ('GAR', 'LOG', 'B2'):
        assert fiche_poster(app_test, id_bien).status_code == 302
    return app_test

def _stocke(db, id_bien='GAR'):
    return sql(db, "SELECT id_bien_principal FROM biens WHERE id_bien = ?", (id_bien,))[0][0]

def _texte(reponse):
    return html_lib.unescape(reponse.get_data(as_text=True))

def _select(page):
    """Documentation retirée de la version publique."""
    m = re.search(r'<select name="id_bien_principal"[^>]*>(.*?)</select>', page, re.S)
    assert m, "le champ « Rattaché à » n'est pas dans la page"
    options = re.findall(r'<option value="([^"]*)"( selected)?>(.*?)</option>', m.group(1), re.S)
    return [(v, bool(s), html_lib.unescape(t).strip()) for v, s, t in options]

def _empreinte_biens(db):
    return sql(db, "SELECT * FROM biens ORDER BY id_bien")

def test_c9_le_champ_est_sur_la_fiche_en_modification_avec_sa_liste_et_son_aide(fiche, db_test):
    rattacher(db_test, 'GAR', 'LOG')
    page = fiche_get(fiche, 'GAR')
    assert 'data-testid="bien-rattache-a"' in page and 'Rattaché à (logement principal)' in page
    assert '(optionnel)' not in page.split('Rattaché à (logement principal)')[1][:60]
    assert 'Pour la déclaration 2072 : un garage ou une cave se rattache à son logement et figure sur la même annexe.' in page
    options = _select(page)
    assert options[0] == ('', False, 'Aucun : ce bien est son propre immeuble')
    assert [(v, s) for v, s, _ in options[1:]] == [('B2', False), ('B3', False), ('LOG', True)]
    assert MSG_SANS_EFFET not in page

def test_c9_la_creation_n_offre_pas_le_champ_et_ne_le_lit_pas(fiche, db_test):
    assert CHAMP not in fiche.get('/biens/ajouter').get_data(as_text=True)
    donnees = {'id_societe': SOC, 'id_bien': 'NEUF', 'adresse_numero_rue': '1 rue du Test', 'adresse_code_postal': '99200',
               'adresse_ville': 'Bourg-Exemple', 'type_lot': 'Appartement', 'regime_location': 'Vide', 'statut_bien': 'Loué', CHAMP: 'LOG'}
    reponse = fiche.post('/biens/ajouter', data=donnees)
    assert reponse.status_code == 302, re.findall(r'<div[^>]*class="alert[^>]*>(.*?)</div>', _texte(reponse), re.S)
    assert sql(db_test, "SELECT COUNT(*) FROM biens WHERE id_bien = 'NEUF'") == [(1,)]
    assert _stocke(db_test, 'NEUF') is None

def test_c9_le_post_ecrit_le_rattachement_une_ligne_de_journal_et_le_cadre_iv_regroupe(fiche, db_test):
    assert _stocke(db_test) is None and journal_rattachement(db_test) == []
    assert fiche_poster(fiche, 'GAR', **{CHAMP: 'LOG'}).status_code == 302
    assert _stocke(db_test) == 'LOG'
    assert journal_rattachement(db_test) == [('GAR', "Rattachement à l'immeuble modifié : aucun → LOG",
                                              'entite_id=GAR; rattache_a=aucun', 'entite_id=GAR; rattache_a=LOG')]
    from db.fiscal import get_synthese_2072
    assert [i['id_bien'] for i in get_synthese_2072(SOC, N)['immeubles']] == ['B2', 'B3', 'LOG']
    assert fiche_poster(fiche, 'GAR', **{CHAMP: 'LOG'}).status_code == 302
    assert len(journal_rattachement(db_test)) == 1

def test_c9_champ_absent_du_post_la_valeur_est_conservee_champ_vide_met_null(fiche, db_test):
    rattacher(db_test, 'GAR', 'LOG')
    assert fiche_poster(fiche, 'GAR', retirer=(CHAMP,)).status_code == 302
    assert _stocke(db_test) == 'LOG' and journal_rattachement(db_test) == []
    assert fiche_poster(fiche, 'GAR', **{CHAMP: ''}).status_code == 302
    assert _stocke(db_test) is None
    assert [l[1] for l in journal_rattachement(db_test)] == ["Rattachement à l'immeuble modifié : LOG → aucun"]

@pytest.mark.parametrize('stocke', ['', ' ', '\t'])
def test_c9_une_valeur_vide_stockee_reposte_telle_quelle_ni_ecriture_ni_journal(fiche, db_test, stocke):
    """Documentation retirée de la version publique."""
    sql(db_test, "UPDATE biens SET id_bien_principal = ? WHERE id_bien = 'GAR'", (stocke,))
    assert fiche_poster(fiche, 'GAR').status_code == 302
    assert _stocke(db_test) == stocke and journal_rattachement(db_test) == []
    assert fiche_poster(fiche, 'GAR', **{CHAMP: '   '}).status_code == 302
    assert _stocke(db_test) == stocke and journal_rattachement(db_test) == []

def test_c9_des_espaces_postes_sur_une_colonne_nulle_n_ecrivent_rien(fiche, db_test):
    avant = _empreinte_biens(db_test)
    assert fiche_poster(fiche, 'GAR', **{CHAMP: '  '}).status_code == 302
    assert _stocke(db_test) is None and journal_rattachement(db_test) == []
    assert _empreinte_biens(db_test) == avant

def test_c9_le_principal_poste_avec_des_espaces_est_ecrit_sans_espaces(fiche, db_test):
    assert fiche_poster(fiche, 'GAR', **{CHAMP: ' LOG '}).status_code == 302
    assert _stocke(db_test) == 'LOG'

def test_c9_enregistrer_rattachement_n_ecrit_jamais_une_valeur_d_espaces(db_test):
    semer_x(db_test)
    conn = sqlite3.connect(db_test)
    try:
        for valeur in ('', '  ', '\t', None):
            enregistrer_rattachement(conn, 'GAR', 'LOG')
            enregistrer_rattachement(conn, 'GAR', valeur)
            assert conn.execute("SELECT id_bien_principal FROM biens WHERE id_bien = 'GAR'").fetchone()[0] is None
        enregistrer_rattachement(conn, 'GAR', ' LOG ')
        assert conn.execute("SELECT id_bien_principal FROM biens WHERE id_bien = 'GAR'").fetchone()[0] == 'LOG'
    finally:
        conn.close()

def _preparer(db, cas):
    """Documentation retirée de la version publique."""
    if cas == 'G1':
        return 'GAR', 'GAR', MSG_G1
    if cas == 'G2':
        return 'GAR', 'INCONNU', MSG_G2
    if cas == 'G3':
        sql(db, "UPDATE biens SET archive = 1 WHERE id_bien = 'B2'")
        return 'GAR', 'B2', MSG_G3
    if cas == 'G4':
        sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive, forme_juridique) "
                "VALUES ('SOC-Y', 'SCI Y', 'IR', 0, 'SCI')")
        bien(db, 'ZZ', 'SOC-Y')
        return 'GAR', 'ZZ', MSG_G4
    if cas == 'G5':
        rattacher(db, 'B2', 'LOG')
        return 'GAR', 'B2', "B2 est lui-même rattaché à LOG : rattachez ce bien directement à LOG, ou laissez le champ vide."
    if cas == 'G6':
        rattacher(db, 'GAR', 'LOG')
        return 'LOG', 'B2', ("Ce bien est le logement principal de GAR : il ne peut pas être rattaché à un autre. Détachez "
                             "d'abord GAR sur leur fiche, ou laissez le champ vide.")
    raise ValueError(cas)

@pytest.mark.parametrize('cas', ['G1', 'G2', 'G3', 'G4', 'G5', 'G6'])
def test_c9_gardes_g1_a_g6_refus_texte_exact_valeur_postee_reaffichee_base_inchangee(fiche, db_test, cas):
    id_bien, valeur, message = _preparer(db_test, cas)
    avant, journal_avant = _empreinte_biens(db_test), sql(db_test, "SELECT COUNT(*) FROM journal_audit")
    reponse = fiche_poster(fiche, id_bien, **{CHAMP: valeur})
    assert reponse.status_code == 200, cas
    page = _texte(reponse)
    assert message in page, cas
    assert [v for v, selectionnee, _ in _select(reponse.get_data(as_text=True)) if selectionnee] == [valeur], cas
    assert _empreinte_biens(db_test) == avant and sql(db_test, "SELECT COUNT(*) FROM journal_audit") == journal_avant, cas

def test_c9_le_check_double_g1_la_garde_passe_par_la_route_le_check_par_le_sql_brut(fiche, db_test):
    """Documentation retirée de la version publique."""
    reponse = fiche_poster(fiche, 'GAR', **{CHAMP: 'GAR'})
    assert reponse.status_code == 200 and MSG_G1 in _texte(reponse) and _stocke(db_test) is None

def test_c9_g6_ne_joue_pas_pour_un_bien_que_seul_un_rattachement_sans_effet_designe(fiche, db_test):
    rattacher(db_test, 'GAR', 'B3')
    sql(db_test, "UPDATE biens SET id_bien_principal = 'LOG' WHERE id_bien = 'B3'")
    assert fiche_poster(fiche, 'B3', **{CHAMP: 'B2'}).status_code == 302
    assert _stocke(db_test, 'B3') == 'B2'

def test_c9_cs6_un_bien_a_valeur_plantee_sans_effet_n_est_pas_propose_et_le_poster_leve_g5(fiche, db_test):
    sql(db_test, "UPDATE biens SET id_bien_principal = 'AILLEURS' WHERE id_bien = 'B2'")
    options = _select(fiche_get(fiche, 'GAR'))
    assert [v for v, _, _ in options] == ['', 'B3', 'LOG']
    reponse = fiche_poster(fiche, 'GAR', **{CHAMP: 'B2'})
    assert reponse.status_code == 200
    assert "B2 est lui-même rattaché à AILLEURS : rattachez ce bien directement à AILLEURS, ou laissez le champ vide." in _texte(reponse)
    assert _stocke(db_test) is None

def test_c9_valeur_stockee_devenue_sans_effet_texte_affiche_reenregistrement_accepte(fiche, db_test):
    rattacher(db_test, 'GAR', 'LOG')
    sql(db_test, "UPDATE biens SET archive = 1 WHERE id_bien = 'LOG'")
    assert MSG_SANS_EFFET not in fiche_get(fiche, 'GAR')
    sql(db_test, "UPDATE biens SET id_bien_principal = 'B2' WHERE id_bien = 'LOG'")
    page = fiche_get(fiche, 'GAR')
    assert MSG_SANS_EFFET in html_lib.unescape(page) and 'data-testid="bien-rattachement-sans-effet"' in page
    assert ('LOG', True) in [(v, s) for v, s, _ in _select(page)]
    assert fiche_poster(fiche, 'GAR').status_code == 302
    assert _stocke(db_test) == 'LOG' and journal_rattachement(db_test) == []

def _planter_hors_liste(db, valeur):
    sql(db, "UPDATE biens SET id_bien_principal = ? WHERE id_bien = 'GAR'", (valeur,))

def test_t02_a_valeur_hors_liste_affichee_et_echappee(fiche, db_test):
    _planter_hors_liste(db_test, 'AILLEURS')
    page = fiche_get(fiche, 'GAR')
    assert '<option value="AILLEURS" selected>AILLEURS</option>' in page
    _planter_hors_liste(db_test, 'a<b"c')
    page = fiche_get(fiche, 'GAR')
    assert 'a&lt;b&#34;c' in page and 'a<b"c' not in page
    _planter_hors_liste(db_test, 'LOG')
    assert [v for v, _, _ in _select(fiche_get(fiche, 'GAR'))] == ['', 'B2', 'B3', 'LOG']

def test_t02_b1_repost_identique_n_ecrit_rien(fiche, db_test):
    _planter_hors_liste(db_test, 'AILLEURS')
    avant, journal_avant = _empreinte_biens(db_test), sql(db_test, "SELECT description FROM journal_audit")
    assert fiche_poster(fiche, 'GAR').status_code == 302
    assert _empreinte_biens(db_test) == avant and _stocke(db_test) == 'AILLEURS'
    neuves = sql(db_test, "SELECT description FROM journal_audit")[len(journal_avant):]
    assert [l for l in neuves if 'Rattachement' in l[0]] == [] and journal_rattachement(db_test) == []

def test_t02_b2_repost_identique_autre_champ_enregistre(fiche, db_test):
    _planter_hors_liste(db_test, 'AILLEURS')
    assert fiche_poster(fiche, 'GAR', **{CHAMP: 'AILLEURS', 'adresse_ville': 'Ville-Exemple'}).status_code == 302
    assert sql(db_test, "SELECT adresse_ville FROM biens WHERE id_bien = 'GAR'") == [('Ville-Exemple',)]
    assert _stocke(db_test) == 'AILLEURS' and journal_rattachement(db_test) == []

@pytest.mark.parametrize('autre', ['abc', 'ailleurs', 'AILLEURS2'])
def test_t02_c_autre_valeur_hors_liste_refusee(fiche, db_test, autre):
    _planter_hors_liste(db_test, 'AILLEURS')
    avant = _empreinte_biens(db_test)
    reponse = fiche_poster(fiche, 'GAR', **{CHAMP: autre})
    assert reponse.status_code == 200 and MSG_G2 in _texte(reponse)
    assert _empreinte_biens(db_test) == avant and _stocke(db_test) == 'AILLEURS'

def test_rv2_1_ecriture_du_rattachement_en_echec_la_ligne_bien_modifie_existe_pas_la_ligne_rattachement(fiche, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.biens as routes_biens

    def _echoue(*_args, **_kwargs):
        raise sqlite3.OperationalError("échec simulé de l'écriture du rattachement")

    def _lignes_bien_modifie():
        return sql(db_test, "SELECT COUNT(*) FROM journal_audit WHERE entite_id = 'GAR' AND description = 'Bien modifié'")[0][0]

    avant = _lignes_bien_modifie()
    monkeypatch.setattr(routes_biens, 'enregistrer_rattachement', _echoue)
    reponse = fiche_poster(fiche, 'GAR', **{CHAMP: 'LOG'})
    assert reponse.status_code == 500 and 'Consultez les données enregistrées' in _texte(reponse)
    assert _lignes_bien_modifie() == avant + 1
    assert journal_rattachement(db_test) == []
    assert _stocke(db_test) is None
