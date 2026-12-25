"""Documentation retirée de la version publique."""
import re
import sqlite3
from pathlib import Path

import pytest

from db.formes_juridiques import (
    A_CONFIRMER, INDIVISION, PERSONNE_PHYSIQUE, SOCIETE_CIVILE, entite_depose_2072, nature_fiscale_entite,
)
from db.fiscal import get_synthese_2072
from db.fiscal.copro_n1 import get_reintegration_copro
from db.fiscal.moteur_ir import calculer_ir

ANNEE = 2025

ENTITES = [
    ('E1', 'SCI', 'Alpha', SOCIETE_CIVILE),
    ('E2', 'SCI familiale', 'Beta', SOCIETE_CIVILE),
    ('E3', 'Nom propre', 'Nom Exemple ex-SCI', PERSONNE_PHYSIQUE),
    ('E4', 'NOM PROPRE  ', 'Gamma', PERSONNE_PHYSIQUE),
    ('E5', 'Indivision', 'Delta', INDIVISION),
    ('E6', '', 'SCI Epsilon', A_CONFIRMER),
    ('E7', 'S.C.I.', 'Zeta', SOCIETE_CIVILE),
]
SOCIETES = {'E1', 'E2', 'E6', 'E7'}
PERSONNES = {'E3', 'E4', 'E5'}

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

@pytest.fixture
def semis(db_test):
    """Documentation retirée de la version publique."""
    _sql(db_test, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    for id_soc, forme, nom, _nature in ENTITES:
        _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive, siren) "
                      "VALUES (?, ?, 'IR', ?, 0, '123456789')", (id_soc, nom, forme))
        _sql(db_test, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
                      "surface_m2, statut_bien, archive, type_lot, regime_location, usage_bien) "
                      "VALUES (?, ?, ?, 50000, 0, 40.0, 'Loué', 0, 'Appartement', 'Vide', 'habitation_nu')",
             ('B-' + id_soc, id_soc, 'Adresse ' + id_soc))
        _sql(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                      "statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, '2024-01-01', 'Actif', 50000, 0)",
             ('L-' + id_soc, 'Locataire ' + id_soc, 'B-' + id_soc))
        _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                      "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, "
                      "archive) VALUES (?, '2025-03', ?, 50000, 0, 50000, 50000, '2025-03-10', 'Soldé', 0)",
             ('FLX-' + id_soc, 'L-' + id_soc))
    _sql(db_test, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                  "VALUES ('ASSO-E1', 'E1', 'A. Test', 100.0, 'Actif', '1111111111111')")
    _sql(db_test, "UPDATE associes SET nb_parts = 100 WHERE id_associe = 'ASSO-E1'")
    _sql(db_test, "UPDATE societes SET nb_parts_total = 100 WHERE id_societe = 'E1'")
    return db_test

def _get(app, url):
    return app.get(url, follow_redirects=False)

def _html(rep):
    return rep.get_data(as_text=True)

@pytest.mark.parametrize('id_soc, forme, nom, attendu', ENTITES, ids=[e[0] for e in ENTITES])
def test_v6_nature_lue_sur_la_forme_seule_normalisee_sans_points(id_soc, forme, nom, attendu):
    """Documentation retirée de la version publique."""
    assert nature_fiscale_entite(forme) == attendu

def test_v6_le_lecteur_ne_connait_que_la_forme_et_distingue_les_quatre_natures():
    assert nature_fiscale_entite('Société civile immobilière') == SOCIETE_CIVILE
    assert nature_fiscale_entite('SCI de famille') == SOCIETE_CIVILE
    assert nature_fiscale_entite('Personne physique') == PERSONNE_PHYSIQUE
    assert nature_fiscale_entite(None) == A_CONFIRMER
    assert nature_fiscale_entite('SARL') == A_CONFIRMER and nature_fiscale_entite('Autre') == A_CONFIRMER
    assert entite_depose_2072('IR', 'SCI') and entite_depose_2072(' IR ', '')
    assert not entite_depose_2072('IR', 'Nom propre') and not entite_depose_2072('IR', 'Indivision')
    assert not entite_depose_2072('IS', 'SCI') and not entite_depose_2072('LMNP', '')

@pytest.mark.parametrize('id_soc', [e[0] for e in ENTITES])
def test_v1_carte_2072_pour_une_societe_carte_complements_pour_une_personne_physique(app_test, semis, id_soc):
    rep = _get(app_test, f'/fiscal?societe={id_soc}&annee={ANNEE}')
    assert rep.status_code == 200
    html = _html(rep)
    if id_soc in SOCIETES:
        assert 'data-testid="carte-2072"' in html and 'data-testid="carte-2044-complements"' not in html
    else:
        assert 'data-testid="carte-2044-complements"' in html and 'data-testid="carte-2072"' not in html
        assert 'déclare ses revenus fonciers sur la 2044' in html and 'Compléments 2044' in html

def test_v2_la_liste_2072_ne_contient_que_les_societes(app_test, semis):
    html = _html(_get(app_test, f'/fiscal/2072?annee={ANNEE}'))
    for id_soc in SOCIETES:
        assert f'<small class="text-muted">{id_soc}</small>' in html, id_soc
    for id_soc in PERSONNES:
        assert f'<small class="text-muted">{id_soc}</small>' not in html, id_soc

def test_v3_la_reintegration_230_d_une_indivision_s_ecrit(app_test, semis):
    avant = _sql(semis, "SELECT COUNT(*) FROM reintegrations_provisions_copro WHERE id_societe='E5' AND archive=0")[0][0]
    assert get_reintegration_copro('E5', ANNEE) == 0 and avant == 0
    rep = app_test.post('/fiscal/2072/E5/reintegration',
                        data={'annee': str(ANNEE), 'confirmer': '1', 'montant': '123,45'}, follow_redirects=False)
    assert rep.status_code == 302
    apres = _sql(semis, "SELECT COUNT(*) FROM reintegrations_provisions_copro WHERE id_societe='E5' AND archive=0")[0][0]
    assert apres == 1
    assert calculer_ir('E5', ANNEE)['lignes']['230'] == 12345

def test_v3_bis_un_constat_225_d_une_personne_physique_s_ecrit(app_test, semis):
    """Documentation retirée de la version publique."""
    assert calculer_ir('E3', ANNEE)['lignes']['225'] == 0
    rep = app_test.post('/fiscal/2072/E3/constats-225',
                        data={'annee': str(ANNEE), 'motif': 'vacance', 'id_bien': 'B-E3', 'montant': '50,00',
                              'notes': '', 'date_evenement': ''}, follow_redirects=False)
    assert rep.status_code == 302 and '/fiscal/2072/E3' in rep.headers['Location']
    assert calculer_ir('E3', ANNEE)['lignes']['225'] == 5000

def test_v4_attestation_refusee_a_une_personne_physique_accordee_a_une_societe(app_test, semis):
    rep = _get(app_test, f'/fiscal/2072/E3/attestation/ASSO-E3?annee={ANNEE}')
    assert rep.status_code == 302 and rep.headers['Location'].endswith('/fiscal')
    with app_test.session_transaction() as s:
        flashes = s.get('_flashes') or []
    assert any(cat == 'warning' and 'non applicable' in msg for cat, msg in flashes)
    rep1 = _get(app_test, f'/fiscal/2072/E1/attestation/ASSO-E1?annee={ANNEE}')
    assert rep1.status_code == 200

def test_v5_les_routes_fiscales_lisent_la_forme_par_le_lecteur_unique():
    source = (Path(__file__).resolve().parent.parent / 'routes' / 'fiscal.py').read_text(encoding='utf-8')
    assert "'sci' in" not in source and '_texte_soc' not in source
    lectures = [ligne for ligne in source.splitlines()
                if 'forme_juridique' in ligne and 'import' not in ligne and not ligne.lstrip().startswith('#')]
    assert lectures
    for ligne in lectures:
        assert 'nature_fiscale_entite(' in ligne or 'entite_depose_2072(' in ligne, ligne
    assert source.count('nature_fiscale_entite(') + source.count('entite_depose_2072(') >= 5

def test_v7_la_consolidee_n_offre_pas_la_2072_a_une_personne_physique(app_test, semis):
    html = _html(_get(app_test, f'/fiscal/consolidee?annee={ANNEE}'))
    for id_soc in SOCIETES:
        assert f'data-testid="bouton-2072-{id_soc}"' in html, id_soc
    for id_soc in PERSONNES:
        assert f'data-testid="bouton-2072-{id_soc}"' not in html, id_soc
        assert f'data-testid="bouton-complements-2044-{id_soc}"' in html, id_soc

def test_v8_le_geste_du_point_copro_n1_d_une_indivision_aboutit_sur_la_page_complements(app_test, semis):
    points = calculer_ir('E5', ANNEE)['temoins']['alertes_provisoires']
    point = next(p for p in points if p['code'] == 'copro_n1_inconnue')
    rep = _get(app_test, point['lien'])
    assert rep.status_code == 200
    assert 'Compléments de la 2044' in _html(rep)

_CADRES_2072 = ('fiscal-2072-cadre-iv', 'fiscal-2072-identification-left-table-responsive',
                'fiscal-2072-resultat-table-responsive', 'fiscal-2072-repartition-table-responsive')

def test_v9_la_page_d_une_personne_physique_ne_montre_que_les_deux_cartes_225_et_230(app_test, semis):
    rep = _get(app_test, f'/fiscal/2072/E3?annee={ANNEE}')
    assert rep.status_code == 200
    html = _html(rep)
    assert 'Compléments de la 2044' in html and 'Déclaration 2072 — SCI' not in html
    assert 'data-testid="fiscal-2072-reintegration-form"' in html
    assert 'data-testid="fiscal-2072-constats-225"' in html
    for cadre in _CADRES_2072:
        assert f'data-testid="{cadre}"' not in html, cadre
    assert 'data-testid="fiscal-2072-corriger-repartition"' not in html and '/attestation/' not in html
    html1 = _html(_get(app_test, f'/fiscal/2072/E1?annee={ANNEE}'))
    assert 'Déclaration 2072' in html1
    for cadre in _CADRES_2072[1:]:
        assert f'data-testid="{cadre}"' in html1, cadre

def test_v10_forme_vide_rend_la_2072_provisoire_par_une_cle_separee(app_test, semis):
    from db.fiscal.refs_2072 import enregistrer_reintegration_copro

    enregistrer_reintegration_copro('E1', ANNEE, 0)
    enregistrer_reintegration_copro('E6', ANNEE, 0)
    html6 = _html(_get(app_test, f'/fiscal/2072/E6?annee={ANNEE}'))
    assert 'data-testid="fiscal-2072-point-forme"' in html6 and 'data-testid="fiscal-2072-provisoire"' in html6
    assert 'Forme juridique à renseigner' in html6
    codes = [p['code'] for p in get_synthese_2072('E6', ANNEE)['alertes_provisoires']]
    assert 'forme_juridique_a_confirmer' not in codes
    assert get_synthese_2072('E6', ANNEE)['point_forme']['code'] == 'forme_juridique_a_confirmer'
    assert get_synthese_2072('E6', ANNEE)['point_forme']['lien'] == '/societes/E6/modifier'
    html1 = _html(_get(app_test, f'/fiscal/2072/E1?annee={ANNEE}'))
    assert 'data-testid="fiscal-2072-point-forme"' not in html1
    assert 'data-testid="fiscal-2072-provisoire"' not in html1
    assert get_synthese_2072('E1', ANNEE)['point_forme'] is None

def test_v10_bis_le_point_de_forme_rend_aussi_l_attestation_provisoire(app_test, semis):
    from db.fiscal.refs_2072 import enregistrer_reintegration_copro
    _sql(semis, "INSERT INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, numero_fiscal) "
                "VALUES ('ASSO-E6', 'E6', 'B. Test', 100.0, 'Actif', '2222222222222')")

    enregistrer_reintegration_copro('E1', ANNEE, 0)
    enregistrer_reintegration_copro('E6', ANNEE, 0)
    html6 = _html(_get(app_test, f'/fiscal/2072/E6/attestation/ASSO-E6?annee={ANNEE}'))
    assert 'data-testid="attestation-provisoire"' in html6
    html1 = _html(_get(app_test, f'/fiscal/2072/E1/attestation/ASSO-E1?annee={ANNEE}'))
    assert 'data-testid="attestation-provisoire"' not in html1

def _conseil(app, id_soc):
    """Documentation retirée de la version publique."""
    html = _html(_get(app, f'/fiscal?societe={id_soc}&annee={ANNEE}'))
    return html

def test_v11_conseil_micro_foncier_e3_compare_e1_et_e6_reel_obligatoire(app_test, semis, monkeypatch):
    import routes.fiscal as rf
    captures = {}
    reel = rf.render_template

    def espion(nom, **contexte):
        if nom == 'fiscal_synthese.html':
            captures[contexte['id_societe']] = contexte['regime_info']
        return reel(nom, **contexte)

    monkeypatch.setattr(rf, 'render_template', espion)
    for id_soc in ('E1', 'E3', 'E6'):
        assert _get(app_test, f'/fiscal?societe={id_soc}&annee={ANNEE}').status_code == 200
    assert captures['E3']['imposable_micro'] == 35000
    assert captures['E3']['regime_obligatoire'] == ''
    assert captures['E1']['regime_obligatoire'] == 'réel' and captures['E1']['message'].startswith("SCI à l'IR")
    assert captures['E6']['regime_obligatoire'] == 'réel'
    assert captures['E6']['message'].startswith('Forme juridique à renseigner')
    assert captures['E1']['imposable_micro'] == 0 and captures['E6']['imposable_micro'] == 0
