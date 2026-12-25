# -*- coding: utf-8 -*-
"""Documentation retirée de la version publique."""
import html
import re
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

import routes.comptabilite_import as route
from db import avis_taxe_fonciere as atf
from db import methode_taxe_fonciere as mtf
from tests.ec1a_outils import bien as semer_bien
from tests.ec1a_outils import exercice as semer_exercice
from tests.ec1a_outils import formulaires_rendus, lecture
from tests.ec1a_outils import societe as semer_societe

SOC = 'SOC-TF'
EX_23, EX_24, EX_25, EX_26 = ('EX-SOC-TF-2023-07-01', 'EX-SOC-TF-2024-07-01', 'EX-SOC-TF-2025-07-01', 'EX-SOC-TF-2026-07-01')
MONTANTS = {2023: '9 840,00', 2024: '10 240,01', 2025: '10 650,00', 2026: '11 090,03', 2027: '11 500,00'}
URL = '/comptabilite/taxe-fonciere?id_societe=%s' % SOC
CHAINE_A = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', None)]
CHAINE_A_RAN = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', 'report_a_nouveau')]
CHAINE_B = [(EX_23, 'annee_entiere', None), (EX_24, 'annee_entiere', None), (EX_25, 'six_six', None), (EX_26, 'six_six', None)]
T5 = ("Revenir au 6 mois + 6 mois après l'année entière va contre le plan comptable (art. 122-2 et 122-6) : "
      "le logiciel le calcule, mais votre cabinet doit le valider.")
T17 = "Méthode enregistrée pour l'exercice du 01/07/2026 au 30/06/2027."

def corps(reponse):
    return reponse.get_data(as_text=True)

def texte(fragment):
    """Documentation retirée de la version publique."""
    return re.sub(r'[ \t\r\n]+', ' ', html.unescape(re.sub(r'<[^>]+>', '', fragment))).strip()

def ecrire(db, fonction, *args, **kwargs):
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

def semer(db, methodes):
    semer_societe(db, SOC, regime='IS', regime_2026='2065-IS', cloture='30/06')
    for debut, fin, statut in (('2023-07-01', '2024-06-30', 'clos'), ('2024-07-01', '2025-06-30', 'clos'),
                               ('2025-07-01', '2026-06-30', 'clos'), ('2026-07-01', '2027-06-30', 'ouvert')):
        semer_exercice(db, debut, fin, statut=statut, id_societe=SOC)
    semer_bien(db, 'BIEN-TF', SOC)
    for annee, montant in MONTANTS.items():
        ecrire(db, atf.saisir_avis, SOC, {'annee': str(annee), 'id_bien': '', 'montant': montant,
                                         'date_avis': '%d-08-31' % annee, 'date_reception': '%d-09-05' % annee,
                                         'date_mise_en_recouvrement': '%d-08-31' % annee, 'source': 'Pièce de test'})
    for ident, methode, imputation in methodes:
        if imputation:
            ecrire(db, mtf.ecrire_methode, SOC, ident, methode, imputation)
        else:
            ecrire(db, mtf.ecrire_methode, SOC, ident, methode)

def carte(page, ident):
    """Documentation retirée de la version publique."""
    for morceau in page.split('data-testid="tf-exercice"')[1:]:
        if 'data-exercice="%s"' % ident in morceau[:120]:
            return morceau
    raise AssertionError('carte absente : %s' % ident)

def formulaire(page, ident):
    m = re.search(r'<form[^>]*data-testid="tf-formulaire-methode".*?</form>', carte(page, ident), re.S)
    assert m, 'formulaire de méthode absent : %s' % ident
    return m.group(0)

def radio(bloc, nom, valeur):
    m = re.search(r'<input[^>]*name="%s"[^>]*value="%s"[^>]*>' % (nom, valeur), bloc)
    assert m, 'radio absente : %s=%s' % (nom, valeur)
    return m.group(0)

def coche(bloc, nom, valeur):
    return re.search(r'\schecked(\s|>|=)', radio(bloc, nom, valeur)) is not None

def page(app_test):
    reponse = app_test.get(URL)
    assert reponse.status_code == 200
    return corps(reponse)

def test_chaine_a_imputation_dans_la_carte_de_2025_seulement(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    for ident in (EX_23, EX_24, EX_26):
        assert 'data-testid="tf-imputation"' not in carte(p, ident)
    assert 'data-testid="tf-imputation"' in formulaire(p, EX_25)
    assert 'data-testid="tf-retour-6-6"' not in p
    ae = texte(formulaire(p, EX_25))
    assert 'Où porter ce rattrapage' in ae and 'Dans le résultat de cet exercice' in ae
    assert "En report à nouveau, à l'ouverture" in ae and "effet sur l'IS à vérifier avec le cabinet" in ae
    assert 'art. 122-6' in ae and 'art. 122-3' in ae
    assert re.search(r'<details class="gl-aide">', formulaire(p, EX_25))

def test_chaine_a_methode_proposee_et_coches(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    assert 'proposée' in texte(formulaire(p, EX_26))
    assert 'proposée' not in texte(formulaire(p, EX_23))
    assert coche(formulaire(p, EX_23), 'methode', 'six_six') and not coche(formulaire(p, EX_23), 'methode', 'annee_entiere')
    assert coche(formulaire(p, EX_25), 'methode', 'annee_entiere') and not coche(formulaire(p, EX_25), 'methode', 'six_six')
    assert coche(formulaire(p, EX_26), 'methode', 'annee_entiere')
    assert 'la loi' in texte(formulaire(p, EX_23)) and 'méthode du cabinet' in texte(formulaire(p, EX_23))
    assert 'Méthode de cet exercice' in texte(formulaire(p, EX_23))

def test_chaine_b_bandeau_de_retour_dans_la_carte_de_2025_seulement(app_test, db_test, jour):
    semer(db_test, CHAINE_B)
    p = page(app_test)
    for ident in (EX_23, EX_24, EX_26):
        assert 'data-testid="tf-retour-6-6"' not in carte(p, ident)
    c = carte(p, EX_25)
    m = re.search(r'<div class="alert alert-warning" data-testid="tf-retour-6-6">(.*?)</div>', c, re.S)
    assert m and texte(m.group(1)) == T5
    assert 'data-testid="tf-imputation"' not in p

def test_chaine_a_report_a_nouveau_est_coche(app_test, db_test, jour):
    semer(db_test, CHAINE_A_RAN)
    f = formulaire(page(app_test), EX_25)
    assert coche(f, 'imputation', 'report_a_nouveau') and not coche(f, 'imputation', 'resultat')

def test_le_formulaire_rendu_se_poste_tel_quel(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    choisis = [c for action, c in formulaires_rendus(p)
               if ('geste', 'methode') in c and ('id_exercice', EX_26) in c]
    assert len(choisis) == 1
    couples = [(n, v) for n, v in choisis[0] if n not in ('methode', 'imputation')] + [('methode', 'six_six')]
    reponse = app_test.post('/comptabilite/taxe-fonciere', data=MultiDict(couples))
    assert reponse.status_code == 302
    conn = lecture(db_test)
    try:
        assert mtf.lire_methodes(conn, SOC)[EX_26]['methode'] == 'six_six'
    finally:
        conn.close()
    suivie = app_test.get(reponse.headers['Location'])
    assert suivie.status_code == 200
    assert T17 in html.unescape(corps(suivie))

def test_le_bouton_de_methode_est_a_contour(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    for ident in (EX_23, EX_24, EX_25, EX_26):
        m = re.search(r'<button[^>]*>\s*Enregistrer la méthode\s*</button>', formulaire(p, ident))
        assert m, ident
        classes = re.search(r'class="([^"]*)"', m.group(0)).group(1).split()
        assert 'btn-outline-primary' in classes and 'btn-primary' not in classes

def test_chaque_carte_porte_son_ancre(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    for ident in (EX_23, EX_24, EX_25, EX_26):
        assert re.search(r'<div class="card mb-3" id="exercice-%s" data-testid="tf-exercice" data-exercice="%s">' % (ident, ident), p)
