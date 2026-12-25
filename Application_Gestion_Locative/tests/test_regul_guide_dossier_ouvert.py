"""Documentation retirée de la version publique."""
import pytest
from bs4 import BeautifulSoup

import db.loyers
import routes.locatif.regularisations_guide as route_guide
from helpers import montant_fr
from tests.test_v11_regul_documents import _decompte, _notice
from tests.test_v11_regul_guide import (ANNEE, DURAND, MARTIN, REG_D, REG_M, SOC, _champs, _dossier, _dossier_saisi,
                                        _locataire, _page, _poster, _sql, _texte)
from tests.test_v11_regul_tva_guide import _sortir

DATE = f'{ANNEE + 1}-06-10'
REGULARISE = {f'statut_{MARTIN}': 'Régularisé', 'date_reg': DATE}

def _martin(db, appelees=144000, reelles=150000, statut='A régulariser', **dossier):
    _locataire(db, MARTIN, 12, 12000)
    _dossier_saisi(db, MARTIN, appelees, reelles, statut, **dossier)
    _sql(db, 'UPDATE flux_financiers SET charges_appelees = 13000 WHERE id_transaction = ?', (f'TX-{MARTIN}-12',))

def _montants(db, id_reg=REG_M):
    d = _dossier(db, id_reg)
    return d['charges_appelees'], d['charges_reelles'], d['ecart']

def _envoyer(client, **changements):
    return _texte(_poster(client, _champs(_page(client)), **changements))

@pytest.mark.parametrize('gestes, attendu', [
    (REGULARISE, (145000, 150000, 5000)),
    ({f'cr_{MARTIN}': '1520.00'}, (145000, 152000, 7000)),
    ({f'notes_{MARTIN}': 'vu avec le syndic'}, (145000, 150000, 5000)),
], ids=['regularise', 'charges-changees', 'notes-seules'])
def test_o1_dossier_ouvert_la_ligne_ecrite_prend_les_loyers_du_jour(app_test, db_test, gestes, attendu):
    _martin(db_test)
    _envoyer(app_test, **gestes)
    assert _montants(db_test) == attendu

def test_o2_ligne_non_touchee_jamais_ecrite(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin(db_test)
    avant = _dossier(db_test, REG_M)
    _envoyer(app_test)
    assert _dossier(db_test, REG_M) == avant and _montants(db_test) == (144000, 150000, 6000)

def test_o3_provisions_corrigees_a_la_main_gardees(app_test, db_test):
    _martin(db_test, repere=1)
    _envoyer(app_test, **REGULARISE)
    assert _montants(db_test) == (144000, 150000, 6000)
    assert _dossier(db_test, REG_M)['statut'] == 'Régularisé'

@pytest.mark.parametrize('dossier', [
    {'statut': 'Régularisé', 'date_reg': DATE},
    {'date_envoi': f'{ANNEE + 1}-02-10'},
], ids=['regularise', 'envoye'])
def test_o4_dossier_regle_ou_envoye_garde_ses_provisions(app_test, db_test, dossier):
    _martin(db_test, **dossier)
    _envoyer(app_test, **{f'notes_{MARTIN}': 'vu avec le syndic'})
    assert _dossier(db_test, REG_M)['notes'] == 'vu avec le syndic'
    assert _montants(db_test) == (144000, 150000, 6000)

def test_o5_remis_a_regulariser_le_dossier_regle_garde_encore_ses_provisions(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin(db_test, statut='Régularisé', date_reg=DATE)
    _envoyer(app_test, **{f'statut_{MARTIN}': 'A régulariser'})
    assert _dossier(db_test, REG_M)['statut'] == 'A régulariser'
    assert _montants(db_test) == (144000, 150000, 6000)

def test_o6_loyer_annule_les_provisions_du_jour_baissent(app_test, db_test):
    _martin(db_test)
    _sql(db_test, "UPDATE flux_financiers SET statut_paiement = 'Annulé' WHERE id_transaction = ?",
         (f'TX-{MARTIN}-12',))
    _envoyer(app_test, **REGULARISE)
    assert _montants(db_test) == (132000, 150000, 18000)

def test_o7_provisions_forgees_ignorees_pour_un_dossier_ouvert(app_test, db_test):
    _martin(db_test)
    _envoyer(app_test, **{f'ca_{MARTIN}': '100', f'notes_{MARTIN}': 'forgée'})
    assert _montants(db_test) == (145000, 150000, 5000)

def test_o8_sans_aucun_loyer_lu_les_provisions_enregistrees_restent(app_test, db_test):
    _locataire(db_test, MARTIN, 0, 12000)
    _dossier_saisi(db_test, MARTIN, 144000, 150000)
    app_test.post('/regularisation/guide', data={'annee': str(ANNEE), 'id_locataire': MARTIN, f'ca_{MARTIN}': '100',
                                                 f'cr_{MARTIN}': '1520.00', f'id_reg_{MARTIN}': REG_M,
                                                 f'statut_{MARTIN}': 'A régulariser', f'notes_{MARTIN}': ''})
    assert _montants(db_test) == (144000, 152000, 8000)

def test_o9_locataire_parti_les_loyers_jusqu_a_son_depart(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin(db_test)
    _sortir(app_test, MARTIN)
    _envoyer(app_test, **{f'notes_{MARTIN}': 'parti'})
    assert _montants(db_test) == (108000, 150000, 42000)

def test_o10_dossier_enregistre_sans_provision_le_zero_est_a_confirmer(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin(db_test, appelees=0, reelles=30000)
    avant = _dossier(db_test, REG_M)
    html = _envoyer(app_test, **{f'cr_{MARTIN}': '0'})
    assert 'Enregistrement bloqué' in html
    assert _dossier(db_test, REG_M) == avant

def test_o11_les_documents_et_la_fiche_disent_la_meme_chose(app_test, db_test):
    _martin(db_test)
    _sql(db_test, "UPDATE societes SET adresse_siege = '2 rue Fictive' WHERE id_societe = ?", (SOC,))
    _sql(db_test, "UPDATE biens SET type_lot = 'Appartement', regime_location = 'Vide' WHERE id_bien = ?",
         (f'BIEN-{MARTIN}',))
    _sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                  "recuperable, archive) VALUES ('DEP-V11-O', ?, 'Entretien et réparations', 'Chaudière', 150000, ?, ?, "
                  "1, 0)", (f'{ANNEE}-06-01', SOC, f'BIEN-{MARTIN}'))
    _envoyer(app_test, **REGULARISE)
    notice = _notice(app_test, REG_M)
    assert f"Provisions appelées dans l'année {montant_fr(145000)}" in notice
    assert f'Écart (Réelles − Provisions) +{montant_fr(5000)}' in notice
    decompte = _decompte(app_test, REG_M)
    assert f"Provisions appelées dans l'année : {montant_fr(145000)}" in decompte
    assert f'Solde à encaisser du locataire : +{montant_fr(5000)}' in decompte
    fiche = app_test.get(f'/regularisation/ajouter?locataire={MARTIN}&annee={ANNEE}').get_data(as_text=True)
    assert float(_champs(fiche, contient='charges_reelles')['charges_appelees'][0]) == 1450

CHANGES = ("Des loyers ont changé depuis l'ouverture du guide pour : MARTIN. Rien n'a été enregistré pour ce locataire ; "
           "rouvrez le guide, il reprend les loyers du jour.")

def _page_puis_loyer(client, db, sql, params=()):
    """Documentation retirée de la version publique."""
    _locataire(db, MARTIN, 11, 4500)
    champs = _champs(_page(client))
    assert champs[f'ca_{MARTIN}'] == ['49500']
    _sql(db, sql, params)
    return champs

DECEMBRE = ("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
            "total_appele, total_encaisse_reel, statut_paiement) VALUES ('TX-DEC', ?, ?, 70000, 4500, 74500, 74500, 'Soldé')",
            (f'{ANNEE}-12', MARTIN))

def test_o17_loyer_cree_apres_l_ouverture_la_creation_est_refusee(app_test, db_test):
    """Documentation retirée de la version publique."""
    champs = _page_puis_loyer(app_test, db_test, *DECEMBRE)
    html = _poster(app_test, champs, **{f'cr_{MARTIN}': '600.00', **REGULARISE})
    assert CHANGES in _texte(html)
    assert _dossier(db_test, REG_M) is None
    _envoyer(app_test, **{f'cr_{MARTIN}': '600.00', **REGULARISE})
    assert _montants(db_test) == (54000, 60000, 6000)

def test_o18_loyers_annules_apres_l_ouverture_la_creation_est_refusee(app_test, db_test):
    champs = _page_puis_loyer(app_test, db_test, "UPDATE flux_financiers SET statut_paiement = 'Annulé'")
    assert CHANGES in _texte(_poster(app_test, champs, **{f'cr_{MARTIN}': '600.00'}))
    assert _dossier(db_test, REG_M) is None

def test_o19_la_sauvegarde_refuse_seule_et_les_autres_lignes_passent(app_test, db_test):
    """Documentation retirée de la version publique."""
    from db.loyers import sauvegarder_regularisations_groupees
    champs = _page_puis_loyer(app_test, db_test, *DECEMBRE)
    _locataire(db_test, DURAND, 12, 12000)
    ligne = {'charges_reelles': 60000, 'statut': 'A régulariser', 'vu': champs[f'vu_{MARTIN}'][0]}
    _c, _m, faits = sauvegarder_regularisations_groupees(ANNEE, [
        {**ligne, 'id_locataire': MARTIN, 'charges_appelees': 49500},
        {**ligne, 'id_locataire': DURAND, 'charges_appelees': 144000}])
    assert [bool(f.get('perime')) for f in faits] == [True, False]
    assert _dossier(db_test, REG_M) is None and _montants(db_test, REG_D) == (144000, 60000, -84000)

def test_o20_ligne_laissee_vide_rien_n_est_dit_des_loyers(app_test, db_test):
    """Documentation retirée de la version publique."""
    champs = _page_puis_loyer(app_test, db_test, *DECEMBRE)
    assert 'Des loyers ont changé' not in _texte(_poster(app_test, champs))

REPRIS = (f"Le dossier est enregistré avec {montant_fr(144000)}. Les loyers donnent aujourd'hui "
          f"{montant_fr(145000)} : ce montant sera repris si vous modifiez cette ligne.")

def _plat(texte):
    return ' '.join(texte.split())

def _vu(html, loc=MARTIN):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(html, 'html.parser')
    champ = soupe.find(id=f'cr_{loc}')
    ligne = champ.find_parent('tr')
    return {'appelees': _plat(ligne.find_all('td')[2].find('strong').get_text()),
            'ca': _champs(html)[f'ca_{loc}'][0],
            'data': champ['data-appele'],
            'frappe': champ['oninput'].split(';')[0],
            'ecart': _plat(soupe.find(id=f'ecart_{loc}').get_text()),
            'info': _plat(ligne.find(attrs={'data-info': 'provisions'}).get_text())}

def _notices(html):
    """Documentation retirée de la version publique."""
    soupe = BeautifulSoup(html, 'html.parser')
    carte = next(c for c in soupe.select('div.card') if 'Notices de régularisation à envoyer' in c.get_text())
    return _plat(carte.find('tbody').get_text())

def _ouvert_montre(html):
    vu = _vu(html)
    assert vu['appelees'] == _plat(montant_fr(145000))
    assert (vu['ca'], vu['data'], vu['frappe']) == ('145000', '145000', f"calcEcart('{MARTIN}', 145000)")
    assert vu['ecart'].startswith(_plat(f'+{montant_fr(5000)}'))
    assert vu['info'].startswith(_plat(REPRIS))

def test_o12_la_page_montre_ce_qui_sera_ecrit(app_test, db_test):
    _martin(db_test)
    page = _page(app_test)
    _ouvert_montre(page)

    assert _plat(f'+{montant_fr(6000)}') in _notices(page)

def test_o13_reaffichage_apres_un_refus_memes_montants(app_test, db_test):
    _martin(db_test)
    html = _poster(app_test, _champs(_page(app_test)), **{f'cr_{MARTIN}': '0'})
    assert 'Enregistrement bloqué' in _texte(html)
    vu = _vu(html)
    assert (vu['appelees'], vu['ca'], vu['data']) == (_plat(montant_fr(145000)), '145000', '145000')
    assert _plat(f'+{montant_fr(6000)}') in _notices(html)

def test_o14_dossier_regle_la_phrase_et_les_montants_ne_changent_pas(app_test, db_test):
    _martin(db_test, statut='Régularisé', date_reg=DATE)
    vu = _vu(_page(app_test))
    assert (vu['appelees'], vu['ca']) == (_plat(montant_fr(144000)), '144000')
    assert vu['info'].startswith(_plat(f"Les loyers donnent aujourd'hui {montant_fr(145000)}. Le dossier garde "
                                       f"{montant_fr(144000)}."))

def test_o15_la_case_je_confirme_zero_suit_les_loyers_du_jour(app_test, db_test):
    _martin(db_test, appelees=0, reelles=0)
    case = BeautifulSoup(_page(app_test), 'html.parser').find(id=f'confirm_zero_wrap_{MARTIN}')
    assert case is not None and 'd-none' not in case['class']

def test_o16_les_loyers_sont_lus_en_une_fois_quel_que_soit_le_nombre_de_dossiers(app_test, db_test, monkeypatch):
    origine, lectures = db.loyers.lire_provisions, []

    def compter(conn, annee, id_locataire=None):
        lectures.append(id_locataire)
        return origine(conn, annee, id_locataire)

    def de_tous(notes):
        champs = _champs(_page(app_test))
        lectures.clear()
        with monkeypatch.context() as correctif:
            correctif.setattr(db.loyers, 'lire_provisions', compter)
            correctif.setattr(route_guide, 'lire_provisions', compter)
            _poster(app_test, champs, **{nom: notes for nom in champs if nom.startswith('notes_')})
        return lectures.count(None)

    _martin(db_test)
    seul = de_tous('un')
    _locataire(db_test, DURAND, 12, 12000)
    _dossier_saisi(db_test, DURAND, 144000, 150000)
    _sql(db_test, 'UPDATE flux_financiers SET charges_appelees = 13000 WHERE id_transaction = ?', (f'TX-{DURAND}-12',))
    assert de_tous('deux') == seul
    assert _montants(db_test, REG_D) == (145000, 150000, 5000)
