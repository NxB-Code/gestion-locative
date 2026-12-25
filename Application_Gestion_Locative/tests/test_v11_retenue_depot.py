"""Documentation retirée de la version publique."""
import html
import re

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire

LETTRE, BILAN = f'/dg/{LOC}/lettre', f'/locataires/{LOC}/sortie/bilan'
BANDEAU = 'À ne pas remettre au locataire'
MOTIF = "SELECT motif_deductions FROM restitutions_dg ORDER BY rowid DESC LIMIT 1"
PHRASE = 'Provision sur charges, en attendant les comptes de la copropriété'
MSG_RETENUE_PROVISION = ("128,00 € gardés de plus que ce qui est dû : corrigez la retenue. Provision en attendant les comptes de la "
                         "copropriété ? Écrivez-le dans le motif, sur la page du dépôt : « Provision sur charges, en attendant "
                         "les comptes de la copropriété ». Loyer noté payé avec la somme gardée, sans rien reçu du locataire ? "
                         "Mettez-la dans « Autres retenues ».")

def _plat(page):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', page)))

def _lu(app_test, adresse):
    return _plat(app_test.get(adresse).get_data(as_text=True))

def _partir(app_test, db_test, case, depot=64000, paye=61000, regul=None, regime=None, statut='A régulariser'):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=55000, charges=6000, depot=depot)
    if regime:
        _executer(db_test, "UPDATE biens SET regime_location = ?", (regime,))
    generer_flux_mensuels('2026-10')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers=case, retenue_proposee=case,
        dg_montant=f'{depot / 100:.2f}'))
    _payer(db_test, paye)
    if regul is not None:
        _regulariser(db_test, regul, statut)

def _regulariser(db_test, regul, statut):
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, id_locataire, annee, charges_appelees, charges_reelles,"
                       " ecart, charges_appelees_modifiee_manuellement, statut) VALUES ('REG-F', ?, 2026, 6000, ?, ?, 1, ?)",
              (LOC, 6000 + regul, regul, statut))

def _payer(db_test, centimes):
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-11-05'", (centimes,))

def _motif_affiche(app_test):
    page = app_test.get(f'/dg/{LOC}').get_data(as_text=True)
    return html.unescape(re.search(r'<textarea name="motif_deductions"[^>]*>(.*?)</textarea>', page, re.S).group(1))

def _enregistrer(app_test, case, motif=None, statut='En cours', depot='610.00'):
    """Documentation retirée de la version publique."""
    app_test.post(f'/dg/{LOC}', data={
        'montant_dg': depot, 'retenue_loyers': case, 'retenue_degradations': '0', 'retenue_nettoyage': '0', 'retenue_autres': '0',
        'motif_deductions': _motif_affiche(app_test) if motif is None else motif, 'statut': statut,
        'date_remise_cles': '2026-10-31', 'date_restitution': '2026-11-20'})

def _etat(app_test, moteur_pdf, suffixe=''):  # noqa: F811
    """Documentation retirée de la version publique."""
    reponse = app_test.get(LETTRE + suffixe)
    assert app_test.get(f'{BILAN}/pdf{suffixe}').status_code == 200
    return reponse.status_code == 200, BANDEAU in html.unescape(moteur_pdf[-1])

def _net(db_test):
    return _lire(db_test, "SELECT montant_restitue FROM restitutions_dg ORDER BY rowid DESC LIMIT 1")[0]['montant_restitue']

@pytest.mark.parametrize('case, depot, paye, regul, sort, corrige, rendu', [
    ('610.00', 61000, 61000, None, False, '0', 61000),
    ('610.00', 61000, 23000, None, False, '380.00', 23000),
    ('387.45', 64000, 61000, 38745, True, None, 25255),
    ('128.00', 64000, 61000, None, True, None, 51200),
    ('128.00', 64000, 61000, 10000, False, '100.00', 54000),
    ('128.01', 64000, 61000, None, False, None, None),
], ids=['tout_paye_apres_la_sortie', 'paye_en_partie', 'complement_garde', 'provision_permise', 'provision_puis_complement',
        'au_dessus_de_20_pour_cent'])
def test_la_lettre_et_le_solde_suivent_la_meme_regle(app_test, db_test, moteur_pdf, case, depot, paye, regul,  # noqa: F811
                                                     sort, corrige, rendu):
    _partir(app_test, db_test, case, depot=depot, paye=paye, regul=regul,
            statut='Régularisé' if regul == 10000 else 'A régulariser')
    if case == '128.00' and regul is None:
        _enregistrer(app_test, case, motif=PHRASE, depot=f'{depot / 100:.2f}')

    assert _etat(app_test, moteur_pdf) == (sort, not sort)
    assert ('seraient gardés en trop' in _lu(app_test, BILAN)) is not sort
    assert ('retenue_a_completer' in app_test.get(LETTRE).headers.get('Location', '')) is not sort

    if corrige is not None:
        _enregistrer(app_test, corrige, depot=f'{depot / 100:.2f}')
        assert _etat(app_test, moteur_pdf) == (True, False)
    if rendu is not None:
        assert _net(db_test) == rendu

def test_le_bilan_dit_les_trois_montants_et_les_deux_gestes(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, '610.00', depot=61000, paye=23000)

    texte = _lu(app_test, BILAN)

    assert ("La restitution enregistrée retient 610,00 € de loyers et charges ; 380,00 € restent dus : "
            "230,00 € seraient gardés en trop.") in texte
    assert 'Corrigez la restitution' in texte and 'Gardez cette retenue et ouvrez la lettre' in texte
    assert _etat(app_test, moteur_pdf, '?retenue_choisie=1') == (True, False)

def test_un_bail_commercial_n_a_pas_de_provision_permise(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, '128.00', regime='Commercial 3-6-9')

    assert _etat(app_test, moteur_pdf) == (False, True)
    assert _etat(app_test, moteur_pdf, '?retenue_choisie=1') == (True, False)

def test_depot_deja_rendu_la_lettre_sort_et_le_bilan_dit_ce_qui_reste_a_rendre(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, '610.00', depot=61000)
    _enregistrer(app_test, '610.00', statut='Restitué')

    assert _etat(app_test, moteur_pdf) == (True, False)
    assert 'Dépôt rendu le 20/11/2026. Il reste 610,00 € à rendre au locataire.' in _lu(app_test, BILAN)

@pytest.mark.parametrize('retouche', [False, True], ids=['texte_du_logiciel', 'retouche_par_le_bailleur'])
def test_le_motif_suit_la_case_sauf_retouche(app_test, db_test, retouche):
    _partir(app_test, db_test, '610.00', depot=61000, paye=0)
    ecrit = _motif_affiche(app_test)
    assert re.sub(r'\s', ' ', ecrit) == 'Loyers et charges dus : 610,00 €'
    saisi = ecrit + ' (voir notre courrier)' if retouche else ecrit
    _enregistrer(app_test, '610.00', motif=saisi)
    _payer(db_test, 23000)
    assert _motif_affiche(app_test) == saisi

    _enregistrer(app_test, '380.00')

    motif = _lire(db_test, MOTIF)[0]['motif_deductions']
    assert motif == saisi if retouche else re.sub(r'\s', ' ', motif) == 'Loyers et charges dus : 380,00 €'
    _payer(db_test, 61000)
    _enregistrer(app_test, '0')
    motif = _lire(db_test, MOTIF)[0]['motif_deductions']
    assert motif == (saisi if retouche else '')

AIDE = ("Mettez aussi ici le complément de la régularisation de l'année du départ faite dans ce logiciel, ou la provision gardée "
        "en attendant les comptes de la copropriété (logement en copropriété seulement, 20 % du dépôt au plus) : dites-le "
        "dans le motif, sur la page du dépôt. Une régularisation faite ailleurs, ou d'une autre année, va dans "
        "« Autres retenues ».")

def test_l_aide_est_sous_la_case_des_deux_formulaires(app_test, db_test):
    _locataire(db_test, loyer=55000, charges=6000, depot=64000)
    avant = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2026-10-31').get_data(as_text=True)
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(
        date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers='0', retenue_proposee='0',
        dg_montant='640.00'))
    depot = app_test.get(f'/dg/{LOC}').get_data(as_text=True)

    for page, champ in ((avant, 'dg_loyers'), (depot, 'retenue_loyers')):
        balise = re.search(rf'<input[^>]*id="{champ}"[^>]*>', page, re.S).group(0)
        assert 'aria-describedby="aide_retenue_loyers"' in balise
        aide = re.search(r'id="aide_retenue_loyers"[^>]*>(.*?)</div>', page, re.S).group(1)
        assert re.sub(r'\s+', ' ', html.unescape(aide)).strip() == AIDE

@pytest.mark.parametrize('case, paye, regul, alerte', [
    ('387.45', 61000, 38745, None),
    ('128.00', 61000, None, MSG_RETENUE_PROVISION),
    ('610.00', 61000, None, "La retenue dépasse de 610,00 € ce qui reste dû : corrigez-la."),
], ids=['complement_couvert', 'provision_permise', 'vrai_exces'])
def test_l_alerte_compare_a_tout_ce_qui_reste_du(app_test, db_test, case, paye, regul, alerte):
    _partir(app_test, db_test, case, paye=paye, regul=regul)

    for adresse in (f'/dg/{LOC}', BILAN):
        texte = _lu(app_test, adresse)
        assert 'La retenue sur loyers (' not in texte
        if alerte:
            assert alerte in texte
        else:
            assert 'gardés de plus' not in texte and 'La retenue dépasse' not in texte

def test_l_ancien_motif_du_logiciel_est_encore_le_sien(app_test, db_test):
    _partir(app_test, db_test, '610.00', depot=61000, paye=0)
    ancien = _motif_affiche(app_test).replace('Loyers et charges dus', 'Loyers impayés')
    _enregistrer(app_test, '610.00', motif=ancien)
    _payer(db_test, 23000)

    _enregistrer(app_test, '380.00')

    assert re.sub(r'\s', ' ', _lire(db_test, MOTIF)[0]['motif_deductions']) == 'Loyers et charges dus : 380,00 €'

@pytest.mark.parametrize('paye, regul, propose', [
    (21000, 38745, '640.00'), (51000, -7500, '25.00'), (56000, -7500, '0.00'), (61000, 38745, '387.45'),
], ids=['borne_au_depot', 'trop_percu_deduit', 'jamais_sous_zero', 'regularisation_seule'])
def test_les_deux_formulaires_proposent_tout_ce_qui_reste_du(app_test, db_test, paye, regul, propose):
    _locataire(db_test, loyer=55000, charges=6000, depot=64000)
    generer_flux_mensuels('2026-10')
    _payer(db_test, paye)
    _regulariser(db_test, regul, 'A régulariser')
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2026-10-31'")

    sortie = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2026-10-31').get_data(as_text=True)
    depot = app_test.get(f'/dg/{LOC}').get_data(as_text=True)

    assert re.search(r'id="dg_loyers"[^>]*?value="([^"]*)"', sortie, re.S).group(1) == propose
    assert re.search(r'id="retenue_loyers"[^>]*?value="([^"]*)"', depot, re.S).group(1) == (propose if propose != '0.00' else '')
    assert _lire(db_test, "SELECT COUNT(*) AS n FROM restitutions_dg") == [{'n': 0}]
    if propose != '0.00':
        motif = re.sub(r'\s', ' ', _motif_affiche(app_test))
        assert motif.startswith(f"Loyers et charges dus : {propose.replace('.', ',')} € (dont régularisation des charges de 2026 : ")

def test_sans_depot_l_ecran_de_sortie_dit_quand_meme_ce_que_le_locataire_doit(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=55000, charges=6000, depot=0)
    _executer(db_test, "UPDATE locataires SET date_expiration_bail='2026-10-31'")
    generer_flux_mensuels('2026-10')
    _regulariser(db_test, 38745, 'Régularisé')

    page = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2026-10-31').get_data(as_text=True)

    assert re.search(r'id="dg_loyers"[^>]*?value="([^"]*)"', page, re.S).group(1) == '0.00'
    assert 'Dette locataire : 610,00 €' in _plat(page)
    assert 'Solde final avec ces montants : Le locataire doit au bailleur 997,45 €' in _plat(page)

def test_un_du_au_dessus_du_depot_avec_un_trop_percu_propose_le_depot_partout(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, loyer=55000, charges=6000, depot=64000)
    _executer(db_test, "UPDATE locataires SET solde_ouverture=39000, date_expiration_bail='2026-10-31'")
    generer_flux_mensuels('2026-10')
    _regulariser(db_test, -7500, 'Régularisé')

    sortie = app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2026-10-31').get_data(as_text=True)
    depot = app_test.get(f'/dg/{LOC}').get_data(as_text=True)

    assert re.search(r'id="dg_loyers"[^>]*?value="([^"]*)"', sortie, re.S).group(1) == '640.00'
    assert re.search(r'id="retenue_loyers"[^>]*?value="([^"]*)"', depot, re.S).group(1) == '640.00'
    assert re.search(r'Loyers et charges dus\s*- 640,00', re.sub(r'[\xa0\u202f]', ' ', _lu(app_test, BILAN)))
    assert _solde_final() == -28500

@pytest.mark.parametrize('case, regul, statut, sort', [
    ('0', 38745, 'Régularisé', False), ('0', 38745, 'A régulariser', True),
    ('128.00', -7500, 'A régulariser', True), ('128.00', 10000, 'A régulariser', True),
], ids=['trop_petite_arretee', 'trop_petite_pas_arretee', 'provision_puis_trop_percu', 'provision_puis_complement'])
def test_une_regularisation_pas_arretee_ne_bloque_jamais_la_lettre(app_test, db_test, moteur_pdf, case, regul,  # noqa: F811
                                                                   statut, sort):
    _partir(app_test, db_test, case, regul=regul, statut=statut)
    if case == '128.00':
        _enregistrer(app_test, case, motif=PHRASE, depot='640.00')

    assert _etat(app_test, moteur_pdf) == (sort, not sort)
    if not sort:
        assert ('Loyers et charges restant dus : 387,45 € (dont régularisation : 387,45 €).') in _lu(app_test, BILAN)

QUESTION = ("Le logiciel compte déjà la régularisation des charges de 2026 (387,45 €). Si elle est dans « Autres retenues », "
            "mettez-la dans « Loyers et charges dus ».")

def _saisir(app_test, loyers, autres, coche=False):
    reponse = app_test.post(f'/dg/{LOC}', data={
        'montant_dg': '640.00', 'retenue_loyers': loyers, 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': autres, 'motif_deductions': '', 'statut': 'En cours', 'date_remise_cles': '2026-10-31',
        'date_restitution': '2026-11-20', **({'autre_somme': '1'} if coche else {})})
    return _plat(reponse.get_data(as_text=True))

def _lignes(db_test):
    return _lire(db_test, "SELECT retenue_loyers, retenue_autres, montant_restitue, regularisation_dite_a_part"
                          " FROM restitutions_dg ORDER BY rowid")

def _solde_final():
    from db.operations import calculer_solde_tout_compte
    return calculer_solde_tout_compte(LOC, '2026-10-31')['synthese']['solde_final']

def test_la_meme_somme_dans_autres_retenues_pose_la_question_et_n_ecrit_rien(app_test, db_test):
    _partir(app_test, db_test, '0', regul=38745, statut='Régularisé')
    avant = _lignes(db_test)

    page = _saisir(app_test, '0', '387.45')

    assert QUESTION in page and "Ces « Autres retenues » sont une autre somme." in page
    assert _lignes(db_test) == avant

    _saisir(app_test, '0', '387.45', coche=True)
    ecrite = {'retenue_loyers': 0, 'retenue_autres': 38745, 'montant_restitue': 25255, 'regularisation_dite_a_part': 38745}
    assert _lignes(db_test)[-1] == ecrite
    assert _solde_final() == -13490

    assert QUESTION not in _saisir(app_test, '0', '387.45')
    assert _lignes(db_test)[-1] == ecrite

def test_les_deux_sommes_distinctes_ne_posent_aucune_question(app_test, db_test):
    _partir(app_test, db_test, '0', regul=38745, statut='Régularisé')

    assert QUESTION not in _saisir(app_test, '387.45', '35.00')

    assert _lignes(db_test)[-1] == {'retenue_loyers': 38745, 'retenue_autres': 3500, 'montant_restitue': 21755,
                                    'regularisation_dite_a_part': None}
    assert _solde_final() == 21755

def test_la_place_prise_par_les_autres_retenues_ne_pose_aucune_question(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, '0', regul=38745, statut='Régularisé')

    assert QUESTION not in _saisir(app_test, '340.00', '300.00')

    assert _lignes(db_test)[-1] == {'retenue_loyers': 34000, 'retenue_autres': 30000, 'montant_restitue': 0,
                                    'regularisation_dite_a_part': None}
    assert _solde_final() == -4745

def test_a_la_sortie_la_question_bloque_l_envoi(app_test, db_test):
    _locataire(db_test, loyer=55000, charges=6000, depot=64000)
    generer_flux_mensuels('2026-10')
    _payer(db_test, 61000)
    _regulariser(db_test, 38745, 'Régularisé')
    envoi = dict(date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers='0',
                 retenue_proposee='0', dg_autres='387.45', dg_montant='640.00')

    page = _plat(app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**envoi)).get_data(as_text=True))

    assert QUESTION in page and _lignes(db_test) == []
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**envoi, autre_somme='1'))
    assert [ligne['regularisation_dite_a_part'] for ligne in _lignes(db_test)] == [38745]

def test_au_bilan_la_question_refuse_le_pdf_jusqu_a_la_reponse(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, '0')
    _saisir(app_test, '0', '387.45')
    _regulariser(db_test, 38745, 'Régularisé')

    bilan = _lu(app_test, BILAN)
    assert QUESTION in bilan and 'Corriger la restitution' in bilan and "C'est une autre somme" in bilan
    assert app_test.get(f'{BILAN}/pdf').status_code == 302 and app_test.get(LETTRE).status_code == 200

    montants = _lignes(db_test)[-1]
    assert app_test.post(f'/dg/{LOC}/autre-somme').status_code == 302
    assert _lignes(db_test)[-1] == {**montants, 'regularisation_dite_a_part': 38745}
    assert QUESTION not in _lu(app_test, BILAN) and app_test.get(f'{BILAN}/pdf').status_code == 200

    _executer(db_test, "UPDATE regularisations_charges SET ecart = 40000, charges_reelles = 46000")
    assert 'Le logiciel compte déjà la régularisation' in _lu(app_test, BILAN)

def test_la_colonne_arrive_dans_une_base_ancienne_et_survit_aux_reconstructions(db_test, app_test):
    import sqlite3

    from db.schema import init_db

    def colonnes():
        conn = sqlite3.connect(db_test)
        try:
            return [c[1] for c in conn.execute("PRAGMA table_info(restitutions_dg)")]
        finally:
            conn.close()

    _locataire(db_test)
    _executer(db_test, "ALTER TABLE restitutions_dg DROP COLUMN regularisation_dite_a_part")
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire) VALUES ('ancienne', ?)", (LOC,))
    valeur = "SELECT regularisation_dite_a_part FROM restitutions_dg"

    for _ in range(2):
        with app_test.application.app_context():
            init_db()
        assert 'regularisation_dite_a_part' in colonnes()
        assert _lire(db_test, valeur) == [{'regularisation_dite_a_part': None}]

    _executer(db_test, "UPDATE restitutions_dg SET regularisation_dite_a_part = 38745")
    _executer(db_test, "ALTER TABLE restitutions_dg RENAME TO restitutions_copie")
    _executer(db_test, "CREATE TABLE restitutions_dg AS SELECT * FROM restitutions_copie")
    with app_test.application.app_context():
        init_db()
    assert _lire(db_test, valeur) == [{'regularisation_dite_a_part': 38745}]

PROVISION = "gardés en provision sur le dépôt, en attendant la régularisation des charges."

def _calcul():
    from db.operations import calculer_solde_tout_compte
    stc = calculer_solde_tout_compte(LOC, '2026-10-31')
    return stc['synthese']['solde_final'], stc['retenues_dg']['provision_gardee']

def _documents_du_solde(app_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    assert app_test.get(f'{BILAN}/pdf').status_code == 200
    return (_lu(app_test, BILAN), _lu(app_test, f'/locataires/{LOC}/sortie?date_sortie=2026-10-31'), _plat(moteur_pdf[-1]))

@pytest.mark.parametrize('case, depot, paye, regul, statut, bail, sort, en_cours, restitue, provision', [
    ('120.00', 61000, 85129, None, None, None, True, 73129, 24129, 12000),
    ('128.00', 64000, 61000, None, None, None, True, 51200, 0, 12800),
    ('178.00', 64000, 56000, None, None, None, True, 46200, 0, 12800),
    ('128.00', 64000, 61000, 10000, 'A régulariser', None, True, 51200, 0, 2800),
    ('128.00', 64000, 61000, -7500, 'A régulariser', None, True, 58700, 7500, 12800),
    ('128.00', 64000, 61000, 10000, 'Régularisé', None, False, 54000, 2800, 0),
    ('128.00', 64000, 61000, -7500, 'Régularisé', None, False, 71500, 20300, 0),
    ('387.45', 64000, 61000, 38745, 'Régularisé', None, True, 25255, 0, 0),
    ('128.01', 64000, 61000, None, None, None, False, 51200, 1, 12800),
    ('128.00', 64000, 61000, None, None, 'Commercial 3-6-9', False, 64000, 12800, 0),
], ids=['trop_verse', 'provision', 'provision_et_loyers_dus', 'complement_a_venir', 'trop_percu_a_venir',
        'complement_arrete', 'trop_percu_arrete', 'regularisation_gardee', 'au_dessus_de_20', 'commercial'])
def test_la_somme_gardee_compte_une_fois(app_test, db_test, moteur_pdf, case, depot, paye, regul, statut,  # noqa: F811
                                         bail, sort, en_cours, restitue, provision):
    _partir(app_test, db_test, case, depot=depot, paye=paye, regul=regul, statut=statut, regime=bail)
    if case != '387.45':
        _enregistrer(app_test, case, motif=PHRASE, depot=f'{depot / 100:.2f}')

    assert _calcul() == (en_cours, provision)
    assert (app_test.get(LETTRE).status_code == 200) is sort
    for texte in _documents_du_solde(app_test, moteur_pdf):
        assert (PROVISION in texte) is bool(provision)
        if provision:
            assert f"{provision / 100:.2f}".replace('.', ',') + " € " + PROVISION in texte

    _executer(db_test, "UPDATE restitutions_dg SET statut = 'Restitué'")
    assert _calcul() == (restitue, provision)

def test_la_provision_disparait_quand_la_regularisation_est_arretee(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, '128.00')
    _enregistrer(app_test, '128.00', motif=PHRASE, depot='640.00')
    assert _calcul() == (51200, 12800)

    _regulariser(db_test, 10000, 'Régularisé')
    _executer(db_test, "UPDATE restitutions_dg SET statut = 'Restitué'")

    assert _calcul() == (2800, 0)
    assert all(PROVISION not in texte for texte in _documents_du_solde(app_test, moteur_pdf))

@pytest.mark.parametrize('regul, reste, dit', [(7699, 8301, '83,01 €'), (-7500, 23500, '235,00 €')],
                         ids=['complement', 'trop_percu'])
def test_depot_deja_vire_puis_regularisation_arretee_le_reste_sort_sans_majoration(app_test, db_test, moteur_pdf,  # noqa: F811
                                                                                   regul, reste, dit):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    _partir(app_test, db_test, '160.00', depot=80000)
    _enregistrer(app_test, '160.00', motif=PHRASE, statut='Restitué', depot='800.00')
    assert _calcul() == (0, 16000)

    _regulariser(db_test, regul, 'Régularisé')

    assert _calcul() == (reste, 0)
    assert calculer_solde_tout_compte(LOC, '2026-10-31')['synthese']['penalite_retard_dg'] == 0
    assert _etat(app_test, moteur_pdf) == (True, False)
    for texte in _documents_du_solde(app_test, moteur_pdf):
        assert f'Le bailleur doit au locataire {dit}' in texte
    lettre = _lu(app_test, LETTRE)
    assert '640,00 €' in lettre and 'Majoration légale' not in lettre

def test_aucune_provision_tant_qu_il_manque_un_loyer(app_test, db_test):
    _partir(app_test, db_test, '128.00')
    _enregistrer(app_test, '128.00', motif=PHRASE, depot='640.00')
    assert _calcul()[1] == 12800
    _executer(db_test, "UPDATE flux_financiers SET mois_facturation = '2026-09'")

    assert _calcul()[1] == 0
    assert PROVISION not in _lu(app_test, BILAN)

ATTENTE = "Solde en attente de votre réponse sur les « Autres retenues »"
TOTAUX = ('Le bailleur doit au locataire', 'Le locataire doit au bailleur', 'Compte soldé')

def _question_ouverte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, '0')
    _saisir(app_test, '0', '387.45')
    _regulariser(db_test, 38745, 'Régularisé')

def test_question_ouverte_aucun_total_nulle_part(app_test, db_test):
    from db.operations import calculer_solde_tout_compte

    _question_ouverte(app_test, db_test)

    synthese = calculer_solde_tout_compte(LOC, '2026-10-31')['synthese']
    assert (synthese['solde_final'], synthese['sens'], _plat(synthese['diagnostic'])) == (None, 'a_verifier', QUESTION)
    bilan = _lu(app_test, BILAN)
    assert ATTENTE in bilan and bilan.count(QUESTION) == 1
    assert 'href="#question_regularisation"' in app_test.get(BILAN).get_data(as_text=True)
    for texte in (bilan, _lu(app_test, f'/locataires/{LOC}/sortie?date_sortie=2026-10-31')):
        assert not any(total in texte for total in TOTAUX) and '134,90' not in texte

def test_apres_autre_somme_les_totaux_reviennent(app_test, db_test):
    _question_ouverte(app_test, db_test)

    app_test.post(f'/dg/{LOC}/autre-somme')

    assert _solde_final() == -13490
    assert 'Le locataire doit au bailleur 134,90 €' in _lu(app_test, BILAN)
    _executer(db_test, "UPDATE restitutions_dg SET statut = 'Restitué'")
    assert _solde_final() == -38745

def test_apres_deplacement_dans_la_premiere_case(app_test, db_test):
    _question_ouverte(app_test, db_test)

    _saisir(app_test, '387.45', '0')

    assert _solde_final() == 25255
    _executer(db_test, "UPDATE restitutions_dg SET statut = 'Restitué'")
    assert _solde_final() == 0
