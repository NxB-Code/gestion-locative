"""Documentation retirée de la version publique."""
import re
import smtplib
import sqlite3
from html import unescape

import pytest

SOC = 'SCI-G2'
BIEN = 'BIEN-G2'
BIEN2 = 'BIEN-G2B'
LOC = 'LOC-G2'
LOC2 = 'LOC-G2B'
LOYER = 123457
CHARGES = 29
TOTAL = LOYER + CHARGES

PHRASE_HABITATION = (
    "Rien n'a été envoyé : l'accord de ce locataire pour recevoir ses quittances par courriel n'est pas "
    "enregistré (loi du 6 juillet 1989, art. 21). Cochez « Consentement email » sur sa fiche, puis recommencez.")
PHRASE_AUTRE_BAIL = (
    "Rien n'a été envoyé : l'accord de ce locataire pour recevoir ses quittances par courriel n'est pas "
    "enregistré. Cochez « Consentement email » sur sa fiche, puis recommencez.")
PHRASE_SORTI = (
    "L'accord de ce locataire pour recevoir ses quittances par courriel n'est pas enregistré, et sa fiche ne "
    "se modifie plus depuis son départ. Vous pouvez lui remettre la quittance en main propre ou l'envoyer "
    "par courrier.")
PHRASE_NON_DEMANDEE = "Non envoyée : ce locataire n'a pas demandé de quittance."

class EspionSMTP:
    appels = []
    echec = None

    def __init__(self, *args, **kwargs):
        EspionSMTP.appels.append(args)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, *args):
        pass

    def sendmail(self, *args):
        if EspionSMTP.echec:
            raise EspionSMTP.echec

def _inserer_bien_et_locataire(c, id_bien, id_loc, nom, email, consentement, regime='Vide'):
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, regime_location, archive) VALUES (?, ?, '1 rue du Test', ?, ?, 40.0, "
              "'Loué', ?, 0)", (id_bien, SOC, LOYER, CHARGES, regime))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, "
              "loyer_hc_indexe, charges_actuelles, email_contact, consentement_email) "
              "VALUES (?, ?, ?, '2025-01-01', '', 'Actif', ?, ?, 0, ?, ?, ?, ?)",
              (id_loc, nom, id_bien, LOYER, CHARGES, LOYER, CHARGES, email, consentement))

@pytest.fixture
def client(app_test, db_test, monkeypatch):
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
              "VALUES (?, 'SCI G2 Test', 'IR', 0)", (SOC,))
    _inserer_bien_et_locataire(c, BIEN, LOC, 'P.H.', 'z.k@example.test', 1)
    for cle, valeur in (('annee_plancher_saisie', '2025'), ('smtp_host', 'smtp.example.test'),
                        ('smtp_port', '587'), ('smtp_user', 'bailleur@example.test'),
                        ('smtp_mdp', 'secret-de-test'), ('smtp_password', 'secret-de-test'),
                        ('smtp_tls', '1'), ('envoi_courriels_actif', '1')):
        c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) VALUES (?, ?, '')", (cle, valeur))
    c.commit()
    c.close()
    app_test.db_path = db_test
    EspionSMTP.appels = []
    EspionSMTP.echec = None
    monkeypatch.setattr(smtplib, 'SMTP', EspionSMTP)

    assert app_test.get('/quittances/envoyer-mois?mois=2026-01').status_code == 200
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def ecrire(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.execute(req, params)
    c.commit()
    c.close()

def flashes(client):
    with client.session_transaction() as s:
        return [(cat, m) for cat, m in s.pop('_flashes', [])]

def compact(html):
    sans = re.sub(r'<(script|style)\b.*?</\1>', ' ', html, flags=re.S)
    sans = re.sub(r'<[^>]+>', ' ', sans)
    return ' '.join(unescape(sans).split())

def lignes_communications(client):
    return sql(client, "SELECT * FROM communications")

def loyer_solde(client, id_tr, mois, loc=LOC, date_paiement='2026-01-05'):
    """Documentation retirée de la version publique."""
    rep = client.post('/flux/ajouter', data={
        'id_transaction': id_tr, 'mois_facturation': mois, 'id_locataire': loc,
        'loyer_hc_appele': f'{LOYER/100:.2f}', 'charges_appelees': f'{CHARGES/100:.2f}',
        'total_appele_display': f'{TOTAL/100:.2f}', 'total_encaisse_reel': '',
        'date_encaissement': '', 'type_document': 'Quittance', 'notes_paiement': ''})
    assert rep.status_code == 302, flashes(client)
    rep = client.post(f'/flux/{id_tr}/marquer_paye', data={'date_encaissement': date_paiement})
    assert rep.status_code == 302, flashes(client)
    flashes(client)

def loyer_partiel(client, id_tr, mois, montant=50029):
    rep = client.post('/flux/ajouter', data={
        'id_transaction': id_tr, 'mois_facturation': mois, 'id_locataire': LOC,
        'loyer_hc_appele': f'{LOYER/100:.2f}', 'charges_appelees': f'{CHARGES/100:.2f}',
        'total_appele_display': f'{TOTAL/100:.2f}', 'total_encaisse_reel': '',
        'date_encaissement': '', 'type_document': 'Quittance', 'notes_paiement': ''})
    assert rep.status_code == 302, flashes(client)
    from db.loyers import ajouter_paiement_detail
    ajouter_paiement_detail(id_tr, '2026-01-05', montant)

def regler_locataire(client, **champs):
    for colonne, valeur in champs.items():
        ecrire(client, f"UPDATE locataires SET {colonne} = ? WHERE id_locataire = ?", (valeur, LOC))

def regler_bien(client, **champs):
    for colonne, valeur in champs.items():
        ecrire(client, f"UPDATE biens SET {colonne} = ? WHERE id_bien = ?", (valeur, BIEN))

def photo_journal(client):
    """Documentation retirée de la version publique."""
    return sql(client, "SELECT * FROM journal_audit ORDER BY id_action")

def aucun_envoi(client, journal_avant):
    """Documentation retirée de la version publique."""
    assert EspionSMTP.appels == []
    assert lignes_communications(client) == []
    assert photo_journal(client) == journal_avant

@pytest.mark.parametrize('regime, phrase, mentionne_la_loi', [
    ('Vide', PHRASE_HABITATION, True),
    ('Meublé', PHRASE_HABITATION, True),
    ('Mobilité', PHRASE_HABITATION, True),
    ('Commercial 3-6-9', PHRASE_AUTRE_BAIL, False),
    ('Précaire', PHRASE_AUTRE_BAIL, False),
])
def test_unitaire_sans_accord_refuse_sans_rien_envoyer(client, regime, phrase, mentionne_la_loi):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    regler_bien(client, regime_location=regime)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/FX-A/envoyer').get_data(as_text=True))
    assert phrase in page, page[-900:]
    assert ('loi du 6 juillet 1989' in page) is mentionne_la_loi
    aucun_envoi(client, avant)

@pytest.mark.parametrize('type_lot', ['Parking', 'Cave', 'Terrain'])
def test_unitaire_lot_qui_n_est_pas_un_logement_loue_vide_phrase_sans_la_loi(client, type_lot):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    regler_bien(client, regime_location='Vide', type_lot=type_lot)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/FX-A/envoyer').get_data(as_text=True))
    assert PHRASE_AUTRE_BAIL in page, page[-900:]
    assert 'loi du 6 juillet 1989' not in page
    aucun_envoi(client, avant)

def test_unitaire_appartement_en_bail_mobilite_phrase_avec_la_loi(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    regler_bien(client, regime_location='Mobilité', type_lot='Appartement')
    avant = photo_journal(client)
    page = compact(client.post('/quittances/FX-A/envoyer').get_data(as_text=True))
    assert PHRASE_HABITATION in page, page[-900:]
    aucun_envoi(client, avant)

def test_unitaire_refus_apercu_bouton_desactive_et_phrase(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    avant = photo_journal(client)
    html = client.get('/quittances/FX-A/envoyer').get_data(as_text=True)
    assert PHRASE_HABITATION in compact(html)
    bouton = re.search(r'<button type="submit" class="btn btn-primary"([^>]*)>', html)
    assert bouton and 'disabled' in bouton.group(1), html[-1500:]
    aucun_envoi(client, avant)

def test_unitaire_refus_avec_lien_vers_la_fiche_du_locataire(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    html = client.get('/quittances/FX-A/envoyer').get_data(as_text=True)
    assert re.search(r'<a href="/locataires/' + LOC + r'/modifier[^"]*"[^>]*>Ouvrir la fiche du locataire', html), html[-2500:]

def test_unitaire_avec_accord_part(client):
    loyer_solde(client, 'FX-A', '2026-01')
    rep = client.post('/quittances/FX-A/envoyer')
    assert rep.status_code == 302
    assert len(EspionSMTP.appels) == 1
    assert [c['id_flux'] for c in lignes_communications(client)] == ['FX-A']

def test_unitaire_sorti_sans_accord_phrase_du_sorti_sans_lien_vers_la_fiche(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0, statut_locataire='Sorti')
    avant = photo_journal(client)
    html = client.post('/quittances/FX-A/envoyer').get_data(as_text=True)
    page = compact(html)
    assert PHRASE_SORTI in page, page[-900:]
    assert "Consentement email" not in page
    assert '/locataires/' + LOC not in html
    aucun_envoi(client, avant)

def test_unitaire_sorti_avec_accord_coche_avant_le_depart_part(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=1, statut_locataire='Sorti')
    assert client.post('/quittances/FX-A/envoyer').status_code == 302
    assert len(EspionSMTP.appels) == 1

def test_unitaire_recu_partiel_avec_accord_part_a_la_main(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    assert client.post('/quittances/FX-P/envoyer').status_code == 302
    assert len(EspionSMTP.appels) == 1
    assert 'paiement partiel' in lignes_communications(client)[0]['objet']

def test_unitaire_recu_partiel_sans_accord_refuse(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    regler_locataire(client, consentement_email=0)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/FX-P/envoyer').get_data(as_text=True))
    assert PHRASE_HABITATION in page
    aucun_envoi(client, avant)

def test_unitaire_echec_affiche_la_vraie_raison(client):
    loyer_solde(client, 'FX-A', '2026-01')
    EspionSMTP.echec = smtplib.SMTPRecipientsRefused({'z.k@example.test': (550, b'refus')})
    assert client.post('/quittances/FX-A/envoyer').status_code == 302
    messages = ' | '.join(m for cat, m in flashes(client) if cat == 'danger')
    assert 'Adresse refusée par le serveur : z.k@example.test' in messages, messages
    assert 'Vérifiez les paramètres SMTP' not in messages

def test_unitaire_formulaire_rejoue_depuis_le_html_rendu_csrf_actif(client, monkeypatch):
    loyer_solde(client, 'FX-A', '2026-01')
    monkeypatch.setitem(client.application.config, 'WTF_CSRF_ENABLED', True)
    html = client.get('/quittances/FX-A/envoyer').get_data(as_text=True)
    formulaire = next(f for f in re.findall(r'<form method="post".*?</form>', html, flags=re.S)
                      if 'name="geste" value="envoyer"' in f)
    champs = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', formulaire))
    assert champs.get('csrf_token')
    assert client.post('/quittances/FX-A/envoyer', data=champs).status_code == 302
    assert len(EspionSMTP.appels) == 1

def _deuxieme_locataire(client, consentement):
    c = sqlite3.connect(client.db_path)
    _inserer_bien_et_locataire(c, BIEN2, LOC2, "D'A.", 'da@example.test', consentement)
    c.commit()
    c.close()

def test_groupe_compte_rendu_par_locataire_parti_et_pas_parti(client):
    _deuxieme_locataire(client, 0)

    loyer_solde(client, 'FX-B', '2026-01', loc=LOC, date_paiement='2026-01-05')
    loyer_solde(client, 'FX-A', '2026-01', loc=LOC2, date_paiement='2026-01-20')
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A', 'FX-B']},
                               follow_redirects=True).get_data(as_text=True))
    assert re.search(r"P\.H\. z\.k@example\.test Envoyé", page), page[-1500:]
    assert re.search(r"D'A\. da@example\.test Erreur .*" + re.escape(PHRASE_HABITATION), page), page[-1500:]
    assert len(EspionSMTP.appels) == 1
    assert [c['id_flux'] for c in lignes_communications(client)] == ['FX-B']

def test_groupe_commercial_sans_accord_phrase_sans_la_loi(client):
    _deuxieme_locataire(client, 0)
    ecrire(client, "UPDATE biens SET regime_location = 'Commercial 3-6-9' WHERE id_bien = ?", (BIEN2,))
    loyer_solde(client, 'FX-A', '2026-01', loc=LOC2)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert PHRASE_AUTRE_BAIL in page and 'loi du 6 juillet 1989' not in page
    aucun_envoi(client, avant)

def test_groupe_habitation_sans_accord_refuse(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert PHRASE_HABITATION in page
    aucun_envoi(client, avant)

def test_groupe_recu_de_paiement_partiel_desactivee_avec_accord_propose_et_envoye(client):
    """Documentation retirée de la version publique."""
    loyer_partiel(client, 'FX-P', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée', consentement_email=1)
    from database import get_transaction
    from db.loyers import get_document_paiement_flux
    libelle = get_document_paiement_flux(get_transaction('FX-P'))['libelle']
    assert libelle in compact(client.get('/quittances/envoyer-mois?mois=2026-01').get_data(as_text=True))
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-01', 'ids': ['FX-P']},
                               follow_redirects=True).get_data(as_text=True))
    assert PHRASE_NON_DEMANDEE not in page
    assert len(EspionSMTP.appels) == 1
    assert [c['id_flux'] for c in lignes_communications(client)] == ['FX-P']

def test_groupe_identifiant_poste_hors_des_loyers_proposes_desactivee_refuse(client):
    """Documentation retirée de la version publique."""
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, periodicite_quittance='Désactivée', consentement_email=1)
    avant = photo_journal(client)
    page = compact(client.post('/quittances/envoyer-mois', data={'mois': '2026-02', 'ids': ['FX-A']},
                               follow_redirects=True).get_data(as_text=True))
    assert PHRASE_NON_DEMANDEE in page, page[-1500:]
    aucun_envoi(client, avant)

@pytest.mark.parametrize('regime, phrase', [('Vide', PHRASE_HABITATION), ('Commercial 3-6-9', PHRASE_AUTRE_BAIL)])
def test_automatique_sans_accord_refuse(client, regime, phrase):
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    regler_bien(client, regime_location=regime)
    avant = photo_journal(client)
    assert envoyer_quittance_email('FX-A', force=False) == {'ok': False, 'erreur': phrase}
    aucun_envoi(client, avant)

def test_automatique_avec_accord_part(client):
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    assert envoyer_quittance_email('FX-A', force=False)['ok'] is True
    assert len(EspionSMTP.appels) == 1

def test_automatique_sorti_sans_accord_phrase_du_sorti(client):
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0, statut_locataire='Sorti')
    avant = photo_journal(client)
    assert envoyer_quittance_email('FX-A', force=False) == {'ok': False, 'erreur': PHRASE_SORTI}
    aucun_envoi(client, avant)

def test_automatique_n_envoie_jamais_un_recu_de_paiement_partiel(client):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email
    loyer_partiel(client, 'FX-P', '2026-01')
    avant = photo_journal(client)
    res = envoyer_quittance_email('FX-P', force=False)
    assert res['ok'] is False and res['erreur'].startswith('Statut de paiement non soldé')
    aucun_envoi(client, avant)

@pytest.mark.parametrize('force', [True, False])
def test_adresse_manquante_refuse_sans_rien_envoyer(client, force):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, email_contact='')
    avant = photo_journal(client)
    res = envoyer_quittance_email('FX-A', force=force)
    assert res['ok'] is False and res['erreur'] == 'Email manquant pour ce locataire'
    aucun_envoi(client, avant)

def test_envoi_manuel_direct_sans_accord_refuse_aussi(client):
    """Documentation retirée de la version publique."""
    from helpers import envoyer_quittance_email
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    avant = photo_journal(client)
    res = envoyer_quittance_email('FX-A', force=True)
    assert res['ok'] is False and res['erreur'] == PHRASE_HABITATION
    aucun_envoi(client, avant)
