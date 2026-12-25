"""Documentation retirée de la version publique."""
import sqlite3

PLEIN, JUILLET, MARS, ABSENT = 'loc_test_plein', 'loc_test_juillet', 'loc_test_mars', 'loc_test_absent'

def _ecrire(db, requete, valeurs=()):
    conn = sqlite3.connect(db)
    try:
        conn.execute(requete, valeurs)
        conn.commit()
    finally:
        conn.close()

def _flux(db, identifiant, locataire, mois, encaisse=0, **champs):
    """Documentation retirée de la version publique."""
    champs = {'id_transaction': identifiant, 'id_locataire': locataire, 'mois_facturation': mois, 'loyer_hc_appele': 70000,
              'charges_appelees': 6000, 'total_appele': 76000, 'total_encaisse_reel': encaisse, **champs}
    _ecrire(db, f"INSERT INTO flux_financiers ({', '.join(champs)}) VALUES ({', '.join('?' * len(champs))})",
            tuple(champs.values()))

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

def _semer_varie(db):

    _flux(db, 'P01', PLEIN, '2026-01', 75950)
    _flux(db, 'P02', PLEIN, '2026-02', 76000)
    _flux(db, 'P03', PLEIN, '2026-03', archive=1)

    _flux(db, 'J02', JUILLET, '2026-02', 75950)
    _flux(db, 'J03', JUILLET, '2026-03', 75950)
    _flux(db, 'J04', JUILLET, '2026-04', 200000)
    _poser_reprise(db, JUILLET, '2026-03')

    _flux(db, 'M00', MARS, '', 75970)
    _flux(db, 'A05', ABSENT, '2026-05', 75850, remise_base=100, date_remise='2026-05-10')

def _lignes(db):
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM flux_financiers ORDER BY id_transaction")]
    finally:
        conn.close()

def test_meme_reste_avec_et_sans_la_connexion(app_test, db_avec_locataire, monkeypatch):
    from db import core as db_core
    from routes import flux as routes_flux

    db = db_avec_locataire['db_path']
    _semer_varie(db)
    lignes = _lignes(db)
    perimees, rapports = routes_flux._chaines_perimees(lignes)
    assert perimees

    restes, ouvertures = {}, []
    vraie_base = db_core.get_db

    def ouvrir():
        ouvertures.append(1)
        return vraie_base()

    monkeypatch.setattr(db_core, 'get_db', ouvrir)
    with routes_flux.get_db_context() as conn:
        for ligne in lignes:
            for rapport in (rapports.get(ligne['id_locataire']), None):
                del ouvertures[:]
                avec = routes_flux._reste_abandonnable(ligne, rapport, conn)
                assert not ouvertures, ligne['id_transaction']
                assert avec == routes_flux._reste_abandonnable(ligne, rapport), ligne['id_transaction']
            restes[ligne['id_transaction']] = avec
        assert conn.execute('SELECT 1').fetchone()[0] == 1

    assert ouvertures
    assert restes['P01'] == 50
    assert None in restes.values()

def test_le_nombre_de_connexions_ne_depend_pas_des_lignes_a_reste(app_test, db_avec_locataire, monkeypatch):
    from db import core as db_core
    from routes import flux as routes_flux

    db = db_avec_locataire['db_path']

    for rang in range(1, 13):
        _flux(db, f'F{rang:02d}', PLEIN, f'2026-{rang:02d}', 76000 if rang <= 10 else 0)

    ouvertures, pages = [], []
    vraie_base, vrai_rendu = db_core.get_db, routes_flux.render_operations

    def ouvrir():
        ouvertures.append(1)
        return vraie_base()

    def rendre(gabarit, **contexte):
        pages.append(contexte['flux'])
        return vrai_rendu(gabarit, **contexte)

    monkeypatch.setattr(db_core, 'get_db', ouvrir)
    monkeypatch.setattr(routes_flux, 'render_operations', rendre)

    assert app_test.get('/flux').status_code == 200
    pour_deux = len(ouvertures)
    _ecrire(db, "UPDATE flux_financiers SET total_encaisse_reel = 0")
    del ouvertures[:]
    assert app_test.get('/flux').status_code == 200

    assert [len(page) for page in pages] == [12, 12]
    assert len(ouvertures) == pour_deux
