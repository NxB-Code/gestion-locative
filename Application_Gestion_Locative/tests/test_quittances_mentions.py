"""Documentation retirée de la version publique."""
import re
import sqlite3
from types import SimpleNamespace

import pytest
from bs4 import BeautifulSoup

from db.loyers import ajouter_paiement_detail, generer_flux_mensuels

LOC = 'loc_qm'
MOIS = ('2026-01', '2026-02', '2026-03', '2026-04')
SANS_LOI = ('Parking', 'Cave', 'Terrain', 'Bureaux')
PIED_AVIS_LOGEMENT = 'Conformément à la loi n° 89-462 du 6 juillet 1989 et au décret n° 87-713 du 26 août 1987.'
PIED_QUITTANCE_LOGEMENT = 'Quittance délivrée gratuitement (article 21 de la loi n° 89-462 du 6 juillet 1989).'
PIED_RECU_LOGEMENT = 'Reçu délivré pour un paiement partiel (article 21 de la loi n° 89-462 du 6 juillet 1989).'

def _sql(db, requete, params=()):
    c = sqlite3.connect(db)
    c.execute('PRAGMA ignore_check_constraints = ON')
    lignes = c.execute(requete, params).fetchall()
    c.commit()
    c.close()
    return lignes

def _semer(db, *, lot='Appartement', regime='Vide', charges='Provision', libelle='', mode=''):
    _sql(db, "INSERT INTO societes (id_societe, nom_societe, regime_fiscal, forme_juridique, archive) "
             "VALUES ('soc_qm', 'SCI Fictive QM', 'IR', 'SCI', 0)")
    _sql(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location, archive) "
             "VALUES ('bien_qm', 'soc_qm', '1 rue Fictive, Ville', 40.0, ?, ?, 0)", (lot, regime))
    _sql(db, "INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, date_expiration_bail, "
             "renouvellement_tacite, statut_locataire, loyer_hc_bail, loyer_hc_indexe, charges_bail, solde_ouverture, type_charges, "
             "libelle_provisions, mode_charges_commercial) VALUES (?, 'Preneur Fictif', 'bien_qm', '2025-01-01', '2030-12-31', 0, 'Actif', "
             "31000, 31000, 3100, 0, ?, ?, ?)", (LOC, charges, libelle, mode))
    for mois in MOIS:
        generer_flux_mensuels(mois)
    ids = dict(_sql(db, 'SELECT mois_facturation, id_transaction FROM flux_financiers WHERE id_locataire = ?', (LOC,)))
    for mois in MOIS:
        ajouter_paiement_detail(ids[mois], f'{mois}-28', 34100 if mois != '2026-04' else 10000, 'Virement', f'QM {mois}', '')
    return ids

@pytest.fixture
def lire(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    prises = []
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'faux')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda page: prises.append(page) or b'%PDF-1.4 fictif')

    def texte(adresse):
        avant = len(prises)
        r = app_test.get(adresse)
        assert r.status_code == 200, (adresse, r.status_code)
        page = prises[-1] if len(prises) > avant else r.get_data(as_text=True)
        arbre = BeautifulSoup(page, 'html.parser')
        for balise in arbre(['style', 'script', 'title']):
            balise.decompose()
        return ' '.join(arbre.get_text(' ').split())

    def documents(**fiche):
        ids = _semer(db_test, **fiche)
        return SimpleNamespace(
            avis=texte(f'/avis/{LOC}/pdf?mois=2026-03'),
            avis_ecran=texte(f'/avis/{LOC}?mois=2026-03'),
            avis_trimestre=texte(f'/avis/{LOC}/trimestre/pdf?annee=2026&trimestre=1'),
            quittance=texte(f"/quittances/{ids['2026-03']}/pdf"),
            recu=texte(f"/quittances/{ids['2026-04']}/pdf"),
            apercu=texte(f"/quittances/{ids['2026-03']}"),
            trimestre=texte(f'/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=1'),
            relance=texte(f'/relances/{LOC}/pdf?palier_force=3'))
    return documents

def _montants(document):
    return re.findall(r'[-−]?\d[\d ]*,\d\d €', document.replace('\xa0', ' ').replace('\u202f', ' '))

@pytest.mark.parametrize('regime', ['Vide', 'Précaire'])
@pytest.mark.parametrize('lot', SANS_LOI)
def test_hors_logement_aucun_document_ne_cite_la_loi_de_1989(lire, lot, regime):
    d = lire(lot=lot, regime=regime)
    for nom, document in vars(d).items():
        for loi in ('89-462', '87-713', 'article 24', 'Bail commercial', 'Solidarité pour le Logement'):
            assert loi not in document, f'{nom} : {loi}'
    for document in (d.quittance, d.trimestre, d.apercu):
        assert 'Quittance délivrée gratuitement.' in document
    assert 'Reçu délivré pour un paiement partiel.' in d.recu
    assert 'un commandement de payer, selon la procédure prévue à votre contrat.' in d.relance

@pytest.mark.parametrize('lot', ['Appartement', 'Maison', 'Studio', ''])
def test_un_logement_garde_ses_phrases_au_mot_pres(lire, lot):
    d = lire(lot=lot)
    assert all(PIED_AVIS_LOGEMENT in document for document in (d.avis, d.avis_ecran, d.avis_trimestre))
    assert PIED_QUITTANCE_LOGEMENT in d.quittance and PIED_QUITTANCE_LOGEMENT in d.trimestre and PIED_RECU_LOGEMENT in d.recu
    assert "Conformément à l'article 21 de la loi n°89-462 du 6 juillet 1989 — La quittance est délivrée gratuitement" in d.apercu
    assert 'article 24 de la loi n° 89-462' in d.relance and 'Solidarité pour le Logement' in d.relance

def test_un_local_commercial_garde_ses_phrases_au_mot_pres(lire):
    d = lire(lot='Local commercial', regime='Commercial 3-6-9')
    assert all('Bail commercial — Art. L145-1 et suivants du Code de commerce.' in document
               for document in (d.avis, d.avis_ecran, d.avis_trimestre))
    assert all('Bail commercial — Quittance délivrée gratuitement.' in document for document in (d.quittance, d.trimestre))
    assert 'Reçu délivré pour un paiement partiel.' in d.recu and 'Bail commercial — Document généré automatiquement.' in d.apercu
    assert 'article L145-41 du Code de commerce' in d.relance and '89-462' not in ' '.join(vars(d).values())

def test_les_montants_ne_dependent_pas_du_type_de_lot(lire, db_test):
    garage = lire(lot='Parking')
    for table in ('flux_paiements_details', 'flux_financiers', 'locataires', 'biens', 'societes'):
        _sql(db_test, f'DELETE FROM {table}')
    logement = lire(lot='Appartement')
    assert {n: _montants(t) for n, t in vars(garage).items()} == {n: _montants(t) for n, t in vars(logement).items()}
    assert '341,00 €' in _montants(garage.quittance)

@pytest.mark.parametrize('regime, lot, categorie', [
    ('Vide', 'Bureaux', 'autre'), ('Meublé', ' bureaux ', 'autre'), ('Mobilité', 'Bureaux', 'autre'), ('', 'Bureaux', 'autre'),
    ('Vide', 'Local commercial', 'autre'), ('Commercial 3-6-9', 'Bureaux', 'commercial'),
    ('Commercial 3-6-9', 'Local commercial', 'commercial'), ('Vide', 'Appartement', 'habitation'), ('Mobilité', 'Studio', 'mobilite')])
def test_relance_des_bureaux_sans_bail_commercial(regime, lot, categorie):
    """Documentation retirée de la version publique."""
    from routes.locatif.relances import categorie_regime_relance
    assert categorie_regime_relance(regime, lot) == categorie

def test_quittance_annuelle_d_un_garage(app_test, db_test):
    _semer(db_test, lot='Parking')
    _sql(db_test, "UPDATE locataires SET date_expiration_bail = '2026-03-31'")
    _sql(db_test, "DELETE FROM flux_paiements_details WHERE id_transaction IN (SELECT id_transaction FROM flux_financiers "
                  "WHERE mois_facturation = '2026-04')")
    _sql(db_test, "DELETE FROM flux_financiers WHERE mois_facturation = '2026-04'")
    page = app_test.get(f'/quittances/annuelle/{LOC}?annee=2026').get_data(as_text=True)
    assert 'Quittance délivrée gratuitement.' in ' '.join(page.split()) and '89-462' not in page

LIGNES_CHARGES = ('avis', 'avis_ecran', 'avis_trimestre', 'quittance', 'recu', 'apercu', 'trimestre')

def _partout(d, libelle):
    for nom in LIGNES_CHARGES:
        assert re.search(re.escape(libelle) + r'(?: : 31,00 € × 3)? (?:31|93),00 €', getattr(d, nom).replace('\xa0', ' ').replace('\u202f', ' ')), \
            f'{nom} : {libelle}'

@pytest.mark.parametrize('lot, regime', [('Appartement', 'Meublé'), ('Studio', 'Mobilité'), ('Local commercial', 'Commercial 3-6-9')])
def test_un_forfait_ne_s_appelle_jamais_provision(lire, lot, regime):
    d = lire(lot=lot, regime=regime, charges='Forfait')
    _partout(d, 'Forfait de charges')
    assert not any('provision' in getattr(d, nom).lower() for nom in LIGNES_CHARGES)

@pytest.mark.parametrize('charges, libelle, mode, attendu', [
    ('Provision', '', '', 'Provision pour charges'),
    (None, None, None, 'Provision pour charges'),
    ('Forfait', '  ', '', 'Forfait de charges'),
    ('Forfait', 'Forfait eau et chauffage', '', 'Forfait eau et chauffage'),
    ('Provision', 'Provisions, eau et ordures', 'triple_net', 'Provisions, eau et ordures'),
    ('Provision', '', 'provision_charges_reelles', 'Provision pour charges réelles'),
    ('Provision', '', 'triple_net', 'Charges locatives (bail triple net)'),
    ('Provision', '', 'refacturation_integrale', 'Charges refacturées au réel'),
    ('Forfait', '', 'forfait_contractuel', 'Charges forfaitaires contractuelles')])
def test_le_meme_libelle_sur_l_avis_la_quittance_et_son_apercu(lire, charges, libelle, mode, attendu):
    """Documentation retirée de la version publique."""
    _partout(lire(charges=charges, libelle=libelle, mode=mode), attendu)
