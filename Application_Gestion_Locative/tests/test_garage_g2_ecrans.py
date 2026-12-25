"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db import indexation_garage as ig
from db import revision_irl
from db.alertes import get_toutes_alertes
from db.loyers import get_alertes_irl, get_revision_locataires

VU_LE = date(2026, 12, 9)
PAGE = '/revision/loc_g/references-garage'
ALERTE = 'Révision du garage de Preneur fictif G à appliquer depuis le 01/11/2025.'
SAISIE = {'loue_seul': '1', 'dans_batiment': '1', 'indice': 'ICC',
          'trimestre_ecrit': '0', 'trimestre': 'T2', 'base_annee': '2024',
          'base_valeur': '', 'a_partir_du': '2024-11-01', 'jour_indexation': '1', 'mois_indexation': '11',
          'loyer_base': '75,00', 'forfait_base': '13,50', 'forfait_revise': '1'}

@pytest.fixture
def base(db_test, monkeypatch):
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: VU_LE)
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_g', 'SCI Garage fictive', 0)")
    for bien, lot, locataire, nom, loyer, charges in (('bien_g', 'Parking', 'loc_g', 'Preneur fictif G', 7500, 1350),
                                                      ('bien_a', 'Appartement', 'loc_a', 'Preneur fictif A', 60000,
                                                       5000)):
        conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                     "archive) VALUES (?, 'soc_g', 'Lot fictif', ?, 'Vide', 12, 0)", (bien, lot))
        conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                     "statut_locataire, archive, type_charges, loyer_hc_bail, loyer_hc_indexe, charges_bail, "
                     "charges_actuelles) VALUES (?, ?, ?, '2024-11-01', 'Actif', 0, 'Forfait', ?, ?, ?, ?)",
                     (locataire, nom, bien, loyer, loyer, charges, charges))
    conn.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC'")
    for annee, valeur in ((2024, '2000'), (2025, '2075'), (2026, '2050')):
        conn.execute("INSERT INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, source, "
                     "verifie) VALUES ('ICC', 'T2', ?, ?, ?, NULL, 'https://www.insee.fr/fictif', 1)",
                     (annee, valeur, f'{annee}-09-20'))
    conn.commit()
    yield conn
    conn.close()

@pytest.fixture
def client(app_test, base):
    return app_test

def _nb(conn, table='clauses_indexation_garage'):
    return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

def _page(client, chemin, **kw):
    reponse = client.open(chemin, **kw)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True).replace('\xa0', ' ').replace('\u202f', ' ')

def _envoyer(client, operation, **plus):
    return _page(client, PAGE, method='POST', data=dict(SAISIE, operation=operation, **plus), follow_redirects=True)

def test_rien_n_est_coche_ni_choisi_d_avance(client):
    page = _page(client, PAGE)
    assert 'Ce lot est loué seul, sans logement du même bailleur' in page
    assert ' checked' not in page.split('formulaire-references-garage')[1]
    assert 'value="enregistrer"' not in page

def test_voir_le_calcul_montre_tout_et_n_ecrit_rien(client, base):
    page = _envoyer(client, 'apercu')
    assert 'Première révision de ces références : <strong>01/11/2025</strong>' in page
    assert 'Valeur proposée depuis la série vérifiée' in page
    assert '91,82' in page and '90,71' in page and 'value="enregistrer"' in page
    assert 'Voici le dernier indice publié à l’entrée' in page and 'Indice proposé : 2e trimestre 2024 (2000)' in page
    assert _nb(base) == 0

def test_enregistrer_puis_appliquer_depuis_la_liste(client, base):
    _envoyer(client, 'enregistrer')
    assert _nb(base) == 1
    liste = _page(client, '/revision')
    bloc = liste.split('data-testid="bloc-garages"')[1]
    assert 'Preneur fictif G' in bloc and '90,71' in bloc and 'data-testid="appliquer-garage"' in bloc
    empreinte = bloc.split('name="garage_empreinte" value="')[1].split('"')[0]
    suite = _page(client, '/revision/loc_g/appliquer', method='POST', data={'garage_empreinte': empreinte},
                  follow_redirects=True)
    assert 'total 90,71' in suite
    assert base.execute("SELECT loyer_hc_indexe, charges_actuelles FROM locataires WHERE id_locataire = 'loc_g'"
                        ).fetchone() == (7687, 1384)
    assert 'data-testid="appliquer-garage"' not in _page(client, '/revision')

def test_un_refus_garde_la_saisie_et_place_le_curseur(client, base):
    page = _envoyer(client, 'apercu', loyer_base='80,00')
    assert '75,00 € et vous saisissez 80,00 €' in page
    champ = page.split('name="loyer_base"')[1].split('>')[0]
    assert 'value="80,00"' in champ and 'autofocus' in champ
    assert page.count('autofocus') == 1 and _nb(base) == 0

@pytest.mark.parametrize('chemin', ['/revision/loc_a/references-garage', '/revision/inconnu/references-garage'])
def test_la_page_ne_s_ouvre_pas_pour_un_logement(client, chemin):
    assert client.get(chemin).status_code == 404

def test_une_seule_alerte_et_plus_rien_de_l_irl(client, base):
    ig.enregistrer_clause(base, 'loc_g', dict(SAISIE, base_valeur='2000'), aujourd_hui=VU_LE)
    base.commit()
    miennes = [a for a in get_alertes_irl() if a['id_locataire'] == 'loc_g']
    assert [a['action_recommandee'] for a in miennes] == [ALERTE]
    assert [a['message'] for a in get_toutes_alertes() if 'fictif G' in a['message'] and 'vision' in a['message']
            ] == [ALERTE]
    ligne = next(r for r in get_revision_locataires() if r['id_locataire'] == 'loc_g')
    assert ligne['nouveau_loyer'] is None and not ligne['revision_forclose'] and not ligne['revision_en_retard']

def test_temoin_sans_references_le_garage_et_le_logement_gardent_leur_ligne(client):
    lignes = {r['id_locataire']: r for r in get_revision_locataires()}
    assert 'garage' not in lignes['loc_g'] and lignes['loc_g']['lot_garage'] is True
    assert 'garage' not in lignes['loc_a'] and 'lot_garage' not in lignes['loc_a']
    liste = _page(client, '/revision')
    assert 'data-testid="bloc-garages"' not in liste
    assert liste.count('data-testid="loue-seul"') == 1

def test_un_garage_a_references_n_ouvre_jamais_la_lettre_du_logement(client, base):
    _envoyer(client, 'enregistrer')
    page = _page(client, '/revision/loc_g/lettre', follow_redirects=True)
    assert 'la lettre de révision du logement ne s’applique pas' in page

def test_appliquer_a_tous_ignore_le_garage(client, base):
    _envoyer(client, 'enregistrer')
    _page(client, '/revision/appliquer-tous', method='POST', data={'ids': ['loc_g']})
    assert _nb(base, 'historique_revisions') == 0

def test_nouvelles_references_et_historique(client, base):
    _envoyer(client, 'enregistrer')
    assert 'data-testid="nouvelles-references"' in _page(client, PAGE)
    page = _page(client, PAGE + '?nouvelles=1')
    assert 'name="depart"' in page and ' checked' not in page.split('formulaire-references-garage')[1]
    fiche = _page(client, '/locataires/loc_g/modifier')
    assert 'data-testid="references-garage-historique"' in fiche and 'À partir du 01/11/2024 : indice ICC' in fiche
