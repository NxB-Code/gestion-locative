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

NBSP = ' '
SOC = 'SOC-TF'
EX_23, EX_24, EX_25, EX_26 = ('EX-SOC-TF-2023-07-01', 'EX-SOC-TF-2024-07-01', 'EX-SOC-TF-2025-07-01', 'EX-SOC-TF-2026-07-01')
MONTANTS = {2023: '9 840,00', 2024: '10 240,01', 2025: '10 650,00', 2026: '11 090,03', 2027: '11 500,00'}
A_RENSEIGNER = 'À renseigner'
URL = '/comptabilite/taxe-fonciere?id_societe=%s' % SOC
CHAINE_A = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', None)]
CHAINE_A_RAN = [(EX_23, 'six_six', None), (EX_24, 'six_six', None), (EX_25, 'annee_entiere', 'report_a_nouveau')]

def eur(centimes):
    entier, dec = divmod(centimes, 100)
    return ('{:,}'.format(entier).replace(',', NBSP)) + ',%02d' % dec + NBSP + '€'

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

def champs_avis(annee='2024', montant='12 000,00', **plus):
    base = {'annee': annee, 'id_bien': '', 'montant': montant, 'date_avis': '%s-08-01' % annee, 'date_reception': '',
            'date_mise_en_recouvrement': '%s-09-15' % annee, 'source': 'Pièce de test'}
    base.update(plus)
    return base

@pytest.fixture
def jour(monkeypatch):
    monkeypatch.setattr(route, '_aujourdhui', lambda: date(2026, 12, 7))

def semer(db, methodes, exercices=None):
    semer_societe(db, SOC, regime='IS', regime_2026='2065-IS', cloture='30/06')
    for debut, fin, statut in (exercices or (('2023-07-01', '2024-06-30', 'clos'), ('2024-07-01', '2025-06-30', 'clos'),
                                             ('2025-07-01', '2026-06-30', 'clos'), ('2026-07-01', '2027-06-30', 'ouvert'))):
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

def lignes(page):
    """Documentation retirée de la version publique."""
    ordre, cellules = [], {}
    for ident, contenu in re.findall(r'<tr data-testid="tf-tableau-ligne" data-exercice="([^"]+)">(.*?)</tr>', page, re.S):
        ordre.append(ident)
        cellules[ident] = {c: texte(t) for c, t in re.findall(r'<td[^>]*data-colonne="(\w+)"[^>]*>(.*?)</td>', contenu, re.S)}
    return ordre, cellules

def ligne_speciale(page, testid):
    m = re.search(r'<tr data-testid="%s"[^>]*>(.*?)</tr>' % testid, page, re.S)
    if not m:
        return None
    return {c: texte(t) for c, t in re.findall(r'<td[^>]*data-colonne="(\w+)"[^>]*>(.*?)</td>', m.group(1), re.S)}

def raccord_texte(page):
    m = re.search(r'<p class="small" data-testid="tf-raccord">(.*?)</p>', page, re.S)
    return texte(m.group(1)) if m else None

PHRASE_A = ('Chaîne juste : %s = taxes 2023 à 2026 (%s) − part portée avant le 01/07/2023 (%s) + part de 2027 déjà portée '
            'au 30/06/2027 (%s). Rien n\'est compté deux fois, rien n\'est oublié.'
            % (eur(4840004), eur(4182004), eur(492000), eur(1150000)))

def test_oracle_a_chaque_cellule_et_l_ordre(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    page = corps(app_test.get(URL))
    ordre, cel = lignes(page)
    assert ordre == [EX_26, EX_25, EX_24, EX_23]
    attendu = {
        EX_26: ('01/07/2026 au 30/06/2027', 'Année entière proposée', eur(1150000), '—', eur(0), eur(1150000),
                eur(1150000), 'réintégration ' + eur(40997), 'Détail →'),
        EX_25: ('01/07/2025 au 30/06/2026', 'Année entière changement', eur(1109003), eur(532500), eur(0), eur(1641503),
                eur(1109003), 'réintégration ' + eur(576503), 'Détail →'),
        EX_24: ('01/07/2024 au 30/06/2025', '6 mois + 6 mois', eur(1044500), '—', eur(0), eur(1044500), eur(532500),
                'réintégration ' + eur(20499), 'Détail →'),
        EX_23: ('01/07/2023 au 30/06/2024', '6 mois + 6 mois', eur(1004001), '—', eur(0), eur(1004001), eur(512001),
                'réintégration ' + eur(20001), 'Détail →'),
    }
    colonnes = ('exercice', 'methode', 'taxe', 'rattrapage', 'correction', 'charge', 'dette', 'effet', 'detail')
    for ident, valeurs in attendu.items():
        assert tuple(cel[ident][c] for c in colonnes) == valeurs, ident

def test_oracle_a_pastilles_changement_et_proposee_une_seule_fois(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    _ordre, cel = lignes(corps(app_test.get(URL)))
    assert [i for i, c in cel.items() if 'changement' in c['methode']] == [EX_25]
    assert [i for i, c in cel.items() if 'proposée' in c['methode']] == [EX_26]

def test_oracle_a_total_et_phrase_exacte_sans_ligne_de_report(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    page = corps(app_test.get(URL))
    total = ligne_speciale(page, 'tf-tableau-total')
    assert total['exercice'] == 'Total des 4 exercices'
    assert total['charge'] == eur(4840004)
    assert raccord_texte(page) == PHRASE_A
    assert 'data-testid="tf-tableau-report"' not in page

def test_oracle_a_ran_report_a_nouveau_a_part(app_test, db_test, jour):
    semer(db_test, CHAINE_A_RAN)
    page = corps(app_test.get(URL))
    _ordre, cel = lignes(page)
    assert cel[EX_25]['charge'] == eur(1109003)
    assert ligne_speciale(page, 'tf-tableau-total')['charge'] == eur(4307504)
    report = ligne_speciale(page, 'tf-tableau-report')
    assert report['exercice'] == 'Report à nouveau, hors résultat'
    assert report['charge'] == eur(532500)
    assert raccord_texte(page) == PHRASE_A

def test_aucune_methode_pastilles_a_renseigner_jamais_zero(app_test, db_test, jour):
    semer(db_test, [])
    page = corps(app_test.get(URL))
    _ordre, cel = lignes(page)
    for ident in (EX_23, EX_24, EX_25):
        assert 'à indiquer' in cel[ident]['methode'], ident
        assert cel[ident]['charge'] == A_RENSEIGNER, ident
        assert eur(0) not in cel[ident]['charge'], ident
    total = ligne_speciale(page, 'tf-tableau-total')
    assert total['charge'] == A_RENSEIGNER
    assert raccord_texte(page) == "Chaîne à vérifier : un exercice n'est pas calculé."
    assert 'data-testid="tf-tableau-report"' not in page

def test_branche_au_lieu_de(app_test, db_test, jour, monkeypatch):
    semer(db_test, CHAINE_A)
    faux = {'juste': False, 'obtenu': 100, 'attendu': 200, 'taxes': 300, 'annee_debut': 2023, 'annee_fin_taxes': 2026,
            'avant': 50, 'date_avant': date(2023, 6, 30), 'part_fin': 60, 'annee_fin': 2027, 'date_fin': date(2027, 6, 30),
            'nombre': 4}
    monkeypatch.setattr(route, '_raccord_chaine', lambda *a: faux)
    page = corps(app_test.get(URL))
    assert raccord_texte(page) == 'Chaîne à vérifier : %s au lieu de %s.' % (eur(100), eur(200))

def test_un_seul_exercice_pas_de_controle(app_test, db_test, jour):
    semer(db_test, [(EX_23, 'six_six', None)], exercices=(('2023-07-01', '2024-06-30', 'clos'),))
    page = corps(app_test.get(URL))
    ordre, _cel = lignes(page)
    assert ordre == [EX_23]
    assert 'data-testid="tf-raccord"' not in page
    assert ligne_speciale(page, 'tf-tableau-total')['exercice'] == 'Total'

def test_explication_et_titre_presents_une_fois(app_test, db_test, jour):
    semer(db_test, CHAINE_A)
    page = corps(app_test.get(URL))
    assert page.count('data-testid="tf-explication-methodes"') == 1
    assert page.count('data-testid="tf-tableau"') == 1
    assert 'Charge de taxe foncière par exercice' in texte(page)
