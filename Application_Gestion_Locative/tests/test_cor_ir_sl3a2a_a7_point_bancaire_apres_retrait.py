"""Documentation retirée de la version publique."""
from db.fiscal.moteur_ir import calculer_ir
from tests import aides_neutres_c1i_b as _c1i

SOC = 'SOC-A7'
ANNEE = _c1i.ANNEE
CODE = 'bancaire_emprunt_en_gestion'
CATEGORIE = 'Intérêts bancaires'
TEXTE = ("Dépenses « Intérêts bancaires » ({montant}) : elles sont comptées en frais de gestion. "
         "Si ce sont des intérêts d'emprunt, changez leur catégorie en « Intérêts d'emprunt ».")

def _semer(db, pret=True, sans_bien=0):
    """Documentation retirée de la version publique."""
    _c1i._societe(db, SOC, associes=(('ASSO-A7', 'A. Test', 100.0),))
    _c1i._bien(db, 'B-LOUE', SOC)
    _c1i._bien(db, 'B-PRET', SOC)
    _c1i._depense(db, 'D-A7-LOUE', CATEGORIE, 3000, f'{ANNEE}-05-01', SOC, 'B-LOUE')
    _c1i._depense(db, 'D-A7-PRET', CATEGORIE, 5000, f'{ANNEE}-05-02', SOC, 'B-PRET')
    if sans_bien:
        _c1i._depense(db, 'D-A7-SANS', CATEGORIE, sans_bien, f'{ANNEE}-05-03', SOC)
    if pret:
        _c1i._preter(db, 'B-PRET', f'{ANNEE}-01-01', '', 'Occupant fictif')

def _point(calcul):
    return [p for p in calcul['temoins'].get('points_information', []) if p['code'] == CODE]

def test_a7_sans_pret_le_point_dit_tout(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, pret=False)
    calcul = calculer_ir(SOC, ANNEE)
    (point,) = _point(calcul)
    assert point['montant'] == 8000 and point['message'] == TEXTE.format(montant='80,00\xa0€')
    assert calcul['lignes']['221'] == 8000

def test_a7_un_bien_prete_ne_compte_plus(db_test):
    """Documentation retirée de la version publique."""
    _semer(db_test, pret=True, sans_bien=1000)
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['par_bien']['B-PRET']['221'] == 0
    assert calcul['lignes']['221'] == 4000
    (point,) = _point(calcul)
    assert point['montant'] == 4000 and point['message'] == TEXTE.format(montant='40,00\xa0€')
    assert point['information'] is True and 'lien' in point

def test_a7_seul_bien_prete_aucun_point(db_test):
    """Documentation retirée de la version publique."""
    _c1i._societe(db_test, SOC, associes=(('ASSO-A7', 'A. Test', 100.0),))
    _c1i._bien(db_test, 'B-PRET', SOC)
    _c1i._depense(db_test, 'D-A7-PRET', CATEGORIE, 5000, f'{ANNEE}-05-02', SOC, 'B-PRET')
    _c1i._depense(db_test, 'D-A7-SANS', CATEGORIE, 1000, f'{ANNEE}-05-03', SOC)
    _c1i._preter(db_test, 'B-PRET', f'{ANNEE}-01-01', '', 'Occupant fictif')
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['lignes']['221'] == 0
    assert _point(calcul) == []

def test_a7_un_bien_meuble_retire_ne_compte_plus(db_test):
    """Documentation retirée de la version publique."""
    _c1i._societe(db_test, SOC, associes=(('ASSO-A7', 'A. Test', 100.0),))
    _c1i._sql(db_test, "UPDATE societes SET forme_juridique = 'Indivision' WHERE id_societe = ?", (SOC,))
    _c1i._bien(db_test, 'B-MEUBLE', SOC)
    _c1i._bien(db_test, 'B-NU', SOC)
    _c1i._sql(db_test, "UPDATE biens SET regime_location = 'Meublé' WHERE id_bien = 'B-MEUBLE'")
    _c1i._depense(db_test, 'D-A7-M', CATEGORIE, 2000, f'{ANNEE}-05-01', SOC, 'B-MEUBLE')
    _c1i._depense(db_test, 'D-A7-N', CATEGORIE, 700, f'{ANNEE}-05-02', SOC, 'B-NU')
    calcul = calculer_ir(SOC, ANNEE)
    assert calcul['par_bien']['B-MEUBLE']['221'] == 0 and calcul['lignes']['221'] == 700
    (point,) = _point(calcul)
    assert point['montant'] == 700 and point['message'] == TEXTE.format(montant='7,00\xa0€')
