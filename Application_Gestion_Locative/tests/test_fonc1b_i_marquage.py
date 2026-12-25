"""Documentation retirée de la version publique."""
import re
import smtplib
import sqlite3
from datetime import date, timedelta

import pytest

from tests.test_fonc1b_i_g2_accord import (  # noqa: F401  (fixture `client` et aides communes)
    EspionSMTP, client, compact, ecrire, flashes, lignes_communications, loyer_partiel, loyer_solde, regler_bien,
    regler_locataire, sql, PHRASE_AUTRE_BAIL, PHRASE_HABITATION, PHRASE_SORTI, LOC, LOYER, CHARGES, TOTAL,
)

MSG_SANS_ACCORD = ("Rien n'a été enregistré : l'accord de ce locataire pour recevoir ses quittances par courriel "
                   "n'est pas enregistré. Cochez « Consentement email » sur sa fiche, ou choisissez « par courrier "
                   "ou en main propre ».")
MSG_FUTUR = "Rien n'a été enregistré : la date d'envoi ne peut pas être dans le futur. Choisissez aujourd'hui ou une date passée."
MSG_ILLISIBLE = "Rien n'a été enregistré : la date d'envoi n'est pas valide. Choisissez-la dans le calendrier."
MSG_MODE = "Rien n'a été enregistré : indiquez comment vous avez remis la quittance."
MSG_DEJA = "Rien n'a été enregistré : cette quittance est déjà marquée comme envoyée."
MSG_PERIME = ("Rien n'a été modifié : cette quittance a changé depuis l'ouverture de la page. "
              "Rechargez la page, puis recommencez.")
MSG_ANNULE = "Le marquage de cette quittance a été annulé."
MODE_COURRIER = 'par courrier ou en main propre'

def msg_avant_paiement(iso):
    return ("Rien n'a été enregistré : la date d'envoi est antérieure au dernier paiement de ce loyer "
            f"(le {iso[8:10]}/{iso[5:7]}/{iso[0:4]}). Choisissez cette date ou une date plus récente.")

def msg_fait(iso):
    return f"Quittance marquée comme envoyée le {iso[8:10]}/{iso[5:7]}/{iso[0:4]}."

def aujourdhui():
    return date.today().isoformat()

def iso(jour):
    return jour.isoformat()

def page(client, id_tr):
    return client.get(f'/quittances/{id_tr}/envoyer').get_data(as_text=True)

def champs_du_geste(html, geste):
    """Documentation retirée de la version publique."""
    for form in re.findall(r'<form method="post".*?</form>', html, flags=re.S):
        if f'name="geste" value="{geste}"' in form:
            return dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', form))
    return None

def jouer(client, id_tr, geste, html=None, **modifs):
    """Documentation retirée de la version publique."""
    html = page(client, id_tr) if html is None else html
    champs = champs_du_geste(html, geste)
    assert champs is not None, f"aucun formulaire « {geste} » dans la page"
    for cle, valeur in modifs.items():
        if valeur is None:
            champs.pop(cle, None)
        else:
            champs[cle] = valeur
    rep = client.post(f'/quittances/{id_tr}/envoyer', data=champs)
    if rep.status_code == 302:
        return 302, ' | '.join(m for _, m in flashes(client))
    return rep.status_code, compact(rep.get_data(as_text=True))

def marquer(client, id_tr, date_envoi=None, mode='courrier', html=None):
    return jouer(client, id_tr, 'marquer_envoyee', html=html,
                 date_envoi=aujourdhui() if date_envoi is None else date_envoi, mode_envoi=mode)

def empreinte(client, journal=True):
    """Documentation retirée de la version publique."""
    exclues = ('sqlite_sequence',) if journal else ('sqlite_sequence', 'journal_audit')
    c = sqlite3.connect(client.db_path)
    try:
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                  if r[0] not in exclues]
        return {t: sorted(map(repr, c.execute(f'SELECT * FROM "{t}"').fetchall())) for t in tables}
    finally:
        c.close()

def journal(client):
    return sql(client, "SELECT * FROM journal_audit WHERE entite_type = 'flux' ORDER BY id_action")

def marques(client, id_tr):
    return sql(client, "SELECT * FROM communications WHERE id_flux = ? AND type_communication = 'Quittance'",
               (id_tr,))

def test_marquer_puis_annuler_laisse_la_base_identique_hors_journal(client):
    loyer_solde(client, 'FX-A', '2026-01')
    page(client, 'FX-A')
    avant = empreinte(client, journal=False)
    statut, texte = marquer(client, 'FX-A')
    assert statut == 302 and msg_fait(aujourdhui()) in texte
    assert len(marques(client, 'FX-A')) == 1
    statut, texte = jouer(client, 'FX-A', 'annuler_marquage')
    assert statut == 302 and MSG_ANNULE in texte
    assert empreinte(client, journal=False) == avant
    assert [j['type_action'] for j in journal(client) if j['type_action'].endswith('_envoi')] == [
        'marquage_envoi', 'annulation_marquage_envoi']

def test_la_ligne_ecrite_dit_que_c_est_le_bailleur_a_la_main_et_le_mode(client):
    loyer_solde(client, 'FX-A', '2026-01')
    marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courrier')
    ligne = marques(client, 'FX-A')[0]
    assert ligne['id_locataire'] == LOC and ligne['date_communication'] == '2026-02-03'
    assert ligne['envoye_par'] == "Le bailleur lui-même" and ligne['contenu'] == MODE_COURRIER
    assert ligne['type_communication'] == 'Quittance' and ligne['destinataire'] == ''

def test_la_confirmation_du_bouton_dit_que_le_bailleur_a_remis_la_quittance(client):
    loyer_solde(client, 'FX-A', '2026-01')
    html = page(client, 'FX-A')
    assert 'confirm("Vous déclarez avoir remis vous-même cette quittance au locataire le " + ' in html
    assert "avoir envoyé vous-même" not in html

@pytest.mark.parametrize('mode, libelle', [('courrier', MODE_COURRIER), ('courriel', 'par courriel')])
def test_le_mode_choisi_s_affiche_avec_le_bouton_annuler(client, mode, libelle):
    loyer_solde(client, 'FX-A', '2026-01')
    assert marquer(client, 'FX-A', date_envoi='2026-02-03', mode=mode)[0] == 302
    html = page(client, 'FX-A')
    assert f"Envoyée par vous, {libelle}, le 03/02/2026" in compact(html)
    assert champs_du_geste(html, 'annuler_marquage') is not None
    assert champs_du_geste(html, 'marquer_envoyee') is None
    assert re.search(r'>\s*Annuler\s*</button>', html)

def test_marquer_n_appelle_jamais_smtplib_meme_par_courriel(client):
    loyer_solde(client, 'FX-A', '2026-01')
    assert marquer(client, 'FX-A', mode='courriel')[0] == 302
    assert EspionSMTP.appels == []
    assert [c['type_communication'] for c in lignes_communications(client)] == ['Quittance']

def test_l_annulation_ecrit_la_trace_attendue_au_journal(client):
    loyer_solde(client, 'FX-A', '2026-01')
    marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courrier')
    jouer(client, 'FX-A', 'annuler_marquage')
    trace = [j for j in journal(client) if j['type_action'] == 'annulation_marquage_envoi'][0]
    assert trace['entite_id'] == 'FX-A' and '2026-01' in trace['description']
    assert trace['detail_avant'] == f"2026-02-03 | {MODE_COURRIER}"
    assert trace['detail_apres'] == 'aucun marquage'

def test_deux_loyers_seul_le_loyer_marque_est_marque(client):

    loyer_solde(client, 'FX-B', '2026-01')
    loyer_solde(client, 'FX-A', '2026-02')
    marquer(client, 'FX-A', date_envoi='2026-03-02')
    assert 'Envoyée par vous' in page(client, 'FX-A')
    assert 'Envoyée par vous' not in page(client, 'FX-B')
    assert marques(client, 'FX-B') == []

def test_une_communication_de_type_quittance_saisie_a_la_main_n_est_pas_un_marquage(client):
    loyer_solde(client, 'FX-A', '2026-01')
    ecrire(client, "INSERT INTO communications (id_locataire, date_communication, type_communication, objet, "
                   "contenu, envoye_par, id_flux) VALUES (?, '2026-02-03', 'Quittance', 'note', 'x', 'moi', 'FX-A')",
           (LOC,))
    html = page(client, 'FX-A')
    assert 'Envoyée par vous' not in html and champs_du_geste(html, 'marquer_envoyee') is not None

def test_cycle_complet_rejoue_depuis_le_html_rendu_csrf_actif(client, monkeypatch):
    loyer_solde(client, 'FX-A', '2026-01')
    monkeypatch.setitem(client.application.config, 'WTF_CSRF_ENABLED', True)
    html = page(client, 'FX-A')
    champs = champs_du_geste(html, 'marquer_envoyee')
    assert champs.get('csrf_token')
    sans_jeton = {k: v for k, v in champs.items() if k != 'csrf_token'}
    sans_jeton.update(date_envoi=aujourdhui(), mode_envoi='courrier')
    assert client.post('/quittances/FX-A/envoyer', data=sans_jeton).status_code == 400
    assert marques(client, 'FX-A') == []
    champs.update(date_envoi=aujourdhui(), mode_envoi='courrier')
    assert client.post('/quittances/FX-A/envoyer', data=champs).status_code == 302
    assert len(marques(client, 'FX-A')) == 1
    annul = champs_du_geste(page(client, 'FX-A'), 'annuler_marquage')
    assert client.post('/quittances/FX-A/envoyer', data=annul).status_code == 302
    assert marques(client, 'FX-A') == []

@pytest.mark.parametrize('regime', ['Vide', 'Commercial 3-6-9'])
def test_par_courriel_sans_accord_refuse_avec_la_phrase_du_marquage(client, regime):
    """Documentation retirée de la version publique."""
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    regler_bien(client, regime_location=regime)
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', mode='courriel')
    assert statut == 200 and MSG_SANS_ACCORD in texte
    assert empreinte(client) == avant and EspionSMTP.appels == []

def test_par_courriel_locataire_sorti_sans_accord_phrase_du_sorti(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0, statut_locataire='Sorti')
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', mode='courriel')
    assert statut == 200 and PHRASE_SORTI in texte
    assert empreinte(client) == avant and marques(client, 'FX-A') == []

def test_par_courrier_sans_accord_passe(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=0)
    assert marquer(client, 'FX-A', mode='courrier')[0] == 302
    assert len(marques(client, 'FX-A')) == 1

def test_par_courriel_locataire_sorti_avec_accord_coche_avant_le_depart_passe(client):
    loyer_solde(client, 'FX-A', '2026-01')
    regler_locataire(client, consentement_email=1, statut_locataire='Sorti')
    assert marquer(client, 'FX-A', mode='courriel')[0] == 302

@pytest.mark.parametrize('mode', ['', 'sms', None])
def test_mode_manquant_ou_inconnu_refuse_sans_ecriture(client, mode):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'marquer_envoyee', date_envoi=aujourdhui(), mode_envoi=mode)
    assert statut == 200 and MSG_MODE in texte
    assert empreinte(client) == avant

@pytest.mark.parametrize('saisie', ['', '   ', 'pas-une-date', '05/01/2026', '2026-1-5', '2026-13-45', '2026-02-30',
                                    ' 2026-01-05', '2026-01-05 ', '٢٠٢٦-٠١-٠٥', '2026-01-05\n', '20260105',
                                    '2026-01-05T10:00'])
def test_date_illisible_refusee_sans_ecriture(client, saisie):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', date_envoi=saisie)
    assert statut == 200 and MSG_ILLISIBLE in texte
    assert empreinte(client) == avant

def test_date_absente_refusee(client):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'marquer_envoyee', date_envoi=None, mode_envoi='courrier')
    assert statut == 200 and MSG_ILLISIBLE in texte
    assert empreinte(client) == avant

def test_date_demain_refusee_aujourd_hui_acceptee(client):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    demain = iso(date.today() + timedelta(days=1))
    statut, texte = marquer(client, 'FX-A', date_envoi=demain)
    assert statut == 200 and MSG_FUTUR in texte and empreinte(client) == avant
    statut, texte = marquer(client, 'FX-A', date_envoi=aujourdhui())
    assert statut == 302 and msg_fait(aujourdhui()) in texte

def test_date_future_refusee_en_decembre_comme_en_janvier_horloge_figee(client, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.flux as module_flux
    from db import journal_clotures as jc

    monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda: '2025-12-15')
    loyer_solde(client, 'FX-D', '2025-10', date_paiement='2025-10-06')
    loyer_solde(client, 'FX-J', '2025-11', date_paiement='2025-11-05')
    for id_tr, jour in (('FX-D', date(2025, 12, 15)), ('FX-J', date(2026, 1, 15))):
        class DateFigee(date):
            @classmethod
            def today(cls, _jour=jour):
                return _jour
        monkeypatch.setattr(module_flux, 'date', DateFigee)
        monkeypatch.setattr(jc, 'aujourdhui_defaut', lambda _j=jour: _j.isoformat())
        avant = empreinte(client)
        for refusee in (jour + timedelta(days=1), jour + timedelta(days=366)):
            statut, texte = marquer(client, id_tr, date_envoi=iso(refusee))
            assert statut == 200 and MSG_FUTUR in texte, (jour, refusee, texte)
        assert empreinte(client) == avant
        statut, texte = marquer(client, id_tr, date_envoi=iso(jour))
        assert statut == 302 and msg_fait(iso(jour)) in texte, (jour, texte)

def test_loyer_encaisse_sans_ligne_de_paiement_la_borne_est_sa_date_d_encaissement(client):
    """Documentation retirée de la version publique."""
    loyer_solde(client, 'FX-A', '2026-01', date_paiement='2026-01-05')
    ecrire(client, "DELETE FROM flux_paiements_details WHERE id_transaction = 'FX-A'")
    assert sql(client, "SELECT date_encaissement FROM flux_financiers WHERE id_transaction = 'FX-A'") == [
        {'date_encaissement': '2026-01-05'}]
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', date_envoi='2026-01-04')
    assert statut == 200 and msg_avant_paiement('2026-01-05') in texte, texte
    assert empreinte(client) == avant
    statut, texte = marquer(client, 'FX-A', date_envoi='2026-01-05')
    assert statut == 302 and msg_fait('2026-01-05') in texte

def test_loyer_a_plusieurs_paiements_la_date_se_compare_au_dernier_paiement(client):
    loyer_partiel(client, 'FX-P', '2026-01', montant=30029)
    from db.loyers import ajouter_paiement_detail
    ajouter_paiement_detail('FX-P', '2026-01-20', 20001)
    avant = empreinte(client)
    for refusee in ('2026-01-10', '2026-01-19'):
        statut, texte = marquer(client, 'FX-P', date_envoi=refusee)
        assert statut == 200 and msg_avant_paiement('2026-01-20') in texte, (refusee, texte)
        assert empreinte(client) == avant
    statut, texte = marquer(client, 'FX-P', date_envoi='2026-01-20')
    assert statut == 302 and msg_fait('2026-01-20') in texte

def test_reste_valable_quand_le_dernier_paiement_date_d_aujourd_hui(client):
    """Documentation retirée de la version publique."""
    loyer_partiel(client, 'FX-P', '2026-01', montant=50029)
    ecrire(client, "UPDATE flux_paiements_details SET date_paiement = ? WHERE id_transaction = 'FX-P'", (aujourdhui(),))
    veille = iso(date.today() - timedelta(days=1))
    statut, texte = marquer(client, 'FX-P', date_envoi=veille)
    assert statut == 200 and msg_avant_paiement(aujourdhui()) in texte
    assert marquer(client, 'FX-P', date_envoi=aujourdhui())[0] == 302

def test_recu_partiel_peut_etre_marque_la_veille_du_paiement_est_refusee(client):
    loyer_partiel(client, 'FX-P', '2026-01')
    avant = empreinte(client)
    assert msg_avant_paiement('2026-01-05') in marquer(client, 'FX-P', date_envoi='2026-01-04')[1]
    assert empreinte(client) == avant and marques(client, 'FX-P') == []
    assert marquer(client, 'FX-P', date_envoi='2026-01-05')[0] == 302
    assert len(marques(client, 'FX-P')) == 1
    assert 'paiement partiel' in page(client, 'FX-P')

def test_loyer_annule_refuse_sans_ecriture(client):
    loyer_solde(client, 'FX-A', '2026-01')
    html = page(client, 'FX-A')
    ecrire(client, "UPDATE flux_financiers SET archive = 1 WHERE id_transaction = 'FX-A'")
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', html=html)
    assert statut == 302 and "Ce loyer est annulé : aucune quittance ne peut être émise." in texte
    assert empreinte(client) == avant

def test_loyer_sans_encaissement_refuse_sans_ecriture(client):
    loyer_solde(client, 'FX-A', '2026-01')
    html = page(client, 'FX-A')
    ecrire(client, "DELETE FROM flux_paiements_details WHERE id_transaction = 'FX-A'")
    ecrire(client, "UPDATE flux_financiers SET total_encaisse_reel = 0, date_encaissement = '', "
                   "statut_paiement = 'Impayé' WHERE id_transaction = 'FX-A'")
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', html=html)
    assert statut == 302 and "Aucun paiement enregistré : aucun document à émettre." in texte
    assert empreinte(client) == avant

def test_double_marquage_refuse_sans_ecriture(client):
    loyer_solde(client, 'FX-A', '2026-01')
    html_avant = page(client, 'FX-A')
    assert marquer(client, 'FX-A', date_envoi='2026-02-03')[0] == 302
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-A', date_envoi='2026-02-04', html=html_avant)
    assert statut == 200 and MSG_DEJA in texte
    assert empreinte(client) == avant and len(marques(client, 'FX-A')) == 1

def test_marquer_sur_page_perimee_un_paiement_a_ete_ajoute_refuse(client):
    loyer_partiel(client, 'FX-P', '2026-01', montant=30029)
    html = page(client, 'FX-P')
    from db.loyers import ajouter_paiement_detail
    ajouter_paiement_detail('FX-P', '2026-01-20', 20001)
    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-P', date_envoi='2026-01-06', html=html)
    assert statut == 200 and MSG_PERIME in texte and empreinte(client) == avant

def test_marquer_sans_le_champ_de_la_page_refuse(client):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'marquer_envoyee', date_envoi=aujourdhui(), mode_envoi='courrier',
                          paiement_vu=None)
    assert statut == 200 and MSG_PERIME in texte and empreinte(client) == avant

def test_annuler_sur_page_perimee_ligne_modifiee_ou_deja_annulee_refuse(client):
    loyer_solde(client, 'FX-A', '2026-01')
    marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courrier')
    html = page(client, 'FX-A')
    ecrire(client, "UPDATE communications SET date_communication = '2026-02-04' WHERE id_flux = 'FX-A'")
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'annuler_marquage', html=html)
    assert statut == 200 and MSG_PERIME in texte
    assert empreinte(client) == avant and len(marques(client, 'FX-A')) == 1

    html = page(client, 'FX-A')
    assert jouer(client, 'FX-A', 'annuler_marquage', html=html)[0] == 302
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'annuler_marquage', html=html)
    assert statut == 200 and MSG_PERIME in texte
    assert empreinte(client) == avant

def test_annuler_depuis_la_page_d_avant_un_remarquage_identique_refuse(client):
    """Documentation retirée de la version publique."""
    loyer_solde(client, 'FX-A', '2026-01')
    assert marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courrier')[0] == 302
    html = page(client, 'FX-A')
    assert jouer(client, 'FX-A', 'annuler_marquage')[0] == 302
    assert marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courrier')[0] == 302
    nouvelle = marques(client, 'FX-A')
    assert len(nouvelle) == 1
    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-A', 'annuler_marquage', html=html)
    assert statut == 200 and MSG_PERIME in texte
    assert empreinte(client) == avant and marques(client, 'FX-A') == nouvelle

def test_geste_inconnu_ne_fait_rien(client):
    loyer_solde(client, 'FX-A', '2026-01')
    avant = empreinte(client)
    rep = client.post('/quittances/FX-A/envoyer', data={'geste': 'autre'})
    assert rep.status_code == 200 and MSG_PERIME in compact(rep.get_data(as_text=True))
    assert empreinte(client) == avant and EspionSMTP.appels == []

def test_l_envoi_garde_son_geste_et_l_envoi_sans_geste_reste_possible(client):
    loyer_solde(client, 'FX-A', '2026-01')
    assert 'name="geste" value="envoyer"' in page(client, 'FX-A')
    assert client.post('/quittances/FX-A/envoyer').status_code == 302
    assert len(EspionSMTP.appels) == 1

def _recu_marque_puis_solde(client):
    """Documentation retirée de la version publique."""
    from database import get_transaction
    from db.loyers import ajouter_paiement_detail, get_document_paiement_flux
    loyer_partiel(client, 'FX-P', '2026-01', montant=30029)
    libelle_recu = get_document_paiement_flux(get_transaction('FX-P'))['libelle']
    assert marquer(client, 'FX-P', date_envoi='2026-01-05')[0] == 302
    html_recu = page(client, 'FX-P')
    ajouter_paiement_detail('FX-P', '2026-01-20', TOTAL - 30029)
    assert get_document_paiement_flux(get_transaction('FX-P'))['est_quittance']
    return libelle_recu, html_recu

def test_recu_partiel_marque_puis_solde_la_quittance_est_marquable_et_l_ancienne_remise_s_affiche(client):
    libelle_recu, _ = _recu_marque_puis_solde(client)
    remise = f"{libelle_recu} remis le 05/01/2026."
    html = page(client, 'FX-P')
    assert remise in compact(html)
    assert 'Envoyée par vous' not in compact(html)
    assert champs_du_geste(html, 'marquer_envoyee') is not None
    statut, texte = marquer(client, 'FX-P', date_envoi='2026-01-20', html=html)
    assert statut == 302 and msg_fait('2026-01-20') in texte
    texte = compact(page(client, 'FX-P'))
    assert f"Envoyée par vous, {MODE_COURRIER}, le 20/01/2026" in texte and remise in texte

    avant = empreinte(client)
    statut, texte = marquer(client, 'FX-P', date_envoi='2026-01-21', html=html)
    assert statut == 200 and MSG_DEJA in texte and empreinte(client) == avant

def test_annuler_le_marquage_de_la_quittance_laisse_celui_du_recu_et_inversement(client):
    libelle_recu, html_recu = _recu_marque_puis_solde(client)
    ligne_recu = marques(client, 'FX-P')
    assert marquer(client, 'FX-P', date_envoi='2026-01-20')[0] == 302

    avant = empreinte(client)
    statut, texte = jouer(client, 'FX-P', 'annuler_marquage', html=html_recu)
    assert statut == 200 and MSG_PERIME in texte and empreinte(client) == avant

    statut, texte = jouer(client, 'FX-P', 'annuler_marquage')
    assert statut == 302 and MSG_ANNULE in texte
    assert marques(client, 'FX-P') == ligne_recu
    html = page(client, 'FX-P')
    assert f"{libelle_recu} remis le 05/01/2026." in compact(html)
    assert champs_du_geste(html, 'marquer_envoyee') is not None

def test_groupe_affiche_le_marquage_avec_annuler_et_ne_propose_pas_de_marquer(client):
    loyer_solde(client, 'FX-A', '2026-01')
    marquer(client, 'FX-A', date_envoi='2026-02-03', mode='courriel')
    html = client.get('/quittances/envoyer-mois?mois=2026-01').get_data(as_text=True)
    texte = compact(html)
    assert "Envoyée par vous, par courriel, le 03/02/2026" in texte
    assert 'Marquer comme envoyée' not in texte and 'marquer_envoyee' not in html
    annul = champs_du_geste(html, 'annuler_marquage')
    assert annul and annul['id_communication']
    assert client.post('/quittances/FX-A/envoyer', data=annul).status_code == 302
    assert marques(client, 'FX-A') == []
