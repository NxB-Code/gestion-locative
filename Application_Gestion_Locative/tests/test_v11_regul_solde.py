"""Documentation retirée de la version publique."""
import csv
import io

import pytest
from bs4 import BeautifulSoup

from db.core import get_db_context
from db.operations import get_donnees_rapport_mensuel
from db.plancher import annee_plancher
from db.regularisation_paiements import annuler_paiement
from helpers import montant_fr
from services.comptabilite_controle import dashboard_global, synthese_bien, synthese_entite
from services.ecritures_controle import lire_ecritures, sous_totaux
from tests.test_v11_regul_guide import _sql
from tests import test_v11_regul_payee_partage as partage
from tests.test_v11_regul_payee import (
    LOC, REG, SOC, SOC_PARTI, _lisse, _paiements, _partir_c2, _payer, _payer_parti, _semer)

BIEN = f'BIEN-{LOC}'
JOUR = '2026-10-12'
MARQUE = 'comptabilite-regularisations-payees'
PAGES = (f'/comptabilite/entite/{SOC}?annee=2026', f'/comptabilite-controle?id_societe={SOC}&annee=2026',
         f'/comptabilite/bien/{BIEN}?annee=2026')
RECU, RENDU = (240000, 255000), (255000, 240000)

def _decor(db, sens):
    _semer(db, *sens)
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, total_encaisse_reel, statut_paiement) VALUES ('TX-OCT', '2026-10', ?, 61100, 4700, 65800, 65800, "
             "'Soldé')", (LOC,))
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien) "
             "VALUES ('DEP-OCT', '2026-10-05', 'Entretien', 'Dépense fictive', 4530, ?, ?)", (SOC, BIEN))

def _soldes(annee=2026, societe=SOC, bien=BIEN):
    """Documentation retirée de la version publique."""
    entite = synthese_entite(societe, annee)['E_solde']
    du_bien = synthese_bien(bien, annee)['F_solde']
    tableau = next(e for e in dashboard_global(annee)['entites'] if e['id_societe'] == societe)
    with get_db_context() as conn:
        ecritures = sous_totaux(lire_ecritures(conn, societe, annee)['lignes'])['total']
    lus = [tuple(source[cle] for cle in ('total_entrant_centimes', 'total_sortant_centimes', 'solde_centimes'))
           for source in (entite['entite'], du_bien)]
    lus += [(b['entrant_centimes'], b['sortant_centimes'], b['solde_centimes']) for b in entite['biens']]
    lus += [(tableau['total_revenus_centimes'], tableau['total_depenses_centimes'], tableau['solde_centimes']),
            (ecritures['entrees'], ecritures['sorties'], ecritures['net'])]
    assert len(set(lus)) == 1, lus
    return lus[0]

def _export(client):
    texte = client.get(f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026').get_data(as_text=True)
    return list(csv.DictReader(io.StringIO(texte.lstrip('\ufeff')), delimiter=';'))

def _phrases(client, marque=MARQUE):
    """Documentation retirée de la version publique."""
    lues = []
    for adresse in PAGES:
        reponse = client.get(adresse)
        assert reponse.status_code == 200
        trouve = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').find(attrs={'data-testid': marque})
        lues.append(_lisse(trouve.get_text(' ')) if trouve else '')
    return lues

@pytest.mark.parametrize('sens, entrant, sortant, resultat', [
    (RECU, 65800 + 15000, 4530, 76270),
    (RENDU, 65800, 4530 + 15000, 46270),
])
def test_le_paiement_entre_une_fois_dans_chaque_solde(app_test, db_test, sens, entrant, sortant, resultat):
    _decor(db_test, sens)
    assert _soldes() == (65800, 4530, 61270)
    assert _phrases(app_test) == ['', '', '']
    sans = _export(app_test)

    _payer(app_test, '150,00', JOUR)

    assert _soldes() == (entrant, sortant, resultat)
    recu, rendu = entrant - 65800, sortant - 4530
    for phrase in _phrases(app_test):
        assert 'régularisations de charges payées en 2026' in phrase
        assert _lisse(montant_fr(recu)) in phrase and _lisse(montant_fr(rendu)) in phrase
    neuves = [ligne for ligne in _export(app_test) if ligne not in sans]
    assert [(x['date_iso'], x['type_operation'], x['sens'], x['montant_centimes'], x['id_bien'], x['id_locataire'])
            for x in neuves] == [(JOUR, 'regularisation_payee', 'entrant' if recu else 'sortant', '15000', BIEN, LOC)]
    assert neuves[0]['analytique'].endswith('Régularisation de charges payée')

    octobre, novembre = (get_donnees_rapport_mensuel(m, SOC) for m in ('2026-10', '2026-11'))
    assert (octobre['total_encaisse'], octobre['taux_recouvrement'], octobre['resultat_net']) == (65800, 100.0, resultat)
    assert (octobre['reguls_recues'], octobre['reguls_rendues']) == (recu, rendu)
    assert (novembre['reguls_recues'], novembre['reguls_rendues'], novembre['resultat_net']) == (0, 0, 0)

def test_l_explication_du_solde_dit_les_regularisations_payees(app_test, db_test):
    _decor(db_test, RECU)
    for texte in _phrases(app_test, 'comptabilite-solde-aide'):
        assert 'Solde = encaissé sur les loyers de 2026 − dépenses datées de 2026 (ni trésorerie ni résultat).' in texte
    _payer(app_test, '150,00', JOUR)
    for texte in _phrases(app_test, 'comptabilite-solde-aide'):
        assert ('Solde = encaissé sur les loyers de 2026 + régularisations de charges reçues − dépenses datées de 2026 '
                '− régularisations de charges rendues (ni trésorerie ni résultat).') in texte

def test_un_seul_virement_pour_le_loyer_et_la_regularisation_compte_une_fois(app_test, db_test):
    """Documentation retirée de la version publique."""
    partage._semer(db_test)
    partage._credit(db_test)
    lieu = {'societe': partage.SOC, 'bien': 'bien_s'}
    assert _soldes(**lieu) == (0, 0, 0)

    partage._partager(app_test)

    assert _soldes(**lieu) == (78037, 0, 78037)
    mai = get_donnees_rapport_mensuel('2026-05', partage.SOC)
    assert (mai['total_encaisse'], mai['reguls_recues'], mai['resultat_net']) == (73237, 4800, 78037)

    partage._annuler_le_loyer(app_test, db_test)
    assert _soldes(**lieu) == (0, 0, 0)

def test_un_locataire_deja_parti_qui_paie_sa_regularisation_est_compte(app_test, db_test):
    """Documentation retirée de la version publique."""
    _partir_c2(app_test, db_test)
    lieu = {'societe': SOC_PARTI, 'bien': 'bien_s'}
    assert _soldes(**lieu) == (730000, 0, 730000)
    _payer_parti(app_test, '387,45', '2026-11-20')
    assert _soldes(**lieu) == (768745, 0, 768745)

def test_une_annee_d_avant_la_saisie_dit_la_meme_chose_partout(app_test, db_test):
    """Documentation retirée de la version publique."""
    assert annee_plancher() == 2026
    _decor(db_test, RECU)
    _payer(app_test, '100,00', '2025-12-30')
    _payer(app_test, '50,00', JOUR)
    for adresse in PAGES:
        page = BeautifulSoup(app_test.get(adresse.replace('annee=2026', 'annee=2025')).get_data(as_text=True), 'html.parser')
        carte = page.select_one('.text-bg-success .gl-montant-global')
        ecritures = page.select_one('[data-testid="ecritures-total"] .gl-montant-global')
        assert [_lisse(x.get_text(' ')) for x in (carte, ecritures)] == [_lisse(montant_fr(65800 + 5000))] * 2, adresse

def test_les_loyers_encaisses_ne_changent_pas(app_test, db_test):
    _decor(db_test, RECU)
    avant = synthese_entite(SOC, 2026)['B_revenus_locatifs'], synthese_bien(BIEN, 2026)['A_revenus']
    _payer(app_test, '150,00', JOUR)
    assert (synthese_entite(SOC, 2026)['B_revenus_locatifs'], synthese_bien(BIEN, 2026)['A_revenus']) == avant

def test_annule_le_solde_revient_sans_trace(app_test, db_test):
    """Documentation retirée de la version publique."""
    _decor(db_test, RECU)
    avant = synthese_entite(SOC, 2026), synthese_bien(BIEN, 2026), get_donnees_rapport_mensuel('2026-10', SOC), _export(app_test)
    _payer(app_test, '150,00', JOUR)
    annuler_paiement(REG, _paiements(db_test)[0]['id'])
    assert (synthese_entite(SOC, 2026), synthese_bien(BIEN, 2026), get_donnees_rapport_mensuel('2026-10', SOC),
            _export(app_test)) == avant
    assert _phrases(app_test) == ['', '', '']

def test_le_paiement_compte_a_sa_date_et_a_son_bien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _decor(db_test, RECU)
    _sql(db_test, "INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-AUTRE', 'SCI Fictive Autre', 0)")
    _payer(app_test, '100,00', '2025-12-30')
    _payer(app_test, '50,00', JOUR)
    assert _soldes() == (65800 + 5000, 4530, 66270)
    autre = synthese_entite('SOC-AUTRE', 2026)['E_solde']
    assert autre['entite']['total_entrant_centimes'] == 0 and autre['biens'] == []
    assert get_donnees_rapport_mensuel('2026-10', 'SOC-AUTRE')['resultat_net'] == 0
    assert get_donnees_rapport_mensuel('2026-10')['reguls_recues'] == 5000
