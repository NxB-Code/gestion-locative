"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup

import db.frais_avances as frais
from db.core import get_db_context
from db.fiscal.encaissements import encaisse_societe
from db.fiscal.refs_2072 import get_synthese_2072
from db.fiscal.synthese_2044 import get_synthese_2044
from db.loyers import generer_flux_mensuels
from db.quittances_presentation import montant_signe_fr
from tests.test_chasse2_sortie import LOC, _executer, _lire, _locataire

SOC = 'soc_s'
BIEN = 'bien_s'
MOIS = '2026-10'
DEP = 'dep_bip'

@pytest.fixture(autouse=True)
def _jour_fige(monkeypatch):
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 10, 15))

def _semer(db, depense=True):
    _locataire(db, entree='2026-10-01', loyer=61100, charges=4700)
    _executer(db, "UPDATE societes SET regime_fiscal = 'IR', forme_juridique = 'SCI'")
    generer_flux_mensuels(MOIS)
    if depense:
        _depense(db)

def _depense(db, id_depense=DEP, montant=4530, categorie='Travaux / Entretien'):
    _executer(db, "INSERT INTO depenses (id_depense, date_depense, montant, categorie, libelle, id_societe, id_bien, "
                  "recuperable, archive, rapproche) VALUES (?, '2026-10-03', ?, ?, 'Bip de garage', ?, ?, 0, 0, 0)",
              (id_depense, montant, categorie, SOC, BIEN))

def _demander(client, id_depense=DEP, **autres):
    champs = {'id_locataire': LOC, 'mois': MOIS, 'nature': 'Bip de garage', **autres}
    return client.post(f'/depenses/{id_depense}/frais', data=champs, follow_redirects=True)

def _frais(db):
    return _lire(db, 'SELECT * FROM frais_avances ORDER BY id')

def _categorie(db, id_depense=DEP):
    (dep,) = _lire(db, 'SELECT categorie FROM depenses WHERE id_depense = ?', (id_depense,))
    return dep['categorie']

def _texte(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').get_text(' ', strip=True)

def _fiscal():
    lignes = lambda synthese: {code: ligne['montant'] for code, ligne in synthese['lignes'].items()}
    return lignes(get_synthese_2044(SOC, 2026)), lignes(get_synthese_2072(SOC, 2026))

def test_la_demande_ecrit_le_frais_et_sort_la_depense_des_charges(app_test, db_test):
    _semer(db_test, depense=False)
    sans_depense = _fiscal()
    _depense(db_test)
    avec_depense = _fiscal()
    assert avec_depense != sans_depense

    assert _demander(app_test).status_code == 200
    (ligne,) = _frais(db_test)
    assert (ligne['id_depense'], ligne['id_locataire'], ligne['mois'], ligne['categorie_avant']) \
        == (DEP, LOC, MOIS, 'Travaux / Entretien')
    assert _categorie(db_test) == 'Frais avancés pour un locataire (non déductible)'
    assert _fiscal() == sans_depense
    assert frais.frais_du_locataire(LOC)[1] == 4530

def test_le_paiement_note_ne_touche_pas_les_loyers_puis_tout_se_defait(app_test, db_test):
    _semer(db_test)
    avant = _lire(db_test, 'SELECT * FROM depenses') + _lire(db_test, 'SELECT * FROM flux_financiers')
    _demander(app_test)
    (ligne,) = _frais(db_test)
    base = f"/depenses/{DEP}/frais/{ligne['id']}"
    app_test.post(base + '/paiement', data={'date_paiement': '2026-10-05', 'moyen': 'Espèces'})
    assert (_frais(db_test)[0]['date_paiement'], frais.frais_du_locataire(LOC)[1]) == ('2026-10-05', 0)
    assert encaisse_societe(SOC, 2026)['ttc'] == 0
    app_test.post(base + '/annuler')
    assert _frais(db_test)[0]['date_annulation'] == ''
    app_test.post(base + '/paiement/annuler')
    app_test.post(base + '/annuler')
    assert _frais(db_test)[0]['date_annulation'] != ''
    assert _lire(db_test, 'SELECT * FROM depenses') + _lire(db_test, 'SELECT * FROM flux_financiers') == avant

@pytest.mark.parametrize('sql, champs, phrase', [
    (["UPDATE societes SET regime_fiscal = 'IS'"], {}, "Cette société est à l'impôt sur les sociétés."),
    (["UPDATE societes SET assujetti_tva = 1, regime_fiscal = 'LMNP'",
      "UPDATE biens SET taux_tva = 20, type_lot = 'Local commercial', regime_location = 'Commercial 3-6-9'",
      "INSERT INTO parametres (cle, valeur, id_societe) VALUES ('tva_nature_loyer:bien_s', 'ht', 'soc_s')"],
     {}, 'Ce bail est soumis à la TVA.'),
    (["UPDATE locataires SET periodicite_avis = 'trimestriel'"], {}, 'trimestriel'),
    (["UPDATE depenses SET recuperable = 1"], {}, 'régularisation des charges'),
    (["UPDATE depenses SET archive = 1"], {}, 'archivée'),
    (["UPDATE depenses SET montant = NULL"], {}, "Cette dépense n'a pas de montant"),
    ([], {'mois': '2027-06'}, 'Choisissez un mois de loyer dans la liste.'),
    ([], {'nature': 'ab'}, 'entre 3 et 80 caractères'),
])
def test_refus_rien_d_ecrit(app_test, db_test, sql, champs, phrase):
    _semer(db_test)
    for requete in sql:
        _executer(db_test, requete)
    reponse = _demander(app_test, **champs)
    assert reponse.status_code == 200
    assert phrase in _texte(reponse)
    assert _frais(db_test) == []
    assert _categorie(db_test) == 'Travaux / Entretien'

def test_une_depense_ne_se_demande_qu_une_fois(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    _demander(app_test)
    assert len(_frais(db_test)) == 1

@pytest.mark.parametrize('sql', [
    'UPDATE depenses SET montant = 1 WHERE id_depense = ?',
    "UPDATE depenses SET date_depense = '2026-10-01' WHERE id_depense = ?",
    "UPDATE depenses SET id_bien = '' WHERE id_depense = ?",
    "UPDATE depenses SET id_societe = 'autre' WHERE id_depense = ?",
    "UPDATE depenses SET categorie = 'Assurance' WHERE id_depense = ?",
    'UPDATE depenses SET archive = 1 WHERE id_depense = ?',
    'DELETE FROM depenses WHERE id_depense = ?',
])
def test_la_base_fige_la_depense_demandee(app_test, db_test, sql):
    _semer(db_test)
    _demander(app_test)
    conn = sqlite3.connect(db_test)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='Frais avance'):
            conn.execute(sql, (DEP,))
    finally:
        conn.close()
    _executer(db_test, "UPDATE depenses SET libelle = 'Autre libellé' WHERE id_depense = ?", (DEP,))

def test_la_migration_rejouee_ne_change_rien(db_test):
    lire = lambda: _lire(db_test, "SELECT name, sql FROM sqlite_master WHERE name LIKE '%frais%' ORDER BY name")
    avant = lire()
    with get_db_context(commit=True) as conn:
        frais.migrer_frais_avances(conn)
    assert lire() == avant and avant

def test_virement_note_a_la_main_avec_le_frais_dedans_averti_avant_d_ecrire(app_test, db_test):
    from tests.test_paye_par_locataire import _noter_le_paiement
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    saisie = {'montant': '703.30', 'date_paiement': '2026-10-05', 'mode_paiement': 'Virement'}
    reponse = _noter_le_paiement(app_test, flux['id_transaction'], **saisie)
    assert f"Ce paiement contient peut-être un frais avancé de {montant_signe_fr(4530)}." in _texte(reponse)
    assert _lire(db_test, 'SELECT id FROM flux_paiements_details') == []

    case = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').find('input', attrs={'name': 'frais_confirme'})
    assert case.find_parent(attrs={'data-carte-confirmation': True}) is not None
    _noter_le_paiement(app_test, flux['id_transaction'], frais_confirme='1', **saisie)
    assert [d['montant_paye'] for d in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')] == [70330]
    (ligne,) = _frais(db_test)
    page = app_test.get(f'/depenses/{DEP}/frais')
    assert f"porte déjà {montant_signe_fr(4530)} versés en trop" in _texte(page)

def _sans_recharger(client, adresse, champs, formulaire):
    """Documentation retirée de la version publique."""
    return client.post(adresse, data=dict(champs, nav_formulaire=formulaire),
                       headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-1', 'X-Nav-Formulaire': formulaire})

def test_la_case_arrive_a_l_ecran_sans_rechargement(app_test, db_test):
    """Documentation retirée de la version publique."""
    from tests.test_v11_regul_guide import _champs
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    adresse = f"/flux/{flux['id_transaction']}/paiement"
    page = app_test.get(adresse).get_data(as_text=True)
    nom = BeautifulSoup(page, 'html.parser').find('input', attrs={'name': 'soumission_paiement'}).find_parent('form')['data-nav-formulaire']
    champs = {cle: valeurs[0] for cle, valeurs in _champs(page, contient='soumission_paiement').items()}
    champs.update(montant='703.30', date_paiement='2026-10-05', mode_paiement='Virement')
    refus = _sans_recharger(app_test, adresse, champs, nom)
    lu = refus.get_json()
    assert (refus.status_code, lu['etat']) == (422, 'refus')
    assert any('Ce paiement contient peut-être un frais avancé' in m for m in lu['messages'])
    rendu = BeautifulSoup(lu['formulaire_html'], 'html.parser').find('form', attrs={'data-nav-formulaire': nom})
    assert rendu['action'] == adresse
    assert rendu.select_one('[data-carte-confirmation] input[name=frais_confirme]') is not None
    assert _lire(db_test, 'SELECT id FROM flux_paiements_details') == []

    ordinaire = _sans_recharger(app_test, adresse, dict(champs, montant='0'), nom).get_json()
    assert (ordinaire['etat'], ordinaire['formulaire_html']) == ('refus', None)
    accepte = _sans_recharger(app_test, adresse, dict(champs, frais_confirme='1'), nom).get_json()
    assert accepte['etat'] == 'succes'
    assert [d['montant_paye'] for d in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')] == [70330]

def test_modifier_une_depense_demandee_dit_ou_aller_sans_balise(app_test, db_test):
    from tests.test_v11_regul_guide import _champs
    _semer(db_test)
    _demander(app_test)
    adresse, nom = f'/depenses/{DEP}/modifier', f'depense_form-/depenses/{DEP}/modifier'
    champs = {cle: valeurs[0] for cle, valeurs in _champs(app_test.get(adresse).get_data(as_text=True), contient='date_depense').items()}
    champs['montant'] = '50.00'
    lu = _sans_recharger(app_test, adresse, champs, nom).get_json()
    assert lu['etat'] == 'refus' and len(lu['messages']) == 1
    assert 'Modification refusée : cette dépense est demandée à un locataire.' in lu['messages'][0] and '<' not in lu['messages'][0]
    lien = BeautifulSoup(lu['formulaire_html'], 'html.parser').select_one(f'form[data-nav-formulaire="{nom}"] [data-carte-confirmation] a')
    assert lien['href'] == f'/depenses/{DEP}/frais'
    entiere = BeautifulSoup(app_test.post(adresse, data=champs).get_data(as_text=True), 'html.parser')
    assert entiere.find('a', href=f'/depenses/{DEP}/frais', class_='alert-link') is not None
    assert _lire(db_test, 'SELECT montant FROM depenses') == [{'montant': 4530}]

def _bloc_du_refus(client):
    page = BeautifulSoup(client.get(f'/depenses/{DEP}/frais').get_data(as_text=True), 'html.parser')
    assert page.find(id='form-frais-demande') is None
    return page.find(attrs={'data-testid': 'frais-refus'})

def test_sans_locataire_possible_la_page_dit_pourquoi(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import services.mention_decompte as mention
    _semer(db_test)
    with monkeypatch.context() as m:
        m.setattr(mention, 'refus_tva_du_locataire', lambda loc: (mention.PHRASE_TVA, ()))
        bloc = _bloc_du_refus(app_test)
    assert (bloc.get_text(strip=True), 'alert-warning' in bloc['class']) == (frais.PHRASE_TVA, True)
    _executer(db_test, "UPDATE locataires SET periodicite_avis = 'trimestriel'")
    assert _bloc_du_refus(app_test).get_text(strip=True).startswith("L'avis de ce locataire est trimestriel")
    _executer(db_test, 'UPDATE locataires SET archive = 1')
    assert _bloc_du_refus(app_test).get_text(strip=True).startswith("Aucun locataire n'occupait le bien")

def test_impot_sur_les_societes_le_refus_reste_ouvert(app_test, db_test):
    _semer(db_test)
    _executer(db_test, "UPDATE societes SET regime_fiscal = 'IS'")
    bloc = _bloc_du_refus(app_test)
    assert (bloc.get_text(strip=True), 'alert-warning' in bloc['class']) == (frais.PHRASE_IS, True)

def test_loyer_deja_paye_l_avertissement_ne_dit_pas_de_noter_zero(app_test, db_test):
    from tests.test_paye_par_locataire import _noter_le_paiement
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    saisie = {'date_paiement': '2026-10-05', 'mode_paiement': 'Virement'}
    _noter_le_paiement(app_test, flux['id_transaction'], montant='658.00', **saisie)
    texte = _texte(_noter_le_paiement(app_test, flux['id_transaction'], montant='45.30', **saisie))
    assert 'Le loyer de ce mois est déjà payé : notez le frais sur sa page' in texte
    assert [d['montant_paye'] for d in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')] == [65800]

def test_la_retenue_sur_le_depot_solde_le_frais_sans_le_reclamer_deux_fois(app_test, db_test):
    _semer(db_test)
    _demander(app_test)
    (ligne,) = _frais(db_test)
    app_test.post(f"/depenses/{DEP}/frais/{ligne['id']}/paiement",
                  data={'date_paiement': '2026-10-05', 'moyen': frais.MOYEN_DEPOT})
    assert (_frais(db_test)[0]['moyen'], frais.frais_du_locataire(LOC)[1]) == (frais.MOYEN_DEPOT, 0)

@pytest.mark.parametrize('sql', [
    "UPDATE depenses SET id_bien = ''",
    "UPDATE depenses SET id_bien = 'bien_x'",
    "UPDATE depenses SET id_travaux = 'T1'",
    "UPDATE locataires SET date_entree_bail = '2026-12-01'",
])
def test_autres_refus_rien_d_ecrit(app_test, db_test, sql):
    _semer(db_test)
    _executer(db_test, sql)
    assert _demander(app_test).status_code == 200
    assert _frais(db_test) == []
    assert _categorie(db_test) == 'Travaux / Entretien'

def test_la_part_d_une_facture_repartie_est_refusee(app_test, db_test):
    _semer(db_test, depense=False)
    _executer(db_test, "INSERT INTO factures_reparties (id_facture, date_facture, date_paiement, categorie, montant_total, "
                       "id_societe_payeuse, payeur_libelle, id_societe_nommee, cle) VALUES ('F1', '2026-10-03', '2026-10-03', "
                       "'Travaux / Entretien', 4530, ?, '', ?, 'montants')", (SOC, SOC))
    _executer(db_test, "INSERT INTO depenses (id_depense, id_facture_repartie, id_societe, id_bien, montant, categorie, "
                       "date_depense, libelle, rang_repartition, poids_numerique) VALUES (?, 'F1', ?, ?, 4530, "
                       "'Travaux / Entretien', '2026-10-03', 'Part', 1, '4530')", (DEP, SOC, BIEN))
    assert "Cette dépense est la part d'une facture répartie" in _texte(_demander(app_test))
    assert _frais(db_test) == []
    assert _categorie(db_test) == 'Travaux / Entretien'

def test_exercice_declare_refuse_la_demande(app_test, db_test):
    _semer(db_test)
    _executer(db_test, "UPDATE societes SET regime_fiscal = 'LMNP'")
    _executer(db_test, "INSERT INTO declarations_deposees (id_societe, nature, periode_debut, periode_fin, date_depot) "
                       "VALUES (?, '2031', '2026-01-01', '2026-12-31', '2027-04-30')", (SOC,))
    reponse = _demander(app_test)
    assert frais.PHRASE_EXERCICE in _texte(reponse)
    assert _frais(db_test) == []

def test_tva_illisible_dit_qu_elle_n_a_pas_ete_lue(app_test, db_test, monkeypatch):
    import services.mention_decompte as mention
    _semer(db_test)
    monkeypatch.setattr(mention, 'refus_tva_du_locataire', lambda loc: (mention.PHRASE_TVA_ILLISIBLE, ()))
    texte = _texte(_demander(app_test))
    assert frais.PHRASE_TVA_NON_LUE in texte
    assert frais.PHRASE_TVA not in texte
    assert _frais(db_test) == []
    assert _categorie(db_test) == 'Travaux / Entretien'

def test_locataire_parti_avant_le_mois_demande_est_refuse(app_test, db_test, monkeypatch):
    import db.gestion as gestion
    _semer(db_test)
    vraie = gestion.analyser_fin_bail
    monkeypatch.setattr(gestion, 'analyser_fin_bail',
                        lambda *a, **k: {**vraie(*a, **k), 'fin': '2026-09-30', 'cause': 'sortie'})
    texte = _texte(_demander(app_test))
    assert "Ce locataire est parti avant octobre 2026 : choisissez un mois où il occupait le bien." in texte
    assert _frais(db_test) == []
    assert _categorie(db_test) == 'Travaux / Entretien'

def _choisi(reponse, champ):
    """Documentation retirée de la version publique."""
    (option,) = BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select(f'#form-frais-demande #{champ} option[selected]')
    return option['value']

@pytest.mark.parametrize('jour, depart, attendu', [
    (date(2026, 12, 28), '', '2026-12'),
    (date(2027, 1, 5), '', '2027-01'),
    (date(2027, 1, 5), '2026-12-31', '2026-12'),
], ids=['meme_mois', 'mois_passe', 'parti'])
def test_le_mois_propose_nomme_la_depense_sur_le_document_a_venir(app_test, db_test, monkeypatch, jour, depart, attendu):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _executer(db_test, "UPDATE depenses SET date_depense = '2026-12-12'")
    if depart:
        _executer(db_test, "UPDATE locataires SET statut_locataire = 'Sorti', date_expiration_bail = ?", (depart,))
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: jour)
    propose = _choisi(app_test.get(f'/depenses/{DEP}/frais'), 'mois')
    assert propose == attendu
    _demander(app_test, mois=propose)
    assert frais.frais_du_document(LOC, attendu)['lignes'] == [('Bip de garage', 4530)]

def test_une_saisie_refusee_garde_le_mois_choisi(app_test, db_test, monkeypatch):
    _semer(db_test)
    monkeypatch.setattr(frais, 'aujourd_hui', lambda: date(2026, 11, 10))
    assert _choisi(_demander(app_test, mois=MOIS, nature='x'), 'mois') == MOIS
    assert _frais(db_test) == []

def test_la_fiche_et_le_bilan_de_sortie_ne_montrent_les_frais_que_s_il_y_en_a(app_test, db_test):
    _semer(db_test)
    fiche = f'/portefeuille/locataires/{LOC}'
    bilan = f'/locataires/{LOC}/sortie/bilan?date_sortie=2026-10-31'
    assert 'data-testid="frais-avances"' not in app_test.get(fiche).get_data(as_text=True)
    assert 'frais-non-rembourses' not in app_test.get(bilan).get_data(as_text=True)
    _demander(app_test)
    assert f"Reste dû : {montant_signe_fr(4530)}" in _texte(app_test.get(fiche))
    assert f"Frais avancés non remboursés : {montant_signe_fr(4530)}, non compris dans ce solde." in _texte(app_test.get(bilan))

    assert ("Si vous les retenez sur le dépôt : ajoutez-les d'abord aux « Autres retenues » du dépôt, puis notez le paiement sur la "
            "page du frais.") in _texte(app_test.get(bilan))
    assert ("Ajoutez d'abord la somme aux « Autres retenues » du dépôt : noter ce paiement ne change pas la somme à rendre."
            ) in _texte(app_test.get(f'/depenses/{DEP}/frais'))

def test_le_bilan_remis_dit_le_frais_encore_du(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    rendus = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fictif')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: rendus.append(page) or b'%PDF-1.4')
    _semer(db_test)
    _executer(db_test, "UPDATE locataires SET date_expiration_bail = '2026-10-31', renouvellement_tacite = 0")
    pdf = f'/locataires/{LOC}/sortie/bilan/pdf'
    assert app_test.get(pdf).status_code == 200 and 'frais-non-rembourses' not in rendus[-1]
    _demander(app_test)
    assert app_test.get(pdf).status_code == 200 and len(rendus) == 2
    phrase = BeautifulSoup(rendus[-1], 'html.parser').find(attrs={'data-testid': 'frais-non-rembourses'})
    assert ' '.join(phrase.get_text().split()) == ' '.join(
        f"Frais avancés non remboursés : {montant_signe_fr(4530)}, non compris dans ce solde.".split())
    (ligne,) = _frais(db_test)
    app_test.post(f"/depenses/{DEP}/frais/{ligne['id']}/paiement", data={'date_paiement': '2026-10-05', 'moyen': 'Virement'})
    assert app_test.get(pdf).status_code == 200 and 'frais-non-rembourses' not in rendus[-1]

def test_une_lecture_ratee_des_frais_demandes_se_dit_sur_la_liste(app_test, db_test, monkeypatch):
    import routes.depenses as ecran

    def ratee(ids):
        raise sqlite3.OperationalError('base occupée')
    _semer(db_test)
    assert 'data-testid="frais-non-lus"' not in app_test.get('/depenses').get_data(as_text=True)
    monkeypatch.setattr(ecran, 'depenses_avec_frais', ratee)
    assert 'Frais demandés aux locataires : non lus.' in _texte(app_test.get('/depenses'))

def test_un_double_envoi_de_paiement_ne_montre_pas_l_avertissement(app_test, db_test):
    from tests.test_v11_regul_guide import _champs
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    adresse = f"/flux/{flux['id_transaction']}/paiement"
    champs = {nom: valeurs[0] for nom, valeurs in
              _champs(app_test.get(adresse).get_data(as_text=True), contient='soumission_paiement').items()}
    champs.update(montant='658.00', date_paiement='2026-10-05', mode_paiement='Virement')
    app_test.post(adresse, data=champs, follow_redirects=True)
    seconde = app_test.post(adresse, data=champs, follow_redirects=True)
    assert 'contient peut-être un frais avancé' not in _texte(seconde)
    assert [d['montant_paye'] for d in _lire(db_test, 'SELECT montant_paye FROM flux_paiements_details')] == [65800]

@pytest.mark.parametrize('deja, tape, contient, conseil', [
    (None, '703.30', 4530, 65800),
    (None, '685.70', 4530, 64040),
    (None, '760.00', 4530, 65800),
    ('648.00', '50.00', 4530, 470),
    ('648.00', '45.30', 4530, None),
])
def test_le_montant_conseille_sur_le_loyer_vient_du_paiement_tape(app_test, db_test, deja, tape, contient, conseil):
    from tests.test_paye_par_locataire import _noter_le_paiement
    _semer(db_test)
    _demander(app_test)
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    saisie = {'date_paiement': '2026-10-05', 'mode_paiement': 'Virement'}
    if deja:
        _noter_le_paiement(app_test, flux['id_transaction'], montant=deja, **saisie)
    texte = _texte(_noter_le_paiement(app_test, flux['id_transaction'], montant=tape, **saisie))
    assert f'Ce paiement contient peut-être un frais avancé de {montant_signe_fr(contient)}. ' + (
        f'Notez {montant_signe_fr(conseil)} ici, et le frais sur sa page' if conseil else 'Notez le frais sur sa page, sinon') in texte
    assert len(_lire(db_test, 'SELECT id FROM flux_paiements_details')) == (1 if deja else 0)

@pytest.mark.parametrize('tape, contient, conseil', [
    ('703.30', 4530, 65800), ('715.30', 5730, 65800), ('700.00', 5730, None)], ids=['un_seul', 'les_deux', 'on_ne_sait_pas'])
def test_deux_frais_dus_le_conseil_ne_devine_pas(app_test, db_test, tape, contient, conseil):
    from tests.test_paye_par_locataire import _noter_le_paiement
    _semer(db_test)
    _demander(app_test)
    _depense(db_test, 'dep_cle', 1200)
    _demander(app_test, 'dep_cle', nature='Double de clé')
    (flux,) = _lire(db_test, 'SELECT id_transaction FROM flux_financiers')
    texte = _texte(_noter_le_paiement(app_test, flux['id_transaction'], montant=tape, date_paiement='2026-10-05',
                                      mode_paiement='Virement'))
    assert f'un frais avancé de {montant_signe_fr(contient)}. ' + (
        f'Notez {montant_signe_fr(conseil)} ici' if conseil else 'Notez ici le loyer seul, et chaque frais sur sa page') in texte
