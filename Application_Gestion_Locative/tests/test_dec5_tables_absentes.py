"""Documentation retirée de la version publique."""
import pathlib

import pytest

from db.fiscal import controle_liasse as CL
from db.fiscal.liasse.correspondance import ErreurCorrespondance, REPERTOIRE_CORRESPONDANCES
from tests.test_dec5_2072_base import DEBUT, FIN, _empreinte, _ouvrir, _releve_c15a, louee      # noqa: F401
from tests.ir4_outils import sql
from tests.test_dec5_lmnp import _releve, lmnp                                                # noqa: F401

MOTIF = CL.MOTIF_TABLES_ABSENTES.format(millesime=2026)

def _cas(nature, jeu):
    db, ident = jeu
    if nature == '2072':
        _releve_c15a(db, ident)
    else:
        _releve(db, ident, {'2033-B': {'218': 14250, '232': 14250}})
    return db, ident

def _controler(db, ident, nature, tables=None, correspondances=None):
    c = _ouvrir(db)
    try:
        changements = c.total_changes
        controle = CL.controler(c, ident, nature, DEBUT, FIN, repertoire_tables=tables, repertoire_correspondances=correspondances)
        assert c.total_changes == changements and not c.in_transaction
        return controle
    finally:
        c.close()

def _verifier_absentes(db, ident, nature, tables):
    avant = _empreinte(db)
    controle = _controler(db, ident, nature, tables)
    assert _empreinte(db) == avant
    res = controle.resultat
    assert res.saisies > 0 and res.comparees == 0 and res.a_regarder == 0
    assert {l.etat for l in res.lignes} == {'non_comparable'}
    assert {l.raison_code for l in res.lignes} == {'sans_calcul'} and {l.raison for l in res.lignes} == {MOTIF}
    assert controle.liasse.cases == {} and controle.liasse.motif == MOTIF
    assert controle.tables_absentes is True

def test_2072_tables_absentes_chaque_case_recue_est_non_comparable_et_rien_n_est_calcule(louee, tmp_path):
    db, ident = _cas('2072', louee)
    _verifier_absentes(db, ident, '2072', tmp_path)

def test_2031_tables_absentes_chaque_case_recue_est_non_comparable_et_rien_n_est_calcule(lmnp, tmp_path):
    db, ident = _cas('2031', lmnp)
    _verifier_absentes(db, ident, '2031', tmp_path)

def _correspondance_fautive(nature, tmp_path):
    """Documentation retirée de la version publique."""
    nom = f"{nature}_cerfa_2026.csv"
    texte = (pathlib.Path(REPERTOIRE_CORRESPONDANCES) / nom).read_text(encoding='utf-8-sig')
    formulaire = '2072-A1' if nature == '2072' else '2033-B'
    (tmp_path / nom).write_text(texte.rstrip('\n') + f"\n{formulaire};;N;{formulaire};CASE-ORPHELINE;x;;essai\n", encoding='utf-8')
    return tmp_path

def test_2072_correspondance_fautive_tables_presentes_leve_l_erreur(louee, tmp_path):
    db, ident = _cas('2072', louee)
    with pytest.raises(ErreurCorrespondance, match="CASE-ORPHELINE"):
        _controler(db, ident, '2072', None, _correspondance_fautive('2072', tmp_path))

def test_2031_correspondance_fautive_tables_presentes_leve_l_erreur(lmnp, tmp_path):
    db, ident = _cas('2031', lmnp)
    with pytest.raises(ErreurCorrespondance, match="CASE-ORPHELINE"):
        _controler(db, ident, '2031', None, _correspondance_fautive('2031', tmp_path))

def test_nature_autre_que_2072_suit_la_regle_generale_sans_lire_les_tables_de_la_2072(monkeypatch):
    def espion(*args, **kwargs):
        raise AssertionError("les tables de la 2072 ne se consultent pas pour une autre nature")
    monkeypatch.setattr(CL.a72, 'charger_tables', espion)
    vide = CL.LiasseCalculee(2026, {'2050': ()}, {}, {})
    plein = CL.LiasseCalculee(2026, {'2050': (CL.CaseInventaire('RP', 'N'),)}, {}, {})
    assert CL._tables_absentes('2065', vide, None) is True
    assert CL._tables_absentes('2065', plein, None) is False

def test_2072_tables_absentes_le_motif_du_calcul_qui_refusait_deja_est_garde(louee, tmp_path):

    db, ident = _cas('2072', louee)
    sql(db, "DELETE FROM parametres WHERE cle = 'annee_plancher_saisie' AND id_societe = ''")
    controle = _controler(db, ident, '2072', tmp_path)
    assert controle.liasse.motif.startswith('Année antérieure au plancher') and controle.liasse.motif != MOTIF
    res = controle.resultat
    assert res.saisies > 0 and res.comparees == 0
    assert {l.etat for l in res.lignes} == {'non_comparable'}
    assert {l.raison for l in res.lignes} == {controle.liasse.motif}

def test_regle_generale_un_formulaire_vide_parmi_d_autres_non_vides_n_est_pas_une_absence_de_tables():

    mixte = CL.LiasseCalculee(2026, {'2050': (), '2051': (CL.CaseInventaire('RP', 'N'),)}, {}, {})
    tous_vides = CL.LiasseCalculee(2026, {'2050': (), '2051': ()}, {}, {})
    assert CL._tables_absentes('2065', mixte, None) is False
    assert CL._tables_absentes('2065', tous_vides, None) is True
