"""Documentation retirée de la version publique."""
import json
import re
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

from tests.test_ca1_1_quittances_ventilation import P, _generer, _seed

JOUR = date(2026, 12, 28)
LOYER, CHARGES = 60000, 8749
MOIS = LOYER + CHARGES

def _mois(nb_passe=6, nb_futur=3, jour=JOUR):
    from db.operations import get_tresorerie_previsionnelle
    return get_tresorerie_previsionnelle(nb_futur, nb_passe, aujourd_hui=jour)

def _reels(**kw):
    """Documentation retirée de la version publique."""
    return {m['mois']: (m['appele_reel'], m['encaisse_reel'], m['taux_encaissement'])
            for m in _mois(**kw) if not m['est_futur']}

def _flux(db, ident, mois, loyer=LOYER, charges=CHARGES, encaisse=0, cumul=None, **autres):
    """Documentation retirée de la version publique."""
    colonnes = {'id_transaction': ident, 'mois_facturation': mois, 'id_locataire': 'LOC-T', 'loyer_hc_appele': loyer,
                'charges_appelees': charges, 'total_encaisse_reel': encaisse,
                'total_appele': loyer + charges if cumul is None else cumul, **autres}
    conn = sqlite3.connect(db)
    try:
        conn.execute(f"INSERT INTO flux_financiers ({', '.join(colonnes)}) VALUES ({', '.join('?' * len(colonnes))})",
                     list(colonnes.values()))
        conn.commit()
    finally:
        conn.close()

@pytest.fixture
def base(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe) VALUES ('SOC-T', 'SCI Test Alpha')")
    conn.execute("INSERT INTO biens (id_bien, adresse_complete, id_societe, surface_m2) VALUES ('BIEN-T', '1 rue Fictive', 'SOC-T', 50)")
    conn.execute("""INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire, loyer_hc_bail,
                                            charges_bail, date_entree_bail, date_expiration_bail)
                    VALUES ('LOC-T', 'Martin Fictif', 'BIEN-T', 'Actif', ?, ?, '2024-01-01', '2029-12-31')""", (LOYER, CHARGES))
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, statut_locataire) VALUES ('LOC-T2', 'Durand Fictif', 'Sorti')")
    conn.commit()
    conn.close()
    return db_test

def test_un_impaye_reporte_sur_trois_mois_n_est_appele_qu_une_fois(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-10', '2026-10', cumul=MOIS)
    _flux(base, 'T-11', '2026-11', cumul=2 * MOIS)
    _flux(base, 'T-12', '2026-12', cumul=3 * MOIS, encaisse=MOIS)
    reels = _reels()
    assert reels['2026-10'] == (MOIS, 0, 0.0)
    assert reels['2026-11'] == (MOIS, 0, 0.0)
    assert reels['2026-12'] == (MOIS, MOIS, 100.0)
    assert sum(a for a, _, _ in reels.values()) == 3 * MOIS

def test_un_impaye_ecrit_par_le_vrai_generateur(db_test):
    """Documentation retirée de la version publique."""
    _seed(db_test)
    _generer(3)
    conn = sqlite3.connect(db_test)
    cumul = conn.execute("SELECT SUM(total_appele) FROM flux_financiers").fetchone()[0]
    conn.close()
    assert cumul == 6 * P
    assert _reels(nb_passe=3, jour=date(2026, 3, 28)) == {m: (P, 0, 0.0) for m in ('2026-01', '2026-02', '2026-03')}

def test_un_flux_archive_ne_compte_ni_en_appele_ni_en_encaisse(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-11', '2026-11')
    _flux(base, 'T-11-ARCH', '2026-11', encaisse=20000, archive=1, id_locataire='LOC-T2')
    _flux(base, 'T-10-ARCH', '2026-10', encaisse=30000, archive=1)
    reels = _reels()
    assert reels['2026-11'] == (MOIS, 0, 0.0)
    assert reels['2026-10'] == (0, 0, None)

def test_un_avoir_negatif_diminue_l_appele_du_mois(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-09', '2026-09', encaisse=MOIS - 10000)
    _flux(base, 'T-09-AV', '2026-09', loyer=-10000, charges=0, id_locataire='LOC-T2')
    _flux(base, 'T-08-AV', '2026-08', loyer=-10000, charges=0)
    reels = _reels()
    assert reels['2026-09'] == (MOIS - 10000, MOIS - 10000, 100.0)
    assert reels['2026-08'] == (-10000, 0, None)

def test_un_mois_sans_flux_est_a_zero_et_sans_taux(base):
    _flux(base, 'T-12', '2026-12', encaisse=MOIS)
    reels = _reels()
    assert reels.pop('2026-12') == (MOIS, MOIS, 100.0)
    assert set(reels.values()) == {(0, 0, None)} and len(reels) == 5

def test_la_tva_figee_et_la_remise_entrent_dans_l_appel_du_mois(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-11', '2026-11', loyer=100000, charges=0, encaisse=120000, taux_tva_pdm=2000, tva_appelee=20000)
    _flux(base, 'T-12', '2026-12', encaisse=MOIS - 50, remise_base=50, date_remise='2026-12-05')
    reels = _reels()
    assert reels['2026-11'] == (120000, 120000, 100.0)
    assert reels['2026-12'] == (MOIS - 50, MOIS - 50, 100.0)

def _statuts(**kw):
    return {m['mois']: m['statut'] for m in _mois(**kw) if not m['est_futur']}

def test_trois_mois_regles_sur_la_derniere_echeance_sont_a_jour(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-10', '2026-10', cumul=MOIS)
    _flux(base, 'T-11', '2026-11', cumul=2 * MOIS)
    _flux(base, 'T-12', '2026-12', cumul=3 * MOIS, encaisse=3 * MOIS, date_encaissement='2026-12-05')
    statuts = _statuts()
    assert {statuts[mois] for mois in ('2026-10', '2026-11', '2026-12')} == {'À jour'}
    assert [_reels()[mois][2] for mois in ('2026-10', '2026-11', '2026-12')] == [0.0, 0.0, 300.0]

def test_un_trop_percu_est_a_jour(base):
    _flux(base, 'T-11', '2026-11', encaisse=MOIS + 5000)
    assert _statuts()['2026-11'] == 'À jour'

def test_un_centime_du_n_est_pas_a_jour(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-11', '2026-11', encaisse=MOIS - 1)
    assert _statuts()['2026-11'] == 'Partiel'

def test_un_locataire_solde_et_un_autre_impaye_le_meme_mois_donnent_partiel(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-11', '2026-11', encaisse=2 * MOIS)
    _flux(base, 'T-11-B', '2026-11', id_locataire='LOC-T2')
    assert _reels()['2026-11'] == (2 * MOIS, 2 * MOIS, 100.0) and _statuts()['2026-11'] == 'Partiel'

def test_un_mois_echu_sans_paiement_est_impaye_le_mois_en_cours_en_attente(base):
    _flux(base, 'T-11', '2026-11')
    _flux(base, 'T-12', '2026-12')
    statuts = _statuts()
    assert (statuts['2026-11'], statuts['2026-12'], statuts['2026-10']) == ('Impayé', 'En attente', None)

def test_un_loyer_d_avant_la_reprise_n_a_pas_de_statut_invente(base):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(base)
    conn.execute("UPDATE locataires SET mois_reprise = '2026-11' WHERE id_locataire = 'LOC-T'")
    conn.commit()
    conn.close()
    _flux(base, 'T-10', '2026-10')
    _flux(base, 'T-11', '2026-11', encaisse=MOIS)
    statuts = _statuts()
    assert (statuts['2026-10'], statuts['2026-11']) == ('Avant reprise', 'À jour')

@pytest.mark.parametrize('encaisse_avant, encaisse_suivi, statut', [(0, MOIS, 'Avant reprise'), (MOIS, 0, 'Partiel')],
                         ids=['suivi_regle', 'suivi_impaye'])
def test_un_mois_mixte_n_affirme_rien_du_loyer_d_avant_la_reprise(base, encaisse_avant, encaisse_suivi, statut):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(base)
    conn.execute("UPDATE locataires SET mois_reprise = '2026-11' WHERE id_locataire = 'LOC-T'")
    conn.commit()
    conn.close()
    _flux(base, 'T-10', '2026-10')
    _flux(base, 'T-10-B', '2026-10', id_locataire='LOC-T2', encaisse=encaisse_suivi)
    conn = sqlite3.connect(base)
    try:
        conn.execute("UPDATE flux_financiers SET total_encaisse_reel = ? WHERE id_transaction = 'T-10'", (encaisse_avant,))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
    finally:
        conn.close()
    assert _statuts()['2026-10'] == statut

@pytest.mark.parametrize('jour, nb, premier', [(JOUR, 6, '2026-07'), (JOUR, 1, '2026-12'), (JOUR, 12, '2026-01'),
                                               (date(2027, 1, 31), 3, '2026-11')])
def test_n_mois_en_compte_n_mois_en_cours_compris(db_test, jour, nb, premier):
    """Documentation retirée de la version publique."""
    mois = _mois(nb_passe=nb, nb_futur=12, jour=jour)
    passes = [m['mois'] for m in mois if not m['est_futur']]
    assert (len(passes), passes[0], passes[-1]) == (nb, premier, jour.strftime('%Y-%m'))
    assert len([m for m in mois if m['est_futur']]) == 12
    assert [m['mois'] for m in mois] == sorted({m['mois'] for m in mois})

def test_le_mois_juste_avant_la_periode_n_est_pas_additionne(base):
    _flux(base, 'T-06', '2026-06', encaisse=MOIS)
    _flux(base, 'T-07', '2026-07', encaisse=MOIS)
    assert sum(a for a, _, _ in _reels().values()) == MOIS

def test_la_projection_des_mois_futurs_reste_loyer_plus_charges_du_bail(base):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-12', '2026-12', cumul=5 * MOIS)
    futurs = [m for m in _mois() if m['est_futur']]
    assert [m['mois'] for m in futurs] == ['2027-01', '2027-02', '2027-03']
    assert {(m['projete'], m['nb_locataires'], m['appele_reel']) for m in futurs} == {(MOIS, 1, None)}

@pytest.fixture
def ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard
    vraie = dashboard.get_tresorerie_previsionnelle
    monkeypatch.setattr(dashboard, 'get_tresorerie_previsionnelle', lambda f, p: vraie(f, p, aujourd_hui=JOUR))

    def lire(url='/tresorerie'):
        reponse = app_test.get(url)
        assert reponse.status_code == 200
        html = reponse.get_data(as_text=True)
        soupe = BeautifulSoup(html, 'html.parser')

        def texte(balise):
            return ' '.join(balise.get_text(' ', strip=True).split())
        cartes = {texte(c.select_one('.label')): texte(c.select_one('.number')) for c in soupe.select('.stat-card')}
        table = soupe.select_one('table.gl-montants-arrondis')
        lignes = [[texte(td) for td in tr.find_all('td')] for tr in table.select('tbody tr')]
        pied = [texte(td) for td in table.select('tfoot td')]
        series = {nom: json.loads(re.search(r'const ' + nom + r'\s*= (\[.*?\])', html).group(1))
                  for nom in ('labels', 'appele', 'encaisse', 'projete')}
        return cartes, lignes, pied, series, soupe
    return lire

def test_cartes_menu_graphique_et_tableau_disent_la_meme_periode_et_les_memes_montants(base, ecran):
    from helpers import montant_fr
    _flux(base, 'T-06', '2026-06', encaisse=MOIS)
    _flux(base, 'T-10', '2026-10', cumul=MOIS)
    _flux(base, 'T-11', '2026-11', cumul=2 * MOIS)
    _flux(base, 'T-12', '2026-12', cumul=3 * MOIS, encaisse=MOIS)
    cartes, lignes, pied, series, soupe = ecran()

    def fr(centimes):
        return ' '.join(montant_fr(centimes).split())
    assert cartes == {'Encaissé (6 mois)': fr(MOIS), 'Appelé (6 mois)': fr(3 * MOIS),
                      'Projeté hors TVA (12 mois)': fr(12 * MOIS), "Taux d'encaissement moy.": '33.3%'}
    assert [o['value'] for o in soupe.select('select[name=nb_passe] option[selected]')] == ['6']
    passes = [ligne for ligne in lignes if ligne[5] != 'Projection']
    assert len(passes) == 6 and len(lignes) - len(passes) == 12
    assert passes[0][0].startswith('Jul 2026') and passes[-1][0].startswith('Déc 2026')
    assert pied[1:5] == [cartes['Appelé (6 mois)'], cartes['Encaissé (6 mois)'], '33.3%', cartes['Projeté hors TVA (12 mois)']]
    assert len(series['labels']) == 18
    assert sum(v or 0 for v in series['appele']) == 3 * MOIS and sum(v or 0 for v in series['encaisse']) == MOIS
    assert sum(v or 0 for v in series['projete']) == 12 * MOIS
    assert 'Historique (mois en cours compris) :' in [' '.join(b.get_text().split()) for b in soupe.select('form label')]

def test_la_colonne_statut_montre_celui_de_la_ventilation(base, ecran):
    """Documentation retirée de la version publique."""
    _flux(base, 'T-08', '2026-08')
    _flux(base, 'T-09', '2026-09', encaisse=2 * MOIS)
    _flux(base, 'T-10', '2026-10', encaisse=MOIS - 1)
    _flux(base, 'T-11', '2026-11')
    _flux(base, 'T-12', '2026-12')
    _, lignes, _, _, _ = ecran()
    assert [ligne[5] for ligne in lignes[:6]] == ["Rien d'appelé", 'À jour', 'À jour', 'Partiel', 'Impayé', 'En attente']

def test_une_base_sans_flux_ne_montre_aucun_taux(db_test, ecran):
    """Documentation retirée de la version publique."""
    cartes, lignes, pied, _, _ = ecran()
    assert cartes["Taux d'encaissement moy."] == '—' and pied[3] == '—'
    assert {ligne[5] for ligne in lignes} == {"Rien d'appelé", 'Projection'}
