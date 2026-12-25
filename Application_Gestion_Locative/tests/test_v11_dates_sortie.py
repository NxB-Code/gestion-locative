"""Documentation retirée de la version publique."""
import pytest

from db.dates_sortie import LOGEMENT_DEJA_VU, RIEN_A_CORRIGER, logement_du_depart, refus_des_dates
from db.fin_loyer import dernier_jour_du
from tests.ir4_outils import fiche_poster
from tests.test_arborescence_modifications_g import Formulaires
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _lire, _locataire, _solde, _sortir, _texte
from tests.test_preavis_fige import PARTI, _parti
from tests.test_preavis_solde import _dit, pdf  # noqa: F401  (pdf : fixture)

DEPART = '2027-04-30'
JUSTES = {'date_entree_bail': '2024-09-01', 'date_expiration_bail': '2027-08-31', 'date_conge_locataire': '2027-03-15',
          'date_conge_bailleur': '2027-02-20'}
FICHE = 'SELECT date_entree_bail, date_expiration_bail, date_conge_locataire, date_conge_bailleur FROM locataires'
JOURNAL = "SELECT description, detail_avant, detail_apres FROM journal_audit WHERE description LIKE '% corrig%'"
BILAN = f'/locataires/{LOC}/sortie/bilan'

def _loyers(db_test, *mois):
    for m, loyer, charges in mois:
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                           " total_appele, total_encaisse_reel, date_encaissement) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (m, m, LOC, loyer, charges, loyer + charges, loyer + charges, f'{m}-05'))

def _decalee(db_test, entree='2027-09-01', fin='2030-08-31', conge_bailleur='2027-02-20', juin=True):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree=entree, fin=fin, loyer=64000, charges=9000, depot=64000, conge='2027-03-15')
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur = ?", (conge_bailleur,))
    _loyers(db_test, ('2027-04', 64000, 9000), *([('2027-05', 64000, 9000), ('2027-06', 32000, 4500)] if juin else []))

def _deja_sorti(db_test, depart=DEPART):
    """Documentation retirée de la version publique."""
    entree = _lire(db_test, FICHE)[0]['date_entree_bail']
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Sorti'")
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) VALUES ('bien_s', ?, ?, ?)",
              (LOC, entree, depart))
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles, montant_dg, statut)"
                       " VALUES ('R1', ?, ?, 64000, 'En cours')", (LOC, depart))

def _envoi(**champs):
    return _envoi_du_10_mai(**{'date_sortie': DEPART, 'date_proposee': DEPART, 'remise_cles': DEPART, 'dg_loyers': '0',
                               'retenue_proposee': '0', 'dg_montant': '640.00', **champs})

def test_en_place_la_sortie_est_refusee_puis_juste_une_fois_la_fiche_corrigee(app_test, db_test, pdf):  # noqa: F811
    _decalee(db_test)
    raison = "Le départ (30/04/2027) est avant la date d'entrée (01/09/2027). Aucun solde n'est calculé. Corrigez la date fausse sur la fiche"
    page = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={DEPART}'))
    assert raison in page and 'vérifiez aussi la fin du bail (31/08/2030)' in page and 'Ouvrir la fiche du locataire' in page
    assert 'Le bailleur doit' not in page and "Loyer dû jusqu'au" not in page and 'Corriger ces dates' not in page
    refus = _texte(app_test.post(f'/locataires/{LOC}/sortie', data=_envoi()))
    assert 'Sortie non enregistrée : les dates se contredisent.' in refus and raison in refus
    assert _lire(db_test, "SELECT statut_locataire s FROM locataires") == [{'s': 'Actif'}]
    assert not _lire(db_test, "SELECT 1 FROM historique_occupation") and not _lire(db_test, "SELECT 1 FROM restitutions_dg")

    _executer(db_test, "UPDATE locataires SET date_entree_bail = '2024-09-01', date_expiration_bail = '2027-08-31'")
    ecran = _dit(_texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie={DEPART}')))
    assert ecran[0] == ('Le bailleur doit au locataire', '1 735,00 €')
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi())
    assert _lire(db_test, "SELECT statut_locataire s FROM locataires") == [{'s': 'Sorti'}]
    assert _dit(_texte(app_test.get(BILAN))) == ecran == _dit(pdf())

def test_deja_sorti_le_bilan_corrige_ses_dates_et_rend_le_bon_solde(app_test, db_test, pdf):  # noqa: F811
    from db.operations import date_depart_fiscale
    _decalee(db_test)
    _deja_sorti(db_test)
    assert (_solde(DEPART)['synthese']['solde_final'], date_depart_fiscale(LOC)) == (64000, '2030-08-31')
    for adresse in (BILAN, f'/locataires/{LOC}/sortie'):
        reponse = app_test.get(adresse)
        page, brut = _texte(reponse), reponse.get_data(as_text=True)
        assert "Le départ (30/04/2027) est avant la date d'entrée (01/09/2027)." in page and 'Corrigez la date fausse ci-dessous' in page
        assert 'Le bailleur doit' not in page and "Loyer dû jusqu'au" not in page
        for champ, valeur in dict(JUSTES, date_entree_bail='2027-09-01', date_expiration_bail='2030-08-31').items():
            assert f'name="{champ}" value="{valeur}"' in brut, champ
    assert '/sortie/bilan/pdf' not in app_test.get(BILAN).get_data(as_text=True)
    refus = app_test.get(f'{BILAN}/pdf')
    assert refus.status_code == 302 and refus.headers['Location'].endswith(BILAN)
    assert 'PDF du solde refusé : les dates de la fiche se contredisent.' in _texte(app_test.get(BILAN))

    assert app_test.post(f'/locataires/{LOC}/sortie/dates', data=JUSTES).headers['Location'].endswith(BILAN)
    assert _lire(db_test, FICHE) == [JUSTES]
    assert _lire(db_test, "SELECT date_debut, date_fin FROM historique_occupation") == [{'date_debut': '2024-09-01', 'date_fin': DEPART}]
    trace, = _lire(db_test, JOURNAL)
    assert trace['description'] == ("Dates corrigées après la sortie : Date d'entrée 01/09/2027 → 01/09/2024, "
                                    'Fin du bail 31/08/2030 → 31/08/2027')
    page = _texte(app_test.get(BILAN))
    assert 'Dates corrigées. Le solde est recalculé' in page and 'Dates à corriger' not in page
    assert _dit(page)[0] == ('Le bailleur doit au locataire', '1 735,00 €') and _dit(page) == _dit(pdf())
    assert date_depart_fiscale(LOC) == DEPART

def test_entree_tapee_entre_le_conge_et_le_depart_les_loyers_du_preavis_reviennent(app_test, db_test):
    """Documentation retirée de la version publique."""
    _decalee(db_test, entree='2027-04-01', fin='2030-03-31', conge_bailleur='', juin=False)
    _deja_sorti(db_test)
    assert dernier_jour_du(LOC)['date'] == DEPART and _solde(DEPART)['mois_manquants']['manquants'] == []
    page = _texte(app_test.get(BILAN))
    assert ("Le congé du locataire (15/03/2027) est avant la date d'entrée (01/04/2027), et aucun séjour précédent n'est enregistré."
            in page) and "Si ce congé date d'un séjour précédent, effacez-le." in page
    app_test.post(f'/locataires/{LOC}/sortie/dates', data={'date_entree_bail': '2024-04-01', 'date_expiration_bail': '2030-03-31',
                                                           'date_conge_locataire': '2027-03-15', 'date_conge_bailleur': ''})
    assert dernier_jour_du(LOC)['date'] == '2027-06-15'
    assert [(m['mois'], m['loyer'], m['charges']) for m in _solde(DEPART)['mois_manquants']['manquants']] == [
        ('2027-05', 64000, 9000), ('2027-06', 32000, 4500)]

def test_conge_d_un_ancien_sejour_jamais_enregistre_il_s_efface(app_test, db_test):
    _decalee(db_test, entree='2027-04-01', fin='2030-03-31', conge_bailleur='')
    _deja_sorti(db_test)
    app_test.post(f'/locataires/{LOC}/sortie/dates', data={'date_entree_bail': '2027-04-01', 'date_expiration_bail': '2030-03-31'})
    assert _lire(db_test, FICHE)[0]['date_conge_locataire'] == '' and refus_des_dates(LOC) == ''
    assert _lire(db_test, JOURNAL)[0]['description'] == 'Dates corrigées après la sortie : Congé du locataire 15/03/2027 → vide'

def test_depart_faux_la_sortie_se_refait_a_la_bonne_date(app_test, db_test):
    """Documentation retirée de la version publique."""
    _decalee(db_test, entree='2026-09-01', fin='2029-08-31')
    _deja_sorti(db_test, depart='2026-04-30')
    page = app_test.get(BILAN).get_data(as_text=True)
    assert 'Corriger la date de sortie' in page and f'href="/locataires/{LOC}/sortie"' in page
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi())
    assert _lire(db_test, "SELECT date_debut, date_fin FROM historique_occupation") == [{'date_debut': '2026-09-01', 'date_fin': DEPART}]
    assert refus_des_dates(LOC) == '' and 'Dates à corriger' not in _texte(app_test.get(BILAN))

def test_fin_de_bail_ecrite_par_la_sortie_elle_n_est_pas_jugee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _decalee(db_test, fin=DEPART, conge_bailleur='')
    _executer(db_test, "UPDATE locataires SET fin_bail_a_la_sortie = ?", (DEPART,))
    _deja_sorti(db_test)
    app_test.post(f'/locataires/{LOC}/sortie/dates', data=dict(JUSTES, date_entree_bail='2026-09-01', date_expiration_bail=DEPART,
                                                                     date_conge_bailleur=''))
    assert _lire(db_test, FICHE)[0]['date_entree_bail'] == '2026-09-01' and dernier_jour_du(LOC)['date'] == '2027-06-15'

@pytest.mark.parametrize('champs, phrase', [
    ({'date_entree_bail': '2027-05-01'}, "Le départ (30/04/2027) est avant la date d'entrée (01/05/2027). Rien n'a été changé."),
    ({'date_entree_bail': '2027-03-01'}, "Le congé du bailleur (20/02/2027) est avant la date d'entrée (01/03/2027)"),
    ({'date_entree_bail': ''}, "Indiquez la date d'entrée. Rien n'a été changé."),
    ({'date_entree_bail': '2024-13-01'}, "Date d'entrée : date illisible. Rien n'a été changé."),
    ({'date_expiration_bail': '31/08/2027'}, "Fin du bail : date illisible. Rien n'a été changé."),
    ({'date_expiration_bail': '2024-09-01'}, "La fin du bail doit être après la date d'entrée. Rien n'a été changé."),
    ({'date_expiration_bail': '2025-08-31'}, 'la durée minimale du bail est de 3 ans'),
], ids=['encore_apres_le_depart', 'encore_apres_un_conge', 'entree_vide', 'entree_illisible', 'fin_illisible', 'fin_avant', 'bail_trop_court'])
def test_une_correction_encore_fausse_n_ecrit_rien(app_test, db_test, champs, phrase):
    _decalee(db_test)
    _deja_sorti(db_test)
    avant = _lire(db_test, FICHE), _lire(db_test, "SELECT * FROM historique_occupation")
    app_test.post(f'/locataires/{LOC}/sortie/dates', data=dict(JUSTES, **champs))
    assert (_lire(db_test, FICHE), _lire(db_test, "SELECT * FROM historique_occupation")) == avant and not _lire(db_test, JOURNAL)
    page = _texte(app_test.get(BILAN))
    assert phrase in page and 'Dates à corriger' in page

@pytest.mark.parametrize('sorti', [False, True], ids=['en_place', 'sorti_sans_contradiction'])
def test_des_dates_qui_se_tiennent_ne_se_corrigent_pas_ici(app_test, db_test, sorti):
    """Documentation retirée de la version publique."""
    _decalee(db_test, **({'entree': '2024-09-01', 'fin': '2027-08-31'} if sorti else {}))
    if sorti:
        _deja_sorti(db_test)
    avant = _lire(db_test, FICHE)
    app_test.post(f'/locataires/{LOC}/sortie/dates', data=dict(JUSTES, date_entree_bail='2023-09-01'))
    assert _lire(db_test, FICHE) == avant and not _lire(db_test, JOURNAL)
    assert RIEN_A_CORRIGER in _texte(app_test.get('/locataires'))

def test_locataire_inconnu(app_test, db_test):
    assert [app_test.post(f'/locataires/absent/sortie/{geste}').status_code for geste in ('dates', 'logement')] == [404, 404]
    assert refus_des_dates('absent', DEPART) == '' and logement_du_depart('absent') is None

ANCIEN = ('2025-01-01', '2025-12-31')

@pytest.mark.parametrize('entree, conge, conge_bailleur, depart, ancien, refuse', [
    ('2024-09-01', '2027-03-15', '', DEPART, None, ''),
    ('2027-04-30', '', '', DEPART, None, ''),
    ('2027-05-01', '', '', DEPART, None, 'Le départ'),
    ('2027-03-15', '2027-03-15', '', DEPART, None, ''),
    ('2027-03-16', '2027-03-15', '', DEPART, None, 'Le congé du locataire'),
    ('2027-03-16', '', '2027-03-15', DEPART, None, 'Le congé du bailleur'),
    ('2027-01-01', '2025-10-01', '', DEPART, ANCIEN, ''),
    ('2027-01-01', '2025-12-31', '', DEPART, ANCIEN, ''),
    ('2027-01-01', '', '2025-10-01', DEPART, ANCIEN, ''),
    ('2027-01-01', '2026-01-01', '', DEPART, ANCIEN, 'Le congé du locataire'),
    ('2027-01-01', '2025-10-01', '', DEPART, ('2025-01-01', ''), 'Le congé du locataire'),
    ('2027-01-01', '2025-10-01', '', DEPART, ('2027-01-01', '2026-06-01'), 'Le congé du locataire'),
    ('2027-01-01', '2025-10-01', '', DEPART, ('2025-01-01', '2027-01-01'), ''),
    ('2027-01-01', '2025-10-01', '', DEPART, ('2025-01-01', '2027-01-02'), 'Le congé du locataire'),
    ('', '2027-03-15', '', DEPART, None, ''),
    ('01/09/2027', '2027-03-15', '', DEPART, None, ''),
    ('2027-09-01', '', '', '30/04/2027', None, ''),
    ('2027-09-01', '31/03/2027', '', '', None, ''),
])
def test_la_regle(db_test, entree, conge, conge_bailleur, depart, ancien, refuse):
    _locataire(db_test, entree=entree, conge=conge)
    _executer(db_test, "UPDATE locataires SET date_conge_bailleur = ?", (conge_bailleur,))
    if ancien:
        _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) VALUES ('bien_s', ?, ?, ?)", (LOC, *ancien))
    dit = refus_des_dates(LOC, depart)
    assert dit.startswith(refuse) if refuse else dit == ''

def test_revenu_apres_un_ancien_sejour_son_ancien_depart_n_est_pas_juge(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2027-01-01')
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) VALUES ('bien_s', ?, ?, ?)", (LOC, *ANCIEN))
    assert refus_des_dates(LOC) == ''

def _corriger_le_bien(app_test, **champs):
    """Documentation retirée de la version publique."""
    return fiche_poster(app_test, 'bien_s', adresse_code_postal='99200', adresse_ville='Bourg-Exemple', **champs)

def _garde(db_test):
    return _lire(db_test, "SELECT logement_au_depart g FROM locataires")[0]['g']

def _formulaire(app_test, champ_libre):
    """Documentation retirée de la version publique."""
    page = app_test.get(BILAN).get_data(as_text=True)
    formulaires = [f['data'] for f in Formulaires(page).forms if 'garde' in f['champs']]
    return formulaires[-1 if champ_libre else 0], len(formulaires)

def _ecrire(app_test, **champs):
    return app_test.post(f'/locataires/{LOC}/sortie/logement', data=champs)

def test_meuble_corrige_en_vide_apres_la_sortie(app_test, db_test, pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test, regime='Meublé')
    assert logement_du_depart(LOC) is None and 'Logement au départ' not in _texte(app_test.get(BILAN))
    _corriger_le_bien(app_test, regime_location='Vide')
    page = _texte(app_test.get(BILAN))
    assert ("Fictif Martin est parti de ce logement : son solde le compte toujours « Meublé », loyer dû jusqu'au 20/07/2027. Si vous venez de "
            'corriger une erreur de saisie, corrigez aussi son bilan de sortie.') in page
    phrase = ("Ce solde compte le logement comme il était au départ : « Meublé », loyer dû jusqu'au 20/07/2027. Sa fiche dit aujourd'hui « Vide » : "
              'ce serait le 10/09/2027.')
    assert phrase in page and phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie')) and phrase not in pdf()
    assert _solde(PARTI)['bilan_flux']['total_du'] == 58065 + 7742

    bouton, nombre = _formulaire(app_test, False)
    assert nombre == 2 and _ecrire(app_test, **bouton).headers['Location'].endswith(BILAN)
    assert (_garde(db_test), dernier_jour_du(LOC)['date'], _solde(PARTI)['bilan_flux']['total_du']) == ('Vide|Appartement|0', '2027-09-10', 238000)
    assert _lire(db_test, JOURNAL) == [{
        'description': 'Logement au départ corrigé : « Meublé », Appartement, hors zone tendue → « Vide », Appartement, hors zone tendue',
        'detail_avant': 'Meublé|Appartement|0 ; dernier jour dû=20/07/2027', 'detail_apres': 'Vide|Appartement|0 ; dernier jour dû=10/09/2027'}]
    page = _texte(app_test.get(BILAN))
    assert ("Logement au départ : « Vide », Appartement, hors zone tendue. Loyer dû jusqu'au 10/09/2027, au lieu du 20/07/2027. Comparez le solde "
            'à la restitution déjà enregistrée.') in page and 'Logement modifié' not in page

    _corriger_le_bien(app_test, regime_location='Meublé')
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Vide|Appartement|0', 238000)

def test_bouton_presse_a_tort_le_logement_du_depart_se_remet(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _corriger_le_bien(app_test, regime_location='Meublé')
    _ecrire(app_test, **_formulaire(app_test, False)[0])
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Meublé|Appartement|0', 58065 + 7742)
    choix, nombre = _formulaire(app_test, True)
    assert nombre == 1 and (choix['regime'], choix['type_lot'], choix['zone']) == ('Meublé', 'Appartement', '0')
    _ecrire(app_test, **dict(choix, regime='Vide'))
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Vide|Appartement|0', 238000) and len(_lire(db_test, JOURNAL)) == 2

def test_erreur_corrigee_puis_vrai_changement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test, regime='Meublé')
    _corriger_le_bien(app_test, regime_location='Vide')
    _corriger_le_bien(app_test, regime_location='Meublé')
    assert 'Logement modifié' not in _texte(app_test.get(BILAN))
    _ecrire(app_test, **dict(_formulaire(app_test, True)[0], regime='Vide'))
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Vide|Appartement|0', 238000)

def test_le_choix_dit_un_jour_inchange_et_un_motif_qui_ne_vaut_plus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE locataires SET motif_fin_loyer = 'un_mois'")
    _executer(db_test, "UPDATE biens SET regime_location = 'Meublé'")
    _ecrire(app_test, **_formulaire(app_test, True)[0] | {'regime': 'Meublé'})
    page = _texte(app_test.get(BILAN))
    assert ("Loyer dû jusqu'au 20/07/2027, comme avant. Le motif enregistré sur la fiche ne vaut pas pour ce logement : il ne compte pas."
            in page) and _garde(db_test) == 'Meublé|Appartement|0'

def test_logement_vraiment_change_sans_un_geste_rien_ne_bouge(app_test, db_test):
    _parti(app_test, db_test)
    _corriger_le_bien(app_test, regime_location='Meublé')
    for _ in range(2):
        app_test.get(BILAN)
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Vide|Appartement|0', 238000) and not _lire(db_test, JOURNAL)

VIDE = dict(garde='Meublé|Appartement|0', regime='Vide', type_lot='Appartement', zone='0')

@pytest.mark.parametrize('champs, phrase', [
    (dict(VIDE, garde='Vide|Appartement|0'), LOGEMENT_DEJA_VU),
    ({}, LOGEMENT_DEJA_VU),
    (dict(VIDE, regime=''), 'Choisissez le régime, le type et la zone du logement au jour du départ.'),
    (dict(VIDE, regime='Autre'), 'Choisissez le régime'),
    (dict(VIDE, type_lot='Autre'), 'Choisissez le régime'),
    (dict(VIDE, type_lot=''), 'Choisissez le régime'),
    (dict(VIDE, zone=''), 'Choisissez le régime'),
    (dict(VIDE, zone='2'), 'Choisissez le régime'),
    (dict(VIDE, regime='Meublé'), "Ce logement est déjà celui du solde : rien n'a été changé."),
], ids=['ecran_perime', 'rien', 'regime_vide', 'regime_inconnu', 'type_inconnu', 'type_vide', 'zone_vide', 'zone_inconnue', 'inchange'])
def test_un_choix_refuse_n_ecrit_rien(app_test, db_test, champs, phrase):
    _parti(app_test, db_test, regime='Meublé')
    _corriger_le_bien(app_test, regime_location='Vide')
    _ecrire(app_test, **champs)
    assert (_garde(db_test), _solde(PARTI)['bilan_flux']['total_du']) == ('Meublé|Appartement|0', 58065 + 7742)
    assert not _lire(db_test, JOURNAL) and phrase in _texte(app_test.get(BILAN))

def test_type_du_lot_jamais_renseigne_il_reste_permis(app_test, db_test):
    _parti(app_test, db_test, regime='Meublé')
    _executer(db_test, "UPDATE biens SET type_lot = ''")
    _executer(db_test, "UPDATE locataires SET logement_au_depart = 'Meublé||0'")
    page = app_test.get(BILAN).get_data(as_text=True)
    assert 'Non renseigné</option>' in page and '« Meublé », type non renseigné, hors zone tendue' in page
    _ecrire(app_test, garde='Meublé||0', regime='Vide', type_lot='', zone='1')
    assert _garde(db_test) == 'Vide||1'

@pytest.mark.parametrize('champs', [{'type_lot': 'Maison'}, {'surface_m2': '43'}], ids=['meme_preavis', 'autre_champ'])
def test_un_changement_sans_effet_sur_le_loyer_du_ne_dit_rien(app_test, db_test, champs):
    _parti(app_test, db_test)
    _corriger_le_bien(app_test, **champs)
    page = _texte(app_test.get(BILAN))
    assert 'est parti de ce logement' not in page and 'Logement modifié' not in page and not (logement_du_depart(LOC) or {}).get('alerte')

def test_zone_tendue_et_type_du_lot_nommes(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    _executer(db_test, "UPDATE biens SET zone_tendue = 1")
    lu = logement_du_depart(LOC)
    assert lu['alerte'] and (lu['garde'], lu['jour'], lu['fiche'], lu['jour_fiche']) == ('hors zone tendue', '10/09/2027', 'en zone tendue', '20/07/2027')
    _executer(db_test, "UPDATE biens SET zone_tendue = 0, type_lot = 'Parking'")
    lu = logement_du_depart(LOC)
    assert (lu['garde'], lu['fiche'], lu['jour_fiche']) == ('« Appartement »', '« Parking »', '20/07/2027')

def test_la_phrase_du_bien_ne_nomme_que_les_partis_non_archives(app_test, db_test):
    from db.dates_sortie import partis_au_logement_corrige
    _parti(app_test, db_test, regime='Meublé')
    _executer(db_test, "UPDATE biens SET regime_location = 'Vide'")
    assert [vu['nom'] for vu in partis_au_logement_corrige('bien_s')] == ['Fictif Martin'] and partis_au_logement_corrige('autre') == []
    _executer(db_test, "UPDATE locataires SET archive = 1")
    assert partis_au_logement_corrige('bien_s') == []

def test_le_choix_part_du_logement_du_depart_pas_de_la_fiche_d_aujourd_hui(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test, regime='Meublé')
    _corriger_le_bien(app_test, regime_location='Vide')
    choix, nombre = _formulaire(app_test, True)
    assert nombre == 2 and (choix['regime'], choix['type_lot'], choix['zone']) == ('Meublé', 'Appartement', '0')

def test_deja_parti_une_date_demandee_avant_l_entree_n_est_pas_un_depart(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test)
    page = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2023-12-01'))
    assert 'Dates à corriger' not in page and "est avant la date d'entrée" not in page
    assert 'Départ déjà enregistré au 20/07/2027 : les montants sont ceux de cette date.' in page

def test_la_fiche_du_bien_ne_repete_pas_la_phrase_si_le_logement_n_a_pas_change(app_test, db_test):
    """Documentation retirée de la version publique."""
    _parti(app_test, db_test, regime='Meublé')
    _corriger_le_bien(app_test, regime_location='Vide')
    assert 'est parti de ce logement' in _texte(app_test.get(BILAN))
    _corriger_le_bien(app_test, regime_location='Vide', surface_m2='43')
    page = _texte(app_test.get(BILAN))
    assert 'Bien mis à jour.' in page and 'est parti de ce logement' not in page and 'Logement modifié depuis le départ' in page

def test_dates_contradictoires_le_refus_passe_avant_l_avertissement(app_test, db_test):
    _parti(app_test, db_test, regime='Meublé')
    _executer(db_test, "UPDATE biens SET regime_location = 'Vide'")
    _executer(db_test, "UPDATE locataires SET date_entree_bail = '2028-01-01'")
    page = _texte(app_test.get(BILAN))
    assert logement_du_depart(LOC) is None and 'Dates à corriger' in page and 'Logement au départ' not in page
