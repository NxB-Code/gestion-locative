"""Documentation retirée de la version publique."""
import sqlite3
from datetime import date

import pytest

from db import backup, core, schema
from db import indexation_commerciale as ic
from db import indexation_garage as ig
from db.core import get_db_context
from db.loyer_du_bail import fiche_pour_mois
from db.loyers import generer_flux_mensuels
from db.migration_series_indices import migrer_series_indices
from db.operations import archiver_locataire
from db.schema import MIGRATIONS_VERSIONNEES
from services.refus_metier import RefusMetier

VU_LE = date(2026, 12, 9)
LOC = 'loc_g'
T1 = {'trimestre': 'T1', 'base_annee': '2025', 'base_valeur': '2040'}

@pytest.fixture
def base(db_test):
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('soc_g', 'SCI Garage fictive', 0)")
    conn.execute("INSERT INTO biens (id_bien, id_societe, adresse_complete, type_lot, regime_location, surface_m2, "
                 "archive) VALUES ('bien_g', 'soc_g', 'Box fictif 1', 'Parking', 'Vide', 12, 0)")
    conn.execute("INSERT INTO locataires (id_locataire, identite_complete, id_bien_affecte, date_entree_bail, "
                 "statut_locataire, archive, type_charges, loyer_hc_bail, loyer_hc_indexe, charges_bail, "
                 "charges_actuelles) VALUES (?, 'Preneur fictif G', 'bien_g', '2024-11-01', 'Actif', 0, 'Forfait', "
                 "7500, 7500, 1350, 1350)", (LOC,))
    conn.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC'")
    for annee, valeur in ((2024, '2000'), (2025, '2075'), (2026, '2050')):
        _icc(conn, annee, valeur)
    for annee, valeur in ((2025, '2040'), (2026, '2091')):
        _icc(conn, annee, valeur, 'T1')
    conn.commit()
    yield conn
    conn.close()

def _icc(conn, annee, valeur, trimestre='T2'):
    conn.execute("INSERT OR REPLACE INTO series_ilc_verifiees (indice, trimestre, annee, valeur, publie_le, numero_ir, "
                 "source, verifie) VALUES ('ICC', ?, ?, ?, NULL, NULL, 'https://www.insee.fr/fictif', 1)",
                 (trimestre, annee, valeur))

def _saisie(**plus):
    champs = {'loue_seul': '1', 'dans_batiment': '1', 'indice': 'ICC', 'trimestre_ecrit': '0', 'trimestre': 'T2',
              'base_annee': '2024', 'base_valeur': '2000', 'a_partir_du': '2024-11-01', 'jour_indexation': '1',
              'mois_indexation': '11', 'loyer_base': '75,00', 'forfait_base': '13,50', 'forfait_revise': '1'}
    champs.update(plus)
    return champs

def _poser(conn, **plus):
    ig.enregistrer_clause(conn, LOC, _saisie(**plus), aujourd_hui=VU_LE)
    conn.commit()

def _appliquer(conn, jour=VU_LE):
    resultat = ig.appliquer_garage(conn, LOC, ig.apercu_garage(conn, LOC, jour)['empreinte'], jour)
    conn.commit()
    return resultat

def _fiche(conn):
    return conn.execute("SELECT loyer_hc_indexe, charges_actuelles FROM locataires WHERE id_locataire = ?",
                        (LOC,)).fetchone()

def _montants(conn, jour=VU_LE):
    return [(e['date_effet'], e['loyer_apres'], e['forfait_apres']) for e in
            ig.apercu_garage(conn, LOC, jour)['echeances'] if e['statut'] == 'calculee']

def test_g1_loyer_et_forfait_puis_le_mois_appele(base):
    _poser(base)
    assert _montants(base) == [('2025-11-01', 7781, 1401), ('2026-11-01', 7687, 1384)]
    assert _appliquer(base)['n'] == 2
    assert _fiche(base) == (7687, 1384)
    generer_flux_mensuels('2026-12')
    assert base.execute("SELECT loyer_hc_appele, charges_appelees FROM flux_financiers WHERE id_locataire = ?",
                        (LOC,)).fetchall() == [(7687, 1384)]

@pytest.mark.parametrize('mois,montants', [('2025-10', (7500, 1350)), ('2025-11', (7781, 1401)),
                                           ('2026-10', (7781, 1401)), ('2026-11', (7687, 1384))])
def test_un_mois_anterieur_garde_l_ancien_loyer_et_l_ancien_forfait(base, mois, montants):
    _poser(base)
    _appliquer(base)
    fiche = dict(zip([c[0] for c in base.execute('SELECT * FROM locataires').description],
                     base.execute('SELECT * FROM locataires WHERE id_locataire = ?', (LOC,)).fetchone()))
    copie = fiche_pour_mois(base, fiche, mois)
    assert (copie['loyer_hc_indexe'], copie['charges_actuelles']) == montants

def test_g2_toutes_charges_comprises(base):
    base.execute("UPDATE locataires SET loyer_hc_bail = 9000, loyer_hc_indexe = 9000, charges_bail = 0, "
                 "charges_actuelles = 0 WHERE id_locataire = ?", (LOC,))
    _poser(base, loyer_base='90,00', forfait_base='', forfait_revise='')
    assert _montants(base) == [('2025-11-01', 9338, 0), ('2026-11-01', 9225, 0)]

def test_g3_forfait_non_revise(base):
    _poser(base, forfait_revise='0')
    assert _montants(base) == [('2025-11-01', 7781, 1350), ('2026-11-01', 7687, 1350)]
    _appliquer(base)
    assert _fiche(base) == (7687, 1350)

@pytest.mark.parametrize('avec_echeance_deja_enregistree', [False, True])
def test_g4_change_d_indice_revise_une_derniere_fois(base, avec_echeance_deja_enregistree):
    _poser(base)
    if avec_echeance_deja_enregistree:
        _appliquer(base, date(2025, 11, 15))
        assert _fiche(base) == (7781, 1401)
    _poser(base, a_partir_du='2025-11-01', depart='ancien_indice', loyer_base='', forfait_base='', **T1)
    assert _montants(base) == [('2025-11-01', 7781, 1401), ('2026-11-01', 7976, 1436)]
    _appliquer(base)
    assert _fiche(base) == (7976, 1436)
    assert base.execute("SELECT date_revision, trimestre_ref FROM historique_revisions WHERE id_locataire = ? "
                        "ORDER BY date_revision", (LOC,)).fetchall() == [('2025-11-01', 'T2-2024'),
                                                                         ('2026-11-01', 'T1-2025')]
    fiche = dict(zip([c[0] for c in base.execute('SELECT * FROM locataires').description],
                     base.execute('SELECT * FROM locataires WHERE id_locataire = ?', (LOC,)).fetchone()))
    octobre = fiche_pour_mois(base, fiche, '2025-10')
    assert (octobre['loyer_hc_indexe'], octobre['charges_actuelles']) == (7500, 1350)

def test_g4_loyer_convenu(base):
    _poser(base)
    base.execute("UPDATE locataires SET loyer_hc_indexe = 8000 WHERE id_locataire = ?", (LOC,))
    _poser(base, a_partir_du='2025-11-01', depart='convenu', loyer_base='80,00', **T1)
    assert _montants(base) == [('2026-11-01', 8200, 1384)]

def test_g4_references_du_2_novembre_premiere_echeance_en_2027(base):
    _poser(base)
    _poser(base, a_partir_du='2025-11-02', depart='ancien_indice', loyer_base='', forfait_base='', **T1)
    assert ig.apercu_garage(base, LOC, VU_LE)['prochaine'] == date(2027, 11, 1)

def test_g4_refus_sur_une_revision_deja_enregistree(base):
    _poser(base)
    _appliquer(base)
    with pytest.raises(RefusMetier, match='déjà enregistrée après cette date'):
        _poser(base, a_partir_du='2025-11-01', depart='convenu', loyer_base='80,00', **T1)
    with pytest.raises(RefusMetier, match='déjà enregistré à cette date'):
        _poser(base, a_partir_du='2026-11-01', depart='convenu', trimestre='T1', base_annee='2026', base_valeur='2091',
               loyer_base='80,00')

@pytest.mark.parametrize('plus,texte', [
    ({'trimestre': ''}, 'jamais présumé'),
    ({'trimestre_ecrit': ''}, 'jamais présumé'),
    ({'loue_seul': ''}, 'loi du 6 juillet 1989'),
    ({'base_annee': '2023', 'base_valeur': '1900'}, 'deux ans d’indice'),
    ({'loyer_base': '80,00'}, '75,00 € et vous saisissez 80,00 €'),
    ({'base_valeur': '2001'}, '2001, la série vérifiée porte 2000'),
], ids=['trimestre', 'ecrit', 'loue_seul', 'base_ancienne', 'loyer_different', 'base_differente'])
def test_g5_un_refus_n_ecrit_rien(base, plus, texte):
    with pytest.raises(RefusMetier, match=texte):
        _poser(base, **plus)
    assert base.execute('SELECT COUNT(*) FROM clauses_indexation_garage').fetchone()[0] == 0

@pytest.mark.parametrize('sql,texte', [
    ("UPDATE locataires SET type_charges = 'Provision'", 'ne révise pas une provision'),
    ("UPDATE biens SET type_lot = 'Terrain'", 'immeuble bâti'),
    ("UPDATE biens SET type_lot = 'Appartement'", 'parking ou une cave'),
    ("UPDATE biens SET regime_location = 'Commercial 3-6-9'", 'parking ou une cave'),
    ("UPDATE biens SET regime_location = 'Mobilité'", 'parking ou une cave'),
], ids=['provision', 'terrain', 'appartement', 'commercial', 'mobilite'])
def test_g5_refus_selon_la_fiche(base, sql, texte):
    base.execute(sql)
    with pytest.raises(RefusMetier, match=texte):
        _poser(base)

def test_g5_indice_absent_arrete_a_cette_echeance(base):
    base.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2026")
    _poser(base)
    apercu = ig.apercu_garage(base, LOC, VU_LE)
    assert [e['statut'] for e in apercu['echeances']] == ['calculee', 'refusee']
    assert 'ICC' in apercu['motif'] and '2e trimestre 2026' in apercu['motif'] and '01/11/2026' in apercu['motif']
    assert _appliquer(base)['n'] == 1 and _fiche(base) == (7781, 1401)

def test_g5_annee_absente_au_milieu_aucune_echeance_apres(base):
    """Documentation retirée de la version publique."""
    base.execute("DELETE FROM series_ilc_verifiees WHERE indice = 'ICC' AND annee = 2025")
    _poser(base)
    avant = _fiche(base)
    apercu = ig.apercu_garage(base, LOC, VU_LE)
    assert [(e['date_effet'], e['statut']) for e in apercu['echeances']] == [('2025-11-01', 'refusee')]
    assert '2e trimestre 2025' in apercu['motif'] and '01/11/2025' in apercu['motif']
    assert apercu['a_enregistrer'] == [] and _fiche(base) == avant

def test_g6_sans_references_rien_ne_change(base):
    assert ig.apercu_garage(base, LOC, VU_LE) is None
    assert ig.ancien_forfait_pour_mois(base, LOC, '2025-01') is None

def test_g7_indice_corrige_puis_refait(base):
    _icc(base, 2026, '2500')
    _poser(base)
    _appliquer(base)
    assert _fiche(base) == (9375, 1688)
    _icc(base, 2026, '2050')
    base.commit()
    assert ig.garages_touches_par_l_indice(base, 'ICC', 'T2', 2026, VU_LE) == (['Preneur fictif G'], [])
    assert _appliquer(base)['refaite'] is True
    assert _fiche(base) == (7687, 1384)
    notes = [n for (n,) in base.execute("SELECT COALESCE(notes, '') FROM historique_revisions ORDER BY id_revision")]
    assert [n.startswith('Remplacée') for n in notes] == [True, True, False, False]
    assert ig.apercu_garage(base, LOC, VU_LE)['discordant'] is False

@pytest.mark.parametrize('revise, forfait, refuse', [('1', 1100, True), ('1', 1384, False), ('0', 1100, False)],
                         ids=['change_a_la_main', 'deja_celui_du_nouveau_calcul', 'forfait_non_revise'])
def test_refaire_n_ecrase_jamais_un_forfait_change_a_la_main(base, revise, forfait, refuse):
    _icc(base, 2026, '2500')
    _poser(base, forfait_revise=revise)
    _appliquer(base)
    _icc(base, 2026, '2050')
    base.execute('UPDATE locataires SET charges_actuelles = ? WHERE id_locataire = ?', (forfait, LOC))
    base.commit()
    if refuse:
        with pytest.raises(RefusMetier, match='forfait de charges de 11,00 €, qui n’est ni celui enregistré'):
            _appliquer(base)
        assert _fiche(base) == (9375, 1100)
    else:
        assert _appliquer(base)['refaite'] is True
        assert _fiche(base) == (7687, forfait)

def test_references_corrigees_le_forfait_n_est_plus_revise(base):
    """Documentation retirée de la version publique."""
    _poser(base)
    _appliquer(base)
    assert _fiche(base) == (7687, 1384)
    _poser(base, forfait_base='13,50', forfait_revise='0')
    assert _appliquer(base)['refaite'] is True and _fiche(base) == (7687, 1350)
    assert ig.apercu_garage(base, LOC, VU_LE)['discordant'] is False

def test_forfait_revise_puis_plus_par_un_avenant(base):
    """Documentation retirée de la version publique."""
    _poser(base)
    _poser(base, a_partir_du='2025-11-01', depart='ancien_indice', loyer_base='', forfait_base='', forfait_revise='0', **T1)
    assert _montants(base) == [('2025-11-01', 7781, 1401), ('2026-11-01', 7976, 1401)]
    _appliquer(base)
    assert _fiche(base) == (7976, 1401)

def test_forfait_revise_seulement_depuis_un_avenant(base):
    """Documentation retirée de la version publique."""
    _poser(base, forfait_revise='0')
    _poser(base, a_partir_du='2025-11-01', depart='ancien_indice', loyer_base='', forfait_base='', forfait_revise='1', **T1)
    assert _montants(base) == [('2025-11-01', 7781, 1350), ('2026-11-01', 7976, 1384)]
    _appliquer(base)
    assert _fiche(base) == (7976, 1384)

@pytest.mark.parametrize('jour, attendu', [('2024-10-23', 'ICC'), ('2024-11-01', 'ICC'), ('2025-10-31', 'ICC'),
                                           ('2025-11-01', 'IRL'), ('2027-01-01', 'IRL'), ('', 'IRL')])
def test_le_contrat_nomme_les_references_en_vigueur_a_sa_date(jour, attendu):
    clauses = [{'a_partir_du': '2024-11-01', 'indice': 'ICC'}, {'a_partir_du': '2025-11-01', 'indice': 'IRL'}]
    assert ig.clause_du_contrat(clauses, jour)['indice'] == attendu
    assert ig.clause_du_contrat([], jour) is None

def test_les_mois_deja_appeles_sont_nommes_et_non_modifies(base):
    _poser(base)
    for mois in ('2026-10', '2026-11'):
        generer_flux_mensuels(mois)
    phrase = _appliquer(base)['mois_appeles']
    assert '10/2026' in phrase and '77,81' in phrase and '11/2026' in phrase and '76,87' in phrase
    assert base.execute('SELECT DISTINCT loyer_hc_appele, charges_appelees FROM flux_financiers').fetchall() == [
        (7500, 1350)]

@pytest.mark.parametrize('enregistree', [False, True])
def test_loyer_convenu_les_mois_deja_crees_a_l_ancien_loyer_sont_nommes(base, enregistree):
    _poser(base)
    for mois in ('2026-10', '2026-11'):
        generer_flux_mensuels(mois)
    if enregistree:
        _appliquer(base, date(2025, 11, 15))
    base.execute("UPDATE locataires SET loyer_hc_indexe = 8000, charges_actuelles = 1350 WHERE id_locataire = ?", (LOC,))
    _poser(base, a_partir_du='2026-11-01', depart='convenu', trimestre='T1', base_annee='2026', base_valeur='2091',
           loyer_base='80,00')
    apercu = ig.apercu_garage(base, LOC, VU_LE)
    phrase = apercu['mois_appeles']
    assert apercu['refus'] == '' and '11/2026 (attendu : loyer 80,00 €, charges 13,50 €)' in phrase

    assert ('10/2026 (attendu : loyer 77,81 €, charges 14,01 €)' in phrase, '10/2026' in phrase) == (enregistree, enregistree)

def test_rejoue_une_seule_fois(base):
    _poser(base)
    empreinte = ig.apercu_garage(base, LOC, VU_LE)['empreinte']
    ig.appliquer_garage(base, LOC, empreinte, VU_LE)
    with pytest.raises(RefusMetier, match='changé depuis son affichage'):
        ig.appliquer_garage(base, LOC, empreinte, VU_LE)
    assert base.execute('SELECT COUNT(*) FROM historique_revisions').fetchone()[0] == 2

def _mettre_a_jour():
    """Documentation retirée de la version publique."""
    with get_db_context(commit=True) as conn:
        schema._appliquer_migrations_versionnees(conn)

def _comme_au_quatrieme_paquet(conn):
    """Documentation retirée de la version publique."""
    for table in ('preuves_indexation_garage', 'clauses_indexation_garage', 'contrats_indexation_commerciale',
                  'series_ilc_verifiees'):
        conn.execute(f'DROP TABLE {table}')
    ic.migrer_contrats_indexation_commerciale(conn)
    ic.migrer_series_ilc_verifiees(conn)
    ic.migrer_dates_ilc_t1(conn)
    migrer_series_indices(conn)
    conn.execute('DELETE FROM schema_migrations WHERE id IN (?, ?)', (ig.ID_MIGRATION, '20261224_indices_icc'))
    conn.commit()

@pytest.mark.parametrize('quatrieme_paquet', [False, True], ids=['base_neuve', 'base_du_quatrieme_paquet'])
def test_la_mise_a_jour_se_rejoue_sans_rien_perdre(base, quatrieme_paquet):
    ids = [m[0] for m in MIGRATIONS_VERSIONNEES]
    assert MIGRATIONS_VERSIONNEES[ids.index(ig.ID_MIGRATION)] == (ig.ID_MIGRATION, ig.migrer_indexation_garage, False)
    fiche_avant = base.execute('SELECT * FROM locataires').fetchall()
    if quatrieme_paquet:
        _comme_au_quatrieme_paquet(base)
    _mettre_a_jour()
    for annee, valeur in ((2024, '2000'), (2025, '2075'), (2026, '2050')):
        _icc(base, annee, valeur)
    base.commit()
    assert base.execute('SELECT * FROM locataires').fetchall() == fiche_avant
    _poser(base)
    _appliquer(base)
    avant = base.execute('SELECT * FROM preuves_indexation_garage').fetchall()
    _mettre_a_jour()
    assert base.execute('SELECT * FROM preuves_indexation_garage').fetchall() == avant and len(avant) == 2
    assert base.execute('PRAGMA foreign_key_check').fetchall() == []

def _lignes_garage(conn):
    return [conn.execute(f'SELECT * FROM {t} ORDER BY rowid').fetchall()
            for t in ('clauses_indexation_garage', 'preuves_indexation_garage')]

def test_la_sauvegarde_garde_les_deux_tables_et_la_restauration_les_rend(base, tmp_path, monkeypatch):
    _poser(base)
    _appliquer(base)
    avant = _lignes_garage(base)
    monkeypatch.setattr(core, 'BACKUP_DIR', str(tmp_path / 'repli'))
    monkeypatch.setattr(backup, 'resoudre_destination_backup', lambda: str(tmp_path / 'copies'))
    copie = backup.backup_db(destination=str(tmp_path / 'sauvegarde'))
    base.execute('DELETE FROM preuves_indexation_garage')
    base.execute('DELETE FROM clauses_indexation_garage')
    base.commit()
    base.close()
    assert backup.preparer_restauration(copie)['ok'] is True
    backup.executer_bascule_restauration_si_necessaire()
    relue = sqlite3.connect(core.DB_PATH)
    try:
        assert _lignes_garage(relue) == avant and [len(x) for x in avant] == [1, 2]
    finally:
        relue.close()

def test_apres_le_depart_aucune_echeance_et_l_archivage_reste_permis(base):
    _poser(base)
    _appliquer(base, date(2025, 11, 15))
    base.execute("UPDATE locataires SET statut_locataire = 'Sorti', date_expiration_bail = '2026-03-31' "
                 "WHERE id_locataire = ?", (LOC,))
    base.commit()
    assert 'plus actif' in ig.apercu_garage(base, LOC, VU_LE)['refus']
    with pytest.raises(RefusMetier, match='plus actif'):
        _appliquer(base)
    assert base.execute('SELECT COUNT(*) FROM historique_revisions').fetchone()[0] == 1
    archiver_locataire(LOC, forcer=True)
    assert base.execute('SELECT archive FROM locataires WHERE id_locataire = ?', (LOC,)).fetchone()[0] == 1
    assert [len(x) for x in _lignes_garage(base)] == [1, 1]
    assert base.execute('PRAGMA foreign_key_check').fetchall() == []
