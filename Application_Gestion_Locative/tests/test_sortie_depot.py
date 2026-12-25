"""Documentation retirée de la version publique."""
import html
import re

import pytest

from db.entites import get_locataire
from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import (LOC, _creer, _envoi_du_10_mai, _executer, _lire, _locataire, _loyers, _mars_solde_avril_absent,
                                       _reclame, _solde, _sortir, _texte)

ALERTE = ("La sortie de ce locataire n'est pas encore enregistrée : la retenue proposée peut être fausse. "
          "Enregistrez d'abord la sortie.")

def _page(app_test, adresse):
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200, adresse
    return reponse.get_data(as_text=True)

def _liens(page):
    """Documentation retirée de la version publique."""
    return len(re.findall(rf'href="/dg/{LOC}["?]', page))

def _alerte(page):
    """Documentation retirée de la version publique."""
    bloc = re.search(r'<div[^>]*data-testid="sortie-non-enregistree"[^>]*>(.*?)</div>', page, re.S)
    if not bloc:
        return None
    texte = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', bloc.group(1)))).strip()
    return texte, re.search(r'href="([^"]+)"', bloc.group(1)).group(1)

def _restitution(db_test, statut='En cours'):
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_dg,"
                       " montant_restitue, deductions, statut) VALUES ('r_fictive', ?, '2026-05-25', 180000, 180000, 180000, 0, ?)",
              (LOC, statut))

def test_h1_ecran_de_sortie_sans_lien_avant_la_sortie(app_test, db_test):
    _locataire(db_test)
    page = _page(app_test, f'/locataires/{LOC}/sortie')
    assert 'Liste EDL du bien' in page
    assert _liens(page) == 0 and 'Suivi DG' not in page

def test_h1_ecran_de_sortie_refuse_sans_lien_non_plus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    reponse = app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(dg_montant='abc'))
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 200 and 'Liste EDL du bien' in page
    assert _liens(page) == 0
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Actif'}]

@pytest.mark.parametrize('trace', ['sorti', 'restitution'])
def test_h1_ecran_de_sortie_avec_lien_une_fois_la_sortie_enregistree(app_test, db_test, trace):
    _locataire(db_test, statut='Sorti' if trace == 'sorti' else 'Actif')
    if trace == 'restitution':
        _restitution(db_test)
    page = _page(app_test, f'/locataires/{LOC}/sortie')
    assert _liens(page) == 1 and 'Suivi DG' in page

def _etapes_du_depot():
    from db.gestion import get_timeline_sortie
    frise = get_timeline_sortie(LOC, dict(get_locataire(LOC)))
    assert [e['label'] for e in frise][-2:] == ['DG en cours', 'DG restitué']
    assert frise[0]['endpoint'] == 'locatif.conge_detail'
    return [e['endpoint'] for e in frise[-2:]]

def test_h2_frise_du_conge_etapes_montrees_sans_adresse_avant_la_sortie(app_test, db_test):
    _locataire(db_test, conge='2026-04-10')
    assert _etapes_du_depot() == ['', '']
    page = _page(app_test, f'/conges/{LOC}')
    assert 'DG en cours' in page and 'DG restitué' in page
    assert _liens(page) == 0 and page.count('Étape non encore atteignable') >= 2

@pytest.mark.parametrize('trace', ['sorti', 'restitution'])
def test_h2_frise_du_conge_etapes_cliquables_une_fois_la_sortie_enregistree(app_test, db_test, trace):
    _locataire(db_test, conge='2026-04-10', statut='Sorti' if trace == 'sorti' else 'Actif')
    if trace == 'restitution':
        _restitution(db_test)
    assert _etapes_du_depot() == ['locatif.dg_restitution'] * 2
    page = _page(app_test, f'/conges/{LOC}')
    assert _liens(page) == 2 + 1
    assert 'Traiter le dépôt de garantie' in page

def test_h3_page_du_depot_alerte_avant_la_sortie_et_rien_n_est_bloque(app_test, db_test):
    _locataire(db_test)
    page = _page(app_test, f'/dg/{LOC}')
    assert _alerte(page) == (ALERTE, f'/locataires/{LOC}/sortie')
    assert page.index('data-testid="sortie-non-enregistree"') < page.index('DG en cours')
    assert _liens(page) == 0
    app_test.post(f'/dg/{LOC}', data={'montant_dg': '1800.00', 'deductions': '0', 'statut': 'En cours',
                                      'date_remise_cles': '2026-05-10', 'date_restitution': '2026-05-25'})
    assert [r['montant_restitue'] for r in _lire(db_test, "SELECT montant_restitue FROM restitutions_dg")] == [180000]

def test_h3_page_du_depot_refusee_garde_l_alerte(app_test, db_test):
    _locataire(db_test)
    reponse = app_test.post(f'/dg/{LOC}', data={'montant_dg': '1800.00', 'deductions': '0', 'date_remise_cles': ''})
    assert _alerte(reponse.get_data(as_text=True)) == (ALERTE, f'/locataires/{LOC}/sortie')
    assert _lire(db_test, "SELECT 1 FROM restitutions_dg") == []

def test_h3_page_du_depot_sans_alerte_une_fois_le_locataire_sorti(app_test, db_test):
    _locataire(db_test, statut='Sorti')
    page = _page(app_test, f'/dg/{LOC}')
    assert _alerte(page) is None and _liens(page) == 2

def test_h3_restitution_saisie_trop_tot_l_alerte_reste_et_les_liens_permettent_de_corriger(app_test, db_test):
    _locataire(db_test)
    _restitution(db_test)
    page = _page(app_test, f'/dg/{LOC}')
    assert _alerte(page) == (ALERTE, f'/locataires/{LOC}/sortie') and _liens(page) == 2

def test_h4_seul_mai_impaye_cles_au_10_mai_la_lettre_porte_329_03(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    avant = _page(app_test, f'/locataires/{LOC}/sortie?date_sortie=2027-05-10')
    assert _liens(avant) == 0 and 'name="retenue_proposee" value="329.03"' in avant
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai())
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]
    page = _page(app_test, f'/dg/{LOC}')
    assert _alerte(page) is None
    lettre = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', _page(app_test, f'/dg/{LOC}/lettre'))))
    assert '329,03' in lettre and '1 470,97' in lettre
    assert '822,58' not in lettre and '977,42' not in lettre

def test_h5_une_seule_lecture_de_la_regle():
    """Documentation retirée de la version publique."""
    import database
    from db import gestion
    from routes.locatif import contentieux
    assert database.sortie_enregistree is gestion.sortie_enregistree and contentieux.sortie_enregistree is gestion.sortie_enregistree

PHRASE_ENTIER = 'Le loyer est créé pour le mois entier ; le solde le ramène à la date de sortie.'

def _annonce(jour, mois):
    """Documentation retirée de la version publique."""
    ligne, = [m for m in _solde(jour)['mois_manquants']['manquants'] if m['mois'] == mois]
    assert ligne['total'] == ligne['loyer'] + ligne['charges'] + ligne['tva']
    return ligne['loyer'], ligne['charges'], ligne['tva'], ligne['jours'], ligne['entier']

def test_i1_conge_du_locataire_510_00_partout(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    from db.operations import get_stats
    _locataire(db_test, conge='2026-03-15', depot=0)
    generer_flux_mensuels('2026-05')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2026-05-05'")
    assert _annonce('2026-06-15', '2026-06') == (45000, 6000, 0, 15, False)
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2026-06-15'))
    assert 'Juin 2026 : 510,00 € (15 jours sur 30)' in ecran and PHRASE_ENTIER not in ecran
    _creer(app_test, '2026-06', '2026-06-15')
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2026-06')] == [(45000, 6000)]

    def partout():
        apercu = _texte(app_test.get(f'/relances/{LOC}?palier_force=1'))
        assert app_test.get(f'/relances/{LOC}/pdf?palier_force=1').status_code == 200
        pdf = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', moteur_pdf[-1])))
        for texte in (apercu, pdf):
            assert '510,00' in texte and '1 020,00' not in texte
        assert _solde('2026-06-15')['bilan_flux']['total_du'] == 51000
        assert _reclame() == (51000, 51000) and get_stats()['impaye_mois'] == 51000

    partout()
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie='2026-06-15', date_proposee='2026-06-15', remise_cles='2026-06-15', dg_montant='0', dg_loyers='0',
        retenue_proposee='0'))
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]
    partout()

@pytest.mark.parametrize('champs, bailleur, attendu', [
    ({'conge': '2026-03-15'}, '', (45000, 6000)),
    ({'conge': '2026-03-15', 'fin': '2026-06-10', 'tacite': 0}, '', (30000, 4000)),
    ({'fin': '2026-06-20'}, '2025-11-01', (60000, 8000)),
], ids=['conge_locataire', 'preavis_borne_par_le_terme', 'conge_bailleur'])
def test_i2_conge_exactement_le_loyer_de_la_generation_ordinaire(app_test, db_test, champs, bailleur, attendu):
    _locataire(db_test, **champs)
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur=?", (bailleur,))
    colonnes = ("SELECT id_transaction, loyer_hc_appele, charges_appelees, total_appele, solde_comptable, notes_paiement,"
                " taux_tva_pdm, tva_appelee, tva_base_ht FROM flux_financiers")
    annonce = _annonce('2026-06-08', '2026-06')
    _creer(app_test, '2026-06', '2026-06-08')
    depuis_la_sortie = _lire(db_test, colonnes)
    _executer(db_test, "DELETE FROM flux_financiers")
    generer_flux_mensuels('2026-06')
    assert depuis_la_sortie == _lire(db_test, colonnes) and len(depuis_la_sortie) == 1
    assert (depuis_la_sortie[0]['loyer_hc_appele'], depuis_la_sortie[0]['charges_appelees']) == attendu == annonce[:2]

@pytest.mark.parametrize('champs, mois, jour, montants, duree, ramene', [
    ({}, '2026-06', '2026-06-10', (90000, 12000), '1 020,00 € (30 jours sur 30)', True),
    ({'conge': '2026-03-15'}, '2026-05', '2026-05-20', (90000, 12000), '1 020,00 € (31 jours sur 31)', False),
    ({'conge': '2026-03-15'}, '2026-07', '2026-07-20', (58065, 7742), '658,07 € (20 jours sur 31)', False),
], ids=['sans_conge', 'avant_la_fin_du_preavis', 'apres_la_fin_du_preavis'])
def test_i3_mois_annonce_et_ecrit(app_test, db_test, champs, mois, jour, montants, duree, ramene):
    _locataire(db_test, **champs)
    assert _annonce(jour, mois) == (*montants, 0, int(duree.split('(')[1].split()[0]), ramene)
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={jour}'))
    assert duree in ecran and (PHRASE_ENTIER in ecran) == ramene
    _creer(app_test, mois, jour)
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, mois)] == [montants]

def test_i4_sans_conge_un_depart_repousse_reste_du_en_entier(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    _creer(app_test, '2026-06', '2026-06-10')
    assert [_solde(j)['bilan_flux']['total_du'] for j in ('2026-06-10', '2026-06-20', '2026-06-30')] == [34000, 68000, 102000]

@pytest.mark.parametrize('par', ['fiche', 'ecran_de_sortie'])
def test_i5_deja_sorti_jusqu_au_depart(app_test, db_test, par):
    """Documentation retirée de la version publique."""
    if par == 'fiche':
        _mars_solde_avril_absent(db_test)
    else:
        _locataire(db_test)
        generer_flux_mensuels('2027-03')
        _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2027-03-05'")
        _sortir(app_test, '2027-04-10')
    for demandee in ('2027-04-10', '2027-04-20', '2027-04-30'):
        assert _annonce(demandee, '2027-04') == (30000, 4000, 0, 10, False), demandee
    assert PHRASE_ENTIER not in _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-04-10'))
    _creer(app_test, '2027-04', '2027-04-30')
    assert [(f['loyer_hc_appele'], f['charges_appelees']) for f in _loyers(db_test, '2027-04')] == [(30000, 4000)]

def test_i5_deja_sorti_un_mois_entier_d_avant_le_depart_sans_la_phrase(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    generer_flux_mensuels('2027-02')
    _sortir(app_test, '2027-04-10')
    assert _annonce('2027-04-10', '2027-03') == (90000, 12000, 0, 31, False)
    assert _annonce('2027-04-10', '2027-04') == (30000, 4000, 0, 10, False)
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie'))
    assert 'Mars 2027 : 1 020,00 € (31 jours sur 31)' in ecran and PHRASE_ENTIER not in ecran

@pytest.mark.parametrize('statut, conge, attendu', [
    ('Actif', '', (100000, 8000, 10000)),
    ('Actif', '2026-10-01', (100000, 8000, 10000)),
    ('Sorti', '', (33333, 2667, 3333)),
], ids=['en_place', 'conge_commercial', 'sorti'])
def test_i6_tva_d_un_bail_commercial_annoncee_ecrite_et_au_solde(app_test, db_test, statut, conge, attendu):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', regularisees='oui', impots=0)
    _executer(db_test, "UPDATE locataires SET statut_locataire=?, date_conge_locataire=?", (statut, conge))
    ligne, = calculer_solde_tout_compte(loc, '2027-04-10')['mois_manquants']['manquants']
    assert (ligne['loyer'], ligne['charges'], ligne['tva']) == attendu
    app_test.post(f'/flux/sortie/{loc}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'})
    assert [tuple(f.values()) for f in _loyers(db_test, '2027-04')] == [attendu]
    assert calculer_solde_tout_compte(loc, '2027-04-10')['bilan_flux']['total_du'] == 39333

def test_i7_tva_au_forfait_d_un_loyer_deja_au_montant_du_depart_jamais_reduite_deux_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    from tests.test_tvaloy_l4a_generation import _semer
    loc = _semer(db_test, nature='ht', forfait=True)
    _executer(db_test, "UPDATE locataires SET statut_locataire='Sorti'")
    app_test.post(f'/flux/sortie/{loc}/loyer', data={'mois': '2027-04', 'date_sortie': '2027-04-10', 'choix': 'creer'})
    assert [tuple(f.values()) for f in _loyers(db_test, '2027-04')] == [(33333, 2667, 3600)]
    assert calculer_solde_tout_compte(loc, '2027-04-10')['bilan_flux']['total_du'] == 39600

@pytest.mark.parametrize('second, montant_juste', [('2027-04-30', 90000), ('2027-05-05', 90000), ('2027-04-20', 60000)])
def test_j1_loyer_cree_pour_un_depart_plus_ancien_dit_sur_les_deux_ecrans(app_test, db_test, second, montant_juste):
    _locataire(db_test)
    generer_flux_mensuels('2027-03')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=total_appele, date_encaissement='2026-12-01'")
    _sortir(app_test, '2027-04-10')
    _creer(app_test, '2027-04', '2027-04-10', 'bilan')

    def dits():
        """Documentation retirée de la version publique."""
        pages = [_texte(app_test.get(f'/locataires/{LOC}/{e}')) for e in ('sortie', 'sortie/bilan')]
        return [re.findall(r"Loyer créé seulement jusqu'au 10/04/2027 : avril 2027 \(([^)]*)\), alors que le départ est plus tardif\. "
                           r"Corrigez-le dans la liste des loyers\.", p) for p in pages]

    assert dits() == [[], []]
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele=20000 WHERE mois_facturation='2027-04'")
    assert dits() == [[], []]
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele=30000 WHERE mois_facturation='2027-04'")
    _sortir(app_test, second)
    assert dits() == [['340,00 €'], ['340,00 €']]
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele=? WHERE mois_facturation='2027-04'", (montant_juste,))
    assert dits() == [[], []]

def _repris(page):
    """Documentation retirée de la version publique."""
    return [re.search(r'name="(\w+)"', balise).group(1) for balise in re.findall(r'<input\b[^>]*data-carte-resynchroniser[^>]*>', page)]

@pytest.mark.parametrize('champs, repris', [
    ({}, ['date_proposee', 'retenue_proposee', 'dg_loyers']),
    ({'dg_montant': 'abc'}, []),
    ({'dg_loyers': '200.00', 'exception_edl_sortie': ''}, []),
], ids=['retenue_recalculee', 'depot_illisible', 'retenue_a_la_main'])
def test_k1_seule_la_retenue_recalculee_est_reprise_dans_la_carte(app_test, db_test, champs, repris):
    _locataire(db_test)
    generer_flux_mensuels('2027-05')
    assert _repris(_page(app_test, f'/locataires/{LOC}/sortie?date_sortie=2027-05-12')) == []
    envoi = _envoi_du_10_mai(**{'date_proposee': '2027-05-12', 'retenue_proposee': '394.84', 'dg_loyers': '394.84', **champs})
    page = app_test.post(f'/locataires/{LOC}/sortie', data=envoi).get_data(as_text=True)
    assert _repris(page) == repris
    assert ('name="dg_loyers" id="dg_loyers"' in page) and _lire(db_test, "SELECT statut_locataire FROM locataires")[0]['statut_locataire'] == 'Actif'

def test_k2_calculer_a_cette_date_recharge_la_fiche_et_non_la_page_du_dessus(app_test, db_test):
    _locataire(db_test)
    page = html.unescape(_page(app_test, f'/locataires/{LOC}/sortie'))
    assert (f'naviguerDepuisFiche("/locataires/{LOC}/sortie" + "?date_sortie=" + '
            'encodeURIComponent(this.form.date_sortie.value) + (this.form.motif_fin ? "&motif_fin=" + '
            'encodeURIComponent(this.form.motif_fin.value) + "&date_fin=" + encodeURIComponent(this.form.date_fin.value) : "") + '
            '"&remise_cles=" + encodeURIComponent(this.form.remise_cles.value))') in page
    assert 'window.location.search =' not in page
    assert not re.search(r'class="[^"]*\balert\b[^"]*"[^>]*id="date_non_calculee"', page)

def _rendre(db_test, id_rest, statut, loc=LOC, date_restitution='', cles='2027-05-10', depot=90000):
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, date_remise_cles, depot_initial,"
                       " montant_dg, montant_restitue, deductions, statut) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
              (id_rest, loc, date_restitution, cles, depot, depot, depot, statut))

def _alertes(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    from datetime import date
    from db import alertes

    class Jour(date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(jour)
    monkeypatch.setattr(alertes, 'date', Jour)
    lues = [([a['id_locataire'] for a in alertes.get_alertes_dg_delai(jours_horizon=0, id_societe=s)],
             [a['id_locataire'] for a in alertes.get_alertes_dg_non_restituees(id_societe=s)]) for s in (None, 'soc_s')]
    assert lues[0] == lues[1]
    return lues[0]

def _sorti(db_test, depot=90000):
    """Documentation retirée de la version publique."""
    _locataire(db_test, fin='', depot=depot, statut='Sorti')

@pytest.mark.parametrize('statuts, alerte', [
    (['En cours', 'Restitué'], False),
    (['En cours'], True),
    (['En cours', 'En cours'], True),
    (['En cours', 'Restitué', 'Litige'], True),
    (['Restitué', 'En cours'], True),
], ids=['rendu', 'en_cours', 'en_cours_deux_fois', 'rouverte_en_litige', 'rouverte_en_cours'])
def test_l1_depot_deja_rendu_plus_d_alerte(db_test, monkeypatch, statuts, alerte):
    """Documentation retirée de la version publique."""
    _sorti(db_test)
    for rang, statut in enumerate(statuts):
        _rendre(db_test, f'r{rang}', statut, date_restitution='2027-06-05')
    for jour in ('2027-06-11', '2027-07-11'):
        assert _alertes(monkeypatch, jour) == (([LOC], [LOC]) if alerte else ([], []))

def test_l2_l_ordre_d_enregistrement_decide_et_non_la_date_ni_l_identifiant(db_test, monkeypatch):
    _sorti(db_test)
    _rendre(db_test, 'z', 'En cours', date_restitution='2027-06-20')
    _rendre(db_test, 'a', 'Restitué', date_restitution='2027-06-05')
    assert _alertes(monkeypatch, '2027-07-11') == ([], [])
    _rendre(db_test, 'b', 'En cours', date_restitution='2027-06-01')
    assert _alertes(monkeypatch, '2027-07-11') == ([LOC], [LOC])

def test_l3_deux_locataires_chacun_sa_derniere_restitution(db_test, monkeypatch):
    _sorti(db_test)
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,"
                       " statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, archive)"
                       " VALUES ('loc_deux', 'bien_s', 'Fictive Durand', '2024-01-01', '', 'Sorti', 50000, 0, 50000, 0)")
    _rendre(db_test, 'r1', 'En cours')
    _rendre(db_test, 'r2', 'En cours', loc='loc_deux', depot=50000)
    assert [sorted(x) for x in _alertes(monkeypatch, '2027-06-11')] == [['loc_deux', LOC]] * 2
    _rendre(db_test, 'r3', 'Restitué', date_restitution='2027-06-05')
    assert _alertes(monkeypatch, '2027-06-11') == (['loc_deux'], ['loc_deux'])
    _rendre(db_test, 'r4', 'Restitué', loc='loc_deux', depot=50000, date_restitution='2027-06-05')
    assert _alertes(monkeypatch, '2027-06-11') == ([], [])

def test_l4_sans_restitution_le_depot_reste_signale(db_test, monkeypatch):
    from db.alertes import get_alertes_dg_manquantes
    _sorti(db_test)
    assert _alertes(monkeypatch, '2027-06-11') == ([], [LOC])
    assert [(a['id_locataire'], a['niveau_alerte']) for a in get_alertes_dg_manquantes()] == [(LOC, 'critique')]

def test_l5_depot_nul_aucune_alerte(db_test, monkeypatch):
    _sorti(db_test, depot=0)
    _rendre(db_test, 'r1', 'En cours', depot=0)
    assert _alertes(monkeypatch, '2027-07-11') == ([], [])
    _rendre(db_test, 'r2', 'En cours', depot=90000)
    assert _alertes(monkeypatch, '2027-07-11') == ([LOC], [])

INCONNUES = 'Les charges réelles de 2027 ne sont pas encore connues : la régularisation se fera avec le décompte.'
A_CONFIRMER = 'À confirmer avec le décompte définitif avant tout remboursement.'
INCOMPLET = 'Le complément annoncé pour la sortie est donc incomplet.'

def _depense(db_test, montant, categorie='Charges de copropriété', recuperable=1, part_teom=None):
    _executer(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable,"
                       " archive, part_teom) VALUES (?, '2027-04-01', ?, 'Fictive', ?, 'soc_s', 'bien_s', ?, 0, ?)",
              (f'dep_{categorie[:3]}', categorie, montant, recuperable, part_teom))

def _teom_sans_cle(db_test):
    """Documentation retirée de la version publique."""
    _depense(db_test, 100000, 'Taxe foncière', 0, 34200)

def _regularisation(db_test, annee=2027, reelles=30000, archive=0):
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart,"
                       " statut, archive) VALUES ('reg_fictive', ?, ?, 24000, ?, ?, 'A régulariser', ?)",
              (annee, LOC, reelles, reelles - 24000, archive))

def _messages_de_charges(app_test, db_test, preparer, **champs):
    """Documentation retirée de la version publique."""
    from db.loyers import calculer_charges_reelles
    _locataire(db_test)
    for colonne, valeur in champs.items():
        _executer(db_test, f"UPDATE locataires SET {colonne}=?", (valeur,))
    generer_flux_mensuels('2027-03')
    generer_flux_mensuels('2027-05')
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                       " total_appele) VALUES ('avril', '2027-04', ?, 0, 0, 0)", (LOC,))
    preparer(db_test)
    assert app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai()).status_code == 302
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]
    with app_test.session_transaction() as session:
        messages = [str(m) for _genre, m in session['_flashes']]
    assert messages[0].startswith('Sortie enregistrée.')
    return messages[1:], calculer_charges_reelles(LOC, 2027)['ecart']

@pytest.mark.parametrize('champs', [{'type_charges': 'Forfait'}, {'mode_charges_commercial': 'forfait_contractuel'}],
                         ids=['forfait', 'forfait_du_bail_commercial'])
@pytest.mark.parametrize('preparer', [lambda db: _depense(db, 500000), lambda db: _depense(db, 1000), _teom_sans_cle],
                         ids=['depenses_superieures', 'depenses_inferieures', 'point_bloquant'])
def test_m1_au_forfait_aucun_message_de_charges(app_test, db_test, champs, preparer):
    """Documentation retirée de la version publique."""
    messages, ecart = _messages_de_charges(app_test, db_test, preparer, **champs)
    assert messages == [] and ecart != 0

def test_m2_regularisation_de_l_annee_deja_etablie_le_bilan_la_montre(app_test, db_test):
    messages, ecart = _messages_de_charges(app_test, db_test, _regularisation)
    assert messages == [] and ecart < 0

    bilan = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan')).replace('\xa0', ' ')
    assert ("Régularisation à refaire : elle compte 240,00 € de provisions, les loyers en donnent 158,71 € jusqu'au 10/05/2027."
            in bilan) and 'En attente' not in bilan

@pytest.mark.parametrize('preparer', [
    lambda db: None,
    lambda db: _regularisation(db, archive=1),
    lambda db: _regularisation(db, annee=2026),
    lambda db: _regularisation(db, reelles=0),
], ids=['rien_de_saisi', 'archivee', 'autre_annee', 'sans_charges_reelles'])
def test_m3_charges_pas_encore_connues_ni_montant_ni_remboursement(app_test, db_test, preparer):
    messages, ecart = _messages_de_charges(app_test, db_test, preparer)

    assert messages == [INCONNUES] and ecart == -15871

def test_m4_une_partie_des_charges_saisie_trop_percu_a_confirmer(app_test, db_test):
    messages, ecart = _messages_de_charges(app_test, db_test, lambda db: _depense(db, 10000))
    assert -24000 < ecart < 0 and len(messages) == 1
    assert f'Régularisation nécessaire : {-ecart / 100:.2f} € de trop-perçu à rembourser au locataire. {A_CONFIRMER}' in messages[0]
    assert 'Créer la régularisation</a>' in messages[0]

def test_m5_complement_inchange(app_test, db_test):
    messages, ecart = _messages_de_charges(app_test, db_test, lambda db: _depense(db, 500000))
    assert ecart > 0 and len(messages) == 1
    assert f'le locataire doit {ecart / 100:.2f} € de complément de charges. <a href=' in messages[0] and A_CONFIRMER not in messages[0]

@pytest.mark.parametrize('copropriete, suite', [(0, INCONNUES), (10000, A_CONFIRMER), (500000, 'le locataire doit')],
                         ids=['sans_montant', 'trop_percu', 'complement'])
def test_m6_point_bloquant_incomplet_dit_seulement_si_un_montant_suit(app_test, db_test, copropriete, suite):
    def preparer(db):
        _teom_sans_cle(db)
        if copropriete:
            _depense(db, copropriete)
    messages, _ecart = _messages_de_charges(app_test, db_test, preparer)
    point, message = messages
    assert 'Part du local dans la TEOM à saisir' in point and point.endswith(INCOMPLET) is bool(copropriete)
    assert INCOMPLET not in message and suite in message

def test_m7_sans_provision_ni_charge_rien_a_regulariser(app_test, db_test):
    messages, ecart = _messages_de_charges(app_test, db_test, lambda db: _executer(db, "UPDATE flux_financiers SET charges_appelees=0"))
    assert ecart == 0 and messages == ['Aucune régularisation de charges à effectuer pour 2027.']

@pytest.mark.parametrize('etats, phrase', [
    ([], None),
    (['Entree'], None),
    (['Sortie'], "justifiées par l'état des lieux de sortie du 10/05/2026."),
    (['Entree', 'Sortie'], "justifiées par l'état des lieux de sortie du 10/05/2026, comparé à l'état des lieux d'entrée du 01/01/2025."),
], ids=['aucun', 'entree_seule', 'sortie_seule', 'les_deux'])
def test_n1_la_lettre_ne_cite_que_les_etats_des_lieux_enregistres(app_test, db_test, moteur_pdf, etats, phrase):  # noqa: F811
    _locataire(db_test, statut='Sorti')
    _rendre(db_test, 'r1', 'En cours', cles='2026-05-10', depot=180000)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, archive) VALUES ('m', '2026-05', ?, 1)",
              (LOC,))
    _executer(db_test, "UPDATE restitutions_dg SET retenue_degradations=15000, montant_restitue=165000")
    for etat in etats:
        _executer(db_test, "INSERT INTO etats_lieux (id_locataire, id_bien, type_edl, date_edl, statut) VALUES (?, 'bien_s', ?, ?, 'Validé')",
                  (LOC, etat, '2025-01-01' if etat == 'Entree' else '2026-05-10'))
    apercu = _texte(app_test.get(f'/dg/{LOC}/lettre'))
    assert app_test.get(f'/dg/{LOC}/lettre/pdf').status_code == 200
    pdf = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', moteur_pdf[-1])))
    for texte in (apercu, pdf):
        assert '150,00' in texte and '1 650,00' in texte
        if phrase:
            assert phrase in texte
        else:
            assert 'justifiées par' not in texte and "état des lieux d'entrée" not in texte
