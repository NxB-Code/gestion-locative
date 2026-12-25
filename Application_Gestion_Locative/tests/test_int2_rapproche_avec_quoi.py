"""Documentation retirée de la version publique."""
import sqlite3
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup

NBSP = ' '

LIGNES = [

    ('LIG-Z1', '2026-02-03', 'VIR M ALPHA LOYER', 75000, 'FX-ALPHA'),
    ('LIG-A9', '2026-03-17', 'VIR M BRAVO', 123457, 'FX-BRAVO'),
    ('LIG-D0', '2026-03-20', 'LIGNE ORPHELINE DELTA', 99900, 'FX-DELTA'),
    ('LIG-E1', '2026-04-09', '<b>A&B</b>', 5001, 'FX-ECHO'),
    ('LIG-B1', '2026-06-20', 'SECONDE FOXTROT', 30000, 'FX-FOXTROT'),
    ('LIG-B2', '2026-05-02', 'PREMIERE FOXTROT', 45000, 'FX-FOXTROT'),
    ('LIG-G1', '2026-07-30', 'G TROISIEME', 11100, 'FX-GOLF'),
    ('LIG-G2', '2026-07-02', 'G PREMIERE', 22200, 'FX-GOLF'),
    ('LIG-G3', '2026-07-15', 'G DEUXIEME', 33300, 'FX-GOLF'),
    ('LIG-H1', '', 'SANS DATE HOTEL', 80000, 'FX-HOTEL'),
]

FLUX = [
    ('FX-ALPHA', 'Locataire Alpha', '2025-10', 1),
    ('FX-BRAVO', 'Locataire Bravo', '2025-10', 1),
    ('FX-CHARLIE', 'Locataire Charlie', '2025-10', 1),
    ('FX-DELTA', 'Locataire Delta', '2025-10', 0),
    ('FX-ECHO', 'Locataire Echo', '2025-10', 1),
    ('FX-FOXTROT', 'Locataire Foxtrot', '2025-10', 1),
    ('FX-GOLF', 'Locataire Golf', '2025-10', 1),
    ('FX-HOTEL', 'Locataire Hotel', '2025-10', 1),
]

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes(id_societe,nom_societe,forme_juridique,archive) "
                 "VALUES ('I2R','SCI fictive INT2','SCI',0)")
    conn.execute("INSERT INTO biens(id_bien,id_societe,adresse_complete,loyer_hc_base,charges_base,surface_m2,"
                 "statut_bien,archive) VALUES ('I2RB','I2R','1 rue Fictive',70000,5000,40,'Loué',0)")
    for id_flux, nom, mois, rapproche in FLUX:
        id_loc = 'LOC-' + id_flux
        conn.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,date_entree_bail,"
                     "statut_locataire,loyer_hc_bail,archive) VALUES (?,?,'I2RB','2024-01-01','Actif',70000,0)",
                     (id_loc, nom))
        conn.execute("INSERT INTO flux_financiers(id_transaction,mois_facturation,id_locataire,loyer_hc_appele,"
                     "charges_appelees,total_appele,total_encaisse_reel,rapproche,archive) "
                     "VALUES (?,?,?,70000,5000,75000,?,?,0)",
                     (id_flux, mois, id_loc, 75000 if rapproche else 0, rapproche))
    for id_ligne, date, libelle, montant, flux in LIGNES:
        conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction,"
                     "id_transaction_matched,statut,id_societe) VALUES (?,?,?,?,'credit',?,?,'Rapproché','I2R')",
                     (id_ligne, date, libelle, montant, flux, flux))
    conn.commit()
    conn.close()
    return app_test

def _lignes_de_la_page(client, url='/flux'):
    r = client.get(url)
    assert r.status_code == 200
    soupe = BeautifulSoup(r.get_data(as_text=True), 'html.parser')
    par_nom = {}
    for tr in soupe.find_all('tr'):
        td = tr.find('td', attrs={'title': True})
        if td and td['title'].startswith('Locataire '):
            par_nom[td['title']] = tr
    return r, par_nom

def _vignette(tr):
    """Documentation retirée de la version publique."""
    lien = tr.find('a', attrs={'data-testid': 'flux-rapproche-avec'})
    sans = tr.find('span', attrs={'data-testid': 'flux-rapproche-sans-ligne'})
    return lien, sans

def _texte(element):
    return ' '.join(element.get_text().split())

def test_chaque_vignette_porte_sa_ligne(monde):
    _, rows = _lignes_de_la_page(monde)
    attendu = {
        'Locataire Alpha': ('LIG-Z1', 'Rapproché · 03/02/2026',
                            f'Rapproché avec le relevé du 03/02/2026 · VIR M ALPHA LOYER · 750,00\u00a0€'),
        'Locataire Bravo': ('LIG-A9', 'Rapproché · 17/03/2026',
                            f'Rapproché avec le relevé du 17/03/2026 · VIR M BRAVO · 1{NBSP}234,57\u00a0€'),
    }
    for nom, (id_ligne, texte, infobulle) in attendu.items():
        lien, sans = _vignette(rows[nom])
        assert sans is None
        assert lien is not None, nom
        assert _texte(lien) == texte
        assert lien['title'] == infobulle
        parties = urlsplit(lien['href'])
        qs = parse_qs(parties.query, keep_blank_values=True)
        assert parties.path == '/rapprochement'
        assert qs['id_ligne'] == [id_ligne]
        assert 'id_societe' not in qs

def test_le_lien_mene_a_la_ligne_du_releve(monde):
    _, rows = _lignes_de_la_page(monde)
    lien, _ = _vignette(rows['Locataire Alpha'])
    r = monde.get(lien['href'])
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert 'VIR M ALPHA LOYER' in page
    assert 'VIR M BRAVO' not in page

def test_flux_rapproche_sans_ligne_vignette_sans_lien(monde):
    _, rows = _lignes_de_la_page(monde)
    tr = rows['Locataire Charlie']
    lien, sans = _vignette(tr)
    assert lien is None
    assert sans is not None
    assert _texte(sans) == 'Rapproché'
    assert sans['title'] == 'Ligne du relevé non retrouvée'
    assert tr.find('a', href=lambda h: h and '/rapprochement' in h) is None

def test_flux_non_rapproche_aucune_vignette(monde):
    _, rows = _lignes_de_la_page(monde)
    tr = rows['Locataire Delta']
    lien, sans = _vignette(tr)
    assert lien is None and sans is None
    assert 'Rapproché' not in _texte(tr)
    assert tr.find('a', href=lambda h: h and '/rapprochement' in h) is None

def test_libelle_avec_chevrons_et_esperluette_echappe(monde):
    r, rows = _lignes_de_la_page(monde)
    lien, _ = _vignette(rows['Locataire Echo'])
    assert lien['title'] == 'Rapproché avec le relevé du 09/04/2026 · <b>A&B</b> · 50,01\u00a0€'
    brut = r.get_data(as_text=True)
    assert '<b>A&B</b>' not in brut
    assert '&lt;b&gt;A&amp;B&lt;/b&gt;' in brut

def test_plusieurs_lignes_la_plus_ancienne_et_et_n_autre(monde):
    _, rows = _lignes_de_la_page(monde)
    lien, _ = _vignette(rows['Locataire Foxtrot'])
    assert _texte(lien) == 'Rapproché · 02/05/2026'
    assert lien['title'] == f'Rapproché avec le relevé du 02/05/2026 · PREMIERE FOXTROT · 450,00\u00a0€ · et 1 autre ligne du relevé'
    assert parse_qs(urlsplit(lien['href']).query)['id_ligne'] == ['LIG-B2']
    lien, _ = _vignette(rows['Locataire Golf'])
    assert _texte(lien) == 'Rapproché · 02/07/2026'
    assert lien['title'] == 'Rapproché avec le relevé du 02/07/2026 · G PREMIERE · 222,00\u00a0€ · et 2 autres lignes du relevé'
    assert parse_qs(urlsplit(lien['href']).query)['id_ligne'] == ['LIG-G2']

def test_ligne_sans_date_rien_d_invente(monde):
    _, rows = _lignes_de_la_page(monde)
    lien, _ = _vignette(rows['Locataire Hotel'])
    assert _texte(lien) == 'Rapproché'
    assert lien['title'] == 'Rapproché avec le relevé · SANS DATE HOTEL · 800,00\u00a0€'
    assert parse_qs(urlsplit(lien['href']).query)['id_ligne'] == ['LIG-H1']

def test_le_bouton_annuler_et_le_reste_de_la_ligne_sont_inchanges(monde):
    _, rows = _lignes_de_la_page(monde)
    for nom, id_flux in (('Locataire Alpha', 'FX-ALPHA'), ('Locataire Charlie', 'FX-CHARLIE'),
                         ('Locataire Foxtrot', 'FX-FOXTROT')):
        tr = rows[nom]
        formulaire = tr.find('form', attrs={'action': f'/flux/{id_flux}/derapprocher'})
        assert formulaire is not None, nom
        bouton = formulaire.find('button')
        assert bouton['title'] == 'Annuler le rapprochement'
        assert 'Modification verrouillée' in tr.get_text()
        assert 'Archivage verrouillé' in tr.get_text()

def test_une_seule_requete_pour_la_page(monde, monkeypatch):
    import db.operations as operations
    import routes.flux as routes_flux
    sql_vus = []
    vrai_fetchall = operations.fetchall

    def espion(requete, *args, **kwargs):
        if 'id_transaction_matched IN' in requete:
            sql_vus.append(requete)
        return vrai_fetchall(requete, *args, **kwargs)

    appels = []
    vrai_lecteur = routes_flux.get_lignes_releve_par_flux

    def lecteur(ids):
        appels.append(sorted(ids))
        return vrai_lecteur(ids)

    monkeypatch.setattr(operations, 'fetchall', espion)
    monkeypatch.setattr(routes_flux, 'get_lignes_releve_par_flux', lecteur)
    r = monde.get('/flux')
    assert r.status_code == 200
    assert len(sql_vus) == 1
    assert appels == [['FX-ALPHA', 'FX-BRAVO', 'FX-CHARLIE', 'FX-ECHO', 'FX-FOXTROT', 'FX-GOLF', 'FX-HOTEL']]

def test_le_lecteur_rend_les_lignes_de_la_plus_ancienne_a_la_plus_recente(monde):
    from db.operations import get_lignes_releve_par_flux
    res = get_lignes_releve_par_flux(['FX-FOXTROT', 'FX-ALPHA', 'FX-CHARLIE', 'FX-INCONNU', ''])
    assert [x['id_ligne'] for x in res['FX-FOXTROT']] == ['LIG-B2', 'LIG-B1']
    assert [x['date_fr'] for x in res['FX-FOXTROT']] == ['02/05/2026', '20/06/2026']
    assert res['FX-ALPHA'] == [{'id_ligne': 'LIG-Z1', 'date_operation': '2026-02-03', 'date_fr': '03/02/2026',
                                'libelle': 'VIR M ALPHA LOYER', 'montant': 75000, 'sens': 'credit'}]
    assert 'FX-CHARLIE' not in res and 'FX-INCONNU' not in res
    assert get_lignes_releve_par_flux([]) == {}

def test_un_identifiant_vide_ne_ramene_pas_les_lignes_non_rapprochees(monde, db_test):
    """Documentation retirée de la version publique."""
    from db.operations import get_lignes_releve_par_flux
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction_matched,"
                 "statut,id_societe) VALUES ('LIG-VIDE','2026-08-01','NON RAPPROCHEE',100,'credit','','Non rapproché','I2R')")
    conn.commit()
    conn.close()
    assert get_lignes_releve_par_flux(['']) == {}
    assert get_lignes_releve_par_flux([None, '']) == {}

def test_plus_de_500_identifiants_tous_servis(monde, db_test):
    from db.operations import get_lignes_releve_par_flux
    conn = sqlite3.connect(db_test)
    for i in range(1203):
        conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction_matched,"
                     "statut,id_societe) VALUES (?,?,?,?,'credit',?,'Rapproché','I2R')",
                     (f'LIG-N{i}', '2026-09-01', f'L{i}', 100 + i, f'FX-N{i}'))
    conn.commit()
    conn.close()
    res = get_lignes_releve_par_flux([f'FX-N{i}' for i in range(1203)])
    assert len(res) == 1203
    assert res['FX-N0'][0]['montant'] == 100 and res['FX-N1202'][0]['montant'] == 1302
    assert res['FX-N600'][0]['id_ligne'] == 'LIG-N600'

def test_date_illisible_rendue_telle_quelle_jamais_inventee(monde, db_test):
    from db.operations import get_lignes_releve_par_flux
    conn = sqlite3.connect(db_test)
    for id_ligne, date, flux in (('LIG-X1', '03/02/2026', 'FX-X1'), ('LIG-X2', '2026-02-30', 'FX-X2'),
                                 ('LIG-X3', '2026-2-3', 'FX-X3')):
        conn.execute("INSERT INTO releve_bancaire(id_ligne,date_operation,libelle,montant,sens,id_transaction_matched,"
                     "statut,id_societe) VALUES (?,?,'X',100,'credit',?,'Rapproché','I2R')", (id_ligne, date, flux))
    conn.commit()
    conn.close()
    res = get_lignes_releve_par_flux(['FX-X1', 'FX-X2', 'FX-X3'])
    assert res['FX-X1'][0]['date_fr'] == '03/02/2026'
    assert res['FX-X2'][0]['date_fr'] == '2026-02-30'
    assert res['FX-X3'][0]['date_fr'] == '2026-2-3'
