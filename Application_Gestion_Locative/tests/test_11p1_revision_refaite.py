"""Documentation retirée de la version publique."""
import json
import re
import sqlite3

LOC = 'loc_11p1'

def _sql(db_path, requete, params=()):
    conn = sqlite3.connect(db_path)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

def _semer(db_path):
    _sql(db_path, "INSERT INTO societes (id_societe, nom_societe) VALUES ('soc_11p1', 'SCI fictive 11p1')")
    _sql(db_path, "INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, loyer_hc_base, "
                  "charges_base, surface_m2, archive, zone_tendue) VALUES ('bien_11p1', 'soc_11p1', "
                  "'1 rue Fictive, 75020 Paris', 'Appartement', 'Vide', 70000, 0, 40.0, 0, 0)")
    _sql(db_path, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                  "statut_locataire, loyer_hc_bail, loyer_hc_indexe) VALUES (?, 'Durand fictif', 'bien_11p1', "
                  "'2024-02-01', 'Actif', 70000, 70000)", (LOC,))

def _poster(app, loyer, jour, jeton):
    reponse = app.post('/revision/manuelle', data={'id_locataire': LOC, 'nouveau_loyer': loyer, 'date_revision': jour,
                                                   'soumission_revision': jeton})
    with app.session_transaction() as session:
        messages = [m for _, m in session.pop('_flashes', [])]
    return reponse, messages

def _historique(db_path):
    return _sql(db_path, "SELECT date_revision, ancien_loyer, nouveau_loyer FROM historique_revisions "
                         "WHERE id_locataire=? ORDER BY id_revision", (LOC,))

def _loyer(db_path):
    return _sql(db_path, "SELECT loyer_hc_indexe FROM locataires WHERE id_locataire=?", (LOC,))[0][0]

def test_c2b12_correction_le_meme_jour_repart_du_loyer_d_avant(db_test, app_test):
    _semer(db_test)
    r1, _ = _poster(app_test, '7500.00', '2026-06-11', 'a' * 32)
    assert r1.status_code == 302 and _loyer(db_test) == 750000
    r2, messages = _poster(app_test, '750.00', '2026-06-11', 'b' * 32)
    assert r2.status_code == 302
    assert _historique(db_test) == [('2026-06-11', 70000, 750000), ('2026-06-11', 70000, 75000)]
    assert _loyer(db_test) == 75000

    assert 'ancien_loyer=70000' in r2.headers['Location'] and 'ancien_loyer=750000' not in r2.headers['Location']
    assert "Correction de la révision du 11/06/2026 : l'ancien loyer retenu est celui d'avant cette révision " \
           "(700,00 €)." in messages
    variation = _sql(db_test, "SELECT variation_pct FROM historique_revisions WHERE id_locataire=? "
                              "ORDER BY id_revision DESC LIMIT 1", (LOC,))[0][0]
    assert round(variation, 4) == round((75000 / 70000 - 1) * 100, 4)

def test_deux_corrections_le_meme_jour_repartent_toujours_du_premier_ancien_loyer(db_test, app_test):
    _semer(db_test)
    _poster(app_test, '7500.00', '2026-06-11', 'a' * 32)
    _poster(app_test, '75.00', '2026-06-11', 'b' * 32)
    _poster(app_test, '750.00', '2026-06-11', 'c' * 32)
    assert [h[1] for h in _historique(db_test)] == [70000, 70000, 70000]
    assert _loyer(db_test) == 75000

def test_une_date_posterieure_n_est_pas_une_correction(db_test, app_test):
    _semer(db_test)
    _poster(app_test, '750.00', '2025-06-11', 'a' * 32)
    _, messages = _poster(app_test, '760.00', '2026-06-11', 'b' * 32)
    assert _historique(db_test) == [('2025-06-11', 70000, 75000), ('2026-06-11', 75000, 76000)]
    assert not any(m.startswith('Correction de la révision') for m in messages)

def test_locataire_deja_revise_la_correction_repart_de_la_derniere_date(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _poster(app_test, '750.00', '2025-06-11', 'a' * 32)
    _poster(app_test, '7600.00', '2026-06-11', 'b' * 32)
    reponse, messages = _poster(app_test, '760.00', '2026-06-11', 'c' * 32)
    assert _historique(db_test) == [('2025-06-11', 70000, 75000), ('2026-06-11', 75000, 760000), ('2026-06-11', 75000, 76000)]
    assert _loyer(db_test) == 76000 and _ancien_de_la_lettre(reponse) == 75000
    assert "Correction de la révision du 11/06/2026 : l'ancien loyer retenu est celui d'avant cette révision " \
           "(750,00 €)." in messages

def test_rejeu_du_meme_jeton_n_ecrit_rien_de_plus(db_test, app_test):
    _semer(db_test)
    _poster(app_test, '7500.00', '2026-06-11', 'a' * 32)
    _poster(app_test, '750.00', '2026-06-11', 'b' * 32)
    _, messages = _poster(app_test, '750.00', '2026-06-11', 'b' * 32)
    assert len(_historique(db_test)) == 2 and _loyer(db_test) == 75000
    assert not any(m.startswith('Correction de la révision') for m in messages)

def test_11p1_l_ecran_connait_le_loyer_et_l_indice_de_depart(db_test, app_test):
    _semer(db_test)
    _poster(app_test, '7500.00', '2026-06-11', 'a' * 32)
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    trouve = re.search(r'const revisionsFautives = (\{.*?\});', page)
    assert trouve, "l'écran ne porte pas la dernière révision de chaque locataire"
    donnees = json.loads(trouve.group(1))
    assert donnees[LOC]['date'] == '2026-06-11' and donnees[LOC]['ancien'] == 700.0
    assert 'trimestre_ref' in donnees[LOC]

    assert 'function baseDuCalcul(id)' in page and 'const base   = baseDuCalcul(locId);' in page
    assert 'const trimRef = baseDuCalcul(id).trimRef;' in page and 'onchange="majLoyer()"' in page

    assert re.search(r'name="date_revision"[^>]*onchange="majDate\(\)"', page)
    corps = re.search(r'function majDate\(\) \{(.*?)\n\}', page, re.S).group(1)
    assert 'userEdited' not in corps and '!selRef.dataset.choixManuel' in corps
    assert "getElementById('selIrlRef').dataset.choixManuel = '1';" in page

def _corps(page, nom):
    return re.search(r'function ' + nom + r'\([^)]*\) \{(.*?)\n\}', page, re.S).group(1)

def test_11p1_sans_indice_pour_la_base_du_jour_rien_de_faux_n_est_propose(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    pose = _corps(page, 'poserIndiceDeBase')

    assert "document.getElementById('selIrlRef').value = cle;" in pose and 'if (cle)' not in pose
    assert 'afficherBadgeIrlRef(cle);' in pose

    assert 'poserIndiceDeBase(trimRef);' in _corps(page, 'majLoyer')
    date = _corps(page, 'majDate')
    assert re.search(r"if \(!selRef\.dataset\.choixManuel\) \{\s*poserIndiceDeBase\(baseDuCalcul\(id\)\.trimRef\);\s*\}",
                     date)
    assert 'selRef.value' not in date
    calcul = _corps(page, 'calcLoyer')
    sans_calcul = calcul[calcul.index('if (!locId || !loyer || !irlRef || !irlNouv) {'):calcul.index('const nouveauLoyer')]

    assert 'if (inputL.dataset.proposeAuto && inputL.value === inputL.dataset.proposeAuto) inputL.value = \'\';' \
        in sans_calcul
    assert 'inputL.dataset.proposeAuto = inputL.value;' in calcul[calcul.index('const nouveauLoyer'):]

    assert "if (locId && !irlRef && base.trimRef && !trouverCleIrl(base.trimRef)) {" in sans_calcul
    assert "n'est pas dans votre table d'indices." in sans_calcul
    assert sans_calcul.index("table d'indices") < sans_calcul.index('Sélectionnez un locataire')
    assert 'innerHTML' not in calcul

def test_11p1_le_loyer_tape_pour_un_locataire_ne_passe_jamais_a_un_autre(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)

    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    assert 'data-saisi-pour=""' in page

    reponse = app_test.post('/revision/manuelle', data={'id_locataire': LOC, 'nouveau_loyer': '760.00',
                                                        'date_revision': '2026-13-45', 'soumission_revision': 'd' * 32})
    page = reponse.get_data(as_text=True)
    assert reponse.status_code == 200 and _historique(db_test) == []
    champ = re.search(r'<input type="number" name="nouveau_loyer" id="inputLoyer"[^>]*>', page, re.S).group(0)
    assert 'value="760.00"' in champ and f'data-saisi-pour="{LOC}"' in champ
    loyer = _corps(page, 'majLoyer')

    assert "const garde  = !!inputL.dataset.saisiPour && inputL.dataset.saisiPour === id;" in loyer
    assert "inputL.dataset.saisiPour = '';" in loyer
    assert "if (!garde) inputL.value = '';" in loyer

    assert "inputL.dataset.userEdited = garde ? '1' : '';" in loyer
    assert loyer.index("inputL.dataset.saisiPour = '';") < loyer.index('calcLoyer();')

def test_sans_revision_l_ecran_ne_porte_rien_pour_le_locataire(db_test, app_test):
    _semer(db_test)
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    donnees = json.loads(re.search(r'const revisionsFautives = (\{.*?\});', page).group(1))
    assert LOC not in donnees

def _fiche(db_path, appele, bail=None):
    _sql(db_path, "UPDATE locataires SET loyer_hc_indexe=?, loyer_hc_bail=COALESCE(?, loyer_hc_bail) WHERE id_locataire=?",
         (appele, bail, LOC))

def _ecran(app):
    page = app.get('/revision/manuelle').get_data(as_text=True)
    return json.loads(re.search(r'const revisionsFautives = (\{.*?\});', page).group(1)).get(LOC)

def _ancien_de_la_lettre(reponse):
    return int(re.search(r'ancien_loyer=(\d+)', reponse.headers['Location']).group(1))

def _rattraper(app, jour='2026-12-01', loyer='620.00'):
    reponse = app.post('/revision/manuelle', data={'id_locataire': LOC, 'nouveau_loyer': loyer, 'date_revision': jour,
                                                   'soumission_revision': 'e' * 32, 'rattrapage': '1'})
    with app.session_transaction() as session:
        session.pop('_flashes', None)
    assert reponse.status_code == 302

def test_un_rattrapage_n_est_jamais_corrige_par_la_revision_du_meme_jour(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _fiche(db_test, 62000, 58000)
    _rattraper(app_test)
    assert _historique(db_test) == [('2026-12-01', 58000, 62000)] and _ecran(app_test) is None
    reponse, messages = _poster(app_test, '650.00', '2026-12-01', 'a' * 32)
    assert _ancien_de_la_lettre(reponse) == 62000
    assert not any('ancien loyer retenu' in m for m in messages)

    assert _ecran(app_test)['ancien'] == 620.0
    reponse, messages = _poster(app_test, '624.82', '2026-12-01', 'b' * 32)
    assert _ancien_de_la_lettre(reponse) == 62000 and any('(620,00 €)' in m for m in messages)
    assert _historique(db_test)[1:] == [('2026-12-01', 62000, 65000), ('2026-12-01', 62000, 62482)]
    assert _loyer(db_test) == 62482

def test_loyer_change_sur_la_fiche_depuis_la_revision(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    _fiche(db_test, 64000, 64000)
    _poster(app_test, '644.97', '2026-06-01', 'a' * 32)
    assert _ecran(app_test) == {'date': '2026-06-01', 'ancien': 640.0, 'trimestre_ref': '', 'change': False}
    _fiche(db_test, 69000)
    assert _ecran(app_test)['change'] is True
    reponse, messages = _poster(app_test, '700.00', '2026-06-01', 'b' * 32)
    assert _ancien_de_la_lettre(reponse) == 69000
    assert "Le loyer de la fiche a changé depuis la révision du 01/06/2026 : l'ancien loyer retenu est le loyer actuel " \
           "(690,00 €), pas celui d'avant cette révision." in messages

    assert (_ecran(app_test)['ancien'], _ecran(app_test)['change']) == (690.0, False)
    _poster(app_test, '695.36', '2026-06-01', 'c' * 32)
    assert _historique(db_test) == [('2026-06-01', 64000, 64497), ('2026-06-01', 69000, 70000), ('2026-06-01', 69000, 69536)]
    page = app_test.get('/revision/manuelle').get_data(as_text=True)
    assert 'if (memeDate && !r.change) {' in page and 'if (base.change) {' in page

def test_correction_ecrite_avant_ce_lot_remonte_au_premier_loyer(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semer(db_test)
    for ancien, nouveau in ((70000, 750000), (750000, 7500)):
        _sql(db_test, "INSERT INTO historique_revisions (id_locataire, date_revision, ancien_loyer, nouveau_loyer, indice) "
                      "VALUES (?, '2026-06-11', ?, ?, 'MANUEL')", (LOC, ancien, nouveau))
    _fiche(db_test, 7500)
    reponse, _ = _poster(app_test, '750.00', '2026-06-11', 'a' * 32)
    assert _ancien_de_la_lettre(reponse) == 70000 and _loyer(db_test) == 75000

def test_gel_f_g_juge_contre_le_loyer_appele(db_test, app_test):
    _semer(db_test)
    _fiche(db_test, 72500, 72500)
    _poster(app_test, '731.00', '2026-06-01', 'a' * 32)
    _sql(db_test, "UPDATE biens SET dpe_classe='G' WHERE id_bien='bien_11p1'")

    reponse, _ = _poster(app_test, '730.63', '2026-06-01', 'b' * 32)
    assert _loyer(db_test) == 73063 and _ancien_de_la_lettre(reponse) == 72500

    for loyer, jour, jeton in (('735.00', '2026-06-01', 'c'), ('735.00', '2026-07-01', 'd')):
        _, messages = _poster(app_test, loyer, jour, jeton * 32)
        assert any('Révision à la hausse refusée' in m for m in messages) and _loyer(db_test) == 73063

    _fiche(db_test, 68000)
    _, messages = _poster(app_test, '720.00', '2026-06-01', 'f' * 32)
    assert any('Révision à la hausse refusée' in m for m in messages) and _loyer(db_test) == 68000

def test_gel_f_g_refuse_aussi_a_l_ecriture(db_test, app_test):
    """Documentation retirée de la version publique."""
    import pytest
    from routes.locatif.revisions import _enregistrer_revision_atomique
    _semer(db_test)
    _fiche(db_test, 72500, 72500)
    _poster(app_test, '731.00', '2026-06-01', 'a' * 32)
    _sql(db_test, "UPDATE biens SET dpe_classe='G' WHERE id_bien='bien_11p1'")

    def valeurs(loyer):
        return (LOC, '2026-06-01', 0, loyer, 0.0, 'MANUEL', '', 0, '', 0, 0, 0)

    with app_test.application.app_context():
        assert tuple(_enregistrer_revision_atomique(valeurs(73063)))[:2] == (72500, 73063)
        _fiche(db_test, 68000)
        with pytest.raises(ValueError, match='hausse refusée'):
            _enregistrer_revision_atomique(valeurs(72000))
    assert _loyer(db_test) == 68000
