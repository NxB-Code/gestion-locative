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
EX_23, EX_24, EX_25, EX_26 = ('EX-SOC-TF-2023-07-01', 'EX-SOC-TF-2024-07-01', 'EX-SOC-TF-2025-07-01', 'EX-SOC-TF-2026-07-01')
MONTANTS = {2023: '9 840,00', 2024: '10 240,01', 2025: '10 650,00', 2026: '11 090,03', 2027: '11 500,00'}
URL = '/comptabilite/taxe-fonciere?id_societe=%s' % SOC
CHAINE_A = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', None)]
CHAINE_B = [(EX_23, 'annee_entiere', None), (EX_24, 'annee_entiere', None), (EX_25, 'six_six', None), (EX_26, 'six_six', None)]
CHAINE_ENTIERE = [(EX_23, 'annee_entiere', None), (EX_24, 'annee_entiere', None), (EX_25, 'annee_entiere', None)]
T6 = 'Choisissez celle du cabinet ci-dessus.'
T21 = "Report à nouveau sans objet ici : cet exercice n'a aucun rattrapage à porter."

def eur(centimes):
    """Documentation retirée de la version publique."""
    signe = '-' if centimes < 0 else ''
    entier, reste = divmod(abs(centimes), 100)
    return '%s%s,%02d €' % (signe, '{:,}'.format(entier).replace(',', ' '), reste)

def texte(fragment):
    """Documentation retirée de la version publique."""
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', fragment))).strip()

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

def page(app_test):
    reponse = app_test.get(URL)
    assert reponse.status_code == 200
    return reponse.get_data(as_text=True)

def carte(p, ident):
    """Documentation retirée de la version publique."""
    for morceau in p.split('data-testid="tf-exercice"')[1:]:
        if 'data-exercice="%s"' % ident in morceau[:120]:
            return morceau
    raise AssertionError('carte absente : %s' % ident)

def rangee(bloc, testid):
    """Documentation retirée de la version publique."""
    m = re.search(r'<tr[^>]*data-testid="%s"[^>]*>.*?</tr>' % re.escape(testid), bloc, re.S)
    return m.group(0) if m else None

def dit(p, ident, testid):
    r = rangee(carte(p, ident), testid)
    assert r is not None, 'rangée absente : %s %s' % (ident, testid)
    return texte(r)

def test_oracle_a_rattrapage_et_libelles(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    t = dit(p, EX_25, 'tf-rattrapage')
    assert 'Rattrapage du changement de méthode' in t and eur(532500) in t
    assert ('La dette au 30/06/2025 passe de %s à %s : %s de plus, une seule fois.'
            % (eur(532500), eur(1065000), eur(532500))) in t
    assert dit(p, EX_25, 'tf-part-n').startswith('Taxe 2026 entière (charge à payer)')
    assert rangee(carte(p, EX_25), 'tf-r032') is None
    assert dit(p, EX_23, 'tf-r032').startswith('Pour comparer : taxe 2024 entière')
    assert rangee(carte(p, EX_23), 'tf-rattrapage') is None
    assert rangee(carte(p, EX_24), 'tf-rattrapage') is None
    for ident in (EX_23, EX_24, EX_25, EX_26):
        assert dit(p, ident, 'tf-charge').startswith("Charge de l'exercice")

def test_comparaisons_seulement_en_six_six(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    p = page(app_test)
    for ident in (EX_23, EX_24):
        assert dit(p, ident, 'tf-ecart-resultat').startswith("Écart de résultat avec l'année entière")
        assert dit(p, ident, 'tf-ecart-bilan').startswith("Écart de bilan avec l'année entière, à cette clôture")
    for testid in ('tf-r032', 'tf-ecart-resultat', 'tf-ecart-bilan'):
        assert rangee(carte(p, EX_25), testid) is None
        assert rangee(carte(p, EX_26), testid) is None

def test_oracle_b_rattrapage_negatif(app_test, db_test, jour):
    semer(db_test, CHAINE_B)
    p = page(app_test)
    t = dit(p, EX_25, 'tf-rattrapage')
    assert eur(-532500) in t
    assert ('passe de %s à %s : %s de moins, une seule fois.' % (eur(1065000), eur(532500), eur(532500))) in t
    assert 'de plus' not in t

def test_aucune_methode(app_test, db_test, jour):
    semer(db_test, [])
    p = page(app_test)
    m = re.search(r'<td[^>]*data-testid="tf-raison"[^>]*>(.*?)</td>', carte(p, EX_23), re.S)
    assert m is not None, 'cellule absente : %s tf-raison' % EX_23
    t = texte(m.group(1))
    assert t.endswith(T6) and len(t) > len(T6)
    assert 'data-testid="tf-rattrapage"' not in p

def test_imputation_sans_objet(app_test, db_test, jour):
    semer(db_test, [(EX_23, 'annee_entiere', None), (EX_24, 'annee_entiere', 'report_a_nouveau'), (EX_25, 'annee_entiere', None)])
    p = page(app_test)
    assert dit(p, EX_24, 'tf-imputation-sans-objet') == T21
    assert rangee(carte(p, EX_23), 'tf-imputation-sans-objet') is None
    assert rangee(carte(p, EX_25), 'tf-imputation-sans-objet') is None

def test_anciens_libelles_absents(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    t = texte(page(app_test))
    for ancien in ('Charge 6 + 6', 'Écart de résultat (6 + 6', 'question 33'):
        assert ancien not in t

def test_prorata_au_mois_seulement_avec_du_six_six(app_test, db_test, jour):
    semer(db_test, CHAINE_ENTIERE)
    t = texte(page(app_test))
    assert 'Prorata au mois' not in t
    assert "Aucune écriture n'est passée" in t

def test_prorata_au_mois_present_avec_du_six_six(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    t = texte(page(app_test))
    assert 'Prorata au mois (choix du logiciel)' in t
    assert "Aucune écriture n'est passée" in t
