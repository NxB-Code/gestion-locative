"""Documentation retirée de la version publique."""
from bs4 import BeautifulSoup

from tests.test_v11_regul_guide import (ANNEE, DURAND, MARTIN, PETIT, REG_M, RIEN, _champs, _dossier, _dossier_saisi,
                                        _lignes_ventilation, _locataire, _martin_ventile_puis_depense, _nb_dossiers,
                                        _page, _petit, _poster, _sql, _texte, _visible)

AILLEURS = "Dossier modifié ailleurs depuis l'ouverture du guide pour : MARTIN."
SANS_DATE = 'Le statut « Régularisé » demande une date'
REFUS_DETAIL = 'Statut « Régularisé » refusé pour : MARTIN.'
FORFAIT = 'est au forfait de charges'

def test_r1_double_envoi_identique_ne_dit_pas_modifie_ailleurs(app_test, db_test):
    _locataire(db_test, MARTIN, 12, 10000)
    champs = _champs(_page(app_test))
    champs[f'cr_{MARTIN}'] = ['1300.00']
    _poster(app_test, champs)
    premier = _dossier(db_test, REG_M)
    second = _texte(_poster(app_test, champs))
    assert RIEN in second and AILLEURS not in second
    assert _dossier(db_test, REG_M) == premier

    _sql(db_test, 'UPDATE regularisations_charges SET charges_reelles = 135000, ecart = 15000 WHERE id_reg = ?', (REG_M,))
    change = _dossier(db_test, REG_M)
    assert AILLEURS in _texte(_poster(app_test, champs))
    assert _dossier(db_test, REG_M) == change

def test_r2_regularise_sans_montant_nomme_la_ligne_et_n_ecrit_rien(app_test, db_test):
    _petit(db_test)
    html = _poster(app_test, _champs(_page(app_test)), date_reg='', **{f'statut_{PETIT}': 'Régularisé'})
    soupe = BeautifulSoup(html, 'html.parser')
    avertissements = [' '.join(bloc.get_text().split()) for bloc in soupe.select('div.alert-warning')]
    assert "Montant à saisir pour : PETIT. Rien n'a été créé pour ce locataire." in avertissements
    assert SANS_DATE not in _texte(html)
    champs = _champs(html)
    assert champs[f'statut_{PETIT}'] == ['Régularisé'] and champs[f'cr_{PETIT}'] == ['']
    assert _nb_dossiers(db_test, PETIT) == 0 and _nb_dossiers(db_test, DURAND) == 0

def test_r3_une_ligne_regularisee_sans_date_non_touchee_n_exige_pas_la_date(app_test, db_test):
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 130000, 'Régularisé')
    avant = _dossier(db_test, REG_M)
    html = _texte(_poster(app_test, _champs(_page(app_test)), date_reg='', **{f'cr_{DURAND}': '900.00'}))
    assert SANS_DATE not in html
    assert _nb_dossiers(db_test, DURAND) == 1 and _dossier(db_test, REG_M) == avant

    html = _texte(_poster(app_test, _champs(_page(app_test)), date_reg='', **{f'notes_{MARTIN}': 'vu'}))
    assert SANS_DATE in html and _dossier(db_test, REG_M) == avant

def test_r4_dossier_a_postes_deja_regularise_au_meme_montant(app_test, db_test):
    """Documentation retirée de la version publique."""
    _martin_ventile_puis_depense(db_test)
    _sql(db_test, "UPDATE regularisations_charges SET statut = 'Régularisé', date_reg = ? WHERE id_reg = ?",
         (f'{ANNEE + 1}-03-15', REG_M))
    avant, lignes = _dossier(db_test, REG_M), _lignes_ventilation(db_test)
    html = _texte(_poster(app_test, _champs(_page(app_test))))
    assert RIEN in html and REFUS_DETAIL not in html
    assert _dossier(db_test, REG_M) == avant and _lignes_ventilation(db_test) == lignes

    html = _texte(_poster(app_test, _champs(_page(app_test)), **{f'notes_{MARTIN}': 'vu avec le syndic'}))
    assert REFUS_DETAIL not in html
    assert _dossier(db_test, REG_M) == dict(avant, notes='vu avec le syndic', date_archive=None)
    assert _lignes_ventilation(db_test) == lignes

    _sql(db_test, "UPDATE regularisations_charges SET statut = 'A régulariser' WHERE id_reg = ?", (REG_M,))
    html = _texte(_poster(app_test, _champs(_page(app_test)), **{f'statut_{MARTIN}': 'Régularisé'}))
    assert REFUS_DETAIL in html

def test_r5_ligne_non_touchee_d_un_bail_devenu_au_forfait_reste_silencieuse(app_test, db_test):
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    _dossier_saisi(db_test, MARTIN, 120000, 130000)
    champs = _champs(_page(app_test))
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (MARTIN,))
    avant = _dossier(db_test, REG_M)
    html = _texte(_poster(app_test, champs, **{f'cr_{DURAND}': '900.00'}))
    assert FORFAIT not in html and 'MARTIN' not in html
    assert _dossier(db_test, REG_M) == avant and _nb_dossiers(db_test, DURAND) == 1

    html = _texte(_poster(app_test, champs, **{f'cr_{MARTIN}': '1350.00'}))
    assert FORFAIT in html and 'MARTIN' in html
    assert _dossier(db_test, REG_M) == avant

def test_r5_bis_ligne_neuve_devenue_au_forfait_n_est_plus_attendue(app_test, db_test):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    champs = _champs(_page(app_test))
    assert 'Pas encore de montant pour : DURAND, MARTIN.' in _visible(_poster(app_test, champs))
    _sql(db_test, "UPDATE locataires SET type_charges = 'Forfait' WHERE id_locataire = ?", (MARTIN,))
    visible = _visible(_poster(app_test, champs))
    assert _nb_dossiers(db_test, MARTIN) == 0
    assert 'Pas encore de montant pour : DURAND.' in visible and 'MARTIN' not in visible
