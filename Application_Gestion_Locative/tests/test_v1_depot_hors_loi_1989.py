"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta

import pytest
from dateutil.relativedelta import relativedelta

from tests.test_g3_majoration_dg import _annuler_le_mois, _capter_contextes, _inserer_rest, _semer, _texte_html, _texte_pdf

ID, NOM = 'loc_g3', 'Odette FLORENT-FICTIVE'
LETTRE, BILAN = f'/dg/{ID}/lettre', f'/locataires/{ID}/sortie/bilan'
CLES = date.today() - relativedelta(months=2)
RENDU = CLES + relativedelta(months=1) + timedelta(days=12)
SEUL = "Majoration de l'art. 22 non applicable (lot loué sans logement)"
COMMERCIAL = "Majoration de l'art. 22 non applicable (bail commercial ou précaire)"

def _executer(db, requete, valeurs=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _dossier(db, type_lot='Parking', regime='Vide', statut='Restitué', cles=CLES):
    """Documentation retirée de la version publique."""
    _semer(db, loyer_bail=9000, indexe=9000, charges=0, depot=9000)
    _executer(db, "UPDATE locataires SET identite_complete = ?", (NOM,))
    _executer(db, "UPDATE biens SET type_lot = ?, regime_location = ?", (type_lot, regime))
    _inserer_rest(db, ID, cles.isoformat(), RENDU.isoformat() if statut == 'Restitué' else '', statut=statut, depot=9000)
    _annuler_le_mois(db, ID, cles)

def _logement(db, *, nom=NOM, co_titulaire='', societe='soc_g3', type_lot='Appartement', regime='Vide', entree='2023-05-01', sortie=None):
    """Documentation retirée de la version publique."""
    _executer(db, "INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES (?, 'SCI Autre Fictive')", (societe,))
    _executer(db, "INSERT INTO biens (id_bien, id_societe, adresse_complete, surface_m2, type_lot, regime_location) "
                  "VALUES ('bien_log', ?, '2 rue Fictive G3', 50, ?, ?)", (societe, type_lot, regime))
    _executer(db, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, date_entree_bail, "
                  "date_expiration_bail, loyer_hc_bail, depot_garantie, co_titulaire_nom) "
                  "VALUES ('loc_log', 'bien_log', ?, ?, ?, ?, 60000, 60000, ?)",
              (nom, 'Sorti' if sortie else 'Actif', entree, sortie or '2029-04-30', co_titulaire))

def _net(texte):
    return re.sub(r'\s+', ' ', texte.replace('\u202f', ' ').replace('\xa0', ' '))

def _textes(client):
    """Documentation retirée de la version publique."""
    textes = {}
    for adresse in (LETTRE, LETTRE + '/pdf', f'/dg/{ID}/apercu', f'/dg/{ID}/pdf', BILAN, BILAN + '/pdf'):
        reponse = client.get(adresse)
        assert reponse.status_code == 200, adresse
        textes[adresse] = _net(_texte_pdf(reponse.data) if adresse.endswith('/pdf')
                               else _texte_html(reponse.get_data(as_text=True)))
    return textes

def _sans_article_22(client):
    textes = _textes(client)
    for adresse, texte in textes.items():
        if not adresse.startswith(BILAN):
            for mot in ('rticle 22', 'Art. 22', '89-462', 'Majoration', 'délai légal', '99,00', 'Montant total à vous restituer'):
                assert mot not in texte, (adresse, mot)
    for adresse in (LETTRE, LETTRE + '/pdf'):
        assert 'Montant net à vous restituer 90,00 €' in textes[adresse]
    for adresse in (BILAN, BILAN + '/pdf'):
        assert 'Pénalité de retard' not in textes[adresse] and 'Majoration de retard' not in textes[adresse]
    return textes

def _avec_majoration(client):
    textes = _textes(client)
    for adresse in (LETTRE, LETTRE + '/pdf'):
        assert "Conformément à l'article 22" in textes[adresse]
        assert 'Montant total à vous restituer 99,00 €' in textes[adresse]
    assert 'Pénalité de retard (art. 22 loi 89-462) : 9,00 €' in textes[BILAN]
    assert 'Majoration de retard informative : 9,00 €' in textes[BILAN + '/pdf']

@pytest.mark.parametrize('type_lot, regime', [
    ('Parking', 'Vide'), ('Cave', 'Vide'), ('Terrain', 'Vide'), ('Parking', 'Meublé'), ('Parking', ''), ('Bureaux', 'Vide'),
])
def test_un_lot_loue_seul_rend_le_depot_sans_majoration(db_test, app_test, type_lot, regime):
    """Documentation retirée de la version publique."""
    _dossier(db_test, type_lot, regime)
    textes = _sans_article_22(app_test)
    assert 'art. 22' not in textes[BILAN] and 'art. 22' not in textes[BILAN + '/pdf']

@pytest.mark.parametrize('type_lot, regime', [
    ('Local commercial', 'Commercial 3-6-9'), ('Appartement', 'Précaire'), ('Parking', 'Commercial 3-6-9')])
def test_bail_commercial_ou_precaire_sans_majoration(db_test, app_test, type_lot, regime):
    _dossier(db_test, type_lot, regime)
    assert COMMERCIAL in _sans_article_22(app_test)[BILAN]

def test_bail_mobilite_sans_majoration(db_test, app_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test, 'Appartement', 'Mobilité')
    _sans_article_22(app_test)

@pytest.mark.parametrize('regime_du_bail, majoree', [('Commercial 3-6-9', False), ('Vide', True)])
def test_le_bail_signe_decide_avant_la_fiche_du_bien(db_test, app_test, regime_du_bail, majoree):
    """Documentation retirée de la version publique."""
    _dossier(db_test, 'Appartement', 'Vide' if not majoree else 'Commercial 3-6-9')
    _executer(db_test, "INSERT INTO baux (id_locataire, version, statut, date_signature, date_debut, regime_location) "
                       "VALUES (?, 1, 'Actif', '2024-01-01', '2024-01-01', ?)", (ID, regime_du_bail))
    (_avec_majoration if majoree else _sans_article_22)(app_test)

@pytest.mark.parametrize('type_lot', ['Appartement', 'Maison', 'Studio'])
@pytest.mark.parametrize('regime', ['Vide', 'Meublé'])
def test_temoin_un_logement_garde_sa_majoration(db_test, app_test, type_lot, regime):
    _dossier(db_test, type_lot, regime)
    _avec_majoration(app_test)

@pytest.mark.parametrize('type_lot', ['Parking', 'Cave'])
@pytest.mark.parametrize('nom', [NOM, 'Mme FLORENT-FICTIVE  Odétte'], ids=['meme_nom', 'autre_ecriture'])
def test_un_garage_loue_avec_le_logement_suit_la_loi(db_test, app_test, type_lot, nom):
    """Documentation retirée de la version publique."""
    _dossier(db_test, type_lot)
    _logement(db_test, nom=nom)
    _avec_majoration(app_test)

@pytest.mark.parametrize('garage, logement', [
    ('Odette FLORENT', {'nom': 'Odette et Paul FLORENT'}), ('Odette FLORENT', {'nom': 'M. et Mme FLORENT'}),
    ('Odette et Paul FLORENT', {'nom': 'FLORENT Paul'}), ('Paul MARTEL', {'nom': 'Odette FLORENT', 'co_titulaire': 'Paul MARTEL'}),
], ids=['couple', 'monsieur_et_madame', 'garage_du_couple', 'co_titulaire'])
def test_un_couple_loue_le_logement_un_seul_nom_au_garage(db_test, app_test, garage, logement):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _executer(db_test, "UPDATE locataires SET identite_complete = ?", (garage,))
    _logement(db_test, **logement)
    _avec_majoration(app_test)

def test_un_garage_au_regime_vide_loue_avec_le_logement_suit_la_loi(db_test, app_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test, 'Parking', '')
    _logement(db_test)
    _avec_majoration(app_test)

@pytest.mark.parametrize('logement', [
    {'nom': 'Autre LOCATAIRE-FICTIF'}, {'nom': 'Paul FLORENT-FICTIVE'}, {'societe': 'soc_autre'}, {'type_lot': 'Local commercial', 'regime': 'Commercial 3-6-9'},
    {'type_lot': 'Cave'}, {'entree': '2020-01-01', 'sortie': '2023-06-30'}, {'entree': '2099-01-01'}, {'nom': ''},
], ids=['autre_personne', 'meme_famille', 'autre_bailleur', 'bail_commercial', 'autre_garage', 'parti_avant', 'entre_apres', 'sans_nom'])
def test_un_autre_bail_ne_rend_pas_le_garage_accessoire(db_test, app_test, logement):
    _dossier(db_test)
    _logement(db_test, **logement)
    _sans_article_22(app_test)

@pytest.mark.parametrize('garage', ['Odette FLORENT', 'Paul MARTEL', 'Lina ROSSI', 'Lina ROSSI et Odette FLORENT'])
def test_chaque_colocataire_peut_louer_le_garage(db_test, app_test, garage):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _executer(db_test, "UPDATE locataires SET identite_complete = ?", (garage,))
    _logement(db_test, nom='Odette FLORENT, Paul MARTEL et Lina ROSSI')
    _avec_majoration(app_test)

@pytest.mark.parametrize('sortie, majoree', [('2025-06-30', True), ('2023-06-30', False)], ids=['loues_ensemble', 'parti_avant_le_garage'])
def test_le_logement_a_change_de_locataire(db_test, app_test, sortie, majoree):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _logement(db_test, entree='2020-01-01', sortie=sortie)
    _executer(db_test, "INSERT INTO locataires (id_locataire, id_bien_affecte, identite_complete, statut_locataire, date_entree_bail, "
                       "date_expiration_bail, loyer_hc_bail, depot_garantie) VALUES ('loc_log2', 'bien_log', 'Autre LOCATAIRE-FICTIF', "
                       "'Actif', '2025-08-01', '2029-04-30', 60000, 60000)")
    (_avec_majoration if majoree else _sans_article_22)(app_test)

def test_noms_sans_rapport_la_page_du_depot_dit_quoi_faire(db_test, app_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _logement(db_test, nom='O. F.-FICTIVE')
    page = _net(_texte_html(app_test.get(f'/dg/{ID}').get_data(as_text=True)))
    assert SEUL + '. Loué avec un logement du même bailleur ? Écrivez le même nom de locataire sur les deux fiches.' in page
    _sans_article_22(app_test)
    _executer(db_test, "UPDATE locataires SET identite_complete = ? WHERE id_locataire = 'loc_log'", (NOM,))
    assert 'Loué avec un logement du même bailleur ?' not in _texte_html(app_test.get(f'/dg/{ID}').get_data(as_text=True))
    _avec_majoration(app_test)

def test_les_references_loue_seul_priment(db_test, app_test):
    """Documentation retirée de la version publique."""
    _dossier(db_test)
    _logement(db_test)
    _executer(db_test, "INSERT INTO clauses_indexation_garage (id_locataire, a_partir_du, indice, trimestre, base_annee, base_valeur, "
                       "jour_indexation, mois_indexation, loyer_base, forfait_base, forfait_revise, trimestre_ecrit, loue_seul, "
                       "dans_batiment, depart) VALUES (?, '2024-01-01', 'ICC', 'T1', 2023, '2077', 1, 1, 9000, 0, 0, 1, 1, 1, 'initial')",
              (ID,))
    _sans_article_22(app_test)

def _ecrans(client):
    """Documentation retirée de la version publique."""
    import app as flask_app_module
    from db.alertes import get_alertes_dg_delai
    vus, deconnecter = _capter_contextes(flask_app_module.app)
    try:
        page = client.get('/dg')
    finally:
        deconnecter()
    contexte = next(c for nom, c in vus if nom == 'dg_liste.html')
    return (next(l for l in contexte['locataires_dg'] if l['id_locataire'] == ID),
            [l['id_locataire'] for l in contexte['dg_urgents']],
            [a for a in get_alertes_dg_delai(jours_horizon=0) if a['id_locataire'] == ID],
            _net(_texte_html(page.get_data(as_text=True))),
            _net(_texte_html(client.get('/a-traiter').get_data(as_text=True))),
            _net(_texte_html(client.get(f'/locataires/{ID}/sortie').get_data(as_text=True))),
            client.get(f'/dg/{ID}').get_data(as_text=True))

@pytest.mark.parametrize('type_lot, regime, mention', [
    ('Parking', 'Vide', SEUL), ('Local commercial', 'Commercial 3-6-9', COMMERCIAL)])
def test_depot_non_rendu_aucune_date_limite_mais_le_rappel_reste(db_test, app_test, type_lot, regime, mention):
    """Documentation retirée de la version publique."""
    _dossier(db_test, type_lot, regime, statut='En cours')
    ligne, urgents, (alerte,), liste, a_faire, sortie, page = _ecrans(app_test)
    assert (ligne['date_limite'], ligne['jours_restants'], ligne['penalite'], ligne['nb_mois_retard']) == (None, None, 0, 0)
    assert urgents == [] and mention in liste and 'Dépassé de' not in liste and 'Délai non calculable' not in liste
    assert (alerte['date_limite'], alerte['depasse'], alerte['penalite'], alerte['montant_total_du']) == ('', False, 0, 9000)
    assert f'dépôt à rendre, clés remises le {CLES:%d/%m/%Y}. {mention}' in a_faire
    assert 'deadline dépassée' not in a_faire and 'Pénalité :' not in a_faire
    assert mention in sortie and 'Délai légal dépassé' not in sortie
    assert 'data-sans-delai="1"' in page and 'data-testid="hors-article-22"' in page and 'sinon 1 mois' not in page
    assert ('Écrivez le même nom de locataire' in page) is (type_lot == 'Parking')

def test_depot_entierement_garde_le_rappel_ne_dit_pas_a_rendre(db_test, app_test):
    _dossier(db_test, statut='En cours')
    _executer(db_test, "UPDATE restitutions_dg SET deductions = 9000, retenue_autres = 9000, montant_restitue = 0")
    a_faire = _net(_texte_html(app_test.get('/a-traiter').get_data(as_text=True)))
    assert f'dossier à terminer, clés remises le {CLES:%d/%m/%Y}.' in a_faire and 'dépôt à rendre' not in a_faire

def test_sans_date_des_cles_le_refus_ne_cite_pas_la_loi(db_test, app_test):
    _dossier(db_test, statut='En cours')
    page = _net(_texte_html(app_test.post(f'/dg/{ID}', data={'montant_dg': '90', 'statut': 'En cours'}).get_data(as_text=True)))
    assert 'La date de remise des clés est obligatoire.' in page and '89-462' not in page

def test_cles_pas_encore_rendues_aucun_rappel(db_test, app_test):
    from db.alertes import get_alertes_dg_delai
    _dossier(db_test, statut='En cours', cles=date.today() + timedelta(days=3))
    assert [a for a in get_alertes_dg_delai(jours_horizon=100000) if a['id_locataire'] == ID] == []

def test_temoin_un_logement_non_rendu_garde_date_limite_et_majoration(db_test, app_test):
    _dossier(db_test, 'Appartement', statut='En cours', cles=CLES - timedelta(days=10))
    ligne, urgents, (alerte,), liste, a_faire, sortie, page = _ecrans(app_test)
    limite = (CLES - timedelta(days=10) + relativedelta(months=1)).isoformat()
    assert (ligne['date_limite'], ligne['penalite'], ligne['nb_mois_retard']) == (limite, 1800, 2) and urgents == [ID]
    assert (alerte['date_limite'], alerte['depasse'], alerte['penalite']) == (limite, True, 1800)
    assert 'Dépassé de' in liste and 'deadline dépassée de' in a_faire and '18,00 €' in a_faire
    assert 'Majoration due : 18,00 €' in sortie
    assert 'data-sans-delai' not in page and 'hors-article-22' not in page and 'sinon 1 mois' in page
