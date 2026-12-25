"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

import db.paye_par_locataire as paye
import services.mention_decompte as mention
from db.core import get_db_context
from db.paye_par_locataire import MODE, PHRASE_NOTES
from db.fiscal import get_synthese_fiscale_v2
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.refs_2072 import get_synthese_2072
from db.fiscal.synthese_2044 import get_synthese_2044
from db.loyers import generer_flux_mensuels
from db.operations import tenter_rapprochement_auto
from db.quittances_presentation import montant_signe_fr
from db.rapports_gestion import get_donnees_rapport_mensuel
from services.comptabilite_controle import synthese_bien, synthese_entite
from services.export_paiements_comptable import lire_paiements
from tests.test_banque_trim import _jour_simule
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire
from tests.test_v11_regul_guide import _champs

SOC = 'soc_s'
BIEN = 'bien_s'
MOIS = '2026-10'
JOUR = '2026-10-03'

def _semer(db, mois=MOIS):
    _locataire(db, entree='2026-10-01', loyer=61100, charges=4700)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR', forme_juridique = 'SCI'")
    generer_flux_mensuels(mois)
    (flux,) = _lire(db, 'SELECT id_transaction, total_appele FROM flux_financiers WHERE mois_facturation = ?', (mois,))
    assert flux['total_appele'] == 65800
    return flux['id_transaction']

def _noter_le_paiement(client, id_transaction, **autres):
    """Documentation retirée de la version publique."""
    adresse = f'/flux/{id_transaction}/paiement'
    champs = {nom: valeurs[0] for nom, valeurs in
              _champs(client.get(adresse).get_data(as_text=True), contient='soumission_paiement').items()}
    champs.update(autres)
    reponse = client.post(adresse, data=champs, follow_redirects=True)
    assert reponse.status_code == 200
    return reponse

def _saisir_la_depense(client, **autres):
    """Documentation retirée de la version publique."""
    champs = {'date_depense': JOUR, 'montant': '45.30', 'categorie': 'Travaux / Entretien',
              'nature_travaux': 'entretien_reparation', 'libelle': 'Ampoules du hall', 'fournisseur': 'Droguerie Fictive',
              'reference': 'F-1', 'id_societe': SOC, 'id_bien': BIEN, 'recuperable': '0', 'paye_par_choix': 'tiers',
              'payeur_libelle': 'Fictif Martin', **autres}
    reponse = client.post('/depenses/ajouter', data=champs)
    assert reponse.status_code == 302, reponse.get_data(as_text=True)

def _cases_de_l_avis(client, mois=MOIS):
    """Documentation retirée de la version publique."""
    page = client.get(f'/avis/{LOC}?mois={mois}')
    assert page.status_code == 200
    tableau = BeautifulSoup(page.get_data(as_text=True), 'html.parser').find('table', class_='bilan')
    return [case.get_text(strip=True) for case in tableau.find_all('td')]

def _ligne_de_releve(db, id_ligne, montant, sens, jour='2026-10-05', libelle='VIR LOYER OCTOBRE'):
    _executer(db, "INSERT INTO releve_bancaire (id_ligne, date_operation, libelle, montant, sens, id_societe, statut, "
                  "id_transaction, id_transaction_matched) VALUES (?, ?, ?, ?, ?, ?, 'Non rapproché', '', '')",
              (id_ligne, jour, libelle, montant, sens, SOC))

def _messages(client):
    with client.session_transaction() as session:
        return list(session.get('_flashes', []))

def _relier(client, id_ligne, id_transaction):
    """Documentation retirée de la version publique."""
    avant = len(_messages(client))
    reponse = client.post(f'/rapprochement/{id_ligne}/matcher', data={'id_transaction': id_transaction, 'id_societe': SOC})
    assert reponse.status_code == 302
    assert [texte for genre, texte in _messages(client)[avant:] if genre != 'success'] == []

def _solde(totaux):
    return (totaux['total_entrant_centimes'], totaux['total_sortant_centimes'], totaux['solde_centimes'])

def test_temoin_le_locataire_a_paye_pour_le_bailleur(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db_test)
    _noter_le_paiement(app_test, id_transaction, montant='45.30', date_paiement=JOUR, mode_paiement='',
                       notes='Ampoules du hall')
    _saisir_la_depense(app_test)
    assert [d['montant_paye'] for d in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')] == [4530]
    assert _cases_de_l_avis(app_test) == [montant_signe_fr(c) for c in (0, 65800, 65800, 4530, 61270)]

    _ligne_de_releve(db_test, 'L1', 61270, 'credit')
    _ligne_de_releve(db_test, 'L2', -4530, 'debit', libelle='PRLV DIVERS')
    with get_db_context() as conn:
        tenter_rapprochement_auto(conn, id_societe=SOC)

    assert [(l['id_ligne'], l['statut']) for l in _lire(db_test, 'SELECT id_ligne, statut FROM releve_bancaire ORDER BY id_ligne')] \
        == [('L1', 'Non rapproché'), ('L2', 'Non rapproché')]
    (depense,) = _lire(db_test, 'SELECT paye_par, rapproche FROM depenses')
    assert (depense['paye_par'], depense['rapproche']) == ('tiers', 0)
    _relier(app_test, 'L1', id_transaction)

    (ligne,) = _lire(db_test, "SELECT statut, id_transaction FROM releve_bancaire WHERE id_ligne = 'L1'")
    assert (ligne['statut'], ligne['id_transaction']) == ('Rapproché', id_transaction)
    (flux,) = _lire(db_test, 'SELECT total_encaisse_reel, statut_paiement FROM flux_financiers WHERE id_transaction = ?',
                    (id_transaction,))
    assert (flux['total_encaisse_reel'], flux['statut_paiement']) == (65800, 'Soldé')

    assert sorted(p['montant_paye'] for p in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')) \
        == [4530, 61270]
    generer_flux_mensuels('2026-11')
    (suivant,) = _lire(db_test, "SELECT report_mois_precedent, total_appele FROM flux_financiers "
                                "WHERE mois_facturation = '2026-11'")
    assert (suivant['report_mois_precedent'], suivant['total_appele']) == (0, 65800)

    encaisse = encaisse_societe(SOC, 2026)
    assert (encaisse['loyer'], encaisse['provisions'], encaisse['ttc']) == (61100, 4700, 65800)
    lignes = get_synthese_2044(SOC, 2026)['lignes']
    assert (lignes['211']['montant'], lignes['224']['montant']) == (61100, 4530)
    lignes = get_synthese_2072(SOC, 2026)['lignes']
    assert (lignes['1']['montant'], lignes['2b']['montant']) == (61100, 4530)

    assert _solde(synthese_entite(SOC, 2026)['E_solde']['entite']) == (65800, 4530, 61270)
    assert _solde(synthese_bien(BIEN, 2026)['F_solde']) == (65800, 4530, 61270)
    rapport = get_donnees_rapport_mensuel(MOIS, SOC)
    assert (rapport['total_encaisse'], rapport['total_depenses'], rapport['resultat_net']) == (65800, 4530, 61270)

    with get_db_context() as conn:
        feuille = lire_paiements(conn, id_societe=SOC)
    assert sorted((p['montant_paye'], p['notes'] or '') for p in feuille)[0] == (4530, 'Ampoules du hall')
    assert sum(p['montant_paye'] for p in feuille) == 65800

def test_temoin_en_meuble_sans_tva(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db_test)
    _executer(db_test, "UPDATE societes SET regime_fiscal = 'LMNP' WHERE id_societe = ?", (SOC,))
    _noter_le_paiement(app_test, id_transaction, montant='45.30', date_paiement=JOUR, mode_paiement='',
                       notes='Ampoules du hall')
    _ligne_de_releve(db_test, 'L1', 61270, 'credit')
    _relier(app_test, 'L1', id_transaction)
    avant = get_synthese_fiscale_v2(2026, SOC)['societes'][0]['lignes_formulaire']
    _saisir_la_depense(app_test)
    apres = get_synthese_fiscale_v2(2026, SOC)['societes'][0]['lignes_formulaire']
    assert (avant['recettes_bic'], apres['recettes_bic']) == (65800, 65800)
    assert apres['charges_bic'] - avant['charges_bic'] == 4530

def test_temoin_le_passage_d_annee(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _jour_simule(monkeypatch, '2027-01-10')
    id_transaction = _semer(db_test, mois='2027-01')
    avant = {c: l['montant'] for c, l in get_synthese_2044(SOC, 2026)['lignes'].items()}
    _noter_le_paiement(app_test, id_transaction, montant='45.30', date_paiement='2027-01-05', mode_paiement='',
                       notes='Ampoules du hall, achetées le 12 décembre 2026')
    _saisir_la_depense(app_test, date_depense='2027-01-05')
    _ligne_de_releve(db_test, 'L1', 61270, 'credit', jour='2027-01-06', libelle='VIR LOYER JANVIER')
    _relier(app_test, 'L1', id_transaction)
    assert {c: l['montant'] for c, l in get_synthese_2044(SOC, 2026)['lignes'].items()} == avant
    assert encaisse_societe(SOC, 2026)['ttc'] == 0
    assert encaisse_societe(SOC, 2027)['ttc'] == 65800
    lignes = get_synthese_2044(SOC, 2027)['lignes']
    assert (lignes['211']['montant'], lignes['224']['montant']) == (61100, 4530)
    assert _solde(synthese_entite(SOC, 2027)['E_solde']['entite']) == (65800, 4530, 61270)

def test_temoin_une_depense_plus_forte_que_le_loyer(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db_test)
    _noter_le_paiement(app_test, id_transaction, montant='700.00', date_paiement=JOUR, mode_paiement='',
                       notes='Chauffe-eau')
    (flux,) = _lire(db_test, 'SELECT total_encaisse_reel FROM flux_financiers WHERE id_transaction = ?', (id_transaction,))
    assert flux['total_encaisse_reel'] == 70000
    generer_flux_mensuels('2026-11')
    (suivant,) = _lire(db_test, "SELECT report_mois_precedent, total_appele FROM flux_financiers "
                                "WHERE mois_facturation = '2026-11'")
    assert (suivant['report_mois_precedent'], suivant['total_appele']) == (-4200, 61600)
    assert _cases_de_l_avis(app_test, '2026-11') == [montant_signe_fr(c) for c in (-4200, 65800, 61600, 0, 61600)]
    assert encaisse_societe(SOC, 2026)['ttc'] == 70000

def _deduire(client, id_transaction, montant='45.30', notes='Bip de garage de remplacement'):
    return _noter_le_paiement(client, id_transaction, montant=montant, date_paiement=JOUR, mode_paiement=MODE,
                              notes=notes)

def _page(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _details(db):
    return [d['montant_paye'] for d in _lire(db, 'SELECT montant_paye FROM flux_paiements_details ORDER BY id')]

@pytest.mark.parametrize('montant, notes, phrase', [
    ('45.30', ' ab ', PHRASE_NOTES),
    ('45.30', 'x' * 81, PHRASE_NOTES),
    ('658.01', 'Chauffe-eau', f"Il ne reste que {montant_signe_fr(65800)} à payer sur ce mois."),
])
def test_refus_de_saisie_rien_d_ecrit(app_test, db_test, montant, notes, phrase):
    id_transaction = _semer(db_test)
    reponse = _deduire(app_test, id_transaction, montant=montant, notes=notes)
    assert phrase in _page(reponse).get_text(' ', strip=True)
    assert _details(db_test) == []

def test_refus_is_mais_le_paiement_ordinaire_reste_possible(app_test, db_test):
    id_transaction = _semer(db_test)
    _executer(db_test, "UPDATE societes SET regime_fiscal = 'IS'")
    texte = _page(_deduire(app_test, id_transaction)).get_text(' ', strip=True)
    assert "Cette société est à l'impôt sur les sociétés." in texte and 'Ne déduisez pas cette dépense du loyer' in texte
    assert _details(db_test) == []
    _noter_le_paiement(app_test, id_transaction, montant='45.30', date_paiement=JOUR, mode_paiement='Virement')
    assert _details(db_test) == [4530]

@pytest.mark.parametrize('lue, debut, suite', [
    (mention.PHRASE_TVA, "Ce bail est soumis à la TVA.", True),
    (mention.PHRASE_TVA_A_RENSEIGNER, "La TVA de ce bien n'est pas renseignée", False),
    (mention.PHRASE_TVA_ILLISIBLE, "La TVA de ce bail n'a pas pu être lue", False),
])
def test_les_trois_refus_de_tva(app_test, db_test, monkeypatch, lue, debut, suite):
    id_transaction = _semer(db_test)
    monkeypatch.setattr(mention, 'refus_tva_du_locataire', lambda loc: (lue, ()))
    texte = _page(_deduire(app_test, id_transaction)).get_text(' ', strip=True)
    assert debut in texte
    assert ('Ne déduisez pas cette dépense du loyer' in texte) is suite
    assert _details(db_test) == []

def test_le_double_envoi_ne_montre_aucun_refus(app_test, db_test):
    id_transaction = _semer(db_test)
    adresse = f'/flux/{id_transaction}/paiement'
    champs = {nom: valeurs[0] for nom, valeurs in
              _champs(app_test.get(adresse).get_data(as_text=True), contient='soumission_paiement').items()}
    champs.update(montant='45.30', date_paiement=JOUR, mode_paiement=MODE, notes='Bip de garage')
    app_test.post(adresse, data=champs, follow_redirects=True)
    seconde = app_test.post(adresse, data=champs, follow_redirects=True)
    texte = _page(seconde).get_text(' ', strip=True)
    assert 'Il ne reste' not in texte
    assert _details(db_test) == [4530]

def test_corriger_avec_un_montant_illisible_garde_la_reponse_du_geste(app_test, db_test, monkeypatch):
    id_transaction = _semer(db_test)
    _deduire(app_test, id_transaction)
    (detail,) = _lire(db_test, 'SELECT id FROM flux_paiements_details')
    monkeypatch.setattr(mention, 'refus_tva_du_locataire', lambda loc: (mention.PHRASE_TVA, ()))
    reponse = app_test.post(f"/flux/{id_transaction}/paiement/{detail['id']}/corriger",
                            data={'montant': 'abc', 'date_paiement': JOUR}, follow_redirects=True)
    assert 'Ne déduisez pas' not in _page(reponse).get_text(' ', strip=True)
    assert _details(db_test) == [4530]

def test_marquer_paye_apres_la_deduction_note_le_reste(app_test, db_test):
    id_transaction = _semer(db_test)
    _deduire(app_test, id_transaction)
    app_test.post(f'/flux/{id_transaction}/marquer_paye', data={'date_encaissement': JOUR})
    assert _details(db_test) == [4530, 61270]

def test_les_provisions_appelees_ne_changent_pas(app_test, db_test):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db_test)
    lire = lambda: [f['charges_appelees'] for f in _lire(db_test, 'SELECT charges_appelees FROM flux_financiers')]
    avant = lire()
    _deduire(app_test, id_transaction)
    _saisir_la_depense(app_test)
    assert lire() == avant == [4700]
    assert [d['recuperable'] for d in _lire(db_test, 'SELECT recuperable FROM depenses')] == [0]

def _semer_le_trimestre(db):
    """Documentation retirée de la version publique."""
    id_transaction = _semer(db)
    for mois in ('2026-11', '2026-12'):
        generer_flux_mensuels(mois)
    return id_transaction

def _document(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200, (adresse, _messages(client))
    return reponse

def test_sans_ce_mode_les_documents_sont_identiques_a_l_octet(app_test, db_test, monkeypatch):
    id_transaction = _semer_le_trimestre(db_test)
    _noter_le_paiement(app_test, id_transaction, montant='658.00', date_paiement=JOUR, mode_paiement='Virement')
    adresses = (f'/avis/{LOC}?mois={MOIS}', f'/quittances/{id_transaction}',
                f'/quittances/trimestrielle/{LOC}?annee=2026&trimestre=4')
    avec = [_document(app_test, adresse).data for adresse in adresses]
    monkeypatch.setattr(paye, 'bloc_du_document', lambda *a, **k: '')
    assert [_document(app_test, adresse).data for adresse in adresses] == avec

def test_le_lien_ouvre_la_depense_preremplie(app_test, db_test):
    id_transaction = _semer(db_test)
    lien = _page(_deduire(app_test, id_transaction)).find('a', attrs={'data-testid': 'paiement-enregistrer-la-depense'})
    formulaire = _page(app_test.get(lien['href']))
    (locataire,) = _lire(db_test, 'SELECT identite_complete FROM locataires WHERE id_locataire = ?', (LOC,))
    assert formulaire.find('input', attrs={'name': 'payeur_libelle'})['value'] == locataire['identite_complete']
    choix = formulaire.find('select', attrs={'name': 'paye_par_choix'})
    assert choix.find('option', selected=True)['value'] == 'tiers'
    assert formulaire.find('input', attrs={'name': 'montant'})['value'] == '45.30'
    assert _lire(db_test, 'SELECT id_depense FROM depenses') == []

def test_la_correction_garde_le_plafond(app_test, db_test):
    id_transaction = _semer(db_test)
    _deduire(app_test, id_transaction)
    (detail,) = _lire(db_test, 'SELECT id FROM flux_paiements_details')
    app_test.post(f"/flux/{id_transaction}/paiement/{detail['id']}/corriger",
                  data={'montant': '700.00', 'date_paiement': JOUR})
    assert _details(db_test) == [4530]

def test_plusieurs_deductions_tiennent_dans_une_phrase():
    trois = [(4530, 'Bip de garage'), (1200, 'Ampoules'), (2000, 'Joint')]
    assert paye.phrase_du_document(trois) == (
        f"Dont {montant_signe_fr(7730)} réglés par des dépenses que vous avez payées pour le bailleur : "
        f"Bip de garage ({montant_signe_fr(4530)}) ; Ampoules ({montant_signe_fr(1200)}) ; Joint ({montant_signe_fr(2000)}).")
    assert paye.phrase_du_document([]) == ''

def test_la_phrase_sur_les_documents_puis_sa_disparition(app_test, db_test):
    id_transaction = _semer_le_trimestre(db_test)
    _deduire(app_test, id_transaction, notes='Bip <b>neuf</b>.')
    _noter_le_paiement(app_test, id_transaction, montant='612.70', date_paiement=JOUR, mode_paiement='Virement')
    phrase = (f"Dont {montant_signe_fr(4530)} réglés par une dépense que vous avez payée pour le bailleur : "
              "Bip <b>neuf</b>.")
    adresses = (f'/avis/{LOC}?mois={MOIS}', f'/quittances/{id_transaction}',
                f'/quittances/trimestrielle/{LOC}?annee=2026&trimestre=4')
    for adresse in adresses:
        lignes = _page(_document(app_test, adresse)).find_all(attrs={'data-testid': 'paye-par-locataire'})
        assert [ligne.get_text() for ligne in lignes] == [phrase], adresse
    _executer(db_test, 'DELETE FROM flux_paiements_details WHERE mode_paiement = ?', (MODE,))
    for adresse in adresses:
        assert 'paye-par-locataire' not in _document(app_test, adresse).get_data(as_text=True), adresse
