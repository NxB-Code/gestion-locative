"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import openpyxl
import pytest
from bs4 import BeautifulSoup

from tests.test_arborescence_actions_lot_a import _fichiers_isoles  # noqa: F401
from tests.test_arborescence_modifications_g import form, refs  # noqa: F401

LOC = 'ui_loc_complete'
BIEN = 'ui_bien_complete'
URL = f'/locataires/{LOC}/modifier'
RETOUR = f'/locataires/{LOC}/remettre-actif'
SORTIE = f'/locataires/{LOC}/sortie'
MSG_SORTIE = ("Pour enregistrer un départ, utilisez « Enregistrer la sortie » : la date, le dépôt de garantie et le solde y "
              "sont traités.")
MSG_PREAVIS = "Laissez Actif et saisissez la date du congé : le loyer reste dû pendant le préavis."
BOUTON = "Ce locataire n'est pas sorti : remettre Actif"

def _ecrire(db, requete, params=()):
    c = sqlite3.connect(db)
    c.execute(requete, params)
    c.commit()
    c.close()

def _lire(db, requete, params=()):
    c = sqlite3.connect(db)
    try:
        return c.execute(requete, params).fetchall()
    finally:
        c.close()

def _fiche(db, identifiant=LOC):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        return dict(c.execute("SELECT * FROM locataires WHERE id_locataire = ?", (identifiant,)).fetchone())
    finally:
        c.close()

def _statut(db, identifiant=LOC):
    return _fiche(db, identifiant)['statut_locataire']

def _poser(db, statut, identifiant=LOC):
    _ecrire(db, "UPDATE locataires SET statut_locataire = ? WHERE id_locataire = ?", (statut, identifiant))

def _donnees(app, url=URL):
    """Documentation retirée de la version publique."""
    reponse = app.get(url)
    assert reponse.status_code == 200
    formulaire = form(reponse.get_data(as_text=True), 'notes')
    return {cle: valeur for cle, valeur in formulaire['data'].items() if 'disabled' not in formulaire['champs'][cle]}

def _page(reponse):
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser')

def _statuts_proposes(app, url=URL):
    return [o.get('value') for o in _page(app.get(url)).select('select#statut_locataire option')]

def _flashs(app):
    with app.session_transaction() as sess:
        return ' '.join(str(m) for _, m in sess.get('_flashes', []))

def _navigation(app, donnees):
    from services.navigation_unifiee import signer_retour
    with app.application.test_request_context('/portefeuille'):
        retour = signer_retour('/portefeuille')
    corps = dict(donnees, nav_retour=retour, nav_formulaire='fiche-statut')
    return app.post(URL, data=corps, headers={'X-Navigation-Unifiee': '1', 'X-Nav-Requete': 'r-statut',
                                              'X-Nav-Formulaire': 'fiche-statut'})

def test_sorti_coordonnees_enregistrees_avec_les_cles_de_la_page(app_test, db_test, refs):  # noqa: F811
    _poser(db_test, 'Sorti')
    reponse = _navigation(app_test, dict(_donnees(app_test), telephone='0600'))
    assert reponse.status_code == 200 and reponse.get_json()['etat'] == 'succes', reponse.get_json()
    assert _fiche(db_test)['telephone'] == '0600'

def test_sorti_loyer_change_reste_refuse_rien_d_ecrit(app_test, db_test, refs):  # noqa: F811
    _poser(db_test, 'Sorti')
    avant = _fiche(db_test)
    reponse = _navigation(app_test, dict(_donnees(app_test), telephone='0600', loyer_hc_bail='999.00'))
    assert reponse.status_code == 422 and reponse.get_json()['etat'] == 'refus'
    assert reponse.get_json()['messages'][0].endswith('Champs bloqués : loyer_hc_bail')
    assert _fiche(db_test) == avant

def test_passage_a_sorti_refuse_lien_vers_la_sortie_saisie_gardee(app_test, db_test, refs):  # noqa: F811
    avant = _fiche(db_test)
    reponse = app_test.post(URL, data=dict(_donnees(app_test), statut_locataire='Sorti', telephone='0600'))
    assert reponse.status_code == 200
    page = _page(reponse)
    assert MSG_SORTIE in page.get_text()
    assert any(a.get('href', '').startswith(SORTIE) and a.get_text(strip=True) == 'Enregistrer la sortie'
               for a in page.select('a.alert-link'))
    assert page.select_one('input[name=telephone]')['value'] == '0600'
    assert [o.get('value') for o in page.select('select#statut_locataire option')] == ['Actif']
    assert _fiche(db_test) == avant

def test_passage_a_sorti_refuse_sans_rechargement_avec_le_lien(app_test, db_test, refs):  # noqa: F811
    avant = _fiche(db_test)
    reponse = _navigation(app_test, dict(_donnees(app_test), statut_locataire='Sorti'))
    corps = reponse.get_json()
    assert reponse.status_code == 422 and corps['etat'] == 'refus' and corps['messages'] == [MSG_SORTIE], corps
    bloc = BeautifulSoup(corps['formulaire_html'], 'html.parser')
    assert bloc.select_one('form')['data-nav-formulaire'] == 'fiche-statut'
    assert bloc.select_one('[data-carte-confirmation] a')['href'].startswith(SORTIE)
    assert _fiche(db_test) == avant

def test_sorti_n_est_propose_qu_a_la_creation(app_test, db_test, refs):  # noqa: F811
    assert _statuts_proposes(app_test) == ['Actif']

    assert _statuts_proposes(app_test, '/locataires/ajouter') == ['', 'Actif', 'Sorti']

def test_a_la_creation_en_preavis_refuse_sorti_permis(app_test, db_test, refs):  # noqa: F811
    donnees = dict(_donnees(app_test, '/locataires/ajouter'), id_locataire='CHS-NEUF', identite_complete='Fictif Neuf',
                   id_bien_affecte=BIEN, type_charges='Provision', date_entree_bail='2017-01-01',
                   date_expiration_bail='2020-01-01', loyer_hc_bail='500.00', nb_mois_dg='0', depot_garantie='0')
    reponse = app_test.post('/locataires/ajouter', data=dict(donnees, statut_locataire='En préavis'))
    assert reponse.status_code == 200 and MSG_PREAVIS in _page(reponse).get_text()
    assert _lire(db_test, "SELECT COUNT(*) FROM locataires WHERE id_locataire = 'CHS-NEUF'") == [(0,)]
    assert app_test.post('/locataires/ajouter', data=dict(donnees, statut_locataire='Sorti')).status_code == 302
    assert _statut(db_test, 'CHS-NEUF') == 'Sorti'

def _boutons(app, url=URL):
    page = _page(app.get(url))
    return [f for f in page.select('form') if f.get('action') == RETOUR and BOUTON in f.get_text()]

def test_retour_permis_puis_le_loyer_se_genere_de_nouveau(app_test, db_test, refs, monkeypatch):  # noqa: F811
    from db.loyers import generer_flux_mensuels
    _poser(db_test, 'Sorti')
    avant = _fiche(db_test)
    for url in (URL, URL + '?vue_fiche=lecture'):
        assert len(_boutons(app_test, url)) == 1, url
    monkeypatch.setitem(app_test.application.config, 'WTF_CSRF_ENABLED', True)
    assert app_test.post(RETOUR).status_code == 400 and _statut(db_test) == 'Sorti'
    jeton = _boutons(app_test)[0].select_one('input[name=csrf_token]')['value']
    assert app_test.post(RETOUR, data={'csrf_token': jeton}).status_code == 302
    assert _fiche(db_test) == dict(avant, statut_locataire='Actif')
    assert _lire(db_test, "SELECT COUNT(*) FROM journal_audit WHERE entite_id = ? AND detail_avant = 'statut=Sorti' "
                          "AND detail_apres = 'statut=Actif'", (LOC,)) == [(1,)]
    mois = date.today().strftime('%Y-%m')
    generer_flux_mensuels(mois)
    assert _lire(db_test, "SELECT COUNT(*) FROM flux_financiers WHERE id_locataire = ? AND mois_facturation = ?",
                 (LOC, mois)) == [(1,)]
    assert _boutons(app_test) == []

def _tracer(db, trace):
    if trace == 'restitution':
        _ecrire(db, "INSERT INTO restitutions_dg (id_restitution, id_locataire) VALUES ('CHS-R', ?)", (LOC,))
    elif trace == 'occupation':
        _ecrire(db, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin) "
                    "VALUES (?, ?, '2024-01-01', '2025-01-01')", (BIEN, LOC))
    elif trace == 'journal':
        from services.journal_sortie import preparer_reserve
        c = sqlite3.connect(db)
        preparer_reserve(c)
        c.execute("INSERT INTO journal_sorties_reserve (id_operation, id_locataire, date_operation, faits) "
                  "VALUES ('CHS-J', ?, '2025-01-01', '{}')", (LOC,))
        c.commit()
        c.close()
    else:
        _ecrire(db, "UPDATE locataires SET archive = 1 WHERE id_locataire = ?", (LOC,))

@pytest.mark.parametrize('trace, phrase', [
    ('restitution', 'une restitution de dépôt de garantie est enregistrée'),
    ('occupation', "l'historique d'occupation porte une date de fin"),
    ('journal', 'la sortie figure au journal des sorties'),
    ('archive', 'la fiche est archivée'),
])
def test_retour_refuse_pour_chaque_trace_de_sortie(app_test, db_test, refs, trace, phrase):  # noqa: F811
    _poser(db_test, 'Sorti')
    _tracer(db_test, trace)
    assert BOUTON not in app_test.get(URL).get_data(as_text=True)
    assert app_test.post(RETOUR).status_code == 302
    assert phrase in _flashs(app_test)
    assert _statut(db_test) == 'Sorti'

def test_retour_refuse_bien_deja_occupe_nomme_l_autre_locataire(app_test, db_test, refs):  # noqa: F811
    _poser(db_test, 'Sorti')
    _ecrire(db_test, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, statut_locataire, "
                     "date_entree_bail, date_expiration_bail) VALUES ('CHS-AUTRE', 'Occupant Fictif', ?, 'Actif', "
                     "'2020-01-01', '2033-01-01')", (BIEN,))
    reponse = app_test.post(RETOUR)
    assert reponse.status_code == 302
    assert 'Occupant Fictif' in _flashs(app_test)
    assert _statut(db_test) == 'Sorti'

def test_retour_appele_deux_fois(app_test, db_test, refs):  # noqa: F811
    _poser(db_test, 'Sorti')
    assert app_test.post(RETOUR).status_code == 302 and _statut(db_test) == 'Actif'
    assert app_test.post(RETOUR).status_code == 302
    assert "n'est pas « Sorti »" in _flashs(app_test)
    assert _lire(db_test, "SELECT COUNT(*) FROM journal_audit WHERE entite_id = ? AND detail_apres = 'statut=Actif'",
                 (LOC,)) == [(1,)]

def test_sortie_enregistree_normalement_la_fiche_reste_verrouillee(app_test, db_test, refs):  # noqa: F811
    page = app_test.get(f'{SORTIE}?date_sortie={date.today().isoformat()}')
    assert page.status_code == 200

    champs = form(page.get_data(as_text=True), 'remise_cles')['data']
    champs['remise_cles'] = date.today().isoformat()
    assert champs['date_sortie'] == champs['date_proposee'] == date.today().isoformat()
    assert champs['dg_loyers'] == champs['dg_montant']

    reponse = app_test.post(SORTIE, data=champs)
    assert 'EDL de sortie absent ou non valide' in _page(reponse).get_text() and _statut(db_test) == 'Actif'
    champs.update(exception_edl_sortie='1', exception_edl_note='État des lieux papier')
    reponse = app_test.post(SORTIE, data=dict(champs, dg_loyers=f"{float(champs['dg_montant']) + 1:.2f}"))
    assert 'Les déductions (' in _page(reponse).get_text() and _statut(db_test) == 'Actif'

    reponse = app_test.post(SORTIE, data=dict(champs, dg_loyers=champs['dg_montant']))
    assert reponse.status_code == 302, [a.get_text(' ', strip=True) for a in _page(reponse).select('.alert')]
    assert _statut(db_test) == 'Sorti'
    assert BOUTON not in app_test.get(URL).get_data(as_text=True)
    assert app_test.post(RETOUR).status_code == 302 and _statut(db_test) == 'Sorti'
    assert 'ne peut pas être remis' in _flashs(app_test)

def test_modification_en_preavis_refusee_rien_d_ecrit(app_test, db_test, refs):  # noqa: F811
    avant = _fiche(db_test)
    reponse = app_test.post(URL, data=dict(_donnees(app_test), statut_locataire='En préavis'))
    assert reponse.status_code == 200 and MSG_PREAVIS in _page(reponse).get_text()
    assert _fiche(db_test) == avant

def test_fiche_qui_porte_en_preavis_s_enregistre_et_revient_actif(app_test, db_test, refs):  # noqa: F811
    _poser(db_test, 'En préavis')
    assert _statuts_proposes(app_test) == ['En préavis', 'Actif']
    donnees = _donnees(app_test)
    assert donnees['statut_locataire'] == 'En préavis'
    assert app_test.post(URL, data=donnees).status_code == 302
    assert _statut(db_test) == 'En préavis'
    assert app_test.post(URL, data=dict(_donnees(app_test), statut_locataire='Actif')).status_code == 302
    assert _statut(db_test) == 'Actif'

def _classeur(chemin, entetes, lignes):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet('T_Locataires')
    ws.append(['Feuille : T_Locataires'])
    ws.append(entetes)
    for ligne in lignes:
        ws.append(ligne)
    wb.save(chemin)
    return str(chemin)

def test_import_en_preavis_refuse_la_ligne_seule_et_garde_la_fiche_qui_le_porte(db_test, refs, tmp_path):  # noqa: F811
    import importer
    entetes = ['ID_Locataire', 'ID_Bien_Affecte', 'Identite_Complete', 'Loyer_HC_Bail', 'Nb_Mois_DG', 'Statut_Locataire',
               'Periodicite_Revision', 'Type_Charges']
    lignes = [['CHS-PRE', BIEN, 'Fictif Préavis', 500, 0, 'En préavis', 'Annuelle', 'Provision'],
              ['CHS-SOR', BIEN, 'Fictif Sorti', 500, 0, 'Sorti', 'Annuelle', 'Provision']]
    resultat = importer.importer_excel(_classeur(tmp_path / 'n.xlsx', entetes, lignes), mode='insert')
    assert MSG_PREAVIS in str(resultat['erreurs']) and 'CHS-SOR' not in str(resultat['erreurs'])
    assert _lire(db_test, "SELECT id_locataire FROM locataires WHERE id_locataire LIKE 'CHS-%'") == [('CHS-SOR',)]
    _poser(db_test, 'En préavis')
    resultat = importer.importer_excel(_classeur(tmp_path / 'm.xlsx', ['ID_Locataire', 'Telephone', 'Statut_Locataire'],
                                                 [[LOC, '0600', 'En préavis']]), mode='update')
    assert not resultat['erreurs'], resultat['erreurs']
    assert _statut(db_test) == 'En préavis' and _fiche(db_test)['telephone'] == '0600'
