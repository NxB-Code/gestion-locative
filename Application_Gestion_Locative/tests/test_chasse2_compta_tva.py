"""Documentation retirée de la version publique."""
import csv
import io
import sqlite3
from html.parser import HTMLParser

import pytest

from db.core import get_db_context
from db.loyers import ajouter_paiement_detail
from tests.test_tvaloy_l4a_generation import SOC, _semer, _sql, _texte, _triplet
from tests.test_tvaloy_l7t2a1_reste import _generer, _regler

MARS = '2026-03'
BIEN = 'bien_l4a'

PAYE_ENTIER = (150000, 20000, 15000)
PAYE_1700 = (137837, 18379, 13784)
PAYE_TROIS_FOIS = (137838, 18379, 13783)

def _semis(db, *, nature='ht', taxe=True, loyer=150000, charges=20000):
    """Documentation retirée de la version publique."""
    loc = _semer(db, loyer=loyer, charges=charges, nature=nature, taxe=taxe, regularisees='oui', impots=0)
    _generer(MARS)
    return loc, f'Q-{MARS}-{loc}'

def _semis_taxe(db):
    loc, id_flux = _semis(db)
    assert _triplet(db, loc, MARS) == (1000, 15000, 150000)
    return loc, id_flux

def _verser(id_flux, date_paiement, montant):
    ajouter_paiement_detail(id_flux, date_paiement, montant, 'Virement', 'REF-C2-1', '', autoriser_trop_percu=True,
                            autoriser_date_future=True)

def _societe():
    from services.comptabilite_controle import synthese_entite
    return synthese_entite(SOC, 2026)

def _bien():
    from services.comptabilite_controle import synthese_bien
    return synthese_bien(BIEN, 2026)

def _ecritures():
    from services.ecritures_controle import lire_ecritures
    with get_db_context() as conn:
        return lire_ecritures(conn, SOC, 2026)['lignes']

def _trois(section, *, societe):
    """Documentation retirée de la version publique."""
    loyers = section['loyers_encaisses_centimes' if societe else 'loyers_encaisses']
    return loyers, section['provisions_encaissees'], section['tva_encaissee']

def _ecritures_par_type(lignes):
    sommes = {}
    for ligne in lignes:
        if ligne['sens'] == 'entrant':
            sommes[ligne['type']] = sommes.get(ligne['type'], 0) + ligne['montant_centimes']
    return sommes.get('loyer', 0), sommes.get('provision', 0), sommes.get('tva', 0)

def _montants_csv(texte):
    """Documentation retirée de la version publique."""
    lignes = list(csv.reader(io.StringIO(texte.lstrip('﻿')), delimiter=';'))
    entete = lignes[0]
    i_type, i_montant = entete.index('type_operation'), entete.index('montant_centimes')
    sommes = {}
    for ligne in lignes[1:]:
        sommes[ligne[i_type]] = sommes.get(ligne[i_type], 0) + int(ligne[i_montant])
    return sommes

def _trois_csv(sommes):
    return (sommes.get('loyer_encaisse', 0), sommes.get('provision_charges_encaissee', 0), sommes.get('tva_loyer_encaissee', 0))

def _csv_route(client):
    reponse = client.get(f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026')
    assert reponse.status_code == 200
    return reponse.data.decode('utf-8')

def _csv_service():
    from services.export_csv_service import generer_csv_comptabilite_controle
    return generer_csv_comptabilite_controle(_societe(), SOC, 2026)[0]

def _les_cinq(client):
    """Documentation retirée de la version publique."""
    return {
        'société': _trois(_societe()['B_revenus_locatifs'], societe=True),
        'bien': _trois(_bien()['A_revenus'], societe=False),
        'écritures': _ecritures_par_type(_ecritures()),
        'CSV écran': _trois_csv(_montants_csv(_csv_route(client))),
        'CSV service': _trois_csv(_montants_csv(_csv_service())),
    }

def _attendu_partout(montants):
    return {nom: montants for nom in ('société', 'bien', 'écritures', 'CSV écran', 'CSV service')}

def _page(client, url):
    reponse = client.get(url)
    assert reponse.status_code == 200, url
    return reponse.data.decode('utf-8')

ECRANS = (f'/comptabilite?onglet=par-entite&id_societe={SOC}&annee=2026',
          f'/comptabilite?onglet=par-bien&id_bien={BIEN}&annee=2026',
          f'/comptabilite-controle?id_societe={SOC}&annee=2026',
          f'/comptabilite/entite/{SOC}?annee=2026',
          f'/comptabilite/bien/{BIEN}?annee=2026')
CADRE_PAYE = ('TVA sur loyers Attendue : 150,00 € Encaissée sur les loyers facturés de 2026 : 150,00 € Écart : 0,00 €')

def test_paye_en_entier_les_trois_parts_aux_cinq_endroits(db_test, app_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    assert _les_cinq(app_test) == _attendu_partout(PAYE_ENTIER)

def test_paye_en_entier_attendus_ecarts_et_detail_par_bien(db_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    societe = _societe()['B_revenus_locatifs']
    assert (societe['loyers_attendus_centimes'], societe['provisions_attendues'], societe['tva_attendue']) == PAYE_ENTIER
    assert (societe['ecart_loyer'], societe['ecart_provisions'], societe['ecart_tva']) == (0, 0, 0)
    (detail,) = societe['detail_par_bien']
    assert (detail['tva_attendue'], detail['tva_encaissee'], detail['ecart_tva']) == (15000, 15000, 0)
    bien = _bien()['A_revenus']
    assert (bien['loyers_attendus'], bien['provisions_attendues'], bien['tva_attendue']) == PAYE_ENTIER
    assert (bien['ecart_loyer'], bien['ecart_provisions'], bien['ecart_tva']) == (0, 0, 0)
    (ligne,) = bien['flux_lignes']
    assert ligne['tva_attendue'] == 15000

def test_paye_en_entier_les_soldes_comprennent_la_tva(db_test):
    from services.comptabilite_controle import dashboard_global
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    solde = _societe()['E_solde']
    assert solde['entite']['total_entrant_centimes'] == 185000 and solde['entite']['solde_centimes'] == 185000
    (bien,) = solde['biens']
    assert bien['entrant_centimes'] == 185000 and bien['solde_centimes'] == 185000
    assert _bien()['F_solde']['total_entrant_centimes'] == 185000
    assert dashboard_global(2026)['totaux']['total_revenus_centimes'] == 185000

def test_paye_en_entier_l_ecriture_de_tva_a_son_type_son_code_et_sa_nature(db_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    (tva,) = [l for l in _ecritures() if l['type'] == 'tva']
    assert (tva['cle'], tva['code_nature'], tva['nature']) == (f'tva:{id_flux}', 'TVA_LOY', 'TVA sur loyers')
    assert tva['libelle'].startswith('TVA sur loyer 2026-03')
    assert tva['analytique'].endswith('› TVA sur loyers')

def test_paye_en_entier_l_analytique_du_csv_connait_la_tva(db_test, app_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    lignes = [l for l in _csv_route(app_test).splitlines() if ';tva_loyer_encaissee;' in l]
    assert len(lignes) == 1
    colonnes = lignes[0].split(';')
    assert colonnes[2] == 'TVA_LOY' and colonnes[3] == 'TVA sur loyers' and colonnes[-1].endswith('› TVA sur loyers')

@pytest.mark.parametrize('url', ECRANS)
def test_paye_en_entier_les_ecrans_montrent_le_cadre_tva_et_des_loyers_hors_tva(db_test, app_test, url):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    texte = _texte(_page(app_test, url))
    assert CADRE_PAYE in texte
    assert 'Attendus : 1 500,00 € Encaissé sur les loyers facturés de 2026 : 1 500,00 € Écart : 0,00 €' in texte
    assert 'Attendues : 200,00 € Encaissé sur les provisions facturées de 2026 : 200,00 € Écart : 0,00 €' in texte

def test_encaisse_1700_aux_cinq_endroits(db_test, app_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 170000)
    assert sum(PAYE_1700) == 170000
    assert _les_cinq(app_test) == _attendu_partout(PAYE_1700)
    societe = _societe()['B_revenus_locatifs']
    assert (societe['ecart_loyer'], societe['ecart_provisions'], societe['ecart_tva']) == (137837 - 150000, 18379 - 20000,
                                                                                         13784 - 15000)

def test_trois_paiements_sur_trois_mois_memes_chiffres_que_l_annee_de_l6a(db_test, app_test):
    from db.fiscal.encaissements import repartir_pour_annee
    from db.ventilation_loyers import sql_tva_figee
    _, id_flux = _semis_taxe(db_test)
    for date_paiement, montant in (('2026-03-15', 55000), ('2026-04-15', 55000), ('2026-05-15', 60000)):
        _verser(id_flux, date_paiement, montant)
    assert _les_cinq(app_test) == _attendu_partout(PAYE_TROIS_FOIS)
    with get_db_context() as conn:
        lignes = [dict(r) for r in conn.execute(
            "SELECT f.id_transaction, f.mois_facturation, f.date_encaissement, f.loyer_hc_appele, f.charges_appelees, "
            "f.remise_base, f.remise_taxe, f.report_mois_precedent, f.total_encaisse_reel, "
            f"{sql_tva_figee('f')} FROM flux_financiers f").fetchall()]
    annee = repartir_pour_annee(lignes, 2026)
    assert (annee['loyers_bruts'], annee['provisions']) == PAYE_TROIS_FOIS[:2]

def _hors_tva_paye(db, encaisse, **colonnes):
    """Documentation retirée de la version publique."""
    _, id_flux = _semis(db, taxe=False)
    poses = dict(total_encaisse_reel=encaisse, **colonnes)
    _regler(db, f"UPDATE flux_financiers SET {', '.join(f'{c} = ?' for c in poses)} WHERE id_transaction = ?",
            (*poses.values(), id_flux))
    return id_flux

@pytest.mark.parametrize('encaisse, parts', [(170000, (150000, 20000)), (-5000, (-4412, -588)), (0, (0, 0))],
                         ids=['payé', 'remboursement', 'nul'])
def test_bien_sans_tva_memes_montants_que_sur_la_base(db_test, app_test, encaisse, parts):
    _hors_tva_paye(db_test, encaisse)
    assert _les_cinq(app_test) == _attendu_partout((*parts, 0))
    societe = _societe()['B_revenus_locatifs']
    assert (societe['tva_attendue'], societe['tva_encaissee'], societe['ecart_tva']) == (0, 0, 0)

def test_bien_sans_tva_avec_remise_comme_sur_la_base(db_test, app_test):
    _hors_tva_paye(db_test, 169000, remise_base=1000, date_remise='2026-03-20')
    assert _les_cinq(app_test) == _attendu_partout((149117, 19883, 0))
    societe = _societe()['B_revenus_locatifs']
    assert (societe['ecart_loyer'], societe['ecart_provisions']) == (0, 0)

def test_ligne_ancienne_sans_loyer_ni_charges_tout_au_loyer(db_test, app_test):
    _hors_tva_paye(db_test, 170000, loyer_hc_appele=None, charges_appelees=None)
    assert _les_cinq(app_test) == _attendu_partout((170000, 0, 0))

def test_paiement_que_rien_ne_date_jamais_en_tva(db_test):

    _, id_flux = _semis_taxe(db_test)
    conn = sqlite3.connect(db_test)
    conn.execute("PRAGMA ignore_check_constraints = ON")
    pose = conn.execute("UPDATE flux_financiers SET mois_facturation = '2026', total_encaisse_reel = 170000 "
                        "WHERE id_transaction = ?", (id_flux,))
    conn.commit()
    conn.close()
    assert pose.rowcount == 1
    assert _trois(_societe()['B_revenus_locatifs'], societe=True) == (170000, 0, 0)
    assert _ecritures_par_type(_ecritures()) == (170000, 0, 0)

def test_bien_sans_tva_ni_ecran_ni_csv_ne_parlent_de_tva(db_test, app_test):
    _, id_flux = _semis(db_test, taxe=False)
    _verser(id_flux, '2026-03-15', 170000)
    for url in ECRANS:
        page = _page(app_test, url)
        assert 'TVA sur loyers' not in page, url
        assert 'Encaissé sur les loyers facturés de 2026 : 1 500,00 €' in _texte(page), url
    for texte in (_csv_route(app_test), _csv_service()):
        assert 'TVA sur loyers' not in texte and 'tva_loyer_encaissee' not in texte
        assert _montants_csv(texte)['loyer_encaisse'] == 150000
    assert [l for l in _ecritures() if l['type'] == 'tva'] == []

def test_loyer_tva_comprise_garde_sa_tva_dans_le_loyer(db_test, app_test):
    loc, id_flux = _semis(db_test, nature='ttc', loyer=165000)
    assert _triplet(db_test, loc, MARS) == (1000, 0, None)
    _verser(id_flux, '2026-03-15', 185000)
    assert _les_cinq(app_test) == _attendu_partout((165000, 20000, 0))
    assert _societe()['B_revenus_locatifs']['tva_attendue'] == 0
    assert 'TVA sur loyers' not in _page(app_test, ECRANS[0])

def test_tva_appelee_et_non_payee_le_cadre_et_la_ligne_csv_restent(db_test, app_test):
    _semis_taxe(db_test)
    societe = _societe()['B_revenus_locatifs']
    assert (societe['tva_attendue'], societe['tva_encaissee'], societe['ecart_tva']) == (15000, 0, -15000)
    bien = _bien()['A_revenus']
    assert (bien['tva_attendue'], bien['tva_encaissee'], bien['ecart_tva']) == (15000, 0, -15000)
    assert 'TVA sur loyers Attendue : 150,00 €' in _texte(_page(app_test, ECRANS[0]))
    for texte in (_csv_route(app_test), _csv_service()):
        assert _montants_csv(texte)['tva_loyer_encaissee'] == 0

def test_les_paiements_sont_lus_une_fois_par_liste_avec_la_connexion_de_l_appelant(db_test, monkeypatch):
    from db.fiscal import encaissements
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 185000)
    _generer('2026-04')
    appels = []
    vrai = encaissements.charger_paiements

    def compte(ids_flux, conn=None):
        ids = list(ids_flux)
        appels.append((len(ids), conn is not None))
        return vrai(ids, conn=conn)

    monkeypatch.setattr(encaissements, 'charger_paiements', compte)
    _societe()
    assert appels == [(2, False)]
    appels.clear()
    _bien()
    assert appels == [(2, False)]
    appels.clear()
    _ecritures()
    assert appels == [(2, True)]

def _illisible(db, *, paye):
    _, id_flux = _semis_taxe(db)
    if paye:
        _verser(id_flux, '2026-03-15', 185000)
    _regler(db, "UPDATE flux_financiers SET tva_base_ht = 999999 WHERE id_transaction = ?", (id_flux,))
    return id_flux

@pytest.mark.parametrize('paye', [True, False], ids=['payé', 'impayé'])
@pytest.mark.parametrize('url', ECRANS + (f'/comptabilite-controle/export.csv?id_societe={SOC}&annee=2026',
                                          '/comptabilite?onglet=vue-ensemble&annee=2026'))
def test_tva_illisible_la_page_d_erreur_nomme_le_loyer(db_test, app_test, url, paye):
    _illisible(db_test, paye=paye)
    reponse = app_test.get(url)
    assert reponse.status_code == 409, url
    assert 'mars 2026' in _texte(reponse.data.decode('utf-8')), url

@pytest.mark.parametrize('lecteur', ['société', 'bien', 'écritures', 'vue d’ensemble'])
def test_tva_illisible_aucun_lecteur_ne_rend_un_zero(db_test, lecteur):
    from db.fiscal.tva_echeance import TvaIllisible
    from services.comptabilite_controle import dashboard_global
    id_flux = _illisible(db_test, paye=True)
    appels = {'société': _societe, 'bien': _bien, 'écritures': _ecritures, 'vue d’ensemble': lambda: dashboard_global(2026)}
    with pytest.raises(TvaIllisible) as erreur:
        appels[lecteur]()
    assert erreur.value.id_transaction == id_flux

class _Tableaux(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__()
        self.tableaux, self._pile = [], []

    def handle_starttag(self, balise, attributs):
        if balise == 'table':
            self.tableaux.append([])
            self._pile.append({'lignes': self.tableaux[-1], 'cellule': False})
        elif self._pile and balise == 'tr':
            self._pile[-1]['lignes'].append([])
        elif self._pile and balise in ('td', 'th'):
            self._pile[-1]['lignes'][-1].append('')
            self._pile[-1]['cellule'] = True

    def handle_endtag(self, balise):
        if self._pile and balise == 'table':
            self._pile.pop()
        elif self._pile and balise in ('td', 'th'):
            self._pile[-1]['cellule'] = False

    def handle_data(self, texte):
        if self._pile and self._pile[-1]['cellule']:
            self._pile[-1]['lignes'][-1][-1] += texte

def _tableau(client, url, colonne):
    """Documentation retirée de la version publique."""
    lecteur = _Tableaux()
    lecteur.feed(_page(client, url))
    tableaux = [[[' '.join(c.split()) for c in ligne] for ligne in t] for t in lecteur.tableaux]
    trouves = [t for t in tableaux if t and colonne in t[0]]
    assert len(trouves) == 1, f"{url} : {len(trouves)} tableau(x) avec la colonne « {colonne} », attendu 1"
    entetes, ligne = trouves[0]
    assert len(entetes) == len(ligne), f"{url} : {len(entetes)} en-têtes pour {len(ligne)} cellules"
    return entetes, ligne

ENTETES_BIEN = ['Mois', 'Type', 'Locataire', 'Loyer HC', 'Charges', 'Total appelé', 'Encaissé', 'Statut', 'Quittance']
ENTETES_SOCIETE = ['Bien', 'Loyers attendus', 'Encaissé sur loyers facturés de 2026', 'Provisions attendues',
                   'Encaissé sur provisions facturées de 2026', 'Action']

def test_colonne_tva_du_tableau_du_bien(db_test, app_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 170000)
    entetes, ligne = _tableau(app_test, ECRANS[1], 'Loyer HC')
    assert entetes == ENTETES_BIEN[:5] + ['TVA'] + ENTETES_BIEN[5:]
    assert ligne[0] == MARS
    assert ligne[3:8] == ['1 500,00 €', '200,00 €', '150,00 €', '1 850,00 €', '1 700,00 €']

def test_colonne_tva_du_tableau_de_la_societe(db_test, app_test):
    _, id_flux = _semis_taxe(db_test)
    _verser(id_flux, '2026-03-15', 170000)
    entetes, ligne = _tableau(app_test, ECRANS[0], 'Loyers attendus')
    assert entetes == ENTETES_SOCIETE[:5] + ['TVA encaissée sur loyers facturés de 2026'] + ENTETES_SOCIETE[5:]
    assert ligne[1:6] == ['1 500,00 €', '1 378,37 €', '200,00 €', '183,79 €', '137,84 €']

def test_sans_tva_les_deux_tableaux_restent_ceux_d_origine(db_test, app_test):
    _, id_flux = _semis(db_test, taxe=False)
    _verser(id_flux, '2026-03-15', 170000)
    entetes, ligne = _tableau(app_test, ECRANS[1], 'Loyer HC')
    assert entetes == ENTETES_BIEN
    assert ligne[3:7] == ['1 500,00 €', '200,00 €', '1 700,00 €', '1 700,00 €']
    entetes, ligne = _tableau(app_test, ECRANS[0], 'Loyers attendus')
    assert entetes == ENTETES_SOCIETE
    assert ligne[1:5] == ['1 500,00 €', '1 500,00 €', '200,00 €', '200,00 €']

def test_le_semis_est_bien_celui_attendu(db_test):
    """Documentation retirée de la version publique."""
    _, id_flux = _semis_taxe(db_test)
    assert _sql(db_test, "SELECT loyer_hc_appele, charges_appelees, tva_appelee FROM flux_financiers "
                         "WHERE id_transaction = ?", (id_flux,)) == [(150000, 20000, 15000)]
