# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
from datetime import date

import pytest

import routes.comptabilite_import as route
from db import avis_taxe_fonciere as atf
from db import methode_taxe_fonciere as mtf
from tests.ec1a_outils import bien as semer_bien
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture, sql
from tests.ec1a_outils import societe as semer_societe

SOC = 'SOC-TF'
SOC_IR = 'SOC-IR'
EX_26 = 'EX-SOC-TF-2026-07-01'
URL = '/comptabilite/taxe-fonciere'
T12 = ("Cette société n'est pas concernée : cet écran ne vaut que pour une société à l'IS dont l'exercice ne finit pas le "
       "31/12. Charge entière de l'année, rien à répartir.")
T17 = "Méthode enregistrée pour l'exercice du 01/07/2026 au 30/06/2027."
INCONNUE = "Méthode inconnue : choisissez l'année entière ou 6 mois + 6 mois."

def ecrire(db, fonction, *args, **kwargs):
    """Documentation retirée de la version publique."""
    conn = lecture(db)
    try:
        resultat = fonction(conn, *args, **kwargs)
        conn.commit()
        return resultat
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

@pytest.fixture
def jour(monkeypatch):
    monkeypatch.setattr(route, '_aujourdhui', lambda: date(2026, 12, 7))

def semer(db):
    """Documentation retirée de la version publique."""
    semer_societe(db, SOC, regime='IS', regime_2026='2065-IS', cloture='30/06')
    for debut, fin, statut in (('2023-07-01', '2024-06-30', 'clos'), ('2024-07-01', '2025-06-30', 'clos'),
                               ('2025-07-01', '2026-06-30', 'clos'), ('2026-07-01', '2027-06-30', 'ouvert')):
        semer_exercice(db, debut, fin, statut=statut, id_societe=SOC)
    semer_bien(db, 'BIEN-TF', SOC)
    for annee, montant in ((2024, '10 240,01'), (2025, '10 650,00'), (2026, '11 090,03')):
        ecrire(db, atf.saisir_avis, SOC, {'annee': str(annee), 'id_bien': '', 'montant': montant,
                                         'date_avis': '%d-08-31' % annee, 'date_reception': '%d-09-05' % annee,
                                         'date_mise_en_recouvrement': '%d-08-31' % annee, 'source': 'Pièce de test'})
    semer_societe(db, SOC_IR, regime='IR', regime_2026='2072-IR', cloture='')
    semer_exercice(db, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC_IR)

def compte(db, table):
    return sql(db, 'SELECT COUNT(*) FROM %s' % table)[0][0]

def etat(db):
    return compte(db, 'methode_taxe_fonciere'), compte(db, 'journal_audit'), compte(db, 'avis_taxe_fonciere')

def poster(app_test, id_societe=SOC, id_exercice=EX_26, methode='annee_entiere', imputation='', **options):
    return app_test.post(URL, data={'geste': 'methode', 'id_societe': id_societe, 'id_exercice': id_exercice,
                                    'methode': methode, 'imputation': imputation}, **options)

def texte(reponse):
    return html.unescape(reponse.get_data(as_text=True))

def test_le_geste_ecrit_la_methode_et_redirige_sans_saisir_d_avis(app_test, db_test, jour):
    semer(db_test)
    avant = etat(db_test)
    reponse = poster(app_test)
    assert reponse.status_code == 302
    assert URL in reponse.headers['Location'] and 'id_societe=' + SOC in reponse.headers['Location']
    conn = lecture(db_test)
    try:
        assert mtf.lire_methodes(conn, SOC)[EX_26]['methode'] == 'annee_entiere'
    finally:
        conn.close()
    apres = etat(db_test)
    assert apres[0] == avant[0] + 1 and apres[1] == avant[1] + 1 and apres[2] == avant[2]

def test_le_message_dit_les_dates_de_l_exercice(app_test, db_test, jour):
    semer(db_test)
    reponse = poster(app_test, follow_redirects=True)
    assert reponse.status_code == 200
    assert T17 in texte(reponse)

def test_methode_inconnue_refusee_sans_rien_ecrire(app_test, db_test, jour):
    semer(db_test)
    avant = etat(db_test)
    reponse = poster(app_test, methode='trimestrielle')
    assert reponse.status_code == 422
    assert INCONNUE in texte(reponse)
    assert etat(db_test) == avant

def test_societe_non_concernee_refus_exact_sans_rien_ecrire(app_test, db_test, jour):
    semer(db_test)
    ex_ir = sql(db_test, 'SELECT id_exercice FROM exercices_comptables WHERE id_societe = ?', (SOC_IR,))[0][0]
    avant = etat(db_test)
    reponse = poster(app_test, id_societe=SOC_IR, id_exercice=ex_ir)
    assert reponse.status_code == 422
    assert T12 in texte(reponse)
    assert etat(db_test) == avant

def test_saisie_identique_n_ecrit_aucune_ligne_de_plus(app_test, db_test, jour):
    semer(db_test)
    assert poster(app_test).status_code == 302
    apres_premiere = etat(db_test)
    reponse = poster(app_test, follow_redirects=True)
    assert reponse.status_code == 200 and T17 in texte(reponse)
    assert etat(db_test) == apres_premiere
