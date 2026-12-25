"""Documentation retirée de la version publique."""
import calendar
import sqlite3

import pytest

from db.fiscal._commun import euros_fr
from db.fiscal.encaissements import (
    MOTIF_DATE, MOTIF_MONTANT, encaisse_par_periode, encaisse_societe, repartir_pour_annee,
)

SOC = 'SOC-C5'
B1 = 'BIEN-C5-1'
B2 = 'BIEN-C5-2'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        resultat = conn.execute(requete, params).fetchall()
        conn.commit()
        return resultat
    finally:
        conn.close()

def _societe(db, id_soc=SOC, regime='IR'):
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, regime_fiscal, archive, siren) "
             "VALUES (?, ?, ?, 0, '123456789')", (id_soc, 'SCI ' + id_soc, regime))
    _sql(db, "INSERT OR IGNORE INTO associes (id_associe, id_societe, nom_complet, pourcentage, statut) "
             "VALUES (?, ?, 'Associé Unique', 100.0, 'Actif')", ('ASSO-' + id_soc, id_soc))

def _bien(db, id_bien=B1, id_soc=SOC, lmnp=False, ancien=False):
    _sql(db, "INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
             "surface_m2, statut_bien, archive, type_activite_lmnp, taux_tva, annee_construction) "
             "VALUES (?, ?, ?, 70000, 5000, 40, 'Loué', 0, ?, ?, ?)",
         (id_bien, id_soc, 'Adresse ' + id_bien, 'tourisme_classe' if lmnp else '', 10.0 if lmnp else 0,
          1980 if ancien else 0))

def _locataire(db, id_loc, id_bien=B1):
    _sql(db, "INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte, "
             "date_entree_bail, statut_locataire, loyer_hc_bail, archive) "
             "VALUES (?, ?, ?, '2024-01-01', 'Actif', 70000, 0)", (id_loc, id_loc, id_bien))

def _flux(db, id_flux, mois, loyer, charges, encaisse, loc=None, date_enc='', archive=0, report=0):
    if loc is None:
        loc = 'LOC-' + id_flux
        _locataire(db, loc)
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, date_encaissement, archive, "
             "report_mois_precedent) VALUES (?,?,?,?,?,?,?,?,?,?)",
         (id_flux, mois, loc, loyer, charges, loyer + charges + report, encaisse, date_enc, archive, report))
    return id_flux

def _banque(db, id_flux, date, montant, statut='Rapproché'):
    _sql(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_transaction, "
             "id_transaction_matched, statut) VALUES (?,?,'VIR',?,?,?,?,?)",
         (f'LB-{id_flux}-{date}-{montant}', date, montant, 'credit' if montant >= 0 else 'debit',
          id_flux, id_flux, statut))

def _detail(db, id_flux, date, montant):
    _sql(db, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye) VALUES (?,?,?)",
         (id_flux, date, montant))

@pytest.fixture
def base(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test)
    _locataire(db_test, 'LOC-C5')
    return db_test

def _lire(annee_ou_debut, fin=None, id_bien=None, id_soc=SOC):
    return encaisse_societe(id_soc, annee_ou_debut, fin, id_bien)

def _semer_complet(db, soc, regime, lmnp=False, ancien=False):
    """Documentation retirée de la version publique."""
    _societe(db, soc, regime)
    bien = 'B-' + soc
    _bien(db, bien, soc, lmnp=lmnp, ancien=ancien)
    for loc in ('L1', 'L2', 'L3'):
        _locataire(db, f'{loc}-{soc}', bien)

    def flux(loc, mois, loyer, charges, encaisse, report=0):
        return _flux(db, f'F-{loc}-{soc}-{mois}', mois, loyer, charges, encaisse, loc=f'{loc}-{soc}', report=report)

    _banque(db, flux('L1', '2025-10', 70000, 5000, 75000), '2025-10-05', 75000)
    flux('L1', '2025-11', 70000, 5000, 0)
    _banque(db, flux('L1', '2025-12', 70000, 5000, 75000), '2026-01-05', 75000)
    acompte = flux('L1', '2026-01', 70000, 5000, 75000)
    _detail(db, acompte, '2025-12-28', 40000)
    _detail(db, acompte, '2026-01-05', 35000)
    _banque(db, flux('L2', '2025-12', 0, 12000, 12000), '2026-02-15', 12000)
    flux('L3', '2025-12', 70000, 5000, 0)
    _banque(db, flux('L3', '2026-01', 70000, 5000, 150000, report=75000), '2026-01-06', 150000)

def _mois_de(annee):
    for m in range(1, 13):
        yield f'{annee}-{m:02d}-01', f'{annee}-{m:02d}-{calendar.monthrange(annee, m)[1]:02d}'

def _trimestres_de(annee):
    for t in range(4):
        m0 = 3 * t + 1
        yield f'{annee}-{m0:02d}-01', f'{annee}-{m0 + 2:02d}-{calendar.monthrange(annee, m0 + 2)[1]:02d}'

@pytest.mark.parametrize('regime, lmnp, ancien', [('IR', False, False), ('LMNP', True, False), ('IS', False, True)])
def test_semis_complet_prepare_l_encaisse_de_l_annee_du_paiement(db_test, regime, lmnp, ancien):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    from db.plancher import annee_plancher
    _semer_complet(db_test, 'S-' + regime, regime, lmnp, ancien)
    assert annee_plancher() == 2026
    assert get_preparation_fiscale('S-' + regime, 2025)['loyers_encaisses'] == 115000
    assert get_preparation_fiscale('S-' + regime, 2026)['loyers_encaisses'] == 272000

def test_semis_complet_la_2044_ne_change_pas(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal.moteur_ir import calculer_ir
    _semer_complet(db_test, 'S-IR', 'IR')
    assert calculer_ir('S-IR', 2025)['lignes']['211'] == 107333
    assert calculer_ir('S-IR', 2026)['lignes']['211'] == 242667
    assert encaisse_societe('S-IR', 2025)['loyer'] == 107333
    assert encaisse_societe('S-IR', 2026)['loyer'] == 242667

def test_semis_complet_la_vue_bic_lit_les_creances_acquises_et_se_dit(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2
    _semer_complet(db_test, 'S-LMNP', 'LMNP', lmnp=True)
    v2025 = get_synthese_fiscale_v2(2025, 'S-LMNP')['societes'][0]
    v2026 = get_synthese_fiscale_v2(2026, 'S-LMNP')['societes'][0]

    assert v2025['totaux']['loyers_bruts'] == 312000 and v2025['totaux']['revenu_net'] == 280000
    assert v2026['totaux']['loyers_bruts'] == 150000 and v2026['totaux']['revenu_net'] == 140000
    for v2 in (v2025, v2026):
        note = [a for a in v2['alertes'] if a.startswith('Recettes : loyers et charges dus')]
        assert len(note) == 1
        assert "créances acquises, CGI art. 38, 2 bis, a" in note[0] and "payés ou non" in note[0]
        assert not [a for a in v2['alertes'] if a.startswith('Assiette BIC/IS : recettes')]

    impayes = [a for a in v2025['alertes'] if a.startswith("Loyers de l'exercice non encaissés")]
    assert len(impayes) == 1 and '1 loyer(s), 750.00 €' in impayes[0] and 'à provisionner ou à suivre' in impayes[0]
    assert not [a for a in v2026['alertes'] if a.startswith("Loyers de l'exercice non encaissés")]

def test_la_note_des_impayes_ignore_la_gestion_deleguee(db_test):
    """Documentation retirée de la version publique."""
    from db.fiscal import get_synthese_fiscale_v2
    _semer_complet(db_test, 'S-LMNP', 'LMNP', lmnp=True)
    _sql(db_test, "UPDATE biens SET gestion_deleguee = 1 WHERE id_bien = 'B-S-LMNP'")
    v2 = get_synthese_fiscale_v2(2025, 'S-LMNP')['societes'][0]
    assert not [a for a in v2['alertes'] if a.startswith("Loyers de l'exercice non encaissés")]

    assert v2['totaux']['loyers_bruts'] == 312000

def test_s1_decembre_paye_en_janvier_compte_en_janvier(base):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    f = _flux(base, 'F-S1', '2025-12', 70000, 5000, 75000, date_enc='2025-12-31')
    _banque(base, f, '2026-01-05', 75000)
    assert get_preparation_fiscale(SOC, 2025)['loyers_encaisses'] == 0
    assert get_preparation_fiscale(SOC, 2026)['loyers_encaisses'] == 75000
    assert _lire(2026)['loyer'] == 70000 and _lire(2026)['provisions'] == 5000
    assert _lire('2026-01-01', '2026-01-31')['ttc'] == 75000 and _lire('2025-12-01', '2025-12-31')['ttc'] == 0

def test_s2_acompte_deux_annees_reliquat_sur_la_derniere(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-S2', '2026-01', 70000, 5000, 75000)
    _detail(base, f, '2025-12-28', 40000)
    _detail(base, f, '2026-01-05', 35000)
    a, b = _lire(2025), _lire(2026)
    assert (a['loyer'], a['provisions']) == (37333, 2667)
    assert (b['loyer'], b['provisions']) == (32667, 2333)
    assert a['loyer'] + b['loyer'] == 70000 and a['ttc'] == 40000 and b['ttc'] == 35000

    assert _lire('2025-12-01', '2025-12-31')['loyer'] == 37333 and _lire('2026-01-01', '2026-01-31')['loyer'] == 32667

def test_reliquat_sur_la_derniere_date_de_l_annee(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-REL', '2026-01', 70000, 5000, 75000)
    _detail(base, f, '2026-01-10', 10000)
    _detail(base, f, '2026-02-10', 10000)
    _detail(base, f, '2026-03-10', 55000)
    assert _lire('2026-01-01', '2026-01-31')['loyer'] == 9333
    assert _lire('2026-02-01', '2026-02-28')['loyer'] == 9333
    assert _lire('2026-03-01', '2026-03-31')['loyer'] == 51334
    assert _lire('2026-01-01', '2026-03-31')['loyer'] == 70000 == _lire(2026)['loyer']

def test_s3_impaye_ne_compte_dans_aucune_periode(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'F-S3', '2025-11', 70000, 5000, 0)
    for annee in (2025, 2026):
        r = _lire(annee)
        assert (r['ttc'], r['loyer'], r['provisions']) == (0, 0, 0)
        assert r['temoins']['sans_date']['nb'] == 0 and r['temoins']['a_confirmer']['nb'] == 0

def test_s4_arriere_paye_avec_le_loyer_suivant_compte_en_janvier(base):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    _flux(base, 'F-S4A', '2025-12', 70000, 5000, 0)
    f = _flux(base, 'F-S4B', '2026-01', 70000, 5000, 150000, report=75000)
    _banque(base, f, '2026-01-06', 150000)
    assert get_preparation_fiscale(SOC, 2025)['loyers_encaisses'] == 0
    assert get_preparation_fiscale(SOC, 2026)['loyers_encaisses'] == 150000
    assert _lire(2026)['loyer'] == 140000 and _lire(2026)['provisions'] == 10000

def test_s5_regularisation_de_charges_saisie_en_flux(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-S5', '2025-12', 0, 12000, 12000)
    _banque(base, f, '2026-02-15', 12000)
    r = _lire(2026)
    assert (r['ttc'], r['loyer'], r['provisions']) == (12000, 0, 12000)
    assert _lire(2025)['ttc'] == 0

def test_s6_frontieres_de_periode_bornes_incluses(base):
    """Documentation retirée de la version publique."""
    montants = {'A': ('2025-12-31', 100), 'B': ('2026-01-01', 200), 'C': ('2026-03-31', 400),
                'D': ('2026-04-01', 800), 'E': ('2026-01-31', 1600), 'F': ('2026-02-01', 3200)}
    for cle, (date, m) in montants.items():
        f = _flux(base, 'F-S6-' + cle, '2026-05', m, 0, m)
        _banque(base, f, date, m)

    def ttc(debut, fin):
        return _lire(debut, fin)['ttc']
    assert ttc('2025-01-01', '2025-12-31') == 100
    assert ttc('2026-01-01', '2026-12-31') == 200 + 400 + 800 + 1600 + 3200
    assert ttc('2025-12-01', '2025-12-31') == 100 and ttc('2026-01-01', '2026-01-31') == 200 + 1600
    assert ttc('2026-01-01', '2026-03-31') == 200 + 400 + 1600 + 3200
    assert ttc('2026-04-01', '2026-06-30') == 800
    assert ttc('2026-03-01', '2026-03-31') == 400 and ttc('2026-04-01', '2026-04-30') == 800
    assert ttc('2026-02-01', '2026-02-28') == 3200
    assert ttc('2026-01-31', '2026-01-31') == 1600

def test_s7_flux_sans_aucune_date_reste_au_mois_facture_avec_son_temoin(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'F-S7', '2026-03', 70000, 5000, 75000)
    mars = _lire('2026-03-01', '2026-03-31')
    assert mars['ttc'] == 75000
    assert mars['temoins']['sans_date'] == {'nb': 1, 'montant': 75000, 'mois': ['2026-03']}
    assert _lire('2026-02-01', '2026-02-28')['ttc'] == 0 and _lire('2026-04-01', '2026-04-30')['ttc'] == 0
    assert _lire(2026)['temoins']['sans_date']['nb'] == 1 and _lire(2025)['temoins']['sans_date']['nb'] == 0

def test_s7_la_preparation_dit_ce_qui_est_compte_au_mois_facture(base):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    _flux(base, 'F-S7P', '2026-03', 70000, 5000, 75000)
    d = get_preparation_fiscale(SOC, 2026)
    assert d['loyers_encaisses'] == 75000
    assert d['loyers_encaisses_sans_date'] == {'nb': 1, 'montant': 75000, 'mois': ['2026-03']}
    assert d['loyers_encaisses_a_confirmer']['nb'] == 0
    assert any(f'compte(s) au mois facture faute de date de paiement ({euros_fr(75000)})' in a for a in d['alertes'])
    csv = construire_export_csv(SOC, 2026)
    assert 'Loyers;Encaisses en 2026 (loyers et provisions, date de paiement);75000;750.00' in csv
    assert 'Loyers;Dont comptes au mois facture faute de date;75000;750.00' in csv
    assert 'a confirmer' not in csv

def test_s8_date_d_encaissement_d_une_autre_annee_n_est_pas_une_preuve(base):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import construire_export_csv, get_preparation_fiscale
    _flux(base, 'F-S8', '2025-12', 70000, 5000, 75000, date_enc='2026-01-10')
    assert _lire(2025)['ttc'] == 75000 and _lire(2026)['ttc'] == 0
    t = _lire(2025)['temoins']['a_confirmer']
    assert (t['nb'], t['montant'], t['mois']) == (1, 75000, ['2025-12']) and t['motifs'][MOTIF_DATE] == 1
    assert _lire(2025)['temoins']['sans_date']['nb'] == 0
    assert _lire(2026)['temoins']['a_confirmer']['nb'] == 0
    d = get_preparation_fiscale(SOC, 2025)
    assert d['loyers_encaisses_a_confirmer']['nb'] == 1
    assert any(f'faute de preuve de paiement ({euros_fr(75000)})' in a for a in d['alertes'])
    assert 'Loyers;Dont comptes au mois facture a confirmer (preuve de paiement absente);75000;750.00' \
        in construire_export_csv(SOC, 2025)

def test_date_d_encaissement_de_la_meme_annee_est_retenue_au_jour_pres(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'F-S3A', '2026-01', 70000, 5000, 75000, date_enc='2026-02-03')
    assert _lire('2026-01-01', '2026-01-31')['ttc'] == 0 and _lire('2026-02-01', '2026-02-28')['ttc'] == 75000
    assert _lire(2026)['temoins']['sans_date']['nb'] == 0 and _lire(2026)['temoins']['a_confirmer']['nb'] == 0

def test_preuve_de_montant_different_reste_au_mois_facture(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-MD', '2025-12', 70000, 5000, 75000)
    _banque(base, f, '2026-01-05', 10000)
    assert _lire(2025)['ttc'] == 75000 and _lire(2026)['ttc'] == 0
    t = _lire(2025)['temoins']['a_confirmer']
    assert t['nb'] == 1 and t['motifs'][MOTIF_MONTANT] == 1

def test_s9_banque_et_detail_du_meme_total_comptes_une_fois(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-S9', '2025-12', 70000, 5000, 75000)
    _banque(base, f, '2026-01-05', 75000)
    _detail(base, f, '2025-12-20', 75000)
    assert _lire(2026)['ttc'] == 75000 and _lire(2025)['ttc'] == 0

def test_s10_flux_archive_exclu(base):
    """Documentation retirée de la version publique."""
    f = _flux(base, 'F-S10', '2026-02', 70000, 5000, 75000, archive=1)
    _banque(base, f, '2026-02-05', 75000)
    assert _lire(2026)['ttc'] == 0

def test_encaisse_societe_filtre_un_bien_et_une_societe(base):
    """Documentation retirée de la version publique."""
    _bien(base, B2)
    _locataire(base, 'LOC-C5-2', B2)
    _societe(base, 'SOC-C5-AUTRE')
    _bien(base, 'BIEN-C5-AUTRE', 'SOC-C5-AUTRE')
    _locataire(base, 'LOC-C5-AUTRE', 'BIEN-C5-AUTRE')
    for idf, loc, m in (('F-B1', 'LOC-C5', 1000), ('F-B2', 'LOC-C5-2', 2000), ('F-AUTRE', 'LOC-C5-AUTRE', 4000)):
        f = _flux(base, idf, '2026-02', m, 0, m, loc=loc)
        _banque(base, f, '2026-02-05', m)
    assert _lire(2026)['ttc'] == 3000
    assert _lire(2026, id_bien=B1)['ttc'] == 1000 and _lire(2026, id_bien=B2)['ttc'] == 2000
    assert _lire(2026, id_soc='SOC-C5-AUTRE')['ttc'] == 4000

def test_periode_invalide_est_refusee_clairement(base):
    for debut, fin in (('2026-02-01', '2026-01-31'), ('2026-13-01', '2026-12-31'), ('2026-1-1', '2026-12-31'),
                       (None, '2026-12-31')):
        with pytest.raises(ValueError, match='periode invalide'):
            encaisse_par_periode([], debut, fin)

def _semer_ingrat(db):
    _societe(db)
    _bien(db)
    _locataire(db, 'LOC-C5')

    f = _flux(db, 'F-I1', '2025-12', 33333, 1667, 35000)
    _detail(db, f, '2025-12-30', 11111)
    _detail(db, f, '2026-01-03', 11111)
    _detail(db, f, '2026-01-20', 12778)

    f = _flux(db, 'F-I2', '2026-01', 70000, 5000, 75000)
    for date, m in (('2026-01-05', 1), ('2026-01-15', 17499), ('2026-02-01', 28888), ('2026-02-02', 28612)):
        _detail(db, f, date, m)

    f = _flux(db, 'F-I3', '2026-02', 70000, 5000, -3333)
    _banque(db, f, '2026-03-09', -3333)

    _flux(db, 'F-I4', '2026-03', 0, 0, 5000, date_enc='2026-03-04')

    _flux(db, 'F-I5', '2026-04', 66667, 8333, 75000)
    _flux(db, 'F-I6', '2026-06', 66667, 8333, 75000, date_enc='2025-12-31')
    f = _flux(db, 'F-I7', '2025-12', 66667, 8333, 75000)
    _banque(db, f, '2026-01-05', 1)

@pytest.mark.parametrize('annee', [2025, 2026])
@pytest.mark.parametrize('decoupage', [_mois_de, _trimestres_de], ids=['mois', 'trimestres'])
def test_s11_identite_somme_des_periodes_egale_l_annee(db_test, annee, decoupage):
    """Documentation retirée de la version publique."""
    from db.core import fetchall
    _semer_ingrat(db_test)
    rows = fetchall("SELECT * FROM flux_financiers WHERE archive = 0")
    annuel = repartir_pour_annee(rows, annee)
    total = {'loyer': 0, 'provisions': 0, 'sans_nb': 0, 'sans_montant': 0, 'conf_nb': 0, 'conf_montant': 0}
    for debut, fin in decoupage(annee):
        r = encaisse_par_periode(rows, debut, fin)
        total['loyer'] += r['loyer']
        total['provisions'] += r['provisions']
        total['sans_nb'] += r['temoins']['sans_date']['nb']
        total['sans_montant'] += r['temoins']['sans_date']['montant']
        total['conf_nb'] += r['temoins']['a_confirmer']['nb']
        total['conf_montant'] += r['temoins']['a_confirmer']['montant']
    assert total == {'loyer': annuel['loyers_bruts'], 'provisions': annuel['provisions'],
                     'sans_nb': annuel['sans_date']['nb'], 'sans_montant': annuel['sans_date']['montant'],
                     'conf_nb': annuel['a_confirmer']['nb'], 'conf_montant': annuel['a_confirmer']['montant']}

    assert annuel['loyers_bruts'] + annuel['provisions'] != 0
    assert encaisse_societe(SOC, annee)['loyer'] == annuel['loyers_bruts']
    assert encaisse_societe(SOC, annee)['provisions'] == annuel['provisions']

def test_s11_le_semis_ingrat_a_bien_des_temoins_et_des_arrondis(db_test):
    """Documentation retirée de la version publique."""
    _semer_ingrat(db_test)
    r = encaisse_societe(SOC, 2026)
    assert r['temoins']['sans_date']['mois'] == ['2026-04']
    assert r['temoins']['a_confirmer']['nb'] == 1 and r['temoins']['a_confirmer']['motifs'][MOTIF_DATE] == 1
    assert encaisse_societe(SOC, 2025)['temoins']['a_confirmer']['motifs'][MOTIF_MONTANT] == 1
    assert (11111 * 33333) % 35000 != 0

ANCIENS = ('Total loyers encaisses sur l annee', 'Total provisions charges encaissees sur l annee')
NOUVEAUX = ('Loyers factures sur l annee : part encaissee a ce jour',
            'Provisions facturees sur l annee : part encaissee a ce jour')

def test_csv_du_controle_comptable_dit_ce_qu_il_montre_service_et_route(app_test, db_test):
    """Documentation retirée de la version publique."""
    from services.comptabilite_controle import synthese_entite
    from services.export_csv_service import generer_csv_comptabilite_controle
    _semer_complet(db_test, 'S-IR', 'IR')
    synthese = synthese_entite('S-IR', 2026)
    csv_service, _nom = generer_csv_comptabilite_controle(synthese, 'S-IR', 2026)
    csv_route = app_test.get('/comptabilite-controle/export.csv?id_societe=S-IR&annee=2026').data.decode('utf-8')
    for contenu in (csv_service, csv_route):
        for nouveau in NOUVEAUX:
            assert nouveau in contenu
        for ancien in ANCIENS:
            assert ancien not in contenu

    ligne = [l for l in csv_service.splitlines() if NOUVEAUX[0] in l]
    assert len(ligne) == 1 and ';210000;' in ligne[0]
    assert [l for l in csv_route.splitlines() if NOUVEAUX[0] in l][0].split(';')[6] == '210000'
