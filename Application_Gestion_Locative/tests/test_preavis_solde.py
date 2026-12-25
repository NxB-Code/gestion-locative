"""Documentation retirée de la version publique."""
import html
import re

import pytest

from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire, _solde, _sortir, _texte
from tests.test_preavis_fige import _suivant

def _loyers(db_test, *mois):
    for m in mois:
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele,"
                           " charges_appelees, total_appele) VALUES (?, ?, ?, 90000, 12000, 102000)", (m, m, LOC))

@pytest.fixture
def pdf(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')

    def lire():
        assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200
        return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(rendus[-1])))
    return lire

SANS_FIN = [('Meublé', '2026-09-01', 1, '2027-03-05', 102000 + 14516 + 1935, 0),
            ('Vide', '2026-09-01', 0, '2027-05-05', 3 * 102000 + 14516 + 1935, 142451)]

def _sans_fin(db_test, regime, entree, tacite, fin=''):
    _locataire(db_test, entree=entree, fin=fin, tacite=tacite, conge='2027-02-05')
    _executer(db_test, "UPDATE biens SET regime_location = ?", (regime,))
    _loyers(db_test, '2027-02', '2027-03', '2027-04', '2027-05')

@pytest.mark.parametrize('regime, entree, tacite, jour, du, reste', SANS_FIN, ids=['meuble_d_un_an', 'vide_sans_reconduction'])
def test_fiche_sans_fin_de_bail_le_meme_solde_avant_et_apres_la_sortie(app_test, db_test, pdf, regime, entree, tacite, jour, du,
                                                                       reste):
    from db.fin_loyer import dernier_jour_du
    from db.loyers import dernier_jour_du_sorti, sommes_dues_suivies
    _sans_fin(db_test, regime, entree, tacite)
    assert (dernier_jour_du(LOC, '2027-02-10')['date'], _solde('2027-02-10')['bilan_flux']['total_du']) == (jour, du)
    _sortir(app_test, '2027-02-10')
    fiche, = _lire(db_test, "SELECT date_expiration_bail, fin_bail_a_la_sortie FROM locataires")
    assert fiche == {'date_expiration_bail': '2027-02-10', 'fin_bail_a_la_sortie': '2027-02-10'}
    assert (dernier_jour_du(LOC)['date'], _solde('2027-02-10')['bilan_flux']['total_du']) == (jour, du)
    relance = sommes_dues_suivies(LOC, dernier_mois_echu='2027-12')
    assert (dernier_jour_du_sorti(LOC).isoformat(), relance['total_avant_depot'], relance['total_du']) == (jour, du, reste)
    phrase = "Loyer dû jusqu'au {2}/{1}/{0} : fin du préavis".format(*jour.split('-'))
    assert phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan')) and phrase in pdf()

def test_un_vrai_terme_garde_sa_place(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.fin_loyer import dernier_jour_du
    _sans_fin(db_test, 'Vide', '2026-09-01', 0, fin='2027-02-10')
    _sortir(app_test, '2027-02-10')
    assert _lire(db_test, "SELECT fin_bail_a_la_sortie f FROM locataires") == [{'f': ''}]
    assert dernier_jour_du(LOC)['date'] == '2027-02-10'
    _executer(db_test, "UPDATE locataires SET date_expiration_bail = '2027-03-31'")
    assert dernier_jour_du(LOC)['date'] == '2027-03-31'

def test_sortie_corrigee_puis_locataire_revenu(app_test, db_test):
    from db.fin_loyer import dernier_jour_du
    _sans_fin(db_test, 'Meublé', '2026-09-01', 1)
    _sortir(app_test, '2027-02-10')
    _sortir(app_test, '2027-02-20')
    assert (dernier_jour_du(LOC)['date'], dernier_jour_du(LOC)['raison']) == ('2027-03-05', 'preavis')
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Actif'")
    assert _lire(db_test, "SELECT fin_bail_a_la_sortie f FROM locataires") == [{'f': ''}]

def _regularise(app_test, db_test, a_la_main=0):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-01-01', conge='2027-06-10')
    _loyers(db_test, '2027-07', '2027-08', '2027-09')
    _sortir(app_test, '2027-07-20')
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut,"
                       " charges_appelees_modifiee_manuellement, archive) VALUES (?, 2027, ?, 28000, 30400, 2400, 'A régulariser', ?, 0)",
              (f'REG-2027-{LOC}', LOC, a_la_main))

UN_MOIS = "UPDATE locataires SET motif_fin_loyer = 'un_mois'"

@pytest.mark.parametrize('geste, provisions, jour', [('un_mois', '77,42', '20/07/2027'), ('reloue', '178,06', '15/08/2027')])
def test_une_regularisation_d_une_autre_fin_est_a_refaire(app_test, db_test, pdf, geste, provisions, jour):
    _regularise(app_test, db_test)
    avant = _solde('2027-07-20')
    assert avant['regularisation']['montant_regul'] == 2400 and not avant['regularisation']['a_refaire']
    assert 'à refaire' not in pdf() and '24,00' in pdf()
    if geste == 'un_mois':
        _executer(db_test, UN_MOIS)
    else:
        _suivant(db_test)
    stc = _solde('2027-07-20')
    assert stc['regularisation']['montant_regul'] == 0
    assert stc['synthese']['solde_final'] == stc['retenues_dg']['dg_initial'] + stc['bilan_flux']['solde']
    phrase = (f"Régularisation à refaire : elle compte 280,00 € de provisions, les loyers en donnent {provisions} € jusqu'au {jour}. "
              "Son montant n'est pas compté dans ce solde.")
    texte = pdf()
    assert phrase in texte.replace('\xa0', ' ') and '304,00' not in texte
    for page in ('sortie/bilan', 'sortie'):
        reponse = app_test.get(f'/locataires/{LOC}/{page}')
        assert phrase in _texte(reponse).replace('\xa0', ' ') and f'/regularisation/ajouter?locataire={LOC}' in reponse.get_data(as_text=True)

def test_mois_notes_aucun_loyer_du_la_phrase_dit_le_meme_jour_que_la_regularisation(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    _regularise(app_test, db_test)
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0, total_appele = 0 WHERE mois_facturation > '2027-07'")
    assert "les loyers en donnent 120,00 € jusqu'au 31/07/2027." in pdf().replace('\xa0', ' ')

def test_la_regularisation_refaite_est_de_nouveau_comptee(app_test, db_test, pdf):
    _regularise(app_test, db_test)
    _executer(db_test, UN_MOIS)
    _executer(db_test, "UPDATE regularisations_charges SET charges_appelees = 7742, charges_reelles = 9000, ecart = 1258")
    assert _solde('2027-07-20')['regularisation']['montant_regul'] == 1258
    assert 'à refaire' not in pdf() and '12,58' in pdf()

def test_provisions_saisies_a_la_main_l_ecran_demande_de_verifier(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    _regularise(app_test, db_test, a_la_main=1)
    _executer(db_test, UN_MOIS)
    assert _solde('2027-07-20')['regularisation']['montant_regul'] == 2400
    phrase = "vérifiez qu'elles vont jusqu'au 20/07/2027, dernier jour dû."
    assert phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan')) and 'vérifiez' not in pdf()

def test_un_locataire_en_place_ne_change_en_rien(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import calcul_charges_appelees, calculer_charges_reelles, calculer_prorata_temporis, dernier_jour_du_sorti
    _locataire(db_test, entree='2024-01-01', conge='2027-06-10')
    _depense(db_test)
    _loyers(db_test, '2027-07', '2027-08', '2027-09')
    _ecrire_regul(db_test, 36000, 120000)
    avant = _lire(db_test, "SELECT * FROM regularisations_charges"), _lire(db_test, "SELECT * FROM flux_financiers")
    assert app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-07-20').status_code == 200
    assert (_lire(db_test, "SELECT * FROM regularisations_charges"), _lire(db_test, "SELECT * FROM flux_financiers")) == avant
    assert (calcul_charges_appelees(LOC, 2027), calculer_charges_reelles(LOC, 2027)['total']) == (36000, 120000)
    assert (calculer_prorata_temporis(LOC, 2027), dernier_jour_du_sorti(LOC)) == (1.0, None)

def test_preavis_a_cheval_sur_deux_annees_la_phrase_s_arrete_au_31_decembre(app_test, db_test):
    _locataire(db_test, entree='2024-01-01', conge='2027-11-20')
    _loyers(db_test, '2027-12', '2028-01', '2028-02')
    _sortir(app_test, '2027-12-10')
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut, archive)"
                       " VALUES ('R', 2027, ?, 10000, 13000, 3000, 'A régulariser', 0)", (LOC,))
    phrase = _solde('2027-12-10')['regularisation']['a_refaire'].replace('\xa0', ' ')
    assert "elle compte 100,00 € de provisions, les loyers en donnent 120,00 € jusqu'au 31/12/2027." in phrase

def _depense(db_test, montant=120000, ident='D1'):
    _executer(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, recuperable, archive)"
                       " VALUES (?, '2027-03-01', 'Entretien', 'Charge fictive', ?, 'soc_s', 'bien_s', 1, 0)", (ident, montant))

def _ecrire_regul(db_test, provisions, charges, a_la_main=0, statut='A régulariser', envoi=''):
    _executer(db_test, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, statut,"
                       " date_envoi_decompte, charges_appelees_modifiee_manuellement, archive) VALUES (?, 2027, ?, ?, ?, ?, ?, ?, ?, 0)",
              (f'REG-2027-{LOC}', LOC, provisions, charges, charges - provisions, statut, envoi, a_la_main))

def _partant(db_test, depense=True, **regul):
    _locataire(db_test, entree='2024-01-01', conge='2027-06-10')
    _loyers(db_test, '2027-07', '2027-08', '2027-09')
    if depense:
        _depense(db_test)
    if regul:
        _ecrire_regul(db_test, **regul)

def _euros(centimes):
    return f'{centimes / 100:,.2f} €'.replace(',', ' ').replace('.', ',')

def _dit(texte):
    """Documentation retirée de la version publique."""
    texte = re.sub(r'\s+', ' ', texte.replace('\u202f', ' ').replace('\xa0', ' '))
    final = re.findall(r'(Le (?:bailleur|locataire) doit au (?:locataire|bailleur)) ([\d ]+,\d\d €)', texte)
    refaire = re.findall(r'Régularisation à refaire : .*? dans ce solde\.', texte)
    return final[-1], refaire

JUSTE = dict(provisions=28000, charges=83184)
CAS = {
    'faite_avant_le_depart': (dict(provisions=36000, charges=120000), True, 0, 'elle compte 360,00 € de provisions, les loyers en donnent '
                              "280,00 € ; 1 200,00 € de charges, leur détail en donne 831,84 € jusqu'au 10/09/2027."),
    'saisie_a_la_main': (dict(provisions=30000, charges=40000, a_la_main=1), False, 10000, ''),
    'aucune': ({}, True, 0, ''),
    'faite_pour_la_bonne_fin': (JUSTE, True, 55184, ''),
}

@pytest.mark.parametrize('regul, depense, compte, phrase', CAS.values(), ids=list(CAS))
def test_ecran_de_sortie_bilan_et_pdf_disent_la_meme_somme(app_test, db_test, pdf, regul, depense, compte, phrase):
    _partant(db_test, depense, **regul)
    du = 2 * 102000 + 30000 + 4000
    page = _texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-07-20'))
    ecran, avant = _dit(page), _solde('2027-07-20')
    confirmer = "Confirmez d'abord la sortie, puis enregistrez de nouveau la régularisation."
    assert (confirmer in page) == bool(phrase)
    assert (avant['regularisation']['montant_regul'], avant['synthese']['solde_final']) == (compte, 180000 - du - compte)
    _sortir(app_test, '2027-07-20')
    assert _solde('2027-07-20')['regularisation'] == avant['regularisation']
    bilan = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    assert _dit(bilan) == ecran == _dit(pdf())
    assert confirmer not in bilan and ('Ouvrir la régularisation' in bilan) == bool(phrase)
    assert ecran[0] == ('Le locataire doit au bailleur', _euros(du + compte - 180000))
    assert (phrase in ecran[1][0]) if phrase else not ecran[1]

def test_parti_puis_revenu_son_sejour_en_cours_compte_avant_la_confirmation(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    from datetime import date
    from db.loyers import calculer_prorata_temporis
    from db.operations import date_sortie_proposee
    _partant(db_test, **JUSTE)
    _executer(db_test, "UPDATE locataires SET date_entree_bail = '2027-01-01'")
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2025-01-01', '2025-12-31')", (LOC,))
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles, montant_dg, retenue_degradations, statut)"
                       " VALUES ('ANCIEN', ?, '2025-12-31', 50000, 20000, 'Restitué')", (LOC,))
    assert (calculer_prorata_temporis(LOC, 2027, date(2027, 9, 10)), calculer_prorata_temporis(LOC, 2027)) == (0.6932, 1.0)
    avant = _solde('2027-07-20')['regularisation']
    assert (avant['montant_regul'], avant['a_refaire']) == (55184, '')
    assert date_sortie_proposee(LOC) == '2027-09-10'
    ecran = _dit(_texte(app_test.get(f'/locataires/{LOC}/sortie?date_sortie=2027-07-20')))
    assert ecran[0] == ('Le locataire doit au bailleur', '1 131,84 €')
    _sortir(app_test, '2027-07-20')
    assert _dit(_texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))) == ecran == _dit(pdf())
    assert _solde('2027-07-20')['regularisation'] == avant and calculer_prorata_temporis(LOC, 2027) == 0.6932

    apres = _solde('2026-01-01')
    assert (date_sortie_proposee(LOC), apres['date_sortie'], apres['retenues_dg']['dg_initial']) == ('2027-07-20', '2027-07-20', 180000)

def test_entree_mal_tapee_apres_le_depart_le_depot_est_rendu(db_test):
    """Documentation retirée de la version publique."""
    from db.operations import date_sortie_proposee
    _locataire(db_test, entree='2027-09-01', fin='2030-08-31', loyer=64000, charges=9000, depot=64000, conge='2027-03-15')
    for mois, loyer, charges in (('2027-04', 64000, 9000), ('2027-05', 64000, 9000), ('2027-06', 32000, 4500)):
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                           " total_appele, total_encaisse_reel, date_encaissement) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (mois, mois, LOC, loyer, charges, loyer + charges, loyer + charges, f'{mois}-05'))
    assert _solde('2027-04-30')['synthese']['solde_final'] == 64000
    _executer(db_test, "UPDATE locataires SET statut_locataire = 'Sorti'")
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2027-09-01', '2027-04-30')", (LOC,))
    _executer(db_test, "INSERT INTO restitutions_dg (id_restitution, id_locataire, date_remise_cles, montant_dg, statut)"
                       " VALUES ('R1', ?, '2027-04-30', 64000, 'En cours')", (LOC,))
    lu = _solde('2027-04-30')
    assert (date_sortie_proposee(LOC), lu['date_sortie'], lu['date_due']) == ('2027-04-30', '2027-04-30', '2027-06-15')
    assert (lu['bilan_flux']['total_du'], lu['retenues_dg']['montant_restitue'], lu['synthese']['solde_final']) == (0, 64000, 64000)
    assert lu['mois_manquants']['manquants'] == []

    _executer(db_test, "UPDATE restitutions_dg SET retenue_degradations = 10000")
    lu = _solde('2027-04-30')
    assert (lu['retenues_dg']['montant_restitue'], lu['synthese']['solde_final']) == (54000, 54000)

def test_entree_mal_tapee_le_loyer_annonce_est_celui_qui_est_cree(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.test_chasse2_sortie import _creer
    _locataire(db_test, entree='2027-04-20', fin='2030-08-31', loyer=64000, charges=9000, conge='2027-04-25', statut='Sorti')
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2027-04-20', '2027-04-10')", (LOC,))
    annonces = [(m['mois'], m['loyer'], m['charges']) for m in _solde('2027-04-10')['mois_manquants']['manquants']]
    assert annonces == [('2027-04', 23467, 3300), ('2027-05', 64000, 9000), ('2027-06', 64000, 9000), ('2027-07', 51613, 7258)]
    for mois, _, _ in annonces:
        _creer(app_test, mois, '2027-04-10', 'bilan')
    crees = _lire(db_test, "SELECT mois_facturation m, loyer_hc_appele l, charges_appelees c FROM flux_financiers ORDER BY 1")
    assert [(f['m'], f['l'], f['c']) for f in crees] == annonces

def test_le_motif_tape_a_l_ecran_est_juge_aussi(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partant(db_test, **JUSTE)
    adresse = f'/locataires/{LOC}/sortie?date_sortie=2027-07-20'
    assert 'à refaire' not in _texte(app_test.get(adresse))
    (_, (phrase,)) = _dit(_texte(app_test.get(adresse + '&motif_fin=un_mois')))
    assert ("elle compte 280,00 € de provisions, les loyers en donnent 77,42 € ; 831,84 € de charges, leur détail en donne 660,84 € "
            "jusqu'au 20/07/2027.") in phrase

def test_provisions_justes_mais_charges_d_une_autre_fin(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-01-01', conge='2027-06-10')
    _depense(db_test)
    _loyers(db_test, '2027-07')
    _sortir(app_test, '2027-07-20')
    _ecrire_regul(db_test, 12000, 83184)
    assert _solde('2027-07-20')['regularisation']['montant_regul'] == 71184
    _loyers(db_test, '2027-08', '2027-09')
    _executer(db_test, "UPDATE flux_financiers SET loyer_hc_appele = 0, charges_appelees = 0, total_appele = 0 WHERE mois_facturation > '2027-07'")
    lu = _solde('2027-07-20')['regularisation']
    assert lu['montant_regul'] == 0
    assert "elle compte 831,84 € de charges, leur détail en donne 696,96 € jusqu'au 31/07/2027." in lu['a_refaire'].replace('\xa0', ' ')
    assert 'à refaire' in pdf() and '711,84' not in pdf()
    _executer(db_test, "UPDATE regularisations_charges SET charges_reelles = 69696, ecart = 57696")
    lu = _solde('2027-07-20')['regularisation']
    assert (lu['montant_regul'], lu['a_refaire'], lu['a_verifier']) == (57696, '', '')

def test_logement_reloue_loyers_du_preavis_jamais_crees(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    _locataire(db_test, entree='2024-01-01', conge='2027-04-01')
    _depense(db_test)
    _loyers(db_test, '2027-01', '2027-02', '2027-03', '2027-04', '2027-05')
    _sortir(app_test, '2027-05-10')
    _ecrire_regul(db_test, 60000, 59832)
    assert _solde('2027-05-10')['regularisation']['montant_regul'] == -168
    _suivant(db_test, entree='2027-06-01', loyer=False)
    lu = _solde('2027-05-10')['regularisation']
    assert lu['montant_regul'] == 0
    assert "elle compte 598,32 € de charges, leur détail en donne 496,44 € jusqu'au 31/05/2027." in lu['a_refaire'].replace('\xa0', ' ')
    assert 'à refaire' in pdf()
    _executer(db_test, "UPDATE regularisations_charges SET charges_reelles = 49644, ecart = -10356")
    lu = _solde('2027-05-10')['regularisation']
    assert (lu['montant_regul'], lu['a_refaire']) == (-10356, '')

@pytest.mark.parametrize('champs, compte, debut', [
    ({}, 0, 'Régularisation à refaire :'),
    ({'envoi': '2027-10-01'}, 55184, 'Régularisation déjà arrêtée ou envoyée : son montant est gardé.'),
    ({'statut': 'Régularisé'}, 55184, 'Régularisation déjà arrêtée ou envoyée : son montant est gardé.'),
], ids=['pas_remis', 'remis', 'regle'])
def test_une_depense_ajoutee_apres_l_enregistrement(app_test, db_test, pdf, champs, compte, debut):
    """Documentation retirée de la version publique."""
    _partant(db_test, **JUSTE, **champs)
    _sortir(app_test, '2027-07-20')
    _depense(db_test, 10000, 'D2')
    lu = _solde('2027-07-20')['regularisation']
    phrase = (lu['a_verifier'] or lu['a_refaire']).replace('\xa0', ' ')
    assert lu['montant_regul'] == compte and phrase.startswith(debut)
    assert "831,84 € de charges, leur détail en donne 901,16 € jusqu'au 10/09/2027." in phrase
    assert phrase in _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan')).replace('\xa0', ' ')
    assert ('551,84' in pdf()) == bool(compte) and ('901,16' in pdf()) == (not compte)

def test_montant_global_l_ecran_demande_de_verifier(app_test, db_test, pdf):
    """Documentation retirée de la version publique."""
    _partant(db_test, depense=False, provisions=28000, charges=40000)
    _sortir(app_test, '2027-07-20')
    lu = _solde('2027-07-20')['regularisation']
    assert (lu['montant_regul'], lu['a_refaire']) == (12000, '')
    assert lu['a_verifier'].startswith("Les charges de cette régularisation ont été saisies à la main : vérifiez qu'elles vont jusqu'au 10/09/2027")
    assert 'vérifiez' not in pdf() and '120,00' in pdf()

def test_bail_commercial_le_montant_enregistre_reste_compte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partant(db_test, provisions=7742, charges=50000)
    _executer(db_test, "UPDATE biens SET regime_location = 'Commercial', type_lot = 'Local commercial'")
    _sortir(app_test, '2027-07-20')
    lu = _solde('2027-07-20')['regularisation']
    assert (lu['montant_regul'], lu['a_refaire']) == (42258, '')
    assert lu['a_verifier'].startswith('Régularisation à vérifier : son montant est gardé.')

def test_la_base_refuse_deux_loyers_du_meme_mois(db_test):
    """Documentation retirée de la version publique."""
    import sqlite3
    from contextlib import closing
    _locataire(db_test)
    _loyers(db_test, '2027-08')
    for etat in ('archive = 1', "archive = 0, statut_paiement = 'Annulé'"):
        _executer(db_test, f"UPDATE flux_financiers SET {etat}")
        with closing(sqlite3.connect(db_test)) as conn, pytest.raises(sqlite3.IntegrityError, match='id_locataire, flux_financiers.mois_facturation'):
            conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire) VALUES ('autre', '2027-08', ?)", (LOC,))
