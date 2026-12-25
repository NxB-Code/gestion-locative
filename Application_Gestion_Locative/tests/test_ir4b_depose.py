"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db import declarations_deposees as depots
from tests.ir4_outils import N, SOC, semer_variante, sql
from tests.ir4b_outils import semer_s_ir4b
from tests.test_ir4b_ecran import _alertes, _creer, _html, _ligne, _n, _poster, _soupe, _suivre
from tests.test_ir4b_ecran_vide import TID, _bloc, _geste, _repondre

CASE = "Je change la répartition d'une année déjà déposée"
T_H = ("Déclaration de {annee} déposée le {date} : la répartition entre immeubles des années déjà déclarées est recalculée à "
       "parts égales ; les totaux de la société ne changent pas.")
T_H2 = ("Déclaration de {annee} déposée le {date} : la date « Destiné à la location depuis le » d'une fiche compte aussi pour "
        "cette année. Si elle a été posée ou retirée après le dépôt, les annexes affichées peuvent différer de la déclaration "
        "déposée.")
T_I1 = "Déclaration de {annee} déposée le {date} : cochez la case et indiquez le motif pour changer cette clé."
T_I1B = "Déclaration de {annee} déposée le {date} : cochez la case et indiquez le motif pour changer cette réponse."
T_I2 = ("Répartition des charges communes changée après le dépôt du {date} ({n} changement(s)) : les annexes affichées ne sont "
        "plus celles de la déclaration déposée. Déclaration rectificative à prévoir. Le total de la société n'a pas changé.")
DEPOT = '2026-05-20'
DATE_FR = '20/05/2026'
CHARGES = ('D-TF-COM', 'D-HON-COM', 'D-PNO-COM', 'D-LOG-COM')

def _deposer(db, annee=N, date_depot=DEPOT, nature='2072'):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        depots.ajouter(conn, SOC, nature, f'{annee}-01-01', f'{annee}-12-31', date_depot, aujourdhui='2099-12-31')
        conn.commit()
    finally:
        conn.close()

def _texte_de(soupe, nom):
    blocs = _bloc(soupe, nom)
    return _n(blocs[0].get_text()) if blocs else None

def _semer_cle(app):
    """Documentation retirée de la version publique."""
    _suivre(app, _creer(app, 'Egale', B2='25', B3='25', GAR='25', LOG='25'))
    menu = _ligne(_soupe(app), 'D-TF-COM').select_one('form[data-testid="fiscal-2072-charge-menu"]')
    return next(o['value'] for o in menu.select('option') if o.get_text(strip=True) == 'Egale')

def _menu(soupe, ident):
    return _ligne(soupe, ident).select_one('form[data-testid="fiscal-2072-charge-menu"]')

@pytest.mark.parametrize('cas', ['depot_saisi', 'sans_depot', 'autre_annee', 'archive', 'tous_les_choix', 'personne_physique'])
def test_t_h_aux_bords(app_test, db_test, cas):
    semer_s_ir4b(db_test)
    attendu = cas == 'depot_saisi'
    if cas == 'tous_les_choix':
        cle = _semer_cle(app_test)
        for ident in CHARGES:
            _suivre(app_test, _poster(app_test, _menu(_soupe(app_test), ident), id_cle=cle))
    if cas == 'autre_annee':
        _deposer(db_test, annee=N - 1)
    elif cas == 'archive':
        _deposer(db_test)
        sql(db_test, "UPDATE declarations_deposees SET archive = 1")
    elif cas == 'personne_physique':
        sql(db_test, "UPDATE societes SET forme_juridique = 'Indivision' WHERE id_societe = ?", (SOC,))
        _deposer(db_test, nature='2044')
    elif cas != 'sans_depot':
        _deposer(db_test)
    texte = _texte_de(_soupe(app_test), 'charges-communes-depose')
    assert texte == (T_H.format(annee=N, date=DATE_FR) if attendu else None), cas

def _semer_h2(db, app, cas):
    semer_s_ir4b(db)
    if cas in ('par_date', 'logement_a_renseigner', 'sans_depot'):
        semer_variante(db, 'APV')
        if cas in ('par_date', 'sans_depot'):
            app.post('/biens/APV/destine-location', data={'destine_location_depuis': f'{N}-06-01'})
    elif cas in ('parking_a_renseigner', 'non_offert', 'parking_offert'):
        semer_variante(db, 'GAR0')
        if cas != 'parking_a_renseigner':
            _suivre(app, _repondre(app, 'GAR0', 'non_offert' if cas == 'non_offert' else 'offert'))

@pytest.mark.parametrize('cas, attendu', [('par_date', True), ('logement_a_renseigner', True), ('parking_a_renseigner', False),
                                          ('non_offert', False), ('parking_offert', False), ('aucun_vide', False),
                                          ('sans_depot', False)])
def test_t_h2_les_sept_bords(app_test, db_test, cas, attendu):
    _semer_h2(db_test, app_test, cas)
    if cas != 'sans_depot':
        _deposer(db_test)
    texte = _texte_de(_soupe(app_test), 'date-annee-deposee')
    assert texte == (T_H2.format(annee=N, date=DATE_FR) if attendu else None), cas

def test_t_h2_t_o_presente_puis_absente_quand_l_immeuble_est_non_offert(app_test, db_test):
    _semer_h2(db_test, app_test, 'par_date')
    _deposer(db_test)
    soupe = _soupe(app_test)
    assert _texte_de(soupe, 'date-annee-deposee') is not None and len(_bloc(soupe, 'immeuble-offert-par-date')) == 1
    refus = _poster(app_test, _geste(soupe, 'APV', 'non_offert'), confirmer_depose='1', motif='Erreur de saisie')
    suite = _suivre(app_test, refus)
    assert _texte_de(suite, 'date-annee-deposee') is None and _bloc(suite, 'immeuble-offert-par-date') == []

def test_champs_de_l_annee_deposee_rendus_seulement_si_l_annee_est_deposee(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'GAR0')
    assert _bloc(_soupe(app_test), 'champs-depose') == []
    _deposer(db_test)
    soupe = _soupe(app_test)
    assert len(soupe.select(f'[data-testid="{TID}charge-menu"] [data-testid="{TID}champs-depose"]')) == 4
    assert len(soupe.select(f'[data-testid="{TID}immeuble-geste"] [data-testid="{TID}champs-depose"]')) == 2
    champs = _bloc(soupe, 'champs-depose')[0]
    assert _n(champs.select_one('label').get_text()) == CASE
    assert champs.select_one('input[type="checkbox"]')['name'] == 'confirmer_depose' and champs.select_one('input[name="motif"]')

def test_t_i1_refus_sans_case_ni_motif_saisie_conservee_puis_accepte(app_test, db_test):
    semer_s_ir4b(db_test)
    cle = _semer_cle(app_test)
    _deposer(db_test)
    refus = _poster(app_test, _menu(_soupe(app_test), 'D-TF-COM'), id_cle=cle, motif='Nouvelle règle')
    page = _html(refus)
    assert T_I1.format(annee=N, date=DATE_FR) in _alertes(page)
    menu = _menu(_soupe_de(page), 'D-TF-COM')
    assert menu.select_one('input[name="motif"]')['value'] == 'Nouvelle règle' and not menu.select_one('input[type="checkbox"]').has_attr('checked')
    assert menu.select_one('option[selected]')['value'] == cle
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == [(0,)]
    refus2 = _poster(app_test, _menu(_soupe(app_test), 'D-TF-COM'), id_cle=cle, confirmer_depose='1', motif='   ')
    page2 = _html(refus2)
    assert T_I1.format(annee=N, date=DATE_FR) in _alertes(page2)
    menu2 = _menu(_soupe_de(page2), 'D-TF-COM')
    assert menu2.select_one('input[type="checkbox"]').has_attr('checked')
    assert sql(db_test, "SELECT COUNT(*) FROM charges_communes_cles") == [(0,)]
    ok = _suivre(app_test, _poster(app_test, menu2, motif='Nouvelle règle'))
    assert 'Répartition de la charge mise à jour.' in _alertes(str(ok))
    assert sql(db_test, "SELECT motif_depose FROM charges_communes_cles") == [('Nouvelle règle',)]

def _soupe_de(page):
    from bs4 import BeautifulSoup
    return BeautifulSoup(page, 'html.parser')

def test_t_i1b_refus_sur_la_reponse_motif_conserve_puis_accepte(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'GAR0')
    _deposer(db_test)
    refus = _poster(app_test, _geste(_soupe(app_test), 'GAR0', 'non_offert'), motif='Parking inoccupé')
    page = _html(refus)
    assert T_I1B.format(annee=N, date=DATE_FR) in _alertes(page)
    formulaire = _geste(_soupe_de(page), 'GAR0', 'non_offert')
    assert formulaire.select_one('input[name="motif"]')['value'] == 'Parking inoccupé'
    autre = _geste(_soupe_de(page), 'GAR0', 'offert')
    assert autre.select_one('input[name="motif"]')['value'] == '' and not autre.select_one('input[type="checkbox"]').has_attr('checked')
    sans_motif = _poster(app_test, _geste(_soupe(app_test), 'GAR0', 'non_offert'), confirmer_depose='1')
    page2 = _html(sans_motif)
    assert T_I1B.format(annee=N, date=DATE_FR) in _alertes(page2)
    assert _geste(_soupe_de(page2), 'GAR0', 'non_offert').select_one('input[type="checkbox"]').has_attr('checked')
    ok = _suivre(app_test, _poster(app_test, _geste(_soupe_de(page2), 'GAR0', 'non_offert'), motif='Parking inoccupé'))
    assert 'Réponse enregistrée.' in _alertes(str(ok))
    assert sql(db_test, "SELECT origine, offre, motif_depose FROM charges_communes_cles") == [('immeuble', 'non_offert', 'Parking inoccupé')]

def test_t_i2_apres_le_depot_et_pas_le_jour_meme(app_test, db_test):
    semer_s_ir4b(db_test)
    cle = _semer_cle(app_test)
    _deposer(db_test)
    assert _texte_de(_soupe(app_test), 'cle-apres-depot') is None
    ok = _suivre(app_test, _poster(app_test, _menu(_soupe(app_test), 'D-TF-COM'), id_cle=cle, confirmer_depose='1', motif='Règle'))
    assert _texte_de(ok, 'cle-apres-depot') == T_I2.format(date=DATE_FR, n=1)
    sql(db_test, "DELETE FROM charges_communes_cles")
    sql(db_test, "UPDATE declarations_deposees SET date_depot = ?", (date.today().isoformat(),))
    sql(db_test, "INSERT INTO charges_communes_cles (id_societe, annee, origine, id_origine, id_cle, offre, pose_le, motif_depose) "
                 "VALUES (?, ?, 'depense', 'D-TF-COM', NULL, '', ?, '')", (SOC, N, date.today().isoformat()))
    assert _texte_de(_soupe(app_test), 'cle-apres-depot') is None

def test_t_i2_journal_en_echec_avertissement_quand_meme(app_test, db_test, monkeypatch):
    semer_s_ir4b(db_test)
    cle = _semer_cle(app_test)
    _deposer(db_test)
    import routes.fiscal as routes_fiscal

    def casse(*a, **k):
        raise RuntimeError('journal en panne')
    monkeypatch.setattr(routes_fiscal, 'enregistrer_action', casse)
    reponse = _poster(app_test, _menu(_soupe(app_test), 'D-TF-COM'), id_cle=cle, confirmer_depose='1', motif='Règle')
    assert reponse.status_code == 302
    assert sql(db_test, "SELECT id_cle FROM charges_communes_cles WHERE id_origine = 'D-TF-COM'") == [(int(cle),)]
    assert _texte_de(_suivre(app_test, reponse), 'cle-apres-depot') == T_I2.format(date=DATE_FR, n=1)

def test_t_i2_limite_g_non_offert_puis_annuler_donnent_deux_changements(app_test, db_test):
    semer_s_ir4b(db_test)
    semer_variante(db_test, 'GAR0')
    _deposer(db_test)
    non = _suivre(app_test, _poster(app_test, _geste(_soupe(app_test), 'GAR0', 'non_offert'), confirmer_depose='1', motif='Inoccupé'))
    assert _texte_de(non, 'cle-apres-depot') == T_I2.format(date=DATE_FR, n=1)
    annule = _suivre(app_test, _poster(app_test, _geste(non, 'GAR0', ''), confirmer_depose='1', motif='Finalement offert', offre=''))
    assert _texte_de(annule, 'cle-apres-depot') == T_I2.format(date=DATE_FR, n=2)
