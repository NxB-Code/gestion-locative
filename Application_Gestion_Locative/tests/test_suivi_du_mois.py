"""Documentation retirée de la version publique."""
import re
import sqlite3
from urllib.parse import urlsplit, parse_qs

import pytest
from tests.test_portefeuille_visuel import portefeuille, page

URL = '/espace/gestion_locative?id_societe=PV-H&periode=2026-08&vue=mois'
INSERT = ("INSERT INTO flux_financiers(id_transaction,id_locataire,mois_facturation,loyer_hc_appele,"
          "charges_appelees,total_appele,total_encaisse_reel,solde_comptable,statut_paiement,archive,"
          "rapproche,report_mois_precedent) VALUES(?,?,'2026-08',82000,9000,?,?,?,?,0,?,?)")

CAS = [
    ('SM-ABEL', 'Abel Solde', 'PV-B', 'SM-F1', 91000, 91000, 0, 'Soldé', 0, 0),
    ('SM-BENO', 'Benoit Centime', 'PV-B', 'SM-F2', 91000, 90999, 1, 'Soldé', 1, 0),
    ('PV-CAM', None, None, 'SM-F3', 131000, 51000, 80000, 'Partiel', 1, 40000),
    ('SM-DANI', 'Daniel Attente', 'PV-A', 'SM-F4', 91000, 0, 91000, 'En attente', 0, 0),
    ('SM-EVE', 'Eve Impaye', 'PV-A', 'SM-F5', 91000, 0, 91000, 'Impayé', 0, 0),
    ('SM-GAS', 'Gaspard Credit', 'PV-A', 'SM-F6', 91000, 95000, -4000, 'Trop-perçu', 1, 0),
    ('SM-HUGO', 'Hugo Solde', 'PV-A', 'SM-F7', 91000, 91000, 0, 'Soldé', 1, 0),
]


def semer(db, cas):
    with sqlite3.connect(db) as conn:
        for loc, nom, bien, idf, appele, encaisse, solde, statut, rapp, report in cas:
            if nom:
                conn.execute("INSERT INTO locataires(id_locataire,id_bien_affecte,identite_complete,"
                             "statut_locataire,archive) VALUES(?,?,?,'Actif',0)", (loc, bien, nom))
            conn.execute(INSERT, (idf, loc, appele, encaisse, solde, statut, rapp, report))


def cartes(soup):
    return soup.select('article.eo-mois')


def nom(carte):
    return carte.select_one('.eo-qui p').get_text().split(' · ')[0].strip()


@pytest.fixture
def suivi(portefeuille):
    client, db, _ = portefeuille
    semer(db, CAS)
    return client, db


def test_deux_groupes_sur_statut_affiche_ordre_conserve(suivi):
    """Documentation retirée de la version publique."""
    client, _ = suivi
    soup = page(client, URL)
    titres = [h.get_text() for h in soup.select('.eo-suivi h2')]
    assert titres == ['À suivre', 'Soldés']
    a_suivre = soup.select('.eo-suivre')
    soldes = soup.select('.eo-solde')
    assert [nom(c) for c in a_suivre] == ['Benoit Centime', 'Camille Fictive', 'Daniel Attente',
                                           'Eve Impaye', 'Gaspard Credit']
    assert [nom(c) for c in soldes] == ['Abel Solde', 'Hugo Solde']

    ordre = ['eo-suivre' if 'eo-suivre' in c['class'] else 'eo-solde' for c in cartes(soup)]
    assert ordre == ['eo-suivre'] * 5 + ['eo-solde'] * 2
    assert 'Partiel' in a_suivre[0].select_one('.eo-pastille').get_text()


def test_contenu_des_cartes_une_seule_valeur_et_couleurs(suivi):
    client, _ = suivi
    soup = page(client, URL)
    par_nom = {nom(c): c for c in cartes(soup)}
    assert 'Reste dû 0,01' in par_nom['Benoit Centime'].select_one('.eo-montant').get_text()


    assert 'Reste dû 400,00' in par_nom['Camille Fictive'].select_one('.eo-montant').get_text()
    assert 'SCI Horizon' in par_nom['Camille Fictive'].get_text()


    montant_gaspard = par_nom['Gaspard Credit'].select_one('.eo-montant')
    assert re.sub(r'[\xa0 ]', ' ', montant_gaspard.get_text()).strip() == '+ 40,00 € trop-perçu'
    assert re.sub(r'[\xa0 ]', ' ', montant_gaspard.select_one('[data-testid="flux-reste"]').get('title', '<absent>')) == 'Compte créditeur de 40,00 €'
    classes = {n: c.select_one('.eo-pastille')['class'] for n, c in par_nom.items()}


    assert 'eo-st-orange' in classes['Camille Fictive'] and 'eo-st-rouge' in classes['Daniel Attente']
    assert 'eo-st-rouge' in classes['Eve Impaye'] and 'eo-st-info' in classes['Gaspard Credit']
    assert 'eo-st-ok' in classes['Abel Solde']

    assert '910,00' in par_nom['Abel Solde'].select_one('.eo-montant').get_text()
    assert not par_nom['Abel Solde'].select('.eo-actions')
    assert 'Encaissé' not in soup.select_one('.eo-suivi').get_text()


def test_bouton_paiement_selon_reste_du_et_non_rapproche(suivi):
    """Documentation retirée de la version publique."""
    client, _ = suivi
    soup = page(client, URL)
    avec = {nom(c): bool([a for a in c.select('a') if a.get_text() == 'Enregistrer un paiement'])
            for c in cartes(soup)}
    assert avec == {'Abel Solde': False, 'Hugo Solde': False, 'Gaspard Credit': False,
                    'Benoit Centime': False, 'Camille Fictive': False, 'Daniel Attente': True,
                    'Eve Impaye': True}


def test_carte_cliquable_sans_lien_imbrique_et_retour_conserve(suivi, app_test):
    """Documentation retirée de la version publique."""
    client, _ = suivi
    soup = page(client, URL)
    from services.navigation_unifiee import lire_retour
    attendus = {'Abel Solde': 'SM-F1', 'Benoit Centime': 'SM-F2', 'Camille Fictive': 'SM-F3',
                'Daniel Attente': 'SM-F4', 'Eve Impaye': 'SM-F5', 'Gaspard Credit': 'SM-F6', 'Hugo Solde': 'SM-F7'}
    for carte in cartes(soup):
        etire = carte.select('a.eo-etire')
        assert len(etire) == 1
        lien = urlsplit(etire[0]['href'])
        assert lien.path == '/flux/' + attendus[nom(carte)] + '/modifier'
        with client.application.test_request_context('/'):
            retour = lire_retour(parse_qs(lien.query)['nav_retour'][0])
        assert parse_qs(urlsplit(retour).query) == {'id_societe': ['PV-H'], 'periode': ['2026-08'], 'vue': ['mois']}
        assert not carte.select('a a')
        for a in carte.select('a'):
            assert not a.find_parent('a')
        assert not [a for a in carte.select('a') if a.get_text() == 'Détail du loyer']
    assert not soup.select('.eo-suivi a a')


def test_synthese_comptes_et_message_tout_en_ordre(suivi, portefeuille):
    """Documentation retirée de la version publique."""
    client, db = suivi
    synthese = page(client, URL).select_one('.eo-synthese').get_text(' ', strip=True)
    assert '✓ 2 soldés' in synthese and '⚠ 5 à suivre' in synthese
    assert 'Tout est en ordre' not in page(client, URL).get_text()
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM flux_financiers WHERE id_transaction NOT IN ('SM-F1','SM-F4')")
    un_seul = page(client, URL)
    assert '⚠ 1 à suivre' in un_seul.select_one('.eo-synthese').get_text(' ', strip=True)
    assert 'Tout est en ordre' not in un_seul.get_text()
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM flux_financiers WHERE id_transaction NOT IN ('SM-F1')")
    soup = page(client, URL)
    synthese = soup.select_one('.eo-synthese').get_text(' ', strip=True)
    assert '✓ 1 soldé' in synthese and 'soldés' not in synthese
    assert 'Tout est en ordre pour août 2026' in synthese
    assert 'à suivre' not in synthese
    assert not soup.select('.eo-suivre') and soup.select('.eo-solde')
    assert [h.get_text() for h in soup.select('.eo-suivi h2')] == ['Soldés']


def test_phrase_grise_absente_du_mois_et_bureau_inchange(suivi):
    """Documentation retirée de la version publique."""
    client, _ = suivi
    texte = page(client, URL).select_one('.eo-suivi').get_text(' ')
    for interdit in ('Report antérieur', 'Total appelé, report compris', 'Loyer HC', 'ne représente pas', 'Détail du loyer'):
        assert interdit not in texte
    bureau = page(client, '/espace/gestion_locative?id_societe=PV-H&periode=2026-08&id_bien=PV-A&id_locataire=PV-CAM')
    echeance = bureau.select_one('.eo-echeance')


    texte = re.sub(r'\s+', ' ', echeance.get_text(' ').replace('\xa0', ' '))
    assert 'Appelé 910,00 €' in texte and 'Encaissé 510,00 €' in texte and 'Reste 400,00 €' in texte
    assert 'Report antérieur' not in texte and 'Total appelé, report compris' not in texte
    assert [a.get_text() for a in echeance.select('.eo-actions a')] == ['Détail du loyer']

    solde = page(client, '/espace/gestion_locative?id_societe=PV-H&periode=2026-08&id_bien=PV-B&id_locataire=SM-ABEL')
    assert [a.get_text() for a in solde.select_one('.eo-echeance .eo-actions').select('a')] == ['Détail du loyer']


def test_mois_sans_loyer_message_vide(portefeuille):
    client, _, _ = portefeuille
    soup = page(client, URL)
    assert 'Aucun loyer enregistré pour 2026-08' in soup.get_text()
    assert not soup.select('.eo-synthese, .eo-mois')
