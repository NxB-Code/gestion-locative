"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

CAS = [
    ('FX-MNULL', 'Locataire Nul', 'LIG-MN', None),
    ('FX-MTEXTE', 'Locataire Texte', 'LIG-MT', 'abc'),
    ('FX-MZERO', 'Locataire Zero', 'LIG-MZ', 0),
    ('FX-MNORMAL', 'Locataire Normal', 'LIG-MO', 75000),
]

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique,archive) "
                 "VALUES ('I2M','SCI fictive INT2','SCI',0)")
    conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,loyer_hc_base,charges_base,surface_m2,"
                 "statut_bien,archive) VALUES ('I2MB','I2M','1 rue Fictive',70000,5000,40,'Loué',0)")
    for id_flux, nom, id_ligne, montant in CAS:
        id_loc = 'LOC-' + id_flux
        conn.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,date_entree_bail,"
                     "statut_locataire,loyer_hc_bail,archive) VALUES (?,?,'I2MB','2024-01-01','Actif',70000,0)",
                     (id_loc, nom))
        conn.execute("INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,"
                     "charges_appelees,total_appele,total_encaisse_reel,rapproche,archive) "
                     "VALUES (?,'2025-10',?,70000,5000,75000,75000,1,0)", (id_flux, id_loc))
        conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction,"
                     "id_transaction_matched,statut,id_societe) VALUES (?,'2026-02-03','VIR TEST',?,'credit',?,?,"
                     "'Rapproché','I2M')", (id_ligne, montant, id_flux, id_flux))
    conn.commit()
    conn.close()
    return app_test

def _infobulles(client):
    r = client.get('/flux')
    assert r.status_code == 200
    soupe = BeautifulSoup(r.get_data(as_text=True), 'html.parser')
    resultat = {}
    for tr in soupe.find_all('tr'):
        td = tr.find('td', attrs={'title': True})
        lien = tr.find('a', attrs={'data-testid': 'flux-rapproche-avec'})
        if td and lien and td['title'].startswith('Locataire '):
            resultat[td['title']] = lien['title']
    return resultat

def test_montant_absent_jamais_affiche_zero(monde):
    bulles = _infobulles(monde)
    bulle = bulles['Locataire Nul']
    assert '0,00' not in bulle
    assert '€' not in bulle
    assert bulle == 'Rapproché avec le relevé du 03/02/2026 · VIR TEST · montant absent du relevé'

def test_montant_illisible_ne_fait_pas_tomber_la_page_et_se_rend_comme_absent(monde):
    """Documentation retirée de la version publique."""
    bulles = _infobulles(monde)
    assert bulles['Locataire Texte'] == 'Rapproché avec le relevé du 03/02/2026 · VIR TEST · montant absent du relevé'
    assert len(bulles) == 4

def test_un_montant_zero_reel_reste_un_montant(monde):
    """Documentation retirée de la version publique."""
    assert _infobulles(monde)['Locataire Zero'] == 'Rapproché avec le relevé du 03/02/2026 · VIR TEST · 0,00 €'

def test_un_montant_normal_est_inchange(monde):
    assert _infobulles(monde)['Locataire Normal'] == 'Rapproché avec le relevé du 03/02/2026 · VIR TEST · 750,00 €'

def test_le_lecteur_rend_none_pour_absent_et_illisible(monde):
    from db.operations import get_lignes_releve_par_flux
    res = get_lignes_releve_par_flux(['FX-MNULL', 'FX-MTEXTE', 'FX-MZERO', 'FX-MNORMAL'])
    assert res['FX-MNULL'][0]['montant'] is None
    assert res['FX-MTEXTE'][0]['montant'] is None
    assert res['FX-MZERO'][0]['montant'] == 0
    assert res['FX-MNORMAL'][0]['montant'] == 75000
