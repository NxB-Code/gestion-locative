"""Documentation retirée de la version publique."""
import html
import re
import sqlite3
from datetime import date
from threading import Barrier, BrokenBarrierError, Thread

import pytest
from bs4 import BeautifulSoup

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire

BILAN, DEPOT = f'/locataires/{LOC}/sortie/bilan', f'/dg/{LOC}'
SORTIE = f'/locataires/{LOC}/sortie?date_sortie=2026-01-31'
VIREMENT = f'/dg/{LOC}/virement-du-reste'
CASE_MAL_NOTEE = 'somme_mal_notee'
LIGNES = ("SELECT montant_restitue, retenue_loyers, date_restitution, statut, motif_deductions, notes"
          " FROM restitutions_dg ORDER BY rowid")

def _plat(page):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', page)))

def _lu(app_test, adresse):
    reponse = app_test.get(adresse, follow_redirects=True)
    assert reponse.status_code == 200, adresse
    return _plat(reponse.get_data(as_text=True))

PHRASE = 'Provision sur charges, en attendant les comptes de la copropriété'

def _partir(app_test, db_test, *, case='160.00', rendu_le='2026-02-20', paye=90000, regul=None, statut='Restitué'):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-01-05'", (paye,))
    champs = dict(date_sortie='2026-01-31', date_proposee='2026-01-31', remise_cles='2026-01-31', dg_loyers=case,
                  retenue_proposee=case, dg_montant='800.00', statut_dg=statut)
    if statut == 'Restitué':
        champs['date_restitution'] = rendu_le
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**champs))
    assert len(_lire(db_test, LIGNES)) == 1
    if regul is not None:
        _regulariser(db_test, regul)

def _regulariser(db_test, ecart):
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, id_locataire, annee, charges_appelees, charges_reelles,"
                       " ecart, charges_appelees_modifiee_manuellement, statut) VALUES ('REG-F', ?, 2026, 10000, ?, ?, 1,"
                       " 'Régularisé')", (LOC, 10000 + ecart, ecart))

def _assemblee(db_test, date_ag='2026-06-15'):
    """Documentation retirée de la version publique."""
    _executer(db_test, "INSERT INTO copro_coproprietes (id_copro, nom, id_societe) VALUES (1, 'Immeuble Fictif', 'soc_s')")
    _executer(db_test, "INSERT INTO copro_lots (id_copro, id_bien, numero_lot) VALUES (1, 'bien_s', '1')")
    _executer(db_test, "INSERT INTO copro_exercices (id_copro, date_debut, date_fin, date_ag_comptes)"
                       " VALUES (1, '2025-02-01', '2026-01-31', ?)", (date_ag,))

@pytest.fixture
def le(monkeypatch):
    """Documentation retirée de la version publique."""
    def fixer(jour=date(2026, 12, 24)):
        from db import depot_virements
        monkeypatch.setattr(depot_virements, '_aujourdhui', lambda: jour)
    return fixer

def _formulaire(app_test, adresse=BILAN):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(app_test.get(adresse).get_data(as_text=True), 'html.parser')
    for form in soupe.find_all('form'):
        if (form.get('action') or '').split('?')[0].endswith('/virement-du-reste'):
            return {c['name']: c.get('value', '') for c in form.find_all('input') if c.get('name')}
    return None

def _virer(app_test, montant, le_jour, approbation=None, adresse=BILAN):
    champs = _formulaire(app_test, adresse)
    assert champs is not None, 'le geste « Noter le virement du reste » est absent'
    champs.update(montant=montant, date_virement=le_jour)
    if approbation is not None:
        champs['date_approbation'] = approbation
    return app_test.post(VIREMENT, data=champs, follow_redirects=True)

def _virements(db_test):
    return _lire(db_test, "SELECT * FROM depot_virements ORDER BY id")

def _nb_virements(db_test):
    conn = sqlite3.connect(db_test)
    try:
        return conn.execute("SELECT COUNT(*) FROM depot_virements").fetchone()[0]
    finally:
        conn.close()

def _solde():
    from db.operations import calculer_solde_tout_compte
    stc = calculer_solde_tout_compte(LOC, '2026-01-31')
    return stc['synthese']['solde_final'], stc['retenues_dg']['provision_gardee']

def _bilan_et_pdf(app_test, moteur_pdf):  # noqa: F811
    assert app_test.get(f'{BILAN}/pdf').status_code == 200
    return _lu(app_test, BILAN), _plat(moteur_pdf[-1])

def _documents_remis(app_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    textes = []
    for adresse in (f'{DEPOT}/lettre', f'{DEPOT}/lettre/pdf', f'{DEPOT}/apercu', f'{DEPOT}/pdf', f'{BILAN}/pdf'):
        avant = len(moteur_pdf)
        reponse = app_test.get(adresse)
        assert reponse.status_code == 200, adresse
        textes.append(_plat(moteur_pdf[-1]) if len(moteur_pdf) > avant else _plat(reponse.get_data(as_text=True)))
    return textes

def _phrase(reste):
    return f"Dépôt rendu le 20/02/2026. Il reste {reste} € à rendre au locataire."

@pytest.mark.parametrize('regul, reste', [(7699, '83,01'), (-7500, '235,00')], ids=['complement', 'trop_percu'])
def test_1_la_phrase_dit_la_somme_du_solde_sur_les_trois_ecrans(app_test, db_test, regul, reste):
    _partir(app_test, db_test, regul=regul)

    for adresse in (BILAN, DEPOT, SORTIE):
        texte = _lu(app_test, adresse)
        assert _phrase(reste) in texte, adresse
        for autre in ('corrigez-la', 'gardés de plus', 'La retenue dépasse', 'gardés en trop'):
            assert autre not in texte, (adresse, autre)

CHANGEMENTS = [dict(retenue_loyers='100.00'), dict(date_restitution='2026-02-25'), dict(statut='En cours')]
ID_CHANGEMENTS = ['somme', 'date', 'statut']

def _par_le_depot(app_test, **changes):
    champs = {'montant_dg': '800.00', 'retenue_loyers': '160.00', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
              'retenue_autres': '0', 'motif_deductions': '', 'notes': '', 'statut': 'Restitué',
              'date_remise_cles': '2026-01-31', 'date_restitution': '2026-02-20', **changes}
    return app_test.post(DEPOT, data=champs, follow_redirects=True)

def _par_la_sortie(app_test, **changes):
    case = changes.pop('retenue_loyers', '160.00')
    champs = dict(date_sortie='2026-01-31', date_proposee='2026-01-31', remise_cles='2026-01-31', dg_loyers=case,
                  retenue_proposee=case, dg_montant='800.00', statut_dg=changes.pop('statut', 'Restitué'),
                  date_restitution='2026-02-20')
    champs.update(changes)
    return app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**champs), follow_redirects=True)

@pytest.mark.parametrize('change', CHANGEMENTS, ids=ID_CHANGEMENTS)
def test_2_sans_la_case_rien_n_est_ecrit(app_test, db_test, change):
    _partir(app_test, db_test, regul=7699)
    avant = _lire(db_test, LIGNES)

    page = _par_le_depot(app_test, **change)

    assert _lire(db_test, LIGNES) == avant
    assert 'La somme virée ce jour-là était mal notée' in _plat(page.get_data(as_text=True))

@pytest.mark.parametrize('change', CHANGEMENTS, ids=ID_CHANGEMENTS)
def test_2_temoin_avec_la_case_la_correction_est_ecrite(app_test, db_test, change):
    _partir(app_test, db_test, regul=7699)
    avant = _lire(db_test, LIGNES)

    page = _par_le_depot(app_test, **change, **{CASE_MAL_NOTEE: '1'})

    assert page.status_code == 200
    assert len(_lire(db_test, LIGNES)) == len(avant) + 1

@pytest.mark.parametrize('case', [{}, {CASE_MAL_NOTEE: '1'}], ids=['sans_la_case', 'avec_la_case'])
@pytest.mark.parametrize('change', CHANGEMENTS, ids=ID_CHANGEMENTS)
def test_2_l_ecran_de_sortie_ne_corrige_plus_un_depot_rendu(app_test, db_test, change, case):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, regul=7699)
    avant = _lire(db_test, LIGNES)

    page = _par_la_sortie(app_test, **change, **case).get_data(as_text=True)

    assert _lire(db_test, LIGNES) == avant
    assert 'la sortie est déjà enregistrée et le dépôt de garantie est noté « Restitué »' in _plat(page)
    assert f'name="{CASE_MAL_NOTEE}"' not in page and 'était mal notée' not in _plat(page)

def test_2_le_motif_et_les_notes_passent_sans_la_case_et_la_case_est_offerte(app_test, db_test):
    _partir(app_test, db_test, regul=7699)

    _par_le_depot(app_test, motif_deductions='Motif fictif', notes='Note fictive')

    derniere = _lire(db_test, LIGNES)[-1]
    assert (derniere['motif_deductions'], derniere['notes'], derniere['montant_restitue']) == ('Motif fictif', 'Note fictive', 64000)
    assert f'name="{CASE_MAL_NOTEE}"' in app_test.get(DEPOT).get_data(as_text=True)

def test_2_un_virement_du_reste_note_refuse_meme_avec_la_case(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    avant = _lire(db_test, LIGNES)

    page = _par_le_depot(app_test, retenue_loyers='100.00', **{CASE_MAL_NOTEE: '1'})

    assert _lire(db_test, LIGNES) == avant
    assert "Retirez d'abord le virement du reste." in _plat(page.get_data(as_text=True))

REPARTI = dict(retenue_loyers='10.00', retenue_autres='150.00')

def test_2_repartir_une_deduction_sans_changer_la_somme_rendue_ne_demande_pas_la_case(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, statut='En cours')
    champs = {'montant_dg': '800.00', 'deductions': '150.00', 'motif_deductions': 'Remise en état', 'statut': 'Restitué',
              'date_remise_cles': '2026-01-31', 'date_restitution': '2026-02-20'}
    app_test.post(DEPOT, data=champs)
    soupe = BeautifulSoup(app_test.get(DEPOT).get_data(as_text=True), 'html.parser')
    motif = soupe.find('textarea', attrs={'name': 'motif_deductions'}).get_text()

    app_test.post(DEPOT, data={**champs, 'motif_deductions': motif, 'retenue_autres': '150.00'})

    lignes = _lire(db_test, "SELECT montant_restitue, retenue_autres, motif_deductions, statut FROM restitutions_dg ORDER BY rowid")
    assert len(lignes) == 3 and list(lignes[-1].values()) == [65000, 15000, 'Remise en état', 'Restitué']

def test_2_repartir_reste_refuse_tant_qu_un_virement_du_reste_est_note(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    avant = _lire(db_test, LIGNES)

    question = _par_le_depot(app_test, **REPARTI)
    assert _lire(db_test, LIGNES) == avant and 'data-testid="question-regularisation"' in question.get_data(as_text=True)

    page = _par_le_depot(app_test, **REPARTI, autre_somme='1')

    assert _lire(db_test, LIGNES) == avant and "Retirez d'abord le virement du reste." in _plat(page.get_data(as_text=True))

def test_2_une_retenue_enregistree_illisible_se_corrige(app_test, db_test):
    _partir(app_test, db_test)
    _executer(db_test, "UPDATE restitutions_dg SET retenue_autres = 'abc'")

    _par_le_depot(app_test)

    assert _lire(db_test, "SELECT retenue_autres FROM restitutions_dg ORDER BY rowid DESC LIMIT 1") == [{'retenue_autres': 0}]

def test_2_l_ecran_de_sortie_n_offre_pas_la_case_et_dit_ou_corriger(app_test, db_test):
    _partir(app_test, db_test, regul=7699)

    page = app_test.get(SORTIE).get_data(as_text=True)

    assert f'name="{CASE_MAL_NOTEE}"' not in page and f'href="{DEPOT}' in page
    assert ('Date de départ fausse : repassez-y le dépôt « En cours », puis enregistrez de nouveau la sortie avec le statut '
            '« Restitué ».') in _plat(page)

def test_2_une_date_de_depart_fausse_se_corrige_par_le_chemin_dit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test)
    _par_le_depot(app_test, statut='En cours', **{CASE_MAL_NOTEE: '1'})

    _par_la_sortie(app_test, date_sortie='2026-01-30', date_proposee='2026-01-30', remise_cles='2026-01-30')

    lignes = _lire(db_test, "SELECT statut, montant_restitue, date_remise_cles FROM restitutions_dg ORDER BY rowid")
    assert [ligne['statut'] for ligne in lignes] == ['Restitué', 'En cours', 'Restitué']
    assert (lignes[-1]['montant_restitue'], lignes[-1]['date_remise_cles']) == (64000, '2026-01-30')
    assert _lire(db_test, "SELECT date_fin FROM historique_occupation ORDER BY id DESC LIMIT 1") == [{'date_fin': '2026-01-30'}]

def _rendu_avant_la_sortie(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=90000, date_encaissement='2026-01-05'")
    _par_le_depot(app_test)
    assert [ligne['statut'] for ligne in _lire(db_test, LIGNES)] == ['Restitué']

@pytest.mark.parametrize('case', [{}, {CASE_MAL_NOTEE: '1'}], ids=['sans_la_case', 'case_envoyee_de_force'])
@pytest.mark.parametrize('change', CHANGEMENTS, ids=ID_CHANGEMENTS)
def test_2_la_premiere_sortie_n_ecrase_jamais_un_depot_deja_rendu(app_test, db_test, change, case):
    _rendu_avant_la_sortie(app_test, db_test)
    avant = _lire(db_test, LIGNES)

    page = _par_la_sortie(app_test, **change, **case).get_data(as_text=True)

    assert _lire(db_test, LIGNES) == avant and f'name="{CASE_MAL_NOTEE}"' not in page
    assert 'Sortie non enregistrée : le dépôt est déjà noté « Restitué », 640,00 € rendus le 20/02/2026. Pour finir ici' in _plat(page)
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Actif'}]

def test_2_avant_la_premiere_sortie_un_reste_vire_est_dit_et_interdit_de_repartir(app_test, db_test):
    """Documentation retirée de la version publique."""
    _rendu_avant_la_sortie(app_test, db_test)
    _executer(db_test, "INSERT INTO depot_virements (id_locataire, montant, date_virement) VALUES (?, 8301, '2026-07-10')", (LOC,))
    avant = _lire(db_test, LIGNES)
    bloc = BeautifulSoup(app_test.get(SORTIE).get_data(as_text=True), 'html.parser').find(attrs={'data-testid': 'depot-deja-rendu'})
    assert ('Dépôt déjà noté « Restitué » : 640,00 € rendus le 20/02/2026, puis 83,01 € virés ensuite.'
            in re.sub(r'\s+', ' ', bloc.get_text(' ')))

    page = _par_la_sortie(app_test, retenue_loyers='10.00', dg_autres='150.00', autre_somme='1')
    assert _lire(db_test, LIGNES) == avant and "Retirez d'abord le virement du reste." in _plat(page.get_data(as_text=True))

    _par_la_sortie(app_test)
    assert len(_lire(db_test, LIGNES)) == 2 and _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]

def test_2_la_premiere_sortie_passe_avec_la_meme_somme_deja_rendue(app_test, db_test):
    _rendu_avant_la_sortie(app_test, db_test)

    _par_la_sortie(app_test)

    assert [(ligne['statut'], ligne['montant_restitue']) for ligne in _lire(db_test, LIGNES)] == [('Restitué', 64000)] * 2
    assert _lire(db_test, "SELECT statut_locataire FROM locataires") == [{'statut_locataire': 'Sorti'}]

@pytest.mark.parametrize('case, paye, regul, avant, provision, virements, apres', [
    ('160.00', 90000, 7699, 8301, 0, ['83,01'], [0]),
    ('160.00', 90000, 7699, 8301, 0, ['50,00', '33,01'], [3301, 0]),
    ('160.00', 90000, -7500, 23500, 0, ['160,00'], [7500]),
    ('160.00', 90000, None, 0, 16000, ['160,00'], [0]),
    ('210.00', 85000, 7699, 8301, 0, ['83,01'], [0]),
], ids=['complement', 'en_deux_fois', 'trop_percu', 'provision_rendue', 'avec_des_loyers_dus'])
def test_3_le_virement_se_deduit_une_seule_fois(app_test, db_test, moteur_pdf, le, case, paye, regul,  # noqa: F811
                                                 avant, provision, virements, apres):
    le()
    _partir(app_test, db_test, case=case, paye=paye, regul=regul)
    if provision:
        _par_le_depot(app_test, motif_deductions=PHRASE)
    assert _solde() == (avant, provision)

    for montant, attendu in zip(virements, apres):
        _virer(app_test, montant, '2026-07-10')
        assert _solde() == (attendu, 0)
        for texte in _bilan_et_pdf(app_test, moteur_pdf):
            if attendu:
                assert re.search(rf"Le bailleur doit au locataire {attendu / 100:.2f}".replace('.', ',') + ' €', texte)
            else:
                assert 'Compte soldé' in texte
            assert 'gardés en provision' not in texte

    from db.depot_virements import reste_du_depot
    assert reste_du_depot(LOC) == 0
    assert [v['montant'] for v in _virements(db_test)] == [int(m.replace(',', '')) for m in virements]

def test_3_apres_la_provision_rendue_le_complement_est_du_par_le_locataire(app_test, db_test, le):
    le()
    _partir(app_test, db_test)
    _virer(app_test, '160,00', '2026-07-10')

    _regulariser(db_test, 7699)

    assert _solde() == (-7699, 0)

def test_3_un_complement_plus_grand_que_la_provision_ne_propose_aucun_geste(app_test, db_test):
    _partir(app_test, db_test, regul=20000)

    assert _solde() == (-4000, 0)
    assert _formulaire(app_test, BILAN) is None and _formulaire(app_test, DEPOT) is None

def test_3_un_virement_retire_rend_le_reste(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    virement, = _virements(db_test)

    app_test.post(f"{VIREMENT}/{virement['id']}/retirer")

    assert _solde() == (8301, 0)
    assert _phrase('83,01') in _lu(app_test, BILAN)

def test_3_un_virement_d_un_ancien_sejour_ne_compte_pas(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _executer(db_test, "INSERT INTO depot_virements (id_locataire, montant, date_virement, date_approbation, date_saisie,"
                       " date_annulation) VALUES (?, 5000, '2025-12-01', '', '2025-12-01T10:00:00', '')", (LOC,))

    assert _solde() == (8301, 0)
    assert _phrase('83,01') in _lu(app_test, BILAN)

def test_3_la_somme_proposee_est_le_reste_au_bilan_et_a_la_page_du_depot(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)

    for adresse in (BILAN, DEPOT):
        champs = _formulaire(app_test, adresse)
        assert champs is not None, adresse
        assert champs['montant'].replace('.', ',') == '83,01'

@pytest.mark.parametrize('montant, jour, approbation, raison', [
    ('0', '2026-07-10', '', 'supérieur à zéro'), ('', '2026-07-10', '', 'Saisissez le montant'), ('abc', '2026-07-10', '', 'abc'),
    ('83,02', '2026-07-10', '', 'Il reste 83,01 € à rendre'), ('83,01', '2027-01-15', '', 'La date du virement (15/01/2027) est dans le futur'),
    ('83,01', 'demain', '', "La date du virement n'est pas lisible"), ('83,01', '2026-02-19', '', 'avant le premier virement (20/02/2026)'),
    ('83,01', '2026-07-10', '2027-01-15', "La date de l'assemblée (15/01/2027) est dans le futur"),
    ('83,01', '2026-07-10', 'juin', "La date de l'assemblée n'est pas lisible"),
], ids=['somme_nulle', 'somme_vide', 'somme_illisible', 'au_dessus_du_reste', 'date_future', 'date_illisible',
        'avant_le_premier_virement', 'assemblee_future', 'assemblee_illisible'])
def test_4_chaque_refus_dit_sa_raison_et_n_ecrit_rien(app_test, db_test, le, montant, jour, approbation, raison):
    le()
    _partir(app_test, db_test, regul=7699)
    from db.depot_virements import noter_virement
    from services.refus_metier import RefusMetier

    with app_test.application.app_context(), pytest.raises(RefusMetier) as refus:
        noter_virement(LOC, montant, jour, approbation, '8301')

    assert raison in _plat(str(refus.value)) and _nb_virements(db_test) == 0

def test_4_temoin_le_meme_appel_avec_de_bonnes_valeurs_ecrit(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    from db.depot_virements import noter_virement

    with app_test.application.app_context():
        noter_virement(LOC, '83,01', '2026-07-10', '', '8301')

    assert _nb_virements(db_test) == 1

def test_4_au_dessus_du_reste_la_phrase_dit_le_reste(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)

    page = _virer(app_test, '83,02', '2026-07-10')

    assert 'Il reste 83,01 € à rendre' in _plat(page.get_data(as_text=True))
    assert _nb_virements(db_test) == 0

def test_4_un_dossier_pas_restitue_refuse_le_virement(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699, statut='En cours')
    from db.depot_virements import noter_virement
    from services.refus_metier import RefusMetier

    with app_test.application.app_context(), pytest.raises(RefusMetier):
        noter_virement(LOC, '83,01', '2026-07-10', '', '8301')

    assert _nb_virements(db_test) == 0

def test_4_le_reste_change_depuis_l_affichage(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    champs = _formulaire(app_test)
    assert champs is not None
    _executer(db_test, "UPDATE regularisations_charges SET ecart = 9000, charges_reelles = 19000")
    champs.update(montant='50,00', date_virement='2026-07-10')

    app_test.post(VIREMENT, data=champs)

    assert _nb_virements(db_test) == 0

def test_4_le_meme_envoi_deux_fois_ne_note_qu_un_virement(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    champs = _formulaire(app_test)
    assert champs is not None
    champs.update(montant='50,00', date_virement='2026-07-10')

    app_test.post(VIREMENT, data=champs)
    app_test.post(VIREMENT, data=champs)

    assert _nb_virements(db_test) == 1

def test_4_le_retrait_garde_la_ligne_datee_et_le_journal_le_dit(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10', approbation='2026-06-15')
    virement, = _virements(db_test)
    assert (virement['id_locataire'], virement['montant'], virement['date_virement'], virement['date_approbation'],
            virement['date_annulation'] or '') == (LOC, 8301, '2026-07-10', '2026-06-15', '')
    assert virement['date_saisie']
    traces = _lire(db_test, "SELECT COUNT(*) AS n FROM journal_audit")[0]['n']

    app_test.post(f"{VIREMENT}/{virement['id']}/retirer")

    retire, = _virements(db_test)
    assert retire['date_annulation'] and retire['montant'] == 8301
    assert _lire(db_test, "SELECT COUNT(*) AS n FROM journal_audit")[0]['n'] == traces + 1

POSSIBLE = 'majoration possible'

RETARDS = {
    'a_temps': ('2026-02-20', '2026-07-10', '2026-06-15', None, None, None),
    'le_jour_limite': ('2026-02-20', '2026-07-15', '2026-06-15', None, None, None),
    'le_lendemain': ('2026-02-20', '2026-07-16', '2026-06-15', None,
                     'Reste rendu après le 15/07/2026 : majoration possible, 80,00 € au plus.', '80,00'),
    'en_novembre': ('2026-02-20', '2026-11-20', '2026-06-15', None,
                    'Reste rendu après le 15/07/2026 : majoration possible, 400,00 € au plus.', '400,00'),
    'pas_vire': ('2026-02-20', None, '2026-06-15', None,
                 'Reste à rendre depuis le 15/07/2026 : majoration possible, 480,00 € au plus.', '480,00'),
    'premier_en_retard_reste_a_temps': ('2026-03-10', '2026-07-10', '2026-06-15', '80,00', None, None),
    'les_deux_en_retard': ('2026-03-10', '2026-11-20', '2026-06-15', '80,00',
                           'Reste rendu après le 15/07/2026 : majoration possible, 400,00 € au plus.', '400,00'),
    'assemblee_inconnue': ('2026-02-20', '2026-11-20', None, None,
                           "Date d'approbation des comptes inconnue : le délai du reste n'est pas vérifié.", None),
}

def _jouer(app_test, db_test, le, cas):
    premier, reste, assemblee, majoration, phrase, somme = RETARDS[cas]
    le()
    _partir(app_test, db_test, rendu_le=premier, regul=7699)
    if reste:
        _virer(app_test, '83,01', reste, approbation=assemblee or '')
    elif assemblee:
        _assemblee(db_test, assemblee)
    return majoration, phrase, somme

@pytest.mark.parametrize('cas', list(RETARDS))
def test_5_la_phrase_du_retard_est_a_l_ecran_et_jamais_imprimee(app_test, db_test, le, cas):
    _, phrase, somme = _jouer(app_test, db_test, le, cas)

    for adresse in (BILAN, DEPOT):
        texte = _lu(app_test, adresse)
        if phrase:
            assert phrase in texte, adresse
        else:
            assert POSSIBLE not in texte and "n'est pas vérifié" not in texte, adresse
        if not somme:
            assert POSSIBLE not in texte, adresse

    soupe = BeautifulSoup(app_test.get(BILAN).get_data(as_text=True), 'html.parser')
    for noeud in soupe.find_all(string=re.compile(POSSIBLE)):
        assert any('no-print' in (parent.get('class') or []) for parent in noeud.parents), 'phrase imprimée avec le bilan'

def test_5_avant_la_date_limite_l_ecran_la_dit(app_test, db_test, le):
    le(date(2026, 7, 1))
    _partir(app_test, db_test, regul=7699)
    _assemblee(db_test)

    for adresse in (BILAN, DEPOT):
        texte = _lu(app_test, adresse)
        assert 'Reste à rendre avant le 15/07/2026.' in texte and POSSIBLE not in texte, adresse

def test_5_deux_virements_le_retard_court_jusqu_au_dernier_avec_la_derniere_date_d_assemblee(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '50,00', '2026-07-10', approbation='2026-05-15')
    _virer(app_test, '33,01', '2026-08-20', approbation='2026-06-15')

    for adresse in (BILAN, DEPOT):
        assert 'Reste rendu après le 15/07/2026 : majoration possible, 160,00 € au plus.' in _lu(app_test, adresse), adresse

@pytest.mark.parametrize('bail', ['Commercial 3-6-9', 'Précaire'])
def test_5_hors_loi_de_1989_aucune_phrase_de_majoration(app_test, db_test, le, bail):
    le()
    _partir(app_test, db_test, regul=7699)
    _executer(db_test, "UPDATE biens SET regime_location = ?", (bail,))
    _assemblee(db_test)
    assert _solde() == (8301, 0)

    for adresse in (BILAN, DEPOT):
        texte = _lu(app_test, adresse)
        assert _phrase('83,01') in texte and POSSIBLE not in texte and 'Reste à rendre' not in texte, adresse

@pytest.mark.parametrize('cas', list(RETARDS))
def test_6_aucun_document_remis_ni_aucun_total_ne_porte_le_retard(app_test, db_test, moteur_pdf, le, cas):  # noqa: F811
    majoration, _, somme = _jouer(app_test, db_test, le, cas)

    documents = _documents_remis(app_test, moteur_pdf)

    for texte in documents:
        assert POSSIBLE not in texte
        if somme and somme != majoration:
            assert not re.search(rf'(?<!\d)(?<!\d ){somme} €', texte)
    if majoration:
        assert f'{majoration} €' in documents[0] and f'{majoration} €' in documents[1]
    assert _solde()[0] == (8301 if RETARDS[cas][1] is None else 0)
    from db.operations import calculer_solde_tout_compte
    assert calculer_solde_tout_compte(LOC, '2026-01-31')['synthese']['penalite_retard_dg'] == (8000 if majoration else 0)

@pytest.mark.parametrize('avec, attendu', [(True, '2026-06-15'), (False, '')], ids=['exercice_saisi', 'rien_de_saisi'])
def test_7_la_date_de_l_assemblee_est_remplie_depuis_l_exercice_qui_couvre_le_depart(app_test, db_test, le, avec, attendu):
    le()
    _partir(app_test, db_test, regul=7699)
    if avec:
        _assemblee(db_test)

    for adresse in (BILAN, DEPOT):
        champs = _formulaire(app_test, adresse)
        assert champs is not None, adresse
        assert champs['date_approbation'] == attendu

def test_8_la_lettre_et_l_attestation_disent_les_deux_virements(app_test, db_test, moteur_pdf, le):  # noqa: F811
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-11-20', approbation='2026-06-15')

    lettre, lettre_pdf, attestation, attestation_pdf, _ = _documents_remis(app_test, moteur_pdf)

    for texte in (lettre, lettre_pdf):
        assert 'Reste rendu le 20/11/2026, après la régularisation des charges de 2026 : 83,01 €' in texte
        assert 'Total rendu : 723,01 €' in texte
    for texte in (attestation, attestation_pdf):
        assert '20/02/2026' in texte and '20/11/2026' in texte and '83,01 €' in texte

def test_8_sans_virement_du_reste_aucune_ligne_de_plus(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, regul=7699)

    for texte in _documents_remis(app_test, moteur_pdf)[:4]:
        assert 'Reste rendu' not in texte and 'Total rendu' not in texte

PAIEMENT = '/regularisation/REG-F/paiement'

def _page_du_paiement(app_test):
    """Documentation retirée de la version publique."""
    page = app_test.get(PAIEMENT).get_data(as_text=True)
    form = BeautifulSoup(page, 'html.parser').find('form', id='form-paiement-regul')
    return _plat(page), form and {c['name']: c.get('value', '') for c in form.find_all('input') if c.get('name')}

def _payer_la_regul(app_test, montant, reste):
    """Documentation retirée de la version publique."""
    page = app_test.post(PAIEMENT, data={'montant': montant, 'date_paiement': '2026-07-12', 'moyen': 'Virement', 'notes': '',
                                         'reste_affiche': str(reste)}, follow_redirects=True)
    return _plat(page.get_data(as_text=True))

def _paiements(db_test):
    return [(p['sens'], p['montant']) for p in _lire(db_test, 'SELECT sens, montant FROM regularisation_paiements ORDER BY id')]

def test_10_provision_rendue_le_complement_se_paie_ensuite(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test)
    _virer(app_test, '160,00', '2026-07-10')
    _regulariser(db_test, 7699)
    assert _solde() == (-7699, 0)
    assert PAIEMENT in app_test.get(BILAN).get_data(as_text=True)
    texte, champs = _page_du_paiement(app_test)
    assert champs is not None and champs['montant'] == '76,99' and 'déjà retenus' not in texte

    _payer_la_regul(app_test, '76,99', 7699)

    assert _paiements(db_test) == [('recu', 7699)]
    assert _solde() == (0, 0)

@pytest.mark.parametrize('virement_d_abord', [True, False], ids=['virement_puis_paiement', 'paiement_puis_virement'])
def test_10_trop_percu_les_deux_sommes_se_rendent_dans_les_deux_ordres(app_test, db_test, le, virement_d_abord):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=-7500)
    gestes = [lambda: _virer(app_test, '160,00', '2026-07-10'), lambda: _payer_la_regul(app_test, '75,00', -7500)]

    for geste, attendu in zip(gestes if virement_d_abord else gestes[::-1], (7500 if virement_d_abord else 16000, 0)):
        geste()
        assert _solde() == (attendu, 0)

    assert _paiements(db_test) == [('rendu', 7500)] and [v['montant'] for v in _virements(db_test)] == [16000]

def test_10_le_complement_garde_sur_le_depot_ne_se_paie_pas_une_seconde_fois(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')

    texte = _payer_la_regul(app_test, '1,00', 7699)

    assert 'La retenue sur le dépôt contient déjà cette régularisation.' in texte
    assert _paiements(db_test) == [] and _solde() == (0, 0)
    assert _page_du_paiement(app_test)[1] is None

def test_10_avec_des_loyers_dus_le_trop_percu_ne_se_rend_pas_deux_fois(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, case='210.00', paye=85000, regul=-7500)
    assert _solde() == (23500, 0)
    _virer(app_test, '210,00', '2026-07-10')
    assert _solde() == (2500, 0)
    champs = _page_du_paiement(app_test)[1]
    assert champs is not None and champs['montant'] == '25,00'

    assert 'tient déjà compte de ce trop-perçu' in _payer_la_regul(app_test, '25,01', -7500)
    assert _paiements(db_test) == []
    _payer_la_regul(app_test, '25,00', -7500)

    assert _paiements(db_test) == [('rendu', 2500)] and _solde() == (0, 0)

def test_10_une_partie_de_la_provision_rendue_le_complement_se_paie_pour_le_surplus(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test)
    _par_le_depot(app_test, motif_deductions=PHRASE)
    _virer(app_test, '100,00', '2026-07-10')
    assert _solde() == (0, 6000)
    _regulariser(db_test, 7699)
    assert _solde() == (-1699, 0)
    champs = _page_du_paiement(app_test)[1]
    assert champs is not None and champs['montant'] == '16,99'

    assert 'contient déjà cette régularisation' in _payer_la_regul(app_test, '17,00', 7699)
    assert _paiements(db_test) == []
    _payer_la_regul(app_test, '16,99', 7699)

    assert _paiements(db_test) == [('recu', 1699)] and _solde() == (0, 0)

def test_10_un_virement_plus_grand_que_la_premiere_case_ne_retourne_pas_le_plafond():
    """Documentation retirée de la version publique."""
    from db.regularisation_paiements import plafond_apres_retenue
    restitution = {'montant_dg': 80000, 'montant_restitue': 65000, 'retenue_loyers': 5000, 'retenue_degradations': 10000}

    assert plafond_apres_retenue(5000, -7500, restitution, None, vire=10000)[0] == 2500

def test_10_la_ligne_225_ne_change_pas_avec_le_virement_du_reste(app_test, db_test, le):
    from db.constats_charges import proposer_depart
    le()
    _partir(app_test, db_test, regul=7699)
    avant = proposer_depart(LOC, 2026)['proposition']
    assert avant == 7699

    _virer(app_test, '83,01', '2026-07-10')

    assert proposer_depart(LOC, 2026)['proposition'] == avant

def test_9_temoin_le_premier_virement_en_retard_garde_sa_majoration(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, rendu_le='2026-03-10')

    documents = _documents_remis(app_test, moteur_pdf)

    assert '80,00 €' in documents[0] and '80,00 €' in documents[1]

def test_9_temoin_un_depot_en_cours_ne_voit_ni_la_case_ni_le_geste(app_test, db_test):
    _partir(app_test, db_test, regul=7699, statut='En cours')

    for adresse in (BILAN, DEPOT, SORTIE):
        page = app_test.get(adresse).get_data(as_text=True)
        assert f'name="{CASE_MAL_NOTEE}"' not in page and '/virement-du-reste' not in page, adresse

def test_preuve_deux_envois_en_meme_temps_ne_notent_qu_un_virement(app_test, db_test, le, monkeypatch):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    from db import depot_virements
    from db.depot_virements import noter_virement
    from services.refus_metier import RefusMetier
    rendez_vous, lire, resultats = Barrier(2), depot_virements._etat, []

    def lire_puis_attendre(id_locataire):
        lu = lire(id_locataire)
        try:
            rendez_vous.wait(timeout=1)
        except BrokenBarrierError:
            pass
        return lu
    monkeypatch.setattr(depot_virements, '_etat', lire_puis_attendre)

    def envoyer():
        with app_test.application.app_context():
            try:
                resultats.append(noter_virement(LOC, '83,01', '2026-07-10', '', '8301'))
            except RefusMetier:
                resultats.append(None)
    fils = [Thread(target=envoyer) for _ in range(2)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(timeout=30)

    assert len(resultats) == 2 and sum(r is not None for r in resultats) == 1 and _nb_virements(db_test) == 1

def _autres_tables(conn):
    noms = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT IN "
                                       "('depot_virements', 'sqlite_sequence') ORDER BY name")]
    return {n: (conn.execute('SELECT sql FROM sqlite_master WHERE name = ?', (n,)).fetchone()[0],
                sorted(map(repr, conn.execute(f'SELECT * FROM "{n}"').fetchall()))) for n in noms}

def test_preuve_migration_sur_une_base_d_avant_et_rejouee(app_test, db_test):
    from db.depot_virements import MIGRATION_ID, migrer_depot_virements
    from db.schema import MIGRATIONS_VERSIONNEES
    assert [m[1:] for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID] == [(migrer_depot_virements, False)]
    _partir(app_test, db_test, regul=7699)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute('DROP TABLE depot_virements')
        avant = _autres_tables(conn)
        migrer_depot_virements(conn)
        migrer_depot_virements(conn)
        conn.commit()
        assert _autres_tables(conn) == avant
        assert conn.execute('SELECT COUNT(*) FROM depot_virements').fetchone()[0] == 0
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO depot_virements (id_locataire, montant, date_virement) VALUES ('x', 0, '2026-01-01')")
    finally:
        conn.close()

def test_preuve_sans_regularisation_arretee_la_lettre_ne_la_dit_pas(app_test, db_test, moteur_pdf, le):  # noqa: F811
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test)
    _virer(app_test, '160,00', '2026-07-10')

    for texte in _documents_remis(app_test, moteur_pdf)[:2]:
        assert 'Reste rendu le 10/07/2026 : 160,00 €' in texte and 'après la régularisation' not in texte
        assert 'Total rendu : 800,00 €' in texte

def test_preuve_apres_la_provision_rendue_le_bilan_dit_le_complement_a_recevoir(app_test, db_test, le):
    le()
    _partir(app_test, db_test)
    _virer(app_test, '160,00', '2026-07-10')
    _regulariser(db_test, 7699)

    assert "76,99 € de loyers et charges n'ont pas été retenus et restent dus par le locataire." in _lu(app_test, BILAN)

def test_preuve_le_code_de_verification_porte_le_total_rendu(app_test, db_test, monkeypatch, moteur_pdf, le):  # noqa: F811
    import pdf_service
    portes, reel = [], pdf_service.generer_qr_authenticite
    monkeypatch.setattr(pdf_service, 'generer_qr_authenticite',
                        lambda donnees, *a: (portes.append(donnees['montant_restitue']), reel(donnees, *a))[1])
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')

    for adresse in (f'{DEPOT}/lettre/pdf', f'{DEPOT}/pdf'):
        assert app_test.get(adresse).status_code == 200, adresse

    assert portes == [723.01, 723.01]

def test_preuve_premier_virement_apres_la_date_limite_aucun_mois_compte_deux_fois(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, rendu_le='2026-08-20', regul=7699)
    _virer(app_test, '83,01', '2026-11-20', approbation='2026-06-15')

    for adresse in (BILAN, DEPOT):
        assert 'Reste rendu après le 15/07/2026 : majoration possible, 240,00 € au plus.' in _lu(app_test, adresse), adresse

def test_preuve_une_assemblee_avant_la_remise_des_cles_est_refusee_a_la_saisie(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)

    page = _virer(app_test, '83,01', '2026-07-10', approbation='2025-06-15')

    assert "La date de l'assemblée (15/06/2025) est avant la remise des clés (31/01/2026)." in _plat(page.get_data(as_text=True))
    assert _nb_virements(db_test) == 0

def test_preuve_une_assemblee_de_l_exercice_avant_la_remise_des_cles_est_ignoree(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _assemblee(db_test, '2025-06-15')

    for adresse in (BILAN, DEPOT):
        assert _formulaire(app_test, adresse)['date_approbation'] == '', adresse
        texte = _lu(app_test, adresse)
        assert "Date d'approbation des comptes inconnue" in texte and POSSIBLE not in texte, adresse

@pytest.mark.parametrize('reste_le, somme', [('2026-03-31', None), ('2026-04-30', '80,00'), ('2026-05-01', '160,00')],
                         ids=['le_jour_du_premier', 'un_mois_pile', 'un_mois_et_un_jour'])
def test_preuve_les_mois_se_comptent_depuis_le_premier_virement_en_fin_de_mois(app_test, db_test, le, reste_le, somme):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, rendu_le='2026-03-31', regul=7699)
    _virer(app_test, '83,01', reste_le, approbation='2026-02-01')
    assert _nb_virements(db_test) == 1

    for adresse in (BILAN, DEPOT):
        texte = _lu(app_test, adresse)
        if somme:
            assert f'Reste rendu après le 01/03/2026 : majoration possible, {somme} € au plus.' in texte, adresse
        else:
            assert POSSIBLE not in texte, adresse

def _refaire_la_regularisation(db_test, ecart):
    _executer(db_test, "UPDATE regularisations_charges SET ecart = ?, charges_reelles = ?", (ecart, 10000 + ecart))

def test_regularisation_refaite_plus_petite_le_nouveau_reste_est_dit_partout(app_test, db_test, moteur_pdf, le):  # noqa: F811
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    _refaire_la_regularisation(db_test, 5000)

    assert _solde() == (2699, 0)
    for adresse in (BILAN, DEPOT, SORTIE):
        assert _phrase('26,99') in _lu(app_test, adresse), adresse
    for texte in _bilan_et_pdf(app_test, moteur_pdf):
        assert 'Le bailleur doit au locataire 26,99 €' in texte
    for texte in _documents_remis(app_test, moteur_pdf)[:4]:
        assert '83,01 €' in texte and 'Total rendu : 723,01 €' in texte

    _virer(app_test, '26,99', '2026-07-20')

    assert _solde() == (0, 0)
    for texte in _documents_remis(app_test, moteur_pdf)[:4]:
        assert '26,99 €' in texte and 'Total rendu : 750,00 €' in texte

def test_regularisation_refaite_plus_grande_le_locataire_doit_la_meme_somme_partout(app_test, db_test, moteur_pdf, le):  # noqa: F811
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    _refaire_la_regularisation(db_test, 9000)

    assert _solde() == (-1301, 0)
    bilan, pdf = _bilan_et_pdf(app_test, moteur_pdf)
    assert "13,01 € de loyers et charges n'ont pas été retenus et restent dus par le locataire." in bilan
    for texte in (bilan, pdf):
        assert 'Le locataire doit au bailleur 13,01 €' in texte
    for texte in _documents_remis(app_test, moteur_pdf)[:4]:
        assert 'Total rendu : 723,01 €' in texte
    assert _formulaire(app_test) is None
    assert _page_du_paiement(app_test)[1]['montant'] == '13,01'

def test_apres_un_virement_retire_la_correction_avec_la_case_passe(app_test, db_test, le):
    """Documentation retirée de la version publique."""
    le()
    _partir(app_test, db_test, regul=7699)
    _virer(app_test, '83,01', '2026-07-10')
    app_test.post(f"{VIREMENT}/{_virements(db_test)[0]['id']}/retirer")
    avant = len(_lire(db_test, LIGNES))

    _par_le_depot(app_test, retenue_loyers='100.00', **{CASE_MAL_NOTEE: '1'})

    lignes = _lire(db_test, LIGNES)
    assert len(lignes) == avant + 1 and (lignes[-1]['retenue_loyers'], lignes[-1]['montant_restitue']) == (10000, 70000)
    assert _solde() == (2301, 0)

INCALCULABLE = "Le solde n'a pas pu être calculé : le reste à rendre n'est pas connu."

def _page_sans_solde(app_test, adresse):
    reponse = app_test.get(adresse)
    assert reponse.status_code == 200, adresse
    page = reponse.get_data(as_text=True)
    assert INCALCULABLE in _plat(page), adresse
    assert '/virement-du-reste' not in page and 'Il reste 83,01' not in _plat(page), adresse

def test_preuve_un_calcul_du_solde_qui_tombe_ne_fait_pas_tomber_les_pages(app_test, db_test, monkeypatch):
    _partir(app_test, db_test, regul=7699)

    def tomber(*a, **k):
        raise RuntimeError('panne fictive')
    monkeypatch.setattr('db.operations.calculer_solde_tout_compte', tomber)
    monkeypatch.setattr('routes.locataires.calculer_solde_tout_compte', tomber)

    for adresse in (BILAN, DEPOT):
        _page_sans_solde(app_test, adresse)

def test_preuve_des_dates_contradictoires_ne_disent_aucune_somme(app_test, db_test):
    _partir(app_test, db_test, regul=7699)
    _executer(db_test, "UPDATE locataires SET date_entree_bail = '2026-03-01'")
    from db.dates_sortie import refus_des_dates
    assert refus_des_dates(LOC)

    _page_sans_solde(app_test, DEPOT)
    bilan = app_test.get(BILAN)
    page = bilan.get_data(as_text=True)
    assert bilan.status_code == 200 and "Aucun solde n'est calculé." in _plat(page)
    assert '/virement-du-reste' not in page and 'à rendre au locataire' not in _plat(page)

def test_preuve_la_regularisation_arretee_apres_le_virement_n_est_pas_dite(app_test, db_test, moteur_pdf, le):  # noqa: F811
    le()
    _partir(app_test, db_test)
    _virer(app_test, '160,00', '2026-07-10')
    _regulariser(db_test, 7699)

    for texte in _documents_remis(app_test, moteur_pdf)[:2]:
        assert 'Reste rendu le 10/07/2026 : 160,00 €' in texte and 'après la régularisation' not in texte
    assert [v['annee_regularisation'] for v in _virements(db_test)] == [None]

def _ligne_de_liste(app_test):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(app_test.get('/dg').get_data(as_text=True), 'html.parser')
    cellules = []
    for tr in soupe.find_all('tr'):
        td = tr.find_all('td')
        if len(td) >= 8:
            cellules.append(_plat(str(td[4])).strip())
    return cellules

def test_preuve_la_liste_dit_les_virements_sous_la_derniere_ligne_seulement(app_test, db_test, le):
    le()
    _partir(app_test, db_test, regul=7699)
    _par_le_depot(app_test, motif_deductions='Motif fictif')
    _virer(app_test, '50,00', '2026-11-20')
    _virer(app_test, '33,01', '2026-12-01')

    assert sorted(_ligne_de_liste(app_test), key=len) == [
        '640,00 €', '640,00 € + 50,00 € le 20/11/2026 + 33,01 € le 01/12/2026']

def test_preuve_la_liste_lit_les_virements_en_une_seule_requete(app_test, db_test, le, monkeypatch):
    le()
    _partir(app_test, db_test, regul=7699)
    _par_le_depot(app_test, motif_deductions='Motif fictif')
    _virer(app_test, '50,00', '2026-11-20')
    _virer(app_test, '33,01', '2026-12-01')
    import db.core
    origine, requetes = db.core.get_db, []

    def tracer():
        conn = origine()
        conn.set_trace_callback(requetes.append)
        return conn
    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, 'get_db', tracer)
        assert app_test.get('/dg').status_code == 200

    assert len([r for r in requetes if 'depot_virements' in r]) == 1
