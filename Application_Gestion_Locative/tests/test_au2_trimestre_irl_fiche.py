"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest
from bs4 import BeautifulSoup

from db.loyers import deduire_trimestre_irl
from tests.test_arborescence_formulaire_bien_g3 import FormesHTML5
from tests.test_revision_irl_serie import contrat                                    # noqa: F401

AVERTI = 'choisissez-le dans la fiche'

HABITATIONS = [
    ('H1', 'B1', 'T4-2025', '2026-03-15'),
    ('H2', 'B2', 'T3-2025', '2026-01-20'),
    ('H3', 'B3', 'T4-2025', '2026-03-15'),
    ('H4', 'B4', 'T1-2025', '2025-11-01 00:00:00'),
    ('H5', 'B5', 'T2-2024', '2001-01-15'),
]
LES_HABITATIONS = [h[0] for h in HABITATIONS]

ANCIENNES = [
    ('H6', 'B6', 'T3-2015', '2026-03-15'),
    ('H7', 'B7', 'IRL-T4-2025', '2026-03-15'),
    ('H8', 'B8', 'T4-2025', ' 2026-03-15'),
    ('H9', 'B9', ' T4-2025', '2026-03-15'),
]
LES_ANCIENNES = [h[0] for h in ANCIENNES]

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, params).fetchall()

@pytest.fixture
def fiches(contrat, app_test):
    with sqlite3.connect(contrat) as c:
        c.execute("INSERT OR IGNORE INTO indices_irl (type_indice, trimestre, annee, valeur, variation, cle) "
                  "VALUES ('IRL','T3',2025,145.0,0,'IRL-T3-2025'),('IRL','T4',2025,146.0,0,'IRL-T4-2025'),"
                  "('IRL','T1',2026,147.0,0,'IRL-T1-2026')")
        c.execute("INSERT OR IGNORE INTO indices_ilc_ilat (type_indice, trimestre, annee, valeur, variation, cle) "
                  "VALUES ('ILC','T3',2026,131.0,0,'ILC-T3-2026')")
        biens = [(b, 'A', 'Vide') for _, b, _, _ in HABITATIONS + ANCIENNES] + [('BC', 'A', 'Commercial 3-6-9')]
        for bien, societe, regime in biens:
            c.execute("INSERT INTO biens(id_bien,id_societe,dpe_classe,surface_m2,regime_location) VALUES (?,?,'D',50,?)",
                      (bien, societe, regime))
        for id_loc, bien, trimestre, date_rev in HABITATIONS + ANCIENNES + [('HC', 'BC', 'T3-2026', '2026-01-15')]:
            c.execute("""INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,statut_locataire,
                         date_entree_bail,date_expiration_bail,renouvellement_tacite,loyer_hc_bail,loyer_hc_indexe,
                         charges_bail,charges_actuelles,trimestre_irl_ref,date_derniere_revision,periodicite_revision)
                         VALUES (?,?,?,'Actif','2024-09-01','2030-09-01',1,100000,100000,5000,5000,?,?,'Annuelle')""",
                      (id_loc, f'Fictif {id_loc}', bien, trimestre, date_rev))
        c.execute("UPDATE locataires SET indice_type_commercial='ILC' WHERE id_locataire='HC'")
    return contrat

def _formulaire(client, id_loc):
    """Documentation retirée de la version publique."""
    html = client.get(f'/locataires/{id_loc}/modifier').get_data(as_text=True)
    dom = FormesHTML5(html)
    principal = dom.owner(next(el for el in dom.root.iter('input') if el.get('name') == 'id_locataire'))
    data = dom.data(principal)

    for el in dom.controles(principal):
        if el.tag == 'input' and el.get('type') == 'date' and el.get('name') in data \
                and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', data[el.get('name')]):
            data[el.get('name')] = ''
    return data

def _enregistrer(client, id_loc, **modifs):
    data = {**_formulaire(client, id_loc), **modifs}
    reponse = client.post(f'/locataires/{id_loc}/modifier', data=data, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _trimestre(db, id_loc):
    return _sql(db, 'SELECT trimestre_irl_ref FROM locataires WHERE id_locataire=?', (id_loc,))[0][0]

def _ligne(db, id_loc):
    with sqlite3.connect(db) as c:
        c.row_factory = sqlite3.Row
        return dict(c.execute('SELECT * FROM locataires WHERE id_locataire=?', (id_loc,)).fetchone())

def _valeur_rendue(client, id_loc, champ):
    html = client.get(f'/locataires/{id_loc}/modifier').get_data(as_text=True)
    return BeautifulSoup(html, 'html.parser').find(id=champ)

@pytest.mark.parametrize('id_loc, trimestre, date_rev', [(h[0], h[2], h[3]) for h in HABITATIONS if h[0] != 'H5'],
                         ids=['H1', 'H2', 'H3', 'H4'])
def test_semis_le_trimestre_stocke_differe_de_la_deduction(fiches, id_loc, trimestre, date_rev):
    assert deduire_trimestre_irl(date_rev) not in (None, trimestre)

def test_semis_la_date_de_h5_n_a_aucun_indice(fiches):
    assert deduire_trimestre_irl('2001-01-15') is None

@pytest.mark.parametrize('id_loc', LES_HABITATIONS + LES_ANCIENNES[:3] + ['HC'])
def test_v1_enregistrer_sans_changement_garde_le_trimestre_et_n_affiche_aucun_message(fiches, app_test, id_loc):
    avant = _trimestre(fiches, id_loc)
    page = _enregistrer(app_test, id_loc)
    assert _trimestre(fiches, id_loc) == avant
    assert AVERTI not in page

def test_v2_format_long_stocke_format_court_poste_garde_le_trimestre(fiches, app_test):
    assert _sql(fiches, "SELECT date_derniere_revision FROM locataires WHERE id_locataire='H4'") == [('2025-11-01 00:00:00',)]
    page = _enregistrer(app_test, 'H4', date_derniere_revision='2025-11-01')
    assert _trimestre(fiches, 'H4') == 'T1-2025'
    assert AVERTI not in page

def test_v2_la_comparaison_ignore_les_espaces_autour_de_la_date(fiches, app_test):
    _enregistrer(app_test, 'H1', date_derniere_revision=' 2026-03-15 ')
    assert _trimestre(fiches, 'H1') == 'T4-2025'

@pytest.mark.parametrize('id_loc, nouvelle_date', [('H1', '2025-04-15'), ('H2', '2025-10-10'), ('H4', '2026-02-02')],
                         ids=['H1', 'H2', 'H4_format_long_stocke'])
def test_v3_une_nouvelle_date_de_revision_garde_le_trimestre_et_le_dit(fiches, app_test, id_loc, nouvelle_date):
    avant = _trimestre(fiches, id_loc)
    assert deduire_trimestre_irl(nouvelle_date) not in (None, avant)
    page = _enregistrer(app_test, id_loc, date_derniere_revision=nouvelle_date)
    assert _trimestre(fiches, id_loc) == avant
    assert AVERTI in page and f'indice reste {avant}.' in page
    assert _sql(fiches, 'SELECT date_derniere_revision FROM locataires WHERE id_locataire=?', (id_loc,)) == [(nouvelle_date,)]

def test_v3_une_nouvelle_date_sans_indice_garde_le_trimestre_et_le_dit(fiches, app_test):
    page = _enregistrer(app_test, 'H5', date_derniere_revision='2001-02-20')
    assert _trimestre(fiches, 'H5') == 'T2-2024'
    assert AVERTI in page

def test_v3_un_trimestre_choisi_par_le_bailleur_est_enregistre_sans_avertissement(fiches, app_test):
    page = _enregistrer(app_test, 'H2', date_derniere_revision='2025-10-10', trimestre_irl_ref='T1-2025')
    assert _trimestre(fiches, 'H2') == 'T1-2025' and AVERTI not in page

def test_v3_bail_commercial_la_protection_rb_b_est_conservee(fiches, app_test):
    page = _enregistrer(app_test, 'HC', date_derniere_revision='2026-02-10')
    assert _trimestre(fiches, 'HC') == 'T3-2026' and AVERTI not in page

@pytest.mark.parametrize('id_loc', [i for i in LES_HABITATIONS if i != 'H4'] + LES_ANCIENNES[:2] + ['HC'])
def test_v4_la_ligne_locataire_est_identique_apres_l_aller_retour(fiches, app_test, id_loc):
    avant = _ligne(fiches, id_loc)
    _enregistrer(app_test, id_loc)
    assert _ligne(fiches, id_loc) == avant

@pytest.mark.parametrize('id_loc, jour', [('H4', '2025-11-01'), ('H8', '2026-03-15')],
                         ids=['H4_format_long', 'H8_espace_en_tete'])
def test_v4_seule_la_forme_de_la_date_stockee_change_pas_le_jour_ni_le_reste(fiches, app_test, id_loc, jour):
    """Documentation retirée de la version publique."""
    avant = _ligne(fiches, id_loc)
    _enregistrer(app_test, id_loc)
    apres = _ligne(fiches, id_loc)
    assert apres.pop('date_derniere_revision') == avant.pop('date_derniere_revision').strip()[:10] == jour
    assert apres == avant

@pytest.mark.parametrize('id_loc, stocke', [('H6', 'T3-2015'), ('H7', 'IRL-T4-2025')], ids=['avant_la_table', 'ecrit_avec_le_type'])
def test_r2_une_valeur_hors_menu_reste_selectionnee_et_telle_quelle(fiches, app_test, id_loc, stocke):
    select = _valeur_rendue(app_test, id_loc, 'trimestre_irl_ref')
    choisies = [o for o in select.find_all('option') if o.has_attr('selected')]
    assert [(o['value'], o.get_text(' ', strip=True)) for o in choisies] == [(stocke, f'{stocke} (valeur enregistrée)')]
    page = _enregistrer(app_test, id_loc)
    assert _sql(fiches, 'SELECT trimestre_irl_ref FROM locataires WHERE id_locataire=?', (id_loc,)) == [(stocke,)]
    assert AVERTI not in page

def test_r2_une_valeur_du_menu_n_ajoute_aucune_option_ancienne(fiches, app_test):
    select = _valeur_rendue(app_test, 'H1', 'trimestre_irl_ref')
    assert not any('valeur enregistrée' in o.get_text() for o in select.find_all('option'))
    assert [o['value'] for o in select.find_all('option') if o.has_attr('selected')] == ['T4-2025']

def test_r2_le_champ_date_rend_les_10_premiers_caracteres_d_une_date_au_format_long(fiches, app_test):
    assert _valeur_rendue(app_test, 'H4', 'date_derniere_revision')['value'] == '2025-11-01'
    assert _valeur_rendue(app_test, 'H1', 'date_derniere_revision')['value'] == '2026-03-15'

def test_r2_aller_retour_du_formulaire_rendu_laisse_le_jour_et_le_trimestre_de_la_date_longue(fiches, app_test):
    page = _enregistrer(app_test, 'H4')
    assert _trimestre(fiches, 'H4') == 'T1-2025' and AVERTI not in page
    assert _sql(fiches, "SELECT date_derniere_revision FROM locataires WHERE id_locataire='H4'")[0][0][:10] == '2025-11-01'

def test_r2_bail_commercial_nouvelle_date_dont_la_deduction_ilc_existe_ne_reecrit_pas_le_trimestre(fiches, app_test):
    _sql(fiches, "UPDATE locataires SET trimestre_irl_ref='T1-2025' WHERE id_locataire='HC'")
    assert deduire_trimestre_irl('2026-10-10', 'ILC') == 'T3-2026'
    _enregistrer(app_test, 'HC', date_derniere_revision='2026-10-10')
    assert _trimestre(fiches, 'HC') == 'T1-2025'

def test_r2_date_stockee_avec_une_espace_en_tete_postee_propre_garde_le_trimestre(fiches, app_test):
    assert _sql(fiches, "SELECT date_derniere_revision FROM locataires WHERE id_locataire='H8'") == [(' 2026-03-15',)]
    page = _enregistrer(app_test, 'H8', date_derniere_revision='2026-03-15')
    assert _trimestre(fiches, 'H8') == 'T4-2025' and AVERTI not in page

def test_r3_date_stockee_avec_une_espace_est_rendue_nettoyee_et_n_est_pas_effacee(fiches, app_test):
    page = _enregistrer(app_test, 'H8')
    assert _sql(fiches, "SELECT date_derniere_revision FROM locataires WHERE id_locataire='H8'") == [('2026-03-15',)]
    assert _trimestre(fiches, 'H8') == 'T4-2025' and AVERTI not in page

def test_r3_trimestre_stocke_avec_des_espaces_n_ajoute_aucune_option_valeur_enregistree(fiches, app_test):
    select = _valeur_rendue(app_test, 'H9', 'trimestre_irl_ref')
    assert not any('valeur enregistrée' in o.get_text() for o in select.find_all('option'))
    assert [o['value'] for o in select.find_all('option') if o.has_attr('selected')] == ['T4-2025']
