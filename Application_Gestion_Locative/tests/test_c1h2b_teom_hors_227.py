"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest

from db.core import get_db_context
from db.fiscal import get_synthese_2044, get_synthese_2072, get_synthese_fiscale_v2
from db.fiscal._commun import (
    sort_categorie, lire_227, _depenses_reelles_par_case, SORT_CASE, SORT_NON_DEDUCTIBLE, SORT_A_CLASSER,
)

SOC = 'SOC-T'
BIEN = 'BIEN-T'
ANNEE = 2026

B1, B2, B3, B4 = 'DEP-B1', 'DEP-B2', 'DEP-B3', 'DEP-B4'
TOTAL_227 = 162000
TOTAL_227_SANS_RETRANCHER = 180000

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _semer_societe(db, id_soc=SOC, id_bien=BIEN, regime='IR', avec_loyers=True):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren, "
                 "regime_fiscal_2026) VALUES (?, ?, ?, 0, '123456789', '2072-IR')", (id_soc, 'SCI ' + id_soc, regime))
    conn.execute("INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                 "surface_m2, statut_bien, archive) VALUES (?, ?, 'Adresse T', 70000, 10000, 45.0, 'Loué', 0)",
                 (id_bien, id_soc))
    conn.execute("INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, "
                 "numero_fiscal) VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')",
                 ('ASSO-' + id_soc, id_soc))
    conn.execute("INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
                 "date_entree_bail, statut_locataire, loyer_hc_bail) VALUES (?, 'Locataire T', ?, '2025-01-01', "
                 "'Actif', 70000)", ('loc-' + id_soc, id_bien))
    if avec_loyers:
        for m in range(1, 13):
            conn.execute("INSERT OR IGNORE INTO flux_financiers (id_transaction, mois_facturation, id_locataire, "
                         "loyer_hc_appele, charges_appelees, total_appele, total_encaisse_reel, statut_paiement, "
                         "archive) VALUES (?, ?, ?, 70000, 10000, 80000, 80000, 'Soldé', 0)",
                         (f'FLX-{id_soc}-{m:02d}', f'{ANNEE}-{m:02d}', 'loc-' + id_soc))
    conn.commit()
    conn.close()

def _depense(db, id_dep, categorie, montant, date='2026-03-01', part_teom=None, id_soc=SOC, id_bien=BIEN,
             recuperable=0, archive=0):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                 "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, ?, ?, ?)",
                 (id_dep, date, categorie, montant, id_soc, id_bien, recuperable, archive, part_teom))
    conn.commit()
    conn.close()

def _semer_b1_b4(db):
    _depense(db, B1, 'Taxe foncière', 120000, part_teom=18000)
    _depense(db, B2, 'Taxe foncière', 60000, part_teom=None)
    _depense(db, B3, 'Taxe foncière', 90000, recuperable=1)
    _depense(db, B4, 'Ordures ménagères', 5000)

@pytest.fixture
def semis(db_test):
    _semer_societe(db_test)
    _semer_b1_b4(db_test)
    return db_test

def _moteur_2044(annee=ANNEE, id_soc=SOC):
    return get_synthese_2044(id_soc, annee)['lignes']['227']['montant']

def _moteur_2072(annee=ANNEE, id_soc=SOC):
    return get_synthese_2072(id_soc, annee)['lignes']['2a']['montant']

def _soc_v2(annee=ANNEE, id_soc=SOC):
    (soc,) = [s for s in get_synthese_fiscale_v2(annee, id_soc)['societes'] if s['id_societe'] == id_soc]
    return soc

def _moteur_v2(annee=ANNEE, id_soc=SOC):
    return _soc_v2(annee, id_soc)['lignes_formulaire']['227']

def _trois_vues(annee=ANNEE, id_soc=SOC):
    return _moteur_2044(annee, id_soc), _moteur_2072(annee, id_soc), _moteur_v2(annee, id_soc)

def _points(annee=ANNEE, id_soc=SOC):
    return {a['code']: a for a in get_synthese_2044(id_soc, annee)['alertes_provisoires']}

def _form(**surcharge):
    base = {'date_depense': '2026-05-05', 'montant': '400.00', 'categorie': 'Taxe foncière', 'libelle': 'Avis TF',
            'id_societe': SOC, 'id_bien': BIEN, 'recuperable': '0'}
    base.update(surcharge)
    return {k: v for k, v in base.items() if v is not None}

def test_semis_trois_vues_donnent_le_meme_227_de_1620_euros(semis):
    s2044, s2072, v2 = _trois_vues()

    assert (s2044, s2072, v2) == (TOTAL_227,) * 3
    assert s2044 != 0
    assert s2044 != TOTAL_227_SANS_RETRANCHER

def test_semis_trois_vues_donnent_le_meme_revenu_net_sans_loyer(db_test):

    _semer_societe(db_test, avec_loyers=False)
    _depense(db_test, B1, 'Taxe foncière', 120000, part_teom=18000)
    _depense(db_test, B2, 'Taxe foncière', 60000, part_teom=None)
    _depense(db_test, B4, 'Ordures ménagères', 5000)

    s = get_synthese_2044(SOC, ANNEE)
    v2 = _soc_v2()

    assert s['revenu_net'] == v2['totaux']['revenu_net'] == -TOTAL_227
    assert s['revenu_net'] != 0
    assert s['total_charges'] == v2['totaux']['charges_deductibles'] == TOTAL_227

def test_semis_complet_avec_loyers_les_trois_vues_sont_egaux_forfait_222_compris(semis):

    s = get_synthese_2044(SOC, ANNEE)
    v2 = _soc_v2()
    forfait = s['lignes']['222']['montant']

    assert forfait == 2000 and s['lignes']['225']['montant'] == 0

    assert v2['totaux']['revenu_net'] == s['revenu_net'] == 12 * 70000 - TOTAL_227 - forfait

def test_le_revenu_net_baisse_exactement_de_la_part_teom_retranchee(db_test):

    _semer_societe(db_test)
    _semer_societe(db_test, id_soc='SOC-T2', id_bien='BIEN-T2')
    _depense(db_test, 'DA', 'Taxe foncière', 120000, part_teom=0)
    _depense(db_test, 'DB', 'Taxe foncière', 120000, part_teom=18000, id_soc='SOC-T2', id_bien='BIEN-T2')

    sans_teom = get_synthese_2044(SOC, ANNEE)['revenu_net']
    avec_teom = get_synthese_2044('SOC-T2', ANNEE)['revenu_net']

    assert avec_teom - sans_teom == 18000
    assert _soc_v2(ANNEE, 'SOC-T2')['totaux']['revenu_net'] - _soc_v2()['totaux']['revenu_net'] == 18000

def test_la_part_teom_est_montree_en_information_dans_les_trois_vues(semis):
    s = get_synthese_2044(SOC, ANNEE)
    info_2044 = {c['categorie']: c for c in s['depenses_non_deductibles']}
    info_v2 = {c['categorie']: c for c in _soc_v2()['depenses_non_deductibles']}

    for info in (info_2044, info_v2):
        assert (info['TEOM payée, non déductible']['montant'], info['TEOM payée, non déductible']['nombre']) == (18000, 1)
        assert (info['Ordures ménagères']['montant'], info['Ordures ménagères']['nombre']) == (5000, 1)
    assert s['teom_non_deductible'] == {'montant': 18000, 'nombre': 1}

    assert TOTAL_227 + 18000 + 5000 == 120000 + 60000 + 5000

def test_la_2072_ligne_12_lit_le_meme_227(semis):
    s = get_synthese_2072(SOC, ANNEE)

    assert s['lignes']['2a']['montant'] == TOTAL_227
    assert any(c['categorie'] == 'TEOM payée, non déductible' for c in s['depenses_non_deductibles']['categories'])

def test_un_seul_lecteur_les_trois_vues_lisent_lire_227(semis):
    with get_db_context() as conn:
        lecture = lire_227(conn, SOC, ANNEE)
        par_case_bien, totaux_case, _ = _depenses_reelles_par_case(conn, SOC, ANNEE)

    assert lecture['net'] == TOTAL_227 and lecture['brut'] == 180000 and lecture['teom'] == 18000
    assert totaux_case['227'] == lecture['net'] and par_case_bien['227'] == {BIEN: lecture['net']}

def test_b3_une_taxe_fonciere_refacturee_reste_neutre_et_sans_point(db_test):
    _semer_societe(db_test)
    _depense(db_test, B3, 'Taxe foncière', 90000, recuperable=1)

    assert _trois_vues() == (0, 0, 0)
    assert 'part_teom_non_saisie' not in _points()
    assert get_synthese_2044(SOC, ANNEE)['teom_non_deductible']['montant'] == 0

def test_b3_une_taxe_fonciere_refacturee_avec_une_part_teom_saisie_ne_change_rien(db_test):
    _semer_societe(db_test)
    _depense(db_test, B3, 'Taxe foncière', 90000, recuperable=1, part_teom=15000)

    assert _trois_vues() == (0, 0, 0)
    assert get_synthese_2044(SOC, ANNEE)['teom_non_deductible']['montant'] == 0

def test_b4_la_categorie_ordures_menageres_n_entre_pas_en_227(db_test):
    _semer_societe(db_test)
    _depense(db_test, B4, 'Ordures ménagères', 5000)

    assert _trois_vues() == (0, 0, 0)
    s = get_synthese_2044(SOC, ANNEE)
    assert [(c['categorie'], c['nombre'], c['montant']) for c in s['depenses_non_deductibles']] == [
        ('Ordures ménagères', 1, 5000)]
    assert s['categories_non_mappees'] == []
    assert 'part_teom_non_saisie' not in _points()

@pytest.mark.parametrize('categorie', ['Taxe ordures ménagères', 'Taxe d\'enlèvement des ordures ménagères', 'TEOM (taxe)'])
def test_b4bis_un_libelle_avec_taxe_ET_ordures_n_entre_pas_en_227_dans_les_trois_vues(db_test, categorie):

    _semer_societe(db_test)
    _depense(db_test, B4, categorie, 5000)

    assert _trois_vues() == (0, 0, 0)
    assert [(c['categorie'], c['montant']) for c in get_synthese_2044(SOC, ANNEE)['depenses_non_deductibles']] == [
        (categorie, 5000)]
    assert 'part_teom_non_saisie' not in _points()

def test_b5_frontiere_part_egale_au_montant_donne_227_a_zero_sans_point(db_test):
    _semer_societe(db_test)
    _depense(db_test, 'DEP-B5', 'Taxe foncière', 40000, part_teom=40000)

    assert _trois_vues() == (0, 0, 0)
    assert 'part_teom_non_saisie' not in _points()
    assert get_synthese_2044(SOC, ANNEE)['teom_non_deductible'] == {'montant': 40000, 'nombre': 1}

def test_b5_part_a_un_centime_sous_le_montant_laisse_un_centime_en_227(db_test):
    _semer_societe(db_test)
    _depense(db_test, 'DEP-B5', 'Taxe foncière', 40000, part_teom=39999)

    assert _trois_vues() == (1, 1, 1)

@pytest.mark.parametrize('part, attendu_net', [(-500, 40000), (40001, 0), (10 ** 9, 0)])
def test_une_part_hors_bornes_en_base_ne_rend_jamais_une_227_negative_ni_superieure_a_l_avis(db_test, part, attendu_net):

    _semer_societe(db_test)
    _depense(db_test, 'DEP-X', 'Taxe foncière', 40000, part_teom=part)

    assert _trois_vues() == (attendu_net,) * 3

def test_le_lecteur_227_filtre_par_societe_annee_et_archive(db_test):
    _semer_societe(db_test)
    _semer_societe(db_test, id_soc='SOC-T2', id_bien='BIEN-T2')
    _depense(db_test, 'D-OK', 'Taxe foncière', 100000, part_teom=10000)
    _depense(db_test, 'D-ARCH', 'Taxe foncière', 77700, part_teom=0, archive=1)
    _depense(db_test, 'D-2027', 'Taxe foncière', 88800, date='2027-01-02', part_teom=0)
    _depense(db_test, 'D-2025', 'Taxe foncière', 66600, date='2025-12-31', part_teom=0)
    _depense(db_test, 'D-AUTRE', 'Taxe foncière', 99900, part_teom=0, id_soc='SOC-T2', id_bien='BIEN-T2')

    assert _trois_vues() == (90000,) * 3
    assert _trois_vues(2027) == (88800,) * 3
    assert _trois_vues(ANNEE, 'SOC-T2') == (99900,) * 3
    assert 'part_teom_non_saisie' not in _points()

def test_plusieurs_biens_chaque_bien_garde_sa_part_nette_dans_le_moteur_par_bien(db_test):
    _semer_societe(db_test)
    _semer_societe(db_test, id_soc=SOC, id_bien='BIEN-T3')
    _depense(db_test, 'DA', 'Taxe foncière', 100000, part_teom=30000)
    _depense(db_test, 'DB', 'Taxe foncière', 50000, part_teom=0, id_bien='BIEN-T3')
    _depense(db_test, 'DC', 'Taxe foncière', 25000, part_teom=5000, id_bien='')

    with get_db_context() as conn:
        par_case_bien, totaux_case, _ = _depenses_reelles_par_case(conn, SOC, ANNEE)

    assert par_case_bien['227'] == {BIEN: 70000, 'BIEN-T3': 50000, '': 20000}
    assert totaux_case['227'] == 140000 == _moteur_2044()

def test_en_bic_is_la_ligne_227_garde_son_comportement_brut(db_test):

    _semer_societe(db_test, id_soc='SOC-L', id_bien='BIEN-L', regime='LMNP')
    _depense(db_test, 'DL', 'Taxe foncière', 100000, part_teom=30000, id_soc='SOC-L', id_bien='BIEN-L')

    with get_db_context() as conn:
        _, totaux_case, _ = _depenses_reelles_par_case(conn, 'SOC-L', ANNEE, regime='bic_is')

    assert totaux_case['227'] == 100000

@pytest.mark.parametrize('categorie', [
    'Ordures ménagères', 'ordures menageres', 'Taxe ordures ménagères', "Taxe d'enlèvement des ordures ménagères (TEOM)",
    'TEOM', 'Taxe TEOM',
])
def test_sort_ordures_et_teom_jamais_en_227_non_deductible_a_l_ir(categorie):
    assert sort_categorie(categorie) == (SORT_NON_DEDUCTIBLE, None)

@pytest.mark.parametrize('categorie, attendu', [
    ('Frais de gestion TEOM', (SORT_CASE, '221')), ('Honoraires TEOM', (SORT_CASE, '221')),
    ('Charges de copropriété - ordures', (SORT_CASE, '229')), ('Travaux évacuation ordures', (SORT_CASE, '224')),
    ('Assurance ordures', (SORT_CASE, '223')),
    ('Taxe foncière (TEOM incluse)', (SORT_CASE, '227')), ('Taxe foncière - ordures ménagères', (SORT_CASE, '227')),
    ('Impôt foncier : TEOM', (SORT_CASE, '227')),
])
def test_sort_un_mot_deductible_ou_foncier_garde_la_regle_existante_pas_de_faux_positif_teom(categorie, attendu):

    assert sort_categorie(categorie) == attendu

def test_sort_la_regle_teom_ne_vise_pas_les_recuperables():
    assert sort_categorie('Taxe ordures ménagères', regle_teom=False) == (SORT_CASE, '227')
    assert sort_categorie('Ordures ménagères', regle_teom=False) == (SORT_A_CLASSER, None)

def test_la_225_d_une_taxe_ordures_recuperable_reste_celle_d_avant_le_lot(db_test):

    _semer_societe(db_test)
    _depense(db_test, 'D-EAU', 'Eau', 150000, recuperable=1)
    _depense(db_test, 'D-TOM', 'Taxe ordures ménagères', 30000, recuperable=1)

    s = get_synthese_2044(SOC, ANNEE)

    assert s['lignes']['225']['montant'] == 0
    assert s['recuperables_payees']['montant'] == 180000 and s['recuperables_payees']['nombre'] == 2
    assert not [c for c in s['depenses_non_deductibles'] if c['categorie'] == 'Taxe ordures ménagères']
    assert _moteur_2044() == 0

@pytest.mark.parametrize('categorie', ['Ordures ménagères', 'Taxe ordures ménagères', 'TEOM'])
def test_sort_ordures_et_teom_en_bic_is_sont_rangees_en_227_comme_la_taxe_fonciere(categorie):

    assert sort_categorie(categorie, 'bic_is') == (SORT_CASE, '227')

@pytest.mark.parametrize('categorie, attendu', [
    ('Taxe foncière', (SORT_CASE, '227')), ('Impôt foncier', (SORT_CASE, '227')), ('Taxe', (SORT_CASE, '227')),
    ("Taxe d'habitation", (SORT_A_CLASSER, None)), ('Assurance', (SORT_CASE, '223')),
    ('Charges de copropriété', (SORT_CASE, '229')), ('Travaux / Entretien', (SORT_CASE, '224')),
])
def test_sort_temoins_les_categories_voisines_gardent_leur_sort(categorie, attendu):
    assert sort_categorie(categorie) == attendu

def test_point_b2_signale_une_taxe_fonciere_sans_part_teom_avec_son_geste(semis):
    alerte = _points()['part_teom_non_saisie']

    assert (alerte['nombre'], alerte['montant']) == (1, 60000)
    assert alerte['lien'] == f'/depenses/{B2}/modifier' and alerte['id_depense'] == B2
    assert '600,00' in alerte['message'].replace(' ', ' ') and '227' in alerte['message']
    assert get_synthese_2044(SOC, ANNEE)['part_teom_non_saisie']['nombre'] == 1

def test_point_une_saisie_de_zero_leve_le_point_et_laisse_la_227_inchangee(app_test, semis):
    avant = _trois_vues()
    assert 'part_teom_non_saisie' in _points()

    r = app_test.post(f'/depenses/{B2}/modifier', data=_form(montant='600.00', part_teom='0'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _sql(semis, "SELECT part_teom FROM depenses WHERE id_depense=?", (B2,)) == [(0,)]
    assert 'part_teom_non_saisie' not in _points()
    assert _trois_vues() == avant == (TOTAL_227,) * 3

def test_point_le_champ_vide_ne_leve_pas_le_point_NULL_n_est_pas_zero(app_test, semis):
    r = app_test.post(f'/depenses/{B2}/modifier', data=_form(montant='600.00', part_teom=''))

    assert r.status_code == 302
    assert _sql(semis, "SELECT part_teom FROM depenses WHERE id_depense=?", (B2,)) == [(None,)]
    assert 'part_teom_non_saisie' in _points()

def test_point_zero_en_base_est_une_saisie_et_null_est_un_manque(db_test):

    _semer_societe(db_test)
    _depense(db_test, 'D-ZERO', 'Taxe foncière', 10000, part_teom=0)
    _depense(db_test, 'D-NULL', 'Taxe foncière', 30000, part_teom=None)

    alerte = _points()['part_teom_non_saisie']

    assert (alerte['nombre'], alerte['montant'], alerte['id_depense']) == (1, 30000, 'D-NULL')
    assert alerte['montant'] != 40000

def test_point_plusieurs_avis_menent_a_la_liste_filtree_sur_leur_categorie(db_test):
    _semer_societe(db_test)
    _depense(db_test, 'D-A', 'Taxe foncière', 10000)
    _depense(db_test, 'D-B', 'Taxe foncière', 20000)

    alerte = _points()['part_teom_non_saisie']

    assert (alerte['nombre'], alerte['montant']) == (2, 30000)
    assert alerte['lien'] == f'/depenses?id_societe={SOC}&annee={ANNEE}&categorie=Taxe%20fonci%C3%A8re'

def test_point_aucun_avis_aucun_point(db_test):
    _semer_societe(db_test)

    assert 'part_teom_non_saisie' not in _points()
    assert get_synthese_2044(SOC, ANNEE)['part_teom_non_saisie']['nombre'] == 0

def test_point_la_2072_et_l_attestation_sont_provisoires_et_la_synthese_affiche_le_point(app_test, semis):
    page = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)
    assert 'data-testid="fiscal-2072-provisoire"' in page and 'data-alerte="part_teom_non_saisie"' in page
    assert f'href="/depenses/{B2}/modifier"' in page and 'Saisir la part TEOM' in page
    assert 'TEOM payée, non déductible' in page

    attestation = app_test.get(f'/fiscal/2072/{SOC}/attestation/ASSO-{SOC}?annee={ANNEE}').get_data(as_text=True)
    assert 'data-testid="attestation-provisoire"' in attestation

    synthese = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}').get_data(as_text=True)
    assert 'data-alerte="part_teom_non_saisie"' in synthese and 'TEOM payée, non déductible' in synthese

def test_point_la_2072_n_est_plus_provisoire_pour_ce_motif_une_fois_la_part_saisie(app_test, semis):
    _sql(semis, "UPDATE depenses SET part_teom=0 WHERE id_depense=?", (B2,))
    page = app_test.get(f'/fiscal/2072/{SOC}?annee={ANNEE}').get_data(as_text=True)

    assert 'data-alerte="part_teom_non_saisie"' not in page

def test_preparation_fiscale_expose_le_point_avec_son_geste_et_sa_phrase(semis):
    from db.fiscal_preparation import get_preparation_fiscale
    from services.preparation_fiscale_gestes import geste_donnee_base, phrase_donnee_base

    dossier = get_preparation_fiscale(SOC, ANNEE)
    detail = {d['code']: d for d in dossier['details_manques']}['part_teom_non_saisie']

    assert dossier['statut'] == 'a_verifier' and detail['gravite'] == 'a_verifier'
    g = geste_donnee_base(detail, SOC, ANNEE)
    assert g['url'] == f'/depenses/{B2}/modifier?a_faire=part_teom#part_teom'
    assert g['bouton'] == 'Saisir la part TEOM' and not g['a_faire']
    phrase = phrase_donnee_base(detail, ANNEE).replace(' ', ' ')
    assert '1 taxe foncière sans part TEOM saisie' in phrase and '600,00' in phrase

def test_preparation_fiscale_plusieurs_avis_menent_a_la_liste(db_test):
    from db.fiscal_preparation import get_preparation_fiscale
    from services.preparation_fiscale_gestes import geste_donnee_base
    _semer_societe(db_test)
    _depense(db_test, 'D-A', 'Taxe foncière', 10000)
    _depense(db_test, 'D-B', 'Taxe foncière', 20000)

    detail = {d['code']: d for d in get_preparation_fiscale(SOC, ANNEE)['details_manques']}['part_teom_non_saisie']

    assert detail['nombre'] == 2
    assert geste_donnee_base(detail, SOC, ANNEE)['url'] == (
        f'/depenses?id_societe={SOC}&annee={ANNEE}&categorie=Taxe%20fonci%C3%A8re&a_faire=part_teom')

def test_le_code_a_faire_a_son_bandeau_et_la_page_de_la_depense_met_le_champ_en_evidence(app_test, semis):
    from services.preparation_fiscale_gestes import CODES_A_FAIRE

    assert 'part_teom' in CODES_A_FAIRE
    page = app_test.get(f'/depenses/{B2}/modifier?a_faire=part_teom').get_data(as_text=True)
    assert 'data-a-faire="part_teom"' in page and 'id="part_teom"' in page and 'lue sur l' in page

def test_formulaire_affiche_le_champ_dont_teom(app_test, db_test):
    page = app_test.get('/depenses/ajouter').get_data(as_text=True)

    assert 'name="part_teom"' in page and 'Dont TEOM' in page and 'data-testid="depense-bloc-part-teom"' in page

    assert re.search(r'const rangees227 = \[\s*"Taxe foncière"\s*\];', page.replace('\\u00e8', 'è')), page[-1500:]
    champ = re.search(r'<input id="part_teom"[^>]*>', page).group(0)
    assert 'type="text"' in champ and 'inputmode="decimal"' in champ

def _bloc_teom(page):
    return re.search(r'<div class="col-md-6" id="bloc_part_teom"[^>]*>', page).group(0)

def test_bloc_teom_masque_cote_serveur_pour_une_nouvelle_depense_et_une_categorie_hors_227(app_test, db_test):
    _semer_societe(db_test)
    _depense(db_test, 'D-ASS', 'Assurance', 5000)

    assert 'display:none' in _bloc_teom(app_test.get('/depenses/ajouter').get_data(as_text=True))
    assert 'display:none' in _bloc_teom(app_test.get('/depenses/D-ASS/modifier').get_data(as_text=True))

def test_bloc_teom_visible_cote_serveur_meme_pour_une_categorie_hors_menu_comme_taxe_fonciere_sans_accent(app_test, db_test):
    _semer_societe(db_test)
    _depense(db_test, 'D-SANS-ACCENT', 'Taxe fonciere', 50000)

    page = app_test.get('/depenses/D-SANS-ACCENT/modifier?a_faire=part_teom').get_data(as_text=True)

    assert 'id="part_teom"' in page and 'name="part_teom"' in page
    assert 'display:none' not in _bloc_teom(page)
    assert 'data-a-faire="part_teom"' in page

def test_bloc_teom_visible_pour_taxe_fonciere_du_menu(app_test, db_test):
    _semer_societe(db_test)
    _depense(db_test, 'D-TF', 'Taxe foncière', 50000)

    assert 'display:none' not in _bloc_teom(app_test.get('/depenses/D-TF/modifier').get_data(as_text=True))

def test_le_script_ne_masque_pas_au_chargement_il_ne_reagit_qu_au_changement(app_test, db_test):
    page = app_test.get('/depenses/ajouter').get_data(as_text=True)

    assert "addEventListener('change'" in page and 'majBlocTeom' not in page

def test_reaffichage_d_une_part_refusee_reste_lisible_dans_un_champ_texte(app_test, db_test):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(montant='1000.00', part_teom='1 200,50'))

    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert 'dépasse le montant de la dépense' in page and 'value="1 200,50"' in page
    assert 'display:none' not in _bloc_teom(page)
    assert _sql(db_test, "SELECT COUNT(*) FROM depenses") == [(0,)]

def test_la_saisie_avec_espace_et_virgule_est_acceptee(app_test, db_test):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(montant='2000.00', part_teom='1 200,50'))

    assert r.status_code == 302, r.get_data(as_text=True)[:400]
    assert _sql(db_test, "SELECT part_teom FROM depenses WHERE libelle='Avis TF'") == [(120050,)]

def test_modifier_montant_seul_avec_une_part_conservee_superieure_remet_la_part_a_null_et_le_point_revient(app_test, semis):

    assert 'part_teom_non_saisie' in _points()
    avant = get_synthese_2044(SOC, ANNEE)['part_teom_non_saisie']['nombre']

    r = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='100.00'), follow_redirects=True)

    assert r.status_code == 200
    assert 'part TEOM enregistrée dépassait le nouveau montant' in r.get_data(as_text=True)
    assert _sql(semis, "SELECT montant, part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(10000, None)]
    assert get_synthese_2044(SOC, ANNEE)['part_teom_non_saisie']['nombre'] == avant + 1
    assert _moteur_2044() == 10000 + 60000

def test_modifier_montant_seul_avec_une_part_conservee_egale_au_nouveau_montant_la_garde(app_test, semis):
    r = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='180.00'))

    assert r.status_code == 302
    assert _sql(semis, "SELECT montant, part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(18000, 18000)]

def test_formulaire_ajouter_enregistre_la_part_en_centimes(app_test, db_test):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(montant='1200.00', part_teom='180,00'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _sql(db_test, "SELECT montant, part_teom FROM depenses WHERE libelle='Avis TF'") == [(120000, 18000)]

def test_formulaire_ajouter_champ_vide_ou_absent_donne_null_jamais_zero(app_test, db_test):
    _semer_societe(db_test)

    r1 = app_test.post('/depenses/ajouter', data=_form(libelle='Vide', part_teom=''))
    r2 = app_test.post('/depenses/ajouter', data=_form(libelle='Absent', montant='401.00'))

    assert r1.status_code == r2.status_code == 302
    assert _sql(db_test, "SELECT libelle, part_teom FROM depenses ORDER BY libelle") == [('Absent', None), ('Vide', None)]

def test_b5_formulaire_accepte_la_part_egale_au_montant(app_test, db_test):

    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(montant='400.00', part_teom='400.00'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _sql(db_test, "SELECT part_teom FROM depenses WHERE libelle='Avis TF'") == [(40000,)]
    assert _trois_vues() == (0, 0, 0)

def test_b5_formulaire_refuse_400_01_sur_400_00_sans_ecriture_et_reaffiche_la_saisie(app_test, db_test):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(montant='400.00', part_teom='400.01', libelle='Reste affiché'))

    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert 'dépasse le montant de la dépense' in page and 'Reste affiché' in page
    assert 'value="400.01"' in page
    assert _sql(db_test, "SELECT COUNT(*) FROM depenses") == [(0,)]

@pytest.mark.parametrize('saisie, fragment', [('-0.01', 'négative'), ('abc', 'montant lisible'), ('1 €', 'montant lisible')])
def test_formulaire_refuse_une_part_negative_ou_illisible_sans_ecriture(app_test, db_test, saisie, fragment):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(part_teom=saisie))

    assert r.status_code == 200 and fragment in r.get_data(as_text=True)
    assert _sql(db_test, "SELECT COUNT(*) FROM depenses") == [(0,)]

def test_formulaire_ignore_la_part_pour_une_categorie_hors_227(app_test, db_test):
    _semer_societe(db_test)

    r = app_test.post('/depenses/ajouter', data=_form(categorie='Assurance', part_teom='50.00', libelle='Assurance PNO'))

    assert r.status_code == 302
    assert _sql(db_test, "SELECT part_teom FROM depenses WHERE libelle='Assurance PNO'") == [(None,)]

def test_formulaire_ajouter_depuis_une_ligne_bancaire_enregistre_aussi_la_part(app_test, db_test):
    _semer_societe(db_test)
    _sql(db_test, "INSERT INTO releve_bancaire (id_ligne, id_societe, date_operation, libelle, montant, statut) "
                  "VALUES ('LIG-T', ?, '2026-05-05', 'AVIS TF', -40000, 'A rapprocher')", (SOC,))

    r = app_test.post('/depenses/ajouter', data=_form(id_ligne_bancaire='LIG-T', part_teom='70.00'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _sql(db_test, "SELECT part_teom, rapproche FROM depenses WHERE libelle='Avis TF'") == [(7000, 1)]

def test_modifier_la_part_par_la_route_change_la_227_dans_les_trois_vues(app_test, semis):
    r = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='1200.00', part_teom='200.00'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _trois_vues() == (TOTAL_227 - 2000,) * 3

def test_modifier_refuse_une_part_superieure_au_montant_et_garde_l_ancienne(app_test, semis):
    r = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='1200.00', part_teom='1200.01'))

    assert r.status_code == 200 and 'dépasse le montant de la dépense' in r.get_data(as_text=True)
    assert _sql(semis, "SELECT part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(18000,)]
    assert _trois_vues() == (TOTAL_227,) * 3

def test_modifier_la_part_egale_au_nouveau_montant_est_acceptee(app_test, semis):
    r = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='180.00', part_teom='180.00'))

    assert r.status_code == 302, r.get_data(as_text=True)[:600]
    assert _sql(semis, "SELECT montant, part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(18000, 18000)]

def test_modifier_sans_le_champ_garde_la_part_et_changer_de_categorie_l_efface(app_test, semis):
    r1 = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='1200.00', libelle='Sans le champ'))
    assert r1.status_code == 302
    assert _sql(semis, "SELECT part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(18000,)]

    r2 = app_test.post(f'/depenses/{B1}/modifier', data=_form(montant='1200.00', categorie='Assurance'))
    assert r2.status_code == 302
    assert _sql(semis, "SELECT part_teom FROM depenses WHERE id_depense=?", (B1,)) == [(None,)]

def test_la_page_de_modification_prerempli_la_part_enregistree(app_test, semis):
    page = app_test.get(f'/depenses/{B1}/modifier').get_data(as_text=True)

    assert 'value="180.00"' in page and 'name="part_teom"' in page
    vide = app_test.get(f'/depenses/{B2}/modifier').get_data(as_text=True)
    assert 'id="part_teom"' in vide and 'value="0.00"' not in vide.split('id="part_teom"')[1].split('>')[0]

def test_le_champ_fixe_du_bien_se_lit_hors_teom(app_test, db_test):
    _semer_societe(db_test)

    page = app_test.get(f'/biens/{BIEN}/modifier').get_data(as_text=True)

    assert 'Taxe foncière annuelle, hors TEOM (€)' in page

def test_l_estimation_de_repli_garde_son_statut_d_estimation_et_son_libelle_hors_teom(db_test):
    _semer_societe(db_test)
    _sql(db_test, "UPDATE biens SET taxe_fonciere=70000 WHERE id_bien=?", (BIEN,))

    ir = _soc_v2()
    assert ir['lignes_formulaire']['227'] == 0 and ir['estimations'] == []

    _sql(db_test, "UPDATE societes SET regime_fiscal='LMNP' WHERE id_societe=?", (SOC,))
    soc = _soc_v2()
    assert [(e['label'], e['montant']) for e in soc['estimations'] if e['champ'] == 'taxe_fonciere'] == [
        ('Taxe foncière (hors TEOM)', 70000)]

def test_une_depense_de_taxe_fonciere_remplace_l_estimation_meme_si_la_teom_en_absorbe_tout_le_montant(db_test):
    _semer_societe(db_test)
    _sql(db_test, "UPDATE biens SET taxe_fonciere=70000 WHERE id_bien=?", (BIEN,))
    _depense(db_test, 'DEP-B5', 'Taxe foncière', 40000, part_teom=40000)

    soc = _soc_v2()

    assert soc['lignes_formulaire']['227'] == 0
    assert not [e for e in soc['estimations'] if e['champ'] == 'taxe_fonciere']

def test_export_fiscal_le_libelle_hors_teom_est_desormais_vrai(semis):
    from db.fiscal.export_fiscal import CASES_2044

    assert 'hors TEOM' in CASES_2044['227']
    assert _moteur_v2() == TOTAL_227

def test_migration_inscrite_au_registre_apres_les_precedentes_et_non_tolerante():
    from db.schema import MIGRATIONS_VERSIONNEES
    from db.depenses_teom import MIGRATION_ID
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]

    assert MIGRATION_ID == '20261021_depenses_part_teom' and len(ids) == len(set(ids))
    assert ids.index('20261021_travaux_date_paiement') < ids.index(MIGRATION_ID)
    assert [m for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID][0][2] is False

def test_migration_ajoute_la_colonne_a_null_sans_toucher_aux_donnees_et_se_rejoue(tmp_path):
    from db.depenses_teom import migrer_depenses_part_teom
    conn = sqlite3.connect(str(tmp_path / 'ancienne.db'))
    conn.execute("CREATE TABLE depenses (id_depense TEXT PRIMARY KEY, categorie TEXT, montant INTEGER)")
    conn.execute("INSERT INTO depenses VALUES ('D', 'Taxe foncière', 123456)")

    for _ in range(2):
        migrer_depenses_part_teom(conn)

    assert conn.execute("SELECT id_depense, categorie, montant, part_teom FROM depenses").fetchall() \
        == [('D', 'Taxe foncière', 123456, None)]
    assert [r[1] for r in conn.execute("PRAGMA table_info(depenses)")].count('part_teom') == 1
    conn.close()

def test_une_base_neuve_a_la_colonne_et_la_migration_est_tracee(db_test):
    assert 'part_teom' in [r[1] for r in _sql(db_test, "PRAGMA table_info(depenses)")]
    assert _sql(db_test, "SELECT id FROM schema_migrations WHERE id='20261021_depenses_part_teom'")

def test_une_depense_inseree_sans_la_colonne_a_null(db_test):
    _semer_societe(db_test)
    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien) "
                  "VALUES ('D-ANCIEN', '2026-02-02', 'Taxe foncière', 'Ancien avis', 50000, ?, ?)", (SOC, BIEN))

    assert _sql(db_test, "SELECT part_teom FROM depenses WHERE id_depense='D-ANCIEN'") == [(None,)]
    assert 'part_teom_non_saisie' in _points()

@pytest.mark.parametrize('saisie, montant, attendu', [
    ('', 10000, None), ('   ', 10000, None), (None, 10000, None),
    ('0', 10000, 0), ('0,00', 10000, 0), ('100', 10000, 10000), ('99,99', 10000, 9999), ('180.00', 120000, 18000),
])
def test_valider_part_teom_accepte(saisie, montant, attendu):
    from db.depenses_teom import valider_part_teom
    assert valider_part_teom(saisie, montant) == attendu

@pytest.mark.parametrize('saisie, montant', [('100,01', 10000), ('-1', 10000), ('abc', 10000), ('1 €', 10000), ('0,01', 0)])
def test_valider_part_teom_refuse(saisie, montant):
    from db.depenses_teom import valider_part_teom, PartTeomInvalide
    with pytest.raises(PartTeomInvalide):
        valider_part_teom(saisie, montant)
