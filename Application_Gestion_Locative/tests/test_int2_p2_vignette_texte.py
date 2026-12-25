"""Documentation retirée de la version publique."""
import sqlite3

import pytest
from bs4 import BeautifulSoup

LIGNES = [
    ('LIG-U1', '2026-02-03', 'UNE SEULE', 75000, 'FX-UNE'),
    ('LIG-D1', '2026-05-02', 'DEUX PREMIERE', 45000, 'FX-DEUX'),
    ('LIG-D2', '2026-06-20', 'DEUX SECONDE', 30000, 'FX-DEUX'),
    ('LIG-T1', '2026-07-02', 'TROIS PREMIERE', 22200, 'FX-TROIS'),
    ('LIG-T2', '2026-07-15', 'TROIS DEUXIEME', 33300, 'FX-TROIS'),
    ('LIG-T3', '2026-07-30', 'TROIS TROISIEME', 11100, 'FX-TROIS'),
]
FLUX = [('FX-UNE', 'Locataire Une'), ('FX-DEUX', 'Locataire Deux'), ('FX-TROIS', 'Locataire Trois'),
        ('FX-SANS', 'Locataire Sans')]

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique,archive) "
                 "VALUES ('I2V','SCI fictive INT2','SCI',0)")
    conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,loyer_hc_base,charges_base,surface_m2,"
                 "statut_bien,archive) VALUES ('I2VB','I2V','1 rue Fictive',70000,5000,40,'Loué',0)")
    for id_flux, nom in FLUX:
        id_loc = 'LOC-' + id_flux
        conn.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,date_entree_bail,"
                     "statut_locataire,loyer_hc_bail,archive) VALUES (?,?,'I2VB','2024-01-01','Actif',70000,0)",
                     (id_loc, nom))
        conn.execute("INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,"
                     "charges_appelees,total_appele,total_encaisse_reel,rapproche,archive) "
                     "VALUES (?,'2025-10',?,70000,5000,75000,75000,1,0)", (id_flux, id_loc))
    for id_ligne, date, libelle, montant, flux in LIGNES:
        conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction,"
                     "id_transaction_matched,statut,id_societe) VALUES (?,?,?,?,'credit',?,?,'Rapproché','I2V')",
                     (id_ligne, date, libelle, montant, flux, flux))
    conn.commit()
    conn.close()
    return app_test

def _vignettes(client):
    r = client.get('/flux')
    assert r.status_code == 200
    soupe = BeautifulSoup(r.get_data(as_text=True), 'html.parser')
    resultat = {}
    for tr in soupe.find_all('tr'):
        td = tr.find('td', attrs={'title': True})
        if not (td and td['title'].startswith('Locataire ')):
            continue
        lien = tr.find('a', attrs={'data-testid': 'flux-rapproche-avec'})
        sans = tr.find('span', attrs={'data-testid': 'flux-rapproche-sans-ligne'})
        resultat[td['title']] = (lien, sans)
    return resultat

def _texte(element):
    return ' '.join(element.get_text().split())

def test_vignette_visible_rapproche_point_date_jj_mm_aaaa(monde):
    lien, sans = _vignettes(monde)['Locataire Une']
    assert sans is None
    assert _texte(lien) == 'Rapproché · 03/02/2026'
    assert 'relevé' not in _texte(lien)

def test_une_seule_ligne_pas_de_et_n_autre_dans_l_infobulle(monde):
    lien, _ = _vignettes(monde)['Locataire Une']
    assert lien['title'] == 'Rapproché avec le relevé du 03/02/2026 · UNE SEULE · 750,00 €'
    assert ' et ' not in lien['title']

def test_une_autre_ligne_singulier(monde):
    lien, _ = _vignettes(monde)['Locataire Deux']
    assert _texte(lien) == 'Rapproché · 02/05/2026'
    assert lien['title'].endswith(' · et 1 autre ligne du relevé')
    assert 'lignes' not in lien['title'] and 'autres' not in lien['title']

def test_deux_autres_lignes_pluriel(monde):
    lien, _ = _vignettes(monde)['Locataire Trois']
    assert _texte(lien) == 'Rapproché · 02/07/2026'
    assert lien['title'] == ('Rapproché avec le relevé du 02/07/2026 · TROIS PREMIERE · 222,00 €'
                             ' · et 2 autres lignes du relevé')

def test_sans_ligne_retrouvee_inchange(monde, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("DELETE FROM releve_bancaire WHERE id_transaction_matched = 'FX-UNE'")
    conn.commit()
    conn.close()
    lien, sans = _vignettes(monde)['Locataire Une']
    assert lien is None
    assert _texte(sans) == 'Rapproché'
    assert sans['title'] == 'Ligne du relevé non retrouvée'
