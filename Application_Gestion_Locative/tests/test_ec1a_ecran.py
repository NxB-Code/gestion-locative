"""Documentation retirée de la version publique."""
import html
import re

import pytest

from db import declarations_deposees as dd
from db.faits_declares import faits_du_flux
from db.garde_exercice_clos import declarations_touchees
from tests.ec1a_outils import SOC, depot, exercice, flux, lecture, paye, semis_simple, societe, sql

URL = '/comptabilite/declarations'
PERIODE_2025 = '2072|2025-01-01|2025-12-31'
PERIODE_2024 = '2072|2024-01-01|2024-12-31'

@pytest.fixture
def client(app_test, db_test, monkeypatch):
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-11-02')
    semis_simple(db_test)
    for ident, mois in (('F24', '2024-06'), ('F25', '2025-06')):
        flux(db_test, ident, 'LOC-EC', mois)
    app_test.db_path = db_test
    return app_test

def page(client, **params):
    reponse = client.get(URL, query_string=dict({'id_societe': SOC}, **params))
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def poster(client, geste, data, id_depot=None):
    chemin = f"{URL}/{SOC}/{geste}" if id_depot is None else f"{URL}/{SOC}/{id_depot}/{geste}"
    return client.post(chemin, data=data)

def champ(page_html, nom, balise='input'):
    """Documentation retirée de la version publique."""
    return [html.unescape(m.group(1)) for m in re.finditer(
        r'<' + balise + r'[^>]*name="' + re.escape(nom) + r'"[^>]*value="([^"]*)"', page_html)]

def verdict(page_html):
    m = re.search(r'<div class="alert alert-danger" role="alert" data-testid="declarations-refus">(.*?)</div>', page_html, re.S)
    return html.unescape(m.group(1)).strip() if m else None

def journal(db):
    return sql(db, "SELECT type_action FROM journal_audit WHERE type_action LIKE 'declaration_%' ORDER BY id_action")

def test_la_page_propose_les_periodes_finies_calculees_dans_un_menu(client):
    p = page(client)
    options = re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', p)
    assert (PERIODE_2025, '2072 — 2025') in options and (PERIODE_2024, '2072 — 2024') in options
    assert ('2072|2023-01-01|2023-12-31', '2072 — 2023') in options
    assert not [v for v, _ in options if '2026-01-01' in v]
    assert not [v for v, _ in options if '2022-01-01' in v]
    assert 'name="periode"' in p and 'type="text" name="periode"' not in p

def test_une_societe_sans_loyer_se_voit_proposer_ses_periodes_non_prescrites(client, db_test):
    """Documentation retirée de la version publique."""
    societe(db_test, 'VIDE', regime_2026='')
    r = client.get(URL, query_string={'id_societe': 'VIDE'})
    options = [v for v, _ in re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', r.get_data(as_text=True))]
    assert {'2072|2025-01-01|2025-12-31', '2044|2025-01-01|2025-12-31', '2065|2025-01-01|2025-12-31',
            '2031|2025-01-01|2025-12-31'} <= set(options)

def test_une_societe_inconnue_est_un_404(client):
    assert client.get(URL, query_string={'id_societe': 'N-EXISTE-PAS'}).status_code == 404

def test_la_page_sans_societe_dit_qu_aucune_n_est_choisie(client):
    assert 'Aucune société sélectionnée.' in client.get(URL).get_data(as_text=True)

def test_ajouter_puis_relire_la_page_et_la_base_et_le_journal(client, db_test):
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20', 'note': 'cabinet X',
                                   'date_estimee': '0', 'rectificative': '0'})
    assert r.status_code == 302 and r.headers['Location'].endswith(f"{URL}?id_societe={SOC}")
    assert sql(db_test, "SELECT nature, periode_debut, periode_fin, date_depot, date_estimee, rectificative, archive, "
                        "note FROM declarations_deposees") == [('2072', '2025-01-01', '2025-12-31', '2026-05-20', 0, 0, 0,
                                                              'cabinet X')]
    assert journal(db_test) == [('declaration_depot_ajout',)]
    p = page(client)
    assert '20/05/2026' in p and 'cabinet X' in p and '(déjà saisie)' in p
    ligne = re.search(r'<tr data-depot="1".*?</tr>', p, re.S).group(0)
    assert champ(ligne, 'date_depot') == ['2026-05-20'] and champ(ligne, 'note') == ['cabinet X']

def test_ajouter_une_date_estimee_et_une_rectificative(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20', 'date_estimee': '1'})
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-07-01', 'rectificative': '1'})
    assert sql(db_test, "SELECT date_estimee, rectificative FROM declarations_deposees ORDER BY id") == [(1, 0), (0, 1)]
    p = page(client)
    assert 'date estimée' in p and 'rectificative' in p

def test_la_date_peut_etre_saisie_en_francais(client, db_test):
    assert poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '20/05/2026'}).status_code == 302
    assert sql(db_test, "SELECT date_depot FROM declarations_deposees") == [('2026-05-20',)]

def test_corriger_met_a_jour_et_journalise(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20', 'date_estimee': '1'})
    r = poster(client, 'corriger', {'date_depot': '2026-05-22', 'note': 'vraie date', 'date_estimee': '0',
                                    'rectificative': '0'}, id_depot=1)
    assert r.status_code == 302
    assert sql(db_test, "SELECT date_depot, date_estimee, note FROM declarations_deposees") == [('2026-05-22', 0, 'vraie date')]
    assert journal(db_test) == [('declaration_depot_ajout',), ('declaration_depot_correction',)]

def test_archiver_garde_la_ligne_la_cache_par_defaut_et_la_montre_sur_demande(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    r = poster(client, 'archiver', {}, id_depot=1)
    assert r.status_code == 302
    assert sql(db_test, "SELECT COUNT(*), SUM(archive) FROM declarations_deposees") == [(1, 1)]
    assert '<tr data-depot="1"' not in page(client)
    voir = page(client, archives=1)
    assert '<tr data-depot="1"' in voir and 'archivé' in voir
    assert 'action="/comptabilite/declarations/%s/1/archiver"' % SOC not in voir
    assert journal(db_test) == [('declaration_depot_ajout',), ('declaration_depot_archivage',)]

def test_deposees_jusqu_au_ajoute_les_manquants_en_date_estimee(client, db_test):
    r = poster(client, 'deposees-jusqu-au', {'jusqu_au': '2026-06-30'})
    assert r.status_code == 302
    assert sql(db_test, "SELECT periode_debut, date_depot, date_estimee FROM declarations_deposees ORDER BY periode_debut") == [
        ('2024-01-01', '2025-05-05', 1), ('2025-01-01', '2026-05-05', 1)]
    p = page(client)
    assert p.count('date estimée') >= 2
    assert journal(db_test) == [('declaration_depot_ajout',)] * 2

def test_c2_deposees_jusqu_au_dans_le_futur_est_refuse_et_reaffiche_la_date(client, db_test):
    r = poster(client, 'deposees-jusqu-au', {'jusqu_au': '2026-11-03'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "postérieure à aujourd'hui (02/11/2026)" in verdict(p)
    assert champ(p, 'jusqu_au') == ['2026-11-03']
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)]

def test_c8_un_depot_date_dans_le_futur_est_refuse_avec_le_formulaire_rempli(client, db_test):
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-11-03', 'note': 'future'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200 and "est dans le futur" in verdict(p)
    assert champ(p, 'date_depot')[0] == '2026-11-03' and champ(p, 'note')[0] == 'future'
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)]
    assert poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-11-02'}).status_code == 302

def test_c8_les_routes_passent_la_date_du_jour_de_l_ecran_aux_gardes_de_date(client, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.comptabilite._aujourdhui_declarations', lambda: '2026-03-01')
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    assert r.status_code == 200 and "est dans le futur" in verdict(r.get_data(as_text=True))
    r = poster(client, 'deposees-jusqu-au', {'jusqu_au': '2026-06-30'})
    assert r.status_code == 200 and "postérieure à aujourd'hui (01/03/2026)" in verdict(r.get_data(as_text=True))
    assert poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-02-20'}).status_code == 302
    r = poster(client, 'corriger', {'date_depot': '2026-05-20'}, id_depot=1)
    assert r.status_code == 200 and "est dans le futur" in verdict(r.get_data(as_text=True))
    assert sql(db_test, "SELECT date_depot FROM declarations_deposees") == [('2026-02-20',)]

def test_deposees_jusqu_au_deux_fois_dit_qu_il_n_y_a_rien_a_ajouter(client, db_test):
    poster(client, 'deposees-jusqu-au', {'jusqu_au': '2026-06-30'})
    poster(client, 'deposees-jusqu-au', {'jusqu_au': '2026-06-30'})
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(2,)]
    with client.session_transaction() as s:
        messages = [m for _, m in s.get('_flashes', [])]
    assert any('Rien à ajouter' in m for m in messages) and any('2 dépôt(s) ajouté(s)' in m for m in messages)

def test_un_refus_de_date_reaffiche_le_formulaire_rempli_sans_rien_ecrire(client, db_test):
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2025-12-30', 'note': 'ma note',
                                   'date_estimee': '1', 'rectificative': '1'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200
    assert verdict(p) == ("La date de dépôt (30/12/2025) précède la fin de la période (31/12/2025) : saisissez la date où "
                          "la déclaration a été déposée.")

    assert champ(p, 'date_depot')[0] == '2025-12-30'
    assert champ(p, 'note')[0] == 'ma note'
    assert re.search(r'<option value="' + re.escape(PERIODE_2025) + r'"\s+selected', p)
    assert re.search(r'name="date_estimee" value="1" checked', p) and re.search(r'name="rectificative" value="1" checked', p)
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)] and journal(db_test) == []
    assert p.count('role="alert"') == 1 and 'class="alert alert-success' not in p

def test_un_doublon_est_refuse_avec_son_issue_et_le_formulaire_reste_rempli(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-06-01', 'note': 'second'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "déjà enregistrée (déposée le 20/05/2026) : corrigez-la, ou cochez « rectificative »" in verdict(p)
    assert champ(p, 'date_depot')[0] == '2026-06-01' and champ(p, 'note')[0] == 'second'
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(1,)]

@pytest.mark.parametrize('periode', ['', '2072|2030-01-01|2030-12-31', '2043|2025-01-01|2025-12-31', 'n importe quoi',
                                     '2072|2025-01-01|2025-06-30'])
def test_une_periode_hors_de_la_liste_calculee_est_refusee(client, db_test, periode):
    r = poster(client, 'ajouter', {'periode': periode, 'date_depot': '2026-05-20'})
    assert r.status_code == 200
    assert "les périodes sont proposées par le logiciel, elles ne se tapent pas" in verdict(r.get_data(as_text=True))
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)]

@pytest.mark.parametrize('date_saisie', ['', 'demain', '2026-02-30', '32/01/2026'])
def test_une_date_illisible_est_refusee_avec_le_formulaire_rempli(client, db_test, date_saisie):
    r = poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': date_saisie, 'note': 'n'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200 and "illisible" in verdict(p)
    assert champ(p, 'note')[0] == 'n'
    assert sql(db_test, "SELECT COUNT(*) FROM declarations_deposees") == [(0,)]

def test_un_refus_de_correction_reaffiche_la_ligne_remplie(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20', 'note': 'avant'})
    r = poster(client, 'corriger', {'date_depot': '2025-06-01', 'note': 'tentative', 'date_estimee': '1',
                                    'rectificative': '1'}, id_depot=1)
    p = r.get_data(as_text=True)
    assert r.status_code == 200 and "précède la fin de la période" in verdict(p)
    ligne = re.search(r'<tr data-depot="1".*?</tr>', p, re.S).group(0)
    assert champ(ligne, 'date_depot') == ['2025-06-01'] and champ(ligne, 'note') == ['tentative']
    assert re.search(r'name="date_estimee" value="1" checked', ligne)
    assert re.search(r'name="rectificative" value="1" checked', ligne)
    assert sql(db_test, "SELECT date_depot, note FROM declarations_deposees") == [('2026-05-20', 'avant')]

def test_un_refus_de_jusqu_au_reaffiche_la_date_saisie(client, db_test):
    r = poster(client, 'deposees-jusqu-au', {'jusqu_au': 'pas une date'})
    p = r.get_data(as_text=True)
    assert r.status_code == 200 and "illisible" in verdict(p)
    assert champ(p, 'jusqu_au') == ['pas une date']

def test_archiver_deux_fois_est_un_refus_sans_seconde_ecriture(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    poster(client, 'archiver', {}, id_depot=1)
    avant = journal(db_test)
    r = poster(client, 'archiver', {}, id_depot=1)
    assert r.status_code == 200 and verdict(r.get_data(as_text=True)) == "Ce dépôt est déjà archivé."
    assert journal(db_test) == avant

def test_corriger_ou_archiver_un_depot_d_une_autre_societe_est_refuse(client, db_test):
    societe(db_test, 'AUTRE')
    depot(db_test, '2072', *('2025-01-01', '2025-12-31'), '2026-05-20', id_societe='AUTRE')
    r = poster(client, 'archiver', {}, id_depot=1)
    assert r.status_code == 200 and "Dépôt introuvable pour cette société" in verdict(r.get_data(as_text=True))
    r = poster(client, 'corriger', {'date_depot': '2026-06-01'}, id_depot=1)
    assert r.status_code == 200 and "Dépôt introuvable pour cette société" in verdict(r.get_data(as_text=True))
    assert sql(db_test, "SELECT archive, date_depot FROM declarations_deposees") == [(0, '2026-05-20')]

def test_chaque_formulaire_d_ecriture_porte_son_jeton_csrf(client, db_test):
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    p = page(client)
    formulaires = re.findall(r'<form method="post".*?</form>', p, re.S)
    assert len(formulaires) == 4
    assert all('name="csrf_token"' in f for f in formulaires)

def test_l_ecran_liste_le_changement_repondu_pas_encore_deposee_puis_depose_avant(client, db_test):
    sql(db_test, "UPDATE flux_financiers SET total_encaisse_reel = 65000 WHERE id_transaction = 'F25'")
    sql(db_test, "INSERT INTO flux_paiements_details (id_transaction, date_paiement, montant_paye, mode_paiement) "
                 "VALUES ('F25', '2025-06-10', 65000, 'Virement')")
    conn = lecture(db_test)
    (touche,) = declarations_touchees(conn, faits_du_flux(conn, 'F25'), faits_du_flux(conn, 'F25', {'supprime': True}),
                                      '2026-06-10')
    dd.journaliser_reponse(conn, touche, 'pas_deposee', 'libre', maintenant='2026-06-10 09:00:00')
    conn.commit()
    conn.close()
    assert 'data-testid="declarations-avant-depot"' not in page(client)
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-06-15'})
    assert 'data-testid="declarations-avant-depot"' not in page(client)
    poster(client, 'archiver', {}, id_depot=1)
    poster(client, 'ajouter', {'periode': PERIODE_2025, 'date_depot': '2026-05-20'})
    p = page(client)
    assert 'data-testid="declarations-avant-depot"' in p

    assert re.search(r'2072 — 2025 : changement de -600\s€ \(réponse du 10/06/2026, dépôt du 20/05/2026\)', p)
    assert '600,00' not in p

def test_l_ecran_des_exercices_dit_clos_pour_un_exercice_clos_et_renvoie_a_l_ecran(client, db_test):
    exercice(db_test, '2025-01-01', '2025-12-31', statut='clos')
    exercice(db_test, '2026-01-01', '2026-12-31', statut='ouvert')
    r = client.get('/comptabilite/socle', query_string={'id_societe': SOC})
    p = r.get_data(as_text=True)
    assert r.status_code == 200
    ligne_clos = re.search(r'<tr[^>]*>(?:(?!</tr>).)*EX-SOC-EC-2025-01-01.*?</tr>', p, re.S).group(0)
    ligne_ouvert = re.search(r'<tr[^>]*>(?:(?!</tr>).)*EX-SOC-EC-2026-01-01.*?</tr>', p, re.S).group(0)
    assert re.search(r'badge bg-dark">\s*Clos\s*</span>', ligne_clos) and 'Prêt' not in ligne_clos.split('<form')[0]
    assert re.search(r'badge bg-success">\s*Prêt\s*</span>', ligne_ouvert)
    assert f'href="{URL}?id_societe={SOC}"' in p

@pytest.mark.parametrize('centimes, attendu', [
    (60050, '601 €'), (60150, '602 €'), (60049, '600 €'), (50, '1 €'), (49, 'moins de 1 €'), (1, 'moins de 1 €'),
    (-1, 'moins de 1 €'), (0, '0 €'), (-60050, '-601 €'), (123456789, '1 234 568 €'), (99, '1 €')])
def test_c7_l_arrondi_de_l_ecran_est_demi_haut_et_jamais_zero_pour_un_montant_non_nul(centimes, attendu):
    from routes.comptabilite import _euros_entiers
    assert _euros_entiers(centimes) == attendu
