"""Documentation retirée de la version publique."""
import html
import json
import re
import sqlite3
import time

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire
from tests.test_v11_reste_depot import (BILAN, DEPOT, SORTIE, VIREMENT, _bilan_et_pdf, _formulaire, _lu, _nb_virements,
                                        _par_la_sortie, _par_le_depot, _partir, _plat, _regulariser, _virer)

PROVISION = 'Provision sur charges, en attendant les comptes de la copropriété'
GARDES = 'gardés en provision sur le dépôt'
SANS_REGUL = {'annee': 2026, 'montant_regul': 0}
A_DIRE = ("{} gardés de plus que ce qui est dû : {}. Provision en attendant les comptes de la copropriété ? Écrivez-le dans le motif, "
          "sur la page du dépôt : « Provision sur charges, en attendant les comptes de la copropriété ». Loyer noté payé avec la somme "
          "gardée, sans rien reçu du locataire ? Mettez-la dans « Autres retenues ».")
CORRIGER, RENDRE = 'corrigez la retenue', 'rendez cette somme et notez le virement du reste'
PAS_ADMISE = (' Pas de provision pour ce bail : charges au forfait, bail hors de la loi de 1989, ou maison sans lot de copropriété '
              'saisi.')
EXPRES, C_EST_ELLE = 'Vous retenez plus exprès ?', "C'est la provision sur charges ? Dites-le dans le motif, sur la page du dépôt"
TROP = 'La retenue dépasse de {} ce qui reste dû : corrigez-la.'

def _calcul(sortie='2026-01-31'):
    from db.operations import calculer_solde_tout_compte
    stc = calculer_solde_tout_compte(LOC, sortie)
    return stc['synthese']['solde_final'], stc['retenues_dg']['provision_gardee']

def _payer(db, centimes):
    _executer(db, "UPDATE flux_financiers SET total_encaisse_reel = ?, date_encaissement = '2026-09-15'", (centimes,))

def _dite(db):
    return _lire(db, "SELECT provision_dite FROM restitutions_dg ORDER BY rowid DESC LIMIT 1")[0]['provision_dite']

def _lettre_pdf(app, rendus, suffixe=''):
    """Documentation retirée de la version publique."""
    avant = len(rendus)
    reponse = app.get(f'{DEPOT}/lettre/pdf{suffixe}')
    return reponse.status_code == 200, _plat(rendus[-1]) if len(rendus) > avant else ''

def _septembre(app, db, *, jour, garde, loyer=65500, charges=5800, depot=65500, statut='En cours', forfait=False):
    """Documentation retirée de la version publique."""
    _locataire(db, loyer=loyer, charges=charges, depot=depot)
    if forfait:
        _executer(db, "UPDATE locataires SET type_charges = 'Forfait'")
        _executer(db, "UPDATE biens SET regime_location = 'Meublé'")
    generer_flux_mensuels('2026-09')
    champs = dict(date_sortie=jour, date_proposee=jour, remise_cles=jour, dg_loyers=garde, retenue_proposee=garde,
                  dg_montant=f'{depot / 100:.2f}', statut_dg=statut)
    if statut == 'Restitué':
        champs['date_restitution'] = '2026-09-11'
    app.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**champs))
    assert len(_lire(db, 'SELECT 1 FROM restitutions_dg')) == 1

def test_1_gardes_puis_payes_avant_la_restitution(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _septembre(app_test, db_test, jour='2026-09-05', garde='118.84')
    assert _calcul('2026-09-05') == (53616, 0)

    _payer(db_test, 11884)

    assert _calcul('2026-09-05') == (65500, 0)
    for texte in _bilan_et_pdf(app_test, moteur_pdf):
        assert 'Le bailleur doit au locataire 655,00 €' in texte and GARDES not in texte
    for adresse in (BILAN, DEPOT):
        assert A_DIRE.format('118,84 €', CORRIGER) in _lu(app_test, adresse), adresse
    assert C_EST_ELLE in _lu(app_test, BILAN) and EXPRES not in _lu(app_test, BILAN)
    assert _lettre_pdf(app_test, moteur_pdf) == (False, '')
    choisie, lettre = _lettre_pdf(app_test, moteur_pdf, '?retenue_choisie=1')
    assert choisie and 'Provision' not in lettre and '— Loyers et charges dus - 118,84 €' in lettre

def test_1_deja_restitue_puis_paye_le_reste_se_vire(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _septembre(app_test, db_test, jour='2026-09-05', garde='118.84', statut='Restitué')
    _payer(db_test, 11884)

    assert _calcul('2026-09-05') == (11884, 0)
    assert 'Dépôt rendu le 11/09/2026. Il reste 118,84 € à rendre au locataire.' in _lu(app_test, BILAN)
    assert A_DIRE.format('118,84 €', RENDRE) + ' Ouvrir la page du dépôt' in _lu(app_test, BILAN)
    assert "Date d'approbation des comptes" not in _lu(app_test, BILAN)
    _virer(app_test, '118,84', '2026-09-20')
    assert _nb_virements(db_test) == 1 and _calcul('2026-09-05') == (0, 0)
    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert sort and 'Total rendu : 655,00 €' in lettre and 'Provision' not in lettre

@pytest.mark.parametrize('motif', ['', PROVISION], ids=['rien_dit', 'provision_dite'])
def test_1_au_forfait_jamais_de_provision_meme_dite(app_test, db_test, moteur_pdf, motif):  # noqa: F811
    """Documentation retirée de la version publique."""
    _septembre(app_test, db_test, jour='2026-09-10', garde='173.33', loyer=48000, charges=4000, depot=96000, forfait=True)
    _payer(db_test, 17333)
    assert _calcul('2026-09-10') == (96000, 0)
    ecran = _lu(app_test, BILAN)
    assert TROP.format('173,33 €') in ecran and EXPRES in ecran
    assert not [t for t in ('Écrivez-le dans le motif', C_EST_ELLE, PAS_ADMISE) if t in ecran]

    page = app_test.post(DEPOT, follow_redirects=True, data={
        'montant_dg': '960.00', 'retenue_loyers': '173.33', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': '0', 'motif_deductions': motif, 'statut': 'Restitué', 'date_remise_cles': '2026-09-10',
        'date_restitution': '2026-10-05'})
    assert 'sont gardés en provision' not in _plat(page.get_data(as_text=True))
    assert _calcul('2026-09-10') == (17333, 0)
    for texte in _bilan_et_pdf(app_test, moteur_pdf):
        assert 'Le bailleur doit au locataire 173,33 €' in texte and GARDES not in texte
    assert PROVISION not in _lettre_pdf(app_test, moteur_pdf)[1].split('Détail des retenues')[0]

def _gardee(app, db, *, case='160.00', paye=90000, motif=PROVISION, statut='En cours', regul=None):
    """Documentation retirée de la version publique."""
    _partir(app, db, case=case, paye=paye, statut='En cours', regul=regul)
    _par_le_depot(app, retenue_loyers=case, motif_deductions=motif, statut=statut)
    assert len(_lire(db, 'SELECT 1 FROM restitutions_dg')) == 2

def test_2_la_provision_dite_est_nommee_et_retiree_du_solde(app_test, db_test, moteur_pdf):  # noqa: F811
    _gardee(app_test, db_test)

    assert _dite(db_test) == 16000 and _calcul() == (64000, 16000)
    for texte in _bilan_et_pdf(app_test, moteur_pdf):
        assert f'160,00 € {GARDES}' in texte and 'gardés de plus' not in texte
    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert sort and f'— {PROVISION} - 160,00 €' in lettre and 'Loyers et charges dus' not in lettre
    assert lettre.count(PROVISION) == 2

def test_2_la_meme_sans_le_mot_est_a_rendre_et_l_ecran_dit_quoi_ecrire(app_test, db_test, moteur_pdf):  # noqa: F811
    _gardee(app_test, db_test, motif='')

    assert _dite(db_test) is None and _calcul() == (80000, 0)
    assert A_DIRE.format('160,00 €', CORRIGER) in _lu(app_test, DEPOT)
    assert _lettre_pdf(app_test, moteur_pdf)[0] is False

    _par_le_depot(app_test, motif_deductions=PROVISION, statut='En cours')

    assert _calcul() == (64000, 16000) and _lettre_pdf(app_test, moteur_pdf)[0] is True

@pytest.mark.parametrize('case, dite, paye_ensuite, solde', [
    ('360.00', 16000, 80000, 54000),
    ('360.00', 16000, 90000, 64000),
    ('300.00', 10000, 76000, 56000),
], ids=['en_partie', 'en_entier', 'petit_paiement'])
def test_2_un_loyer_paye_ensuite_ne_grossit_pas_la_provision(app_test, db_test, moteur_pdf, case, dite, paye_ensuite,  # noqa: F811
                                                             solde):
    _gardee(app_test, db_test, case=case, paye=70000)
    assert _dite(db_test) == dite and _calcul() == (80000 - int(case.replace('.', '')), dite)
    assert _lettre_pdf(app_test, moteur_pdf)[0] is True

    _payer(db_test, paye_ensuite)

    assert _calcul() == (solde, dite)
    assert _lettre_pdf(app_test, moteur_pdf)[0] is False
    corrige = 80000 - solde
    _par_le_depot(app_test, retenue_loyers=f'{corrige / 100:.2f}', motif_deductions=PROVISION, statut='En cours')
    assert _dite(db_test) == dite and _calcul() == (solde, dite)
    assert _lettre_pdf(app_test, moteur_pdf)[0] is True

def test_2_le_bilan_dit_la_part_de_provision_dans_la_retenue(app_test, db_test):
    _gardee(app_test, db_test, case='360.00', paye=70000)
    _payer(db_test, 80000)

    texte = _lu(app_test, BILAN)

    assert ("La restitution enregistrée retient 360,00 € de loyers et charges, dont 160,00 € en provision ; 100,00 € restent dus : "
            "100,00 € seraient gardés en trop.") in texte
    assert TROP.format('100,00 €') in texte and 'Écrivez-le dans le motif' not in texte

def test_2_deja_restitue_le_loyer_paye_ensuite_se_vire_la_provision_reste(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    assert _calcul() == (0, 16000)
    _payer(db_test, 80000)

    assert _calcul() == (10000, 16000)
    assert _formulaire(app_test)['montant'] == '100,00'
    _virer(app_test, '100,00', '2026-09-20')

    assert _nb_virements(db_test) == 1 and _calcul() == (0, 16000)
    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert sort and '— Loyers et charges dus - 200,00 €' in lettre and f'— {PROVISION} - 160,00 €' in lettre
    assert 'Total rendu : 540,00 €' in lettre
    assert _formulaire(app_test)['montant'] == '160,00'

def test_2_une_partie_de_la_provision_viree_n_est_plus_gardee(app_test, db_test):
    _gardee(app_test, db_test, statut='Restitué')
    _virer(app_test, '100,00', '2026-09-20')

    assert _calcul() == (0, 6000)

def test_2_la_regularisation_arretee_rend_le_reste_de_la_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, statut='Restitué')
    _regulariser(db_test, 7699)

    assert _calcul() == (8301, 0) and 'gardés de plus' not in _lu(app_test, BILAN)
    _virer(app_test, '83,01', '2026-09-20')
    assert _calcul() == (0, 0)

def test_2_la_lettre_d_un_depot_rendu_ne_change_pas_apres_la_regularisation(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, statut='Restitué')
    avant = _lettre_pdf(app_test, moteur_pdf)[1]
    _regulariser(db_test, 7699)

    sort, apres = _lettre_pdf(app_test, moteur_pdf)

    assert sort and f'— {PROVISION} - 160,00 €' in avant and f'— {PROVISION} - 160,00 €' in apres
    assert 'Loyers et charges dus' not in avant + apres

@pytest.mark.parametrize('vire, part', [('160,00', 16000), ('100,00', 10000)])
def test_2_la_provision_viree_ne_se_retient_pas_deux_fois(app_test, db_test, vire, part):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _virer(app_test, vire, '2026-09-20')
    assert _calcul() == (0, 16000 - part)

    _payer(db_test, 90000)

    assert _calcul() == (20000, 16000 - part) and _formulaire(app_test)['montant'] == '200,00'

def test_2_le_virement_rend_d_abord_ce_qui_n_est_pas_la_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _payer(db_test, 80000)
    _virer(app_test, '130,00', '2026-09-20')

    assert _lire(db_test, 'SELECT part_provision FROM depot_virements')[0]['part_provision'] == 3000
    assert _calcul() == (0, 13000)
    _executer(db_test, "UPDATE depot_virements SET date_annulation = '2026-09-21'")
    assert _calcul() == (10000, 16000)

def _retirer(app, db, rang):
    page = app.post(f"{VIREMENT}/{_lire(db, 'SELECT id FROM depot_virements ORDER BY id')[rang]['id']}/retirer", follow_redirects=True)
    return _plat(page.get_data(as_text=True))

def test_2_un_virement_repris_par_un_autre_sur_la_provision_se_retire_en_dernier(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _payer(db_test, 80000)
    _virer(app_test, '100,00', '2026-09-20')
    _virer(app_test, '60,00', '2026-09-20')
    assert _calcul() == (0, 10000)

    assert "Retirez d'abord le virement noté après celui-ci" in _retirer(app_test, db_test, 0)
    assert _nb_virements(db_test) == 2 and _calcul() == (0, 10000)
    _retirer(app_test, db_test, 1)
    _retirer(app_test, db_test, 0)
    assert _calcul() == (10000, 16000)

def test_2_la_provision_dite_apres_un_virement_ne_compte_pas_ce_qui_est_rendu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, motif='', statut='Restitué')
    _virer(app_test, '60,00', '2026-09-20')
    assert _vue(app_test)['du'] == 26000

    page = _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=PROVISION)

    assert '100.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))
    assert _dite(db_test) == 10000 and _calcul() == (0, 10000)
    _payer(db_test, 90000)
    assert _calcul() == (20000, 10000)

@pytest.mark.parametrize('virements', [['300,00'], ['140,00', '160,00']], ids=['en_une_fois', 'en_deux_fois'])
def test_2_le_surplus_des_vingt_pour_cent_rendu_ne_redevient_pas_une_provision(app_test, db_test, virements):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='500.00', paye=70000, statut='Restitué')
    assert _calcul() == (14000, 16000)
    for montant in virements:
        _virer(app_test, montant, '2026-09-20')
    assert _calcul() == (0, 0)

    _payer(db_test, 90000)

    assert _calcul() == (20000, 0)

def test_2_le_surplus_des_vingt_pour_cent_vire_n_est_pas_une_part_de_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='500.00', paye=70000, statut='Restitué')
    for montant in ('100,00', '40,00'):
        _virer(app_test, montant, '2026-09-20')

    assert [v['part_provision'] for v in _lire(db_test, 'SELECT part_provision FROM depot_virements ORDER BY id')] == [0, 0]
    assert _calcul() == (0, 16000)
    assert "Retirez d'abord" not in _retirer(app_test, db_test, 0) and _calcul() == (10000, 16000)

def test_2_un_paiement_retire_avant_le_virement_le_surplus_ne_revient_pas_en_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='500.00', paye=70000, statut='Restitué')
    _payer(db_test, 65000)
    _virer(app_test, '250,00', '2026-09-20')
    assert _calcul() == (0, 0)

    _payer(db_test, 90000)

    assert _calcul() == (25000, 0)

def test_2_la_case_corrigee_d_un_depot_rendu_separe_le_complement(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, statut='Restitué')
    _regulariser(db_test, 7699)

    _par_le_depot(app_test, retenue_loyers='100.00', motif_deductions=PROVISION, somme_mal_notee='1')

    assert _dite(db_test) == 2301 and _calcul() == (2301, 0)
    lettre = _lettre_pdf(app_test, moteur_pdf)[1]
    assert '— Loyers et charges dus - 76,99 €' in lettre and f'— {PROVISION} - 23,01 €' in lettre

def test_2_un_virement_note_apres_la_regularisation_compte_encore_si_elle_est_refaite(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _regulariser(db_test, 7699)
    _virer(app_test, '83,01', '2026-09-20')
    _payer(db_test, 90000)
    assert _calcul() == (20000, 0)

    _executer(db_test, 'UPDATE regularisations_charges SET archive = 1')

    assert _calcul() == (20000, 7699)

def test_2_apres_un_virement_l_ecran_annonce_la_provision_qui_reste(app_test, db_test):
    _gardee(app_test, db_test, statut='Restitué')
    _virer(app_test, '100,00', '2026-09-20')
    vue = _vue(app_test)
    assert (vue['dite'], vue['viree'], vue['du']) == (16000, 10000, 0)

    page = _par_le_depot(app_test, motif_deductions=f'{PROVISION}.')

    assert ' 60.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))
    assert _dite(db_test) == 16000 and _calcul() == (0, 6000)

AUTO = 'Loyers et charges dus : 360,00 €'

@pytest.mark.parametrize('motif, imprime', [
    (f'{AUTO} — {PROVISION}', f'Loyers et charges dus : 200,00 € — {PROVISION}'),
    (f'{AUTO}\r\n{PROVISION} : 160,00 €', f'Loyers et charges dus : 200,00 € — {PROVISION} : 160,00 €'),
    (f'{AUTO} (dont régularisation des charges de 2026 : 76,99 €) — Dégradations (estimation) : 50,00 € — {PROVISION}',
     f'Loyers et charges dus : 200,00 € — Dégradations (estimation) : 50,00 € — {PROVISION}'),
    (f'{AUTO}, dont 160,00 € de provision', f'{AUTO}, dont 160,00 € de provision'),
    (f'{AUTO} — dont 160,00 € de provision', f'{AUTO} — dont 160,00 € de provision'),
    (f'{AUTO} - {PROVISION}', f'Loyers et charges dus : 200,00 € — {PROVISION}'),
    (f'{AUTO} – {PROVISION}', f'Loyers et charges dus : 200,00 € — {PROVISION}'),
    ('Loyers impayés : 360,00 €\n' + PROVISION, f'Loyers impayés : 200,00 € — {PROVISION}'),
    (f'{AUTO} ; soit 160,00 € de provision', f'{AUTO} ; soit 160,00 € de provision'),
    (f'{AUTO}. Y compris 160,00 € de provision', f'{AUTO}. Y compris 160,00 € de provision'),
    (f'{AUTO} (200,00 € de loyer et 160,00 € de provision)', f'{AUTO} (200,00 € de loyer et 160,00 € de provision)'),
    (f'{AUTO}, provision de 160,00 € comprise', f'{AUTO}, provision de 160,00 € comprise'),
    ('Loyers et charges dus : 350,00 € — provision', 'Loyers et charges dus : 350,00 € — provision'),
    (f'Clés rendues. {AUTO} — provision', f'Clés rendues. {AUTO} — provision')])
def test_2_le_motif_propose_puis_complete_ne_compte_pas_la_provision_deux_fois(motif, imprime):
    from db.depot_garantie import motif_a_imprimer
    rest = {'retenue_loyers': 36000, 'motif_deductions': motif}

    assert _plat(motif_a_imprimer(rest, 16000)) == imprime
    assert motif_a_imprimer(rest, 0) == motif

@pytest.mark.parametrize('texte, attendu', [
    ('', False), ('   ', False), ('provision', False), (' provision', False), (', provision', False), (' (provision)', False),
    (' — provision', True), ('– provision', True), (' ; provision', True), ('. Provision', True), (' - provision', True), (' —', True),
    ('\nprovision', True), ('\r\nprovision', True), (' \n\t\n provision', True), ('\n', True), ('\xa0—\u202fprovision', True),
    (' — dont 160', False), (' ; soit 160', False), ('. Y compris 160', False), (' —\n\n DONT 160', False), ('\ndont 160', False),
    ('\n \n soit 160', False), ('\tdont 160', False),
    (' — dontes', True), ('\nsoitant', True), ('\n— dont 160', True), (' — — dont 160', True)])
def test_2_ce_qui_est_ajoute_a_la_suite_du_motif(texte, attendu):
    from db.depot_garantie import suite_du_motif

    assert suite_du_motif(texte) is attendu

@pytest.mark.parametrize('fin, attendu', [('dont 160', False), ('provision', True)])
def test_2_un_motif_de_lignes_vides_se_lit_sans_lenteur(fin, attendu):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import motif_a_imprimer, suite_du_motif
    suite = '\n' * 200_000 + fin
    motif = AUTO + suite
    debut = time.monotonic()

    assert suite_du_motif(suite) is attendu
    imprime = motif_a_imprimer({'retenue_loyers': 36000, 'motif_deductions': motif}, 16000)

    assert time.monotonic() - debut < 10
    assert _plat(imprime) == (f'Loyers et charges dus : 200,00 € — {fin}' if attendu else _plat(motif))

def test_2_le_motif_propose_par_l_ecran_puis_complete(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, motif=f'Loyers et charges dus : 160,00 € — {PROVISION}')

    sort, lettre = _lettre_pdf(app_test, moteur_pdf)

    assert sort and 'Loyers et charges dus' not in lettre and lettre.count(PROVISION) == 2

def test_2_le_motif_complete_suit_la_case(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    ajout = f' — {PROVISION}'
    _partir(app_test, db_test, case='360.00', paye=70000, statut='En cours')
    propose = _motif_affiche(app_test)
    assert _plat(propose) == AUTO
    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=propose + ajout, statut='En cours')
    assert f'Loyers et charges dus : 200,00 €{ajout}' in _lettre_pdf(app_test, moteur_pdf)[1]
    _payer(db_test, 80000)

    _par_le_depot(app_test, retenue_loyers='260.00', motif_deductions=propose + ajout, statut='En cours')

    assert _dite(db_test) == 16000 and _calcul() == (54000, 16000)
    lettre = _lettre_pdf(app_test, moteur_pdf)[1]
    assert f'Loyers et charges dus : 100,00 €{ajout}' in lettre and '360,00' not in lettre
    _payer(db_test, 90000)
    _par_le_depot(app_test, retenue_loyers='0', motif_deductions=_motif_affiche(app_test), statut='En cours')
    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert _motif_affiche(app_test) == PROVISION and _calcul() == (80000, 0)
    assert sort and PROVISION not in lettre and 'Détail des retenues' not in lettre

@pytest.mark.parametrize('motif, imprime', [
    (PROVISION, ''), (f'{PROVISION}.', ''), (f'Clés rendues. {PROVISION}', 'Clés rendues'),
    (f'Loyers et charges dus : 276,99 € — {PROVISION}', 'Loyers et charges dus : 276,99 €'),
    ('Provisions versées déduites', 'Provisions versées déduites')])
def test_2_la_phrase_dictee_ne_s_imprime_pas_quand_rien_n_est_garde_en_provision(motif, imprime):
    from db.depot_garantie import motif_a_imprimer
    rest = {'retenue_loyers': 27699, 'motif_deductions': motif}

    assert motif_a_imprimer({**rest, 'provision_dite': 0}, 0) == imprime
    assert motif_a_imprimer({**rest, 'provision_dite': None}, 0) == motif
    assert motif_a_imprimer({**rest, 'provision_dite': 16000}, 0) == motif

@pytest.mark.parametrize('case, paye, suite, corrigee', [('360.00', 70000, True, '276.99'), ('160.00', 90000, False, '76.99')],
                         ids=['loyers_et_provision', 'provision_seule'])
def test_2_la_case_corrigee_apres_les_comptes_la_lettre_n_attend_plus_rien(app_test, db_test, moteur_pdf, case, paye, suite,  # noqa: F811
                                                                         corrigee):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, case=case, paye=paye, statut='En cours')
    _par_le_depot(app_test, retenue_loyers=case, motif_deductions=f'{_motif_affiche(app_test)} — {PROVISION}' if suite else PROVISION,
                  statut='En cours')
    assert _dite(db_test) == 16000
    _regulariser(db_test, 7699)

    _par_le_depot(app_test, retenue_loyers=corrigee, motif_deductions=_motif_affiche(app_test), statut='En cours')

    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert sort and _dite(db_test) == 0 and PROVISION not in lettre
    assert f"— Loyers et charges dus - {corrigee.replace('.', ',')} €" in lettre
    if suite:
        assert 'Loyers et charges dus : 276,99 € (dont régularisation des charges de 2026 : 76,99 €)' in lettre

def test_2_rendu_apres_les_comptes_la_meme_case_n_est_plus_une_provision(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test)
    _regulariser(db_test, 7699)

    _par_le_depot(app_test, motif_deductions=PROVISION)

    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert _dite(db_test) == 0 and _calcul() == (8301, 0)
    assert sort and PROVISION not in lettre and '— Loyers et charges dus - 160,00 €' in lettre

def test_2_un_trop_percu_a_rendre_ne_propose_pas_la_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, statut='Restitué')
    assert _formulaire(app_test)['montant'] == '160,00'
    _regulariser(db_test, -5000)
    _executer(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser'")

    assert _calcul() == (5000, 16000) and 'Il reste 50,00 € à rendre au locataire.' in _lu(app_test, BILAN)
    assert _formulaire(app_test)['montant'] == ''

def test_2_les_comptes_deja_arretes_une_somme_due_n_est_pas_une_provision(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test)
    _regulariser(db_test, 7699)
    _par_le_depot(app_test, retenue_loyers='76.99', statut='Restitué',
                  motif_deductions='Régularisation des charges 2026 : 1 276,99 € de charges, 1 200,00 € de provisions versées')

    assert _dite(db_test) == 0 and _calcul() == (0, 0)
    sort, lettre = _lettre_pdf(app_test, moteur_pdf)
    assert sort and '— Loyers et charges dus - 76,99 €' in lettre and PROVISION not in lettre

    _par_le_depot(app_test, retenue_loyers='100.00', motif_deductions=PROVISION, statut='Restitué', somme_mal_notee='1')

    assert _dite(db_test) == 0

def test_2_un_complement_calcule_pas_encore_arrete_n_est_pas_dans_la_provision(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, statut='En cours')
    _regulariser(db_test, 4000)
    _executer(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser'")
    assert (_vue(app_test)['du'], _vue(app_test)['complement']) == (0, 4000)

    page = _par_le_depot(app_test, motif_deductions=PROVISION)

    assert ' 120.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))
    assert _dite(db_test) == 16000 and _calcul() == (0, 12000)
    lettre = _lettre_pdf(app_test, moteur_pdf)[1]
    assert '— Loyers et charges dus - 40,00 €' in lettre and f'— {PROVISION} - 120,00 €' in lettre

def test_2_avec_un_complement_a_venir_un_loyer_paye_ne_grossit_pas_la_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _regulariser(db_test, 4000)
    _executer(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser'")
    assert _calcul() == (0, 12000)

    _payer(db_test, 90000)
    assert _calcul() == (20000, 12000)
    _virer(app_test, '200,00', '2026-09-20')

    assert _calcul() == (0, 12000)
    assert _lire(db_test, 'SELECT part_provision FROM depot_virements')[0]['part_provision'] == 0

def test_2_un_loyer_vire_n_attend_pas_l_assemblee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='200.00', paye=70000, motif='', statut='Restitué')
    _payer(db_test, 90000)
    _virer(app_test, '200,00', '2026-09-20')

    ecran = _lu(app_test, BILAN)

    assert _calcul() == (0, 0)
    assert "le délai du reste n'est pas vérifié" not in ecran and 'majoration possible' not in ecran

def test_2_un_paiement_retire_la_provision_ne_depasse_pas_l_exces(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test)
    _payer(db_test, 80000)

    assert _calcul() == (64000, 6000)
    page = _par_le_depot(app_test, motif_deductions=PROVISION, statut='En cours', notes='relu')
    assert _dite(db_test) == 16000 and ' 60.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))

def test_2_une_case_plus_petite_que_les_loyers_dus_ne_dit_aucune_provision(app_test, db_test):
    _gardee(app_test, db_test, case='300.00', paye=54000)

    assert _dite(db_test) == 0

def test_2_un_petit_virement_ne_touche_pas_a_la_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000, statut='Restitué')
    _payer(db_test, 80000)
    _virer(app_test, '50,00', '2026-09-20')

    assert _lire(db_test, 'SELECT part_provision FROM depot_virements')[0]['part_provision'] == 0
    assert _calcul() == (5000, 16000)

def test_2_le_delai_de_la_provision_reste_dit(app_test, db_test):
    _gardee(app_test, db_test, statut='Restitué')
    assert "Date d'approbation des comptes inconnue" in _lu(app_test, BILAN)

    _virer(app_test, '160,00', '2026-08-20', approbation='2026-06-15')

    assert 'Reste rendu après le 15/07/2026 : majoration possible' in _lu(app_test, BILAN)

def test_2_les_comptes_deja_arretes_le_mot_ne_dit_plus_rien(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, regul=7699, statut='Restitué')

    assert not _dite(db_test) and _calcul() == (8301, 0)
    assert f'— {PROVISION} -' not in _lettre_pdf(app_test, moteur_pdf)[1]

def test_2_les_comptes_arretent_la_provision_sans_accuser_le_bail(app_test, db_test):
    _gardee(app_test, db_test)
    _regulariser(db_test, 10000)

    ecran = _lu(app_test, BILAN)

    assert TROP.format('60,00 €') in ecran and PAS_ADMISE not in ecran
    assert _vue(app_test)['refus'].startswith('Provision sur charges : pas permise pour ce bail, ou régularisation déjà faite.')

REQUETE = {'commercial': "UPDATE biens SET regime_location = 'Commercial 3-6-9'",
           'forfait': "UPDATE locataires SET type_charges = 'Forfait'",
           'maison': "UPDATE biens SET type_lot = 'Maison'"}

@pytest.mark.parametrize('cas', list(REQUETE))
def test_3_une_provision_dite_mais_pas_permise_est_a_rendre(app_test, db_test, cas):
    _gardee(app_test, db_test)
    assert _calcul() == (64000, 16000)

    _executer(db_test, REQUETE[cas])

    assert _calcul() == (80000, 0)
    assert TROP.format('160,00 €') + PAS_ADMISE in _lu(app_test, BILAN) and 'Écrivez-le dans le motif' not in _lu(app_test, BILAN)

def test_3_une_maison_avec_un_lot_de_copropriete_garde_la_provision(app_test, db_test):
    _gardee(app_test, db_test)
    _executer(db_test, REQUETE['maison'])
    _executer(db_test, "INSERT INTO copro_coproprietes (id_copro, nom, id_societe) VALUES (1, 'Immeuble Fictif', 'soc_s')")
    _executer(db_test, "INSERT INTO copro_lots (id_copro, id_bien, numero_lot) VALUES (1, 'bien_s', '1')")

    assert _calcul() == (64000, 16000)
    _executer(db_test, "INSERT INTO biens (id_bien, id_societe, type_lot, surface_m2) VALUES ('bien_voisin', 'soc_s', 'Maison', 42)")
    _executer(db_test, "UPDATE copro_lots SET id_bien = 'bien_voisin'")
    assert _calcul() == (80000, 0)

@pytest.mark.parametrize('statut, solde', [('En cours', 64000), ('Restitué', 1000)])
def test_3_au_dessus_de_vingt_pour_cent_seul_le_surplus_est_a_rendre(app_test, db_test, moteur_pdf, statut, solde):  # noqa: F811
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='170.00', statut=statut)

    assert _dite(db_test) == 17000 and _calcul() == (solde, 16000)
    if statut == 'En cours':
        assert TROP.format('10,00 €') + ' Une provision ne dépasse pas 20 % du dépôt.' in _lu(app_test, BILAN)
        page = _par_le_depot(app_test, retenue_loyers='170.00', motif_deductions=f'{PROVISION}.', statut='En cours')
        assert ' 160.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))
        assert _lettre_pdf(app_test, moteur_pdf)[0] is False

@pytest.mark.parametrize('motif, dite', [
    (PROVISION, 16000), ('PROVISION pour charges', 16000), ('Gardés en provision.', 16000), ('Loyers et charges dus : 160,00 €', None),
    ('Provisions pour charges 2026', 16000), ('Approvisionnement en fioul', None), ('Provisionnée', None), ('', None)])
def test_3_seul_le_mot_provision_la_dit(app_test, db_test, motif, dite):
    _gardee(app_test, db_test, motif=motif)

    assert _dite(db_test) == dite and _calcul() == ((64000, 16000) if dite else (80000, 0))

@pytest.mark.parametrize('envoi', [{'motif_note': PROVISION}, {}], ids=['ecran_a_jour', 'ecran_ouvert_avant'])
def test_4_depot_rendu_avant_la_sortie_la_provision_dite_suit(app_test, db_test, envoi):
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _payer(db_test, 90000)
    _par_le_depot(app_test, motif_deductions=PROVISION)
    assert _dite(db_test) == 16000

    _par_la_sortie(app_test, **envoi)

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2 and _dite(db_test) == 16000
    assert _calcul() == (0, 16000)

def test_4_le_meme_envoi_rejoue_apres_un_paiement_ne_change_rien(app_test, db_test):
    _partir(app_test, db_test, case='360.00', paye=70000, statut='En cours')
    envoi = dict(retenue_loyers='360.00', motif_deductions=PROVISION, statut='En cours', jeton_restitution='jeton-fictif')
    _par_le_depot(app_test, **envoi)
    _payer(db_test, 80000)

    page = _par_le_depot(app_test, **envoi)

    assert 'Cette restitution a déjà été enregistrée.' in _plat(page.get_data(as_text=True))
    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2 and _dite(db_test) == 16000

def test_4_la_meme_retenue_enregistree_de_nouveau_garde_sa_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='360.00', paye=70000)
    _payer(db_test, 80000)

    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=PROVISION, statut='En cours', jeton_restitution='second-envoi')

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 3
    assert _dite(db_test) == 16000 and _calcul() == (54000, 16000)
    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=f'{PROVISION}.', statut='En cours')
    assert _dite(db_test) == 16000
    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions='', statut='En cours')
    assert _dite(db_test) is None and _calcul() == (70000, 0)

def test_4_un_loyer_paye_entre_le_depot_rendu_et_la_sortie_ne_grossit_pas_la_provision(app_test, db_test):
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _payer(db_test, 70000)
    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=PROVISION)
    _payer(db_test, 80000)

    _par_la_sortie(app_test, retenue_loyers='360.00', motif_note=PROVISION)

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2 and _dite(db_test) == 16000
    assert _calcul() == (10000, 16000)

NATUREL = 'Loyer et provision pour charges de septembre'

@pytest.mark.parametrize('change', [{}, {'date_restitution': '2026-02-25'}, {'statut': 'Restitué'}, {'motif_deductions': f' {NATUREL}\r\n'}],
                         ids=['rien', 'la_date', 'le_statut', 'des_espaces'])
def test_4_un_loyer_paye_puis_le_meme_depot_enregistre_de_nouveau_ne_dit_rien(app_test, db_test, change):
    """Documentation retirée de la version publique."""
    envoi = dict(retenue_loyers='360.00', motif_deductions=NATUREL, statut='En cours')
    _partir(app_test, db_test, case='360.00', paye=54000, statut='En cours')
    _par_le_depot(app_test, **envoi)
    assert _dite(db_test) == 0
    _payer(db_test, 64000)

    _par_le_depot(app_test, jeton_restitution='second-envoi', **{**envoi, **change})

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 3 and _dite(db_test) == 0
    assert _calcul() == ((10000 if 'statut' in change else 54000), 0)
    if 'statut' not in change:
        assert TROP.format('100,00 €') in _lu(app_test, DEPOT) and 'Écrivez-le dans le motif' not in _lu(app_test, DEPOT)

def test_4_le_motif_que_le_logiciel_recrit_ne_dit_pas_une_provision(app_test, db_test):
    """Documentation retirée de la version publique."""
    from routes.locatif.dg import motif_logiciel
    _partir(app_test, db_test, case='150.00', paye=70000, statut='En cours')
    _regulariser(db_test, -5000)
    _executer(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser'")
    envoi = dict(retenue_loyers='150.00', motif_deductions=f'{motif_logiciel(15000, 0, regul=(-5000, 2026))} — provisions versées déduites')
    _par_le_depot(app_test, statut='En cours', **envoi)
    assert _dite(db_test) == 0 and _motif_affiche(app_test) == envoi['motif_deductions']
    _payer(db_test, 90000)

    _par_le_depot(app_test, **envoi)

    assert _plat(_motif_affiche(app_test)) == 'Loyers et charges dus : 150,00 € — provisions versées déduites'
    assert _dite(db_test) == 0 and _calcul() == (20000, 0)

@pytest.mark.parametrize('change, dite, solde', [({'retenue_loyers': '300.00'}, 4000, 50000), ({'motif_deductions': PROVISION}, 10000, 44000)],
                         ids=['la_case', 'le_motif'])
def test_4_la_case_ou_le_motif_change_la_provision_se_dit(app_test, db_test, change, dite, solde):
    """Documentation retirée de la version publique."""
    envoi = dict(retenue_loyers='360.00', motif_deductions=NATUREL, statut='En cours')
    _partir(app_test, db_test, case='360.00', paye=54000, statut='En cours')
    _par_le_depot(app_test, **envoi)
    _payer(db_test, 64000)

    _par_le_depot(app_test, **{**envoi, **change})

    assert _dite(db_test) == dite and _calcul() == (solde, dite)

@pytest.mark.parametrize('case, dite', [('360.00', 16000), ('300.00', 16000), ('200.00', 10000)])
def test_4_l_ecran_de_sortie_n_ajoute_jamais_de_provision(app_test, db_test, case, dite):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.depot_garantie import noter_la_provision
    _gardee(app_test, db_test, case='360.00', paye=70000)
    _payer(db_test, 80000)
    _par_la_sortie(app_test, retenue_loyers=case, statut='En cours')
    _executer(db_test, 'UPDATE restitutions_dg SET motif_deductions = ? WHERE rowid = (SELECT MAX(rowid) FROM restitutions_dg)',
              (PROVISION,))
    identifiant = _lire(db_test, 'SELECT id_restitution FROM restitutions_dg ORDER BY rowid DESC LIMIT 1')[0]['id_restitution']
    with app_test.application.app_context(), get_db_context(commit=True) as conn:
        noter_la_provision(conn, identifiant, {'bilan_flux': {'total_du': 10000}, 'regularisation': SANS_REGUL}, dire=False)

    assert _dite(db_test) == dite

def _motif_affiche(app):
    page = app.get(DEPOT).get_data(as_text=True)
    return html.unescape(re.search(r'<textarea name="motif_deductions"[^>]*>(.*?)</textarea>', page, re.S).group(1))

def _vue(app):
    zone = re.search(r'id="provision_dite"[^>]* data-vue="([^"]*)"', app.get(DEPOT).get_data(as_text=True)).group(1)
    return json.loads(html.unescape(zone))

def test_4_l_ecran_montre_la_provision_avant_d_enregistrer(app_test, db_test):
    _gardee(app_test, db_test, case='360.00', paye=70000)
    _payer(db_test, 80000)
    assert _vue(app_test) == {'refus': '', 'du': 10000, 'complement': 0, 'viree': 0, 'case': 36000, 'motif': PROVISION, 'dite': 16000}

    _executer(db_test, REQUETE['forfait'])

    assert _vue(app_test)['refus'].startswith('Provision sur charges : pas permise pour ce bail')

def test_4_un_loyer_pas_cree_rien_n_est_dit_puis_la_provision_seule(app_test, db_test):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, case='100.00', paye=80000, motif='')
    ligne = _lire(db_test, 'SELECT * FROM flux_financiers')[0]
    _executer(db_test, 'DELETE FROM flux_financiers')
    assert "n'est pas créé" in _vue(app_test)['refus']
    envoi = dict(retenue_loyers='260.00', motif_deductions=PROVISION, statut='En cours')
    _par_le_depot(app_test, **envoi)
    assert _dite(db_test) is None

    colonnes = ', '.join(ligne)
    _executer(db_test, f"INSERT INTO flux_financiers ({colonnes}) VALUES ({', '.join('?' * len(ligne))})", tuple(ligne.values()))
    _par_le_depot(app_test, **{**envoi, 'motif_deductions': f'{PROVISION}.'})

    assert _dite(db_test) == 16000 and _calcul() == (54000, 16000)
    _payer(db_test, 90000)
    assert _calcul() == (64000, 16000)

def test_4_la_provision_d_un_autre_locataire_ne_se_lit_pas(app_test, db_test):
    _gardee(app_test, db_test, case='360.00', paye=54000, motif='')
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, retenue_loyers, motif_deductions, provision_dite) "
                       "VALUES ('autre', 'loc_voisin', 36000, ?, 5000)", (PROVISION,))

    _par_le_depot(app_test, retenue_loyers='360.00', motif_deductions=PROVISION, statut='En cours')

    assert _dite(db_test) == 0

@pytest.mark.parametrize('colonne, statut, dite, soldes', [
    ('retenue_loyers', 'En cours', None, ((80000, 0), (64000, 16000))),
    ('retenue_loyers', 'Restitué', None, ((16000, 0), (0, 16000))),
    ('retenue_degradations', 'En cours', 16000, ((64000, 16000), (64000, 16000)))],
                         ids=['loyers', 'loyers_depot_rendu', 'degradations'])
def test_4_une_case_illisible_se_corrige_sur_la_page(app_test, db_test, colonne, statut, dite, soldes):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, statut=statut)
    _executer(db_test, f"UPDATE restitutions_dg SET {colonne} = 'xyz'")
    assert 'le solde ne se calcule pas' in _vue(app_test)['refus']

    page = _par_le_depot(app_test, motif_deductions=PROVISION, statut=statut, jeton_restitution='second-envoi')

    assert 'Restitution enregistrée : 640.00 € à restituer.' in _plat(page.get_data(as_text=True))
    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 3
    assert _dite(db_test) == dite and _calcul() == soldes[0]
    _par_le_depot(app_test, motif_deductions=f'{PROVISION}.', statut=statut)
    assert _dite(db_test) == 16000 and _calcul() == soldes[1]

@pytest.mark.parametrize('lisible, motif, garde', [
    (True, 'Loyers et charges dus : 160,00\xa0€', 'Loyers et charges dus : 100,00\xa0€'),
    (True, 'Loyers de janvier', 'Loyers de janvier'),
    (False, 'Loyers et charges dus : 160,00\xa0€', 'Loyers et charges dus : 160,00\xa0€')],
                         ids=['lisible', 'lisible_tape_a_la_main', 'illisible'])
def test_4_une_case_illisible_le_motif_est_a_relire(app_test, db_test, lisible, motif, garde):
    """Documentation retirée de la version publique."""
    _gardee(app_test, db_test, paye=74000, motif=motif)
    _payer(db_test, 80000)
    if not lisible:
        _executer(db_test, "UPDATE restitutions_dg SET retenue_loyers = 'xyz'")

    page = _plat(_par_le_depot(app_test, retenue_loyers='100.00', motif_deductions=motif, statut='En cours').get_data(as_text=True))

    assert 'Restitution enregistrée : 700.00 € à restituer.' in page
    assert ("La retenue d'avant était illisible : relisez le motif" in page) is not lisible
    assert _lire(db_test, 'SELECT motif_deductions FROM restitutions_dg ORDER BY rowid DESC LIMIT 1') == [{'motif_deductions': garde}]

def test_4_un_nouveau_sejour_ne_reprend_pas_la_provision_de_l_ancien(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.depot_garantie import noter_la_provision
    _gardee(app_test, db_test, case='360.00', paye=70000)
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Actif', date_entree_bail = '2026-03-01'")
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, retenue_loyers, motif_deductions, date_remise_cles) "
                       "VALUES ('second', ?, 36000, ?, '2026-06-30')", (LOC, PROVISION))

    with app_test.application.app_context(), get_db_context(commit=True) as conn:
        assert noter_la_provision(conn, 'second', {'bilan_flux': {'total_du': 36000}, 'regularisation': SANS_REGUL}) == 0

    assert [ligne['provision_dite'] for ligne in _lire(db_test, 'SELECT provision_dite FROM restitutions_dg ORDER BY rowid')] == [None, 16000, 0]

def test_4_avant_la_sortie_ce_qui_reste_du_se_compte_a_la_date_des_cles(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    _executer(db_test, "UPDATE locataires SET date_expiration_bail = '2025-12-31'")
    generer_flux_mensuels('2026-01')
    _payer(db_test, 70000)
    assert "calculée à l'enregistrement" in _vue(app_test)['refus']

    page = _par_le_depot(app_test, retenue_loyers='300.00', motif_deductions=PROVISION)

    assert _dite(db_test) == 10000 and '100.00 € sont gardés en provision sur charges.' in _plat(page.get_data(as_text=True))

def test_4_sans_solde_calcule_rien_n_est_dit(app_test, db_test, monkeypatch):
    _partir(app_test, db_test, statut='En cours')
    import routes.locatif.dg
    with monkeypatch.context() as m:
        m.setattr(routes.locatif.dg, 'solde_tout_compte_pour_alerte', lambda *a, **k: None)
        assert 'le solde ne se calcule pas' in _vue(app_test)['refus']
        _par_le_depot(app_test, motif_deductions=PROVISION, statut='En cours')

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2
    assert _dite(db_test) is None and _calcul() == (80000, 0)

def test_4_sans_solde_calcule_la_provision_deja_dite_s_enregistre_sans_erreur(app_test, db_test, monkeypatch):
    _gardee(app_test, db_test)
    import routes.locatif.dg
    with monkeypatch.context() as m:
        m.setattr(routes.locatif.dg, 'solde_tout_compte_pour_alerte', lambda *a, **k: None)
        page = _plat(_par_le_depot(app_test, motif_deductions=PROVISION, statut='En cours', notes='relu').get_data(as_text=True))

    assert 'Restitution enregistrée : 640.00 € à restituer.' in page and 'Résultat à vérifier' not in page
    assert _dite(db_test) == 16000 and _calcul() == (64000, 16000)

def test_4_sans_solde_calcule_la_lettre_ne_nomme_pas_la_provision(app_test, db_test, moteur_pdf, monkeypatch):  # noqa: F811
    _gardee(app_test, db_test, statut='Restitué')
    import routes.locatif.dg
    monkeypatch.setattr(routes.locatif.dg, 'solde_tout_compte_pour_alerte', lambda *a, **k: None)

    sort, lettre = _lettre_pdf(app_test, moteur_pdf)

    assert sort and f'— {PROVISION} -' not in lettre and '— Loyers et charges dus - 160,00 €' in lettre

def test_4_un_mois_illisible_rien_n_est_dit(app_test, db_test):
    from db.core import get_db_context
    from db.depot_garantie import noter_la_provision
    _partir(app_test, db_test, statut='En cours')
    _executer(db_test, 'UPDATE restitutions_dg SET motif_deductions = ?', (PROVISION,))
    identifiant = _lire(db_test, 'SELECT id_restitution FROM restitutions_dg')[0]['id_restitution']
    solde = {'bilan_flux': {'total_du': 0}, 'regularisation': SANS_REGUL}
    with app_test.application.app_context(), get_db_context(commit=True) as conn:
        assert noter_la_provision(conn, identifiant, {**solde, 'mois_manquants': {'refus': 'bail illisible'}}) is None
        assert noter_la_provision(conn, identifiant, solde) == 16000

def test_4_une_date_des_cles_corrigee_avant_la_sortie_ne_dit_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=80000, charges=10000, depot=80000)
    generer_flux_mensuels('2026-01')
    _payer(db_test, 90000)
    generer_flux_mensuels('2026-02')
    _par_le_depot(app_test, retenue_loyers='0', statut='En cours')

    _par_le_depot(app_test, motif_deductions=PROVISION, statut='En cours', date_remise_cles='2026-02-15')

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2 and _dite(db_test) is None

@pytest.mark.parametrize('motif', ['Loyers et charges dus : 160,00 €', PROVISION])
def test_4_un_depot_note_par_une_version_d_avant_n_a_pas_de_provision(app_test, db_test, motif):
    """Documentation retirée de la version publique."""
    from db.schema import init_db
    _gardee(app_test, db_test, motif=motif)
    _executer(db_test, 'ALTER TABLE restitutions_dg DROP COLUMN provision_dite')
    _executer(db_test, 'ALTER TABLE depot_virements DROP COLUMN part_provision')
    for _ in range(2):
        with app_test.application.app_context():
            init_db()
        assert _dite(db_test) is None and _calcul() == (80000, 0)
    assert 'corrigez' in _lu(app_test, BILAN) and _lettre_pdf(app_test, [])[0] is False
    assert _lire(db_test, "SELECT dflt_value FROM pragma_table_info('depot_virements') WHERE name = 'part_provision'")

    _par_le_depot(app_test, motif_deductions=motif, statut='En cours', jeton_restitution='second-envoi')

    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 3
    assert _dite(db_test) is None and _calcul() == (80000, 0)

def test_5_l_aide_dit_ou_ecrire_la_provision(app_test, db_test):
    _partir(app_test, db_test, statut='En cours')
    for adresse in (DEPOT, SORTIE):
        assert ('la provision gardée en attendant les comptes de la copropriété (logement en copropriété seulement, 20 % du dépôt au '
                'plus) : dites-le dans le motif, sur la page du dépôt.') in _lu(app_test, adresse), adresse

@pytest.mark.parametrize('statut, classe', [('En cours', 'force-print'), ('Restitué', 'no-print')])
def test_5_la_question_ne_s_imprime_que_sur_un_bilan_a_ne_pas_remettre(app_test, db_test, statut, classe):
    _gardee(app_test, db_test, motif='', statut=statut)
    page = app_test.get(BILAN).get_data(as_text=True)
    bloc = re.search(r'<div class="([^"]*)" data-testid="alerte-retenue-loyers"[^>]*>', page).group(1)

    assert classe in bloc.split() and ('À ne pas remettre au locataire' in page) is (statut == 'En cours')

def test_5_une_ligne_par_cas(app_test, db_test):
    _gardee(app_test, db_test, motif='')
    for adresse in (DEPOT, BILAN):
        page = app_test.get(adresse).get_data(as_text=True)
        bloc = re.search(r'data-testid="alerte-retenue-loyers" style="white-space: pre-line">([^<]*)<', page).group(1)
        debuts = [ligne.split()[0] for ligne in html.unescape(bloc).strip().splitlines()]
        assert debuts == ['160,00', 'Provision', 'Loyer'], adresse

def test_5_la_base_garde_la_somme_dite_en_centimes(db_test):
    with sqlite3.connect(db_test) as conn:
        assert [c[2] for c in conn.execute('PRAGMA table_info(restitutions_dg)') if c[1] == 'provision_dite'] == ['INTEGER']
