"""Documentation retirée de la version publique."""
from tests.ir4_outils import N, SOC, adresse, bien, depense, emprunt, locataire, loyers, preter, rattacher, semer_variante, semer_x

__all__ = ['SEMIS', 'semer_s_ir4b', 'semer_p1', 'semer_p2', 'semer_p3', 'semer_pret_partiel']

def semer_pret_partiel(db):
    """Documentation retirée de la version publique."""
    bien(db, 'B4', SOC, 'Maison', 'Loué')
    adresse(db, 'B4', '40 rue D 99100 Villefictive')
    locataire(db, 'L-B4', 'B4', entree=f'{N - 1}-01-01')
    loyers(db, 'L-B4', range(1, 7), loyer=50000, annee=N)
    depense(db, 'D-TF-B4', 'Taxe foncière', 20000, f'{N}-10-15', SOC, 'B4', part_teom=0)
    preter(db, 'B4', f'{N}-07-01', f'{N}-12-31', 'X.')

def semer_s_ir4b(db):
    """Documentation retirée de la version publique."""
    semer_x(db)
    depense(db, 'D-LOG-COM', 'Frais de gestion', 10001, f'{N}-06-15', SOC, None)
    depense(db, 'D-BQ-COM', 'Frais bancaires', 5001, f'{N}-07-15', SOC, None)

def semer_p1(db):
    semer_x(db)

def semer_p2(db):
    semer_s_ir4b(db)
    semer_variante(db, 'GAR0')
    rattacher(db, 'GAR', 'LOG')

def semer_p3(db):
    semer_x(db)
    emprunt(db, SOC, None, 123456)
    depense(db, 'D-INT-COM', "Intérêts d'emprunt", 77700, f'{N}-04-20', SOC, None)
    semer_pret_partiel(db)

SEMIS = {'P-1': semer_p1, 'P-2': semer_p2, 'P-3': semer_p3}
