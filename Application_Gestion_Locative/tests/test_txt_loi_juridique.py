"""Documentation retirée de la version publique."""
import sqlite3

import pytest

import legifrance_api
from db import juridique

LIGNES_ATTENDUES = 24

ANCIENS_IDENTIFIANTS = [
    'LEGIARTI000006475057', 'LEGIARTI000028806584', 'LEGIARTI000028806473', 'LEGIARTI000006475061',
    'LEGIARTI000028806406', 'LEGIARTI000006475020', 'LEGIARTI000006475015', 'LEGIARTI000028806616',
    'LEGITEXT000030649870', 'LEGIARTI000028806667', 'LEGITEXT000006065850', 'LEGITEXT000037643788',
    'LEGIARTI000042193498', 'LEGIARTI000006825014', 'LEGIARTI000006825012', 'LEGITEXT000027399073',
]

DESCRIPTION_ART_24 = ('Résiliation pour impayé : effet six semaines après un commandement de payer infructueux '
                      '(deux mois pour un bail conclu avant le 29 juillet 2023).')
TITRE_DPE = 'Loi n° 89-462, art. 6 (modifié par la loi n° 2021-1104 du 22 août 2021, art. 160) — Interdiction DPE G (2025), F (2028), E (2034)'

def _demarrage():
    juridique.seed_textes_juridiques()
    juridique.initialiser_textes_juridiques_defaut()
    legifrance_api.initialiser_articles_suivis()

@pytest.fixture
def base_vierge(db_test):
    with sqlite3.connect(db_test) as conn:
        conn.execute('DELETE FROM textes_juridiques')
    return db_test

def _requete(db_path, sql):
    with sqlite3.connect(db_path) as conn:
        return conn.execute(sql).fetchall()

def _doublons(db_path, colonne):
    return _requete(db_path, f"SELECT {colonne}, COUNT(*) FROM textes_juridiques WHERE {colonne} IS NOT NULL "
                             f"AND {colonne} != '' GROUP BY {colonne} HAVING COUNT(*) > 1")

@pytest.mark.parametrize('demarrages', [1, 2])
def test_aucun_doublon_par_identifiant_apres_les_demarrages(base_vierge, demarrages):
    for _ in range(demarrages):
        _demarrage()
    assert _doublons(base_vierge, 'legifrance_id') == []

@pytest.mark.parametrize('demarrages', [1, 2])
def test_aucun_doublon_par_titre_apres_les_demarrages(base_vierge, demarrages):
    for _ in range(demarrages):
        _demarrage()
    assert _doublons(base_vierge, 'titre') == []

@pytest.mark.parametrize('demarrages', [1, 2])
def test_nombre_de_lignes_apres_les_demarrages(base_vierge, demarrages):
    for _ in range(demarrages):
        _demarrage()
    assert _requete(base_vierge, 'SELECT COUNT(*) FROM textes_juridiques') == [(LIGNES_ATTENDUES,)]

def test_seuls_les_deux_textes_sans_texte_consolide_restent_sans_identifiant(base_vierge):
    _demarrage()
    _demarrage()
    sans = _requete(base_vierge, "SELECT id_texte FROM textes_juridiques "
                                 "WHERE legifrance_id IS NULL OR legifrance_id = '' ORDER BY id_texte")
    assert sans == [('ENCADREMENT-LOYERS-ARRETE-PREFECTORAL',), ('LOI22-1158-PLAFOND-IRL',)]

def test_aucun_ancien_identifiant_faux_n_est_seme(base_vierge):
    _demarrage()
    _demarrage()
    presents = {r[0] for r in _requete(base_vierge, "SELECT legifrance_id FROM textes_juridiques")}
    assert presents & set(ANCIENS_IDENTIFIANTS) == set()

def test_ligne_286_clause_resolutoire_six_semaines(base_vierge):
    _demarrage()
    ligne = _requete(base_vierge, "SELECT reference, contenu FROM textes_juridiques "
                                  "WHERE legifrance_id = 'LEGIARTI000047900019' AND titre = 'Art. 24 — Clause résolutoire'")
    assert ligne == [(DESCRIPTION_ART_24, DESCRIPTION_ART_24)]

def test_ligne_307_interdiction_dpe_cite_la_loi_89_462_art_6_et_l_art_160(base_vierge):
    _demarrage()
    ligne = _requete(base_vierge, "SELECT titre FROM textes_juridiques WHERE legifrance_id = 'LEGIARTI000043957922'")
    assert ligne == [(TITRE_DPE,)]
