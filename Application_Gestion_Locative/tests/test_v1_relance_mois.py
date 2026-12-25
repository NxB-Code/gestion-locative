"""Documentation retirée de la version publique."""
import html
import re
from datetime import date, datetime

import pytest

import db.ventilation_loyers as vl
from db.loyers import generer_flux_mensuels, get_impayes
from tests.test_chasse2_sortie import LOC, _executer, _locataire

PAYE = "UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement=mois_facturation || '-03' WHERE mois_facturation=?"

def _au(monkeypatch, jour):
    """Documentation retirée de la version publique."""
    a, m, j = map(int, jour.split('-'))

    class _Jour(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(a, m, j, 12, 0)
    monkeypatch.setattr(vl, 'datetime', _Jour)

def _bail(db_test, *mois, limite=5, **champs):
    _locataire(db_test, **{'loyer': 60000, 'charges': 10000, 'depot': 60000, **champs})
    _executer(db_test, "UPDATE locataires SET jour_limite_paiement=?", (limite,))
    for m in mois:
        generer_flux_mensuels(m)

def _reclame():
    return sum(ligne['montant_du'] for ligne in get_impayes())

@pytest.mark.parametrize('limite, jour, du', [
    (5, '2027-04-30', 140000), (5, '2027-04-05', 70000), (5, '2027-04-06', 140000), (None, '2027-04-30', 70000),
], ids=['a1_limite_passee', 'a2_jour_meme', 'a3_lendemain', 'a4_sans_jour_limite'])
def test_mars_et_avril_impayes(db_test, monkeypatch, limite, jour, du):
    _bail(db_test, '2027-03', '2027-04', limite=limite)
    _au(monkeypatch, jour)
    assert _reclame() == du

def test_b1_avril_paye_en_partie(db_test, monkeypatch):
    _bail(db_test, '2027-03', '2027-04')
    _executer(db_test, PAYE, (70000, '2027-03'))
    _executer(db_test, PAYE, (30000, '2027-04'))
    _au(monkeypatch, '2027-04-30')
    assert _reclame() == 40000
    assert vl.sommes_dues_locataire(LOC)['nb_mois'] == 0

@pytest.mark.parametrize('jour, du', [('2027-04-20', 0), ('2027-04-21', 25667)], ids=['c1_jour_de_l_entree', 'c2_lendemain'])
def test_entree_apres_le_jour_limite(db_test, monkeypatch, jour, du):
    """Documentation retirée de la version publique."""
    _bail(db_test, '2027-04', entree='2027-04-20')
    _au(monkeypatch, jour)
    assert _reclame() == du

@pytest.mark.parametrize('jour, du', [('2027-02-28', 0), ('2027-03-01', 70000)], ids=['d1_jour_meme', 'd2_mois_suivant'])
def test_limite_le_28_en_fevrier(db_test, monkeypatch, jour, du):
    _bail(db_test, '2027-02', limite=28)
    _au(monkeypatch, jour)
    assert _reclame() == du

def test_e1_avis_du_trimestre_seul_le_mois_commence(db_test, monkeypatch):
    _bail(db_test, '2027-04', '2027-05', '2027-06', limite=1)
    _au(monkeypatch, '2027-04-02')
    assert _reclame() == 70000

def _parti_le_15_avril(db_test):
    _executer(db_test, "UPDATE locataires SET statut_locataire='Sorti'")
    _executer(db_test, "INSERT INTO historique_occupation (id_bien, id_locataire, date_debut, date_fin)"
                       " VALUES ('bien_s', ?, '2025-01-01', '2027-04-15')", (LOC,))

@pytest.mark.parametrize('limite, jour, du', [
    (5, '2027-04-30', 45000), (None, '2027-04-30', 45000), (None, '2027-04-15', 10000), (None, '2027-04-16', 45000),
], ids=['f1_limite_passee', 'f2_sans_jour_limite', 'f3_jour_du_depart', 'f4_lendemain'])
def test_parti_en_cours_de_mois(db_test, monkeypatch, limite, jour, du):
    """Documentation retirée de la version publique."""
    from db.operations import calculer_solde_tout_compte
    _bail(db_test, '2027-03', '2027-04', limite=limite)
    _parti_le_15_avril(db_test)
    _au(monkeypatch, jour)
    assert _reclame() == du
    assert -calculer_solde_tout_compte(LOC, '2027-04-15')['synthese']['solde_final'] == 45000

@pytest.mark.parametrize('jour, du', [('2027-04-30', 10000), ('2027-05-15', 80000), ('2027-05-16', 113871)],
                         ids=['g1_preavis_en_cours', 'g2_dernier_jour_du', 'g3_lendemain'])
def test_parti_avant_la_fin_de_son_preavis(db_test, monkeypatch, jour, du):
    """Documentation retirée de la version publique."""
    _bail(db_test, '2027-03', '2027-04', '2027-05', limite=None)
    _executer(db_test, "UPDATE locataires SET date_conge_locataire='2027-02-15'")
    _parti_le_15_avril(db_test)
    _au(monkeypatch, jour)
    assert _reclame() == du

def test_le_meme_chiffre_partout(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    from db.alertes import get_toutes_alertes, vider_cache_alertes
    from db.entites import enrichir_lignes_flux, get_flux, get_solde_locataire
    from db.gestion import get_palier_impaye
    from db.operations import get_stats
    pdfs = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page, *a, **k: pdfs.append(page) or b'%PDF-1.4')
    _bail(db_test, '2027-03', '2027-04')
    _au(monkeypatch, '2027-04-30')
    vider_cache_alertes()

    assert (_reclame(), get_stats()['impaye_mois'], get_solde_locataire(LOC)['impaye_echu']) == (140000,) * 3
    alerte, = [a['message'] for a in get_toutes_alertes(categorie='loyers') if a.get('type_signal') == 'relance']
    assert alerte == 'Impayé 2027-03, 2027-04 — Fictif Martin (1400.00 €)'
    montant = re.compile(r'1[\s\u202f\xa0]?400[,.]00')
    for adresse in ('/aujourdhui', '/relances', '/a-traiter', '/locataires', f'/relances/{LOC}'):
        page = html.unescape(app_test.get(adresse, follow_redirects=True).get_data(as_text=True))
        assert montant.search(page), adresse
    assert int(re.search(r'data-testid="total-du" data-centimes="(-?\d+)"', page).group(1)) == 140000
    app_test.get(f'/relances/{LOC}/pdf')
    assert montant.search(html.unescape(pdfs[0]).split('Total dû', 1)[1])

    lignes = {f['mois_facturation']: (f['statut_affiche'], f['a_traiter']) for f in enrichir_lignes_flux(get_flux(LOC))}
    assert lignes == {'2027-03': ('Impayé', True), '2027-04': ('Impayé', True)}
    assert [vl.statut_du_flux(f['id_transaction']) for f in get_flux(LOC)] == ['Impayé'] * 2
    assert get_palier_impaye(LOC)['nb_mois_impayes'] == 2

def test_le_jour_limite_est_celui_de_chaque_bail(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.entites import enrichir_lignes_flux, get_flux
    _bail(db_test, '2027-04')
    for ident, limite in (('loc_28', 28), ('loc_vide', None)):
        _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, date_entree_bail, statut_locataire,"
                           " jour_limite_paiement) VALUES (?, 'bien_s', ?, '2025-01-01', 'Actif', ?)", (ident, ident, limite))
        _executer(db_test, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees,"
                           " total_appele, statut_paiement) VALUES (?, '2027-04', ?, 60000, 10000, 70000, 'En attente')", (f'F-{ident}', ident))
    _au(monkeypatch, '2027-04-20')
    assert {ligne['id_locataire']: ligne['montant_du'] for ligne in get_impayes()} == {LOC: 70000}
    assert {f['id_locataire']: f['statut_affiche'] for f in enrichir_lignes_flux(get_flux())} == {
        LOC: 'Impayé', 'loc_28': 'En attente', 'loc_vide': 'En attente'}

def test_la_regle_seule():
    """Documentation retirée de la version publique."""
    def lu(limite, jour, entree='2025-01-01'):
        return vl.dernier_mois_exigible({'jour_limite_paiement': limite, 'date_entree_bail': entree}, date.fromisoformat(jour))
    assert [lu(1, '2027-01-01'), lu(1, '2027-01-02'), lu(28, '2027-12-31')] == ['2026-12', '2027-01', '2027-12']
    assert [lu(x, '2027-04-30') for x in (None, 0, 29, '5', 'x')] == ['2027-03'] * 5
    assert [lu(5, '2027-04-30', e) for e in ('', None, '2027-05-01')] == ['2027-04', '2027-04', '2027-03']
    assert vl.dernier_mois_exigible(None, date(2027, 1, 15)) == '2026-12'

@pytest.mark.parametrize('mois, objet', [
    (('2027-03',), 'Objet : Rappel — loyer impayé'), (('2027-02', '2027-03'), 'Objet : Relance — loyer impayé'),
    (('2027-01', '2027-02', '2027-03'), 'Objet : Mise en demeure de payer — loyers impayés'),
], ids=['niveau_1', 'niveau_2', 'niveau_3'])
def test_textes_sans_relance_invoquee(app_test, db_test, monkeypatch, mois, objet):
    import pdf_service
    pdfs = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'fake')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page, *a, **k: pdfs.append(page) or b'%PDF-1.4')
    _bail(db_test, *mois, limite=None)
    _executer(db_test, "UPDATE biens SET type_lot='Parking'")
    _au(monkeypatch, '2027-04-10')
    apercu = app_test.get(f'/relances/{LOC}').get_data(as_text=True)
    app_test.get(f'/relances/{LOC}/pdf')
    lettre = apercu.split('data-testid="lettre-papier"', 1)[1].split('class="lp-pied"', 1)[0]
    for page in (lettre, pdfs[0].split('</style>', 1)[1]):
        texte = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', page)))
        assert objet in texte and 'Sauf erreur de notre part, nous constatons' in texte and 'au bien situé' in texte
        assert '2ème avis' not in texte and 'précédente relance' not in texte and 'logement' not in texte.lower()
