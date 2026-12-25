"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from tests.test_v11_regul_guide import (ANNEE, DURAND, MARTIN, PETIT, _champs, _locataire, _nb_dossiers, _page,
                                        _poster, _sql, _texte, _visible)

PHRASE_TVA = ("Ce bail est soumis à la TVA : le logiciel n'établit pas encore la régularisation de ses charges. "
              "Établissez-la hors du logiciel.")
PHRASE_RENSEIGNER = ("La TVA de ce bien n'est pas renseignée : le logiciel ne peut pas établir la régularisation de "
                     "ses charges. Complétez d'abord la fiche du bien.")
ECARTES = 'Pas proposés cette année : '
RESTO = MARTIN

def _commercial(db, loc, nom, *, nature='ht'):
    """Documentation retirée de la version publique."""
    _locataire(db, loc, 12, 20000)
    bien = f'BIEN-{loc}'
    soc = _sql(db, 'SELECT id_societe FROM biens WHERE id_bien = ?', (bien,))[0]['id_societe']
    _sql(db, "UPDATE societes SET regime_fiscal = 'IS', assujetti_tva = 1 WHERE id_societe = ?", (soc,))
    _sql(db, "UPDATE biens SET type_lot = 'Local commercial', regime_location = 'Commercial 3-6-9', taux_tva = 20 "
             "WHERE id_bien = ?", (bien,))
    _sql(db, 'UPDATE locataires SET identite_complete = ? WHERE id_locataire = ?', (nom, loc))
    if nature:
        _sql(db, 'INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, ?, ?)',
             (f'tva_nature_loyer:{bien}', nature, soc))

def _soumis_et_a_renseigner(*ids):
    """Documentation retirée de la version publique."""
    from db.core import get_db_context
    from db.tva_saisie import preneurs_soumis_a_la_tva
    with get_db_context() as conn:
        return preneurs_soumis_a_la_tva(conn, [{'id_locataire': i} for i in ids])

def _forger(app_test, champs):
    """Documentation retirée de la version publique."""
    return _poster(app_test, champs, id_locataire=champs['id_locataire'] + [RESTO],
                   **{f'ca_{RESTO}': '240000', f'cr_{RESTO}': '2900.00', f'statut_{RESTO}': 'A régulariser',
                      f'notes_{RESTO}': '', f'cr_{DURAND}': '1300.00'})

def test_t3_le_guide_nomme_le_bail_soumis_et_refuse_l_envoi_force(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _locataire(db_test, DURAND, 12, 10000)
    assert _soumis_et_a_renseigner(RESTO, DURAND) == ([RESTO], [])
    page = _page(app_test)
    champs = _champs(page)
    assert champs['id_locataire'] == [DURAND]
    assert f'{ECARTES}RESTO (bail soumis à la TVA).' in _visible(page)
    html = _texte(_forger(app_test, champs))
    assert PHRASE_TVA in html
    assert (_nb_dossiers(db_test, RESTO), _nb_dossiers(db_test, DURAND)) == (0, 1)

def test_tous_ecartes_la_phrase_reste_et_donne_un_motif_court_a_chacun(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _commercial(db_test, PETIT, 'PETIT', nature=None)
    _locataire(db_test, DURAND, 12, 10000)
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (DURAND,))
    assert _soumis_et_a_renseigner(DURAND, PETIT, RESTO) == ([PETIT, RESTO], [PETIT])
    visible = _visible(_page(app_test))
    attendu = (f'{ECARTES}DURAND (charges au forfait), PETIT (TVA du bien à renseigner), '
               'RESTO (bail soumis à la TVA).')
    assert attendu in visible and visible.count(ECARTES) == 1
    assert 'Aucun flux financier trouvé' not in visible

    _sql(db_test, "UPDATE locataires SET type_charges = 'Provision' WHERE id_locataire = ?", (DURAND,))
    _sql(db_test, "UPDATE biens SET regime_location = 'Mobilité' WHERE id_bien = ?", (f'BIEN-{DURAND}',))
    assert attendu in _visible(_page(app_test))

def test_la_phrase_reste_au_reaffichage_apres_un_refus(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _locataire(db_test, DURAND, 12, 10000)
    assert _soumis_et_a_renseigner(RESTO, DURAND) == ([RESTO], [])
    html = _poster(app_test, _champs(_page(app_test)), date_reg='',
                   **{f'cr_{DURAND}': '1300.00', f'statut_{DURAND}': 'Régularisé'})
    assert _nb_dossiers(db_test, DURAND) == 0 and _champs(html)['id_locataire'] == [DURAND]
    assert f'{ECARTES}RESTO (bail soumis à la TVA).' in _visible(html)

def test_temoin_aucun_ecarte_aucune_phrase(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    assert _soumis_et_a_renseigner(DURAND) == ([], [])
    assert ECARTES.strip(' :') not in _visible(_page(app_test))

def _sortir(app_test, loc):
    jour = f'{ANNEE}-09-30'
    reponse = app_test.post(f'/locataires/{loc}/sortie', follow_redirects=True, data={
        'date_sortie': jour, 'remise_cles': jour, 'dg_montant': '700.00', 'dg_loyers': '0', 'dg_degradations': '0',
        'dg_nettoyage': '0', 'dg_autres': '0', 'statut_dg': 'En cours', 'notes_edl': 'RAS',
        'exception_edl_sortie': 'on', 'exception_edl_note': 'EDL papier fictif signé.'})
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    visible = _visible(html)
    assert 'Sortie enregistrée' in visible
    return visible, BeautifulSoup(html, 'html.parser')

def _depense(db, loc, montant=900000):
    soc = _sql(db, 'SELECT id_societe FROM biens WHERE id_bien = ?', (f'BIEN-{loc}',))[0]['id_societe']
    _sql(db, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
             "recuperable, archive) VALUES (?, ?, 'Entretien et réparations', 'Chaudière', ?, ?, ?, 1, 0)",
         (f'DEP-{loc}', f'{ANNEE}-06-01', montant, soc, f'BIEN-{loc}'))

def test_t9_sortie_d_un_bail_soumis_la_phrase_et_aucun_complement(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _depense(db_test, RESTO)
    assert _soumis_et_a_renseigner(RESTO) == ([RESTO], [])
    visible, _soupe = _sortir(app_test, RESTO)
    assert PHRASE_TVA in visible
    for absent in ('Régularisation nécessaire', 'Créer la régularisation', 'est donc incomplet',
                   'Aucune régularisation de charges à effectuer'):
        assert absent not in visible, absent

def test_t9_sortie_tva_a_renseigner_la_phrase_et_le_lien_vers_le_bien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO', nature=None)
    assert _soumis_et_a_renseigner(RESTO) == ([RESTO], [RESTO])
    visible, soupe = _sortir(app_test, RESTO)
    assert PHRASE_RENSEIGNER in visible and 'Régularisation nécessaire' not in visible
    assert soupe.find('a', href=f'/biens/{"BIEN-" + RESTO}/modifier', class_='alert-link') is not None

def _aucun_message_de_charges(visible, soupe, loc):
    """Documentation retirée de la version publique."""
    for absent in ('Régularisation nécessaire', 'de complément', 'de trop-perçu', 'Créer la régularisation',
                   'Aucune régularisation de charges à effectuer', 'au forfait', 'ne sont pas encore connues',
                   PHRASE_TVA, PHRASE_RENSEIGNER):
        assert absent not in visible, absent
    assert soupe.find('a', href=f'/locataires/{loc}/modifier', class_='alert-link') is None

def test_t9_bis_sortie_d_un_local_taxe_au_forfait_aucun_message(app_test, db_test):
    """Documentation retirée de la version publique."""
    _commercial(db_test, RESTO, 'RESTO')
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (RESTO,))
    _depense(db_test, RESTO)
    assert _soumis_et_a_renseigner(RESTO) == ([RESTO], [])
    visible, soupe = _sortir(app_test, RESTO)
    _aucun_message_de_charges(visible, soupe, RESTO)

def test_t9_ter_sortie_d_un_meuble_au_forfait_aucun_message(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (DURAND,))
    _sql(db_test, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = ?", (f'BIEN-{DURAND}',))
    _depense(db_test, DURAND)
    assert _soumis_et_a_renseigner(DURAND) == ([], [])
    visible, soupe = _sortir(app_test, DURAND)
    _aucun_message_de_charges(visible, soupe, DURAND)

def _ecart_et_vrai_lien(visible, soupe, loc):
    """Documentation retirée de la version publique."""
    lien = soupe.find('a', string='Créer la régularisation')
    assert lien is not None and lien['href'].startswith('/regularisation/ajouter?')
    assert f'locataire={loc}' in lien['href'] and f'annee={ANNEE}' in lien['href']
    assert '<a ' not in visible
    from db.loyers import calculer_charges_reelles
    return calculer_charges_reelles(loc, ANNEE)['ecart']

def test_t9_temoin_sortie_d_un_logement_inchangee(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, DURAND, 100000)
    assert _soumis_et_a_renseigner(DURAND) == ([], [])
    visible, soupe = _sortir(app_test, DURAND)
    ecart = _ecart_et_vrai_lien(visible, soupe, DURAND)
    assert ecart < 0
    assert (f'Régularisation nécessaire : {abs(ecart) / 100:.2f} € de trop-perçu à rembourser au locataire. '
            'À confirmer avec le décompte définitif avant tout remboursement. Créer la régularisation') in visible
    assert PHRASE_TVA not in visible and PHRASE_RENSEIGNER not in visible

def test_t9_temoin_complement_le_lien_est_un_vrai_lien(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, DURAND)
    visible, soupe = _sortir(app_test, DURAND)
    ecart = _ecart_et_vrai_lien(visible, soupe, DURAND)
    assert ecart > 0
    assert (f'Régularisation nécessaire : le locataire doit {ecart / 100:.2f} € de complément de charges. '
            'Créer la régularisation') in visible
