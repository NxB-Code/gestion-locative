"""Documentation retirée de la version publique."""
import re
import sqlite3
from datetime import date, timedelta
from html import unescape

import pytest

SOC = 'SCI-H4'
LOC = 'LOC-H4'
BIEN = 'BIEN-H4'
LOYER = 70000
CHARGES = 8000
TOTAL = LOYER + CHARGES

MSG_DATE = "Indiquez la date à laquelle le loyer a été payé."

MSG_DATE_FUTURE = "La date du paiement ne peut pas être dans le futur."
MSG_DATE_ANCIENNE = "La date du paiement ne peut pas remonter à plus de 10 ans."
MSG_AUCUN ="Aucun paiement enregistré : aucun document à émettre."

@pytest.fixture
def client(app_test, db_test):
    """Documentation retirée de la version publique."""
    c = sqlite3.connect(db_test)
    c.execute("INSERT INTO societes (id_societe, nom_societe, regime_fiscal, archive) "
              "VALUES (?, 'SCI H4 Test', 'IR', 0)", (SOC,))
    c.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, loyer_hc_base, charges_base, "
              "surface_m2, statut_bien, archive) VALUES (?, ?, '1 rue du Test', ?, ?, 40.0, 'Loué', 0)",
              (BIEN, SOC, LOYER, CHARGES))
    c.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
              "date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail, depot_garantie, "
              "loyer_hc_indexe, charges_actuelles, email_contact, consentement_email) "
              "VALUES (?, 'Locataire H4', ?, '2025-01-01', '', 'Actif', ?, ?, 0, ?, ?, 'h4@example.test', 1)",
              (LOC, BIEN, LOYER, CHARGES, LOYER, CHARGES))
    c.execute("INSERT OR REPLACE INTO parametres (cle, valeur, id_societe) "
              "VALUES ('annee_plancher_saisie', '2025', '')")
    c.commit()
    c.close()
    app_test.db_path = db_test
    return app_test

def sql(client, req, params=()):
    c = sqlite3.connect(client.db_path)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(req, params).fetchall()]
    finally:
        c.close()

def flux(client, id_tr):
    r = sql(client, "SELECT * FROM flux_financiers WHERE id_transaction=?", (id_tr,))
    return r[0] if r else None

def lignes(client, id_tr):
    return sql(client, "SELECT * FROM flux_paiements_details WHERE id_transaction=? ORDER BY id", (id_tr,))

def details(client, id_tr):
    return [(d['date_paiement'], d['montant_paye']) for d in lignes(client, id_tr)]

def nb_journal(client):
    return len(sql(client, "SELECT * FROM journal_audit"))

def etat(client, id_tr):
    """Documentation retirée de la version publique."""
    return (flux(client, id_tr), lignes(client, id_tr), nb_journal(client))

def fiscal(annee):
    from db.fiscal import get_synthese_2044
    s44 = get_synthese_2044(SOC, annee)
    a_conf = s44.get('encaissements_a_confirmer') or {}
    return {'211': s44['lignes']['211']['montant'], 'a_confirmer': a_conf.get('nb', 0),
            'motifs': a_conf.get('motifs', {})}

def flashes(client):
    with client.session_transaction() as s:
        return [(c, m) for c, m in s.pop('_flashes', [])]

def textes(flash_list, categorie=None):
    return ' | '.join(m for c, m in flash_list if categorie in (None, c))

def creer_loyer(client, id_tr, mois, encaisse=0, date_enc=''):
    """Documentation retirée de la version publique."""
    rep = client.post('/flux/ajouter', data={
        'id_transaction': id_tr, 'mois_facturation': mois, 'id_locataire': LOC,
        'loyer_hc_appele': f'{LOYER/100:.2f}', 'charges_appelees': f'{CHARGES/100:.2f}',
        'total_appele_display': f'{TOTAL/100:.2f}',
        'total_encaisse_reel': f'{encaisse/100:.2f}' if encaisse else '',
        'date_encaissement': date_enc, 'type_document': 'Quittance', 'notes_paiement': ''})
    assert rep.status_code == 302, flashes(client)
    flashes(client)

def marquer(client, id_tr, **champs):
    """Documentation retirée de la version publique."""
    rep = client.post(f'/flux/{id_tr}/marquer_paye', data=champs)
    return rep.status_code, flashes(client)

def compact(html):
    sans = re.sub(r'<(script|style)\b.*?</\1>', ' ', html, flags=re.S)
    sans = re.sub(r'<[^>]+>', ' ', sans)
    return ' '.join(unescape(sans).split())

def demain():
    return (date.today() + timedelta(days=1)).isoformat()

def test_m1_date_postee_ecrite_en_detail_et_imprimee_sur_la_quittance(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M1', '2026-01')
    statut, fl = marquer(client, 'FX-M1', date_encaissement='2026-01-05')
    assert statut == 302 and not [m for c, m in fl if c == 'danger'], fl
    assert details(client, 'FX-M1') == [('2026-01-05', TOTAL)]
    ligne = lignes(client, 'FX-M1')[0]
    assert ligne['reference_paiement'] == 'Marquer payé'
    f = flux(client, 'FX-M1')
    assert f['total_encaisse_reel'] == TOTAL
    assert f['date_encaissement'] == '2026-01-05'
    assert f['statut_paiement'] == 'Soldé'
    page = compact(client.get('/quittances/FX-M1').get_data(as_text=True))
    assert re.search(r"Date d'encaissement 2026-01-05", page), page[-600:]
    assert date.today().isoformat() not in page or date.today().isoformat() == '2026-01-05'

@pytest.mark.parametrize('champ', ['', '   ', 'pas-une-date', '05/01/2026', '2026-13-45'])
def test_m2_date_illisible_refusee_sans_rien_ecrire(client, champ):
    creer_loyer(client, 'FX-M2', '2026-01')
    avant = etat(client, 'FX-M2')
    statut, fl = marquer(client, 'FX-M2', date_encaissement=champ)
    assert statut == 302
    assert MSG_DATE in textes(fl, 'danger'), fl
    assert etat(client, 'FX-M2') == avant

def test_m2_date_future_refusee_sans_rien_ecrire(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M2F', '2026-01')
    avant = etat(client, 'FX-M2F')
    statut, fl = marquer(client, 'FX-M2F', date_encaissement=demain())
    assert statut == 302 and MSG_DATE_FUTURE in textes(fl, 'danger'), fl
    assert MSG_DATE not in textes(fl, 'danger'), fl
    assert etat(client, 'FX-M2F') == avant

def test_m2_date_de_plus_de_dix_ans_refusee_sans_rien_ecrire(client):
    creer_loyer(client, 'FX-M2A', '2026-01')
    avant = etat(client, 'FX-M2A')
    vieille = (date.today() - timedelta(days=366 * 11)).isoformat()
    statut, fl = marquer(client, 'FX-M2A', date_encaissement=vieille)
    assert statut == 302 and MSG_DATE_ANCIENNE in textes(fl, 'danger'), fl
    assert MSG_DATE not in textes(fl, 'danger') and MSG_DATE_FUTURE not in textes(fl, 'danger'), fl
    assert etat(client, 'FX-M2A') == avant

def test_m2_temoin_date_de_la_veille_et_du_jour_acceptees(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M2T1', '2026-01')
    creer_loyer(client, 'FX-M2T2', '2026-02')
    hier = (date.today() - timedelta(days=1)).isoformat()
    aujourdhui = date.today().isoformat()
    marquer(client, 'FX-M2T1', date_encaissement=hier)
    marquer(client, 'FX-M2T2', date_encaissement=aujourdhui)
    assert details(client, 'FX-M2T1') == [(hier, TOTAL)]
    assert details(client, 'FX-M2T2') == [(aujourdhui, TOTAL)]

def test_m3_sans_champ_date_du_jour_aucun_detail_et_journal_date_non_confirmee(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M3', '2026-01')
    statut, fl = marquer(client, 'FX-M3')
    assert statut == 302 and not [m for c, m in fl if c == 'danger'], fl
    f = flux(client, 'FX-M3')
    assert f['date_encaissement'] == date.today().isoformat()
    assert f['total_encaisse_reel'] == TOTAL and f['statut_paiement'] == 'Soldé'
    assert lignes(client, 'FX-M3') == []
    trace = sql(client, "SELECT description FROM journal_audit WHERE entite_id=? "
                        "AND description LIKE '%marquer_paye_auto%'", ('FX-M3',))
    assert trace and 'date non confirmée' in trace[0]['description'], trace

def test_m4_loyer_de_decembre_paye_en_janvier_va_dans_l_annee_du_paiement(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M4', '2025-12')
    f25, f26 = fiscal(2025), fiscal(2026)
    marquer(client, 'FX-M4', date_encaissement='2026-01-05')
    assert details(client, 'FX-M4') == [('2026-01-05', TOTAL)]
    a25, a26 = fiscal(2025), fiscal(2026)
    assert a26['211'] - f26['211'] == LOYER
    assert a25['211'] - f25['211'] == 0
    assert a25['a_confirmer'] == 0 and a26['a_confirmer'] == 0, (a25, a26)

def test_m5_flux_deja_couvert_garde_sa_date_d_encaissement(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M5', '2026-02')
    c = sqlite3.connect(client.db_path)
    c.execute("UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-02-03', "
              "statut_paiement='Partiel' WHERE id_transaction='FX-M5'", (TOTAL,))
    c.execute("INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, "
              "mode_paiement, reference_paiement, notes) VALUES ('FX-M5','2026-02-03',?,'','','')", (TOTAL,))
    c.commit()
    c.close()
    statut, fl = marquer(client, 'FX-M5', date_encaissement='2026-02-20')
    f = flux(client, 'FX-M5')

    assert f['statut_paiement'] == 'Partiel' and f['date_encaissement'] == '2026-02-03'
    assert details(client, 'FX-M5') == [('2026-02-03', TOTAL)]
    assert 'déjà couvert par les paiements imputés' in textes(fl, 'warning'), fl

def test_m5_flux_deja_couvert_sans_champ_garde_aussi_sa_date(client):
    creer_loyer(client, 'FX-M5B', '2026-02')
    c = sqlite3.connect(client.db_path)
    c.execute("UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-02-03', "
              "statut_paiement='Partiel' WHERE id_transaction='FX-M5B'", (TOTAL,))
    c.commit()
    c.close()
    statut, fl = marquer(client, 'FX-M5B')
    f = flux(client, 'FX-M5B')

    assert f['statut_paiement'] == 'Partiel' and f['date_encaissement'] == '2026-02-03'
    assert 'déjà couvert par les paiements imputés' in textes(fl, 'warning'), fl

def test_m6_second_clic_le_jour_meme_supprime_le_detail_marquer_paye(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M6', '2026-01')
    marquer(client, 'FX-M6', date_encaissement='2026-01-05')
    assert len(lignes(client, 'FX-M6')) == 1

    statut, fl = marquer(client, 'FX-M6', geste='annuler')
    assert statut == 302 and not [m for c, m in fl if c == 'danger'], fl
    assert lignes(client, 'FX-M6') == []
    f = flux(client, 'FX-M6')
    assert f['total_encaisse_reel'] == 0
    assert f['date_encaissement'] is None
    assert f['statut_paiement'] != 'Soldé'
    assert f['solde_comptable'] == TOTAL
    assert 'annulé' in textes(fl, 'success').lower(), fl

    assert sql(client, "SELECT 1 FROM journal_audit WHERE entite_id='FX-M6' "
                       "AND type_action='paiement_detail_supprime'")

def test_m6_temoin_un_vrai_paiement_detaille_n_est_pas_annule_par_le_toggle(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M6T', '2026-01')
    page = client.get('/flux/FX-M6T/paiement').get_data(as_text=True)
    jeton = re.search(r'name="soumission_paiement" value="([0-9a-f]{32})"', page).group(1)
    rep = client.post('/flux/FX-M6T/paiement', data={
        'montant': f'{TOTAL/100:.2f}', 'date_paiement': '2026-01-05', 'mode_paiement': 'Virement',
        'reference_paiement': '', 'notes': '', 'soumission_paiement': jeton})
    assert rep.status_code == 302
    flashes(client)
    avant = (details(client, 'FX-M6T'), flux(client, 'FX-M6T')['total_encaisse_reel'])
    marquer(client, 'FX-M6T')
    assert (details(client, 'FX-M6T'), flux(client, 'FX-M6T')['total_encaisse_reel']) == avant
    assert flux(client, 'FX-M6T')['statut_paiement'] == 'Soldé'

def test_m6_temoin_paiement_date_par_le_bailleur_apres_un_marquage_ancien_n_est_pas_supprime(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M6D', '2026-01')
    marquer(client, 'FX-M6D')
    rep = client.post('/flux/FX-M6D/paiement/dater', data={'montant': f'{TOTAL/100:.2f}',
                                                           'date_paiement': '2026-01-05'})
    assert rep.status_code == 302
    flashes(client)
    assert details(client, 'FX-M6D') == [('2026-01-05', TOTAL)]
    marquer(client, 'FX-M6D')
    assert details(client, 'FX-M6D') == [('2026-01-05', TOTAL)]
    assert flux(client, 'FX-M6D')['total_encaisse_reel'] == TOTAL

def test_m6_temoin_detail_marquer_paye_sans_trace_du_jour_n_est_pas_supprime(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-M6U', '2026-01')
    marquer(client, 'FX-M6U', date_encaissement='2026-01-05')
    c = sqlite3.connect(client.db_path)
    c.execute("UPDATE journal_audit SET date_action = '2020-01-01 10:00:00' WHERE entite_id='FX-M6U'")
    c.commit()
    c.close()
    marquer(client, 'FX-M6U')
    assert details(client, 'FX-M6U') == [('2026-01-05', TOTAL)]
    assert flux(client, 'FX-M6U')['total_encaisse_reel'] == TOTAL

def test_formulaire_marquer_paye_a_un_champ_date_vide_et_obligatoire(client):
    """Documentation retirée de la version publique."""

    creer_loyer(client, 'FX-F1', '2026-02')
    creer_loyer(client, 'FX-F2', '2026-01')
    marquer(client, 'FX-F2', date_encaissement='2026-01-05')
    html = client.get('/flux?mois_filtre=&search=').get_data(as_text=True)
    formulaires = re.findall(r'<form\b[^>]*marquer_paye[^>]*>.*?</form>', html, flags=re.S)
    par_id = {m: f for f in formulaires
              for m in ('FX-F1', 'FX-F2') if f'/flux/{m}/marquer_paye' in f}
    assert set(par_id) == {'FX-F1', 'FX-F2'}, [f[:120] for f in formulaires]
    champ = re.search(r'<input\b[^>]*name="date_encaissement"[^>]*>', par_id['FX-F1'])
    assert champ, par_id['FX-F1']
    balise = champ.group(0)
    assert 'type="date"' in balise and 'required' in balise
    assert 'value=' not in balise or re.search(r'value=""', balise)
    assert 'name="date_encaissement"' not in par_id['FX-F2']

@pytest.fixture
def pdf_factice(monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: 'factice')
    monkeypatch.setattr(pdf_service, 'html_vers_pdf', lambda html: b'%PDF-factice')

@pytest.fixture
def espion(monkeypatch):
    appels = []
    from routes import flux as routes_flux

    def faux(id_t, force=False, document=None):
        appels.append((id_t, force))
        return {'ok': True, 'dest': 'x@example.test'}
    monkeypatch.setattr(routes_flux, 'envoyer_quittance_email', faux)
    return appels

def test_n1_encaisse_zero_pdf_404(client, pdf_factice):
    creer_loyer(client, 'FX-N1', '2026-05')
    assert flux(client, 'FX-N1')['total_encaisse_reel'] in (0, None)
    assert client.get('/quittances/FX-N1/pdf').status_code == 404

def test_n1_encaisse_zero_pdf_404_meme_sans_moteur(client, monkeypatch):
    """Documentation retirée de la version publique."""
    import pdf_service
    monkeypatch.setattr(pdf_service, 'get_pdf_engine', lambda: None)
    creer_loyer(client, 'FX-N1S', '2026-05')
    assert client.get('/quittances/FX-N1S/pdf').status_code == 404

def test_n1_encaisse_zero_envoi_sans_appel_et_avec_message(client, espion):
    creer_loyer(client, 'FX-N1E', '2026-05')
    rep = client.post('/quittances/FX-N1E/envoyer')
    assert rep.status_code == 302 and '/flux' in rep.headers['Location']
    assert espion == []
    assert MSG_AUCUN in textes(flashes(client))

def test_n1_encaisse_zero_apercu_courriel_ne_dit_plus_votre_aucun_document(client, espion):
    creer_loyer(client, 'FX-N1G', '2026-05')
    rep = client.get('/quittances/FX-N1G/envoyer')
    assert rep.status_code == 302 and '/flux' in rep.headers['Location']
    assert espion == []
    assert MSG_AUCUN in textes(flashes(client))

def test_n1_fonction_d_envoi_refuse_sans_encaissement(client):
    """Documentation retirée de la version publique."""
    import helpers
    creer_loyer(client, 'FX-N1H', '2026-05')
    for force in (True, False):
        res = helpers.envoyer_quittance_email('FX-N1H', force=force)
        assert res['ok'] is False and res['erreur'] == MSG_AUCUN, (force, res)

def test_n1_apercu_html_reste_tel_quel(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-N1A', '2026-05')
    rep = client.get('/quittances/FX-N1A')
    assert rep.status_code == 200 and 'AUCUN DOCUMENT A EMETTRE' in rep.get_data(as_text=True)

def test_n2_flux_partiel_pdf_200_et_envoi_appele(client, pdf_factice, espion):
    creer_loyer(client, 'FX-N2', '2026-05', encaisse=30000, date_enc='2026-05-04')
    rep = client.get('/quittances/FX-N2/pdf')
    assert rep.status_code == 200 and rep.data.startswith(b'%PDF')
    assert 'Recu_' in rep.headers['Content-Disposition']
    client.post('/quittances/FX-N2/envoyer')
    assert espion == [('FX-N2', True)]

def test_n3_flux_solde_pdf_200_et_envoi_appele(client, pdf_factice, espion):
    creer_loyer(client, 'FX-N3', '2026-05', encaisse=TOTAL, date_enc='2026-05-04')
    rep = client.get('/quittances/FX-N3/pdf')
    assert rep.status_code == 200 and rep.data.startswith(b'%PDF')
    assert 'Quittance_' in rep.headers['Content-Disposition']
    client.post('/quittances/FX-N3/envoyer')
    assert espion == [('FX-N3', True)]

def test_c1_page_perimee_marquer_paye_sur_un_loyer_deja_solde_n_annule_rien(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-C1A', '2026-01')
    marquer(client, 'FX-C1A', date_encaissement='2026-01-05')
    avant = etat(client, 'FX-C1A')
    statut, fl = marquer(client, 'FX-C1A', date_encaissement='2026-01-05')
    assert statut == 302
    assert etat(client, 'FX-C1A') == avant
    assert "Ce loyer est déjà soldé." in textes(fl), fl

def test_c1_page_perimee_annuler_sur_un_loyer_deja_annule_ne_remarque_pas_paye(client):
    """Documentation retirée de la version publique."""
    creer_loyer(client, 'FX-C1B', '2026-01')
    marquer(client, 'FX-C1B', date_encaissement='2026-01-05')
    marquer(client, 'FX-C1B', geste='annuler')
    assert lignes(client, 'FX-C1B') == [] and flux(client, 'FX-C1B')['total_encaisse_reel'] == 0
    avant = etat(client, 'FX-C1B')
    statut, fl = marquer(client, 'FX-C1B', geste='annuler')
    assert statut == 302
    assert etat(client, 'FX-C1B') == avant
    assert "rien à annuler" in textes(fl), fl

def test_c1_formulaire_d_annulation_porte_le_geste(client):
    creer_loyer(client, 'FX-C1C', '2026-01')
    marquer(client, 'FX-C1C', date_encaissement='2026-01-05')
    page = client.get('/flux').get_data(as_text=True)
    assert 'name="geste" value="annuler"' in page

def test_r2_flux_deja_couvert_la_date_non_utilisee_est_dite(client):
    creer_loyer(client, 'FX-R2', '2026-02')
    c = sqlite3.connect(client.db_path)
    c.execute("UPDATE flux_financiers SET total_encaisse_reel=?, date_encaissement='2026-02-03', "
              "statut_paiement='Trop-perçu' WHERE id_transaction='FX-R2'", (TOTAL + 1000,))
    c.commit()
    c.close()
    statut, fl = marquer(client, 'FX-R2', date_encaissement='2026-02-20')
    f = flux(client, 'FX-R2')

    assert f['statut_paiement'] == 'Trop-perçu' and f['date_encaissement'] == '2026-02-03'
    assert lignes(client, 'FX-R2') == []

    assert f['statut_paiement'] == 'Trop-perçu'
    assert 'déjà couvert par les paiements imputés' in textes(fl, 'warning'), fl

def test_r3_loyer_archive_refuse_sans_rien_ecrire(client):
    creer_loyer(client, 'FX-R3', '2026-01')
    c = sqlite3.connect(client.db_path)
    c.execute("UPDATE flux_financiers SET archive=1 WHERE id_transaction='FX-R3'")
    c.commit()
    c.close()
    avant = etat(client, 'FX-R3')
    statut, fl = marquer(client, 'FX-R3', date_encaissement='2026-01-05')
    assert statut == 302
    assert etat(client, 'FX-R3') == avant
    assert "archivé" in textes(fl, 'danger'), fl

def test_c2_quittance_trimestrielle_sans_encaissement_aucun_pdf(client, pdf_factice):
    for mois in ('2026-04', '2026-05', '2026-06'):
        creer_loyer(client, f'FX-C2-{mois}', mois)
    rep = client.get(f'/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=2')
    assert rep.status_code == 302 and not rep.data.startswith(b'%PDF')
    assert "aucun document à émettre" in textes(flashes(client))

def test_c2_quittance_trimestrielle_temoin_partiel_pdf_200(client, pdf_factice):
    creer_loyer(client, 'FX-C2T-04', '2026-04', encaisse=TOTAL, date_enc='2026-04-03')
    creer_loyer(client, 'FX-C2T-05', '2026-05')
    creer_loyer(client, 'FX-C2T-06', '2026-06')
    rep = client.get(f'/quittances/trimestrielle/{LOC}/pdf?annee=2026&trimestre=2')
    assert rep.status_code == 200 and rep.data.startswith(b'%PDF')

def test_c2_quittance_annuelle_sans_encaissement_aucun_pdf(client, pdf_factice):
    creer_loyer(client, 'FX-C2A', '2026-03')
    rep = client.get(f'/quittances/annuelle/{LOC}/pdf?annee=2026')
    assert rep.status_code == 302 and not rep.data.startswith(b'%PDF')

def test_c2_quittance_annuelle_temoin_paye_pdf_200(client, pdf_factice):
    creer_loyer(client, 'FX-C2AT', '2026-03', encaisse=TOTAL, date_enc='2026-03-03')
    rep = client.get(f'/quittances/annuelle/{LOC}/pdf?annee=2026')
    assert rep.status_code == 200 and rep.data.startswith(b'%PDF')
