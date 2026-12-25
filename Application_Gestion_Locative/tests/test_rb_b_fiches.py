"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_formulaire_bien_g3 import FormesHTML5
from tests.test_lot_b8_irl import SERIE_ATTENDUE
from tests.test_mode_suivi_ui_surfaces import _seed_modes
from tests.test_revision_irl_serie import contrat                                    # noqa: F401

BIEN = 'ui_bien_complete'
URL_BIEN = f'/biens/{BIEN}/modifier'

@pytest.fixture(autouse=True)
def horloge(monkeypatch):
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date(2026, 9, 27))

def _sql(db, requete, params=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, params).fetchall()

def _formulaire_bien(client):
    """Documentation retirée de la version publique."""
    html = client.get(URL_BIEN).get_data(as_text=True)
    dom = FormesHTML5(html)
    principal = dom.owner(next(el for el in dom.root.iter('input') if el.get('name') == 'id_bien'))
    select = BeautifulSoup(html, 'html.parser').find('select', id='epoque_construction')
    data = dom.data(principal)
    data['adresse_numero_rue'] = data.get('adresse_numero_rue') or '1 rue du Test'
    return select, data

def _options(select):
    return [(o.get('value'), o.get_text(strip=True), o.has_attr('selected')) for o in select.find_all('option')]

@pytest.fixture
def bien_complet(db_test):
    _seed_modes(db_test)
    return db_test

def _epoque_en_base(db):
    return _sql(db, 'SELECT epoque_construction FROM biens WHERE id_bien=?', (BIEN,))[0][0]

@pytest.mark.parametrize('stocke', ['avant_1946', 'apres_2005', '1946_1970'])
def test_s_b4_un_ancien_code_s_affiche_sous_son_libelle_et_reste_en_base(app_test, bien_complet, stocke):
    _sql(bien_complet, 'UPDATE biens SET epoque_construction=? WHERE id_bien=?', (stocke, BIEN))
    select, data = _formulaire_bien(app_test)
    choisies = [o for o in _options(select) if o[2]]
    assert len(choisies) == 1 and choisies[0][0] == stocke
    assert choisies[0][1] in ('Avant 1946', 'Après 2005', '1946-1970')
    assert not any('valeur ancienne' in o[1] for o in _options(select))
    assert data['epoque_construction'] == stocke
    assert app_test.post(URL_BIEN, data=data).status_code == 302
    assert _epoque_en_base(bien_complet) == stocke

def test_s_b4_une_valeur_inconnue_est_conservee_avec_l_etiquette_valeur_ancienne(app_test, bien_complet):
    _sql(bien_complet, 'UPDATE biens SET epoque_construction=? WHERE id_bien=?', ('xyz', BIEN))
    select, data = _formulaire_bien(app_test)
    assert ('xyz', 'valeur ancienne : xyz', True) in _options(select)
    assert data['epoque_construction'] == 'xyz'
    assert app_test.post(URL_BIEN, data=data).status_code == 302
    assert _epoque_en_base(bien_complet) == 'xyz'

def test_s_b4_champ_absent_du_post_la_valeur_stockee_est_conservee(app_test, bien_complet):
    _sql(bien_complet, 'UPDATE biens SET epoque_construction=? WHERE id_bien=?', ('avant_1946', BIEN))
    _, data = _formulaire_bien(app_test)
    del data['epoque_construction']
    assert app_test.post(URL_BIEN, data=data).status_code == 302
    assert _epoque_en_base(bien_complet) == 'avant_1946'

def test_s_b4_paire_une_valeur_de_la_liste_ou_un_choix_du_bailleur_s_enregistre(app_test, bien_complet):
    """Documentation retirée de la version publique."""
    _sql(bien_complet, 'UPDATE biens SET epoque_construction=? WHERE id_bien=?', ('1971-1990', BIEN))
    select, data = _formulaire_bien(app_test)
    assert [o for o in _options(select) if o[2]] == [('1971-1990', '1971-1990', True)]
    assert not any('valeur ancienne' in o[1] for o in _options(select))
    assert app_test.post(URL_BIEN, data={**data, 'epoque_construction': 'Après 2005'}).status_code == 302
    assert _epoque_en_base(bien_complet) == 'Après 2005'
    assert app_test.post(URL_BIEN, data={**data, 'epoque_construction': ''}).status_code == 302
    assert _epoque_en_base(bien_complet) == ''
    select, _ = _formulaire_bien(app_test)
    assert not any(o[2] for o in _options(select)[1:])

def _poster_bien(client, db, regime, cp='75020', ville='Paris'):
    _, data = _formulaire_bien(client)
    data.update(regime_location=regime, adresse_code_postal=cp, adresse_ville=ville)
    if regime == 'Commercial 3-6-9':
        data['indice_revision'] = 'ILC'
    reponse = client.post(URL_BIEN, data=data, follow_redirects=True)
    assert reponse.status_code == 200

    assert _sql(db, 'SELECT regime_location, adresse_code_postal FROM biens WHERE id_bien=?',
                (BIEN,)) == [(regime, cp)]
    return reponse.get_data(as_text=True)

@pytest.mark.parametrize('regime', ['Commercial 3-6-9', 'Précaire'])
def test_s_b5_un_bien_commercial_au_75020_n_est_pas_en_zone_tendue(app_test, bien_complet, regime):
    page = _poster_bien(app_test, bien_complet, regime)
    assert _sql(bien_complet, 'SELECT zone_tendue FROM biens WHERE id_bien=?', (BIEN,))[0][0] == 0
    assert 'Zone tendue détectée' not in page

def test_s_b5_paire_un_bien_d_habitation_au_75020_reste_en_zone_tendue(app_test, bien_complet):
    page = _poster_bien(app_test, bien_complet, 'Vide')
    assert _sql(bien_complet, 'SELECT zone_tendue FROM biens WHERE id_bien=?', (BIEN,))[0][0] == 1
    assert 'Zone tendue détectée' in page

def test_s_b5_un_bien_commercial_ancien_en_zone_tendue_est_remis_a_zero_a_l_enregistrement(app_test, bien_complet):
    _sql(bien_complet, 'UPDATE biens SET zone_tendue=1 WHERE id_bien=?', (BIEN,))
    _poster_bien(app_test, bien_complet, 'Commercial 3-6-9')
    assert _sql(bien_complet, 'SELECT zone_tendue FROM biens WHERE id_bien=?', (BIEN,))[0][0] == 0

def _forcer_encadrement(db, regime):
    """Documentation retirée de la version publique."""
    with sqlite3.connect(db) as c:
        c.execute("UPDATE biens SET regime_location=?, zone_tendue=1, loyer_reference=50000, "
                  "loyer_reference_majore=60000, complement_loyer=0, loyer_hc_base=50000 WHERE id_bien='BA'", (regime,))
        c.execute("UPDATE locataires SET loyer_hc_bail=50000, loyer_hc_indexe=50000 WHERE id_locataire='LA'")

def _revision_commerciale(client, db, regime):
    _forcer_encadrement(db, regime)
    reponse = client.post('/revision/LA/appliquer', data={
        'nouveau_loyer': '90000', 'indice': 'ILC', 'trimestre_ref': 'T1-2025', 'trimestre_new': 'T1-2026',
        'irl_ref': '120', 'irl_nouveau': '130'}, follow_redirects=True)
    return reponse.get_data(as_text=True)

@pytest.mark.parametrize('regime', ['Commercial 3-6-9', 'Précaire'], ids=['commercial_369', 'precaire'])
def test_s_b5_la_revision_commerciale_n_est_pas_plafonnee_meme_avec_un_loyer_de_reference(app_test, contrat, regime):
    """Documentation retirée de la version publique."""
    page = _revision_commerciale(app_test, contrat, regime)
    assert _sql(contrat, "SELECT COUNT(*) FROM historique_revisions WHERE id_locataire='LA'") == [(0,)]
    assert _sql(contrat, "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire='LA'") == [(50000,)]

    assert 'Références du bail commercial à renseigner' in page
    assert 'plafonné' not in page and 'encadrement' not in page.lower().replace('encadrement des loyers', '')

def test_s_b5_paire_la_revision_manuelle_commerciale_n_emet_aucun_avertissement_d_encadrement(app_test, contrat):
    _forcer_encadrement(contrat, 'Commercial 3-6-9')
    page = app_test.post('/revision/manuelle', data={'id_locataire': 'LA', 'nouveau_loyer': '900,00',
                                                     'soumission_revision': 'a' * 32},
                         follow_redirects=True).get_data(as_text=True)
    assert 'dépasse le plafond' not in page and 'Appliquer malgré le dépassement' not in page
    assert 'zone tendue sans loyer de référence' not in page

def _apercu_commercial(db, regime):
    """Documentation retirée de la version publique."""
    _forcer_encadrement(db, regime)
    with sqlite3.connect(db) as c:
        c.execute("UPDATE locataires SET loyer_hc_bail=59000, loyer_hc_indexe=59000, trimestre_irl_ref='T1-2025', "
                  "indice_type_commercial='ILC', periodicite_revision='Annuelle' WHERE id_locataire='LA'")
        c.execute("INSERT INTO indices_ilc_ilat (type_indice, trimestre, annee, valeur, variation, cle) "
                  "VALUES ('ILC','T1',2025,100,0,'ILC-T1-2025'),('ILC','T2',2026,130,0,'ILC-T2-2026')")
    from db.loyers import get_revision_locataires
    return [r for r in get_revision_locataires() if r['id_locataire'] == 'LA'][0]

@pytest.mark.parametrize('regime', ['Commercial 3-6-9', 'Précaire'], ids=['commercial_369', 'precaire'])
def test_s_b5_l_apercu_de_revision_commercial_n_est_ni_plafonne_ni_signale(contrat, regime):
    """Documentation retirée de la version publique."""
    ligne = _apercu_commercial(contrat, regime)
    assert ligne['nouveau_loyer'] is None and ligne['nouveau_loyer_avant_cap'] is None
    assert ligne['plafonne_encadrement'] is False and ligne['encadrement_non_controle'] is False

def test_s_b5_l_apercu_sans_loyer_de_reference_ne_signale_rien_au_commercial(contrat):
    _apercu_commercial(contrat, 'Commercial 3-6-9')
    _sql(contrat, "UPDATE biens SET loyer_reference=0, loyer_reference_majore=0 WHERE id_bien='BA'")
    from db.loyers import get_revision_locataires
    ligne = [r for r in get_revision_locataires() if r['id_locataire'] == 'LA'][0]
    assert ligne['encadrement_non_controle'] is False

def _irl_en_base(db):
    lignes = _sql(db, 'SELECT trimestre, annee FROM indices_irl')
    if not lignes:
        with sqlite3.connect(db) as c:
            c.executemany("INSERT INTO indices_irl (type_indice, trimestre, annee, valeur, variation, cle) "
                          "VALUES ('IRL', ?, ?, 140.0, 0, ?)",
                          [('T2', 2024, 'IRL-T2-2024'), ('T3', 2024, 'IRL-T3-2024')])
        lignes = _sql(db, 'SELECT trimestre, annee FROM indices_irl')
    return {f'{t}-{a}' for t, a in lignes}

def _liste_trimestres(client, regime, type_indice='ILC'):
    html =client.get('/locataires/LA/modifier').get_data(as_text=True)
    soupe = BeautifulSoup(html, 'html.parser')
    select = soupe.find('select', id='trimestre_irl_ref')
    return soupe, select, [(o.get('value'), o.get_text(' ', strip=True), o.has_attr('disabled'), o.has_attr('selected'))
                           for o in select.find_all('option')]

def _commercial(db, regime='Commercial 3-6-9', type_indice='ILC', stockee=''):
    with sqlite3.connect(db) as c:
        c.execute("UPDATE biens SET regime_location=? WHERE id_bien='BA'", (regime,))
        c.execute("UPDATE locataires SET indice_type_commercial=?, trimestre_irl_ref=? WHERE id_locataire='LA'",
                  (type_indice, stockee))

def _ajouter_indices(db, *indices):
    with sqlite3.connect(db) as c:
        for type_indice, trimestre, annee, valeur in indices:
            c.execute("INSERT INTO indices_ilc_ilat (type_indice, trimestre, annee, valeur, variation, cle) "
                      "VALUES (?,?,?,?,0,?)", (type_indice, trimestre, annee, valeur, f'{type_indice}-{trimestre}-{annee}'))

def test_s_b6_un_bail_commercial_ne_propose_aucune_valeur_irl_mais_les_ilc(app_test, contrat):
    irl = _irl_en_base(contrat)
    _ajouter_indices(contrat, ('ILC', 'T1', 2025, 135.2), ('ILC', 'T2', 2025, 136.0), ('ILAT', 'T1', 2025, 133.0))
    _commercial(contrat, stockee='T1-2025')
    _, _, options = _liste_trimestres(app_test, 'Commercial 3-6-9')
    valeurs = [o[0] for o in options]
    assert valeurs == ['', 'T2-2025', 'T1-2025']
    assert not (set(valeurs) & (irl - {'T1-2025', 'T2-2025'}))
    assert [o[0] for o in options if o[3]] == ['T1-2025']
    assert all('IRL' not in o[1] for o in options)

def test_s_b6_un_bail_ilat_propose_les_ilat(app_test, contrat):
    _irl_en_base(contrat)
    _ajouter_indices(contrat, ('ILC', 'T1', 2025, 135.2), ('ILAT', 'T3', 2025, 133.0))
    _commercial(contrat, type_indice='ILAT')
    _, _, options = _liste_trimestres(app_test, 'Commercial 3-6-9', 'ILAT')
    assert [o[0] for o in options] == ['', 'T3-2025']

def test_s_b6_table_vide_option_desactivee_et_lien_vers_les_indices_commerciaux(app_test, contrat):
    _irl_en_base(contrat)
    _commercial(contrat)
    soupe, select, options = _liste_trimestres(app_test, 'Commercial 3-6-9')
    assert options == [('', '— Choisir —', False, False),
                       ('', 'Aucun indice commercial enregistré', True, False)]
    assert soupe.find('a', href='/indices-commerciaux') is not None

def test_s_b6_une_valeur_stockee_hors_liste_est_conservee(app_test, contrat):
    _irl_en_base(contrat)
    _ajouter_indices(contrat, ('ILC', 'T1', 2025, 135.2))
    _commercial(contrat, stockee='T2-2024')
    _, _, options = _liste_trimestres(app_test, 'Commercial 3-6-9')
    assert ('T2-2024', 'valeur ancienne : T2-2024', False, True) in options
    assert [o[0] for o in options] == ['', 'T2-2024', 'T1-2025']

def test_s_b6_paire_habitation_la_liste_reste_celle_des_irl(app_test, contrat):
    irl = _irl_en_base(contrat)
    _ajouter_indices(contrat, ('ILC', 'T1', 2025, 135.2))
    _commercial(contrat, regime='Vide', stockee='T2-2024')
    soupe, _, options = _liste_trimestres(app_test, 'Vide')
    valeurs = [o[0] for o in options]
    attendus = irl | {f'{trimestre}-{annee}' for annee, trimestre in SERIE_ATTENDUE}
    assert set(valeurs) == {''} | attendus and len(valeurs) == 1 + len(attendus)
    assert all(o[1].startswith('IRL-') for o in options[1:])
    assert not any('Aucun indice' in o[1] or 'valeur ancienne' in o[1] for o in options)
    assert soupe.find('a', href='/indices-commerciaux') is None

def _dpe(db, classe):
    _sql(db, "UPDATE biens SET dpe_classe=? WHERE id_bien='BA'", (classe,))

def _ligne_revision(db):
    from db.loyers import get_revision_locataires
    return [r for r in get_revision_locataires() if r['id_locataire'] == 'LA'][0]

def test_s_b7_dpe_g_le_refus_pour_gel_pose_dpe_gel_bloque(contrat):
    _dpe(contrat, 'G')
    ligne = _ligne_revision(contrat)
    assert 'DPE G dans le champ du gel' in ligne['irl_motif']
    assert ligne['dpe_gel_bloque'] is True and ligne['nouveau_loyer'] is None

def test_s_b7_paire_dpe_d_pas_de_gel(contrat):
    _dpe(contrat, 'D')
    ligne = _ligne_revision(contrat)
    assert ligne['dpe_gel_bloque'] is False and ligne['irl_motif'] == '' and ligne['nouveau_loyer'] == 104000

def test_s_b7_paire_un_autre_refus_ne_pose_pas_le_gel(contrat):
    """Documentation retirée de la version publique."""
    _dpe(contrat, 'D')
    _sql(contrat, 'UPDATE contrats_revision_irl SET clause=NULL')
    ligne = _ligne_revision(contrat)
    assert ligne['irl_motif'] and ligne['dpe_gel_bloque'] is False

def _bloc_ligne(page, identite):
    soupe = BeautifulSoup(page, 'html.parser')
    return next(tr for tr in soupe.find_all('tr') if identite in tr.get_text(' ', strip=True)), soupe

def test_s_b7_la_banniere_et_le_blocage_sont_rendus_dans_leur_bloc(app_test, contrat):
    _dpe(contrat, 'G')
    page = app_test.get('/revision').get_data(as_text=True)
    ligne, soupe = _bloc_ligne(page, 'Fictif A')
    assert 'Bloqué (gel DPE)' in ligne.get_text(' ', strip=True)
    assert ligne.find('button', disabled=True) is not None
    banniere = soupe.find(string=lambda s: s and 'révision(s) à la hausse bloquée(s)' in s)
    assert banniere is not None and banniere.find_parent(class_='alert') is not None
    assert 'F ou G au DPE' in banniere
    ligne_b, _ = _bloc_ligne(page, 'Fictif B')
    assert 'Bloqué (gel DPE)' not in ligne_b.get_text(' ', strip=True)

def test_s_b7_paire_dpe_d_ni_banniere_ni_blocage(app_test, contrat):
    _dpe(contrat, 'D')
    page = app_test.get('/revision').get_data(as_text=True)
    ligne, soupe = _bloc_ligne(page, 'Fictif A')
    assert 'Bloqué (gel DPE)' not in ligne.get_text(' ', strip=True)
    assert soupe.find(string=lambda s: s and 'à la hausse bloquée(s)' in s) is None
