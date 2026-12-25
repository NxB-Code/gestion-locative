"""Documentation retirée de la version publique."""
import html
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

from db.revision_irl import rappel_flux_deja_appeles
from tests.test_revision_irl_serie import calc, contrat, horloge_fixee, snapshot  # noqa: F401

JOUR = date(2027, 2, 1)
GESTE = "À faire : dans « Loyers & paiements », « Modifier » {} et mettre {} dans « Loyer HC appelé », avant sa quittance."
RAPPROCHE = (" Un loyer déjà rapproché avec la banque se modifie après « Annuler le rapprochement », sur le même écran ; "
             "rapprochez-le ensuite de nouveau.")

def _executer(db, requete, valeurs=()):
    with sqlite3.connect(db) as c:
        return c.execute(requete, valeurs).fetchall()

def _loyer(db, mois, loyer=60000, charges=4000, **champs):
    ligne = {'id_transaction': f'F-{mois}', 'mois_facturation': mois, 'id_locataire': 'LA', 'loyer_hc_appele': loyer,
             'charges_appelees': charges, 'total_appele': loyer + charges, 'statut_paiement': 'En attente', **champs}
    _executer(db, f"INSERT INTO flux_financiers ({', '.join(ligne)}) VALUES ({', '.join('?' * len(ligne))})", tuple(ligne.values()))

def _au_premier_fevrier(db, monkeypatch, demande='2027-02-01'):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.revision_irl.aujourdhui', lambda: date.fromisoformat(demande))
    _executer(db, "UPDATE locataires SET date_entree_bail='2022-02-01', loyer_hc_bail=60000, loyer_hc_indexe=60000, "
                  "trimestre_irl_ref='T3-2025' WHERE id_locataire='LA'")
    _executer(db, "UPDATE contrats_revision_irl SET trimestre='T3', premiere_echeance='2023-02-01', premiere_annee_indice=2022, "
                  "date_contrat_regime='2022-01-20', date_demande=? WHERE id_locataire='LA'", (demande,))
    for mois in ('2027-01', '2027-02', '2027-03'):
        _loyer(db, mois)

def _page(reponse):
    return html.unescape(reponse.get_data(as_text=True)).replace('\xa0', ' ')

def test_revision_le_premier_du_mois_compte_ce_mois(contrat, app_test, monkeypatch):  # noqa: F811
    _au_premier_fevrier(contrat, monkeypatch)
    p = calc(contrat, today=JOUR)
    assert (p['ancien_loyer'], p['nouveau_loyer']) == (60000, 60943)
    assert (p['rappel']['mois'], p['rappel']['montant']) == (['2027-02', '2027-03'], 1886)
    attendu = ("Rappel à régulariser : 2 mois déjà appelé(s) avant cette révision (2027-02, 2027-03) à un loyer hors charges différent de "
               "609,43 € ; rappel dû : 18,86 € (mois entier, à partir du mois de la révision). Aucun rappel n’est enregistré "
               "automatiquement. " + GESTE.format('chacun de ces loyers', '609,43 €'))
    assert p['rappel']['texte'] == attendu
    assert attendu in _page(app_test.get('/revision'))
    avant = _executer(contrat, "SELECT * FROM flux_financiers ORDER BY id_transaction")
    lettre = _page(app_test.post('/revision/LA/appliquer', data={'irl_empreinte': p['empreinte']}, follow_redirects=True))
    assert 'Lettre-Revision-IRL_LA_2027-02-01' in lettre and 'Loyer HC appelé' not in lettre
    with app_test.session_transaction() as session:
        assert attendu in [message.replace('\xa0', ' ') for _, message in session['_flashes']]
    assert attendu in _page(app_test.get('/flux'))
    assert _executer(contrat, "SELECT * FROM flux_financiers ORDER BY id_transaction") == avant

def test_seul_le_mois_de_la_revision_est_deja_cree(contrat, monkeypatch):  # noqa: F811
    """Documentation retirée de la version publique."""
    _au_premier_fevrier(contrat, monkeypatch)
    _executer(contrat, "DELETE FROM flux_financiers WHERE mois_facturation='2027-03'")
    p = calc(contrat, today=JOUR)
    assert (p['rappel']['mois'], p['rappel']['montant']) == (['2027-02'], 943)
    assert p['rappel']['texte'].endswith(GESTE.format('ce loyer', '609,43 €'))

def test_un_autre_jour_le_mois_de_la_revision_n_est_pas_compte_et_c_est_dit(contrat, monkeypatch):  # noqa: F811
    _au_premier_fevrier(contrat, monkeypatch, demande='2027-02-02')
    p = calc(contrat, today=date(2027, 2, 2))
    assert (p['rappel']['mois'], p['rappel']['montant']) == (['2027-03'], 943)
    assert "(mois entier, à partir du mois suivant le 02/02/2027 ; le mois de la révision n’est pas compté)." in p['rappel']['texte']

def test_les_loyers_deja_crees_ne_changent_pas_l_empreinte(contrat, monkeypatch):  # noqa: F811
    """Documentation retirée de la version publique."""
    _au_premier_fevrier(contrat, monkeypatch)
    avec = calc(contrat, today=JOUR)
    _executer(contrat, "DELETE FROM flux_financiers")
    sans = calc(contrat, today=JOUR)
    assert avec['rappel']['mois'] and not sans['rappel']['mois'] and avec['empreinte'] == sans['empreinte']

def _envoi_du_formulaire(app_test, id_flux, **saisie):
    """Documentation retirée de la version publique."""
    page = BeautifulSoup(app_test.get(f'/flux/{id_flux}/modifier').get_data(as_text=True), 'html.parser')
    formulaire = page.find('input', attrs={'name': 'loyer_hc_appele'}).find_parent('form')
    champs = {c['name']: c.get('value', '') for c in formulaire.find_all('input') if c.get('name') and c.get('type') != 'file'}
    champs.update({c['name']: c.get_text() for c in formulaire.find_all('textarea') if c.get('name')})
    for liste in formulaire.find_all('select'):
        choix = liste.find('option', selected=True) or liste.find('option')
        champs[liste['name']] = choix.get('value', choix.get_text())
    return app_test.post(f'/flux/{id_flux}/modifier', data={**champs, **saisie}, follow_redirects=True)

def _rappel(db):
    with sqlite3.connect(db) as c:
        return rappel_flux_deja_appeles(c, 'LA', date(2026, 10, 1), 60000, 60943)

@pytest.mark.parametrize('paye', [False, True], ids=['impaye', 'paye'])
def test_le_geste_annonce_met_le_loyer_au_nouveau_montant(contrat, app_test, paye):  # noqa: F811
    from db.loyers import ajouter_paiement_detail
    from db.ventilation_loyers import statut_du_flux
    _loyer(contrat, '2026-10')
    if paye:
        with app_test.application.app_context():
            ajouter_paiement_detail('F-2026-10', '2026-10-05', 64000)
    assert _rappel(contrat)['mois'] == ['2026-10']

    _envoi_du_formulaire(app_test, 'F-2026-10', loyer_hc_appele='609.43')

    assert _executer(contrat, "SELECT loyer_hc_appele, charges_appelees, COALESCE(total_encaisse_reel, 0) FROM flux_financiers") == [
        (60943, 4000, 64000 if paye else 0)]
    assert _rappel(contrat)['mois'] == []
    if paye:
        with app_test.application.app_context():
            assert statut_du_flux('F-2026-10') == 'Partiel'

def test_un_loyer_rapproche_refuse_modifier_et_la_phrase_dit_quoi_faire(contrat, app_test):  # noqa: F811
    _loyer(contrat, '2026-10')
    assert RAPPROCHE not in _rappel(contrat)['texte']
    _executer(contrat, "UPDATE flux_financiers SET rapproche=1")
    assert _rappel(contrat)['texte'].endswith(GESTE.format('ce loyer', '609,43 €') + RAPPROCHE)

    page = _page(_envoi_du_formulaire(app_test, 'F-2026-10', loyer_hc_appele='609.43'))

    assert 'Impossible de modifier un flux déjà rapproché bancairement.' in page and 'Annuler le rapprochement' in page
    assert _executer(contrat, "SELECT loyer_hc_appele FROM flux_financiers") == [(60000,)]
