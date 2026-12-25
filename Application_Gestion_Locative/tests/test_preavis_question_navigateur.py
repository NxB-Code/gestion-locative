"""Documentation retirée de la version publique."""
import pytest

from tests.test_chasse2_sortie import LOC, _executer, _lire
from tests.test_sortie_depot_navigateur import browser, monde  # noqa: F401  (préparations du fichier voisin)

CONGE = "SELECT date_conge_locataire, motif_fin_loyer FROM locataires"

@pytest.mark.parametrize('reponse, motif, fin', [('non', 'trois_mois', '20/07/2027'), ('oui', 'un_mois', '20/05/2027')])
def test_saisir_le_conge_repondre_enregistrer_relire(monde, reponse, motif, fin):  # noqa: F811
    _executer(monde.db, 'UPDATE biens SET zone_tendue = 1')
    ecran = monde.page
    ecran.goto(f'{monde.origine}/locataires/{LOC}/modifier')

    def enregistrer():
        ecran.locator('#formLocataireEdit button[type=submit]').filter(visible=True).first.click()

    def ouvrir():
        if not ecran.locator('#date_conge_locataire').is_visible():
            ecran.locator('[data-bs-target="#section-conge"], [href="#section-conge"]').first.click()
        ecran.locator('#date_conge_locataire').wait_for(state='visible')

    ouvrir()
    ecran.locator('#date_conge_locataire').fill('2027-04-20')
    enregistrer()
    question = ecran.locator('#question_motif')
    question.wait_for(state='visible', timeout=15000)
    assert ecran.get_by_text('Répondez à la question').filter(visible=True).count() == 1
    assert question.get_by_role('radio').count() == 3 and question.locator('input:checked').count() == 0
    assert ecran.locator('#date_conge_locataire').input_value() == '2027-04-20'
    assert _lire(monde.db, CONGE) == [{'date_conge_locataire': '', 'motif_fin_loyer': ''}]

    question.locator(f'input[value={reponse}]').check()
    enregistrer()
    ecran.get_by_text(f'fin de préavis le {fin}').first.wait_for(timeout=15000)
    assert _lire(monde.db, CONGE) == [{'date_conge_locataire': '2027-04-20', 'motif_fin_loyer': motif}]

    ecran.goto(f'{monde.origine}/locataires/{LOC}/modifier')
    ouvrir()
    assert ecran.locator('#motif_fin_loyer').input_value() == motif and ecran.locator('#question_motif').count() == 0
