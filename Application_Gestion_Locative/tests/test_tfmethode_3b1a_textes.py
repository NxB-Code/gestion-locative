# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import re
from datetime import date

import pytest

import routes.comptabilite_import as route
from db import avis_taxe_fonciere as atf
from db import methode_taxe_fonciere as mtf
from tests.ec1a_outils import bien as semer_bien
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import lecture
from tests.ec1a_outils import societe as semer_societe

SOC = 'SOC-TF'
SOC_IR = 'SOC-IR'
EX_23, EX_24, EX_25 = ('EX-SOC-TF-2023-07-01', 'EX-SOC-TF-2024-07-01', 'EX-SOC-TF-2025-07-01')
MONTANTS = {2023: '9 840,00', 2024: '10 240,01', 2025: '10 650,00', 2026: '11 090,03', 2027: '11 500,00'}
URL = '/comptabilite/taxe-fonciere'
T10 = "Charge entière de l'année, rien à répartir : cet écran ne concerne qu'une société à l'IS dont l'exercice ne finit pas le 31/12."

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

def champs_avis(annee='2024', montant='12 000,00', **plus):
    base = {'annee': annee, 'id_bien': '', 'montant': montant, 'date_avis': '%s-08-01' % annee,
            'date_reception': '', 'date_mise_en_recouvrement': '%s-09-15' % annee, 'source': 'Pièce de test'}
    base.update(plus)
    return base

@pytest.fixture
def jour(monkeypatch):
    monkeypatch.setattr(route, '_aujourdhui', lambda: date(2026, 12, 7))

def semer(db, methodes):
    """Documentation retirée de la version publique."""
    semer_societe(db, SOC, regime='IS', regime_2026='2065-IS', cloture='30/06')
    for debut, fin, statut in (('2023-07-01', '2024-06-30', 'clos'), ('2024-07-01', '2025-06-30', 'clos'),
                               ('2025-07-01', '2026-06-30', 'clos'), ('2026-07-01', '2027-06-30', 'ouvert')):
        semer_exercice(db, debut, fin, statut=statut, id_societe=SOC)
    semer_bien(db, 'BIEN-TF', SOC)
    for annee, montant in MONTANTS.items():
        ecrire(db, atf.saisir_avis, SOC, champs_avis(str(annee), montant, date_avis='%d-08-31' % annee,
                                                    date_reception='%d-09-05' % annee,
                                                    date_mise_en_recouvrement='%d-08-31' % annee))
    for ident, methode, imputation in methodes:
        if imputation:
            ecrire(db, mtf.ecrire_methode, SOC, ident, methode, imputation)
        else:
            ecrire(db, mtf.ecrire_methode, SOC, ident, methode)

METHODES_A = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', None)]

def texte(fragment):
    return html.unescape(re.sub(r'<[^>]+>', '', fragment))

def page_is(app_test, db_test):
    semer(db_test, METHODES_A)
    reponse = app_test.get('%s?id_societe=%s' % (URL, SOC))
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def test_titre_page_et_fil_disent_taxe_fonciere(app_test, db_test, jour):
    page = page_is(app_test, db_test)
    titre = re.search(r'<title>(.*?)</title>', page, re.S)
    assert titre and texte(titre.group(1)).strip().startswith('Taxe foncière')
    assert '6 + 6' not in texte(titre.group(1))
    fil = re.search(r'<li class="breadcrumb-item active" aria-current="page">(.*?)</li>', page, re.S)
    assert fil and texte(fil.group(1)).strip() == 'Taxe foncière'

    assert 'Taxe foncière 6 + 6' not in texte(page)

def test_badge_traitement_incertain_et_compte_a_confirmer(app_test, db_test, jour):
    page = page_is(app_test, db_test)
    badge = re.search(r'data-testid="traitement-incertain"[^>]*>(.*?)</span>', page, re.S)
    assert badge and texte(badge.group(1)).strip() == 'incertain'
    comptes = re.findall(r'data-testid="tf-compte"[^>]*>(.*?)</p>', page, re.S)
    assert comptes
    for contenu in comptes:
        assert 'à confirmer avec le cabinet' in texte(contenu)
    assert 'question 33' not in texte(page)

def test_t10_sur_une_societe_a_l_ir(app_test, db_test, jour):
    page_is_texte = texte(page_is(app_test, db_test))
    semer_societe(db_test, SOC_IR, regime='IR', regime_2026='2072-IR', cloture='')
    semer_exercice(db_test, '2026-01-01', '2026-12-31', statut='ouvert', id_societe=SOC_IR)
    reponse = app_test.get('%s?id_societe=%s' % (URL, SOC_IR))
    assert reponse.status_code == 200
    page = reponse.get_data(as_text=True)
    bloc = re.search(r'data-testid="tf-rien-a-repartir"[^>]*>(.*?)</div>', page, re.S)
    assert bloc and texte(bloc.group(1)).strip() == T10

    assert T10 not in page_is_texte
