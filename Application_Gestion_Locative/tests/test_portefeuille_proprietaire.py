"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta
from urllib.parse import urlsplit, parse_qs

import pytest

from services.portefeuille_visuel import construire_fiche_portefeuille
from tests.test_portefeuille_visuel import portefeuille, page  # noqa: F401  (fixture)

JOUR = date(2026, 3, 1)

def _iso(jours):
    return (JOUR + timedelta(days=jours)).isoformat()

@pytest.fixture
def proprio(portefeuille):
    """Documentation retirée de la version publique."""
    client, db, tmp = portefeuille
    with sqlite3.connect(db) as c:
        c.executemany('INSERT INTO gestionnaires(id_gestionnaire,nom) VALUES(?,?)',
                      [('G-ACT', 'Agence Active'), ('G-FIN', 'Agence Terminee'), ('G-VOI', 'Agence Voisine')])
        c.executemany('INSERT INTO bien_gestionnaires(id_bien,id_gestionnaire,date_debut_mandat,date_fin_mandat,type_mandat) VALUES(?,?,?,?,?)',
                      [('PV-A', 'G-ACT', '2025-01-01', '', 'gestion_locative'),
                       ('PV-A', 'G-FIN', '2020-01-01', '2024-12-31', 'gestion_locative'),
                       ('PV-B', 'G-VOI', '2025-01-01', '', 'gestion_locative')])
        c.executemany('INSERT INTO syndics(id_syndic,nom) VALUES(?,?)',
                      [('S-ACT', 'Syndic Actif'), ('S-FIN', 'Syndic Sorti'), ('S-VOI', 'Syndic Voisin')])
        c.executemany('INSERT INTO bien_syndics(id_bien,id_syndic,date_debut,date_fin) VALUES(?,?,?,?)',
                      [('PV-A', 'S-ACT', '2024-06-01', ''), ('PV-A', 'S-FIN', '2019-01-01', '2023-12-31'),
                       ('PV-B', 'S-VOI', '2024-06-01', '')])
        c.executemany('INSERT INTO fournisseurs(id_fournisseur,nom) VALUES(?,?)',
                      [('F-1', 'Chauffagiste Fictif'), ('F-2', 'Ascensoriste Fictif')])
        c.executemany('''INSERT INTO contrats_fournisseurs(id_contrat,id_fournisseur,id_bien,objet,date_echeance,preavis_jours,statut,archive)
                         VALUES(?,?,?,?,?,?,?,?)''',
                      [('C-ACT', 'F-1', 'PV-A', 'Chauffage', '2031-01-01', 30, 'Actif', 0),
                       ('C-ARC', 'F-1', 'PV-A', 'Contrat archive', '2031-02-01', 0, 'Actif', 1),
                       ('C-RES', 'F-2', 'PV-A', 'Contrat resilie', '2031-03-01', 0, 'Résilié', 0),
                       ('C-VOI', 'F-2', 'PV-B', 'Contrat voisin', '2031-04-01', 0, 'Actif', 0)])
        c.executemany('INSERT INTO emprunts(id_societe,id_bien,libelle,preteur,capital_emprunte) VALUES(?,?,?,?,?)',
                      [('PV-H', 'PV-A', 'Pret du bien A', 'Banque', 15000000),
                       ('PV-H', 'PV-B', 'Pret du bien B', 'Banque', 9900000)])
        c.executemany('INSERT INTO entretien_bien(id_bien,type_entretien,date_prochaine,actif) VALUES(?,?,?,?)',
                      [('PV-A', 'Chaudiere', '2031-05-01', 1), ('PV-A', 'Ancien', '2030-01-01', 0),
                       ('PV-B', 'Toiture', '2030-02-01', 1)])
        c.executemany('INSERT INTO travaux(id_travaux,id_bien,statut,archive) VALUES(?,?,?,0)',
                      [('T-1', 'PV-A', 'En cours'), ('T-2', 'PV-A', 'Terminé'), ('T-3', 'PV-B', 'En cours'),
                       ('T-4', 'PV-B', 'En cours')])
        c.executemany('INSERT INTO sinistres(id_sinistre,id_bien,statut) VALUES(?,?,?)',
                      [('SI-1', 'PV-A', 'Déclaré'), ('SI-2', 'PV-A', 'Clôturé'), ('SI-3', 'PV-B', 'En cours')])
    return client, db

URL_A = '/portefeuille/biens/PV-A?id_societe=PV-H&rubrique=proprietaire'

def _carte(soup, nom):
    return soup.select_one(f'[data-testid="carte-{nom}"]')

def test_b1_seuls_les_elements_actifs_sont_affiches(proprio):
    client, _ = proprio
    soup = page(client, URL_A)
    texte = soup.select_one('[data-testid="onglet-proprietaire"]').get_text(' ')
    for present in ('Agence Active', 'Syndic Actif', 'Chauffage'):
        assert present in texte
    for absent in ('Agence Terminee', 'Syndic Sorti', 'Contrat archive', 'Contrat resilie'):
        assert absent not in texte
    assert len(_carte(soup, 'contrats').select('.pat-ligne')) == 1

    entretien = _carte(soup, 'entretien').get_text(' ')
    assert '01/05/2031' in entretien and '01/01/2030' not in entretien
    lignes = [p.get_text(' ', strip=True) for p in _carte(soup, 'entretien').select('.pat-ligne')]
    assert lignes[1].endswith('1') and lignes[2].endswith('1')

def test_b1_mandat_et_syndic_a_date_de_fin_future_restent_actifs(proprio):
    client, db = proprio
    with sqlite3.connect(db) as c:
        c.execute("UPDATE bien_gestionnaires SET date_fin_mandat='2999-12-31' WHERE id_gestionnaire='G-FIN'")
        c.execute("UPDATE bien_gestionnaires SET date_fin_mandat='2020-01-01' WHERE id_gestionnaire='G-ACT'")
    texte = _carte(page(client, URL_A), 'gestionnaire').get_text(' ')
    assert 'Agence Terminee' in texte and 'Agence Active' not in texte

@pytest.mark.parametrize('decalage_fin,actif', [(-1, False), (0, True)])
def test_b1_frontiere_date_de_fin_la_veille_inactif_le_jour_meme_actif(proprio, decalage_fin, actif):
    _, db = proprio
    fin = _iso(decalage_fin)
    with sqlite3.connect(db) as c:
        c.execute("DELETE FROM bien_gestionnaires WHERE id_bien='PV-A'")
        c.execute("DELETE FROM bien_syndics WHERE id_bien='PV-A'")
        c.execute("INSERT INTO bien_gestionnaires(id_bien,id_gestionnaire,date_debut_mandat,date_fin_mandat) VALUES('PV-A','G-ACT','2025-01-01',?)", (fin,))
        c.execute("INSERT INTO bien_syndics(id_bien,id_syndic,date_debut,date_fin) VALUES('PV-A','S-ACT','2024-06-01',?)", (fin,))
    p = construire_fiche_portefeuille(id_bien='PV-A', rubrique='proprietaire', aujourdhui=JOUR)['proprietaire']
    assert (p['gestionnaire']['actif'] is not None) is actif
    assert (p['syndic']['actif'] is not None) is actif

def test_b2_rien_d_un_autre_bien_de_la_meme_societe(proprio):
    client, _ = proprio
    soup = page(client, URL_A)
    texte = soup.select_one('[data-testid="onglet-proprietaire"]').get_text(' ')
    for voisin in ('Agence Voisine', 'Syndic Voisin', 'Contrat voisin', 'Pret du bien B', 'Ascensoriste'):
        assert voisin not in texte
    assert 'Pret du bien A' in texte and '150\xa0000,00' in texte.replace(' ', '\xa0')
    entretien = _carte(soup, 'entretien').get_text(' ')
    assert '01/02/2030' not in entretien

    autre = page(client, '/portefeuille/biens/PV-B?id_societe=PV-H&rubrique=proprietaire').get_text(' ')
    assert 'Agence Voisine' in autre and 'Contrat voisin' in autre and 'Agence Active' not in autre
    lignes_b = [p.get_text(' ', strip=True) for p in _carte(page(client, '/portefeuille/biens/PV-B?id_societe=PV-H&rubrique=proprietaire'), 'entretien').select('.pat-ligne')]
    assert lignes_b[1].endswith('2') and lignes_b[2].endswith('1')

def _liens(soup):
    return [a['href'] for a in soup.select('[data-testid="onglet-proprietaire"] a')]

def test_b3_chaque_lien_repond_200_et_porte_le_bien_ou_la_societe(proprio):
    client, _ = proprio
    liens = _liens(page(client, URL_A))
    assert len(liens) == 7
    for lien in liens:
        assert client.get(lien).status_code == 200, lien
    requetes = {urlsplit(l).path: parse_qs(urlsplit(l).query) for l in liens}
    assert requetes['/emprunts']['bien'] == ['PV-A'] and requetes['/emprunts']['societe'] == ['PV-H']
    assert requetes['/travaux']['bien'] == ['PV-A']
    assert requetes['/sinistres']['bien'] == ['PV-A']
    assert '/biens/PV-A/entretien' in requetes
    assert requetes['/gestionnaires']['q'] == ['Agence Active']
    assert requetes['/syndics']['q'] == ['Syndic Actif']
    assert requetes['/fournisseurs']['id_fournisseur'] == ['F-1']

def test_b3_cartes_vides_etat_vide_et_bouton_ajouter(proprio):
    client, _ = proprio
    soup = page(client, '/portefeuille/biens/PV-C?id_societe=PV-R&rubrique=proprietaire')
    assert 'Aucun gestionnaire rattaché.' in _carte(soup, 'gestionnaire').get_text()
    assert 'Aucun syndic rattaché.' in _carte(soup, 'syndic').get_text()
    assert 'Aucun contrat actif.' in _carte(soup, 'contrats').get_text()
    assert 'Aucun emprunt pour ce bien.' in _carte(soup, 'emprunts').get_text()
    for nom in ('gestionnaire', 'syndic', 'contrats', 'emprunts'):
        assert [a.get_text() for a in _carte(soup, nom).select('a.pat-action')] == ['Ajouter']
    liens = _liens(soup)
    assert len(liens) == 7
    for lien in liens:
        assert client.get(lien).status_code == 200, lien
    emprunts = next(parse_qs(urlsplit(l).query) for l in liens if urlsplit(l).path == '/emprunts')
    assert {k: v for k, v in emprunts.items() if k != 'nav_retour'} == {'societe': ['PV-R'], 'bien': ['PV-C']}

def test_b4_rubrique_proprietaire_admise_sur_la_fiche_locataire(proprio):
    client, _ = proprio
    soup = page(client, '/portefeuille/locataires/PV-CAM?id_societe=PV-H&rubrique=proprietaire')
    assert 'Agence Active' in soup.select_one('[data-testid="onglet-proprietaire"]').get_text()
    courant = soup.select_one('.pat-tabs a[aria-current="page"]')
    assert courant.get_text() == 'Propriétaire'
    assert client.get('/portefeuille/biens/PV-A?rubrique=inconnue').status_code == 404

def test_onglet_apres_documents_et_aria_current(proprio):
    client, _ = proprio
    soup = page(client, URL_A)
    assert [a.get_text() for a in soup.select('.pat-tabs a')] == ['Aperçu', 'Locataire', 'Loyers', 'Documents', 'Propriétaire']
    assert [a.get_text() for a in soup.select('.pat-tabs a[aria-current="page"]')] == ['Propriétaire']
    assert parse_qs(urlsplit(soup.select('.pat-tabs a')[4]['href']).query)['rubrique'] == ['proprietaire']

def _contrat(db, id_contrat, echeance, preavis):
    with sqlite3.connect(db) as c:
        c.execute('DELETE FROM contrats_fournisseurs')
        c.execute('''INSERT INTO contrats_fournisseurs(id_contrat,id_fournisseur,id_bien,objet,date_echeance,preavis_jours,statut,archive)
                     VALUES(?,?,?,?,?,?,?,0)''', (id_contrat, 'F-1', 'PV-A', 'Test', echeance, preavis, 'Actif'))

@pytest.mark.parametrize('echeance,preavis,orange', [
    (_iso(59), 0, True),
    (_iso(61), 0, False),
    (_iso(100), 41, True),
    (_iso(100), 39, False),
    (_iso(59), 30, True),
])
def test_b5_frontiere_des_60_jours_le_jour_est_un_parametre(proprio, echeance, preavis, orange):
    _, db = proprio
    _contrat(db, 'C-B5', echeance, preavis)
    fiche = construire_fiche_portefeuille(id_bien='PV-A', rubrique='proprietaire', aujourdhui=JOUR)
    lignes = fiche['proprietaire']['contrats']['lignes']
    assert [l['orange'] for l in lignes] == [orange]

def test_b5_le_meme_contrat_change_de_couleur_selon_le_jour_passe(proprio):
    _, db = proprio
    _contrat(db, 'C-B5', _iso(61), 0)
    for decalage, orange in ((0, False), (2, True)):
        fiche = construire_fiche_portefeuille(id_bien='PV-A', rubrique='proprietaire',
                                              aujourdhui=JOUR + timedelta(days=decalage))
        assert fiche['proprietaire']['contrats']['lignes'][0]['orange'] is orange

def test_b5_rendu_orange_a_la_date_du_jour(proprio):
    client, db = proprio
    aujourdhui = date.today()
    _contrat(db, 'C-ORANGE', (aujourdhui + timedelta(days=59)).isoformat(), 0)
    soup = page(client, URL_A)
    assert _carte(soup, 'contrats').select_one('[data-orange="1"]') is not None
    _contrat(db, 'C-NORMAL', (aujourdhui + timedelta(days=61)).isoformat(), 0)
    soup = page(client, URL_A)
    assert _carte(soup, 'contrats').select_one('[data-orange="0"]') is not None
    assert _carte(soup, 'contrats').select_one('[data-orange="1"]') is None

def test_b6_gestion_deleguee_sans_gestionnaire_est_signalee(proprio):
    client, db = proprio
    with sqlite3.connect(db) as c:
        c.execute("UPDATE biens SET gestion_deleguee=1 WHERE id_bien IN ('PV-A','PV-C')")
    vide = page(client, '/portefeuille/biens/PV-C?id_societe=PV-R&rubrique=proprietaire')
    assert 'Gestion déléguée, aucun gestionnaire rattaché' in _carte(vide, 'gestionnaire').get_text()
    assert 'Gestion déléguée, aucun gestionnaire rattaché' in page(client, '/portefeuille/biens/PV-C?id_societe=PV-R').select_one('[data-testid="cote-proprietaire"]').get_text()

    avec = page(client, URL_A)
    assert 'Gestion déléguée' not in _carte(avec, 'gestionnaire').get_text()
    with sqlite3.connect(db) as c:
        c.execute("UPDATE biens SET gestion_deleguee=0 WHERE id_bien='PV-C'")
    directe = page(client, '/portefeuille/biens/PV-C?id_societe=PV-R&rubrique=proprietaire')
    assert 'Gestion déléguée' not in directe.get_text()

def test_apercu_deux_cotes_et_tout_voir(proprio):
    client, db = proprio
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO emprunts(id_emprunt,id_societe,id_bien,libelle,preteur,capital_emprunte) VALUES(900,'PV-H','PV-A','Pret complet','Banque',100000)")
        c.execute('INSERT INTO emprunt_echeances(id_emprunt,date_echeance,capital,interets,assurance,restant_du) VALUES(900,?,?,?,?,?)',
                  ('2030-01-01', 100000, 0, 0, 0))
    soup = page(client, '/portefeuille/biens/PV-A?id_societe=PV-H')
    loc, prop = soup.select_one('[data-testid="cote-locataire"]'), soup.select_one('[data-testid="cote-proprietaire"]')
    assert 'Camille Fictive' in loc.get_text() and 'Agence Active' not in loc.get_text()
    texte = prop.get_text(' ')
    assert 'Agence Active' in texte and 'Syndic Actif' in texte and '01/01/2031' in texte
    assert 'Agence Voisine' not in texte
    assert prop.select_one('dl .pat-pastille-gris') is not None and prop.select_one('.pat-pastille-vert') is None
    assert '2' in prop.select('dl > div')[3].get_text()
    tout = prop.select_one('a.pat-lien-section')
    assert tout.get_text() == 'Tout voir' and parse_qs(urlsplit(tout['href']).query)['rubrique'] == ['proprietaire']
    assert [s.select_one('h2').get_text() for s in soup.select('.pat-cotes > section')] == ['Côté locataire', 'Côté propriétaire']
    assert soup.select_one('.pat-bien-bref h2').get_text() == 'Le bien en bref'
    assert 'Les dossiers du bien' not in soup.get_text()

    assert loc.select_one('a.pat-action[href*="documents"]') is not None

def test_lecture_seule_aucune_ecriture(proprio):
    client, db = proprio
    with sqlite3.connect(db) as c:
        avant = list(c.iterdump())
    for url in (URL_A, '/portefeuille/biens/PV-A?id_societe=PV-H', '/portefeuille/locataires/PV-CAM?rubrique=proprietaire'):
        assert client.get(url).status_code == 200
    with sqlite3.connect(db) as c:
        assert list(c.iterdump()) == avant
