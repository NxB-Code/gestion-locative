"""Documentation retirée de la version publique."""
import ast
import os
import subprocess
import sys
import sqlite3
from pathlib import Path

import pytest

from db.fiscal import (
    calculer_repartition_resultat, generer_export_fiscal, get_synthese_2044, get_synthese_2072,
    get_synthese_fiscale_v2,
)
from db.fiscal.moteur_ir import (
    LIBELLES_LIGNES, LIGNES_PAR_BIEN, calculer_ir, presenter_2044,
)

SOC = 'SOC-M1'
ANNEE = 2026
B1, B2, B3 = 'BIEN-M1-1', 'BIEN-M1-2', 'BIEN-M1-3'

LIGNES_ATTENDUES = {
    '211': 1020000, '215': 1020000, '221': 34401, '222': 4000, '223': 30000, '224': 255000, '225': 33400,
    '227': 102000, '229': 40000, '230': 12000, '240': 486801, '250': 154600, '261': 378599,
}

CLES_2044 = {
    'annee', 'id_societe', 'loyers_bruts', 'lignes', 'total_charges', 'revenu_net', 'charges_par_categorie',
    'nb_locaux', 'flux_sans_bien', 'encaissements_sans_date', 'encaissements_a_confirmer',
    'encaissements_hors_annee', 'trop_percus', 'gestion_deleguee', 'versements_sans_periode',
    'versements_a_cheval', 'versements_sans_date', 'flux_couverts_par_gestionnaire', 'doublon_possible',
    'frais_gestion_double', 'recette_superieure_au_brut', 'provisions_possibles', 'provisions_probables',
    'categories_non_mappees', 'interets_detail', 'interets_remplacees', 'alertes_emprunt', 'alertes_provisoires',
    'travaux_sans_date_paiement', 'teom_non_deductible', 'recuperables_payees', 'constats_225',
    'part_teom_non_saisie', 'fonds_travaux_229', 'depenses_non_deductibles', 'avertissement_travaux', 'note_assiette',
    'biens_pretes_gratuitement',
}

APP = Path(__file__).resolve().parent.parent

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _regime_2026(regime):
    """Documentation retirée de la version publique."""
    if regime == 'IS':
        return '2065-IS'
    if regime in ('LMNP', 'LMP'):
        return 'LMNP-BIC'
    return '2072-IR'

def _societe(db, id_soc=SOC, regime='IR'):
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren, "
             "regime_fiscal_2026) VALUES (?, ?, ?, 0, '123456789', ?)",
         (id_soc, 'SCI ' + id_soc, regime, _regime_2026(regime)))
    _sql(db, "INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut, "
             "numero_fiscal) VALUES (?, ?, 'Associé Unique', 100.0, 'Actif', '1111111111111')",
         ('ASSO-' + id_soc, id_soc))

def _bien(db, id_bien, id_soc=SOC):
    _sql(db, "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
             "surface_m2, statut_bien, archive) VALUES (?, ?, ?, 70000, 5000, 45.0, 'Loué', 0)",
         (id_bien, id_soc, 'Adresse ' + id_bien))

def _locataire(db, id_loc, id_bien):
    _sql(db, "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, loyer_hc_bail, archive) "
             "VALUES (?, ?, ?, '2024-01-01', '', 'Actif', 70000, 0)", (id_loc, 'Locataire ' + id_loc, id_bien))

def _flux(db, id_loc, mois, date_encaissement, loyer=70000, charges=5000):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive) "
             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Soldé', 0)",
         (f'FLX-{id_loc}-{mois}', mois, id_loc, loyer, charges, loyer + charges, loyer + charges, date_encaissement))

def _depense(db, id_dep, categorie, montant, date_dep='2026-05-10', id_bien=None, part_teom=None, recuperable=0):
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive, part_teom) VALUES (?, ?, ?, 'Libelle', ?, ?, ?, ?, 0, ?)",
         (id_dep, date_dep, categorie, montant, SOC, id_bien, recuperable, part_teom))

def _versement(db, id_v, date, debut, fin, brut, hon, id_bien=B2):
    _sql(db, "INSERT INTO versements_gestionnaire (id_versement, id_bien, date_versement, periode_debut, periode_fin, "
             "loyer_brut_encaisse, honoraires_gestionnaire, autres_retenues, montant_net_recu, gestionnaire_nom, "
             "date_import) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, 'Agence Test', '2026-01-01T10:00:00')",
         (id_v, id_bien, date, debut, fin, brut, hon, brut - hon))

def _semer(db):
    """Documentation retirée de la version publique."""
    _societe(db)
    for id_bien in (B1, B2, B3):
        _bien(db, id_bien)
    _locataire(db, 'LOC-M1-1', B1)

    _flux(db, 'LOC-M1-1', '2025-12', '2026-01-05')
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_transaction, "
             "id_transaction_matched, statut) VALUES ('LIG-M1-DEC', '2026-01-05', 'VIR', 75000, 'credit', "
             "'FLX-LOC-M1-1-2025-12', 'FLX-LOC-M1-1-2025-12', 'Rapproché')")
    for m in range(1, 12):
        _flux(db, 'LOC-M1-1', f'2026-{m:02d}', f'2026-{m:02d}-05')

    for i, (debut, fin, date) in enumerate((('2026-01-01', '2026-01-31', '2026-02-08'),
                                            ('2026-02-01', '2026-02-28', '2026-03-08'),
                                            ('2026-03-01', '2026-03-31', '2026-04-08')), 1):
        _versement(db, f'V-M1-{i}', date, debut, fin, 60000, 4800)

    _depense(db, 'D-M1-TF', 'Taxe foncière', 120000, '2026-10-01', B1, part_teom=18000)
    _depense(db, 'D-M1-ASS', 'Assurance PNO', 30000, '2026-02-01', B2)
    _depense(db, 'D-M1-BANQ', 'Frais bancaires', 3600, '2026-03-01', None)
    _depense(db, 'D-M1-COPRO', 'Charges de copropriété', 40000, '2026-04-01', B1)
    _depense(db, 'D-M1-TRAV', 'Travaux / Entretien', 25000, '2026-05-01', B2)
    _depense(db, 'D-M1-REAL1', 'Frais de gestion', 10000.5, '2026-06-01', B1)
    _depense(db, 'D-M1-REAL2', 'Frais de gestion', 10000.5, '2026-06-02', B2)

    _sql(db, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
             "deductible, archive, date_paiement, amortissable) VALUES ('T-M1', ?, '2026-02-01', '2026-03-10', "
             "'Chantier', 230000, 'Terminé', 1, 0, '2026-03-15', 0)", (B1,))
    _sql(db, "INSERT INTO emprunts (id_societe, id_bien, libelle, capital_emprunte) VALUES (?, ?, 'Prêt M1', 20000000)",
         (SOC, B1))
    id_emprunt = _sql(db, "SELECT id_emprunt FROM emprunts WHERE libelle = 'Prêt M1'")[0][0]
    _sql(db, "INSERT INTO emprunt_echeances (id_emprunt, date_echeance, capital, interets, assurance, restant_du) "
             "VALUES (?, '2026-06-05', 300000, 145000, 9600, 19700000)", (id_emprunt,))
    _sql(db, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
             "date_evenement, montant, date_saisie) VALUES (?, ?, NULL, ?, 'vacance', '2026-12-31', 33400, "
             "'2026-12-31')", (SOC, B1, ANNEE))
    from db.fiscal.refs_2072 import enregistrer_reintegration_copro
    enregistrer_reintegration_copro(SOC, ANNEE, 12000)

@pytest.fixture
def semis(db_test):
    _semer(db_test)
    return db_test

def test_semis_chaque_ligne_est_non_nulle(semis):
    """Documentation retirée de la version publique."""
    lignes = calculer_ir(SOC, ANNEE)['lignes']
    assert [code for code, montant in lignes.items() if montant == 0] == []

def test_les_lignes_sont_celles_calculees_a_la_main(semis):
    assert calculer_ir(SOC, ANNEE)['lignes'] == LIGNES_ATTENDUES

def test_la_sortie_canonique_a_ses_six_blocs(semis):
    sortie = calculer_ir(SOC, ANNEE)
    assert set(sortie) == {'annee', 'id_societe', 'lignes', 'par_bien', 'tresorerie_par_bien', 'reste_arrondi',
                           'charges_societe', 'temoins'}
    assert all(isinstance(m, int) and not isinstance(m, bool) for m in sortie['lignes'].values())
    assert set(sortie['par_bien']) == {'', B1, B2, B3}
    for entree in sortie['par_bien'].values():
        assert set(entree) == set(LIGNES_PAR_BIEN) | {'provisions', 'local'}

def test_identite_somme_par_bien_egale_chaque_ligne(semis):
    sortie = calculer_ir(SOC, ANNEE)
    for code in LIGNES_PAR_BIEN:
        somme = sum(entree[code] for entree in sortie['par_bien'].values())
        assert somme == sortie['lignes'][code], code
    assert sum(1 for e in sortie['par_bien'].values() if e['local']) == sortie['temoins']['nb_locaux'] == 2

    lignes = sortie['lignes']
    assert lignes['240'] == (lignes['221'] + lignes['222'] + lignes['223'] + lignes['224'] + lignes['225']
                             + lignes['227'] + lignes['229'] - lignes['230'])
    assert lignes['261'] == lignes['211'] - lignes['240'] - lignes['250']

def test_identite_tient_avec_un_montant_real_et_le_reste_est_report(semis):
    """Documentation retirée de la version publique."""
    sortie = calculer_ir(SOC, ANNEE)
    assert sortie['reste_arrondi'] == {code: (1 if code == '221' else 0) for code in LIGNES_PAR_BIEN}
    par_bien = sortie['par_bien']
    assert par_bien[B1]['221'] == 10000 and par_bien[B2]['221'] == 24400
    assert par_bien['']['221'] == 1
    assert sum(e['221'] for e in par_bien.values()) == sortie['lignes']['221'] == 34401

def test_la_part_societe_porte_les_depenses_sans_bien_et_le_230(semis):
    part_societe = calculer_ir(SOC, ANNEE)['par_bien']['']
    assert part_societe['221'] == 1 and part_societe['230'] == 12000
    assert {code: montant for code, montant in part_societe.items()
            if code not in ('221', '230', 'local')} == {
        '211': 0, 'provisions': 0, '222': 0, '223': 0, '224': 0, '225': 0, '227': 0, '229': 0, '250': 0}

def test_le_detail_par_bien(semis):
    par_bien = calculer_ir(SOC, ANNEE)['par_bien']
    b1, b2, b3 = par_bien[B1], par_bien[B2], par_bien[B3]
    assert (b1['211'], b1['provisions']) == (840000, 60000)
    assert (b1['227'], b1['229'], b1['224'], b1['225'], b1['250']) == (102000, 40000, 230000, 33400, 154600)
    assert (b2['211'], b2['223'], b2['224'], b2['222']) == (180000, 30000, 25000, 2000)
    assert b1['222'] == 2000 and b1['local'] is True and b2['local'] is True
    assert b3 == {**{code: 0 for code in LIGNES_PAR_BIEN}, 'provisions': 0, 'local': False}

def test_tresorerie_par_bien_est_au_mois_facture_sans_regle_fiscale(semis):
    """Documentation retirée de la version publique."""
    tresorerie = calculer_ir(SOC, ANNEE)['tresorerie_par_bien']
    assert tresorerie[B1] == {'loyers_appeles': 11 * 70000, 'encaisse_ttc': 11 * 75000,
                              'charges_appelees': 11 * 5000}
    zero = {'loyers_appeles': 0, 'encaisse_ttc': 0, 'charges_appelees': 0}
    assert tresorerie[B2] == zero and tresorerie[B3] == zero

def test_la_part_de_gestion_deleguee_par_bien(semis):
    from db.fiscal.gestion_deleguee_fiscal import integrer_gestion_deleguee
    gestion = integrer_gestion_deleguee(SOC, ANNEE, [])
    assert gestion['par_bien'] == {B2: {'recettes': 180000, 'honoraires': 14400}}
    assert sum(v['recettes'] for v in gestion['par_bien'].values()) == gestion['loyers_bruts']
    assert sum(v['honoraires'] for v in gestion['par_bien'].values()) == gestion['honoraires']

def test_un_bien_d_une_autre_societe_tombe_dans_la_part_societe(semis):
    """Documentation retirée de la version publique."""
    _societe(semis, 'SOC-M1-AUTRE')
    _bien(semis, 'BIEN-M1-ETRANGER', 'SOC-M1-AUTRE')
    _depense(semis, 'D-M1-ETR', 'Assurance PNO', 7700, '2026-07-01', 'BIEN-M1-ETRANGER')

    _depense(semis, 'D-M1-ETR-TF', 'Taxe foncière', 4400, '2026-10-05', 'BIEN-M1-ETRANGER', part_teom=0)
    _sql(semis, "INSERT INTO constats_charges_non_recuperees (id_societe, id_bien, id_locataire, annee, motif, "
                "date_evenement, montant, date_saisie) VALUES (?, 'BIEN-M1-ETRANGER', NULL, ?, 'vacance', "
                "'2026-12-31', 2200, '2026-12-31')", (SOC, ANNEE))
    sortie = calculer_ir(SOC, ANNEE)
    assert 'BIEN-M1-ETRANGER' not in sortie['par_bien']
    par_bien = sortie['par_bien']
    assert par_bien['']['223'] == 7700 and par_bien['']['227'] == 4400 and par_bien['']['225'] == 2200
    assert par_bien[B1]['225'] == 33400 and par_bien[B1]['227'] == 102000
    assert sum(e['223'] for e in par_bien.values()) == sortie['lignes']['223'] == 37700
    assert sum(e['227'] for e in par_bien.values()) == sortie['lignes']['227'] == 106400
    assert sum(e['225'] for e in par_bien.values()) == sortie['lignes']['225'] == 35600

def test_les_totaux_sont_la_somme_des_lignes_arrondies(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, B1)
    _depense(db_test, 'D-D7-1', 'Frais de gestion', 5000.5, '2026-03-01', B1)
    _depense(db_test, 'D-D7-2', 'Assurance PNO', 5000.5, '2026-03-02', B1)
    _depense(db_test, 'D-D7-3', 'Charges de copropriété', 5000.5, '2026-03-03', B1)
    ir = calculer_ir(SOC, ANNEE)
    lignes = ir['lignes']
    assert (lignes['221'], lignes['223'], lignes['229']) == (5000, 5000, 5000)
    assert lignes['240'] == 15000 and lignes['261'] == -15000
    assert ir['temoins']['total_charges'] == 15000 and ir['temoins']['revenu_net'] == -15000
    for code in LIGNES_PAR_BIEN:
        assert sum(e[code] for e in ir['par_bien'].values()) == lignes[code], code
    s2044 = get_synthese_2044(SOC, ANNEE)
    assert s2044['lignes']['240']['montant'] == 15000 and s2044['total_charges'] == 15000
    s2072 = get_synthese_2072(SOC, ANNEE)
    sous_lignes = sum(s2072['lignes'][c]['montant'] for c in ('2a', '2b', '2c', '2d', '2e', '2f', '2g')) \
        - s2072['lignes']['2h']['montant']
    assert s2072['lignes']['2']['montant'] == sous_lignes == 15000
    assert s2072['lignes']['4']['montant'] == -15000 == s2072['resultat_fiscal']
    assert calculer_repartition_resultat(SOC, ANNEE)['resultat_fiscal'] == -15000
    quote_parts = [a['quote_part'] for a in s2072['repartition']['associes']]
    assert quote_parts == [-15000]

def test_get_synthese_2044_est_la_vue_de_calculer_ir(semis):
    vue = get_synthese_2044(SOC, ANNEE)

    assert set(vue) == CLES_2044 | {'biens_meubles_hors_2044', 'points_information'}
    assert vue['biens_meubles_hors_2044'] == []
    assert vue == presenter_2044(calculer_ir(SOC, ANNEE))
    assert {code: l['montant'] for code, l in vue['lignes'].items()} == LIGNES_ATTENDUES
    assert {code: l['label'] for code, l in vue['lignes'].items()} == LIBELLES_LIGNES
    assert list(vue['lignes']) == ['211', '215', '221', '222', '223', '224', '225', '227', '229', '230', '240',
                                   '250', '261']
    assert vue['loyers_bruts'] == 1020000 and vue['revenu_net'] == 378599 and vue['nb_locaux'] == 2
    assert vue['total_charges'] == 486801

def test_la_vue_2044_ne_depend_pas_du_regime(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test, SOC, regime='LMNP')
    _bien(db_test, B1)
    _depense(db_test, 'D-LMNP', 'Assurance PNO', 12300, '2026-02-01', B1)
    assert get_synthese_2044(SOC, ANNEE)['lignes']['223']['montant'] == 12300
    assert calculer_ir(SOC, ANNEE)['lignes']['223'] == 12300

def test_la_2072_et_le_repli_lisent_la_240_et_la_261(semis):
    s2044 = get_synthese_2044(SOC, ANNEE)
    s2072 = get_synthese_2072(SOC, ANNEE)
    assert s2072['lignes']['2']['montant'] == s2044['lignes']['240']['montant'] == 486801
    assert s2072['lignes']['4']['montant'] == s2044['lignes']['261']['montant'] == 378599
    repli = calculer_repartition_resultat(SOC, ANNEE)
    assert repli['resultat_fiscal'] == 378599
    assert repli['resultat_fiscal'] == s2072['repartition']['resultat_fiscal']

def test_le_repli_de_la_repartition_lit_la_261_et_non_une_re_addition(semis, monkeypatch):
    import db.fiscal.associes as associes
    reel = associes.get_synthese_2044

    def trafiquee(id_societe, annee, **options):
        sortie = reel(id_societe, annee, **options)
        sortie['lignes']['261']['montant'] -= 555
        return sortie
    monkeypatch.setattr(associes, 'get_synthese_2044', trafiquee)
    assert associes.calculer_repartition_resultat(SOC, ANNEE)['resultat_fiscal'] == 378599 - 555

def test_la_2072_lit_la_ligne_240_du_calcul_et_non_une_re_addition(semis, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.refs_2072 as refs
    reel = refs.get_synthese_2044

    def trafiquee(id_societe, annee, **options):
        sortie = reel(id_societe, annee, **options)
        sortie['lignes']['240']['montant'] += 777
        sortie['lignes']['261']['montant'] -= 777 + 100
        return sortie
    monkeypatch.setattr(refs, 'get_synthese_2044', trafiquee)
    s2072 = refs.get_synthese_2072(SOC, ANNEE)
    assert s2072['lignes']['2']['montant'] == 486801 + 777
    assert s2072['lignes']['4']['montant'] == 378599 - 777 - 100

def test_aucun_cache_une_depense_modifiee_se_voit_au_2e_appel(semis):
    avant = calculer_ir(SOC, ANNEE)
    _sql(semis, "UPDATE depenses SET montant = montant + 1000 WHERE id_depense = 'D-M1-ASS'")
    apres = calculer_ir(SOC, ANNEE)
    assert apres['lignes']['223'] == avant['lignes']['223'] + 1000
    assert apres['par_bien'][B2]['223'] == avant['par_bien'][B2]['223'] + 1000
    assert apres['lignes']['261'] == avant['lignes']['261'] - 1000
    assert get_synthese_2044(SOC, ANNEE)['lignes']['223']['montant'] == 31000

def test_l_ancien_code_importable_depuis_les_anciens_chemins():
    """Documentation retirée de la version publique."""
    import db.fiscal as fiscal
    import db.fiscal.copro_n1 as copro_n1
    import db.fiscal.moteur_ir as moteur_ir
    import db.fiscal.par_regime as par_regime
    import db.fiscal.refs_2072 as refs_2072
    import db.fiscal.synthese_2044 as synthese_2044
    for nom in ('travaux_payes_par_bien', 'travaux_sans_date_paiement', 'alerte_travaux_sans_date_paiement',
                'alerte_part_teom_non_saisie', '_ventiler_loyers_et_provisions'):
        assert getattr(synthese_2044, nom) is getattr(moteur_ir, nom), nom
    for nom in ('get_reintegration_copro', 'point_copro_n1_inconnue', 'reintegration_copro_existe'):
        assert getattr(refs_2072, nom) is getattr(copro_n1, nom), nom
    assert fiscal.get_reintegration_copro is copro_n1.get_reintegration_copro
    assert fiscal.reintegration_copro_existe is copro_n1.reintegration_copro_existe
    assert par_regime.travaux_payes_par_bien is moteur_ir.travaux_payes_par_bien
    assert fiscal.get_synthese_2044 is synthese_2044.get_synthese_2044

FEUILLES = {'_commun', 'amortissements', 'copro_n1', 'emprunts_fiscal', 'encaissements', 'gestion_deleguee_fiscal'}
INTERDITS = {'refs_2072', 'synthese_2044', 'associes', 'par_regime', 'export_fiscal', 'crl', 'simulation',
             'tva_lmnp', 'rentabilite'}

def _modules_importes(nom_module):
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / 'db' / 'fiscal' / f'{nom_module}.py').read_text(encoding='utf-8'))
    trouves = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.ImportFrom):
            if noeud.level == 1 and noeud.module:
                trouves.add(noeud.module.split('.')[0])
            elif noeud.level == 1 and not noeud.module:
                trouves.update(alias.name for alias in noeud.names)
            elif noeud.module and noeud.module.startswith('db.fiscal.'):
                trouves.add(noeud.module.split('.')[2])
        elif isinstance(noeud, ast.Import):
            for alias in noeud.names:
                if alias.name.startswith('db.fiscal.'):
                    trouves.add(alias.name.split('.')[2])
    return trouves

def test_moteur_ir_n_importe_que_des_feuilles():
    directs = _modules_importes('moteur_ir')
    assert directs <= FEUILLES, directs - FEUILLES

    for depart in ('moteur_ir', 'copro_n1'):
        vus, a_voir = set(), [depart]
        while a_voir:
            courant = a_voir.pop()
            for suivant in _modules_importes(courant):
                if suivant not in vus:
                    vus.add(suivant)
                    a_voir.append(suivant)
        assert not (vus & INTERDITS), (depart, vus & INTERDITS)

def test_import_a_froid_dans_les_deux_ordres():
    """Documentation retirée de la version publique."""
    for code in ('import db.fiscal.moteur_ir, db.fiscal; print("ok")',
                 'import db.fiscal.copro_n1, db.fiscal.moteur_ir; print("ok")',
                 'import db.fiscal; from db.fiscal.synthese_2044 import get_synthese_2044; print("ok")',
                 'from db.fiscal.refs_2072 import get_synthese_2072; print("ok")',
                 'from db.fiscal.par_regime import get_synthese_fiscale_v2; import db.fiscal; print("ok")',
                 'import db.fiscal.export_fiscal, db.fiscal.par_regime, db.fiscal.moteur_ir; print("ok")'):
        resultat = subprocess.run([sys.executable, '-I', '-c', 'import sys; sys.path.insert(0, %r); %s' % (str(APP), code)],
                                  cwd=str(APP), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=120, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        assert resultat.returncode == 0 and resultat.stdout.strip() == 'ok', (code, resultat.stderr[-800:])

LF_ATTENDU = {'110': 1020000, '221': 34401, '222': 4000, '223': 30000, '224': 255000, '225': 33400, '227': 102000,
              '229': 40000, '230': 12000, '250': 154600, '260': 641401, '420': 378599, '430': 0}

def _v2(id_societe=SOC, annee=ANNEE, **options):
    return get_synthese_fiscale_v2(annee, id_societe, **options)['societes'][0]

def _regime(db, regime, id_soc=SOC):
    _sql(db, "UPDATE societes SET regime_fiscal = ?, regime_fiscal_2026 = ? WHERE id_societe = ?",
         (regime, _regime_2026(regime), id_soc))

def _espionner_le_calcul(monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.moteur_ir as moteur
    appels = []
    reel = moteur.calculer_ir

    def espion(id_societe, annee):
        appels.append((id_societe, annee))
        return reel(id_societe, annee)
    monkeypatch.setattr(moteur, 'calculer_ir', espion)
    return appels

def test_m2_la_synthese_ir_lit_le_calcul_unique(semis):
    s = _v2()
    assert s['regime_fiscal'] == 'IR' and s['formulaire'] == '2044'
    assert s['lignes_formulaire'] == LF_ATTENDU
    assert s['totaux'] == {'loyers_bruts': 1020000, 'charges_deductibles': 641401, 'amortissements': 0,
                           'revenu_net': 378599, 'revenu_imposable': 378599, 'impot_estime': 0}
    assert s['estimations'] == []
    lignes = calculer_ir(SOC, ANNEE)['lignes']
    lf = s['lignes_formulaire']
    assert lf['110'] == lignes['211'] and lf['260'] == lignes['240'] + lignes['250']
    assert all(lf[code] == lignes[code] for code in ('221', '222', '223', '224', '225', '227', '229', '230', '250'))

    tout = get_synthese_fiscale_v2(ANNEE)
    assert [x for x in tout['societes'] if x['id_societe'] == SOC] == [s]
    assert tout['total_global']['revenu_imposable'] == sum(x['totaux']['revenu_imposable'] for x in tout['societes'])

def test_m2_d1_le_forfait_222_est_retranche_du_260(semis):
    """Documentation retirée de la version publique."""
    lf = _v2()['lignes_formulaire']
    assert lf['222'] == 4000
    assert lf['260'] == 486801 + 154600
    assert lf['260'] != 486801 + 154600 - 4000
    assert lf['110'] - lf['260'] == lf['420'] == 378599
    assert lf['260'] == get_synthese_2044(SOC, ANNEE)['total_charges'] + lf['250']

def test_m2_le_forfait_compte_un_bien_a_versement_seul_comme_la_2044(semis):
    """Documentation retirée de la version publique."""
    s = _v2()
    b2 = next(l for l in s['lignes'] if l['id_bien'] == B2)
    assert (b2['loyers_appeles'], b2['loyers_encaisses']) == (0, 0)
    assert s['lignes_formulaire']['222'] == 4000 == get_synthese_2044(SOC, ANNEE)['lignes']['222']['montant']

def test_m2_les_cases_229_et_230_sont_dans_la_vue_et_dans_le_260(semis):
    lf = _v2()['lignes_formulaire']
    assert (lf['229'], lf['230']) == (40000, 12000)
    somme = (lf['221'] + lf['222'] + lf['223'] + lf['224'] + lf['225'] + lf['227'] + lf['229'] - lf['230']
             + lf['250'])
    assert lf['260'] == somme == 641401

def test_m2_detail_par_bien(semis):
    s = _v2()
    lignes = {l['id_bien']: l for l in s['lignes']}
    assert list(lignes) == [B1, B2, B3]
    b1, b2, b3 = lignes[B1], lignes[B2], lignes[B3]

    assert (b1['loyers_bruts'], b1['part_loyer_encaissee'], b1['provisions_encaissees']) == (840000, 840000, 60000)
    assert (b1['taxe_fonciere'], b1['copro'], b1['travaux'], b1['interet_emprunt'], b1['frais_gestion'],
            b1['assurance']) == (102000, 40000, 230000, 154600, 10000, 0)
    assert (b1['total_charges'], b1['revenu_net']) == (572000, 268000)
    assert (b2['loyers_bruts'], b2['assurance'], b2['travaux'], b2['frais_gestion']) == (180000, 30000, 25000, 24400)
    assert (b2['total_charges'], b2['revenu_net']) == (81400, 98600)
    assert (b3['loyers_bruts'], b3['total_charges'], b3['revenu_net']) == (0, 0, 0)

    assert (b1['loyers_appeles'], b1['loyers_encaisses'], b1['charges_encaissees']) == (770000, 825000, 55000)
    assert all(l['amortissements'] == 0 for l in lignes.values())

    part_societe = calculer_ir(SOC, ANNEE)['par_bien']['']
    assert sum(l['loyers_bruts'] for l in lignes.values()) + part_societe['211'] == 1020000
    codes = ('221', '222', '223', '224', '225', '227', '229', '250')
    assert (sum(l['total_charges'] for l in lignes.values()) + sum(part_societe[c] for c in codes)
            == 486801 + 12000 + 154600)

def _semer_champs_fixes(db, id_soc, regime):
    """Documentation retirée de la version publique."""
    _societe(db, id_soc, regime)
    _bien(db, 'BIEN-' + id_soc, id_soc)
    _locataire(db, 'LOC-' + id_soc, 'BIEN-' + id_soc)
    _flux(db, 'LOC-' + id_soc, '2026-03', '2026-03-05')
    _sql(db, "UPDATE biens SET taxe_fonciere = 90000, assurance_annuelle = 25000, interet_emprunt = 60000, "
             "frais_gestion_pct = 8 WHERE id_bien = ?", ('BIEN-' + id_soc,))

def test_m2_d4_plus_de_champ_fixe_estime_a_l_ir_mais_toujours_en_bic_et_is(db_test):
    _semer_champs_fixes(db_test, 'SOC-FIXE-IR', 'IR')
    ir = _v2('SOC-FIXE-IR')
    lf = ir['lignes_formulaire']
    assert (lf['221'], lf['223'], lf['227'], lf['250']) == (0, 0, 0, 0)
    assert lf['222'] == 2000 and lf['260'] == 2000 and ir['estimations'] == []
    assert not any('champ fixe' in a for a in ir['alertes'])
    for regime in ('LMNP', 'IS'):
        _semer_champs_fixes(db_test, 'SOC-FIXE-' + regime, regime)
        estimations = _v2('SOC-FIXE-' + regime)['estimations']
        assert sorted(e['champ'] for e in estimations) == [
            'assurance_annuelle', 'frais_gestion_pct', 'interet_emprunt', 'taxe_fonciere'], regime
        assert {e['champ']: e['montant'] for e in estimations} == {
            'taxe_fonciere': 90000, 'assurance_annuelle': 25000, 'interet_emprunt': 60000,
            'frais_gestion_pct': 5600}

def test_m2_d5_le_regime_vide_prend_la_vue_ir_et_l_export_dit_la_meme_chose_que_la_2044(semis):
    export_ir = generer_export_fiscal(ANNEE, SOC)
    _regime(semis, '')
    export_vide = generer_export_fiscal(ANNEE, SOC)
    assert _v2()['regime_fiscal'] == 'IR' and _v2()['lignes_formulaire'] == LF_ATTENDU
    assert export_vide['regime'] == 'Non renseigné'
    assert any('Régime fiscal non renseigné' in a for a in export_vide['alertes'])
    vide, ir = export_vide['cases'], export_ir['cases']
    assert vide['110']['valeur'] == ir['211']['valeur'] == 1020000
    for case in ('221', '222', '223', '224', '225', '227', '229', '230', '250'):
        assert vide[case]['valeur'] == ir[case]['valeur'], case
    assert vide['260']['valeur'] == ir['240']['valeur'] + ir['250']['valeur'] == 641401
    assert vide['420']['valeur'] == ir['261']['valeur'] == 378599
    assert vide['4BA']['valeur'] == 378599 and vide['430']['valeur'] == 0

def test_m2_d5_micro_foncier_4be_est_la_211_du_calcul_unique(semis):
    """Documentation retirée de la version publique."""
    _regime(semis, 'Micro-foncier')
    s = _v2()
    assert s['regime_fiscal'] == 'Micro-foncier' and s['formulaire'] == '2042 (case 4BE)'
    assert s['lignes_formulaire'] == {'4BE': 1020000} != {'4BE': 770000}
    assert s['totaux'] == {'loyers_bruts': 1020000, 'charges_deductibles': 306000, 'amortissements': 0,
                           'revenu_net': 714000, 'revenu_imposable': 714000, 'impot_estime': 0}
    assert generer_export_fiscal(ANNEE, SOC)['cases']['4BE']['valeur'] == 1020000

def test_m2_les_regimes_bic_et_is_ne_lisent_jamais_le_calcul_ir(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _societe(db_test, 'SOC-BIC', 'LMNP')
    _bien(db_test, 'BIEN-BIC', 'SOC-BIC')
    _sql(db_test, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
                  "deductible, archive, date_paiement, amortissable) VALUES ('T-BIC', 'BIEN-BIC', '2025-11-01', "
                  "'2025-12-10', 'Chantier', 90000, 'Terminé', 1, 0, '2026-01-15', 0)")
    assert calculer_ir('SOC-BIC', 2026)['lignes']['224'] == 90000
    appels = _espionner_le_calcul(monkeypatch)
    for regime in ('LMNP', 'LMP', 'IS'):
        _regime(db_test, regime, 'SOC-BIC')
        s2026, s2025 = _v2('SOC-BIC', 2026), _v2('SOC-BIC', 2025)
        assert s2026['regime_fiscal'] == regime and s2026['formulaire'] != '2044', regime
        assert '110' not in s2026['lignes_formulaire'], regime
        assert s2026['lignes'][0]['travaux'] == 0 and s2025['lignes'][0]['travaux'] == 90000, regime
    assert appels == []

def test_m2_la_vue_ir_ne_relit_ni_les_depenses_ni_les_flux(semis, monkeypatch):
    import db.fiscal.par_regime as par_regime

    def interdit(*args, **options):
        raise AssertionError("la vue IR ne recalcule rien : tout vient de calculer_ir")
    monkeypatch.setattr(par_regime, '_depenses_reelles_par_case', interdit)
    monkeypatch.setattr(par_regime, '_calcul_charges_bien', interdit)
    monkeypatch.setattr(par_regime, 'calculer_amortissements', interdit)
    assert _v2()['lignes_formulaire'] == LF_ATTENDU

def test_m2_alertes_de_la_vue_ir(semis):
    _depense(semis, 'D-M2-AMENDE', 'Amende', 5000, '2026-08-01', B1)
    alertes = _v2()['alertes']

    assert not any(a.startswith('Dépenses déductibles sans bien rattaché') for a in alertes)

    assert not any('paie-t-elle' in a or 'paient-elles' in a or 'Travaux / Entretien' in a for a in alertes)
    assert any(a.startswith('Dépenses à classer') and 'Amende (50.00 €)' in a for a in alertes)
    assert any(a.startswith('Comparaison indicative micro-foncier') and '(10200€)' in a for a in alertes)
    assert any(a.startswith('Assiette alignée le 18/07') for a in alertes)
    assert not any('champ fixe' in a for a in alertes)

def test_m2_un_calcul_passe_aux_vues_evite_les_calculs_en_double(semis, monkeypatch):
    appels = _espionner_le_calcul(monkeypatch)
    calculs = {}
    get_synthese_fiscale_v2(ANNEE, None, resultats_ir=calculs)
    assert SOC in calculs and appels.count((SOC, ANNEE)) == 1
    calcul = calculs[SOC]
    s2044 = get_synthese_2044(SOC, ANNEE, resultat=calcul)
    s2072 = get_synthese_2072(SOC, ANNEE, resultat=calcul)
    repartition = calculer_repartition_resultat(SOC, ANNEE, resultat=calcul)
    s_v2 = get_synthese_fiscale_v2(ANNEE, SOC, resultat=calcul)
    assert appels.count((SOC, ANNEE)) == 1
    appels.clear()
    assert s2044 == get_synthese_2044(SOC, ANNEE)
    assert s2072['lignes'] == get_synthese_2072(SOC, ANNEE)['lignes']
    assert repartition['resultat_fiscal'] == 378599
    assert s_v2 == get_synthese_fiscale_v2(ANNEE, SOC)
    assert appels.count((SOC, ANNEE)) >= 3

def test_m2_un_calcul_d_une_autre_societe_ou_annee_est_refuse(semis):
    calcul = calculer_ir(SOC, ANNEE)
    with pytest.raises(ValueError):
        get_synthese_2044(SOC, ANNEE - 1, resultat=calcul)
    with pytest.raises(ValueError):
        get_synthese_2044('SOC-AUTRE', ANNEE, resultat=calcul)
    with pytest.raises(ValueError):
        get_synthese_fiscale_v2(ANNEE, 'SOC-AUTRE', resultat=calcul)
    with pytest.raises(ValueError):
        get_synthese_fiscale_v2(ANNEE, None, resultat=calcul)

def test_m2_la_page_fiscal_calcule_la_societe_une_seule_fois(semis, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    appels = _espionner_le_calcul(monkeypatch)
    reponse = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}')
    assert reponse.status_code == 200
    assert appels == [(SOC, ANNEE)], appels

def test_m2_la_page_fiscal_lmnp_ne_calcule_aucun_calcul_ir(semis, app_test, monkeypatch):
    _regime(semis, 'LMNP')
    _sql(semis, "UPDATE societes SET regime_fiscal_2026 = '' WHERE id_societe = ?", (SOC,))
    appels = _espionner_le_calcul(monkeypatch)
    reponse = app_test.get(f'/fiscal?societe={SOC}&annee={ANNEE}')
    assert reponse.status_code == 200
    assert appels == [], appels

def test_m2_la_consolidee_calcule_chaque_societe_une_seule_fois(semis, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    for id_soc, regime in (('SOC-M2-VIDE', ''), ('SOC-M2-MICRO', 'Micro-foncier')):
        _societe(semis, id_soc, regime)
        _bien(semis, 'BIEN-' + id_soc, id_soc)
    appels = _espionner_le_calcul(monkeypatch)
    reponse = app_test.get(f'/fiscal/consolidee?annee={ANNEE}')
    assert reponse.status_code == 200
    assert sorted(appels) == sorted([(SOC, ANNEE), ('SOC-M2-VIDE', ANNEE), ('SOC-M2-MICRO', ANNEE)]), appels

def test_m2_la_preparation_lit_le_calcul_passe(semis, monkeypatch):
    from db.fiscal_preparation import get_preparation_fiscale, get_preparation_toutes_societes
    from services.preparation_fiscale_assistee import (
        get_preparation_fiscale_assistee, resumer_statuts_toutes_societes)
    calcul = calculer_ir(SOC, ANNEE)
    appels = _espionner_le_calcul(monkeypatch)
    dossier = get_preparation_fiscale(SOC, ANNEE, resultat=calcul)
    assert dossier['regime'] == '2072-IR'
    get_preparation_fiscale_assistee(SOC, ANNEE, resultat=calcul)
    get_preparation_toutes_societes(ANNEE, {SOC: calcul})
    resumer_statuts_toutes_societes(ANNEE, {SOC: calcul})
    assert appels == []
    get_preparation_fiscale(SOC, ANNEE)
    assert appels == [(SOC, ANNEE)]

def test_m2_ronde2_les_libelles_ne_parlent_plus_des_champs_fixes_pour_l_ir(semis, app_test):
    """Documentation retirée de la version publique."""
    _regime(semis, '')
    page = app_test.get(f'/fiscal/consolidee?annee={ANNEE}').get_data(as_text=True)
    assert 'calcul de la déclaration 2044 (régime non renseigné)' in page
    assert 'Régime fiscal non renseigné : calcul par défaut avec les règles de la déclaration 2044' in page
    assert 'moteur v2' not in page and 'champs fixes' not in page
    export = generer_export_fiscal(ANNEE, SOC)
    assert any(a.startswith('Régime fiscal non renseigné') and '2044' in a and 'champs fixes' not in a
               for a in export['alertes'])
    _regime(semis, 'Micro-foncier')
    page = app_test.get(f'/fiscal/consolidee?annee={ANNEE}').get_data(as_text=True)
    assert 'micro-foncier : 4BE = loyers de la 2044' in page and 'moteur v2' not in page
    _regime(semis, 'LMNP')
    assert 'moteur v2 — champs fixes du bien' in app_test.get(f'/fiscal/consolidee?annee={ANNEE}').get_data(as_text=True)

def test_m2_ronde2_les_vues_rendent_des_copies(semis):
    """Documentation retirée de la version publique."""
    _depense(semis, 'D-R2-AMENDE', 'Amende', 5000, '2026-08-01', B1)
    _depense(semis, 'D-R2-DISTRIB', 'Distribution aux associés (non déductible)', 7000, '2026-08-02', B1)
    calcul = calculer_ir(SOC, ANNEE)
    avant = presenter_2044(calcul)
    v2_avant = _v2(resultat=calcul)
    vue = get_synthese_2044(SOC, ANNEE, resultat=calcul)
    for cle in ('categories_non_mappees', 'depenses_non_deductibles', 'alertes_provisoires', 'alertes_emprunt'):
        assert isinstance(vue[cle], list), cle
        vue[cle].append({'categorie': 'INTRUS', 'montant': 1, 'nombre': 1})
    vue['categories_non_mappees'][0]['montant'] += 999
    vue['gestion_deleguee']['honoraires'] += 1
    assert presenter_2044(calcul) == avant
    v2 = _v2(resultat=calcul)
    assert v2 == v2_avant
    v2['alertes'].append('INTRUS')
    v2['depenses_non_deductibles'].append({'categorie': 'INTRUS'})
    v2['depenses_non_deductibles'][0]['montant'] += 1
    assert _v2(resultat=calcul) == v2_avant
    assert get_synthese_2044(SOC, ANNEE, resultat=calcul) == avant

def test_m2_ronde2_l_ir_ne_conseille_jamais_d_immobiliser_et_l_adresse_est_celle_de_la_fiche(semis):
    """Documentation retirée de la version publique."""
    _depense(semis, 'D-R2-AMENDE', 'Amende', 5000, '2026-08-01', B1)
    s = _v2()
    assert [l['adresse'] for l in s['lignes']] == ['Adresse ' + B1, 'Adresse ' + B2, 'Adresse ' + B3]
    a_classer = next(a for a in s['alertes'] if a.startswith('Dépenses à classer'))
    assert 'à immobiliser' not in a_classer and 'non déductible' in a_classer
    _regime(semis, '')
    commentaire = generer_export_fiscal(ANNEE, SOC)['cases']['110']['commentaire']
    assert 'Adresse ' + B1 + ' : 8400€' in commentaire and 'Adresse ' + B2 + ' : 1800€' in commentaire
    _regime(semis, 'LMNP')
    bic = next(a for a in _v2()['alertes'] if a.startswith('Dépenses à classer'))
    assert 'à immobiliser' in bic

def test_m2_ronde2_le_seuil_micro_se_lit_sur_la_211_et_non_sur_la_261(semis):
    """Documentation retirée de la version publique."""
    _versement(semis, 'V-R2-GROS', '2026-06-08', '2026-05-01', '2026-05-31', 600000, 4800)
    lignes = calculer_ir(SOC, ANNEE)['lignes']
    assert lignes['211'] == 1620000 and lignes['261'] == 973799
    alertes = _v2()['alertes']
    assert not any(a.startswith('Comparaison indicative micro-foncier') for a in alertes)
    _regime(semis, 'Micro-foncier')
    assert any(a.startswith('⚠ Seuil micro-foncier dépassé (16200€ > 15 000€)') for a in _v2()['alertes'])
