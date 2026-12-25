"""Documentation retirée de la version publique."""
import re
import sqlite3
from html import unescape

import pytest

from db.quittances_presentation import regularisations_a_imprimer
from tests.test_ca3abis3a_statut_regularisation import _formulaire_rendu
from tests.test_regularisation_ajouter_rouvrir import (
    ANNEE, ID_LOCATAIRE, ID_REG, _seed_base, _seed_regularisation_complete, _valeur_input)

MSG_R2 = ("Le statut « Régularisé » demande une date : renseignez le champ « Date de régularisation » en haut du guide. "
          "Rien n'a été enregistré.")
MSG_R3 = ("Le statut « Régularisé » demande une date : renseignez le champ « Date de régularisation ». "
          "Rien n'a été enregistré.")
ALERTE_2 = "2 régularisations sans date : elles n'apparaîtront sur aucune quittance."
ALERTE_1 = "1 régularisation sans date : elle n'apparaîtra sur aucune quittance."
FRAGMENT_ALERTE = "sans date : elle"
T2 = ('2026-04', '2026-06')
NOTES_R3 = 'note refus R3 distinctive'

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        lignes = [dict(r) for r in c.execute(requete, params).fetchall()]
        c.commit()
        return lignes
    finally:
        c.close()

@pytest.fixture
def reg(db_test):
    _seed_base(db_test)
    _seed_regularisation_complete(db_test)
    return db_test

def _poser(db, statut, date_reg):
    _sql(db, "UPDATE regularisations_charges SET statut = ?, date_reg = ? WHERE id_reg = ?", (statut, date_reg, ID_REG))

def _ligne(db):
    return _sql(db, "SELECT statut, date_reg, notes FROM regularisations_charges WHERE id_reg = ?", (ID_REG,))[0]

def _etat(db):
    return _sql(db, "SELECT * FROM regularisations_charges ORDER BY id_reg")

def _post_guide(client, statut, date_guide=None, id_reg=ID_REG):
    html = client.get(f'/regularisation/guide?annee={ANNEE}').get_data(as_text=True)
    data = {'annee': str(ANNEE), 'id_locataire': [ID_LOCATAIRE], f'ca_{ID_LOCATAIRE}': _valeur_input(html, f'ca_{ID_LOCATAIRE}'),
            f'cr_{ID_LOCATAIRE}': '300.00', f'notes_{ID_LOCATAIRE}': 'note date',
            f'id_reg_{ID_LOCATAIRE}': id_reg, f'statut_{ID_LOCATAIRE}': statut}
    if date_guide is not None:
        data['date_reg'] = date_guide
    return unescape(client.post('/regularisation/guide', data=data, follow_redirects=True).get_data(as_text=True))

def test_1_guide_regularise_sans_date_refuse_tout_le_lot(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    avant = _etat(reg)
    html = _post_guide(app_test, 'Régularisé', '')
    assert MSG_R2 in html
    assert _etat(reg) == avant

def test_2_guide_date_ecrite_et_ligne_imprimable(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _post_guide(app_test, 'Régularisé', '2026-05-20')
    assert _ligne(reg)['statut'] == 'Régularisé'
    assert _ligne(reg)['date_reg'] == '2026-05-20'
    lues = regularisations_a_imprimer(ID_LOCATAIRE, *T2)
    assert [d['annee'] for d in lues] == [int(ANNEE)]

def test_3_date_deja_saisie_est_gardee_et_ligne_datee_n_exige_pas_le_champ(reg, app_test):
    """Documentation retirée de la version publique."""
    _sql(reg, "DELETE FROM regularisation_lignes WHERE id_reg = ?", (ID_REG,))
    _sql(reg, "UPDATE regularisations_charges SET charges_reelles = 25000 WHERE id_reg = ?", (ID_REG,))
    _poser(reg, 'Régularisé', '2026-04-10')
    _post_guide(app_test, 'Régularisé', '2026-05-20')
    assert _sql(reg, "SELECT charges_reelles FROM regularisations_charges WHERE id_reg = ?",
                (ID_REG,)) == [{'charges_reelles': 30000}]
    assert _ligne(reg)['date_reg'] == '2026-04-10'
    _poser(reg, 'A régulariser', '2026-04-10')
    _post_guide(app_test, 'Régularisé', '2026-05-20')
    assert _ligne(reg)['date_reg'] == '2026-05-20'
    _poser(reg, 'A régulariser', '2026-04-10')
    html = _post_guide(app_test, 'Régularisé', '')
    assert MSG_R2 not in html
    assert _ligne(reg)['statut'] == 'Régularisé'
    assert _ligne(reg)['date_reg'] == '2026-04-10'

def test_4_guide_a_regulariser_sans_date_acceptee_date_reste_vide(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    html = _post_guide(app_test, 'A régulariser', '')
    assert MSG_R2 not in html
    assert _ligne(reg)['notes'] == 'note date'
    assert _ligne(reg)['date_reg'] in ('', None)

def test_5_unitaire_regularise_sans_date_refuse_rien_ecrit(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _, data = _formulaire_rendu(app_test)
    avant = _etat(reg)
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut='Régularisé', date_reg='', notes=NOTES_R3,
                                                                  confirmer_ecrasement='1'))
    page = unescape(reponse.get_data(as_text=True))
    assert MSG_R3 in page
    assert NOTES_R3 in page
    assert _etat(reg) == avant

def test_6_unitaire_regularise_avec_date_enregistre_temoin(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _, data = _formulaire_rendu(app_test)
    app_test.post('/regularisation/ajouter', data=dict(data, statut='Régularisé', date_reg='2026-05-20', confirmer_ecrasement='1'),
                  follow_redirects=True)
    assert _ligne(reg)['statut'] == 'Régularisé'
    assert _ligne(reg)['date_reg'] == '2026-05-20'

def _semis_alerte(db):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db)
    c.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe, archive) VALUES ('SOC_N3C', 'SCI Fictive', 0)")
    c.execute("""INSERT OR IGNORE INTO biens (id_bien, id_societe, adresse_complete, surface_m2, archive)
                 VALUES ('BIEN_N3C', 'SOC_N3C', '1 rue Fictive', 40.0, 0)""")
    lignes = [(1, 'Régularisé', '', 0, 'Actif'), (2, 'Régularisé', None, 0, 'Actif'), (3, 'Régularisé', '2026-05-20', 0, 'Actif'),
              (4, 'Régularisé', '', 1, 'Parti'), (5, 'A régulariser', '', 0, 'Actif')]
    for n, statut, date_reg, archive, etat in lignes:
        loc = f'LOC_N3C_{n}'
        c.execute("""INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, statut_locataire,
                                              loyer_hc_bail, charges_bail, quote_part_charges)
                     VALUES (?, ?, 'BIEN_N3C', '2024-01-01', ?, 90000, 10000, 1.0)""", (loc, f'Locataire Fictif {n}', etat))
        c.execute("""INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart,
                                                          statut, date_reg, archive)
                     VALUES (?, 2025, ?, 90000, 100000, 10000, ?, ?, ?)""", (f'REG-2025-{loc}', loc, statut, date_reg, archive))
    c.commit()
    c.close()

def _ecrans(client):
    return {'liste': unescape(client.get('/regularisation?annee=2025').get_data(as_text=True)),
            'guide': unescape(client.get('/regularisation/guide?annee=2025').get_data(as_text=True))}

def test_7_alerte_pluriel_singulier_et_absente_sur_les_deux_ecrans(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semis_alerte(db_test)
    for ecran, html in _ecrans(app_test).items():
        assert ALERTE_2 in html, ecran
    _sql(db_test, "UPDATE regularisations_charges SET date_reg = '2026-05-21' WHERE id_reg = 'REG-2025-LOC_N3C_2'")
    for ecran, html in _ecrans(app_test).items():
        assert ALERTE_1 in html, ecran
        assert ALERTE_2 not in html, ecran
    _sql(db_test, "UPDATE regularisations_charges SET date_reg = '2026-05-22' WHERE id_reg = 'REG-2025-LOC_N3C_1'")
    for ecran, html in _ecrans(app_test).items():
        assert FRAGMENT_ALERTE not in html and 'Les compléter' not in html, ecran

def test_8_lien_les_completer_mene_a_la_liste_des_deux_lignes(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semis_alerte(db_test)
    guide = app_test.get('/regularisation/guide?annee=2025').get_data(as_text=True)
    lien = re.search(r'href="([^"]+)"[^>]*>\s*Les compléter', guide)
    assert lien, 'lien « Les compléter » absent du guide'
    html = unescape(app_test.get(unescape(lien.group(1))).get_data(as_text=True))
    for n in (1, 2):
        assert f'LOC_N3C_{n}' in html
    for n in (3, 4, 5):
        assert f'LOC_N3C_{n}' not in html

def test_9_lien_de_la_liste_garde_les_filtres_actifs(db_test, app_test):
    """Documentation retirée de la version publique."""
    _semis_alerte(db_test)
    liste = unescape(app_test.get('/regularisation?annee=2025&q=LOC_N3C_1').get_data(as_text=True))
    assert ALERTE_1 in liste
    lien = re.search(r'href="([^"]+)"[^>]*>\s*Les compléter', liste)
    assert lien, 'lien « Les compléter » absent de la liste'
    html = unescape(app_test.get(unescape(lien.group(1))).get_data(as_text=True))
    assert 'REG-2025-LOC_N3C_1' in html
    assert 'REG-2025-LOC_N3C_2' not in html

ID_JUMEAU = 'REG-N3E-ARCHIVE'

def _semer_jumeau_archive_date(db):
    """Documentation retirée de la version publique."""
    _sql(db, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
             "statut, date_reg, archive) VALUES (?, ?, ?, 90000, 100000, 10000, 'Régularisé', '2026-04-10', 1)",
         (ID_JUMEAU, int(ANNEE), ID_LOCATAIRE))

def test_10a_guide_lit_la_date_de_la_ligne_active_ecrite_si_id_reg_poste_absent(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '2026-04-10')
    html = _post_guide(app_test, 'Régularisé', '', id_reg='REG-N3D-SANS')
    assert MSG_R2 not in html
    assert _ligne(reg)['statut'] == 'Régularisé'
    assert _ligne(reg)['date_reg'] == '2026-04-10'

def test_10b_jumeau_archive_date_poste_ligne_active_sans_date_refus_r2(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _semer_jumeau_archive_date(reg)
    avant = _etat(reg)
    html = _post_guide(app_test, 'Régularisé', '', id_reg=ID_JUMEAU)
    assert MSG_R2 in html
    assert _etat(reg) == avant

def test_10c_fonction_unique_rend_la_ligne_active_pour_les_deux_semis(reg, app_test):
    """Documentation retirée de la version publique."""
    import db.loyers as loyers
    fonction = getattr(loyers, 'ligne_ecrite_par_le_guide', None)
    assert fonction is not None, "db.loyers.ligne_ecrite_par_le_guide est absente"
    _semer_jumeau_archive_date(reg)
    conn = sqlite3.connect(reg)
    conn.row_factory = sqlite3.Row
    try:
        for poste in ('REG-N3D-SANS', ID_JUMEAU):
            ligne = fonction(conn, ID_LOCATAIRE, ANNEE, poste)
            assert ligne is not None and ligne['id_reg'] == ID_REG, poste
    finally:
        conn.close()

def test_11_guide_regularise_date_illisible_refuse_rien_ecrit(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    avant = _etat(reg)
    html = _post_guide(app_test, 'Régularisé', '2026-02-30')
    assert MSG_R2 in html
    assert _etat(reg) == avant

def test_12_unitaire_regularise_date_illisible_refuse_rien_ecrit(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _, data = _formulaire_rendu(app_test)
    avant = _etat(reg)
    reponse = app_test.post('/regularisation/ajouter', data=dict(data, statut='Régularisé', date_reg='2026-02-30',
                                                                  confirmer_ecrasement='1'))
    assert MSG_R3 in unescape(reponse.get_data(as_text=True))
    assert _etat(reg) == avant

def test_13_statut_hors_liste_juge_sur_la_ligne_ecrite_pas_sur_l_id_reg_poste(reg, app_test):
    """Documentation retirée de la version publique."""
    _poser(reg, 'A régulariser', '')
    _sql(reg, "INSERT INTO regularisations_charges (id_reg, annee, id_locataire, charges_appelees, charges_reelles, ecart, "
              "statut, date_reg, archive) VALUES (?, ?, ?, 90000, 100000, 10000, 'Régularise', '', 1)",
         (ID_JUMEAU, int(ANNEE), ID_LOCATAIRE))
    avant = _etat(reg)
    html = _post_guide(app_test, 'Régularise', '', id_reg=ID_JUMEAU)
    assert 'Statut non proposé pour' in html, "le statut hors liste du jumeau archivé a été accepté pour la ligne active"
    assert _etat(reg) == avant
