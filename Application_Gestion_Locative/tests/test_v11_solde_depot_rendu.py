"""Documentation retirée de la version publique."""
import re

import pytest

from db.loyers import generer_flux_mensuels
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC, _envoi_du_10_mai, _executer, _locataire, _texte

BAILLEUR, LOCATAIRE, SOLDE = 'Le bailleur doit au locataire', 'Le locataire doit au bailleur', 'Compte soldé'
DEJA_RENDU = r'Déjà rendu au locataire(?: le (\d\d/\d\d/\d{4}))?\s+-\s+([\d\s]+,\d\d €)'

def _dit(texte):
    """Documentation retirée de la version publique."""
    synthese = re.split(r'Synthèse\s+[—-]\s+Solde de tout compte', texte)[-1]
    trouve = re.search(rf'({BAILLEUR}|{LOCATAIRE})\s+([\d\s]+,\d\d €)', synthese)
    if trouve:
        return trouve.group(1), re.sub(r'\s', ' ', trouve.group(2))
    return (SOLDE, '') if SOLDE in synthese else ('?', synthese[:80])

def _documents(app_test, moteur_pdf):  # noqa: F811
    ecran = _texte(app_test.get(f'/locataires/{LOC}/sortie/bilan'))
    avant = len(moteur_pdf)
    assert app_test.get(f'/locataires/{LOC}/sortie/bilan/pdf').status_code == 200 and len(moteur_pdf) == avant + 1
    return ecran, re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', moteur_pdf[-1]))

def _partir(app_test, db_test, paye, depot, retenue, statut, rendu_le='2026-11-20'):
    _locataire(db_test, loyer=130000, charges=20000, depot=depot)
    generer_flux_mensuels('2026-10')
    if paye:
        _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-10-05'", (paye,))
    champs = dict(date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers=retenue,
                  retenue_proposee=retenue, dg_montant=f'{depot / 100:.2f}', statut_dg=statut)
    if statut == 'Restitué':
        champs['date_restitution'] = rendu_le
    app_test.post(f'/locataires/{LOC}/sortie', data=_envoi_du_10_mai(**champs))

def _page_du_depot(app_test, depot, retenue, statut, **champs):
    app_test.post(f'/dg/{LOC}', data={
        'montant_dg': f'{depot / 100:.2f}', 'retenue_loyers': retenue, 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': '0', 'statut': statut, 'date_remise_cles': '2026-10-31', 'date_restitution': '2026-11-20', **champs})

@pytest.mark.parametrize('paye, depot, retenue, attendu, rendu', [
    (0, 100000, '300.00', (LOCATAIRE, '1 200,00 €'), '700,00 €'),
    (150000, 100000, '0', (SOLDE, ''), '1 000,00 €'),
    (160000, 100000, '0', (BAILLEUR, '100,00 €'), '1 000,00 €'),
    (75480, 56000, '560.00', (LOCATAIRE, '185,20 €'), None),
], ids=['rendu_en_partie', 'rendu_en_entier', 'trop_paye', 'garde_en_entier'])
def test_depot_restitue_le_solde_ne_compte_que_la_part_gardee(app_test, db_test, moteur_pdf, paye, depot, retenue,  # noqa: F811
                                                              attendu, rendu):
    _partir(app_test, db_test, paye, depot, retenue, 'Restitué')
    for texte in _documents(app_test, moteur_pdf):
        assert _dit(texte) == attendu
        lu = re.search(DEJA_RENDU, texte)
        assert (lu and (lu.group(1), re.sub(r'\s', ' ', lu.group(2)))) == (rendu and ('20/11/2026', rendu))

def test_le_solde_change_quand_le_depot_passe_a_restitue_puis_revient(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, 0, 100000, '300.00', 'En cours')
    for statut, montant in ((None, '500,00 €'), ('Restitué', '1 200,00 €'), ('En cours', '500,00 €')):
        if statut:
            _page_du_depot(app_test, 100000, '300.00', statut, somme_mal_notee='1')
        for texte in _documents(app_test, moteur_pdf):
            assert _dit(texte) == (LOCATAIRE, montant)
            assert ('Déjà rendu au locataire' in texte) is (statut == 'Restitué')

def test_depot_pas_encore_rendu_rien_ne_change(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir(app_test, db_test, 150000, 100000, '0', 'En cours')
    for texte in _documents(app_test, moteur_pdf):
        assert _dit(texte) == (BAILLEUR, '1 000,00 €') and 'Déjà rendu au locataire' not in texte

def test_un_paiement_apres_la_restitution_se_deduit_du_reste(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _partir(app_test, db_test, 0, 100000, '300.00', 'Restitué')
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel=20000, date_encaissement='2026-12-05'")
    for texte in _documents(app_test, moteur_pdf):
        assert _dit(texte) == (LOCATAIRE, '1 000,00 €')
        assert re.search(DEJA_RENDU, texte).group(1) == '20/11/2026'

def test_depot_rendu_en_retard_la_majoration_reste_hors_du_solde(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    _partir(app_test, db_test, 150000, 100000, '0', 'Restitué', rendu_le='2026-12-05')
    synthese = calculer_solde_tout_compte(LOC, '2026-10-31')['synthese']
    assert (synthese['penalite_retard_dg'], synthese['penalite_retard_dg_nb_mois'], synthese['solde_final']) == (13000, 1, 0)
    for texte in _documents(app_test, moteur_pdf):
        assert _dit(texte) == (SOLDE, '')
        assert re.search(DEJA_RENDU, texte).group(1) == '05/12/2026'

@pytest.mark.parametrize('saisie', [None, '', 'inconnue'], ids=['absente', 'vide', 'illisible'])
def test_sans_date_de_restitution_lisible_la_ligne_reste_telle_quelle(app_test, db_test, moteur_pdf, saisie):  # noqa: F811
    _partir(app_test, db_test, 0, 100000, '300.00', 'Restitué')
    _executer(db_test, "UPDATE restitutions_dg SET date_restitution=?", (saisie,))
    for texte in _documents(app_test, moteur_pdf):
        lu = re.search(DEJA_RENDU, texte)
        assert lu.group(1) is None and re.sub(r'\s', ' ', lu.group(2)) == '700,00 €'

@pytest.mark.parametrize('rest, depot, attendu', [
    (None, 100000, 0),
    ({'statut': 'En cours', 'montant_restitue': 70000}, 100000, 0),
    ({'statut': 'Litige', 'montant_restitue': 70000}, 100000, 0),
    ({'statut': 'Restitué', 'montant_restitue': 70000}, 100000, 70000),
    ({'statut': 'Restitué', 'montant_restitue': 0}, 100000, 0),
    ({'statut': 'Restitué', 'montant_restitue': None, 'montant_dg': 100000, 'retenue_loyers': 30000}, 100000, 70000),
    ({'statut': 'Restitué', 'montant_restitue': 70000}, 0, 0),
], ids=['aucune', 'en_cours', 'litige', 'rendu', 'tout_garde', 'ancienne_ligne_sans_net', 'depot_inconnu'])
def test_depot_deja_rendu(db_test, rest, depot, attendu):
    from db.depot_garantie import depot_deja_rendu
    assert depot_deja_rendu(rest, depot) == attendu
