"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest
from bs4 import BeautifulSoup
from werkzeug.datastructures import MultiDict

from db import declarations_deposees as depots, revision_irl
from db.fiscal.moteur_ir import calculer_ir
from helpers import montant_fr
from tests.ec1a_outils import formulaires_rendus
from tests.ir1_outils import BIEN_A, SOC, annee_n, annee_n1, depense, semer_s_ir1, semer_societe, sql

LIBELLE_LIGNE = 'ligne des provisions pour charges de copropriété'

@pytest.fixture(autouse=True)
def _horloge_figee_avant_l_echeance(monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr(revision_irl, 'aujourdhui', lambda: date(annee_n(), 3, 1))

def page(app, annee, id_societe=SOC):
    reponse = app.get(f'/fiscal/2072/{id_societe}?annee={annee}')
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def carte(html):
    return BeautifulSoup(html, 'html.parser').find(id='fonds-travaux')

def formulaire_fonds(html, id_societe=SOC):
    trouves = [f for f in formulaires_rendus(html) if (f[0] or '').endswith(f'/fiscal/2072/{id_societe}/fonds-travaux')]
    assert len(trouves) == 1
    return trouves[0]

def remplir(champs, valeurs):
    """Documentation retirée de la version publique."""
    sortie = list(champs)
    for nom, valeur in valeurs.items():
        i = max((k for k, (n, _) in enumerate(sortie) if n == nom), default=None)
        assert i is not None, (nom, [n for n, _ in champs])
        sortie[i] = (nom, valeur)
    return sortie

def envoyer(app, action, champs, suivre=False):
    return app.post(action, data=MultiDict(champs), follow_redirects=suivre)

def flashs(app):
    with app.session_transaction() as session:
        return [tuple(m) for m in session.get('_flashes', [])]

def vider_flashs(app):
    with app.session_transaction() as session:
        session.pop('_flashes', None)

def parts(db):
    return dict(sql(db, "SELECT id_depense, part_fonds_travaux FROM depenses WHERE id_depense LIKE 'D-IR1-%'"))

def journal(db):
    return sql(db, "SELECT type_action, entite_type, entite_id FROM journal_audit WHERE type_action = 'part_fonds_travaux' "
                   "ORDER BY id_action")

def champ(html, nom):
    return BeautifulSoup(html, 'html.parser').find('input', attrs={'name': nom})

def test_la_carte_porte_une_ligne_par_depense_et_le_pont_en_lecture_seule(db_test, app_test):
    semer_s_ir1(db_test)
    html = page(app_test, annee_n1())
    c = carte(html)
    assert c is not None and c.get('data-testid') == 'fiscal-2072-fonds-travaux'
    lignes = c.find_all(attrs={'data-testid': 'fiscal-2072-fonds-ligne'})

    assert [l['data-id-depense'] for l in lignes] == ['D-IR1-04', 'D-IR1-03', 'D-IR1-02', 'D-IR1-01', 'D-IR1-05']
    dates = [l.find_all('td')[0].get_text(strip=True) for l in lignes]
    assert dates == sorted(dates, key=lambda d: d[::-1][:0] or (d[6:], d[3:5], d[:2]))
    pont = [l for l in lignes if l['data-id-depense'] == 'D-IR1-05'][0]
    assert pont.find('input') is None
    assert 'créée depuis la régularisation : sans fonds de travaux' in pont.get_text(' ', strip=True)
    assert champ(html, 'part_D-IR1-01')['value'] == '70,03'
    assert champ(html, 'part_D-IR1-02')['value'] == ''
    assert champ(html, 'montant_vu_D-IR1-01')['value'] == '61001'
    assert champ(html, 'part_D-IR1-05') is None
    assert 'force-print' not in str(c)
    assert c.find(attrs={'data-testid': 'fiscal-2072-fonds-total'}).get_text(strip=True) == montant_fr(14000)

def test_pas_de_carte_sans_depense_de_copropriete(db_test, app_test):
    semer_societe(db_test)
    assert carte(page(app_test, annee_n())) is None

def test_le_point_provisoire_mene_a_la_carte_et_la_page_est_provisoire(db_test, app_test):
    semer_s_ir1(db_test)
    html = page(app_test, annee_n1())
    soup = BeautifulSoup(html, 'html.parser')
    alerte = soup.find(attrs={'data-testid': 'fiscal-2072-alerte-provisoire', 'data-alerte': 'part_fonds_travaux_non_saisie'})
    assert alerte is not None
    lien = alerte.find('a', attrs={'data-testid': 'fiscal-2072-lien-provisoire'})
    assert lien.get_text(strip=True) == 'Renseigner le fonds de travaux'
    assert lien['href'] == f'/fiscal/2072/{SOC}?annee={annee_n1()}#fonds-travaux'
    assert 'data-testid="fiscal-2072-provisoire">PROVISOIRE</span>' in html
    suite = app_test.get(lien['href'].split('#')[0])
    assert suite.status_code == 200 and carte(suite.get_data(as_text=True)) is not None
    ok = page(app_test, annee_n())
    assert 'part_fonds_travaux_non_saisie' not in ok

def test_saisie_rejouee_depuis_le_html_csrf_actif_aller_retour(db_test, app_test):
    semer_s_ir1(db_test)
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    assert dict(champs)['csrf_token'] and dict(champs)['annee'] == str(annee_n1())
    envoi = remplir(champs, {'part_D-IR1-02': '45,51', 'part_D-IR1-04': '45,49'})
    app_test.application.config['WTF_CSRF_ENABLED'] = True
    try:
        sans_jeton = [(n, v) for n, v in envoi if n != 'csrf_token']
        assert envoyer(app_test, action, sans_jeton).status_code == 400
        assert parts(db_test)['D-IR1-02'] is None and journal(db_test) == []
        reponse = envoyer(app_test, action, envoi)
    finally:
        app_test.application.config['WTF_CSRF_ENABLED'] = False
    assert reponse.status_code == 302 and reponse.headers['Location'].endswith(f'?annee={annee_n1()}#fonds-travaux')
    assert parts(db_test)['D-IR1-02'] == 4551 and parts(db_test)['D-IR1-04'] == 4549
    assert parts(db_test)['D-IR1-01'] == 7003
    assert len(journal(db_test)) == 2
    assert calculer_ir(SOC, annee_n1())['lignes']['229'] == 184901
    assert ('success', 'Parts du fonds de travaux enregistrées : la ligne des provisions pour charges de copropriété est '
                       'mise à jour.') in flashs(app_test)
    html = page(app_test, annee_n1())
    assert champ(html, 'part_D-IR1-02')['value'] == '45,51' and champ(html, 'part_D-IR1-04')['value'] == '45,49'
    assert 'part_fonds_travaux_non_saisie' not in html and 'PROVISOIRE' not in carte(html).get_text()

def test_vider_un_champ_remet_la_part_a_null_et_le_point_revient(db_test, app_test):
    semer_s_ir1(db_test, annee_n1_parts_b={'D-IR1-02': 4551, 'D-IR1-04': 4549})
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    assert envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': ''})).status_code == 302
    assert parts(db_test)['D-IR1-02'] is None
    c = calculer_ir(SOC, annee_n1())
    assert [p['code'] for p in c['temoins']['alertes_provisoires'] if p['code'] == 'part_fonds_travaux_non_saisie'] \
        == ['part_fonds_travaux_non_saisie']

def test_saisie_a_zero_est_acceptee_et_leve_le_point(db_test, app_test):
    semer_s_ir1(db_test)
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    envoi = remplir(champs, {'part_D-IR1-02': '0', 'part_D-IR1-04': '0,00'})
    assert envoyer(app_test, action, envoi).status_code == 302
    assert parts(db_test)['D-IR1-02'] == 0 and parts(db_test)['D-IR1-04'] == 0
    assert calculer_ir(SOC, annee_n1())['lignes']['229'] == 194001
    assert 'part_fonds_travaux_non_saisie' not in page(app_test, annee_n1())

def _refus(db_test, app_test, modifs, attendu, apres_page=None):
    """Documentation retirée de la version publique."""
    avant = (parts(db_test), journal(db_test))
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    if apres_page:
        apres_page()
    vider_flashs(app_test)
    reponse = envoyer(app_test, action, remplir(champs, modifs))
    assert reponse.status_code == 200
    html = reponse.get_data(as_text=True)
    assert attendu in BeautifulSoup(html, 'html.parser').get_text(' ', strip=True)
    for nom, valeur in modifs.items():
        assert champ(html, nom)['value'] == valeur
    return avant, html

def test_refus_illisible_reaffiche_rempli_et_rien_n_est_ecrit(db_test, app_test):
    semer_s_ir1(db_test)
    avant, _ = _refus(db_test, app_test, {'part_D-IR1-02': 'abc', 'part_D-IR1-04': '45,49'}, "n'est pas un montant lisible")
    assert (parts(db_test), journal(db_test)) == avant

def test_refus_negative(db_test, app_test):
    semer_s_ir1(db_test)
    avant, _ = _refus(db_test, app_test, {'part_D-IR1-02': '-5'}, 'ne peut pas être négative')
    assert (parts(db_test), journal(db_test)) == avant

def test_refus_superieure_au_montant_et_bord_egal(db_test, app_test):
    semer_s_ir1(db_test)
    avant, _ = _refus(db_test, app_test, {'part_D-IR1-02': '433,38'}, 'dépasse le montant de la dépense')
    assert (parts(db_test), journal(db_test)) == avant
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    assert envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': '433,37'})).status_code == 302
    assert parts(db_test)['D-IR1-02'] == 43337

def test_refus_page_perimee_si_le_montant_a_change(db_test, app_test):
    semer_s_ir1(db_test)

    def changer():
        sql(db_test, "UPDATE depenses SET montant = 43338 WHERE id_depense = 'D-IR1-02'")
    avant, _ = _refus(db_test, app_test, {'part_D-IR1-04': '45,49'}, 'a changé depuis l\'affichage', apres_page=changer)
    assert parts(db_test) == avant[0] and journal(db_test) == []

def test_refus_depense_d_une_autre_societe_et_ligne_du_pont(db_test, app_test):
    semer_s_ir1(db_test)
    semer_societe(db_test, id_soc='SOC-AUTRE', biens=('BX-IR1',))
    depense(db_test, 'D-IR1-99', f'{annee_n1()}-03-03', 'BX-IR1', 10000, id_soc='SOC-AUTRE')
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    etranger = champs + [('id_depense', 'D-IR1-99'), ('montant_vu_D-IR1-99', '10000'), ('part_D-IR1-99', '10,00')]
    reponse = envoyer(app_test, action, etranger)
    assert reponse.status_code == 200 and parts(db_test)['D-IR1-99'] is None
    pont = champs + [('id_depense', 'D-IR1-05'), ('montant_vu_D-IR1-05', '3001'), ('part_D-IR1-05', '10,00')]
    vider_flashs(app_test)
    reponse = envoyer(app_test, action, pont)
    assert reponse.status_code == 200
    assert 'créée depuis une régularisation de charges' in BeautifulSoup(reponse.get_data(as_text=True),
                                                                          'html.parser').get_text(' ', strip=True)
    assert parts(db_test)['D-IR1-05'] is None and journal(db_test) == []

def test_refus_societe_hors_ir(db_test, app_test):
    semer_societe(db_test, id_soc='SOC-IS', biens=('BIS',), regime='IS')
    reponse = app_test.post('/fiscal/2072/SOC-IS/fonds-travaux', data={'annee': str(annee_n1())})
    assert reponse.status_code == 302 and journal(db_test) == []

def _deposer(db, annee, nature='2072', date_depot=None, rectificative=0):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        depots.ajouter(conn, SOC, nature, f'{annee}-01-01', f'{annee}-12-31', date_depot or f'{annee + 1}-04-14',
                       rectificative=rectificative, aujourdhui=date(annee + 1, 6, 1), maintenant='2027-06-01 10:00:00')
        conn.commit()
    finally:
        conn.close()

def test_annee_deposee_le_message_d_ecart_est_celui_de_la_spec_et_rien_n_est_modifie(db_test, app_test):
    semer_s_ir1(db_test)
    _deposer(db_test, annee_n1())
    avant_depots = sql(db_test, 'SELECT * FROM declarations_deposees')
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': '45,51', 'part_D-IR1-04': '45,49'}))

    attendu = (f"La 2072 de {annee_n1()} (déposée le 14/04/{annee_n1() + 1}) change : revenu net {montant_fr(1481999)} → "
               f"{montant_fr(1491099)} (écart {montant_fr(9100)}). Rien n'est envoyé. Si la ligne des provisions pour charges de "
               "copropriété déposée comprenait ce fonds de travaux : le logiciel propose de les réintégrer en ligne 230 de "
               f"{annee_n1() + 1} : la question sur le fonds de travaux est posée sur la page de {annee_n1() + 1} (de nouveau, "
               "si vous aviez répondu « elle l'excluait »). La correction d'une déclaration déposée passe en principe par une "
               f"déclaration rectificative de {annee_n1()} : à trancher avec le cabinet. Jamais les deux.")
    avertissements = [m for c, m in flashs(app_test) if c == 'warning']
    assert avertissements == [attendu]
    assert 'certain' not in attendu.lower()
    assert sql(db_test, 'SELECT * FROM declarations_deposees') == avant_depots
    assert parts(db_test)['D-IR1-02'] == 4551

def test_annee_non_deposee_aucun_message_d_ecart(db_test, app_test):
    semer_s_ir1(db_test)
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': '45,51', 'part_D-IR1-04': '45,49'}))
    assert [m for c, m in flashs(app_test) if c == 'warning'] == []

def test_annee_deposee_saisie_sans_effet_sur_le_revenu_aucun_message(db_test, app_test):
    semer_s_ir1(db_test)
    _deposer(db_test, annee_n1())
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': '0', 'part_D-IR1-04': '0'}))
    assert [m for c, m in flashs(app_test) if c == 'warning'] == []

def test_la_page_d_une_annee_deposee_porte_le_paragraphe_d_ecart(db_test, app_test):
    semer_s_ir1(db_test)
    _deposer(db_test, annee_n1())
    c = carte(page(app_test, annee_n1()))
    p = c.find(attrs={'data-testid': 'fiscal-2072-fonds-ecart-depose'})
    texte = p.get_text(' ', strip=True)
    assert f'Déclaration de {annee_n1()} déposée le 14/04/{annee_n1() + 1}' in texte
    assert f'exclut {montant_fr(14000)} de cotisation au fonds de travaux' in texte
    assert f"de les réintégrer en ligne 230 de {annee_n1() + 1}" in texte
    assert 'à trancher avec le cabinet. Jamais les deux. Aucune déclaration n\'est déposée par le logiciel.' in texte
    assert 'certain' not in texte.lower()
    sans = carte(page(app_test, annee_n()))
    assert sans.find(attrs={'data-testid': 'fiscal-2072-fonds-ecart-depose'}) is None

def test_personne_physique_ou_indivision_2044(db_test, app_test):
    semer_s_ir1(db_test)
    sql(db_test, "UPDATE societes SET forme_juridique = 'Indivision' WHERE id_societe = ?", (SOC,))
    _deposer(db_test, annee_n1(), nature='2044')
    html = page(app_test, annee_n1())
    assert 'Compléments de la 2044' in html
    c = carte(html)
    assert c is not None
    assert 'Déclaration de' in c.get_text(' ', strip=True) and 'déposée le 14/04/' in c.get_text(' ', strip=True)
    action, champs = formulaire_fonds(html)
    envoyer(app_test, action, remplir(champs, {'part_D-IR1-02': '45,51', 'part_D-IR1-04': '45,49'}))
    assert [m for c2, m in flashs(app_test) if c2 == 'warning'][0].startswith(f'La 2044 de {annee_n1()} (déposée le')

def test_r1_2_date_changee_vers_une_annee_deposee_entre_affichage_et_envoi_rien_n_est_ecrit(db_test, app_test):
    semer_s_ir1(db_test)
    _deposer(db_test, annee_n1())
    html = page(app_test, annee_n())
    action, champs = formulaire_fonds(html)

    sql(db_test, "UPDATE depenses SET date_depense = ? WHERE id_depense = 'D-IR1-12'", (f'{annee_n1()}-12-30',))
    revenu_n1_avant = calculer_ir(SOC, annee_n1())['lignes']['261']
    avant = parts(db_test)
    reponse = envoyer(app_test, action, remplir(champs, {'part_D-IR1-12': '80,00', 'part_D-IR1-11': '40,00'}))
    assert reponse.status_code == 200
    refus = reponse.get_data(as_text=True).replace('&#39;', "'")
    assert (f"La dépense D-IR1-12 est datée de {annee_n1()}, pas de {annee_n()} : sa date a changé depuis l'affichage. Rien "
            f"n'est enregistré. Rechargez la page de {annee_n()} ; pour saisir la part de cette dépense, ouvrez la page de "
            f"{annee_n1()}.") in refus
    assert 'cabinet' not in refus.split('La dépense D-IR1-12 est datée')[1][:300]
    assert parts(db_test) == avant
    assert calculer_ir(SOC, annee_n1())['lignes']['261'] == revenu_n1_avant
    assert journal(db_test) == []

def test_le_geste_de_la_preparation_fiscale_mene_a_la_page_qui_porte_le_point(db_test, app_test):
    from services.preparation_fiscale_gestes import geste_donnee_base
    semer_s_ir1(db_test)
    (point,) = [a for a in calculer_ir(SOC, annee_n1())['temoins']['alertes_provisoires']
                if a['code'] == 'part_fonds_travaux_non_saisie']
    url = geste_donnee_base(point, SOC, annee_n1())['url']
    reponse = app_test.get(url.split('#')[0])
    corps = reponse.get_data(as_text=True)
    assert reponse.status_code == 200
    assert 'data-a-faire="part_fonds_travaux"' in corps and 'Pour lever le point' in corps
    assert carte(corps) is not None

def test_t_fr_la_carte_saisit_la_part_d_une_facture_repartie(db_test, app_test):
    semer_societe(db_test)
    sql(db_test, "INSERT INTO factures_reparties (id_facture, date_paiement, categorie, montant_total, id_societe_payeuse, cle) "
                 "VALUES ('FR-T1', ?, 'Charges de copropriété', 50000, ?, 'montants')", (f'{annee_n()}-06-06', SOC))
    for ident, bien, montant, rang in (('D-FR-1', BIEN_A, 30000, 1), ('D-FR-2', 'BB-IR1', 20000, 2)):
        sql(db_test, "INSERT INTO depenses (id_depense, date_depense, categorie, libelle, montant, id_societe, id_bien, "
                     "recuperable, archive, id_facture_repartie, rang_repartition) VALUES (?, ?, 'Charges de copropriété', 'x', "
                     "?, ?, ?, 0, 0, 'FR-T1', ?)", (ident, f'{annee_n()}-06-06', montant, SOC, bien, rang))
    html = page(app_test, annee_n())
    assert champ(html, 'part_D-FR-1') is not None and champ(html, 'part_D-FR-2') is not None
    action, champs = formulaire_fonds(html)
    reponse = envoyer(app_test, action, remplir(champs, {'part_D-FR-1': '50,00', 'part_D-FR-2': '0,00'}))
    assert reponse.status_code == 302
    assert dict(sql(db_test, "SELECT id_depense, part_fonds_travaux FROM depenses WHERE id_depense LIKE 'D-FR-%'")) == {'D-FR-1': 5000, 'D-FR-2': 0}
    assert calculer_ir(SOC, annee_n())['lignes']['229'] == 45000
    html = page(app_test, annee_n())
    assert 'part_fonds_travaux_non_saisie' not in html and champ(html, 'part_D-FR-1')['value'] == '50,00'

def test_les_textes_du_lot_nomment_la_ligne_par_son_libelle(db_test, app_test):
    semer_s_ir1(db_test)
    html = page(app_test, annee_n1())
    blocs = [str(carte(html)), BeautifulSoup(html, 'html.parser').find(
        attrs={'data-alerte': 'part_fonds_travaux_non_saisie'}).get_text(' ', strip=True)]
    for texte in blocs:
        assert 'ligne 14' not in texte and 'ligne 15' not in texte
    assert LIBELLE_LIGNE in blocs[0] and LIBELLE_LIGNE in blocs[1]

def test_s6_part_nulle_requalifiee_en_copropriete_reste_provisoire_et_a_renseigner(db_test, app_test):
    """Documentation retirée de la version publique."""
    semer_societe(db_test)
    depense(db_test, 'D-IR1-S6', f'{annee_n()}-03-10', BIEN_A, 20000, None, categorie='Autre')
    avant = page(app_test, annee_n())
    assert 'part_fonds_travaux_non_saisie' not in avant
    reponse = app_test.post('/depenses/D-IR1-S6/modifier', data={'categorie': 'Charges de copropriété'})
    assert reponse.status_code == 302, reponse.get_data(as_text=True)[:400]
    assert sql(db_test, "SELECT categorie, part_fonds_travaux FROM depenses WHERE id_depense = 'D-IR1-S6'") == \
        [('Charges de copropriété', None)]
    html = page(app_test, annee_n())
    assert 'data-testid="fiscal-2072-provisoire">PROVISOIRE</span>' in html
    alerte = BeautifulSoup(html, 'html.parser').find(
        attrs={'data-testid': 'fiscal-2072-alerte-provisoire', 'data-alerte': 'part_fonds_travaux_non_saisie'})
    assert alerte is not None
    assert alerte.find('a', attrs={'data-testid': 'fiscal-2072-lien-provisoire'}) is not None

def test_ra1_annee_deposee_part_deplacee_entre_immeubles_message(db_test, app_test):
    """Documentation retirée de la version publique."""
    semer_s_ir1(db_test)
    _deposer(db_test, annee_n1())
    action, champs = formulaire_fonds(page(app_test, annee_n1()))
    vider_flashs(app_test)
    envoyer(app_test, action, remplir(champs, {'part_D-IR1-01': '0', 'part_D-IR1-02': '70,03'}))
    avertissements = [m for c, m in flashs(app_test) if c == 'warning']
    assert avertissements == [
        f"La 2072 de {annee_n1()} (déposée le 14/04/{annee_n1() + 1}) change : ligne des provisions pour charges de copropriété "
        f"modifiée pour au moins un immeuble, revenu net inchangé ({montant_fr(1481999)}). Rien n'est envoyé. Si la ligne des "
        "provisions pour charges de copropriété déposée comprenait ce fonds de travaux : le logiciel propose de les réintégrer en "
        f"ligne 230 de {annee_n1() + 1} : la question sur le fonds de travaux est posée sur la page de {annee_n1() + 1} (de "
        "nouveau, si vous aviez répondu « elle l'excluait »). La correction d'une déclaration déposée passe en principe par une "
        f"déclaration rectificative de {annee_n1()} : à trancher avec le cabinet. Jamais les deux."]
    assert parts(db_test)['D-IR1-01'] == 0 and parts(db_test)['D-IR1-02'] == 7003

def test_rb2_part_negative_semee_affichee_moins_0_05(db_test, app_test):
    """Documentation retirée de la version publique."""
    from db.fonds_travaux_copro import NOMS_DECLENCHEURS_BORNE
    semer_s_ir1(db_test, avec_n1=False)
    for nom in NOMS_DECLENCHEURS_BORNE:
        sql(db_test, f"DROP TRIGGER {nom}")
    sql(db_test, "UPDATE depenses SET part_fonds_travaux = -5 WHERE id_depense = 'D-IR1-12'")
    html = page(app_test, annee_n())
    assert champ(html, 'part_D-IR1-12')['value'] == '-0,05'
