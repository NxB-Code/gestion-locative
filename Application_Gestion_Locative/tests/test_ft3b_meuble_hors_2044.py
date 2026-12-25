"""Documentation retirée de la version publique."""
import hashlib
import io
import re
import sqlite3

import pytest

from db.biens_prets_gratuits import enregistrer_pret
from db.fiscal import generer_export_fiscal, get_synthese_2044
from db.fiscal.moteur_ir import LIGNES_PAR_BIEN, calculer_ir

ANNEE = 2025
SOC = 'P1'
CASES = ('211', '215', '222', '227', '250', '240', '261')

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _societe(db, id_soc=SOC, forme='Nom propre', regime='IR'):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive, siren) "
             "VALUES (?, ?, ?, ?, 0, '123456789')", (id_soc, 'Entité ' + id_soc, regime, forme))

def _bien(db, id_bien, id_soc, regime_location, usage='habitation_nu', archive=0, type_lot='Appartement'):
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
             "statut_bien, archive, type_lot, regime_location, usage_bien) VALUES (?, ?, ?, 50000, 0, 40.0, 'Loué', ?, "
             "?, ?, ?)", (id_bien, id_soc, 'Adresse ' + id_bien, archive, type_lot, regime_location, usage))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "statut_locataire, loyer_hc_bail, archive) VALUES (?, ?, ?, '2024-01-01', 'Actif', 50000, 0)",
         ('L-' + id_bien, 'Locataire ' + id_bien, id_bien))

def _loyers(db, id_bien, mois, loyer):
    for m in mois:
        _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                 "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                 "VALUES (?, ?, ?, ?, 0, ?, ?, ?, 'Soldé', 0)",
             (f'FLX-{id_bien}-{m:02d}', f'{ANNEE}-{m:02d}', 'L-' + id_bien, loyer, loyer, loyer, f'{ANNEE}-{m:02d}-10'))

def _depense(db, id_dep, categorie, montant, id_soc, id_bien=None, part_teom=None):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, 0, 0, ?)",
         (id_dep, f'{ANNEE}-10-15', categorie, montant, id_soc, id_bien, part_teom))

def _emprunt(db, id_soc, id_bien, interets):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    try:
        id_emprunt = conn.execute(
            "INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) VALUES (?, ?, 'Prêt test', 10000000)",
            (id_soc, id_bien)).lastrowid
        conn.execute("INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, assurance, "
                     "restant_du) VALUES (?, ?, 10000000, ?, 0, 0)", (id_emprunt, f'{ANNEE}-06-15', interets))
        conn.commit()
    finally:
        conn.close()

def _semer_b1(db, id_soc=SOC, forme='Nom propre'):
    """Documentation retirée de la version publique."""
    _societe(db, id_soc, forme)
    n1, m1, b1 = (f'{id_soc}-N1', f'{id_soc}-M1', f'{id_soc}-B1')
    _bien(db, n1, id_soc, 'Vide', usage='habitation_meuble')
    _loyers(db, n1, range(1, 13), 65000)
    _depense(db, f'D-{n1}', 'Taxe foncière', 91000, id_soc, n1, part_teom=0)
    _bien(db, m1, id_soc, 'Meublé', usage='habitation_nu')
    _loyers(db, m1, range(6, 13), 50000)
    _depense(db, f'D-{m1}', 'Taxe foncière', 52000, id_soc, m1, part_teom=0)
    _emprunt(db, id_soc, m1, 30000)
    _bien(db, b1, id_soc, 'Mobilité', usage='habitation_nu')
    _loyers(db, b1, [3], 40000)
    return n1, m1, b1

@pytest.fixture
def s_b1(db_test):
    _semer_b1(db_test)
    return db_test

def _points(calcul, code):
    return [p for p in calcul['temoins']['alertes_provisoires'] if p['code'] == code]

def test_v1_le_meuble_sort_de_la_211_et_le_flux_nu_est_lu(s_b1):
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['lignes']['211'] == 780000
    assert calcul['par_bien']['P1-N1']['211'] == 780000
    assert calcul['par_bien']['P1-M1']['211'] == 0 and calcul['par_bien']['P1-B1']['211'] == 0

def test_v2_toutes_les_cases_dont_la_215_et_la_261(s_b1):
    """Documentation retirée de la version publique."""
    calcul = calculer_ir(SOC, ANNEE)
    lignes = calcul['lignes']
    assert lignes['211'] == 780000 and lignes['215'] == 780000
    assert lignes['222'] == 2000 and lignes['227'] == 91000 and lignes['250'] == 0
    assert lignes['240'] == 93000 and lignes['261'] == 687000
    assert calcul['temoins']['nb_locaux'] == 1 and calcul['temoins']['loyers_bruts'] == 780000
    assert calcul['temoins']['interets_detail']['depenses'] == 0

def test_v3_la_source_est_le_regime_de_location_pas_l_usage(db_test):
    n1, m1, _b1 = _semer_b1(db_test)
    usages = dict(_sql(db_test, "SELECT id_bien, usage_bien FROM biens WHERE id_societe = ?", (SOC,)))
    assert usages[m1] == 'habitation_nu' and usages[n1] == 'habitation_meuble'
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['par_bien'][m1]['211'] == 0 and calcul['par_bien'][n1]['211'] == 780000
    assert sorted(t['id_bien'] for t in calcul['temoins']['biens_meubles_hors_2044']) == sorted([m1, f'{SOC}-B1'])

def test_v4_un_point_par_bien_meuble_avec_son_montant(s_b1):
    calcul = calculer_ir(SOC, ANNEE)
    points = {p['lien']: p for p in _points(calcul, 'bien_meuble_hors_2044')}
    assert len(points) == 2
    m1 = points['/biens/P1-M1/modifier']
    b1 = points['/biens/P1-B1/modifier']
    assert m1['montant'] == 434000
    assert b1['montant'] == 42000
    assert 'art. 35 CGI' in m1['message'] and 'Micro-BIC ou réel' in m1['message'] and 'Adresse P1-M1' in m1['message']
    assert '3 500,00' in m1['message'] and '840,00' in m1['message']
    temoin = {t['id_bien']: t for t in calcul['temoins']['biens_meubles_hors_2044']}
    assert temoin['P1-M1']['total'] == 434000 and temoin['P1-B1']['total'] == 42000
    assert temoin['P1-M1']['regime_location'] == 'Meublé' and temoin['P1-M1']['cases']['250'] == 30000
    assert temoin['P1-M1']['dont_depenses'] == 52000

@pytest.mark.parametrize('forme', ['SCI', ''], ids=['sci', 'forme-vide'])
def test_v5_une_societe_ne_retire_rien_et_leve_le_point_is(db_test, forme):
    _semer_b1(db_test, 'S1', forme)
    calcul = calculer_ir('S1', ANNEE)
    assert calcul['lignes']['211'] == 1170000 and calcul['lignes']['222'] == 6000 and calcul['lignes']['261'] == 991000
    assert calcul['temoins']['biens_meubles_hors_2044'] == []
    assert _points(calcul, 'bien_meuble_hors_2044') == []
    point, = _points(calcul, 'sci_ir_bien_meuble')
    assert "art. 206-2 CGI" in point['message'] and 'comptable' in point['message']

def test_v5_bis_une_indivision_est_traitee_comme_une_personne_physique(db_test):
    _semer_b1(db_test, 'I1', 'Indivision')
    calcul = calculer_ir('I1', ANNEE)
    assert calcul['lignes']['211'] == 780000 and calcul['lignes']['261'] == 687000
    assert _points(calcul, 'sci_ir_bien_meuble') == []

def _identite(calcul):
    non_nuls = 0
    for case in LIGNES_PAR_BIEN:
        somme = sum(entree[case] for entree in calcul['par_bien'].values())
        assert somme == calcul['lignes'][case], case
        non_nuls += bool(somme)
    return non_nuls

def test_v6_identite_sur_s_b1(s_b1):
    assert _identite(calculer_ir(SOC, ANNEE)) >= 3

def test_v6_identite_sur_s_b5_et_s_b6(db_test):
    _semer_b1(db_test)
    _semer_b5(db_test)
    _semer_b6(db_test)
    assert _identite(calculer_ir(SOC, ANNEE)) >= 3

def test_v12_le_regime_vide_reste_dans_la_2044_avec_son_point(db_test):
    _semer_b1(db_test)
    _bien(db_test, 'P1-X1', SOC, '')
    _loyers(db_test, 'P1-X1', [4], 10000)
    calcul = calculer_ir(SOC, ANNEE)
    lignes = calcul['lignes']
    assert lignes['211'] == 790000 and lignes['215'] == 790000 and lignes['222'] == 4000
    assert lignes['240'] == 95000 and lignes['261'] == 695000
    point, = _points(calcul, 'regime_location_a_renseigner')
    assert point['lien'] == '/biens/P1-X1/modifier' and point['nombre'] == 1

def test_v13_les_charges_sans_bien_restent_avec_un_point_chiffre(db_test):
    _semer_b1(db_test)
    _depense(db_test, 'D-ASSUR', 'Assurance', 12000, SOC, None)
    calcul = calculer_ir(SOC, ANNEE)
    lignes = calcul['lignes']
    assert lignes['223'] == 12000 and lignes['240'] == 105000 and lignes['261'] == 675000
    point, = _points(calcul, 'charges_communes_a_ventiler')
    assert point['montant'] == 12000 and '120,00' in point['message'] and 'part du meublé à préciser' in point['message']

def test_v13_bis_pas_de_point_de_charges_communes_sans_meuble_retire(db_test):
    _societe(db_test)
    _bien(db_test, 'P1-N1', SOC, 'Vide')
    _loyers(db_test, 'P1-N1', [1], 65000)
    _depense(db_test, 'D-ASSUR', 'Assurance', 12000, SOC, None)
    assert _points(calculer_ir(SOC, ANNEE), 'charges_communes_a_ventiler') == []

def _semer_b5(db):
    _bien(db, 'P1-M2', SOC, 'Meublé', usage='habitation_nu')
    _depense(db, 'D-P1-M2', 'Taxe foncière', 60000, SOC, 'P1-M2', part_teom=0)
    conn = sqlite3.connect(db)
    try:
        enregistrer_pret(conn, 'P1-M2', '2018-01-01', '', 'X.', None)
        conn.commit()
    finally:
        conn.close()

def test_v10_un_meuble_prete_toute_l_annee_n_est_pas_soustrait_deux_fois(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    _semer_b5(db_test)
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['lignes']['227'] == 91000
    assert [t['id_bien'] for t in calcul['temoins']['biens_pretes_gratuitement']] == []
    points_m2 = [p for p in _points(calcul, 'bien_meuble_hors_2044') if p['lien'].endswith('/P1-M2/modifier')]
    assert len(points_m2) == 1 and points_m2[0]['montant'] == 60000
    assert 'P1-M2' in [t['id_bien'] for t in calcul['temoins']['biens_meubles_hors_2044']]
    assert not calcul['par_bien']['P1-M2'].get('pret_gratuit')
    assert not [p for p in calcul['temoins']['alertes_provisoires'] if p['code'] in (
        'pret_gratuit_partiel', 'loyer_sur_bien_prete', 'local_prete_valeur_locative', 'charges_societe_a_affecter')]

def _semer_b6(db):
    _bien(db, 'P1-M3', SOC, 'Meublé', usage='habitation_nu')
    _sql(db, "UPDATE biens SET gestion_deleguee = 1 WHERE id_bien = 'P1-M3'")
    _sql(db, "INSERT INTO versements_gestionnaire (id_versement, id_bien, date_versement, periode_debut, periode_fin, "
             "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu, gestionnaire_nom, "
             "date_import, id_locataire, id_gestionnaire) VALUES ('V-M3', 'P1-M3', ?, ?, ?, 100000, 8000, 0, 92000, "
             "'Agence Test', '2026-01-01T10:00:00', NULL, NULL)", (f'{ANNEE}-06-05', f'{ANNEE}-05', f'{ANNEE}-05'))

def test_v11_les_versements_d_un_gestionnaire_sur_un_meuble_sortent_aussi(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    _semer_b6(db_test)
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['lignes']['211'] == 780000 and calcul['lignes']['221'] == 0 and calcul['lignes']['222'] == 2000
    assert calcul['temoins']['gestion_deleguee']['nb_versements'] == 1
    m3 = next(t for t in calcul['temoins']['biens_meubles_hors_2044'] if t['id_bien'] == 'P1-M3')
    assert m3['cases']['211'] == 100000 and m3['cases']['221'] == 8000 and m3['cases']['222'] == 2000
    assert m3['dont_depenses'] == 0

def test_v8_la_2044_l_export_et_la_consolidee_donnent_les_memes_chiffres(app_test, s_b1):
    _sql(s_b1, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    s2044 = get_synthese_2044(SOC, ANNEE)
    assert s2044['lignes']['211']['montant'] == 780000 and s2044['lignes']['261']['montant'] == 687000
    export = generer_export_fiscal(ANNEE, SOC)
    assert export['cases']['211']['valeur'] == 780000 and export['cases']['261']['valeur'] == 687000
    rep = app_test.get(f'/fiscal/export/{SOC}?annee={ANNEE}')
    assert rep.status_code == 200
    import openpyxl
    feuille = openpyxl.load_workbook(io.BytesIO(rep.data)).active
    lignes = {str(l[0]): l[2] for l in feuille.iter_rows(min_row=3, values_only=True) if l[0]}
    assert lignes['211'] == 7800.0 and lignes['215'] == 7800.0
    from routes.fiscal import _agreger_syntheses_par_societe
    with app_test.application.test_request_context():
        agrege = _agreger_syntheses_par_societe(ANNEE)
    ligne = next(l for l in agrege['societes'] if l['id_societe'] == SOC)
    assert ligne['totaux']['loyers_bruts'] == 780000 and ligne['totaux']['revenu_net'] == 687000

def test_v9_le_conseil_micro_foncier_lit_la_211_apres_retrait(app_test, s_b1, monkeypatch):
    _sql(s_b1, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    import routes.fiscal as rf
    capture = {}
    reel = rf.render_template

    def espion(nom, **contexte):
        if nom == 'fiscal_synthese.html':
            capture.update(regime_info=contexte['regime_info'], s2044=contexte['synthese_2044'])
        return reel(nom, **contexte)

    monkeypatch.setattr(rf, 'render_template', espion)
    assert app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}').status_code == 200
    assert capture['s2044']['revenu_net'] == 687000
    assert capture['regime_info']['imposable_micro'] == 546000
    assert capture['regime_info']['imposable_reel'] == 687000
    assert capture['regime_info']['regime_optimal'] == 'micro-foncier'

def _empreinte(db):
    contenu = []
    for table in ('biens', 'flux_financiers', 'depenses', 'biens_prets_gratuits'):
        lignes = _sql(db, f"SELECT * FROM {table} ORDER BY rowid")
        contenu.append((table, len(lignes), hashlib.sha256(repr(lignes).encode()).hexdigest()))
    return contenu

def test_v14_le_calcul_n_ecrit_rien(db_test):
    _semer_b1(db_test)
    _semer_b5(db_test)
    avant = _empreinte(db_test)
    assert all(nb > 0 for _t, nb, _h in avant)
    assert calculer_ir(SOC, ANNEE)['lignes']['211'] == 780000
    assert _empreinte(db_test) == avant
    assert _sql(db_test, "SELECT regime_location FROM biens WHERE id_bien = 'P1-M1'") == [('Meublé',)]

def test_un_meuble_sans_aucun_montant_ne_leve_aucun_point(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'P1-N1', SOC, 'Vide')
    _loyers(db_test, 'P1-N1', [1], 65000)
    _bien(db_test, 'P1-M9', SOC, 'Meublé')
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['temoins']['biens_meubles_hors_2044'] == [] and _points(calcul, 'bien_meuble_hors_2044') == []
    assert calcul['lignes']['211'] == 65000

def test_la_teom_non_saisie_d_un_meuble_retire_ne_leve_pas_de_point(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'P1-N1', SOC, 'Vide')
    _loyers(db_test, 'P1-N1', [1], 65000)
    _bien(db_test, 'P1-M1', SOC, 'Meublé')
    _loyers(db_test, 'P1-M1', [2], 50000)
    _depense(db_test, 'D-TF-M1', 'Taxe foncière', 52000, SOC, 'P1-M1', part_teom=None)
    assert _points(calculer_ir(SOC, ANNEE), 'part_teom_non_saisie') == []
    _depense(db_test, 'D-TF-N1', 'Taxe foncière', 91000, SOC, 'P1-N1', part_teom=None)
    point, = _points(calculer_ir(SOC, ANNEE), 'part_teom_non_saisie')
    assert point['montant'] == 91000

def test_une_societe_avec_un_meuble_archive_et_vide_ne_leve_pas_le_point_is(db_test):
    _societe(db_test, 'S9', 'SCI')
    _bien(db_test, 'S9-N1', 'S9', 'Vide')
    _loyers(db_test, 'S9-N1', [1], 65000)
    _bien(db_test, 'S9-M1', 'S9', 'Meublé', archive=1)
    assert _points(calculer_ir('S9', ANNEE), 'sci_ir_bien_meuble') == []
    _sql(db_test, "UPDATE biens SET archive = 0 WHERE id_bien = 'S9-M1'")
    assert len(_points(calculer_ir('S9', ANNEE), 'sci_ir_bien_meuble')) == 1

def test_r8_le_detail_des_interets_et_les_provisions_suivent_le_retrait(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    _sql(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                  "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
                  "VALUES ('FLX-PR-M1', ?, 'L-P1-M1', 50000, 5000, 55000, 55000, ?, 'Soldé', 0)",
         (f'{ANNEE}-02', f'{ANNEE}-02-10'))
    _sql(db_test, "UPDATE flux_financiers SET charges_appelees = 3000, total_appele = 68000, total_encaisse_reel = 68000 "
                  "WHERE id_transaction = 'FLX-P1-N1-03'")
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['par_bien']['P1-N1']['provisions'] == 3000
    assert calcul['par_bien']['P1-M1']['provisions'] == 0
    assert calcul['lignes']['211'] == 780000
    detail = calcul['temoins']['interets_detail']
    assert detail['tableau_interets'] == 0 and detail['tableau_assurance'] == 0

def test_r8_un_bien_archive_au_regime_vide_ne_leve_pas_le_point(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, 'P1-N1', SOC, 'Vide')
    _loyers(db_test, 'P1-N1', [1], 65000)
    _bien(db_test, 'P1-X9', SOC, '', archive=1)
    assert _points(calculer_ir(SOC, ANNEE), 'regime_location_a_renseigner') == []
    _sql(db_test, "UPDATE biens SET archive = 0 WHERE id_bien = 'P1-X9'")
    assert len(_points(calculer_ir(SOC, ANNEE), 'regime_location_a_renseigner')) == 1

def test_r8_dont_depenses_d_un_meuble_exclut_les_travaux_payes(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    _sql(db_test, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
                  "deductible, archive, date_paiement, amortissable) VALUES ('T-M1', 'P1-M1', ?, ?, 'Chantier', 70000, "
                  "'Terminé', 1, 0, ?, 0)", (f'{ANNEE}-08-01', f'{ANNEE}-08-20', f'{ANNEE}-08-20'))
    calcul = calculer_ir(SOC, ANNEE)
    m1 = next(t for t in calcul['temoins']['biens_meubles_hors_2044'] if t['id_bien'] == 'P1-M1')
    assert m1['cases']['224'] == 70000 and m1['total'] == 434000 + 70000
    assert m1['dont_depenses'] == 52000
    assert calcul['lignes']['224'] == 0

def test_l_export_dit_le_meuble_retire_et_ne_parle_pas_d_associes_a_une_personne_physique(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    alertes = generer_export_fiscal(ANNEE, SOC)['alertes']
    textes = ' | '.join(alertes)
    assert textes.count('location meublée, hors 2044 (art. 35 CGI)') == 2
    assert 'Adresse P1-M1' in textes and 'Adresse P1-B1' in textes
    assert 'associé' not in textes.lower()

def test_l_export_d_une_societe_dit_le_point_is_et_garde_les_alertes_de_repartition(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test, 'S1', 'SCI')
    _semer_b1(db_test, 'F1', '')
    for id_soc in ('S1', 'F1'):
        textes = ' | '.join(generer_export_fiscal(ANNEE, id_soc)['alertes'])
        assert "art. 206-2 CGI" in textes, id_soc
        assert 'associé' in textes.lower(), id_soc
        assert 'hors 2044' not in textes, id_soc

def test_l_export_relaie_les_points_regime_vide_et_charges_communes(db_test):
    _semer_b1(db_test)
    _bien(db_test, 'P1-X1', SOC, '')
    _loyers(db_test, 'P1-X1', [4], 10000)
    _depense(db_test, 'D-ASSUR', 'Assurance', 12000, SOC, None)
    textes = ' | '.join(generer_export_fiscal(ANNEE, SOC)['alertes'])
    assert 'sans régime de location' in textes
    assert 'de charges sans bien : part du meublé à préciser' in textes

def test_le_detail_par_bien_marque_le_meuble_retire(app_test, s_b1):
    """Documentation retirée de la version publique."""
    _sql(s_b1, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    html = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}').get_data(as_text=True)
    assert html.count('data-testid="fiscal-synthese-badge-meuble"') == 2
    assert 'fiscal-synthese-badge-prete' not in html
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['par_bien']['P1-M1']['meuble_hors_2044'] is True
    assert 'meuble_hors_2044' not in calcul['par_bien']['P1-N1']

def test_le_point_copro_n1_d_une_personne_physique_ne_parle_pas_de_2072(db_test):
    """Documentation retirée de la version publique."""
    _semer_b1(db_test)
    _semer_b1(db_test, 'I1', 'Indivision')
    _semer_b1(db_test, 'S1', 'SCI')
    for id_soc, attendu in ((SOC, 'La ligne 230 de la 2044 vaut 0'), ('I1', 'La ligne 230 de la 2044 vaut 0'),
                            ('S1', 'La ligne 14 de la 2072 (230 de la 2044) vaut 0')):
        point, = _points(calculer_ir(id_soc, ANNEE), 'copro_n1_inconnue')
        assert attendu in point['message'], id_soc
        assert ('2072' in point['message']) == (id_soc == 'S1'), id_soc

def test_l_ancien_type_de_lot_meuble_est_reconnu(db_test):
    _societe(db_test)
    _bien(db_test, 'P1-N1', SOC, 'Vide')
    _loyers(db_test, 'P1-N1', [1], 65000)
    _bien(db_test, 'P1-A1', SOC, 'Vide', type_lot='Meublé')
    _loyers(db_test, 'P1-A1', [2], 30000)
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['lignes']['211'] == 65000
    assert _points(calcul, 'regime_location_a_renseigner') == []
