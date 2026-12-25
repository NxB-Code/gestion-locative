"""Documentation retirée de la version publique."""
import re
import sqlite3

import pytest
from bs4 import BeautifulSoup

from db.fiscal import get_synthese_fiscale, get_synthese_fiscale_v2
from db.fiscal.moteur_ir import calculer_ir
from db.fiscal.synthese_2044 import CASES_DETAIL
from helpers import montant_fr
from tests.test_moteur_ir_unique import (  # noqa: F401 -- `semis` est une fixture réutilisée
    ANNEE, B1, B2, B3, SOC, _bien, _depense, _espionner_le_calcul, _flux, _locataire, _regime, _semer, _societe, _sql,
    semis,
)

def _groupe(detail, id_societe=SOC):
    return next(g for g in detail['societes'] if g['id_societe'] == id_societe)

def _ligne(detail, id_bien, id_societe=SOC):
    return next(l for l in _groupe(detail, id_societe)['lignes'] if l['id_bien'] == id_bien)

def _cases(ligne):
    return {code: ligne['cases'][code] for code in CASES_DETAIL}

def test_les_lignes_du_semis_sont_celles_calculees_a_la_main(semis):
    detail = get_synthese_fiscale(ANNEE)
    nul = {code: 0 for code in CASES_DETAIL}
    assert _cases(_ligne(detail, B1)) == {**nul, '211': 840000, '221': 10000, '222': 2000, '224': 230000,
                                          '225': 33400, '227': 102000, '229': 40000, '250': 154600}
    assert _cases(_ligne(detail, B2)) == {**nul, '211': 180000, '221': 24400, '222': 2000, '223': 30000, '224': 25000}
    assert _cases(_ligne(detail, B3)) == nul
    part = _ligne(detail, '')
    assert part['est_part_societe'] is True
    assert _cases(part) == {**nul, '221': 1, '230': 12000}
    assert [_ligne(detail, b)['revenu_net'] for b in (B1, B2, B3)] == [268000, 98600, 0]
    assert part['revenu_net'] == 11999 and part['total_charges'] == -11999
    assert _groupe(detail)['total']['revenu_net'] == detail['revenu_foncier_net'] == 378599

def test_chaque_bien_a_une_ligne_et_la_part_societe_une_seule(semis):
    lignes = _groupe(get_synthese_fiscale(ANNEE))['lignes']
    assert [l['id_bien'] for l in lignes] == [B1, B2, B3, '']
    assert [l['id_bien'] for l in lignes if l['est_part_societe']] == ['']

def test_identite_chaque_case_somme_des_lignes_egale_la_declaration(semis):
    """Documentation retirée de la version publique."""
    detail = get_synthese_fiscale(ANNEE)
    lignes_ir = calculer_ir(SOC, ANNEE)['lignes']
    for code in CASES_DETAIL:
        assert sum(l['cases'][code] for l in _groupe(detail)['lignes']) == lignes_ir[code], code
        assert _groupe(detail)['total']['cases'][code] == lignes_ir[code], code
    assert all(lignes_ir[code] for code in CASES_DETAIL), 'témoin : chaque case du semis est non nulle'

def test_le_total_du_tableau_est_la_ligne_261(semis):
    detail = get_synthese_fiscale(ANNEE)
    lignes_ir = calculer_ir(SOC, ANNEE)['lignes']
    total = detail['total']
    assert total['revenu_net'] == lignes_ir['261'] == 378599
    assert total['total_charges'] == lignes_ir['240'] + lignes_ir['250']
    assert total['cases']['211'] == lignes_ir['215'] and detail['total_loyers_bruts'] == lignes_ir['211']
    assert sum(l['revenu_net'] for l in detail['lignes']) == lignes_ir['261']

def test_les_colonnes_de_tresorerie_sont_l_information_du_mois_facture(semis):
    """Documentation retirée de la version publique."""
    detail = get_synthese_fiscale(ANNEE)
    b1 = _ligne(detail, B1)
    assert (b1['loyers_appeles'], b1['loyers_encaisses'], b1['charges_encaissees']) == (770000, 825000, 55000)
    assert b1['cases']['211'] == 840000 and b1['cases']['211'] != b1['loyers_encaisses']
    assert _ligne(detail, B2)['loyers_encaisses'] == 0 and _ligne(detail, B2)['cases']['211'] == 180000
    assert detail['total']['loyers_encaisses'] == detail['total_loyers_encaisses'] == 825000
    assert detail['total_loyers_appeles'] == 770000

def test_aucun_champ_fixe_de_la_fiche_du_bien(semis):
    """Documentation retirée de la version publique."""
    avant = get_synthese_fiscale(ANNEE)
    _sql(semis, "UPDATE biens SET taxe_fonciere = 99900, assurance_annuelle = 88800, interet_emprunt = 77700, "
                "frais_gestion_pct = 9.0")
    apres = get_synthese_fiscale(ANNEE)
    assert apres == avant
    assert _ligne(apres, B3)['cases']['227'] == 0 and _ligne(apres, B1)['cases']['250'] == 154600

def test_regime_vide_ou_inconnu_est_une_vue_ir(semis):
    reference = get_synthese_fiscale(ANNEE)
    for regime in ('', '  ', 'Régime inventé'):
        _regime(semis, regime)
        detail = get_synthese_fiscale(ANNEE)
        assert _groupe(detail)['source'] == 'ir', regime
        assert _groupe(detail)['lignes'] == _groupe(reference)['lignes'], regime

def test_un_bien_d_une_autre_societe_est_dans_la_part_societe_sans_ouvrir_de_ligne(semis):
    _societe(semis, 'SOC-M3-AUTRE')
    _bien(semis, 'BIEN-M3-ETR', 'SOC-M3-AUTRE')
    _depense(semis, 'D-M3-ETR', 'Assurance PNO', 7700, '2026-07-01', 'BIEN-M3-ETR')
    detail = get_synthese_fiscale(ANNEE)
    assert 'BIEN-M3-ETR' not in [l['id_bien'] for l in _groupe(detail)['lignes']]
    assert _ligne(detail, '')['cases']['223'] == 7700
    assert _groupe(detail)['total']['revenu_net'] == calculer_ir(SOC, ANNEE)['lignes']['261']

def test_identite_avec_un_montant_real_le_reste_d_arrondi_est_dans_la_part_societe(db_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, B1)
    _depense(db_test, 'D-M3-1', 'Frais de gestion', 5000.5, '2026-03-01', B1)
    _depense(db_test, 'D-M3-2', 'Assurance PNO', 5000.5, '2026-03-02', B1)
    _depense(db_test, 'D-M3-3', 'Charges de copropriété', 5000.5, '2026-03-03', B1)
    detail = get_synthese_fiscale(ANNEE)
    lignes_ir = calculer_ir(SOC, ANNEE)['lignes']
    for code in CASES_DETAIL:
        assert sum(l['cases'][code] for l in _groupe(detail)['lignes']) == lignes_ir[code], code
    assert _groupe(detail)['total']['revenu_net'] == lignes_ir['261'] == -15000

def _semer_lmnp(db, id_soc='SOC-M3-LMNP', regime='LMNP'):
    """Documentation retirée de la version publique."""
    _societe(db, id_soc, regime)
    _sql(db, "UPDATE societes SET regime_fiscal_2026 = '' WHERE id_societe = ?", (id_soc,))
    bien = 'BIEN-' + id_soc
    _bien(db, bien, id_soc)
    _locataire(db, 'LOC-' + id_soc, bien)
    for m in range(1, 7):
        _flux(db, 'LOC-' + id_soc, f'2026-{m:02d}', f'2026-{m:02d}-05')
    _sql(db, "INSERT INTO travaux (id_travaux, id_bien, date_debut, date_fin, description, montant_ttc, statut, "
             "deductible, archive, date_paiement, amortissable) VALUES (?, ?, '2025-11-01', '2025-12-15', "
             "'Chantier', 120000, 'Terminé', 1, 0, '2026-01-20', 0)", ('T-' + id_soc, bien))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES (?, '2026-04-01', 'Frais bancaires', 'Libelle', 5000, ?, NULL, 0, 0)",
         ('D-' + id_soc, id_soc))
    return bien

@pytest.mark.parametrize('regime', ['LMNP', 'LMP', 'IS'])
def test_un_bien_lmnp_prend_les_montants_de_sa_vue_bic(db_test, regime):
    """Documentation retirée de la version publique."""
    id_soc = 'SOC-M3-' + regime
    bien = _semer_lmnp(db_test, id_soc, regime)
    detail = get_synthese_fiscale(ANNEE)
    groupe = _groupe(detail, id_soc)
    assert groupe['source'] == 'bic' and groupe['regime'] == regime
    vue = get_synthese_fiscale_v2(ANNEE, id_soc)['societes'][0]
    l_vue = next(l for l in vue['lignes'] if l['id_bien'] == bien)
    ligne = _ligne(detail, bien, id_soc)
    assert l_vue['travaux'] == 0 and calculer_ir(id_soc, ANNEE)['par_bien'][bien]['224'] == 120000
    assert ligne['cases']['224'] == 0
    assert _cases(ligne) == {'211': l_vue['loyers_bruts'], '221': l_vue['frais_gestion'], '222': None,
                             '223': l_vue['assurance'], '224': l_vue['travaux'], '225': None,
                             '227': l_vue['taxe_fonciere'], '229': l_vue['copro'], '230': None,
                             '250': l_vue['interet_emprunt']}
    assert (ligne['total_charges'], ligne['revenu_net']) == (l_vue['total_charges'], l_vue['revenu_net'])
    assert (ligne['loyers_appeles'], ligne['loyers_encaisses'], ligne['charges_encaissees']) == (
        l_vue['loyers_appeles'], l_vue['loyers_encaisses'], l_vue['charges_encaissees'])
    assert ligne['loyers_bruts'] == 6 * 75000

@pytest.mark.parametrize('regime', ['LMNP', 'LMP', 'IS'])
def test_le_total_d_une_societe_bic_est_celui_de_sa_vue_avec_la_part_societe(db_test, regime):
    """Documentation retirée de la version publique."""
    id_soc = 'SOC-M3-' + regime
    _semer_lmnp(db_test, id_soc, regime)
    groupe = _groupe(get_synthese_fiscale(ANNEE), id_soc)
    vue = get_synthese_fiscale_v2(ANNEE, id_soc)['societes'][0]
    part = [l for l in groupe['lignes'] if l['est_part_societe']]
    assert len(part) == 1 and part[0]['total_charges'] == 5000 and part[0]['revenu_net'] == -5000
    assert groupe['total']['total_charges'] == vue['totaux']['charges_deductibles']
    assert groupe['total']['revenu_net'] == vue['totaux']['revenu_net']
    assert groupe['total']['cases']['211'] == vue['totaux']['loyers_bruts']

def test_micro_foncier_les_lignes_sont_rangees_sur_la_211_par_bien(semis):
    """Documentation retirée de la version publique."""
    _regime(semis, 'Micro-foncier')
    calcul = calculer_ir(SOC, ANNEE)
    vue = get_synthese_fiscale_v2(ANNEE, SOC)['societes'][0]
    assert vue['lignes_formulaire']['4BE'] == calcul['lignes']['211'] == 1020000
    assert {l['id_bien']: l['loyers_bruts'] for l in vue['lignes']} == {
        b: calcul['par_bien'][b]['211'] for b in (B1, B2, B3)} == {B1: 840000, B2: 180000, B3: 0}
    assert sum(l['loyers_bruts'] for l in vue['lignes']) == vue['lignes_formulaire']['4BE']
    assert all(l['part_loyer_encaissee'] == l['loyers_bruts'] for l in vue['lignes'])

    assert [l['revenu_net'] for l in vue['lignes']] == [None, None, None]

    assert {l['id_bien']: l['provisions_encaissees'] for l in vue['lignes']} == {
        b: calcul['par_bien'][b]['provisions'] for b in (B1, B2, B3)} == {B1: 60000, B2: 0, B3: 0}
    detail = get_synthese_fiscale(ANNEE)
    groupe = _groupe(detail)
    assert groupe['source'] == 'micro'
    assert [l['cases']['211'] for l in groupe['lignes']] == [840000, 180000, 0]
    assert groupe['total']['cases']['211'] == 1020000
    assert groupe['total']['revenu_net'] == vue['totaux']['revenu_imposable'] == 714000
    assert all(l['cases']['221'] is None and l['revenu_net'] is None for l in groupe['lignes'])

def test_un_bien_sans_societe_n_a_que_la_tresorerie(semis):
    _sql(semis, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
                "statut_bien, archive) VALUES ('BIEN-M3-LIBRE', NULL, 'Adresse libre', 70000, 5000, 45.0, 'Loué', 0)")
    _locataire(semis, 'LOC-M3-LIBRE', 'BIEN-M3-LIBRE')
    _flux(semis, 'LOC-M3-LIBRE', '2026-03', '2026-03-05')
    detail = get_synthese_fiscale(ANNEE)
    libre = _ligne(detail, 'BIEN-M3-LIBRE', '')
    assert libre['declaree'] is False and libre['source'] == 'tresorerie'
    assert all(libre['cases'][code] is None for code in CASES_DETAIL) and libre['revenu_net'] is None
    assert (libre['loyers_appeles'], libre['loyers_encaisses'], libre['charges_encaissees']) == (70000, 75000, 5000)
    assert detail['total']['cases']['211'] == 1020000
    assert detail['total']['revenu_net'] == 378599
    assert detail['total']['loyers_encaisses'] == 825000 + 75000

def _semer_seconde_societe_ir(db):
    _societe(db, 'SOC-M3-B')
    _bien(db, 'BIEN-M3-B1', 'SOC-M3-B')
    _locataire(db, 'LOC-M3-B1', 'BIEN-M3-B1')
    for m in range(1, 13):
        _flux(db, 'LOC-M3-B1', f'2026-{m:02d}', f'2026-{m:02d}-05')
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES ('D-M3-B', '2026-05-01', 'Frais bancaires', 'Libelle', 1234, "
             "'SOC-M3-B', NULL, 0, 0)")

def _semer_micro(db, id_soc='SOC-M3-MICRO'):
    _societe(db, id_soc, 'Micro-foncier')
    bien = 'BIEN-' + id_soc
    _bien(db, bien, id_soc)
    _locataire(db, 'LOC-' + id_soc, bien)
    for m in range(1, 4):
        _flux(db, 'LOC-' + id_soc, f'2026-{m:02d}', f'2026-{m:02d}-05')
    return bien

def test_chaque_societe_a_son_total_et_le_total_general_est_leur_somme(semis):
    _semer_seconde_societe_ir(semis)
    _semer_lmnp(semis)
    detail = get_synthese_fiscale(ANNEE)
    assert [g['id_societe'] for g in detail['societes']] == ['SOC-M1', 'SOC-M3-B', 'SOC-M3-LMNP']
    for id_soc in ('SOC-M1', 'SOC-M3-B'):
        lignes_ir = calculer_ir(id_soc, ANNEE)['lignes']
        groupe = _groupe(detail, id_soc)
        assert groupe['total']['revenu_net'] == lignes_ir['261'], id_soc
        for code in CASES_DETAIL:
            assert groupe['total']['cases'][code] == lignes_ir[code], (id_soc, code)
    assert _groupe(detail, 'SOC-M3-B')['total']['revenu_net'] == 12 * 70000 - 2000
    vue = get_synthese_fiscale_v2(ANNEE, 'SOC-M3-LMNP')['societes'][0]
    assert _groupe(detail, 'SOC-M3-LMNP')['total']['revenu_net'] == vue['totaux']['revenu_net']
    assert detail['lignes'] == [l for g in detail['societes'] for l in g['lignes']]

    assert detail['total_fiscal'] is False
    assert detail['total']['cases'] is None and detail['total']['revenu_net'] is None
    assert detail['total']['loyers_encaisses'] == sum(g['total']['loyers_encaisses'] for g in detail['societes'])

def test_le_total_general_existe_si_toutes_les_societes_sont_du_meme_type(semis):
    _semer_seconde_societe_ir(semis)
    detail = get_synthese_fiscale(ANNEE)
    assert detail['total_fiscal'] is True
    assert detail['total']['revenu_net'] == sum(calculer_ir(s, ANNEE)['lignes']['261'] for s in ('SOC-M1', 'SOC-M3-B'))

def test_deux_societes_bic_ont_un_total_somme_de_leurs_revenus(db_test):
    _semer_lmnp(db_test, 'SOC-M3-LMNP', 'LMNP')
    _semer_lmnp(db_test, 'SOC-M3-IS', 'IS')
    detail = get_synthese_fiscale(ANNEE)
    assert [g['source'] for g in detail['societes']] == ['bic', 'bic'] and detail['total_fiscal'] is True
    revenus = [get_synthese_fiscale_v2(ANNEE, s)['societes'][0]['totaux']['revenu_net']
               for s in ('SOC-M3-IS', 'SOC-M3-LMNP')]
    assert detail['total']['revenu_net'] == sum(revenus) == 2 * (6 * 75000 - 30000 - 5000)
    assert detail['total']['cases']['recup'] == 2 * 30000 and detail['total']['cases']['222'] is None

def test_ir_et_micro_ne_s_additionnent_pas_non_plus(semis):
    _semer_micro(semis)
    detail = get_synthese_fiscale(ANNEE)
    assert {g['source'] for g in detail['societes']} == {'ir', 'micro'} and detail['total_fiscal'] is False
    assert detail['total_loyers_bruts'] is None and detail['revenu_foncier_net'] is None

def test_un_seul_calcul_ir_par_societe_et_par_appel(semis, monkeypatch):
    _semer_seconde_societe_ir(semis)
    appels = _espionner_le_calcul(monkeypatch)
    get_synthese_fiscale(ANNEE)
    assert sorted(appels) == [('SOC-M1', ANNEE), ('SOC-M3-B', ANNEE)], appels
    calculs = {'SOC-M1': calculer_ir('SOC-M1', ANNEE), 'SOC-M3-B': calculer_ir('SOC-M3-B', ANNEE)}
    del appels[:]
    get_synthese_fiscale(ANNEE, calculs)
    assert appels == []
    _regime(semis, 'Micro-foncier', 'SOC-M3-B')
    calculs = {}
    get_synthese_fiscale(ANNEE, calculs)
    assert sorted(appels) == [('SOC-M1', ANNEE), ('SOC-M3-B', ANNEE)] and sorted(calculs) == ['SOC-M1', 'SOC-M3-B']

def test_la_vue_ne_lit_aucune_regle_de_calcul_a_elle_seule(semis, monkeypatch):
    """Documentation retirée de la version publique."""
    import db.fiscal.par_regime as par_regime
    import db.fiscal.synthese_2044 as synthese
    calculs = {SOC: calculer_ir(SOC, ANNEE)}

    def interdit(*args, **options):
        raise AssertionError('la vue ne doit pas calculer')
    monkeypatch.setattr(synthese, 'travaux_payes_par_bien', interdit)
    monkeypatch.setattr(par_regime, '_depenses_reelles_par_case', interdit)
    monkeypatch.setattr(par_regime, '_calcul_charges_bien', interdit)
    monkeypatch.setattr('db.fiscal.moteur_ir.calculer_ir', interdit)
    detail = get_synthese_fiscale(ANNEE, calculs)
    assert _groupe(detail)['total']['revenu_net'] == 378599

def _page(app_test, id_societe=SOC):
    reponse = app_test.get(f'/fiscal?societe={id_societe}&annee={ANNEE}')
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def _tableau(html):
    tableau = BeautifulSoup(html, 'html.parser').select_one('[data-testid="fiscal-synthese-biens-table-responsive"]')
    assert tableau is not None
    return tableau

def _texte(cellule):
    return cellule.get_text(' ', strip=True)

def test_page_titre_et_note(semis, app_test):
    page = _page(app_test)
    assert 'Détail par bien de la déclaration' in page
    assert 'Vue de trésorerie par bien' not in page and 'ne pas reporter sur une déclaration' not in page
    note = BeautifulSoup(page, 'html.parser').select_one('[data-testid="fiscal-synthese-note-detail"]')
    assert note is not None and "à titre d'information" in note.get_text()
    assert len(note.get_text(' ', strip=True)) < 220

def test_page_entete_bien_sans_adresse_et_colonnes(semis, app_test):
    tableau = _tableau(_page(app_test))
    entetes = [_texte(th) for th in tableau.select('thead th')]
    assert entetes[0] == 'Bien' and 'Adresse' not in ' '.join(entetes)
    assert 'Adresse ' + B1 not in str(tableau)
    for fragment in ('Loyers 211', 'Gestion 221', 'Forfait 222', 'Assurance 223', 'Travaux 224', 'Non récupérées 225',
                     'Taxe foncière 227', 'Copropriété 229', 'Régul. copro N-1 230', 'Intérêts 250', 'Revenu net'):
        assert fragment in entetes, fragment
    assert [e for e in entetes if '(info)' in e] == [f'{t} (info) des mois facturés {ANNEE}'
                                                     for t in ('Loyers appelés', 'Encaissé TTC', 'Charges appelées')]

def test_page_les_colonnes_vides_sont_masquees(db_test, app_test):
    """Documentation retirée de la version publique."""
    _societe(db_test)
    _bien(db_test, B1)
    _depense(db_test, 'D-M3-ASS', 'Assurance PNO', 30000, '2026-02-01', B1)
    entetes = [_texte(th) for th in _tableau(_page(app_test)).select('thead th')]
    assert not [e for e in entetes if re.search(r'\b(222|225|229|230)\b', e)]
    assert 'Assurance 223' in entetes and 'Taxe foncière 227' in entetes

def test_page_bien_cliquable_vers_sa_fiche_et_societe_dessous(semis, app_test):
    tableau = _tableau(_page(app_test))
    liens = {a.get_text(strip=True): a['href'] for a in tableau.select('[data-testid="fiscal-synthese-bien-lien"]')}
    assert set(liens) == {B1, B2, B3}
    for id_bien, href in liens.items():
        assert id_bien in href
        assert app_test.get(href).status_code == 200, href
    cellule = tableau.select_one('[data-testid="fiscal-synthese-bien-lien"]').find_parent('td')
    assert 'SCI SOC-M1' in _texte(cellule)

def test_page_la_part_societe_est_une_ligne_sans_lien(semis, app_test):
    ligne = _tableau(_page(app_test)).select_one('[data-testid="fiscal-synthese-part-societe"]')
    assert ligne is not None
    assert 'Part société' in _texte(ligne.find('td')) and ligne.select_one('a') is None
    assert montant_fr(12000) in _texte(ligne) and montant_fr(1) in _texte(ligne)

def test_page_total_est_la_ligne_261_et_chaque_colonne_la_declaration(semis, app_test):
    tableau = _tableau(_page(app_test))
    pied = tableau.select_one('tfoot')
    cellules = [_texte(td) for td in pied.select('th, td')]
    assert cellules[0] == f'TOTAL {ANNEE}'
    lignes_ir = calculer_ir(SOC, ANNEE)['lignes']
    attendu = [montant_fr(lignes_ir[c]) for c in ('211', '221', '222', '223', '224', '225', '227', '229', '230', '250')]
    assert cellules[1:11] == attendu
    assert cellules[11] == montant_fr(lignes_ir['261']) == montant_fr(378599)
    assert cellules[12:] == [montant_fr(770000), montant_fr(825000), montant_fr(55000)]

def test_page_aucun_sous_total_pour_une_seule_societe_et_un_par_societe_sinon(semis, app_test):
    assert _tableau(_page(app_test)).select('[data-testid="fiscal-synthese-sous-total"]') == []
    _semer_seconde_societe_ir(semis)
    tableau = _tableau(_page(app_test))
    sous_totaux = {tr['data-societe']: [_texte(td) for td in tr.select('td')]
                   for tr in tableau.select('[data-testid="fiscal-synthese-sous-total"]')}
    assert set(sous_totaux) == {'SOC-M1', 'SOC-M3-B'}
    assert sous_totaux['SOC-M1'][-4] == montant_fr(378599)
    assert sous_totaux['SOC-M3-B'][-4] == montant_fr(calculer_ir('SOC-M3-B', ANNEE)['lignes']['261'])
    total = [_texte(td) for td in tableau.select('tfoot td')]
    assert total[-4] == montant_fr(378599 + calculer_ir('SOC-M3-B', ANNEE)['lignes']['261'])

def test_page_themes_le_pied_et_les_montants_lisent_les_roles_gl(semis, app_test):
    """Documentation retirée de la version publique."""
    page = _page(app_test)
    tableau = _tableau(page)
    assert 'table-light' in tableau.select_one('tfoot')['class']
    assert not re.search(r'text-(success|danger)|style="[^"]*#[0-9a-fA-F]{3,6}', str(tableau))
    assert '.detail-bien .detail-pos { color:var(--gl-succes); }' in page
    assert '.detail-bien .detail-neg { color:var(--gl-erreur); }' in page
    assert 'detail-pos' in str(tableau.select_one('tfoot'))
    _depense(semis, 'D-M3-GROS', 'Assurance PNO', 9_000_000, '2026-08-01', B3)
    assert 'detail-neg' in str(_tableau(_page(app_test)).select_one('tfoot'))

def test_page_sans_societe_la_ligne_dit_qu_il_n_y_a_pas_de_declaration(semis, app_test):
    _sql(semis, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
                "statut_bien, archive) VALUES ('BIEN-M3-LIBRE', NULL, 'Adresse libre', 70000, 5000, 45.0, 'Loué', 0)")
    tableau = _tableau(_page(app_test))
    assert 'Bien sans société : aucune déclaration' in _texte(tableau)

def test_page_un_seul_calcul_ir_par_societe(semis, app_test, monkeypatch):
    _semer_seconde_societe_ir(semis)
    _semer_lmnp(semis)
    appels = _espionner_le_calcul(monkeypatch)
    _page(app_test)
    assert sorted(appels) == [('SOC-M1', ANNEE), ('SOC-M3-B', ANNEE)], appels

CHARGES = ('221', '222', '223', '224', '225', '227', '229', '250', 'recup', 'autres')

def _montant(texte):
    """Documentation retirée de la version publique."""
    m = re.search(r'-?[\d\s]+,\d\d', texte.replace('−', '-'))
    if not m:
        return None
    return int(re.sub(r'[\s]', '', m.group(0)).replace(',', ''))

def _lignes_de_page(html):
    """Documentation retirée de la version publique."""
    tableau = _tableau(html)
    entetes = [_texte(th) for th in tableau.select('thead th')]
    sortie = []
    for tr in tableau.select('tbody tr, tfoot tr'):
        cellules = tr.find_all(['th', 'td'])
        if sum(int(c.get('colspan', 1)) for c in cellules) == len(entetes) and len(cellules) == len(entetes):
            sortie.append((tr, dict(zip(entetes, [_texte(c) for c in cellules]))))
    return entetes, sortie

def _semer_mixte(db):
    _semer(db)
    _semer_lmnp(db)
    _semer_micro(db)

def test_donnees_chaque_ligne_s_additionne_jusqu_au_revenu_net(semis):
    """Documentation retirée de la version publique."""
    _semer_lmnp(semis)
    _semer_lmnp(semis, 'SOC-M3-IS', 'IS')
    lignes = [l for l in get_synthese_fiscale(ANNEE)['lignes'] if l['revenu_net'] is not None]
    assert {l['source'] for l in lignes} == {'ir', 'bic'} and any(l['est_part_societe'] for l in lignes if l['source'] == 'bic')
    for l in lignes:
        cases = l['cases']
        calcule = (cases['211'] or 0) - sum(cases[c] or 0 for c in CHARGES) + (cases['230'] or 0)
        assert calcule == l['revenu_net'], (l['id_societe'], l['id_bien'], cases)
    bic = next(l for l in lignes if l['source'] == 'bic' and not l['est_part_societe'])
    assert (bic['cases']['211'], bic['cases']['recup'], bic['revenu_net']) == (450000, 30000, 420000)
    part = next(l for l in lignes if l['source'] == 'bic' and l['est_part_societe'])
    assert (part['cases']['autres'], part['cases']['211'], part['revenu_net']) == (5000, None, -5000)
    assert [part['cases'][c] for c in ('221', '223', '224', '227', '229', '250')] == [None] * 6

def test_page_chaque_ligne_affichee_s_additionne_visiblement_jusqu_au_revenu_net(db_test, app_test):
    _semer_mixte(db_test)
    entetes, lignes = _lignes_de_page(_page(app_test))
    charges = [e for e in entetes if re.search(
        r'\b(221|222|223|224|225|227|229|250)\b|Charges récup\.|Autres charges', e) and '(info)' not in e]
    assert len(charges) >= 8
    verifiees = 0
    for tr, cellule in lignes:
        if tr.parent.name == 'tfoot':
            continue
        revenu = _montant(cellule['Revenu net'])
        if revenu is None or 'après abattement' in cellule['Revenu net']:
            continue
        regul = next((e for e in entetes if 'Régul. copro' in e), None)
        calcule = ((_montant(cellule['Loyers 211']) or 0) - sum(_montant(cellule[e]) or 0 for e in charges)
                   + (_montant(cellule[regul]) or 0 if regul else 0))
        assert calcule == revenu, (tr.get_text(' ', strip=True)[:60], calcule, revenu)
        verifiees += 1
    assert verifiees >= 7

def test_page_loyers_bic_marques_ttc_charges_recup_visibles_seulement_avec_une_ligne_bic(db_test, app_test):
    _semer(db_test)
    page = _page(app_test)
    assert 'Charges récup.' not in page and 'Autres charges' not in page and 'BIC TTC' not in page
    _semer_lmnp(db_test)
    page = _page(app_test)
    entetes, lignes = _lignes_de_page(page)
    assert 'Charges récup. BIC' in entetes and 'Autres charges BIC' in entetes
    bien_bic = next(c for tr, c in lignes if 'BIEN-SOC-M3-LMNP' in c['Bien'])
    assert 'BIC TTC' in bien_bic['Loyers 211'] and _montant(bien_bic['Charges récup. BIC']) == 30000
    part_bic = next(c for tr, c in lignes if tr.get('data-testid') == 'fiscal-synthese-part-societe' and 'LMNP' in c['Bien'])
    assert _montant(part_bic['Autres charges BIC']) == 5000 and 'BIC TTC' not in part_bic['Loyers 211']
    ir = next(c for tr, c in lignes if B1 in c['Bien'])
    assert 'BIC TTC' not in ir['Loyers 211']
    note = BeautifulSoup(page, 'html.parser').select_one('[data-testid="fiscal-synthese-note-detail"]').get_text(' ', strip=True)
    assert "BIC : recettes = loyers et charges dus pour les mois de l'exercice, payés ou non (créances acquises) ; charges appelées déduites, avant amortissement" in note

def test_page_sous_total_bic_montre_un_tiret_la_ou_ses_lignes_en_montrent_un(db_test, app_test):
    _semer_mixte(db_test)
    entetes, lignes = _lignes_de_page(_page(app_test))
    sous_total = next(c for tr, c in lignes if tr.get('data-societe') == 'SOC-M3-LMNP')
    bien = next(c for tr, c in lignes if 'BIEN-SOC-M3-LMNP' in c['Bien'])
    colonnes_sans_case = [e for e in entetes if re.search(r'\b(222|225|230)\b', e) and '(info)' not in e]
    assert len(colonnes_sans_case) == 3
    for e in colonnes_sans_case:
        assert sous_total[e] == '—' and bien[e] == '—', e

def test_page_sous_total_micro_dit_apres_abattement_et_aucun_revenu_par_bien(db_test, app_test):
    _semer_mixte(db_test)
    entetes, lignes = _lignes_de_page(_page(app_test))
    sous_total = next(c for tr, c in lignes if tr.get('data-societe') == 'SOC-M3-MICRO')
    assert 'après abattement de 30 %' in sous_total['Revenu net']
    assert _montant(sous_total['Revenu net']) == int(round(3 * 70000 * 0.70))
    bien = next(c for tr, c in lignes if 'BIEN-SOC-M3-MICRO' in c['Bien'])
    assert bien['Revenu net'] == '—' and _montant(bien['Loyers 211']) == 3 * 70000

def test_page_regimes_mixtes_pas_de_total_fiscal(db_test, app_test):
    _semer_mixte(db_test)
    page = _page(app_test)
    tableau = _tableau(page)
    pied = tableau.select_one('tfoot')
    texte = _texte(pied)
    assert "Pas de total : les régimes ne s'additionnent pas (voir Net imposable en haut)." in texte
    assert f'TOTAL {ANNEE}' not in texte and f'Total trésorerie {ANNEE}' in texte
    cellules = [_texte(td) for td in pied.select('td')]
    assert cellules[-3:] == [montant_fr(t) for t in (
        sum(l['loyers_appeles'] for l in get_synthese_fiscale(ANNEE)['lignes']),
        sum(l['loyers_encaisses'] for l in get_synthese_fiscale(ANNEE)['lignes']),
        sum(l['charges_encaissees'] for l in get_synthese_fiscale(ANNEE)['lignes']))]
    assert len(tableau.select('[data-testid="fiscal-synthese-sous-total"]')) == 3

def test_page_memes_regimes_le_total_est_la_somme_des_261(semis, app_test):
    _semer_seconde_societe_ir(semis)
    page = _page(app_test)
    pied = _tableau(page).select_one('tfoot')
    assert f'TOTAL {ANNEE}' in _texte(pied) and 'Pas de total' not in _texte(pied)
    somme = sum(calculer_ir(s, ANNEE)['lignes']['261'] for s in ('SOC-M1', 'SOC-M3-B'))
    revenu = [_texte(td) for td in pied.select('td')][-4]
    assert revenu == montant_fr(somme)

def _scenario(nom, db):
    if nom == 'ir_minimal':
        _societe(db)
        _bien(db, B1)
        _depense(db, 'D-M3-ASS', 'Assurance PNO', 30000, '2026-02-01', B1)
    elif nom == 'ir_complet':
        _semer(db)
    elif nom == 'mixte':
        _semer_mixte(db)
    elif nom == 'bic':
        _semer_lmnp(db)
    elif nom == 'micro':
        _semer_micro(db)
    elif nom == 'ir_et_bien_libre':
        _semer(db)
        _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
                 "statut_bien, archive) VALUES ('BIEN-M3-LIBRE', NULL, 'Adresse libre', 70000, 5000, 45.0, 'Loué', 0)")
    elif nom == 'tout':
        _semer_mixte(db)
        _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, surface_m2, "
                 "statut_bien, archive) VALUES ('BIEN-M3-LIBRE', NULL, 'Adresse libre', 70000, 5000, 45.0, 'Loué', 0)")

@pytest.mark.parametrize('nom', ['vide', 'ir_minimal', 'ir_complet', 'mixte', 'bic', 'micro', 'ir_et_bien_libre', 'tout'])
def test_page_structure_chaque_ligne_a_autant_de_cellules_que_l_en_tete(db_test, app_test, nom):
    """Documentation retirée de la version publique."""
    _scenario(nom, db_test)
    reponse = app_test.get(f'/fiscal?annee={ANNEE}')
    assert reponse.status_code == 200
    tableau = _tableau(reponse.get_data(as_text=True))
    entetes = tableau.select('thead th')
    assert all(th.get('scope') == 'col' for th in entetes)
    assert tableau.select_one('caption') is not None and 'Détail par bien' in _texte(tableau.select_one('caption'))
    lignes = tableau.select('tbody tr, tfoot tr')
    assert lignes
    for tr in lignes:
        largeur = sum(int(c.get('colspan', 1)) for c in tr.find_all(['th', 'td'], recursive=False))
        assert largeur == len(entetes), (nom, tr.get_text(' ', strip=True)[:50], largeur, len(entetes))
    pied = tableau.select_one('tfoot tr')
    assert pied.find(['th', 'td']).name == 'th' and pied.find('th').get('scope') == 'row'
    for tr in tableau.select('[data-testid="fiscal-synthese-sous-total"]'):
        assert tr.find('th').get('scope') == 'row'
