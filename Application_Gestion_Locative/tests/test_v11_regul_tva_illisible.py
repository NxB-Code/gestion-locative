"""Documentation retirée de la version publique."""
import html as html_lib
import logging
import re
import sqlite3

from tests.test_v11_regul_documents import LOC, _page as _notice, _pdf, _plat, _remettre
from tests.test_v11_regul_guide import (DURAND, MARTIN, _champs, _locataire, _nb_dossiers, _page, _texte, _visible)
from tests.test_v11_regul_tva import ID_REG, _avertissement, _dossiers, _resto, _saisir
from tests.test_v11_regul_tva_guide import ECARTES, _depense, _forger, _sortir

ILLISIBLE = "La TVA de ce bail n'a pas pu être lue : la régularisation n'est pas établie."
TITRE = "Décompte non établi"
REMIS = ("Ce décompte a déjà été remis le 20/02/2027 : il reste imprimable. La TVA de ce bail n'a pas pu être lue.")

def _panne(monkeypatch, *en_panne):
    """Documentation retirée de la version publique."""
    import db.tva_saisie
    origine = db.tva_saisie.preneurs_soumis_a_la_tva

    def lire(conn, locataires):
        if not en_panne or any(loc['id_locataire'] in en_panne for loc in locataires):
            raise sqlite3.OperationalError('lecture impossible (simulée)')
        return origine(conn, locataires)

    monkeypatch.setattr(db.tva_saisie, 'preneurs_soumis_a_la_tva', lire)

def test_i1_guide_le_bail_illisible_n_est_pas_propose_et_les_autres_le_restent(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _locataire(db_test, MARTIN, 12, 10000)
    _locataire(db_test, DURAND, 12, 10000)
    _panne(monkeypatch, MARTIN)
    page = _page(app_test)
    champs = _champs(page)
    assert champs['id_locataire'] == [DURAND]
    assert f'{ECARTES}MARTIN (TVA du bien illisible).' in _visible(page)
    html = _texte(_forger(app_test, champs))
    assert ILLISIBLE in html
    assert (_nb_dossiers(db_test, MARTIN), _nb_dossiers(db_test, DURAND)) == (0, 1)

def test_i2_saisie_unitaire_refusee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _resto(db_test)
    _panne(monkeypatch)
    page, brut = _saisir(app_test, '2900.00')
    assert ILLISIBLE in page
    assert 'Ce bail est soumis à la TVA' not in page
    assert _dossiers(db_test) == []
    assert 'id="lien-fiche-bien"' not in brut and 'id="lien-fiche-locataire"' not in brut

def test_i3_sortie_la_phrase_et_aucun_montant(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _locataire(db_test, DURAND, 12, 10000)
    _depense(db_test, DURAND)
    _panne(monkeypatch)
    visible, soupe = _sortir(app_test, DURAND)
    assert ILLISIBLE in visible
    for absent in ('Régularisation nécessaire', 'Créer la régularisation', 'Aucune régularisation de charges à effectuer'):
        assert absent not in visible, absent
    assert soupe.find('a', href=f'/biens/BIEN-{DURAND}/modifier', class_='alert-link') is None

def test_i4_notice_et_decompte_remplaces_sans_montant(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    _panne(monkeypatch)
    notice, _html = _notice(app_test, ID_REG)
    for texte in (notice, _pdf(app_test, ID_REG)):
        assert TITRE in texte and ILLISIBLE in texte
        assert 'Décompte à établir hors du logiciel' not in texte
        assert '500,00' not in texte and '2 900,00' not in texte

def test_i5_deja_remis_le_document_sort_et_l_ecran_dit_ce_qu_il_sait(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    _remettre(db_test, ID_REG)
    _panne(monkeypatch)
    notice, brut = _notice(app_test, ID_REG)
    decompte = _pdf(app_test, ID_REG)
    bandeau = re.search(r'<div class="no-print" data-testid="decompte-deja-remis"[^>]*>(.*?)</div>', brut, flags=re.S)
    assert REMIS in _plat(html_lib.unescape(bandeau.group(1)))
    assert '500,00' in notice and '500,00' in decompte
    assert 'Ce bail est soumis à la TVA' not in notice and 'TVA' not in str(decompte)

def test_i6_liste_et_fiche_l_avertissement(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _resto(db_test, dossier=True)
    _panne(monkeypatch)
    for url in ('/regularisation', f'/regularisation/{ID_REG}/rapprochement'):
        alerte = _avertissement(app_test, url)
        assert ILLISIBLE in alerte, url
        assert 'soumis à la TVA' not in alerte, url

def test_i7_liste_sans_dossier_la_ligne_est_refusee(db_test, app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _resto(db_test)
    _panne(monkeypatch, LOC)
    reponse = app_test.get('/regularisation')
    assert reponse.status_code == 200
    brut = reponse.get_data(as_text=True)
    titres = re.findall(r'data-testid="reg-refusee" title="([^"]*)"', brut)
    assert [_plat(html_lib.unescape(t)) for t in titres] == [ILLISIBLE]

def test_i8_locataire_inconnu_aucun_refus_et_l_erreur_reste_au_journal(db_test, app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.mention_decompte import refus_tva_du_locataire
    _panne(monkeypatch)
    assert refus_tva_du_locataire(None) == (None, ())
    assert refus_tva_du_locataire({}) == (None, ())
    assert refus_tva_du_locataire({'id_locataire': ''}) == (None, ())
    with caplog.at_level(logging.WARNING, logger='services.mention_decompte'):
        assert refus_tva_du_locataire({'id_locataire': 'LOC-V11-X'}) == (ILLISIBLE, ())
    (trace,) = [r for r in caplog.records if r.name == 'services.mention_decompte']
    assert 'LOC-V11-X' in trace.getMessage() and trace.exc_info[0] is sqlite3.OperationalError
