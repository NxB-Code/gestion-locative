"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta
from html import unescape
from io import BytesIO

import pytest
from bs4 import BeautifulSoup
from openpyxl import load_workbook

from db.loyers import generer_flux_mensuels
from helpers import montant_fr
from tests.test_ca1_1_quittances_ventilation import moteur_pdf  # noqa: F401
from tests.test_chasse2_sortie import LOC as PARTI, _envoi_du_10_mai, _executer, _lire, _locataire
from tests.test_v11_regul_guide import _champs as _champs_en_listes, _sql
from tests.test_v11_retenue_depot import _enregistrer

ANNEE = 2025
SOC, LOC, BIEN = 'SOC-PAYEE', 'LOC-PAYEE', 'BIEN-PAYEE'
NOM = 'PAYEUR Fictif'
REG = f'REG-{ANNEE}-{LOC}'
URL = f'/regularisation/{REG}/paiement'
LISTE = f'/regularisation?annee={ANNEE}'
FORMULAIRE = 'form-paiement-regul'

def _semer(db, appelees, reelles, *, statut='Régularisé', envoi='', loc=LOC, nom=NOM):
    """Documentation retirée de la version publique."""
    bien = f'BIEN-{loc}'
    _sql(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES (?, 'SCI Fictive Payee', 0)", (SOC,))
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, loyer_hc_base, "
             "charges_base, surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue Fictive', 'Appartement', 'Vide', "
             "70000, 20000, 40.0, 'Loué', 0)", (bien, SOC))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
             "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, charges_actuelles, loyer_hc_indexe, "
             "depot_garantie, quote_part_charges, type_charges) VALUES (?, ?, ?, '2024-01-01', '', 'Actif', 70000, "
             "20000, 20000, 70000, 70000, 1.0, 'Provision')", (loc, nom, bien))
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
             "charges_appelees, total_appele, total_encaisse_reel, statut_paiement) VALUES (?, ?, ?, 70000, 20000, "
             "90000, 90000, 'Soldé')", (f'TX-{loc}', f'{ANNEE}-01', loc))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien) "
             "VALUES (?, ?, 'Entretien', 'Dépense fictive', 4200, ?, ?)", (f'DEP-{loc}', f'{ANNEE}-02-01', SOC, bien))
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
             "ecart, statut, date_reg, date_envoi_decompte, statut_rapprochement, archive) "
             "VALUES (?, ?, ?, ?, ?, ?, ?, '2026-03-01', ?, 'non_rapproche', 0)",
         (f'REG-{ANNEE}-{loc}', ANNEE, loc, appelees, reelles, reelles - appelees, statut, envoi))

def _paiements(db):
    return _sql(db, 'SELECT * FROM regularisation_paiements ORDER BY id')

def _traces(db):
    return _sql(db, "SELECT type_action, entite_id, description FROM journal_audit WHERE entite_type = 'regularisation' "
                    "AND type_action IN ('NOTER_PAIEMENT', 'ANNULER_PAIEMENT') ORDER BY id_action")

def _champs(html, **choix):
    """Documentation retirée de la version publique."""
    return {nom: valeurs[0] if len(valeurs) == 1 else valeurs for nom, valeurs in _champs_en_listes(html, **choix).items()}

def _loyers_et_depenses(db):
    """Documentation retirée de la version publique."""
    return {t: _sql(db, f'SELECT * FROM {t} ORDER BY 1')
            for t in ('flux_financiers', 'flux_paiements_details', 'depenses', 'regularisations_charges')}

def _texte(reponse):
    return ' '.join(BeautifulSoup(unescape(reponse.get_data(as_text=True)), 'html.parser').get_text(' ').split())

def _lisse(phrase):
    return ' '.join(phrase.split())

def _page(client, url=URL):
    reponse = client.get(url)
    assert reponse.status_code == 200
    return reponse

def _formulaire(client):
    return _champs(_page(client).get_data(as_text=True), id_formulaire=FORMULAIRE)

def _envoyer(client, champs, url=URL):
    return client.post(url, data=champs, follow_redirects=True)

def _payer(client, montant, jour, moyen='Virement', **autres):
    champs = _formulaire(client)
    champs.update({'montant': montant, 'date_paiement': jour, 'moyen': moyen, **autres})
    return _envoyer(client, champs)

def _reste(jusqu_a=None, id_reg=REG):
    from db.regularisation_paiements import reste_a_payer
    return reste_a_payer(id_reg, jusqu_a=jusqu_a)

def _ligne_liste(client, nom=NOM):
    soupe = BeautifulSoup(_page(client, LISTE).get_data(as_text=True), 'html.parser')
    return next(tr for tr in soupe.find_all('tr') if nom in tr.get_text(' '))

def _texte_ligne(client):
    return _lisse(_ligne_liste(client).get_text(' '))

def _bouton(client):
    """Documentation retirée de la version publique."""
    lien = _ligne_liste(client).find(attrs={'data-testid': 'geste-paiement-regul'})
    return _lisse(lien.get_text(' ')) if lien else ''

def test_c1_paye_en_une_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 240000, 255000)
    avant = _loyers_et_depenses(db_test)
    assert _bouton(app_test) == 'Noter le paiement'
    assert 'Complément à réclamer' in _texte_ligne(app_test)
    assert 'Noter le paiement' in _texte(_page(app_test))
    champs = _formulaire(app_test)
    assert champs['montant'] == '150,00' and champs['reste_affiche'] == '15000'

    reponse = _payer(app_test, '150,00', '2026-10-12')

    assert reponse.status_code == 200
    assert 'Paiement de la régularisation noté.' in _texte(reponse)
    (p,) = _paiements(db_test)
    assert (p['id_reg'], p['date_paiement'], p['sens'], p['montant'], p['moyen'], p['id_ligne_bancaire'],
            p['date_annulation']) == (REG, '2026-10-12', 'recu', 15000, 'Virement', None, '')
    assert p['date_saisie']
    lu = _reste()
    assert (lu['ecart'], lu['recus'], lu['rendus'], lu['reste']) == (15000, 15000, 0, 0)
    assert [x['id'] for x in lu['paiements']] == [p['id']]
    assert 'Payé en entier le 12/10/2026' in _texte_ligne(app_test)
    assert _bouton(app_test) == ''
    assert _loyers_et_depenses(db_test) == avant

def test_c2_paye_en_deux_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 240000, 244800)
    _payer(app_test, '30', '2026-05-05', 'Chèque', notes='  Chèque fictif  ')
    assert _reste()['reste'] == 1800
    ligne = _texte_ligne(app_test)
    assert _lisse(f'Payé {montant_fr(3000)} le 05/05/2026, reste {montant_fr(1800)}') in ligne
    assert 'Complément à réclamer' not in ligne
    assert _bouton(app_test) == 'Noter le paiement'
    assert _formulaire(app_test)['montant'] == '18,00'

    _payer(app_test, '18.00', '2026-06-02', 'Espèces')

    assert [(p['montant'], p['moyen'], p['notes']) for p in _paiements(db_test)] == [
        (3000, 'Chèque', 'Chèque fictif'), (1800, 'Espèces', '')]
    assert [_reste(j)['reste'] for j in ('2026-05-04', '2026-05-05', '2026-06-01', '2026-06-02', None)] == [
        4800, 1800, 1800, 0, 0]
    assert 'Payé en entier le 02/06/2026' in _texte_ligne(app_test)
    assert _bouton(app_test) == ''

def test_c3_trop_percu_rendu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 54000, 50500)
    assert _bouton(app_test) == 'Noter le remboursement'
    assert 'Noter le remboursement' in _texte(_page(app_test))
    champs = _formulaire(app_test)
    assert champs['montant'] == '35,00' and champs['reste_affiche'] == '-3500'

    reponse = _payer(app_test, '20,00', '2026-05-05')
    assert 'Remboursement de la régularisation noté.' in _texte(reponse)
    assert _lisse(f'Rendu {montant_fr(2000)} le 05/05/2026, reste {montant_fr(1500)}') in _texte_ligne(app_test)
    _payer(app_test, '15,00', '2026-06-02')

    assert [(p['sens'], p['montant']) for p in _paiements(db_test)] == [('rendu', 2000), ('rendu', 1500)]
    lu = _reste()
    assert (lu['recus'], lu['rendus'], lu['reste']) == (0, 3500, 0)
    assert 'Rendu en entier le 02/06/2026' in _texte_ligne(app_test)

def test_c4_ecart_corrige_apres_le_paiement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 240000, 244800)
    _payer(app_test, '48,00', '2026-05-05')
    _sql(db_test, 'UPDATE regularisations_charges SET charges_reelles = 243600, ecart = 3600 WHERE id_reg = ?', (REG,))

    assert _reste()['reste'] == -1200
    assert _lisse(f'Payé en trop : {montant_fr(1200)} à rendre') in _texte_ligne(app_test)
    assert _bouton(app_test) == 'Noter le remboursement'
    assert _formulaire(app_test)['montant'] == '12,00'

    _payer(app_test, '12,00', '2026-06-02')
    assert _reste()['reste'] == 0 and _paiements(db_test)[-1]['sens'] == 'rendu'
    assert 'Payé en entier le 02/06/2026' in _texte_ligne(app_test)

def test_c4bis_rendu_en_trop(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, 54000, 50500)
    _payer(app_test, '35,00', '2026-05-05')
    _sql(db_test, 'UPDATE regularisations_charges SET charges_reelles = 51000, ecart = -3000 WHERE id_reg = ?', (REG,))
    assert _lisse(f'Rendu en trop : {montant_fr(500)} à payer') in _texte_ligne(app_test)
    assert _bouton(app_test) == 'Noter le paiement'

def test_c5_annulation(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '30,00', '2026-05-05')
    (p,) = _paiements(db_test)
    page = _page(app_test)
    assert f'{URL}/{p["id"]}/annuler' in page.get_data(as_text=True)
    assert 'Retirer ce paiement' in _texte(page) and 'Annuler ce paiement' not in page.get_data(as_text=True)
    assert 'Retirer ce paiement ? Il restera au journal.' in unescape(page.get_data(as_text=True))

    reponse = app_test.post(f'{URL}/{p["id"]}/annuler', data={}, follow_redirects=True)

    assert reponse.status_code == 200 and 'Paiement retiré.' in _texte(reponse)
    (apres,) = _paiements(db_test)
    assert apres['date_annulation'] and apres['montant'] == 3000
    assert _reste()['reste'] == 4800 and _reste()['paiements'] == []
    assert 'Complément à réclamer' in _texte_ligne(app_test)
    assert [(t['type_action'], t['entite_id']) for t in _traces(db_test)] == [
        ('NOTER_PAIEMENT', REG), ('ANNULER_PAIEMENT', REG)]
    assert all(montant_fr(3000) in t['description'] and '05/05/2026' in t['description'] for t in _traces(db_test))

    deux = app_test.post(f'{URL}/{p["id"]}/annuler', data={}, follow_redirects=True)
    assert 'Ce paiement est déjà retiré.' in _texte(deux)
    assert len(_traces(db_test)) == 2 and _paiements(db_test)[0]['date_annulation'] == apres['date_annulation']

def test_annuler_le_paiement_d_un_autre_dossier_est_refuse(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _semer(db_test, 240000, 244800, loc='LOC-PAYEE-2', nom='AUTRE Fictif')
    _payer(app_test, '30,00', '2026-05-05')
    (p,) = _paiements(db_test)
    autre = f'/regularisation/REG-{ANNEE}-LOC-PAYEE-2/paiement/{p["id"]}/annuler'
    reponse = app_test.post(autre, data={}, follow_redirects=True)
    assert "Ce paiement n'existe pas." in _texte(reponse)
    assert _paiements(db_test)[0]['date_annulation'] == ''

def _rien_d_ecrit(db):
    assert _paiements(db) == [] and _traces(db) == []

DEMAIN = (date.today() + timedelta(days=1))

@pytest.mark.parametrize('champ, saisie, phrase', [
    ('montant', '', 'Saisissez le montant en euros.'),
    ('montant', 'abc', 'Le montant « abc » n\'est pas lisible.'),
    ('montant', '1.254', 'Deux chiffres au plus après la virgule.'),
    ('montant', '0', 'Le montant doit être supérieur à zéro.'),
    ('montant', '-5', 'Le montant doit être supérieur à zéro.'),
    ('montant', '48,01', f'Il reste {montant_fr(4800)} à payer.'),
    ('date_paiement', '', 'Saisissez la date du paiement.'),
    ('date_paiement', '2026-13-40', "La date du paiement n'est pas lisible."),
    ('date_paiement', DEMAIN.isoformat(), f'La date du paiement ({DEMAIN:%d/%m/%Y}) est dans le futur.'),
    ('moyen', 'Troc', 'Choisissez le moyen du paiement.'),
])
def test_refus_de_saisie(app_test, db_test, champ, saisie, phrase):
    _semer(db_test, 240000, 244800)
    champs = _formulaire(app_test)
    champs.update({'montant': '10,00', 'date_paiement': '2026-05-05', 'notes': 'Note gardée'})
    champs[champ] = saisie

    reponse = _envoyer(app_test, champs)

    assert reponse.status_code == 200 and _lisse(phrase) in _texte(reponse)
    _rien_d_ecrit(db_test)
    rendu = _champs(reponse.get_data(as_text=True), id_formulaire=FORMULAIRE)
    assert rendu['notes'] == 'Note gardée'
    if champ != 'moyen':
        assert rendu[champ] == saisie

def test_refus_montant_superieur_a_ce_qui_est_a_rendre(app_test, db_test):
    _semer(db_test, 54000, 50500)
    reponse = _payer(app_test, '35,01', '2026-05-05')
    assert _lisse(f'Il reste {montant_fr(3500)} à rendre.') in _texte(reponse)
    _rien_d_ecrit(db_test)

@pytest.mark.parametrize('jour', ['2024-12-31', '0026-05-05', '1926-05-05'])
def test_refus_date_avant_l_annee_regularisee(app_test, db_test, jour):
    _semer(db_test, 240000, 244800)
    reponse = _payer(app_test, '10,00', jour)
    assert _lisse("La date du paiement est avant l'année de la régularisation.") in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_le_premier_janvier_de_l_annee_regularisee_est_accepte(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '10,00', f'{ANNEE}-01-01')
    assert [p['date_paiement'] for p in _paiements(db_test)] == ['2025-01-01']

@pytest.mark.parametrize('envoi', ['', '2026-03-02'])
@pytest.mark.parametrize('statut', ['Régularisé', 'A régulariser', 'Régularise', '', None])
def test_le_bouton_de_la_liste_suit_regularisation_arretee(app_test, db_test, statut, envoi):
    """Documentation retirée de la version publique."""
    from db.depot_garantie import regularisation_arretee
    _semer(db_test, 240000, 244800, statut=statut, envoi=envoi)
    arretee = regularisation_arretee(LOC, ANNEE)
    assert arretee == (statut == 'Régularisé')
    assert (_bouton(app_test) == 'Noter le paiement') == arretee

def test_la_date_du_jour_est_acceptee(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '48,00', date.today().isoformat())
    assert len(_paiements(db_test)) == 1

def _champs_forges(reste_affiche):
    return {'montant': '10,00', 'date_paiement': '2026-05-05', 'moyen': 'Virement', 'notes': '',
            'reste_affiche': str(reste_affiche)}

ARRETEZ = "Arrêtez d'abord la régularisation : son statut doit être « Régularisé »."

def test_refus_dossier_pas_arrete(app_test, db_test):
    _semer(db_test, 240000, 244800, statut='A régulariser')
    assert _bouton(app_test) == ''
    reponse = _envoyer(app_test, _champs_forges(4800))
    assert _lisse(ARRETEZ) in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_decompte_envoye_sans_statut_regularise_refuse(app_test, db_test):
    _semer(db_test, 240000, 244800, statut='A régulariser', envoi='2026-03-02')
    assert _bouton(app_test) == ''
    reponse = _envoyer(app_test, _champs_forges(4800))
    assert _lisse(ARRETEZ) in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_regularise_sans_envoi_accepte(app_test, db_test):
    _semer(db_test, 240000, 244800, statut='Régularisé', envoi='')
    assert _bouton(app_test) == 'Noter le paiement'
    _payer(app_test, '48,00', '2026-05-05')
    assert len(_paiements(db_test)) == 1

PAYE_NOTE = 'Un paiement est noté sur cette régularisation : retirez-le d\'abord.'
AUTRE = 'LOC-PAYEE-2'

def _dossier(db, loc=LOC):
    return _sql(db, 'SELECT * FROM regularisations_charges WHERE id_reg = ?', (f'REG-{ANNEE}-{loc}',))[0]

def _saisie_unitaire(client, statut):
    html = client.get(f'/regularisation/ajouter?locataire={LOC}&annee={ANNEE}').get_data(as_text=True)
    champs = _champs(html, contient='statut')
    champs.update({'statut': statut, 'confirmer_ecrasement': '1'})
    return client.post('/regularisation/ajouter', data=champs, follow_redirects=True)

def test_saisie_unitaire_un_dossier_paye_reste_regularise(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '30,00', '2026-05-05')
    avant = _dossier(db_test)

    reponse = _saisie_unitaire(app_test, 'A régulariser')

    assert _lisse(PAYE_NOTE) in _texte(reponse)
    assert _dossier(db_test) == avant
    (p,) = _paiements(db_test)
    app_test.post(f'{URL}/{p["id"]}/annuler', data={})
    assert PAYE_NOTE not in _texte(_saisie_unitaire(app_test, 'A régulariser'))
    assert _dossier(db_test)['statut'] == 'A régulariser'

def _guide(client, lignes):
    """Documentation retirée de la version publique."""
    data = {'annee': str(ANNEE), 'id_locataire': [loc for loc, *_ in lignes]}
    for loc, reelles, statut, notes in lignes:
        data.update({f'ca_{loc}': '240000', f'cr_{loc}': reelles, f'statut_{loc}': statut, f'notes_{loc}': notes,
                     f'id_reg_{loc}': f'REG-{ANNEE}-{loc}'})
    return client.post('/regularisation/guide', data=data, follow_redirects=True)

def test_guide_seule_la_ligne_payee_est_refusee(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _semer(db_test, 240000, 244800, loc=AUTRE, nom='AUTRE Fictif')
    _payer(app_test, '30,00', '2026-05-05')
    avant = _dossier(db_test)

    reponse = _guide(app_test, [(LOC, '2448.00', 'A régulariser', 'note refusée'),
                                (AUTRE, '2448.00', 'A régulariser', 'note de l\'autre')])

    texte = _texte(reponse)
    assert _lisse(PAYE_NOTE) in texte and NOM in texte
    assert "n'est pas proposé dans la liste" not in texte
    assert _dossier(db_test) == avant
    autre = _dossier(db_test, AUTRE)
    assert (autre['statut'], autre['notes']) == ('A régulariser', "note de l'autre")

def test_corriger_les_charges_d_un_dossier_paye_reste_permis(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '48,00', '2026-05-05')

    reponse = _guide(app_test, [(LOC, '2436.00', 'Régularisé', '')])

    assert PAYE_NOTE not in _texte(reponse)
    assert (_dossier(db_test)['charges_reelles'], _dossier(db_test)['ecart']) == (243600, 3600)
    assert _reste()['reste'] == -1200

def test_refus_dossier_archive(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _sql(db_test, 'UPDATE regularisations_charges SET archive = 1 WHERE id_reg = ?', (REG,))
    reponse = _envoyer(app_test, _champs_forges(4800))
    assert reponse.status_code == 200 and 'Cette régularisation est archivée.' in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_refus_dossier_inconnu(app_test, db_test):
    url = '/regularisation/REG-INCONNU/paiement'
    for reponse in (app_test.get(url, follow_redirects=True),
                    app_test.post(url, data=_champs_forges(4800), follow_redirects=True)):
        assert reponse.status_code == 200 and "Cette régularisation n'existe pas." in _texte(reponse)
    assert _reste(id_reg='REG-INCONNU') is None
    _rien_d_ecrit(db_test)

@pytest.mark.parametrize('reelles, montant, phrase', [
    (244800, '48,00', 'Cette régularisation est déjà payée en entier.'),
    (236500, '35,00', 'Ce trop-perçu est déjà rendu en entier.'),
    (240000, '', "Il n'y a rien à payer."),
])
def test_refus_reste_nul(app_test, db_test, reelles, montant, phrase):
    _semer(db_test, 240000, reelles)
    if montant:
        _payer(app_test, montant, '2026-05-05')
    nb, traces = len(_paiements(db_test)), _traces(db_test)
    assert phrase in _texte(_page(app_test))
    reponse = _envoyer(app_test, _champs_forges(0))
    assert phrase in _texte(reponse)
    assert 'Il reste' not in _texte(reponse)
    assert len(_paiements(db_test)) == nb and _traces(db_test) == traces

def test_refus_bail_a_la_tva(app_test, db_test):
    from services.mention_decompte import PHRASE_TVA
    _semer(db_test, 240000, 244800)
    _sql(db_test, "UPDATE societes SET regime_fiscal = 'IS', assujetti_tva = 1 WHERE id_societe = ?", (SOC,))
    _sql(db_test, "UPDATE biens SET taux_tva = 20, type_lot = 'Local commercial', regime_location = 'Commercial 3-6-9' "
                  "WHERE id_bien = ?", (f'BIEN-{LOC}',))
    _sql(db_test, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'ht', ?)",
         (f'tva_nature_loyer:BIEN-{LOC}', SOC))
    reponse = _envoyer(app_test, _champs_forges(4800))
    assert _lisse(PHRASE_TVA) in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_le_reste_a_change_depuis_l_affichage_et_double_envoi(app_test, db_test):
    _semer(db_test, 240000, 244800)
    champs = _formulaire(app_test)
    champs.update({'montant': '10,00', 'date_paiement': '2026-05-05'})

    _envoyer(app_test, champs)
    deux = _envoyer(app_test, champs)

    assert 'Le reste a changé depuis l\'affichage : relisez, rien n\'a été enregistré.' in _texte(deux)
    assert [p['montant'] for p in _paiements(db_test)] == [1000] and len(_traces(db_test)) == 1
    assert _champs(deux.get_data(as_text=True), id_formulaire=FORMULAIRE)['reste_affiche'] == '3800'

def test_un_refus_en_navigation_unifiee_garde_la_saisie(app_test, db_test):
    _semer(db_test, 240000, 244800)
    champs = _champs_forges(4800)
    champs['montant'] = '99,00'
    reponse = app_test.post(URL, data=champs, headers={'X-Navigation-Unifiee': '1'})
    assert reponse.status_code == 422 and reponse.get_json()['etat'] == 'refus'
    assert '99,00' in reponse.get_json()['formulaire_html']
    _rien_d_ecrit(db_test)

def test_archiver_un_dossier_paye_est_refuse(app_test, db_test):
    _semer(db_test, 240000, 244800)
    _payer(app_test, '30,00', '2026-05-05')
    url = f'/regularisation/{REG}/supprimer'

    reponse = app_test.post(url, data={}, follow_redirects=True)

    assert "Retirez d'abord le paiement noté." in _texte(reponse)
    assert _sql(db_test, 'SELECT archive FROM regularisations_charges WHERE id_reg = ?', (REG,))[0]['archive'] == 0
    (p,) = _paiements(db_test)
    app_test.post(f'{URL}/{p["id"]}/annuler', data={})
    app_test.post(url, data={})
    assert _sql(db_test, 'SELECT archive FROM regularisations_charges WHERE id_reg = ?', (REG,))[0]['archive'] == 1

def _toutes_les_tables(conn):
    noms = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT IN "
                                       "('regularisation_paiements', 'sqlite_sequence') ORDER BY name")]
    return {n: (conn.execute('SELECT sql FROM sqlite_master WHERE name = ?', (n,)).fetchone()[0],
                sorted(map(repr, conn.execute(f'SELECT * FROM "{n}"').fetchall()))) for n in noms}

def test_migration_sur_une_base_d_avant_et_rejouee(db_test):
    from db.regularisation_paiements import MIGRATION_ID, migrer_regularisation_paiements
    from db.schema import MIGRATIONS_VERSIONNEES
    assert [m[1:] for m in MIGRATIONS_VERSIONNEES if m[0] == MIGRATION_ID] == [(migrer_regularisation_paiements, False)]
    _semer(db_test, 240000, 244800)
    conn = sqlite3.connect(db_test)
    try:
        conn.execute('DROP TABLE regularisation_paiements')
        avant = _toutes_les_tables(conn)
        migrer_regularisation_paiements(conn)
        schema = conn.execute("SELECT sql FROM sqlite_master WHERE tbl_name = 'regularisation_paiements' "
                              "ORDER BY name").fetchall()
        migrer_regularisation_paiements(conn)
        conn.commit()
        assert conn.execute("SELECT sql FROM sqlite_master WHERE tbl_name = 'regularisation_paiements' "
                            "ORDER BY name").fetchall() == schema
        assert _toutes_les_tables(conn) == avant
        assert conn.execute('SELECT COUNT(*) FROM regularisation_paiements').fetchone()[0] == 0
    finally:
        conn.close()

def test_la_table_refuse_montant_nul_sens_inconnu_et_ligne_de_banque_reprise(db_test):
    conn = sqlite3.connect(db_test)
    ajout = ('INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, id_ligne_bancaire, '
             'date_annulation) VALUES (?, ?, ?, ?, ?, ?)')
    try:
        for sens, montant in (('recu', 0), ('recu', -1), ('autre', 100)):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(ajout, ('R', '2026-05-05', sens, montant, None, ''))
        conn.execute(ajout, ('R', '2026-05-05', 'recu', 100, None, ''))
        conn.execute(ajout, ('R', '2026-05-05', 'recu', 100, None, ''))
        conn.execute(ajout, ('R', '2026-05-05', 'recu', 100, 'L1', '2026-05-06'))
        conn.execute(ajout, ('R', '2026-05-05', 'rendu', 100, 'L1', ''))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(ajout, ('S', '2026-05-05', 'recu', 100, 'L1', ''))
    finally:
        conn.close()

def _requetes_de_paiements(app_test, monkeypatch):
    import db.core
    origine = db.core.get_db
    requetes = []

    def tracer():
        conn = origine()
        conn.set_trace_callback(requetes.append)
        return conn

    with monkeypatch.context() as correctif:
        correctif.setattr(db.core, 'get_db', tracer)
        page = _page(app_test, LISTE).get_data(as_text=True)
    return len([r for r in requetes if 'regularisation_paiements' in r]), len(requetes), page

def _requetes_sans_les_paiements(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.locatif.regularisations as ecran
    with monkeypatch.context() as correctif:
        correctif.setattr(ecran, 'avec_paiements', lambda regs: regs)
        return _requetes_de_paiements(app_test, monkeypatch)[1]

def test_la_liste_lit_les_paiements_en_une_requete(app_test, db_test, monkeypatch):
    def semer(debut, fin):
        for i in range(debut, fin):
            loc = f'LOC-PAYEE-{i:02d}'
            _semer(db_test, 240000, 244800, loc=loc, nom=f'NOMBRE{i:02d}')
            _sql(db_test, "INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, date_annulation) "
                          "VALUES (?, '2026-05-05', 'recu', 1000, '')", (f'REG-{ANNEE}-{loc}',))

    semer(0, 3)
    _page(app_test, LISTE)
    avec_trois, total_trois, page = _requetes_de_paiements(app_test, monkeypatch)
    assert page.count('data-testid="paiement-regul"') == 3
    assert total_trois - _requetes_sans_les_paiements(app_test, monkeypatch) == 2
    semer(3, 12)
    avec_douze, total_douze, page = _requetes_de_paiements(app_test, monkeypatch)
    assert page.count('data-testid="paiement-regul"') == 12
    assert total_douze - _requetes_sans_les_paiements(app_test, monkeypatch) == 2
    assert avec_trois == avec_douze == 1

PARTI_REG = f'REG-2026-{PARTI}'
PAGE_PARTI = f'/regularisation/{PARTI_REG}/paiement'
BILAN = f'/locataires/{PARTI}/sortie/bilan'
SOC_PARTI = 'soc_s'
CONTIENT_DEJA = ("La retenue sur le dépôt contient déjà cette régularisation. Si le locataire vous l'a aussi payée, "
                 "corrigez d'abord la retenue.")
TIENT_DEJA = 'La retenue sur le dépôt tient déjà compte de ce trop-perçu.'
CORRIGEZ = "Corrigez d'abord la restitution du dépôt."
QUESTION = 'Le logiciel compte déjà la régularisation'

def _eur(centimes):
    return f'{centimes / 100:.2f}'

def _dossier_regul(db, annee, appelees, reelles, *, statut='Régularisé', envoi=''):
    _executer(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, "
                  "ecart, statut, date_reg, date_envoi_decompte, statut_rapprochement, archive) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, '2026-11-01', ?, 'non_rapproche', 0)",
              (f'REG-{annee}-{PARTI}', annee, PARTI, appelees, reelles, reelles - appelees, statut, envoi))

PHRASE = 'Provision sur charges, en attendant les comptes de la copropriété'

def _partir_c2(client, db, *, depot=64000, case=0, autres=0, charges=128745, statut='Régularisé', envoi='',
               restitution=True):
    """Documentation retirée de la version publique."""
    _locataire(db, entree='2026-01-01', loyer=64000, charges=9000, depot=depot)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR'")
    for mois in range(1, 11):
        generer_flux_mensuels(f'2026-{mois:02d}')
        _executer(db, "UPDATE flux_financiers SET total_encaisse_reel = total_appele, statut_paiement = 'Soldé', "
                      "date_encaissement = mois_facturation || '-05' WHERE mois_facturation = ?", (f'2026-{mois:02d}',))
    _dossier_regul(db, 2026, 90000, charges, statut=statut, envoi=envoi)
    client.post(f'/locataires/{PARTI}/sortie', data=_envoi_du_10_mai(
        date_sortie='2026-10-31', date_proposee='2026-10-31', remise_cles='2026-10-31', dg_loyers=_eur(case),
        retenue_proposee=_eur(case), dg_autres=_eur(autres), dg_montant=_eur(depot), statut_dg='Restitué',
        date_restitution='2026-11-05', autre_somme='1' if autres else ''))
    assert _lire(db, 'SELECT statut_locataire FROM locataires')[0]['statut_locataire'] == 'Sorti'
    assert _lire(db, 'SELECT retenue_loyers, retenue_autres, montant_restitue FROM restitutions_dg') == [
        {'retenue_loyers': case, 'retenue_autres': autres, 'montant_restitue': depot - case - autres}]
    if not restitution:
        _executer(db, 'DELETE FROM restitutions_dg')
    flux = _stc()['bilan_flux']
    assert (flux['total_appele'], flux['total_encaisse'], flux['total_du'], flux['credit']) == (730000, 730000, 0, 0)

def _impaye_d_octobre(db, centimes):
    _executer(db, "UPDATE flux_financiers SET total_encaisse_reel = total_appele - ?, statut_paiement = 'Partiel' "
                  "WHERE mois_facturation = '2026-10'", (centimes,))

def _stc():
    from db.operations import calculer_solde_tout_compte
    return calculer_solde_tout_compte(PARTI, '2026-10-31')

def _solde_de_sortie():
    """Documentation retirée de la version publique."""
    stc = _stc()
    return (stc['synthese']['solde_final'], stc['synthese']['sens'], stc['regularisation']['montant_regul'])

def _ligne_225():
    from db.constats_charges import proposer_depart
    return proposer_depart(PARTI, 2026)['proposition']

def _constater(montant):
    from db.constats_charges import enregistrer_constat
    enregistrer_constat(SOC_PARTI, 2026, 'depart', montant, id_locataire=PARTI)

def _constat():
    """Documentation retirée de la version publique."""
    from db.constats_charges import carte_constats
    carte = carte_constats(SOC_PARTI, 2026)
    return carte['total'], _lisse(carte['valides'][0]['a_revoir'])

def _payer_parti(client, montant, jour):
    champs = _champs(_page(client, PAGE_PARTI).get_data(as_text=True), id_formulaire=FORMULAIRE)
    champs.update({'montant': montant, 'date_paiement': jour, 'moyen': 'Virement'})
    return _envoyer(client, champs, PAGE_PARTI)

def _forcer(client, montant, reste_affiche):
    """Documentation retirée de la version publique."""
    champs = {**_champs_forges(reste_affiche), 'montant': montant}
    return _envoyer(client, champs, PAGE_PARTI)

def _noter_en_base(db, centimes, jour, sens='recu', id_reg=PARTI_REG):
    """Documentation retirée de la version publique."""
    _executer(db, "INSERT INTO regularisation_paiements (id_reg, date_paiement, sens, montant, date_annulation) "
                  "VALUES (?, ?, ?, ?, '')", (id_reg, jour, sens, centimes))

def _phrase_anciennes(liste):
    return _lisse(f'Régularisations plus anciennes, pas dans ce solde. Reste sans paiement noté : {liste}.')

def _lu(client, url):
    return _texte(_page(client, url))

def _lu_pdf(client, moteur):
    assert client.get(f'{BILAN}/pdf').status_code == 200
    return ' '.join(BeautifulSoup(unescape(moteur[-1]), 'html.parser').get_text(' ').split())

def _liens(client, url):
    soupe = BeautifulSoup(_page(client, url).get_data(as_text=True), 'html.parser')
    return [a['href'] for a in soupe.find_all('a', href=True)]

def _doit(centimes):
    return _lisse(f'Le locataire doit un complément de charges de {montant_fr(centimes)}.')

def _moins(centimes):
    return _lisse(f'− {montant_fr(centimes)}')

def test_sans_aucun_paiement_tout_est_comme_avant(app_test, db_test, moteur_pdf):  # noqa: F811
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test)

    assert _solde_de_sortie() == (-38745, 'locataire_doit', 38745)
    assert _stc()['retenues_dg']['retenue_loyers'] == 0
    bilan = _lu(app_test, BILAN)
    pdf = _lu_pdf(app_test, moteur_pdf)
    for texte in (bilan, pdf):
        assert 'Payé le' not in texte and 'Complément de charges payé' not in texte
        assert 'plus anciennes' not in texte
    assert _doit(38745) in bilan and _lisse(montant_fr(38745)) in pdf
    lettre = _lu(app_test, f'/dg/{PARTI}/lettre')
    assert _lisse(montant_fr(64000)) in lettre and _lisse(montant_fr(38745)) not in lettre
    assert _ligne_225() == 38745
    carte = _lu(app_test, f'/fiscal/2072/{SOC_PARTI}?annee=2026')
    assert _lisse(f'Proposé : {montant_fr(38745)} = charges réelles {montant_fr(128745)}') in carte
    assert 'compléments payés' not in carte and 'trop-perçus rendus' not in carte
    relance = app_test.get(f'/relances/{PARTI}', follow_redirects=True)
    texte, retenue = _texte(relance), _lisse(f"Régularisation de {montant_fr(38745)} non réclamée : envoyez d'abord le décompte.")
    assert relance.status_code == 200 and texte.count(retenue) == 1
    assert 'Aucune somme due : pas de lettre de relance.' in texte
    assert _lisse(montant_fr(38745)) not in texte.replace(retenue, '')

def test_s1_paye_en_entier(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir_c2(app_test, db_test)

    _payer_parti(app_test, '387,45', '2026-11-20')

    assert _solde_de_sortie() == (0, 'solde', 0)
    assert _ligne_225() == 0
    for texte in (_lu(app_test, BILAN), _lu_pdf(app_test, moteur_pdf)):
        assert 'Payé le 20/11/2026' in texte and _moins(38745) in texte
        assert 'Complément de charges payé.' in texte and 'Le locataire doit un complément' not in texte
        assert 'Noter le paiement' not in texte

def test_s2_paye_en_partie(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir_c2(app_test, db_test)

    _payer_parti(app_test, '200,00', '2026-12-10')

    assert _solde_de_sortie() == (-18745, 'locataire_doit', 18745)
    stc = _stc()['regularisation']
    assert (stc['paye'], stc['ecart_compte'], stc['ecart']) == (20000, 38745, 38745)
    assert _ligne_225() == 18745
    bilan, pdf = _lu(app_test, BILAN), _lu_pdf(app_test, moteur_pdf)
    for texte in (bilan, pdf):
        assert 'Payé le 10/12/2026' in texte and _moins(20000) in texte
    assert _doit(18745) in bilan and _lisse(montant_fr(18745)) in pdf
    assert f'Reste {_lisse(montant_fr(18745))}' in bilan
    assert 'Noter le paiement' in bilan and 'Noter le paiement' not in pdf
    assert PAGE_PARTI in ' '.join(_liens(app_test, BILAN))
    sortie = _lu(app_test, f'/locataires/{PARTI}/sortie')
    assert _lisse(f'Reste de la régularisation {montant_fr(18745)}') in sortie

def test_s3_le_solde_paye_l_annee_suivante_ne_change_pas_la_ligne_225(app_test, db_test):
    _partir_c2(app_test, db_test)
    _payer_parti(app_test, '200,00', '2026-12-10')
    _noter_en_base(db_test, 18745, '2027-03-15')
    phrase = ('Cette somme a été déduite en 2026. Son traitement fiscal en 2027 est à confirmer par votre cabinet.')

    assert _solde_de_sortie() == (0, 'solde', 0)
    assert _ligne_225() == 18745
    assert phrase not in _lu(app_test, PAGE_PARTI)

    _constater(18745)

    assert phrase in _lu(app_test, PAGE_PARTI)
    assert _constat() == (18745, '')

@pytest.mark.parametrize('jour, ligne_225', [('2026-12-31', 0), ('2027-01-01', 38745)])
def test_s4_la_ligne_225_s_arrete_au_31_decembre_du_depart(app_test, db_test, jour, ligne_225):
    _partir_c2(app_test, db_test)

    _noter_en_base(db_test, 38745, jour)

    assert _solde_de_sortie() == (0, 'solde', 0)
    assert _ligne_225() == ligne_225

def test_s5_le_depot_a_deja_paye(app_test, db_test):
    _partir_c2(app_test, db_test, case=38745)
    assert _solde_de_sortie() == (0, 'solde', 38745)
    page = _page(app_test, PAGE_PARTI).get_data(as_text=True)
    assert CONTIENT_DEJA in _lisse(unescape(page)) and f'id="{FORMULAIRE}"' not in page
    assert any(lien.startswith(f'/dg/{PARTI}') for lien in _liens(app_test, PAGE_PARTI))

    reponse = _forcer(app_test, '1,00', 38745)

    assert CONTIENT_DEJA in _texte(reponse)
    _rien_d_ecrit(db_test)
    assert 'gardés en trop' not in _lu(app_test, BILAN)
    assert _ligne_225() == 38745
    soupe = BeautifulSoup(_page(app_test, '/regularisation?annee=2026').get_data(as_text=True), 'html.parser')
    ligne = next(tr for tr in soupe.find_all('tr') if 'Fictif Martin' in tr.get_text(' '))
    assert ligne.find(attrs={'data-testid': 'geste-paiement-regul'}) is None
    lien = ligne.find('a', string=lambda t: t and 'Voir le solde de sortie' in t)
    assert lien is not None and lien['href'].startswith(BILAN)

def test_s6_au_plus_ce_que_la_retenue_ne_contient_pas(app_test, db_test):
    _partir_c2(app_test, db_test, case=30000)
    assert _solde_de_sortie() == (-8745, 'locataire_doit', 38745)
    assert _ligne_225() == 38745
    formulaire = _champs(_page(app_test, PAGE_PARTI).get_data(as_text=True), id_formulaire=FORMULAIRE)
    assert formulaire['montant'] == '87,45'
    assert _lisse(f'Dont {montant_fr(30000)} déjà retenus sur le dépôt.') in _lu(app_test, PAGE_PARTI)

    assert CONTIENT_DEJA in _texte(_forcer(app_test, '87,46', 38745))
    _rien_d_ecrit(db_test)

    _payer_parti(app_test, '87,45', '2026-11-20')

    assert [p['montant'] for p in _paiements(db_test)] == [8745]
    assert _solde_de_sortie() == (0, 'solde', 30000)
    assert _ligne_225() == 30000

def test_s6bis_la_retenue_tient_deja_compte_du_trop_percu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=6500, charges=86500)
    _impaye_d_octobre(db_test, 10000)
    assert _solde_de_sortie() == (0, 'solde', -3500)

    reponse = _forcer(app_test, '35,00', -3500)

    assert TIENT_DEJA in _texte(reponse)
    _rien_d_ecrit(db_test)
    assert _solde_de_sortie() == (0, 'solde', -3500)

def test_s6ter_le_trop_percu_encore_du_se_note(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=10000, charges=86500)
    _impaye_d_octobre(db_test, 10000)
    assert _solde_de_sortie() == (3500, 'bailleur_doit', -3500)

    _payer_parti(app_test, '35,00', '2026-11-20')

    assert [(p['sens'], p['montant']) for p in _paiements(db_test)] == [('rendu', 3500)]
    assert _solde_de_sortie() == (0, 'solde', 0)

def test_s6quater_paye_avant_la_restitution(app_test, db_test):
    _partir_c2(app_test, db_test, restitution=False)
    _payer_parti(app_test, '200,00', '2026-11-10')

    _enregistrer(app_test, '187.45', statut='Restitué', depot='640.00')

    assert _lire(db_test, 'SELECT retenue_loyers, montant_restitue FROM restitutions_dg') == [
        {'retenue_loyers': 18745, 'montant_restitue': 45255}]
    assert _solde_de_sortie() == (0, 'solde', 18745)
    assert 'gardés en trop' not in _lu(app_test, BILAN)
    assert _ligne_225() == 18745

def test_s6quinquies_l_ecart_change_apres_la_retenue(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, depot=80000, case=16000, charges=97699)
    assert _solde_de_sortie() == (8301, 'bailleur_doit', 7699)
    assert CONTIENT_DEJA in _texte(_forcer(app_test, '1,00', 7699))
    _rien_d_ecrit(db_test)
    assert _ligne_225() == 7699

    _executer(db_test, 'UPDATE regularisations_charges SET charges_reelles = 82500, ecart = -7500')

    assert _solde_de_sortie() == (23500, 'bailleur_doit', -7500)
    formulaire = _champs(_page(app_test, PAGE_PARTI).get_data(as_text=True), id_formulaire=FORMULAIRE)
    assert formulaire['montant'] == '75,00'
    _payer_parti(app_test, '75,00', '2026-11-20')
    assert _solde_de_sortie() == (16000, 'bailleur_doit', 0)
    assert _ligne_225() == 0

def test_s7_trop_percu_rendu(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir_c2(app_test, db_test, charges=86500)
    assert _solde_de_sortie() == (3500, 'bailleur_doit', -3500)
    assert _ligne_225() == 0

    _payer_parti(app_test, '35,00', '2026-11-20')

    assert _solde_de_sortie() == (0, 'solde', 0)
    assert _ligne_225() == 0
    for texte in (_lu(app_test, BILAN), _lu_pdf(app_test, moteur_pdf)):
        assert 'Rendu le 20/11/2026' in texte and 'Trop-perçu rendu.' in texte
        assert 'Trop-perçu de charges :' not in texte

def test_s8_une_annee_plus_ancienne_est_nommee_a_l_ecran_seulement(app_test, db_test, moteur_pdf):  # noqa: F811
    _partir_c2(app_test, db_test)
    _dossier_regul(db_test, 2025, 0, 15000)
    phrase = _phrase_anciennes(f'2025 ({montant_fr(15000)})')

    assert _solde_de_sortie() == (-38745, 'locataire_doit', 38745)
    assert _ligne_225() == 53745
    assert phrase in _lu(app_test, BILAN)
    assert 'plus anciennes' not in _lu_pdf(app_test, moteur_pdf)

def test_s9_decompte_envoye_pas_arrete_la_provision_reste(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=12800, charges=95000, statut='A régulariser', envoi='2026-11-15')
    app_test.post(f'/dg/{PARTI}', data={
        'montant_dg': '640.00', 'retenue_loyers': '128.00', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': '0', 'motif_deductions': PHRASE, 'statut': 'Restitué', 'date_remise_cles': '2026-10-31',
        'date_restitution': '2026-11-05'})
    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2
    assert _stc()['retenues_dg']['provision_gardee'] == 7800
    avant = _solde_de_sortie()
    assert avant == (0, 'solde', 5000)

    reponse = _forcer(app_test, '1,00', 5000)

    assert ARRETEZ in _texte(reponse)
    _rien_d_ecrit(db_test)
    assert _solde_de_sortie() == avant and _stc()['retenues_dg']['provision_gardee'] == 7800

def test_s10_le_constat_valide_est_a_revoir_apres_un_paiement(app_test, db_test):
    _partir_c2(app_test, db_test)
    _constater(38745)
    assert _constat() == (38745, '')

    _payer_parti(app_test, '387,45', '2026-11-20')

    assert _constat() == (38745, _lisse(f'{montant_fr(38745)} payés depuis'))
    assert _ligne_225() == 0
    _constater(0)
    assert _constat() == (0, '')

def _reponse_gardee(db):
    return _lire(db, 'SELECT regularisation_dite_a_part FROM restitutions_dg ORDER BY rowid DESC LIMIT 1')[0][
        'regularisation_dite_a_part']

def test_s11_un_paiement_ne_rouvre_pas_la_question(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, autres=38745)
    assert _reponse_gardee(db_test) == 38745

    _payer_parti(app_test, '200,00', '2026-12-10')

    assert _stc()['synthese']['question'] is None
    assert QUESTION not in _lu(app_test, BILAN) and QUESTION not in _lu(app_test, f'/dg/{PARTI}')
    app_test.post(f'/dg/{PARTI}', data={
        'montant_dg': '640.00', 'retenue_loyers': '0', 'retenue_degradations': '0', 'retenue_nettoyage': '0',
        'retenue_autres': '387.45', 'motif_deductions': 'Autre somme fictive', 'statut': 'Restitué',
        'date_remise_cles': '2026-10-31', 'date_restitution': '2026-11-06', 'somme_mal_notee': '1'})
    assert len(_lire(db_test, 'SELECT 1 FROM restitutions_dg')) == 2
    assert _reponse_gardee(db_test) == 38745
    assert QUESTION not in _lu(app_test, BILAN)

def test_s11_la_reponse_donnee_apres_un_paiement_porte_sur_l_ecart(app_test, db_test):
    _partir_c2(app_test, db_test, autres=38745)
    _executer(db_test, 'UPDATE restitutions_dg SET regularisation_dite_a_part = NULL')
    _noter_en_base(db_test, 20000, '2026-12-10')
    assert QUESTION in _lu(app_test, BILAN)

    app_test.post(f'/dg/{PARTI}/autre-somme')

    assert _reponse_gardee(db_test) == 38745
    assert QUESTION not in _lu(app_test, BILAN)

@pytest.mark.parametrize('defaut', ['question_ouverte', 'retenues_non_detaillees'])
def test_restitution_a_corriger_aucun_paiement(app_test, db_test, defaut):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=10000, autres=28745)
    if defaut == 'question_ouverte':
        _executer(db_test, 'UPDATE restitutions_dg SET regularisation_dite_a_part = NULL')
    else:
        _executer(db_test, 'UPDATE restitutions_dg SET montant_restitue = 0')

    page = _page(app_test, PAGE_PARTI).get_data(as_text=True)
    assert CORRIGEZ in _lisse(unescape(page)) and f'id="{FORMULAIRE}"' not in page
    reponse = _forcer(app_test, '1,00', 38745)

    assert CORRIGEZ in _texte(reponse)
    _rien_d_ecrit(db_test)

def test_s12_sans_restitution_la_retenue_proposee_est_le_reste(app_test, db_test):
    _partir_c2(app_test, db_test, restitution=False)
    assert _stc()['retenues_dg']['retenue_loyers'] == 38745

    _payer_parti(app_test, '200,00', '2026-11-10')

    assert _stc()['retenues_dg']['retenue_loyers'] == 18745
    assert _solde_de_sortie() == (45255, 'bailleur_doit', 18745)
    assert _ligne_225() == 18745

def test_un_versement_en_trop_sur_un_loyer_est_signale_sans_bloquer(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, charges=105000)
    phrase = _lisse(f'Le compte porte déjà {montant_fr(15000)} versés en trop. Est-ce ce paiement, noté sur un loyer ?')
    assert phrase not in _lu(app_test, PAGE_PARTI)

    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel = total_appele + 15000 "
                       "WHERE mois_facturation = '2026-10'")

    soupe = BeautifulSoup(_page(app_test, PAGE_PARTI).get_data(as_text=True), 'html.parser')
    alerte = soupe.find(attrs={'data-testid': 'avertissement-versement-loyer'})
    assert alerte is not None and phrase in _lisse(alerte.get_text(' '))
    assert any(PARTI in a['href'] for a in alerte.find_all('a', href=True))
    _payer_parti(app_test, '150,00', '2026-11-20')
    assert [p['montant'] for p in _paiements(db_test)] == [15000]

def _evenements_de_regul(bien='bien_s'):
    from db.timeline import get_timeline_bien
    return [(e['date'], e['libelle']) for e in get_timeline_bien(bien) if 'Régularisation 2026 ' in e['libelle']]

@pytest.mark.parametrize('charges, montant, mot', [(128745, '200,00', 'payée'), (86500, '35,00', 'rendue')])
def test_chronologie_un_evenement_par_paiement_actif(app_test, db_test, charges, montant, mot):
    _partir_c2(app_test, db_test, charges=charges)
    assert _evenements_de_regul() == []
    _payer_parti(app_test, montant, '2026-12-10')

    (jour, libelle), = _evenements_de_regul()

    assert jour == '2026-12-10' and libelle.startswith(f'Régularisation 2026 {mot}')
    _executer(db_test, "UPDATE regularisation_paiements SET date_annulation = '2026-12-11T10:00:00'")
    assert _evenements_de_regul() == []

def test_export_excel_paye_et_reste(app_test, db_test):
    _partir_c2(app_test, db_test)
    _payer_parti(app_test, '200,00', '2026-12-10')

    reponse = app_test.get('/export/excel')

    assert reponse.status_code == 200
    classeur = load_workbook(BytesIO(reponse.data), read_only=True)
    lignes = next(list(f.iter_rows(values_only=True)) for f in classeur.worksheets
                  if f.title.startswith('Régul'))
    entetes, valeurs = list(lignes[0]), list(lignes[1])
    assert entetes[:9] == ['ID Reg', 'Année', 'Locataire', 'Bien', 'Charges appelées (€)', 'Charges réelles (€)',
                           'Écart (€)', 'Statut', 'Notes']
    assert entetes[9:] == ['Payé (€)', 'Reste (€)']
    assert [round(float(v), 2) for v in valeurs[9:]] == [200.0, 187.45]

REG_2025 = f'REG-2025-{PARTI}'
PAGE_2025 = f'/regularisation/{REG_2025}/paiement'

def _noter_2025(client, montant):
    champs = _champs(_page(client, PAGE_2025).get_data(as_text=True), id_formulaire=FORMULAIRE)
    champs.update({'montant': montant, 'date_paiement': '2026-11-20', 'moyen': 'Virement'})
    return _envoyer(client, champs, PAGE_2025)

@pytest.mark.parametrize('appelees, reelles, paye, liste', [
    (0, 15000, 10000, f'2025 ({montant_fr(5000)})'),
    (10000, 6500, 0, f'2025 ({montant_fr(3500)} à lui rendre)'),
], ids=['paye_en_partie', 'trop_percu'])
def test_annee_ancienne_le_reste_et_le_trop_percu(app_test, db_test, appelees, reelles, paye, liste):
    _partir_c2(app_test, db_test)
    _dossier_regul(db_test, 2025, appelees, reelles)
    if paye:
        _noter_en_base(db_test, paye, '2026-06-01', id_reg=REG_2025)

    assert _phrase_anciennes(liste) in _lu(app_test, BILAN)

def test_un_trop_percu_rendu_apres_le_31_decembre_n_a_pas_ete_deduit(app_test, db_test):
    _partir_c2(app_test, db_test, charges=86500)
    _noter_en_base(db_test, 3500, '2027-03-15', sens='rendu')
    _constater(100)

    assert 'à confirmer par votre cabinet' not in _lu(app_test, PAGE_PARTI)

def test_constat_a_zero_aucune_phrase_du_cabinet(app_test, db_test):
    _partir_c2(app_test, db_test)
    _noter_en_base(db_test, 18745, '2027-03-15')
    _constater(0)

    assert 'à confirmer par votre cabinet' not in _lu(app_test, PAGE_PARTI)

def _ligne_du_parti(client, annee):
    soupe = BeautifulSoup(_page(client, f'/regularisation?annee={annee}').get_data(as_text=True), 'html.parser')
    return next(tr for tr in soupe.find_all('tr') if 'Fictif Martin' in tr.get_text(' '))

def test_le_dossier_d_une_annee_plus_ancienne_garde_son_bouton(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=38745)
    _dossier_regul(db_test, 2025, 0, 15000)
    ancienne, depart = _ligne_du_parti(app_test, 2025), _ligne_du_parti(app_test, 2026)
    assert ancienne.find(attrs={'data-testid': 'geste-paiement-regul'}).get_text(strip=True) == 'Noter le paiement'
    assert 'Voir le solde de sortie' not in ancienne.get_text(' ')
    assert depart.find(attrs={'data-testid': 'geste-paiement-regul'}) is None
    assert 'Voir le solde de sortie' in depart.get_text(' ')
    avant = _solde_de_sortie()

    _noter_2025(app_test, '150,00')

    assert [(p['id_reg'], p['montant']) for p in _paiements(db_test)] == [(REG_2025, 15000)]
    assert _solde_de_sortie() == avant == (0, 'solde', 38745)

@pytest.mark.parametrize('source, annee', [('historique', 2027), ('remise_des_cles', 2027), ('fin_de_bail', 2028)])
def test_l_annee_de_la_liste_est_celle_de_la_sortie_proposee(app_test, db_test, source, annee):
    from db.operations import date_sortie_proposee
    from db.regularisation_paiements import _annees_des_partis_avec_retenue
    _partir_c2(app_test, db_test, case=38745)
    if source == 'historique':
        _executer(db_test, "UPDATE historique_occupation SET date_fin = '2027-03-31'")
    else:
        _executer(db_test, 'DELETE FROM historique_occupation')
    if source == 'remise_des_cles':
        _executer(db_test, "UPDATE restitutions_dg SET date_remise_cles = '2027-01-15'")
    if source == 'fin_de_bail':
        _executer(db_test, "UPDATE restitutions_dg SET date_remise_cles = ''")
        _executer(db_test, "UPDATE locataires SET date_expiration_bail = '2028-06-30'")

    assert int(date_sortie_proposee(PARTI)[:4]) == annee
    assert _annees_des_partis_avec_retenue([PARTI]) == {PARTI: annee}

def test_225_un_trop_percu_d_une_autre_annee_rendu_a_temps(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test)
    _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                       "charges_appelees, total_appele, total_encaisse_reel, statut_paiement, date_encaissement) "
                       "VALUES ('FLX-2025', '2025-12', ?, 0, 10000, 10000, 10000, 'Soldé', '2025-12-05')", (PARTI,))
    _dossier_regul(db_test, 2025, 10000, 6500)
    assert _ligne_225() == 35245

    _noter_2025(app_test, '35,00')

    assert _ligne_225() == 38745
    assert _lisse(f'+ trop-perçus rendus {montant_fr(3500)}') in _lu(app_test, f'/fiscal/2072/{SOC_PARTI}?annee=2026')

def test_bilan_sans_bouton_quand_le_depot_ne_laisse_rien(app_test, db_test):
    _partir_c2(app_test, db_test, case=38745)

    soupe = BeautifulSoup(_page(app_test, BILAN).get_data(as_text=True), 'html.parser')

    assert soupe.find(attrs={'data-testid': 'geste-paiement-regul'}) is None

def test_pas_d_avertissement_pour_un_versement_en_trop_different_du_reste(app_test, db_test):
    _partir_c2(app_test, db_test, charges=105000)
    _executer(db_test, "UPDATE flux_financiers SET total_encaisse_reel = total_appele + 15001 "
                       "WHERE mois_facturation = '2026-10'")

    assert 'versés en trop' not in _lu(app_test, PAGE_PARTI)

def test_la_page_dit_la_part_du_trop_percu_deja_comptee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test, case=8000, charges=86500)
    _impaye_d_octobre(db_test, 10000)

    assert _lisse(f'Dont {montant_fr(2000)} déjà comptés dans la retenue sur le dépôt.') in _lu(app_test, PAGE_PARTI)
    formulaire = _champs(_page(app_test, PAGE_PARTI).get_data(as_text=True), id_formulaire=FORMULAIRE)
    assert formulaire['montant'] == '15,00'
