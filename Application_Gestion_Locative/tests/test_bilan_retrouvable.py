"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from threading import Barrier, Thread

import pytest

from helpers import montant_fr
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _texte
from tests.test_sortie_depot import _page, _restitution
from tests.test_v11_solde_depot_rendu import BAILLEUR, LOCATAIRE, SOLDE, _dit, _page_du_depot, _partir

BILAN = f'/locataires/{LOC}/sortie/bilan'
FICHE, SORTIE, DEPOT = f'/locataires/{LOC}/modifier', f'/locataires/{LOC}/sortie', f'/dg/{LOC}'
FICHE_LUE, CONGE = f'{FICHE}?vue_fiche=lecture', f'/conges/{LOC}'
PAGES = [FICHE, FICHE_LUE, '/locataires', DEPOT, SORTIE, CONGE]
LIBELLE, CORRIGER, CONFIRMER = 'Bilan de sortie et solde', 'Corriger le dépôt de garantie', 'Confirmer la sortie et archiver'
REFUS = ("Rien n'a été changé : la sortie est déjà enregistrée et le dépôt de garantie est noté « Restitué ». Pour corriger une "
         "erreur, utilisez « Corriger le dépôt de garantie » ; pour revoir le solde, « Bilan de sortie et solde ».")
RIEN_A_CONFIRMER = ("Sortie déjà enregistrée et dépôt « Restitué » : il n'y a rien à confirmer. Une seconde confirmation ferait "
                    "oublier au solde la somme déjà rendue. Une erreur dans le dépôt se corrige sur sa page.")

def _liens(page, adresse=BILAN):
    """Documentation retirée de la version publique."""
    return [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', texte)).strip()
            for texte in re.findall(rf'<a[^>]*href="{adresse}(?:\?[^"]*)?"[^>]*>(.*?)</a>', page, re.S)]

def _bandeau(page):
    bloc = re.search(r'<div[^>]*data-testid="sortie-deja-enregistree"[^>]*>(.*?)</a>\s*</div>', page, re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', bloc.group(1))).strip() if bloc else None

def _envoi(**champs):
    return _envoi_du_10_mai(**{**dict(date_sortie='2026-05-10', date_proposee='2026-05-10', remise_cles='2026-05-10',
                                      dg_loyers='0', retenue_proposee='0'), **champs})

RENDU = dict(statut_dg='Restitué', date_restitution='2026-05-25')

def _sortir(app_test, db_test, **champs):
    """Documentation retirée de la version publique."""
    app_test.post(SORTIE, data=_envoi(**champs))
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]

def _sortie_enregistree(app_test, db_test, **champs):
    _locataire(db_test)
    _sortir(app_test, db_test, **champs)

def _depots(db_test):
    return [tuple(ligne.values()) for ligne in _lire(
        db_test, "SELECT statut, COALESCE(date_restitution, '') AS jour, retenue_nettoyage FROM restitutions_dg ORDER BY rowid")]

def _toute_la_base(db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    try:
        tables = [nom for nom, in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {nom: conn.execute(f'SELECT * FROM "{nom}"').fetchall() for nom in tables}
    finally:
        conn.close()

def _attendus(adresse):
    """Documentation retirée de la version publique."""
    return [LIBELLE] * (2 if adresse == FICHE_LUE else 1)

@pytest.mark.parametrize('adresse', PAGES)
def test_depart_enregistre_un_lien_vers_le_bilan(app_test, db_test, adresse):
    _sortie_enregistree(app_test, db_test)
    page = _page(app_test, adresse)
    assert _liens(page) == _attendus(adresse)
    if 'vue_fiche' in adresse:
        assert page.index(f'href="{BILAN}') < page.index('data-fiche-edition')
    assert app_test.get(BILAN).status_code == 200

@pytest.mark.parametrize('cas', ['en place', 'congé donné', 'revenu après une ancienne sortie'])
@pytest.mark.parametrize('adresse', PAGES)
def test_locataire_en_place_rien_ne_change(app_test, db_test, adresse, cas):
    _locataire(db_test, conge='2026-12-01' if cas == 'congé donné' else None)
    if cas == 'revenu après une ancienne sortie':
        _restitution(db_test, 'Restitué')
    page = _page(app_test, adresse)
    assert _liens(page) == [] and LIBELLE not in page and _bandeau(page) is None
    if adresse == '/locataires':
        assert 'Enregistrer la sortie' in page
    if adresse == SORTIE:
        assert CONFIRMER in page and RIEN_A_CONFIRMER not in _texte(app_test.get(SORTIE))

def test_sortie_confirmee_a_une_date_a_venir_le_lien_parait(app_test, db_test):
    _locataire(db_test, fin='2099-12-31')
    app_test.post(SORTIE, data=_envoi(date_sortie='2099-03-31', date_proposee='2099-03-31', remise_cles='2099-03-31'))
    for adresse in PAGES:
        assert _liens(_page(app_test, adresse)) == _attendus(adresse), adresse
    assert app_test.get(BILAN).status_code == 200

@pytest.mark.parametrize('statut_dg', ['En cours', 'Litige', 'Restitué'])
def test_parti_aucune_page_ne_mene_a_l_ecran_de_sortie(app_test, db_test, statut_dg):
    """Documentation retirée de la version publique."""
    _locataire(db_test, conge='2026-04-10')
    _sortir(app_test, db_test, statut_dg=statut_dg, date_restitution='2026-05-25')
    app_test.post(DEPOT, data={'montant_dg': '1800.00', 'deductions': '120.00', 'motif_deductions': 'Provision',
                               'date_remise_cles': '2026-05-10', 'date_restitution': '2026-05-25', 'statut': statut_dg})
    for adresse in ('/aujourdhui', '/locataires', FICHE, FICHE_LUE, CONGE, '/conges', '/dg', DEPOT, f'{DEPOT}/apercu', BILAN,
                    '/archives', '/flux', '/renouvellement'):
        assert _liens(_page(app_test, adresse), SORTIE) == [], adresse

def test_en_place_la_page_du_conge_et_la_fiche_lue_menent_a_l_ecran_de_sortie(app_test, db_test):
    _locataire(db_test, conge='2026-04-10')
    assert _liens(_page(app_test, CONGE), SORTIE) == ['Enregistrer la sortie']
    assert _liens(_page(app_test, FICHE_LUE), SORTIE) == ['Sortie et bilan']

def test_locataire_remis_actif_le_lien_disparait(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, statut='Sorti')
    assert _liens(_page(app_test, FICHE)) == [LIBELLE]
    app_test.post(f'/locataires/{LOC}/remettre-actif')
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Actif'}]
    for adresse in PAGES:
        assert _liens(_page(app_test, adresse)) == [], adresse

def test_fiche_archivee_garde_le_lien(app_test, db_test):
    _sortie_enregistree(app_test, db_test)
    _executer(db_test, "UPDATE locataires SET archive=1")
    for adresse in (FICHE, FICHE_LUE, DEPOT, SORTIE, CONGE):
        assert _liens(_page(app_test, adresse)) == _attendus(adresse), adresse
    assert app_test.get(BILAN).status_code == 200

def test_le_statut_lu_est_celui_de_la_base(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    page = app_test.post(FICHE, data={'statut_locataire': 'Sorti', 'identite_complete': ''}).get_data(as_text=True)
    assert _liens(page) == []
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Actif'}]

def test_depot_en_cours_l_ecran_renvoie_au_bilan_et_laisse_confirmer(app_test, db_test):
    _sortie_enregistree(app_test, db_test)
    page = _page(app_test, SORTIE)
    assert _bandeau(page) == 'Départ déjà enregistré. Pour revoir le solde ou son PDF, ouvrez le bilan. ' + LIBELLE
    assert CONFIRMER in page and CORRIGER not in page

def test_depot_restitue_l_ecran_le_dit_et_ne_laisse_plus_confirmer(app_test, db_test):
    _sortie_enregistree(app_test, db_test, **RENDU)
    page = _page(app_test, SORTIE)
    assert _bandeau(page) == ('Départ déjà enregistré. Le dépôt de garantie est noté « Restitué » le 25/05/2026. Pour revoir le solde '
                              'ou son PDF, ouvrez le bilan. ' + LIBELLE)
    assert page.index('data-testid="sortie-deja-enregistree"') < page.index('name="dg_montant"')
    assert CONFIRMER not in page and 'Confirmer la sortie de' not in page
    assert RIEN_A_CONFIRMER in _texte(app_test.get(SORTIE))
    assert _liens(page) == [LIBELLE, LIBELLE] and CORRIGER in _liens(page, DEPOT)

def test_seule_la_derniere_ligne_du_depot_compte(app_test, db_test):
    _sortie_enregistree(app_test, db_test, **RENDU)
    _restitution(db_test, 'En cours')
    page = _page(app_test, SORTIE)
    assert '« Restitué »' not in _bandeau(page) and CONFIRMER in page

def test_seconde_sortie_refusee_rien_ne_change_en_base_et_le_solde_reste_juste(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, 0, 100000, '300.00', 'Restitué')
    assert _dit(_texte(app_test.get(BILAN))) == (LOCATAIRE, '1 200,00 €')
    avant = _toute_la_base(db_test)
    reponse = app_test.post(SORTIE, data=_envoi_du_10_mai(
        date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers='300.00', retenue_proposee='300.00',
        dg_montant='1000.00', jeton_restitution='second-onglet'))
    assert reponse.status_code == 200 and REFUS in _texte(reponse)
    page = reponse.get_data(as_text=True)
    assert CONFIRMER not in page and _liens(page) == [LIBELLE, LIBELLE] and CORRIGER in _liens(page, DEPOT)
    assert _toute_la_base(db_test) == avant
    assert _dit(_texte(app_test.get(BILAN))) == (LOCATAIRE, '1 200,00 €')

def test_seconde_sortie_refusee_meme_avec_restitue_et_une_autre_retenue(app_test, db_test):
    _sortie_enregistree(app_test, db_test, dg_nettoyage='80.00', **RENDU)
    avant = _toute_la_base(db_test)
    assert REFUS in _texte(app_test.post(SORTIE, data=_envoi(dg_nettoyage='50.00', **RENDU)))
    assert _toute_la_base(db_test) == avant

def test_double_envoi_du_meme_formulaire_reste_un_simple_rejeu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    envoi = _envoi(jeton_restitution='un-seul-formulaire', **RENDU)
    assert app_test.post(SORTIE, data=envoi).headers['Location'] == BILAN
    second = app_test.post(SORTIE, data=envoi)
    assert (second.status_code, second.headers['Location']) == (302, BILAN)
    assert 'Cette sortie a déjà été enregistrée.' in _texte(app_test.get(BILAN))
    assert _depots(db_test) == [('Restitué', '2026-05-25', 0)]

def test_deux_onglets_confirmes_en_meme_temps_une_seule_sortie(app_test, db_test):
    _locataire(db_test)
    depart, reponses = Barrier(2), {}

    def confirmer(onglet):
        client = app_test.application.test_client()
        depart.wait(timeout=20)
        reponse = client.post(SORTIE, data=_envoi(jeton_restitution=onglet, **RENDU))
        reponses[onglet] = (reponse.status_code, REFUS in _texte(reponse))
    fils = [Thread(target=confirmer, args=(onglet,)) for onglet in ('onglet-1', 'onglet-2')]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(timeout=60)
    assert sorted(reponses.values()) == [(200, True), (302, False)]
    assert _depots(db_test) == [('Restitué', '2026-05-25', 0)]

@pytest.mark.parametrize('statut', ['En cours', 'Litige'])
def test_depot_pas_encore_rendu_on_reconfirme_pour_corriger(app_test, db_test, statut):
    _sortie_enregistree(app_test, db_test, dg_nettoyage='80.00', statut_dg=statut)
    assert app_test.post(SORTIE, data=_envoi(dg_nettoyage='50.00', **RENDU)).headers['Location'] == BILAN
    assert _depots(db_test) == [(statut, '', 8000), ('Restitué', '2026-05-25', 5000)]

def test_locataire_revenu_apres_une_ancienne_sortie_peut_repartir(app_test, db_test):
    _locataire(db_test)
    _restitution(db_test, 'Restitué')
    _executer(db_test, "UPDATE restitutions_dg SET date_remise_cles = '2024-12-01'")
    assert app_test.post(SORTIE, data=_envoi()).headers['Location'] == BILAN
    assert [ligne[0] for ligne in _depots(db_test)] == ['Restitué', 'En cours']
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]

def test_locataire_sans_depot_part_et_se_reconfirme(app_test, db_test):
    _locataire(db_test, depot=0)
    for _ in range(2):
        assert app_test.post(SORTIE, data=_envoi(dg_montant='0', jeton_restitution=f'sans-depot-{_}')).headers['Location'] == BILAN
    assert [ligne[0] for ligne in _depots(db_test)] == ['En cours', 'En cours']

def test_le_depot_rendu_d_un_autre_ne_bloque_personne(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, date_expiration_bail,"
                       " statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, archive)"
                       " VALUES ('loc_ancien', 'bien_s', 'Fictif Ancien', '2020-01-01', '2024-12-31', 'Sorti', 90000, 12000, 180000, 0)")
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_dg,"
                       " montant_restitue, deductions, statut) VALUES ('r_ancien', 'loc_ancien', '2025-01-20', 180000, 180000, 180000, 0,"
                       " 'Restitué')")
    assert app_test.post(SORTIE, data=_envoi()).headers['Location'] == BILAN
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_dg,"
                       " montant_restitue, deductions, statut) VALUES ('r_ancien_2', 'loc_ancien', '2025-01-20', 180000, 180000, 180000, 0,"
                       " 'Restitué')")
    assert CONFIRMER in _page(app_test, SORTIE)
    assert app_test.post(SORTIE, data=_envoi(dg_nettoyage='50.00')).headers['Location'] == BILAN

def test_deduction_non_detaillee_d_un_locataire_revenu_mene_a_l_ecran_de_sortie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_restitution, depot_initial, montant_dg,"
                       " montant_restitue, deductions, statut) VALUES ('r_ancienne', ?, '2026-05-25', 180000, 180000, 165000, 15000,"
                       " 'Restitué')", (LOC,))
    page = app_test.get(BILAN)
    assert "Détaillez-la sur l'écran de sortie du locataire." in _texte(page)
    assert _liens(page.get_data(as_text=True), SORTIE) == ["Ouvrir l'écran de sortie du locataire"]
    assert _liens(page.get_data(as_text=True), DEPOT) == []

def test_corriger_sur_la_page_du_depot_change_le_solde(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, 0, 100000, '300.00', 'Restitué')
    _page_du_depot(app_test, 100000, '500.00', 'Restitué', somme_mal_notee='1')
    assert _dit(_texte(app_test.get(BILAN))) == (LOCATAIRE, '1 000,00 €')

def test_remis_en_cours_sur_la_page_du_depot_la_sortie_se_confirme_de_nouveau(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, 0, 100000, '300.00', 'Restitué')
    _page_du_depot(app_test, 100000, '300.00', 'En cours', somme_mal_notee='1')
    assert CONFIRMER in _page(app_test, SORTIE)

def test_deduction_non_detaillee_le_bilan_mene_la_ou_elle_se_detaille(app_test, db_test):
    """Documentation retirée de la version publique."""
    _sortie_enregistree(app_test, db_test)
    total = {'montant_dg': '1800.00', 'deductions': '150.00', 'date_remise_cles': '2026-05-10', 'date_restitution': '2026-05-25'}
    debut = "Bilan à vérifier : la déduction de 150,00 € n'est pas détaillée. Détaillez-la sur "
    for statut in ('En cours', 'Litige', 'Restitué'):
        app_test.post(DEPOT, data={**total, 'statut': statut})
        page = app_test.get(BILAN)
        assert debut + 'la page du dépôt de garantie.' in _texte(page).replace('\xa0', ' ').replace('\u202f', ' '), statut
        assert (_liens(page.get_data(as_text=True), DEPOT), _liens(page.get_data(as_text=True), SORTIE)) == ([CORRIGER], []), statut
    app_test.post(DEPOT, data={**total, 'statut': 'Restitué', 'retenue_autres': '150.00'})
    assert 'Bilan à vérifier' not in _texte(app_test.get(BILAN))

@pytest.mark.parametrize('case, ecrit, suivant', [
    ('deductions', 'Provision <fictive>', 'Provision <fictive>'),
    ('retenue_loyers', 'Loyers impayés : ' + montant_fr(15000), 'Loyers et charges dus : ' + montant_fr(12000)),
], ids=['tape_a_la_main', 'ecrit_par_le_logiciel'])
def test_le_motif_reparait_et_celui_du_logiciel_suit_le_montant(app_test, db_test, case, ecrit, suivant):
    """Documentation retirée de la version publique."""
    _sortie_enregistree(app_test, db_test)
    champs = {'montant_dg': '1800.00', 'date_remise_cles': '2026-05-10', 'date_restitution': '2026-05-25', 'statut': 'En cours'}

    def motif():
        page = _page(app_test, DEPOT)
        return html.unescape(re.search(r'<textarea name="motif_deductions"[^>]*>(.*?)</textarea>', page, re.S).group(1))
    app_test.post(DEPOT, data={**champs, case: '150.00', 'motif_deductions': ecrit})
    assert motif() == ecrit and '<fictive>' not in _page(app_test, DEPOT)

    app_test.post(DEPOT, data={**champs, 'retenue_loyers': '120.00', 'motif_deductions': motif()})

    assert motif() == suivant

def test_depart_pas_encore_enregistre_le_bilan_mene_toujours_a_l_ecran_de_sortie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test)
    app_test.post(DEPOT, data={'montant_dg': '1800.00', 'deductions': '150.00', 'date_remise_cles': '2026-05-10',
                               'date_restitution': '2026-05-25', 'statut': 'En cours'})
    page = app_test.get(BILAN)
    assert "n'est pas détaillée. Détaillez-la sur l'écran de sortie du locataire." in _texte(page)
    page = page.get_data(as_text=True)
    assert (_liens(page, DEPOT), _liens(page, SORTIE)) == ([], ["Ouvrir l'écran de sortie du locataire"])

@pytest.mark.parametrize('depot, solde', [(180000, '1 800,00 €'), (0, '')], ids=['depot_sans_retenue', 'sans_depot'])
def test_rien_de_garde_le_bilan_ne_demande_rien(app_test, db_test, depot, solde):
    """Documentation retirée de la version publique."""
    _locataire(db_test, depot=depot)
    _sortir(app_test, db_test, dg_montant=f'{depot / 100:.2f}')
    page = app_test.get(BILAN)
    texte, page = _texte(page), page.get_data(as_text=True)
    assert 'Bilan à vérifier' not in texte and _dit(texte) == ((BAILLEUR, solde) if solde else (SOLDE, ''))
    assert (_liens(page, DEPOT), _liens(page, SORTIE)) == ([], [])
