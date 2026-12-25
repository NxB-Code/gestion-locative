"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from db.fin_loyer import calcul_dernier_jour as dernier_jour_du, fin_du_preavis, ligne_du_bail

VIDE = {'regime': 'Vide', 'type_lot': 'Appartement', 'zone_tendue': False, 'forme_juridique': ''}
TENDUE = dict(VIDE, zone_tendue=True)
MEUBLE = dict(VIDE, regime='Meublé', type_lot='Studio')
MOBILITE = dict(VIDE, regime='Mobilité', type_lot='Studio')
PARKING = dict(VIDE, type_lot='Parking')
COMMERCIAL = dict(VIDE, regime='Commercial 3-6-9', type_lot='Local commercial')
PRECAIRE = dict(VIDE, regime='Précaire')

def _fiche(conge='2027-03-15', **champs):
    """Documentation retirée de la version publique."""
    return dict(dict(id_locataire='L-F', id_bien_affecte='B-F', date_entree_bail='2024-04-01', date_expiration_bail='2030-03-31',
                     renouvellement_tacite=1, date_conge_locataire=conge, date_conge_bailleur='', motif_fin_loyer='',
                     date_fin_loyer=''), **champs)

@pytest.fixture
def base(db_test):
    """Documentation retirée de la version publique."""
    return db_test

def _locataire(db, ident, entree, bien='B-F', archive=0):
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO locataires(id_locataire,identite_complete,id_bien_affecte,date_entree_bail,archive) "
                 "VALUES(?,'Suivant fictif',?,?,?)", (ident, bien, entree, archive))
    conn.commit()
    conn.close()

@pytest.mark.parametrize('contexte,du,au_choix,question,article', [
    (VIDE, True, False, False, 'art. 15'),
    (TENDUE, True, False, True, 'art. 15'),
    (MEUBLE, True, False, False, 'art. 25-8'),
    (dict(MEUBLE, zone_tendue=True), True, False, False, 'art. 25-8'),
    (MOBILITE, True, False, False, 'art. 25-15'),
    (COMMERCIAL, False, False, False, ''),
    (PRECAIRE, False, False, False, ''),
    (PARKING, False, True, False, ''),
    (dict(PARKING, type_lot='Cave'), False, True, False, ''),
    (dict(PARKING, type_lot='Terrain'), False, True, False, ''),
    (dict(PARKING, type_lot='Bureaux'), False, True, False, ''),
    (dict(PARKING, type_lot='Local commercial'), False, True, False, ''),
], ids=['vide', 'zone_tendue', 'meuble', 'meuble_tendu', 'mobilite', 'commercial', 'precaire', 'parking', 'cave', 'terrain',
        'bureaux', 'local_commercial'])
def test_champ_d_application(contexte, du, au_choix, question, article):
    ligne = ligne_du_bail(contexte['regime'], contexte['type_lot'], contexte['zone_tendue'])
    assert (ligne['du'], ligne['au_choix'], ligne['question'], ligne['article']) == (du, au_choix, question, article)

@pytest.mark.parametrize('contexte', [COMMERCIAL, PRECAIRE], ids=['commercial', 'precaire'])
def test_regle_1_hors_du_champ_le_depart_meme_avec_un_motif(base, contexte):
    fiche = _fiche(motif_fin_loyer='trois_mois')
    assert dernier_jour_du(fiche, contexte, '2027-04-10') == ('2027-04-10', 'depart')

def test_regle_1_sans_conge_du_locataire_le_depart(base):
    assert dernier_jour_du(_fiche(conge=''), VIDE, '2027-04-10') == ('2027-04-10', 'depart')
    assert dernier_jour_du(_fiche(conge='', date_conge_bailleur='2027-03-15'), VIDE, '2027-04-10') == ('2027-04-10', 'depart')

def test_regle_1_lot_hors_logement_le_depart_sauf_choix_du_bailleur(base):
    assert dernier_jour_du(_fiche(), PARKING, '2027-04-10') == ('2027-04-10', 'depart')
    assert dernier_jour_du(_fiche(motif_fin_loyer='trois_mois'), PARKING, '2027-04-10') == ('2027-06-15', 'preavis')
    assert dernier_jour_du(_fiche(motif_fin_loyer='depart_accepte', date_fin_loyer='2027-05-01'), PARKING, '2027-04-10') == (
        '2027-05-01', 'depart_accepte')

def test_regle_2_conge_du_bailleur_recu_d_abord_le_depart_pendant_son_preavis(base):

    fiche = _fiche(conge='2027-03-15', date_conge_bailleur='2027-01-10', date_expiration_bail='2027-07-31')
    assert dernier_jour_du(fiche, VIDE, '2027-04-10') == ('2027-04-10', 'depart')

    inverse = dict(fiche, date_conge_bailleur='2027-03-20', date_expiration_bail='2027-12-31')
    assert dernier_jour_du(inverse, VIDE, '2027-04-10') == ('2027-06-15', 'preavis')

def test_regle_2_conge_du_bailleur_tardif_regle_incertaine_rien_apres_le_depart(base):
    fiche = _fiche(conge='2027-03-15', date_conge_bailleur='2027-03-01', date_expiration_bail='2027-07-31')
    assert dernier_jour_du(fiche, VIDE, '2027-04-10') == ('2027-04-10', 'incertain')

@pytest.mark.parametrize('contexte,champs,attendu', [
    (VIDE, {}, ('2027-06-15', 'preavis')),
    (TENDUE, {}, ('2027-04-15', 'preavis')),
    (VIDE, {'motif_fin_loyer': 'un_mois'}, ('2027-04-15', 'preavis')),
    (TENDUE, {'motif_fin_loyer': 'trois_mois'}, ('2027-06-15', 'preavis')),
    (VIDE, {'motif_fin_loyer': 'depart_accepte', 'date_fin_loyer': '2027-05-02'}, ('2027-05-02', 'depart_accepte')),
    (VIDE, {'motif_fin_loyer': 'reloue', 'date_fin_loyer': '2027-05-09'}, ('2027-05-09', 'reloue')),
    (MEUBLE, {'motif_fin_loyer': 'trois_mois'}, ('2027-04-15', 'preavis')),
    (MOBILITE, {'motif_fin_loyer': 'trois_mois'}, ('2027-04-15', 'preavis')),
    (MEUBLE, {'motif_fin_loyer': 'depart_accepte', 'date_fin_loyer': '2027-04-12'}, ('2027-04-12', 'depart_accepte')),
    (VIDE, {'motif_fin_loyer': 'invente', 'date_fin_loyer': '2027-05-02'}, ('2027-06-15', 'preavis')),
    (VIDE, {'motif_fin_loyer': 'depart_accepte', 'date_fin_loyer': 'bientôt'}, ('2027-06-15', 'preavis')),
    (VIDE, {'motif_fin_loyer': 'reloue', 'date_fin_loyer': ''}, ('2027-06-15', 'preavis')),
], ids=['hors_zone', 'zone_tendue', 'un_mois', 'trois_mois', 'accepte', 'reloue', 'meuble_sans_trois_mois',
        'mobilite_sans_trois_mois', 'meuble_accepte', 'motif_inconnu', 'date_illisible', 'date_absente'])
def test_regle_3_la_fin_selon_le_motif(base, contexte, champs, attendu):
    assert dernier_jour_du(_fiche(**champs), contexte, '2027-04-10') == attendu

def test_regle_3_le_terme_borne_un_bail_qui_ne_se_reconduit_pas(base):
    fiche = _fiche(date_expiration_bail='2027-05-31', renouvellement_tacite=0)
    assert dernier_jour_du(fiche, VIDE, '2027-04-10') == ('2027-05-31', 'terme')

def test_regle_4_un_autre_locataire_entre_avant_la_fin_la_veille(base):
    _locataire(base, 'L-SUIVANT', '2027-05-10')
    assert dernier_jour_du(_fiche(), VIDE, '2027-04-30') == ('2027-05-09', 'reloue')

@pytest.mark.parametrize('ident,entree,bien,archive', [
    ('L-ARCHIVE', '2027-05-10', 'B-F', 1), ('L-AILLEURS', '2027-05-10', 'B-AUTRE', 0), ('L-AVANT', '2027-04-29', 'B-F', 0),
    ('L-APRES', '2027-06-16', 'B-F', 0),
], ids=['archive', 'autre_bien', 'avant_le_depart', 'apres_la_fin'])
def test_regle_4_ce_qui_ne_compte_pas(base, ident, entree, bien, archive):
    _locataire(base, ident, entree, bien, archive)
    assert dernier_jour_du(_fiche(), VIDE, '2027-04-30') == ('2027-06-15', 'preavis')

def test_regle_5_jamais_avant_le_depart(base):
    assert dernier_jour_du(_fiche(), VIDE, '2027-07-02') == ('2027-07-02', 'depart')
    _locataire(base, 'L-JOUR', '2027-04-30')
    assert dernier_jour_du(_fiche(), VIDE, '2027-04-30') == ('2027-04-30', 'depart')

@pytest.mark.parametrize('motif,attendu', [('', '2027-04-20'), ('un_mois', '2027-04-20'), ('trois_mois', '2027-06-20')])
def test_les_appels_directs_lisent_le_motif(motif, attendu):
    fiche = {'motif_fin_loyer': motif}
    assert fin_du_preavis(fiche, '2027-03-20', 'Locataire', 'Appartement', True, 'Vide') == attendu
    assert fin_du_preavis(fiche, '2027-03-20', 'Bailleur', 'Appartement', True, 'Vide') == '2027-09-20'

@pytest.mark.parametrize('motif,attendu', [('un_mois', '2027-04-15'), ('trois_mois', '2027-06-15'), ('', '2027-06-15')])
def test_la_generation_d_un_actif_suit_le_motif(base, motif, attendu):
    from db.gestion import analyser_fin_bail
    loc = _fiche(motif_fin_loyer=motif, statut_locataire='Actif')
    analyse = analyser_fin_bail(loc, ctx=VIDE, avec_points=False)
    assert (analyse['fin'], analyse['cause']) == (attendu, 'conge_locataire')

def test_la_generation_d_un_lot_hors_logement_ne_change_pas(base):
    from db.gestion import analyser_fin_bail
    loc = _fiche(motif_fin_loyer='un_mois', statut_locataire='Actif')
    assert analyser_fin_bail(loc, ctx=PARKING, avec_points=False)['fin'] == '2027-06-15'
