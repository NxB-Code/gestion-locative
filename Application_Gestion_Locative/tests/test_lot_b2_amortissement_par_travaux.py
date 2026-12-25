"""Documentation retirée de la version publique."""
import pathlib

import database as db
from db.fiscal.amortissements import (
    calculer_amortissements, initialiser_amortissements_bien,
    preparer_initialisation_amortissements,
)

BIEN = 'B-B2'

def _semer(travaux, regime='LMNP', achat=0):
    """Documentation retirée de la version publique."""
    db.execute("INSERT INTO societes (id_societe,nom_societe,regime_fiscal) "
               "VALUES ('S-B2','SCI B2',?)", (regime,))
    db.execute("INSERT INTO biens (id_bien,id_societe,valeur_achat,date_acquisition,surface_m2) "
               "VALUES (?,?,?,?,50)", (BIEN, 'S-B2', achat, '2020-01-01'))
    for (idt, typ, montant, fin, duree) in travaux:
        _travaux(idt, typ, montant, fin, duree)

def _travaux(idt, typ, montant, fin, duree, debut=None, bien=BIEN, statut='Terminé', ht=0):
    """Documentation retirée de la version publique."""
    db.execute("INSERT INTO travaux (id_travaux,id_bien,date_debut,date_fin,montant_ttc,"
               "montant_ht,type_travaux,amortissable,duree_amort_travaux,statut,date_paiement) "
               "VALUES (?,?,?,?,?,?,?,1,?,?,?)",
               (idt, bien, fin if debut is None else debut, fin, montant, ht, typ, duree, statut, fin))

def _ancienne(libelle, valeur=1000000, cumul=0, id_amort='AMORT-OLD', bien=BIEN, debut='2025-03-15'):
    db.execute("INSERT INTO amortissements (id_amort,id_bien,type_amort,libelle,valeur_origine,"
               "duree_annees,date_debut,cumul_amorti,statut) VALUES "
               "(?,?,'Travaux',?,?,10,?,?,'En cours')",
               (id_amort, bien, libelle, valeur, debut, cumul))

def _lignes():
    return [tuple(dict(r).values()) for r in db.fetchall(
        "SELECT libelle,valeur_origine,duree_annees,date_debut FROM amortissements "
        "WHERE id_bien=? ORDER BY libelle", (BIEN,))]

def test_meme_type_montants_et_dates_differents_deux_lignes(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    assert initialiser_amortissements_bien(BIEN)['crees'] == 2
    lignes = _lignes()
    assert sorted((l[1], l[2], l[3]) for l in lignes) == [
        (500000, 5, '2026-06-01'), (1000000, 10, '2025-03-15')]
    assert len({l[0] for l in lignes}) == 2
    assert any('15/03/2025' in l[0] and '(TRV-1)' in l[0] for l in lignes)

def test_dotation_annuelle_somme_les_deux_travaux(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    initialiser_amortissements_bien(BIEN)
    res = calculer_amortissements(BIEN, 2027)
    assert sorted(d['dotation_annuelle'] for d in res['details']) == [100000, 100000]
    assert res['total_dotation'] == 200000
    assert sorted(d['valeur_origine'] for d in res['details']) == [500000, 1000000]

def test_meme_type_meme_montant_meme_date_deux_lignes(db_test):
    _semer([('TRV-1', 'Rénovation', 700000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 700000, '2025-03-15', 10)])
    assert initialiser_amortissements_bien(BIEN)['crees'] == 2
    assert len(_lignes()) == 2
    assert calculer_amortissements(BIEN, 2026)['total_dotation'] == 140000

def test_types_differents_deux_lignes_temoin(db_test):
    _semer([('TRV-1', 'Rénovation', 700000, '2025-03-15', 10),
            ('TRV-2', 'Toiture', 300000, '2025-03-15', 10)])
    assert initialiser_amortissements_bien(BIEN)['crees'] == 2

def test_reinitialisation_idempotente(db_test):
    _semer([('TRV-1', 'Rénovation', 700000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 700000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    avant = _lignes()
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 0
    assert _lignes() == avant
    assert [l['statut'] for l in preparer_initialisation_amortissements(BIEN)['lignes']] \
        == ['déjà existant'] * 2

def test_id_proche_ne_se_confond_pas(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-12', 'Rénovation', 700000, '2025-03-15', 10),
            ('XTRV-2', 'Toiture', 300000, '2025-03-15', 10)])
    initialiser_amortissements_bien(BIEN)
    _travaux('TRV-2', 'Rénovation', 100000, '2025-03-15', 10)
    statuts = {l['id_source']: l['statut']
               for l in preparer_initialisation_amortissements(BIEN)['lignes']}
    assert statuts == {'TRV-12': 'déjà existant', 'XTRV-2': 'déjà existant',
                       'TRV-2': 'à créer'}

def test_ancienne_ligne_non_reconnue_pas_de_doublon_a_verifier(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    _ancienne('Rénovation', valeur=700000)
    apercu = preparer_initialisation_amortissements(BIEN)
    travaux = [l for l in apercu['lignes'] if l['type_amort'] == 'Travaux']
    assert [l['statut'] for l in travaux] == ['à vérifier'] * 2
    assert all('Supprimer cette ancienne ligne' in l['message'] for l in travaux)
    assert not apercu['erreurs']
    res = initialiser_amortissements_bien(BIEN)
    assert res['crees'] == 0
    assert 'à vérifier' in res['message']
    assert [l[0] for l in _lignes()] == ['Rénovation']

def test_ancienne_ligne_d_un_autre_type_bloque_aussi(db_test):
    """Documentation retirée de la version publique."""
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)])
    _ancienne('Toiture')
    assert [l['statut'] for l in preparer_initialisation_amortissements(BIEN)['lignes']]         == ['à vérifier']
    assert initialiser_amortissements_bien(BIEN)['crees'] == 0

def test_duree_et_date_propres_a_chaque_travaux(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10),
            ('TRV-2', 'Rénovation', 500000, '2026-06-01', 5)])
    initialiser_amortissements_bien(BIEN)
    par_montant = {l[1]: l for l in _lignes()}
    assert par_montant[500000][2:] == (5, '2026-06-01')
    assert par_montant[1000000][2:] == (10, '2025-03-15')

def test_bati_et_mobilier_inchanges_une_ligne_chacun(db_test):
    _semer([('TRV-1', 'Rénovation', 1000000, '2025-03-15', 10)], achat=10000000)
    db.execute("UPDATE biens SET valeur_mobilier=200000 WHERE id_bien=?", (BIEN,))
    assert initialiser_amortissements_bien(BIEN)['crees'] == 3
    libelles = [l[0] for l in _lignes()]
    assert 'Bâtiment (valeur globale)' in libelles
    assert 'Mobilier et équipements' in libelles

def test_gabarit_ne_dit_plus_que_les_travaux_partagent_une_ligne():
    gabarit = (pathlib.Path(__file__).resolve().parent.parent / 'templates'
               / 'bien_amortissement.html').read_text(encoding='utf-8')
    assert 'partagent une seule ligne' not in gabarit
    assert 'seul le premier montant' not in gabarit
    assert 'sa propre ligne' in gabarit
