"""Documentation retirée de la version publique."""
import sqlite3

import pytest

from tests.test_tvaloy_l2a1_periode import LOC, SOC_F, _semer_fictif

def _copier(db, table, condition, valeur, changes):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        for ligne in [dict(r) for r in conn.execute(f'SELECT * FROM {table} WHERE {condition}', (valeur,)).fetchall()]:
            ligne.update(changes(ligne))
            conn.execute(f"INSERT INTO {table} ({', '.join(ligne)}) VALUES ({', '.join('?' * len(ligne))})",
                         tuple(ligne.values()))
        conn.commit()
    finally:
        conn.close()

def _ecrire(db, requete, valeurs):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _poser_reprise(db, locataire, mois):
    """Documentation retirée de la version publique."""
    from db.point_de_reprise import ecrire_reprise

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        assert ecrire_reprise(conn, locataire, mois, 0)
        conn.commit()
    finally:
        conn.close()

def _ajouter(db, identifiant, periodicite, mois_reprise=None):
    """Documentation retirée de la version publique."""
    bien, societe = f'bien_{identifiant}', SOC_F
    if mois_reprise:
        societe = f'soc_{identifiant}'
        _copier(db, 'societes', 'id_societe = ?', SOC_F, lambda _l: {'id_societe': societe, 'regime_fiscal': 'IR'})
    _copier(db, 'biens', 'id_bien = ?', 'bien_l2a1', lambda _l: {'id_bien': bien, 'id_societe': societe})
    _copier(db, 'locataires', 'id_locataire = ?', LOC, lambda _l: {
        'id_locataire': identifiant, 'id_bien_affecte': bien, 'periodicite_avis': periodicite})
    _copier(db, 'flux_financiers', 'id_locataire = ?', LOC, lambda ligne: {
        'id_locataire': identifiant, 'id_transaction': f"Q-{ligne['mois_facturation']}-{identifiant}"})
    _ecrire(db, "INSERT INTO parametres (cle, valeur, id_societe) VALUES (?, 'ht', ?)", (f'tva_nature_loyer:{bien}', societe))
    if mois_reprise:
        _poser_reprise(db, identifiant, mois_reprise)

def _semer_deux(db):

    _semer_fictif(db, {'2026-01': (1000, 6124), '2026-02': (1000, 6124), '2026-03': (1000, 6123)})
    _ecrire(db, "UPDATE locataires SET periodicite_avis = 'trimestriel' WHERE id_locataire = ?", (LOC,))
    _ajouter(db, 'mensuel_1', 'mensuel')

@pytest.fixture
def lignes(monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif import avis

    pages = []
    vraie = avis.render_operations

    def espion(gabarit, **contexte):
        pages.append(contexte['locataires'])
        return vraie(gabarit, **contexte)

    monkeypatch.setattr(avis, 'render_operations', espion)
    return pages

@pytest.fixture
def ouvertures(monkeypatch):
    """Documentation retirée de la version publique."""
    from routes.locatif import avis

    comptees = []
    vraie = avis.get_db_context

    def espion(*args, **kwargs):
        comptees.append(1)
        return vraie(*args, **kwargs)

    monkeypatch.setattr(avis, 'get_db_context', espion)
    return comptees

@pytest.mark.parametrize('mois', ['2026-02', '2026-04'], ids=['avis', 'refus_loyer_non_genere'])
def test_le_nombre_de_connexions_ne_depend_pas_du_nombre_de_locataires(app_test, db_test, lignes, ouvertures, mois):
    _semer_deux(db_test)

    assert app_test.get(f'/avis?mois={mois}').status_code == 200
    pour_deux = len(ouvertures)
    for rang in range(2, 7):
        _ajouter(db_test, f'trimestriel_{rang}', 'trimestriel')
        _ajouter(db_test, f'mensuel_{rang}', 'mensuel', mois_reprise='2026-03' if rang == 2 else None)
    del ouvertures[:]
    assert app_test.get(f'/avis?mois={mois}').status_code == 200

    assert [len(page) for page in lignes] == [2, 12]
    assert {ligne['avis_propose'] for ligne in lignes[1]} == {'mois', 'trimestre'}
    assert len(ouvertures) == pour_deux

def test_la_connexion_recue_donne_les_memes_montants_refus_compris(app_test, db_test, lignes, ouvertures):
    from routes.locatif import avis

    _semer_deux(db_test)
    _ajouter(db_test, 'reprise', 'mensuel', mois_reprise='2026-03')
    assert app_test.get('/avis?mois=2026-02').status_code == 200

    def rendu(fonction, locataire, mois, *suite):
        try:
            return fonction(locataire, mois, *suite)
        except avis.AvisAvantReprise as refus:
            return 'avant_reprise', refus.mois_reprise

    vus = set()
    with app_test.application.test_request_context('/avis'):
        with avis.get_db_context() as conn:
            for locataire in lignes[0]:
                for mois in ('2026-02', '2026-04'):
                    for fonction in (avis._montants_liste_mois, avis._montants_liste_trimestre):
                        del ouvertures[:]
                        avec = rendu(fonction, locataire, mois, conn)
                        assert not ouvertures, (locataire['id_locataire'], mois, fonction.__name__)
                        assert avec == rendu(fonction, locataire, mois), (locataire['id_locataire'], mois, fonction.__name__)
                        vus.add('avant_reprise' if isinstance(avec, tuple) else
                                next((c for c in ('avant_reprise', 'refus') if avec.get(c)), 'montants'))
            assert conn.execute('SELECT 1').fetchone()[0] == 1

    assert ouvertures
    assert vus == {'montants', 'refus', 'avant_reprise'}
