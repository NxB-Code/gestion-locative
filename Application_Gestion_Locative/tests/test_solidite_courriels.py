"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date, timedelta

import pytest
from bs4 import BeautifulSoup, Comment
from dateutil.relativedelta import relativedelta

from tests.test_mission_r04_garde_fous_actes_engageants import _seed_bien, _seed_locataire, _seed_societe

COMPTE = 'loc_sol'

def _sql(db, requete, params=()):
    conn = sqlite3.connect(db)
    try:
        lignes = conn.execute(requete, params).fetchall()
        conn.commit()
        return lignes
    finally:
        conn.close()

@pytest.fixture
def monde(app_test, db_test):
    conn = sqlite3.connect(db_test)
    _seed_societe(conn, 'soc_sol', 'SCI Fictive', 'IR')
    _seed_bien(conn, 'bien_sol', 'soc_sol')
    _seed_locataire(conn, COMPTE, 'bien_sol')
    fin = date.today() + timedelta(days=30)
    conn.execute("UPDATE locataires SET date_entree_bail = ?, date_expiration_bail = ? WHERE id_locataire = ?",
                 ((fin - relativedelta(years=3)).isoformat(), fin.isoformat(), COMPTE))
    passe = (date.today().replace(day=1) - timedelta(days=40)).strftime('%Y-%m')
    avant = (date.today().replace(day=1) - timedelta(days=70)).strftime('%Y-%m')
    for ident, mois, encaisse, statut in (('FLX-SOL-DU', passe, 0, 'Impayé'), ('FLX-SOL-OK', avant, 76000, 'Soldé')):
        conn.execute("INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, "
                     "charges_appelees, total_appele, report_mois_precedent, total_encaisse_reel, statut_paiement, "
                     "archive) VALUES (?, ?, ?, 70000, 6000, 76000, 0, ?, ?, 0)", (ident, mois, COMPTE, encaisse, statut))
    conn.commit()
    conn.close()
    return app_test, db_test

def _activer():
    from database import set_parametre
    set_parametre('envoi_courriels_actif', '1')

def _page(client, adresse):
    reponse = client.get(adresse)
    assert reponse.status_code == 200, (adresse, reponse.status_code)
    return BeautifulSoup(reponse.get_data(as_text=True), 'html.parser').select_one('#contenu-principal')

def _texte(element):
    return ' '.join(element.get_text(' ').split()).replace('’', "'")

def _envoi_du_formulaire(form):
    """Documentation retirée de la version publique."""
    donnees = {}
    for champ in form.select('input[name], select[name], textarea[name]'):
        if champ.has_attr('disabled'):
            continue
        nom = champ['name']
        if champ.name == 'select':
            choix = champ.select_one('option[selected]') or champ.select_one('option')
            donnees[nom] = choix.get('value', choix.get_text()) if choix else ''
        elif champ.name == 'textarea':
            donnees[nom] = champ.get_text()
        elif champ.get('type') in ('checkbox', 'radio'):
            if champ.has_attr('checked'):
                donnees[nom] = champ.get('value', 'on')
        elif champ.get('type') not in ('submit', 'button', 'file', 'image', 'reset'):
            donnees[nom] = champ.get('value', '')
    return donnees

def test_le_bouton_des_alertes_ne_s_offre_que_si_l_envoi_est_actif(monde):
    client, _ = monde
    assert not _page(client, '/a-traiter').select('[aria-label="Désactiver les alertes"]')
    _activer()
    assert _page(client, '/a-traiter').select('[aria-label="Désactiver les alertes"]')

@pytest.mark.parametrize('enregistre', [1, 0])
def test_la_fiche_enregistree_telle_quelle_garde_le_reglage_masque(monde, enregistre):
    client, db = monde
    _sql(db, "UPDATE locataires SET desactiver_alerte_email = ? WHERE id_locataire = ?", (enregistre, COMPTE))
    form = _page(client, f'/locataires/{COMPTE}/modifier').select_one('#formLocataireEdit')
    assert not form.select('input[type="checkbox"][name="desactiver_alerte_email"]')
    assert 'Désactiver alertes email' not in _texte(form)
    envoi = _envoi_du_formulaire(form)
    assert envoi['notes'] == ''
    envoi['notes'] = 'Fiche enregistrée'
    reponse = client.post(f'/locataires/{COMPTE}/modifier', data=envoi)
    assert reponse.status_code == 302, _texte(BeautifulSoup(reponse.get_data(as_text=True), 'html.parser'))[:600]
    assert _sql(db, "SELECT notes, desactiver_alerte_email FROM locataires WHERE id_locataire = ?",
                (COMPTE,)) == [('Fiche enregistrée', enregistre)]

def test_envoi_actif_la_case_de_la_fiche_reste(monde):
    client, _ = monde
    _activer()
    form = _page(client, f'/locataires/{COMPTE}/modifier').select_one('#formLocataireEdit')
    assert form.select('input[type="checkbox"][name="desactiver_alerte_email"]')

def test_la_section_courriers_ne_demande_plus_rien_quand_l_envoi_est_coupe(monde):
    client, _ = monde
    page = _page(client, '/espace/reglages?section=courriers')
    assert 'Le logiciel n\'envoie aucun courriel' in _texte(page)
    assert not page.select('.eo-reglages section input, .eo-reglages section button, .eo-reglages section form')
    assert 'Automatique' in _texte(_page(client, '/espace/reglages?section=imports'))
    _activer()
    assert _page(client, '/espace/reglages?section=courriers').select('input[name="smtp_host"]')

ECRANS_ENVOI = ('/relances', '/quittances/FLX-SOL-OK/envoyer', '/quittances/envoyer-mois', '/avis/envoyer-mois')

def _liens_vers_les_parametres(page):
    return [a for a in page.select('a[href]') if a['href'].split('?')[0] == '/parametres']

@pytest.mark.parametrize('adresse', ECRANS_ENVOI)
def test_les_ecrans_d_envoi_ne_renvoient_plus_vers_la_messagerie(monde, adresse):
    client, _ = monde
    page = _page(client, adresse)
    assert not _liens_vers_les_parametres(page)
    assert 'Configurez vos' not in _texte(page) and 'SMTP' not in _texte(page)
    assert 'envoyez-' in _texte(page)
    _activer()
    assert _liens_vers_les_parametres(_page(client, adresse))

def _boutons_d_envoi(client):
    avis = client.get(f"/avis/{COMPTE}?mois={date.today().strftime('%Y-%m')}")
    assert avis.status_code == 200
    quittances = _page(client, '/quittances')
    assert '/quittances/FLX-SOL-MOIS/envoyer' in str(quittances)
    assert 'Les locataires ne sont jamais pré-cochés' in _texte(quittances)
    return [f'/avis/{COMPTE}/email' in avis.get_data(as_text=True), 'Générer et envoyer la sélection' in _texte(quittances),
            'Envoyer une sélection' in _texte(quittances), bool(quittances.select('[title="Envoyer par email"]'))]

def _payer_le_mois_en_cours(db):
    _sql(db, "INSERT INTO flux_financiers (id_transaction, mois_facturation, id_locataire, loyer_hc_appele, charges_appelees, "
             "total_appele, report_mois_precedent, total_encaisse_reel, statut_paiement, archive) "
             "VALUES ('FLX-SOL-MOIS', ?, ?, 70000, 6000, 76000, 0, 152000, 'Soldé', 0)",
         (date.today().strftime('%Y-%m'), COMPTE))

def test_aucun_bouton_n_envoie_quand_l_envoi_est_coupe(monde):
    client, db = monde
    _payer_le_mois_en_cours(db)
    assert _boutons_d_envoi(client) == [False] * 4
    _activer()
    assert _boutons_d_envoi(client) == [True] * 4

def test_le_bouton_email_d_une_relance_ne_s_offre_que_si_l_envoi_est_actif(monde):
    client, _ = monde
    selecteur = f'form[action*="/relances/{COMPTE}/email"]'
    assert not _page(client, '/relances').select(selecteur)
    _activer()
    assert _page(client, '/relances').select(selecteur)

REGLAGES = {'smtp_host': 'smtp.fictif.invalid', 'smtp_port': '2525', 'smtp_user': 'envoi@fictif.invalid',
            'smtp_from': 'bailleur@fictif.invalid', 'smtp_mdp': 'mdp-factice', 'alertes_bail_actif': '1',
            'alertes_bail_dest': 'alerte@fictif.invalid', 'alertes_bail_jours': '45'}

def test_l_ecran_de_reglages_coupe_ne_montre_que_l_affichage_et_ne_change_aucun_reglage(monde):
    client, db = monde
    from database import set_parametre
    for cle, valeur in REGLAGES.items():
        set_parametre(cle, valeur)
    page = _page(client, '/parametres')
    for cle in REGLAGES:
        assert not page.select(f'[name="{cle}"]'), cle
    assert page.select('[data-testid="envoi-courriels-desactive"]')
    assert page.select('[name="niveau_affichage"]') and page.select('[name="densite_carte"]')
    form = page.select_one('form[data-carte-formulaire="parametres-smtp"]')
    assert client.post('/parametres', data=_envoi_du_formulaire(form)).status_code == 302
    valeurs = dict(_sql(db, "SELECT cle, valeur FROM parametres"))
    assert {cle: valeurs.get(cle) for cle in REGLAGES} == REGLAGES
    _activer()
    page = _page(client, '/parametres')
    assert page.select('[name="smtp_host"]') and page.select('[name="alertes_bail_actif"]')

def test_le_menu_des_reglages_et_les_automatisations_ne_promettent_plus_rien(monde):
    client, _ = monde
    hub = _texte(_page(client, '/parametres/hub'))
    assert 'Configuration SMTP' not in hub and 'Modèles d\'email' not in hub
    assert 'Affichage de l\'application' in hub
    auto = _page(client, '/parametres/automatisation')
    assert not auto.select('input[value="quittance_email"]')
    assert auto.select('input[value="preparation_revision"]')
    assert 'Rien n\'est envoyé' in _texte(auto)
    _activer()
    hub = _texte(_page(client, '/parametres/hub'))
    assert 'Configuration SMTP' in hub and 'Modèles d\'email' in hub
    assert _page(client, '/parametres/automatisation').select('input[value="quittance_email"]')

def test_les_modeles_disent_en_tete_que_rien_n_est_envoye(monde):
    client, db = monde
    liste = _page(client, '/parametres/emails')
    identifiant = _sql(db, "SELECT id_modele FROM modeles_email ORDER BY id_modele LIMIT 1")[0][0]
    for page in (liste, _page(client, f'/parametres/emails/{identifiant}')):
        bandeau = page.select_one('[data-testid="envoi-courriels-desactive"]')
        assert bandeau and 'Le logiciel n\'envoie aucun courriel' in _texte(bandeau)
    _activer()
    assert not _page(client, '/parametres/emails').select('[data-testid="envoi-courriels-desactive"]')

MARQUES = ('SMTP', 'Configurer les paramètres email', 'Désactiver les alertes', 'Désactiver alertes email',
           'value="quittance_email"', f'/relances/{COMPTE}/email', "Envoyer l'email", 'Envoyer les documents sélectionnés',
           'Envoyer les avis sélectionnés')

def _marques_vues(client, adresses):
    vues = {}
    for adresse in adresses:
        page = _page(client, adresse)
        for commentaire in page.find_all(string=lambda texte: isinstance(texte, Comment)):
            commentaire.extract()
        contenu = str(page).replace('’', "'")
        vues[adresse] = {marque for marque in MARQUES if marque in contenu}
    return vues

def test_aucun_ecran_du_lot_ne_parle_de_la_messagerie_quand_l_envoi_est_coupe(monde):
    from database import set_parametre
    client, db = monde
    ecrans = ECRANS_ENVOI + ('/a-traiter', f'/locataires/{COMPTE}/modifier', '/espace/reglages?section=courriers',
                             '/parametres', '/parametres/hub', '/parametres/automatisation')
    identifiant = _sql(db, "SELECT id_modele FROM modeles_email ORDER BY id_modele LIMIT 1")[0][0]
    modeles = ('/parametres/emails', f'/parametres/emails/{identifiant}')
    vues = {adresse: set() for adresse in ecrans}
    situations = (('un loyer dû, messagerie non réglée', lambda: None),
                  ('un loyer dû, messagerie réglée', lambda: [set_parametre(*reglage) for reglage in REGLAGES.items()]),
                  ('le mois en cours payé, messagerie réglée', lambda: _payer_le_mois_en_cours(db)))
    for situation, preparer in situations:
        preparer()
        set_parametre('envoi_courriels_actif', '0')
        assert _marques_vues(client, ecrans + modeles) == {adresse: set() for adresse in ecrans + modeles}, situation
        _activer()
        for adresse, marques in _marques_vues(client, ecrans).items():
            vues[adresse] |= marques

    assert [adresse for adresse, marques in vues.items() if not marques] == []
    assert set().union(*vues.values()) == set(MARQUES)
