# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import calendar
import html

import pytest

from services import controle_tva as ct
from tests.test_suites_s6_tva_formule import (  # noqa: F401  (les fixtures `base` et `app_test` viennent de ces modules)
    T1, T2, T3, T4, base, ca3, compta, ecran, etat, semer_ca3_sql, semer_compta_sql)

EXERCICE = {'date_debut': '2025-07-01', 'date_fin': '2026-06-30'}
MOIS = [(2025, m) for m in range(7, 13)] + [(2026, m) for m in range(1, 7)]

def periode(a, m):
    return (f'{a:04d}-{m:02d}-01', f'{a:04d}-{m:02d}-{calendar.monthrange(a, m)[1]:02d}')

def ca3_mensuelle(ident, a, m, deposee, l5b=0, lignes=True):
    """Documentation retirée de la version publique."""
    c = ca3(ident, periode(a, m), deposee, 0, 0, 0, 0, 0, 0, deposee, l5b=l5b)
    if not lignes:
        c.update({'l15_euros': None, 'l5b_euros': None, 'l21_euros': None, 'l2c_euros': None})
    return c

def controle(comptas, ca3s):
    return ct.controle_exercice(EXERCICE, 'mensuelle', comptas, ca3s, [])

def cas_a():
    """Documentation retirée de la version publique."""
    comptas, ca3s = [], []
    for i, (a, m) in enumerate(MOIS, start=1):
        c, d, l5b = (100, 150, 50) if (a, m) == (2025, 7) else (150, 150, 50) if (a, m) == (2025, 8) else (100, 100, 0)
        comptas.append(compta(i, periode(a, m), c * 100))
        ca3s.append(ca3_mensuelle(i, a, m, d, l5b=l5b))
    return comptas, ca3s

def cas_b():
    """Documentation retirée de la version publique."""
    comptas, ca3s = [], []
    for i, (a, m) in enumerate(MOIS, start=1):
        if (a, m) == (2025, 7):
            comptas.append(compta(i, periode(a, m), 10000))
            ca3s.append(ca3_mensuelle(i, a, m, 150, l5b=50))
        elif (a, m) == (2025, 9):
            comptas.append(compta(i, periode(a, m), 10030))
            ca3s.append(ca3_mensuelle(i, a, m, 100, lignes=False))
        else:
            comptas.append(compta(i, periode(a, m), 10000))
            ca3s.append(ca3_mensuelle(i, a, m, 100))
    return comptas, ca3s

def cas_c():
    """Documentation retirée de la version publique."""
    ca3s = []
    for i, (a, m) in enumerate(MOIS, start=1):
        ca3s.append(ca3_mensuelle(i, a, m, 150, l5b=50) if (a, m) == (2025, 8)
                    else ca3_mensuelle(i, a, m, 150) if (a, m) == (2025, 10) else ca3_mensuelle(i, a, m, 100))
    return [compta(1, (EXERCICE['date_debut'], EXERCICE['date_fin']), 125000)], ca3s

def test_cor_is_s3_c2_cas_a_regularisation_5b_comptabilisee_dans_son_mois_n_est_plus_rouge():
    r = controle(*cas_a())
    assert [p.ecarts.comptabilisee_deposee for p in r.periodes if p.ecarts.comptabilisee_deposee] == [-5000]
    assert not any(p.ecarts.comptabilisee_deposee not in (None, 0) and not p.ecart_arrondi and not p.ecart_explique
                   for p in r.periodes)
    assert r.cumul.ecarts.comptabilisee_deposee == -5000 and r.cumul.hors_periode == 10000
    assert r.cumul.ecart_arrondi is False and r.cumul.ecart_explique is False
    assert r.ecart_rouge is False
    assert r.cumul.ecart_controle_par_periode is True

def test_cor_is_s3_c2_cas_b_une_ca3_sans_lignes_hors_periode_donne_non_verifiable_pas_rouge():
    r = controle(*cas_b())
    assert r.cumul.hors_periode is None
    assert r.cumul.ecarts.comptabilisee_deposee == -4970
    assert r.ecart_rouge is False
    assert r.cumul.ecart_controle_par_periode is True

def test_cor_is_s3_c2_f1_est_inchange_juillet_explique_et_septembre_arrondi():
    r = controle(*cas_b())
    juillet = next(p for p in r.periodes if p.debut == '2025-07-01')
    septembre = next(p for p in r.periodes if p.debut == '2025-09-01')
    assert juillet.ecart_explique is True and juillet.ecart_arrondi is False
    assert septembre.ecart_arrondi is True and septembre.ecart_explique is False

def test_cor_is_s3_c2_temoin_une_periode_rouge_garde_le_cumul_rouge():
    comptas, ca3s = cas_a()
    comptas[3] = compta(4, periode(2025, 10), 10000)
    ca3s[3] = ca3_mensuelle(4, 2025, 10, 130)
    r = controle(comptas, ca3s)
    assert r.periodes[3].ecarts.comptabilisee_deposee == -3000
    assert r.ecart_rouge is True and getattr(r.cumul, 'ecart_controle_par_periode', False) is False

def test_cor_is_s3_c2_temoin_une_comptabilisee_sans_ca3_garde_le_cumul_rouge():
    comptas, ca3s = cas_a()
    del ca3s[5]
    r = controle(comptas, ca3s)
    assert getattr(r.cumul, 'ecart_controle_par_periode', False) is False
    assert r.ecart_rouge is True

def test_cor_is_s3_c2_cas_c_mode_annuel_garde_son_etat_explique_non_verifiable_sans_rouge():
    r = controle(*cas_c())
    assert [p.ecarts.comptabilisee_deposee for p in r.periodes] == [None] * 12
    assert r.cumul.ecarts.comptabilisee_deposee == -5000 and r.cumul.hors_periode == 5000
    assert r.cumul.ecart_explique is True and r.cumul.explique_non_verifiable is True
    assert getattr(r.cumul, 'ecart_controle_par_periode', False) is False
    assert r.ecart_rouge is False

def semer_cas_page(db, l5b_t1, compta_annuelle=None):
    """Documentation retirée de la version publique."""
    semer_ca3_sql(db, T1, 500, 200, 0, 0, 0, 0, 0, 300, l5b=l5b_t1)
    semer_ca3_sql(db, T2, 100, 450, 0, 350, 200, 0, 150, 0)
    semer_ca3_sql(db, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=40)
    semer_ca3_sql(db, T4, 100, 380, 0, 280, 0, 80, 200, 0)
    if compta_annuelle is not None:
        semer_compta_sql(db, ('2025-01-01', '2025-12-31'), compta_annuelle)
        return
    for p, m in zip((T1, T2, T3, T4), (30000, -35000, 26000, -28000)):
        semer_compta_sql(db, p, m)

def test_cor_is_s3_c2_page_cas_a_affiche_un_etat_neutre_et_pas_le_paragraphe_du_seuil(base, app_test):
    semer_cas_page(base, 100)
    page = ecran(app_test)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'par_periode' and 'Chaque période est contrôlée' in texte and "aucune période n'est en écart" not in texte
    assert texte.startswith('-40,00')
    assert [etat(page, 'p%d-ecart-comptabilisee-deposee' % k)[0] for k in (1, 2, 3, 4)] == ['egal', 'egal', 'explique', 'egal']
    assert 'data-etat="ecart"' not in page
    assert 'data-testid="tva-seuil-arrondi"' not in page

def test_cor_is_s3_c2_page_cas_c_dit_explication_et_non_arrondi(base, app_test):
    semer_cas_page(base, 0, compta_annuelle=-7000)
    page = ecran(app_test)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'explique'
    assert 'explication non vérifiable par période : contrôlez chaque déclaration de TVA' in texte
    assert 'arrondi non vérifiable par période' not in page

import re
from datetime import date

from tests.ec1a_outils import sql

SOC_IS = 'SCI-IS-S3'

def semer_societe_avec_bien(db, ident=SOC_IS, regime='IS', regime_2026='2065-IS', cloture='30/06'):
    bien = 'LOT-' + ident
    sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, regime_fiscal_2026, forme_juridique, siren, archive, "
            "date_cloture_exercice, assujetti_tva) VALUES (?, 'SCI fictive S3', ?, ?, 'SCI', '000000000', 0, ?, 1)",
        (ident, regime, regime_2026, cloture))
    sql(db, "INSERT INTO associes (id_associe, id_societe, nom_complet, nb_parts, pourcentage, date_entree, statut) "
            "VALUES (?, ?, 'Associé fictif', 100, 100, '2000-01-01', 'Actif')", ('A-' + ident, ident))
    sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, usage_bien, "
            "type_lot, archive, annee_construction, taux_tva) VALUES (?, ?, '1 rue fictive', 100000, 0, 40.0, 'commercial', "
            "'Local', 0, 1980, 20)", (bien, ident))
    sql(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'ht', ?)", ('tva_nature_loyer:' + bien, ident))
    sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire, "
            "loyer_hc_bail, charges_bail, archive) VALUES (?, 'Locataire fictif', ?, '2025-07-01', 'Actif', 100000, 0, 0)",
        ('L-' + ident, bien))
    for a, m in MOIS:
        mois = f'{a:04d}-{m:02d}'
        sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
                "total_appele, total_encaisse_reel, date_encaissement, statut_paiement, archive, remise_base, remise_taxe) "
                "VALUES (?, ?, ?, 100000, 0, 100000, 100000, ?, 'Soldé', 0, 0, 0)",
            (f'F-{ident}-{mois}', mois, 'L-' + ident, mois + '-05'))
    sql(db, "INSERT INTO amortissements (id_amort, id_bien, type_amort, libelle, valeur_origine, duree_annees, date_debut, "
            "cumul_amorti, statut) VALUES (?, ?, 'Agencements', 'Agencement fictif', 1200000, 4, '2026-01-01', 0, 'En cours')",
        ('AM-' + ident, bien))
    depense(db, 'D-ASSU-' + ident, '2025-10-15', 'Assurance', 180000, ident, bien)
    return bien

def depense(db, ident, jour, categorie, montant, id_societe, id_bien, tva=None, nom=None):
    sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
            "archive, montant_tva_deductible, facture_au_nom) VALUES (?, ?, ?, 'fictive', ?, ?, ?, 0, 0, ?, ?)",
        (ident, jour, categorie, montant, id_societe, id_bien, tva, nom))

def totaux_synthese(annee, id_societe=SOC_IS):
    from db.fiscal.par_regime import get_synthese_fiscale_v2
    return get_synthese_fiscale_v2(annee, id_societe)['societes'][0]['totaux']

@pytest.fixture
def base_is(db_test):
    semer_societe_avec_bien(db_test)
    return db_test

def test_cor_is_s3_c7_dotation_de_l_exercice_et_non_de_l_annee_civile(base_is):
    from db.fiscal_preparation import get_preparation_fiscale
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['amortissements'] == 150000
    assert dossier['exercice']['debut'] == '2025-07-01' and dossier['exercice']['fin'] == '2026-06-30'

def test_cor_is_s3_c7_depenses_et_loyers_de_l_exercice_egaux_a_la_synthese_par_regime(base_is):
    from db.fiscal_preparation import get_preparation_fiscale

    sql(base_is, "UPDATE flux_financiers SET date_encaissement = '2026-07-05' WHERE id_transaction = ?",
        ('F-%s-2026-06' % SOC_IS,))
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['depenses_total'] == 180000 and dossier['loyers_encaisses'] == 1100000
    synthese = totaux_synthese(2026)
    assert synthese['loyers_bruts'] == 1200000
    assert dossier['loyers_encaisses'] != synthese['loyers_bruts']
    assert dossier['depenses_total'] == synthese['charges_deductibles']
    assert dossier['amortissements'] == synthese['amortissements']
    avant = get_preparation_fiscale(SOC_IS, 2025)
    assert avant['depenses_total'] == 0 and avant['loyers_encaisses'] == 0 and avant['amortissements'] == 0

def test_cor_is_s3_c7_depense_hors_taxe_quand_la_facture_est_au_nom_de_l_entite(base_is):
    from db.fiscal_preparation import get_preparation_fiscale
    depense(base_is, 'D-ENT', '2026-03-10', 'Entretien', 120000, SOC_IS, 'LOT-' + SOC_IS, tva=20000, nom='entite')
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['depenses_total'] == 180000 + 100000
    assert dossier['depenses_total'] == totaux_synthese(2026)['charges_deductibles']

def test_cor_is_s3_c7_statut_n_annonce_plus_aucune_depense_quand_l_exercice_en_a(base_is):
    from db.fiscal_preparation import get_preparation_fiscale
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert not any('Aucune depense' in m for m in dossier['manques'])
    assert 'sans_depense' not in [d['code'] for d in dossier['details_manques']]

def test_cor_is_s3_c7_export_csv_suit_le_dossier(base_is):
    from db.fiscal_preparation import construire_export_csv
    csv = construire_export_csv(SOC_IS, 2026)
    assert "Amortissements;Dotation totale de l'exercice;150000;1500.00" in csv
    assert 'Entete;Exercice;Exercice du 01/07/2025 au 30/06/2026' in csv
    assert 'Depenses;Assurance;non;180000;1800.00' in csv

def texte_page(client, url):
    html = client.get(url).get_data(as_text=True)
    return re.sub(r'\s+', ' ', re.sub(r'(?s)<[^>]+>', ' ', re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', html))).replace('&#39;', "'")

def test_cor_is_s3_c7_page_du_dossier_dit_l_exercice_et_les_montants_de_l_exercice(base_is, app_test):
    texte = texte_page(app_test, '/fiscal/preparation?annee=2026')
    assert 'Exercice du 01/07/2025 au 30/06/2026' in texte
    assert re.search(r"Amortissements de l'exercice 1\s?500,00", texte)
    assert re.search(r"Dépenses de l'exercice 1\s?800,00", texte)
    assert re.search(r"Loyers encaissés de l'exercice 12\s?000,00", texte)
    assert not re.search(r'(Amortissements|Dépenses|Loyers encaissés) 2026', texte)

def test_cor_is_s3_c7_fiche_du_bien_affiche_la_dotation_de_l_exercice_qui_contient_le_jour(base_is, app_test, monkeypatch):
    import routes.biens as routes_biens
    monkeypatch.setattr(routes_biens, '_aujourdhui', lambda: date(2026, 3, 1))
    texte = texte_page(app_test, '/biens/LOT-%s/amortissement' % SOC_IS)
    assert "Dotation de l'exercice du 01/07/2025 au 30/06/2026" in texte
    assert re.search(r"Total de l'exercice du 01/07/2025 au 30/06/2026 1\s?500,00", texte)
    monkeypatch.setattr(routes_biens, '_aujourdhui', lambda: date(2026, 9, 1))
    texte = texte_page(app_test, '/biens/LOT-%s/amortissement' % SOC_IS)
    assert "Dotation de l'exercice du 01/07/2026 au 30/06/2027" in texte
    assert re.search(r"Total de l'exercice du 01/07/2026 au 30/06/2027 3\s?000,00", texte)

def test_cor_is_s3_c7_temoin_lmnp_et_ir_ne_changent_pas(db_test, app_test, monkeypatch):
    from db.fiscal import calculer_amortissements
    from db.fiscal_preparation import get_preparation_fiscale
    import routes.biens as routes_biens
    bien_lmnp = semer_societe_avec_bien(db_test, 'SCI-LMNP-S3', regime='LMNP', regime_2026='LMNP-BIC', cloture='')
    bien_ir = semer_societe_avec_bien(db_test, 'SCI-IR-S3', regime='IR', regime_2026='2072-IR', cloture='')
    depense(db_test, 'D-CIV-LMNP', '2026-03-10', 'Entretien', 50000, 'SCI-LMNP-S3', bien_lmnp)
    depense(db_test, 'D-CIV-IR', '2026-03-10', 'Entretien', 50000, 'SCI-IR-S3', bien_ir)
    lmnp = get_preparation_fiscale('SCI-LMNP-S3', 2026)
    assert lmnp['amortissements'] == calculer_amortissements(bien_lmnp, 2026)['total_dotation'] == 300000
    assert 'exercice' not in lmnp and lmnp['depenses_total'] == 50000
    assert lmnp['loyers_encaisses'] == 600000
    ir = get_preparation_fiscale('SCI-IR-S3', 2026)
    assert 'exercice' not in ir and ir['amortissements'] == 0 and ir['depenses_total'] == 50000
    assert ir['loyers_encaisses'] == 600000
    monkeypatch.setattr(routes_biens, '_aujourdhui', lambda: date(2026, 3, 1))
    for bien in (bien_lmnp, bien_ir):
        texte = texte_page(app_test, '/biens/%s/amortissement' % bien)
        assert 'Dotation 2026' in texte and "de l'exercice" not in texte
        assert re.search(r'Total 2026 3\s?000,00', texte)

def test_cor_is_s3_corr_a_motif_du_credit_quand_la_periodicite_n_est_pas_choisie():
    comptas, ca3s = cas_a()
    cumul = ct.controle_exercice(EXERCICE, None, comptas, ca3s, []).cumul
    assert (cumul.credit_impute_entrant, cumul.credit_a_reporter_sortant) == (None, None)
    assert cumul.motif_credit_entrant == cumul.motif_credit_sortant == 'à renseigner : périodicité de la TVA non choisie'

@pytest.mark.parametrize('nom, attendu', [('entite', 180000 + 100600), (None, 180000 + 120700)])
def test_cor_is_s3_corr_b_dossier_et_synthese_donnent_le_meme_montant_avec_et_sans_facture_au_nom(base_is, nom, attendu):
    from db.fiscal_preparation import get_preparation_fiscale

    depense(base_is, 'D-TVA', '2026-03-10', 'Entretien', 120700, SOC_IS, 'LOT-' + SOC_IS, tva=20100, nom=nom)
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['depenses_total'] == attendu
    assert dossier['depenses_total'] == totaux_synthese(2026)['charges_deductibles']

def test_cor_is_s3_corr_c_depenses_recuperables_identiques_dans_le_dossier_et_la_synthese(base_is):
    from db.fiscal_preparation import get_preparation_fiscale
    avant = get_preparation_fiscale(SOC_IS, 2026)['depenses_total']
    assert avant == 180000
    sql(base_is, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, "
                 "archive) VALUES ('D-RECUP', '2026-03-10', 'Entretien', 'refacturée', 50000, ?, ?, 1, 0)",
        (SOC_IS, 'LOT-' + SOC_IS))
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['depenses_total'] == 180000
    assert totaux_synthese(2026)['charges_deductibles'] == 180000

def test_cor_is_s3_corr_d_la_cellule_non_verifiable_est_presente_puis_aucun_rouge(base, app_test):

    semer_ca3_sql(base, T1, 500, 200, 0, 0, 0, 0, 0, 300, l5b=100)
    semer_ca3_sql(base, T2, 100, 450, 0, 350, 200, 0, 150, 0, l15=None, l5b=None, l21=None, l2c=None)
    semer_ca3_sql(base, T3, 400, 250, 150, 0, 0, 0, 0, 150, l15=40)
    semer_ca3_sql(base, T4, 100, 380, 0, 280, 0, 80, 200, 0)
    for p, m in zip((T1, T2, T3, T4), (30000, -35000, 26000, -28000)):
        semer_compta_sql(base, p, m)
    page = ecran(app_test)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'par_periode_non_verifiable'
    assert 'Total non vérifiable : il manque à la déclaration de TVA de T2 2025 les lignes 15, 5B, 21 et 2C.' in texte
    assert 'Chaque période est contrôlée : voyez le détail par période.' in texte
    assert texte.startswith('-40,00')
    assert 'data-etat="ecart"' not in page
    assert 'data-testid="tva-seuil-arrondi"' not in page

from tests.test_suites_s6_tva_formule import NBSP as NBSP_T8

def spec_t8(c=10000, d=100, l15=0, l5b=0, l21=0, l2c=0, lignes=True):
    """Documentation retirée de la version publique."""
    return dict(c=c, d=d, l15=l15, l5b=l5b, l21=l21, l2c=l2c, lignes=lignes)

def specs_t8(modifs):
    """Documentation retirée de la version publique."""
    return [modifs.get(k) or spec_t8() for k in range(12)]

def modele_t8(specs):
    comptas, ca3s = [], []
    for k, ((a, m), s) in enumerate(zip(MOIS, specs), start=1):
        comptas.append(compta(k, periode(a, m), s['c']))
        c = ca3(k, periode(a, m), s['d'], 0, 0, 0, 0, 0, 0, s['d'], l15=s['l15'], l5b=s['l5b'], l21=s['l21'], l2c=s['l2c'])
        if not s['lignes']:
            c.update({'l15_euros': None, 'l5b_euros': None, 'l21_euros': None, 'l2c_euros': None})
        ca3s.append(c)
    return comptas, ca3s

def page_t8(base, app_test, specs):
    """Documentation retirée de la version publique."""
    sql(base, "UPDATE parametres SET valeur = 'mensuelle' WHERE cle = 'tva_periodicite'")
    for k, s in enumerate(specs, start=1):
        p = periode(2025, k)
        lignes = (s['l15'], s['l5b'], s['l21'], s['l2c']) if s['lignes'] else (None, None, None, None)
        semer_ca3_sql(base, p, s['d'], 0, 0, 0, 0, 0, 0, s['d'], *lignes)
        semer_compta_sql(base, p, s['c'])
    return ecran(app_test)

def test_cor_is_s3_t8_m03_cumul_sans_ecart_ne_leve_pas_le_drapeau_par_periode():

    specs = [spec_t8(c=(101 + k) * 100, d=101 + k) for k in range(12)]
    r = controle(*modele_t8(specs))
    assert [p.ecarts.comptabilisee_deposee for p in r.periodes] == [0] * 12
    assert r.cumul.ecarts.comptabilisee_deposee == 0
    assert r.cumul.ecart_controle_par_periode is False
    assert r.ecart_rouge is False

def test_cor_is_s3_t8_m11b_page_e_inconnu_rend_l_etat_non_verifiable_avec_le_cumul_signe(base, app_test):

    page = page_t8(base, app_test, specs_t8({0: spec_t8(d=150, l5b=50), 2: spec_t8(c=10030, lignes=False)}))
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'par_periode_non_verifiable'
    assert texte.startswith('-49,70' + NBSP_T8 + '€ <small>Total non vérifiable : il manque à la déclaration de TVA de mars 2025 '
                            'les lignes 15, 5B, 21 et 2C.')
    assert 'Chaque période est contrôlée : voyez le détail par période.' in texte
    assert etat(page, 'p1-ecart-comptabilisee-deposee')[0] == 'explique'
    assert etat(page, 'p3-ecart-comptabilisee-deposee') == ('arrondi', '+0,30' + NBSP_T8 + '€ <small>écart d\'arrondi (658/758, R-008) '
                                                            '— moins de 1 € par déclaration de TVA : seuil du logiciel (R-096)</small>')
    assert 'data-etat="ecart"' not in page

def test_cor_is_s3_t8_m12_cumul_positif_controle_par_periode_affiche_le_signe_plus(base, app_test):

    specs = specs_t8({0: spec_t8(c=15000, l21=50), 1: spec_t8(l21=50)})
    r = controle(*modele_t8(specs))
    assert r.cumul.ecarts.comptabilisee_deposee == 5000 and r.cumul.hors_periode == -10000
    assert r.cumul.ecart_arrondi is False and r.cumul.ecart_explique is False
    assert r.cumul.ecart_controle_par_periode is True and r.ecart_rouge is False
    page = page_t8(base, app_test, specs)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'par_periode'
    assert texte.startswith('+50,00' + NBSP_T8 + '€ <small>Chaque période est contrôlée')
    assert 'data-etat="ecart"' not in page

def test_cor_is_s3_t8_m05_cumul_d_arrondi_verifie_reste_arrondi_et_pas_par_periode(base, app_test):

    specs = specs_t8({1: spec_t8(c=10040)})
    r = controle(*modele_t8(specs))
    assert r.cumul.ecarts.comptabilisee_deposee == 40
    assert r.cumul.ecart_arrondi is True and r.cumul.ecart_explique is False
    assert r.cumul.ecart_controle_par_periode is False and r.ecart_rouge is False
    assert getattr(r.cumul, 'arrondi_non_verifiable', False) is False
    page = page_t8(base, app_test, specs)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'arrondi'
    assert texte.startswith('+0,40' + NBSP_T8 + '€ <small>écart d\'arrondi (658/758, R-008)') and 'non vérifiable' not in texte
    assert 'Chaque période est contrôlée' not in page

def test_cor_is_s3_t8_m06_cumul_explique_verifie_reste_explique_et_pas_par_periode(base, app_test):

    specs = specs_t8({3: spec_t8(d=130, l5b=30)})
    r = controle(*modele_t8(specs))
    assert r.cumul.ecarts.comptabilisee_deposee == -3000 and r.cumul.hors_periode == 3000
    assert r.cumul.ecart_explique is True and r.cumul.ecart_arrondi is False
    assert r.cumul.ecart_controle_par_periode is False and r.ecart_rouge is False
    assert getattr(r.cumul, 'explique_non_verifiable', False) is False
    page = page_t8(base, app_test, specs)
    statut, texte = etat(page, 'ecart-comptabilisee-deposee')
    assert statut == 'explique'
    assert texte.startswith('-30,00' + NBSP_T8 + '€ <small>expliqué par les lignes hors période de la déclaration de TVA (15, 5B, 21, 2C : 30,00')
    assert 'explication non vérifiable' not in texte and 'Chaque période est contrôlée' not in page

def champs_obligatoires_t9(page):
    """Documentation retirée de la version publique."""
    noms = set()
    for balise in re.findall(r'<(?:input|select|textarea)\b[^>]*>', page):
        if re.search(r'\srequired\b', balise):
            noms.update(re.findall(r'\sname="([^"]+)"', balise))
    return noms

def poster_t9(client, url, donnees, listes):
    """Documentation retirée de la version publique."""
    page = client.get(url).get_data(as_text=True)
    manquants = champs_obligatoires_t9(page) - set(donnees) - {'csrf_token'}
    assert not manquants, f'champs obligatoires non fournis : {manquants}'
    for nom in listes:
        assert f'<option value="{donnees[nom]}"' in page, f'valeur proposée absente : {nom} = {donnees[nom]}'
    reponse = client.post(url, data=donnees)
    if reponse.status_code == 200 and 'Exercice déjà déclaré' in reponse.get_data(as_text=True):

        question = reponse.get_data(as_text=True)
        suite = {}
        for balise in re.findall(r'<input\b[^>]*>', question):
            nom, valeur = re.search(r'\sname="([^"]*)"', balise), re.search(r'\svalue="([^"]*)"', balise)
            if nom and valeur and 'type="hidden"' in balise and nom.group(1) != 'csrf_token':
                suite[nom.group(1)] = html.unescape(valeur.group(1))
        radios = re.findall(r'type="radio" name="(reponse__[^"]+)" id="[^"]*" value="ne_sait_pas"', question)
        assert radios, 'la question ne propose pas « Je ne sais pas »'
        suite.update({nom: 'ne_sait_pas' for nom in radios})
        reponse = client.post(url, data=suite)
    assert reponse.status_code == 302, reponse.get_data(as_text=True)[:3000]

def loyer_t9(ident, mois, montant, jour):
    return {'id_transaction': ident, 'mois_facturation': mois, 'id_locataire': 'L-' + SOC_IS, 'loyer_hc_appele': montant,
            'charges_appelees': '0', 'total_encaisse_reel': montant, 'date_encaissement': jour, 'type_document': 'Quittance',
            'notes_paiement': ''}

def depense_t9(libelle, montant, jour):
    return {'date_depense': jour, 'montant': montant, 'categorie': 'Frais de gestion', 'libelle': libelle,
            'id_societe': SOC_IS, 'id_bien': 'LOT-' + SOC_IS, 'fournisseur': '', 'reference': '', 'sans_numero': '1', 'notes': '',
            'recuperable': '0', 'id_ligne_bancaire': ''}

def test_cor_is_s3_t9_m28a_le_premier_jour_de_l_exercice_est_compte_la_veille_non(base_is, app_test):
    """Documentation retirée de la version publique."""
    from db.fiscal_preparation import get_preparation_fiscale
    sql(base_is, "INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES ('annee_plancher_saisie', '2025', '')")
    for donnees in (loyer_t9('F-T9-0630', '2025-05', '555.00', '2025-06-30'), loyer_t9('F-T9-0701', '2025-06', '777.00', '2025-07-01')):
        poster_t9(app_test, '/flux/ajouter', donnees, ['id_locataire'])
    for donnees in (depense_t9('Témoin T9 veille', '456.78', '2025-06-30'), depense_t9('Premier jour T9', '345.67', '2025-07-01')):
        poster_t9(app_test, '/depenses/ajouter', donnees, ['id_societe', 'id_bien', 'categorie'])
    assert sql(base_is, "SELECT id_transaction, date_encaissement, total_encaisse_reel FROM flux_financiers "
                        "WHERE id_transaction LIKE 'F-T9-%' ORDER BY id_transaction") == [('F-T9-0630', '2025-06-30', 55500),
                                                                                         ('F-T9-0701', '2025-07-01', 77700)]
    assert sql(base_is, "SELECT libelle, date_depense, montant FROM depenses WHERE libelle LIKE '%T9%' ORDER BY date_depense") == [
        ('Témoin T9 veille', '2025-06-30', 45678), ('Premier jour T9', '2025-07-01', 34567)]
    dossier = get_preparation_fiscale(SOC_IS, 2026)
    assert dossier['exercice']['debut'] == '2025-07-01' and dossier['exercice']['fin'] == '2026-06-30'
    assert dossier['loyers_encaisses'] == 1200000 + 64750
    assert dossier['tva_encaissee'] == 12950
    assert dossier['depenses_total'] == 180000 + 34567
    texte = texte_page(app_test, '/fiscal/preparation?annee=2026')
    assert re.search(r"Loyers encaissés de l'exercice 12\s?647,50", texte)
    assert re.search(r"Dépenses de l'exercice 2\s?145,67", texte)
    precedent = get_preparation_fiscale(SOC_IS, 2025)
    assert precedent['exercice']['fin'] == '2025-06-30'
    assert precedent['loyers_encaisses'] == 46250 and precedent['depenses_total'] == 45678
