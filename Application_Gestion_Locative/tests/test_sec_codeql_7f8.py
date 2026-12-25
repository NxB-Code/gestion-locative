"""Documentation retirée de la version publique."""
import contextlib
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
SOCIETE = 'SOC-FICTIF'

TEXTE_DEPOT = "Dépôt refusé par la base : vérifiez les informations saisies ; le détail est dans le journal."
TEXTE_CORRECTION = "Correction refusée par la base : vérifiez les informations saisies ; le détail est dans le journal."
TEXTE_BALANCE = "Enregistrement refusé par la base : vérifiez les lignes de la balance ; le détail est dans le journal."
TEXTE_REGLAGE_AJOUT = "Enregistrement refusé par la base ; le détail est dans le journal."
TEXTE_REGLAGE_RETRAIT = "Retrait refusé par la base ; le détail est dans le journal."
TEXTE_PAGE_PERIMEE = "La page était périmée ({}) : rechargez-la puis recommencez."
TEXTE_FICHIER_ILLISIBLE = "table-fictive.csv, ligne 1 : fichier illisible (le détail est dans le journal)"

def _leve(exception):
    def fonction(*_args, **_kwargs):
        raise exception
    return fonction

def test_saisie_illisible_est_un_refus_metier_et_un_value_error():
    """Documentation retirée de la version publique."""
    from services.liasse_is_ecran import SaisieIllisible
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    assert issubclass(SaisieIllisible, RefusMetier) and issubclass(SaisieIllisible, ValueError)
    texte = "Montant illisible pour 2058-B K4."
    for attrapee in (ValueError, SaisieIllisible, RefusMetier):
        try:
            raise SaisieIllisible(texte)
        except attrapee as exc:
            assert exc.message_utilisateur == str(exc) == message_pour_utilisateur(exc) == texte

def test_complement_refuse_est_un_refus_metier_et_garde_motif_refus_et_issue():
    """Documentation retirée de la version publique."""
    from db.fiscal import d2065_balance as ab
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    assert issubclass(ab.ComplementRefuse, RefusMetier) and issubclass(ab.ComplementRefuse, ValueError)
    refus = ab._refus("Refus fictif du cœur.", ab.ad.ISSUE_FICHE, id_societe=SOCIETE)
    for attrapee in (ValueError, ab.ComplementRefuse, RefusMetier):
        try:
            raise ab.ComplementRefuse(refus)
        except attrapee as exc:
            assert exc.message_utilisateur == str(exc) == message_pour_utilisateur(exc) == "Refus fictif du cœur."
            assert exc.refus is refus and exc.motif == "Refus fictif du cœur." and exc.issue == refus.issue

def _monde_complements(monkeypatch, saisie=None, enregistrement=None):
    """Documentation retirée de la version publique."""
    import routes.fiscal as rf
    from db.fiscal import d2065_balance as ab
    from services import liasse_is_ecran as le
    monkeypatch.setattr(ab, '_exercice', lambda conn, id_societe, annee: {'id_exercice': 'EX-FICTIF'})
    monkeypatch.setattr(ab, 'calculer_depuis_la_balance', lambda conn, id_societe, annee: SimpleNamespace(
        id_exercice='EX-FICTIF', resultat=SimpleNamespace(millesime='2026', nombres={})))
    monkeypatch.setattr(ab, 'lire_complements_liasse_is', lambda conn, id_societe, id_exercice: ({}, []))
    monkeypatch.setattr(ab, 'charger_tables_is', lambda *a, **k: {'2026': {}})
    monkeypatch.setattr(rf, '_cases_de_la_page', lambda *a: [])
    monkeypatch.setattr(le, 'lire_saisie', saisie or (lambda formulaire, offertes: {}))
    monkeypatch.setattr(le, 'fusionner_complements', lambda *a: {})
    monkeypatch.setattr(ab, 'enregistrer_complements_liasse_is', enregistrement or (lambda *a: None))
    return rf

def _ecrire(app_test, rf):
    conn = SimpleNamespace(commit=lambda: None, rollback=lambda: None)
    with app_test.application.test_request_context('/', method='POST', data={'id_exercice': 'EX-FICTIF'}):
        return rf._ecrire_complements_2065(conn, SOCIETE, 2026, None)

def test_saisie_illisible_garde_son_texte_jusqu_a_la_reponse(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from services.liasse_is_ecran import SaisieIllisible
    rf = _monde_complements(monkeypatch, saisie=_leve(SaisieIllisible("Montant illisible pour 2058-B K4.")))
    assert _ecrire(app_test, rf) == ("Montant illisible pour 2058-B K4.", None)

def test_complement_refuse_garde_son_texte_et_son_issue_jusqu_a_la_reponse(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db.fiscal import d2065_balance as ab
    refus = ab._refus("Refus fictif du cœur.", ab.ad.ISSUE_FICHE, id_societe=SOCIETE)
    rf = _monde_complements(monkeypatch, enregistrement=_leve(ab.ComplementRefuse(refus)))
    assert _ecrire(app_test, rf) == ("Refus fictif du cœur.", refus.issue)

def test_une_erreur_interne_du_bloc_n_est_jamais_rendue_comme_un_refus(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    rf = _monde_complements(monkeypatch, enregistrement=_leve(ValueError(TEMOIN)))
    with pytest.raises(ValueError) as info:
        _ecrire(app_test, rf)
    assert str(info.value) == TEMOIN

@pytest.mark.parametrize('fichier,fonctions,formes', [
    ('routes/fiscal.py', {'_ecrire_complements_2065'}, None),
    ('db/declarations_deposees.py', {'ajouter', 'corriger'}, None),
    ('db/fiscal/associes.py', {'upsert_associe'}, None),
    ('db/balance_importee.py', {'enregistrer_apercu'}, None),
    ('db/comptes_miroir.py', {'ajouter_reglage', 'retirer_reglage'}, None),
    ('db/das2.py', {'_lire_csv'}, None),
    ('db/echeances.py', {'_lire_csv'}, None),

    ('db/fiscal/d2065_balance.py', {'calculer_depuis_la_balance'}, None),
    ('db/fiscal/d2033_balance.py', {'calculer_depuis_la_balance'}, None),

    ('db/avis_taxe_fonciere.py', {'_atomique'}, ('fchaine', 'pourcent', 'format')),
    ('db/ca3_deposees.py', {'_atomique'}, ('fchaine', 'pourcent', 'format')),
    ('db/faits_cloture.py', {'_atomique'}, ('fchaine', 'pourcent', 'format')),
    ('db/methode_taxe_fonciere.py', {'_atomique'}, ('fchaine', 'pourcent', 'format')),
    ('db/releves_liasse.py', {'_atomique'}, ('fchaine', 'pourcent', 'format')),
    ('db/tva_omissions.py', {'_ecrire'}, ('fchaine', 'pourcent', 'format')),
])
def test_aucun_texte_d_exception_dans_les_fonctions_du_lot(fichier, fonctions, formes):
    """Documentation retirée de la version publique."""
    if formes is None:
        trouves = _appels_str_de_l_exception(APP / fichier, fonctions)
    else:
        trouves = _appels_str_de_l_exception(APP / fichier, fonctions, formes=formes)
    assert trouves == []

def test_depot_refuse_par_la_base_sans_le_texte_sqlite_et_avec_le_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import declarations_deposees as dd
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(dd, '_valider', lambda *a: ('2026-01-01', '2026-12-31', '2026-05-01'))
    conn = SimpleNamespace(execute=_leve(sqlite3.IntegrityError(TEMOIN)))
    with pytest.raises(dd.RefusDeclaration) as info:
        dd.ajouter(conn, SOCIETE, 'TVA', '2026-01-01', '2026-12-31', '2026-05-01', rectificative=1)
    assert str(info.value) == TEXTE_DEPOT and TEMOIN not in str(info.value)
    assert TEMOIN in caplog.text

def test_correction_refusee_par_la_base_sans_le_texte_sqlite_et_avec_le_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import declarations_deposees as dd
    caplog.set_level(logging.INFO)
    avant = {'archive': 0, 'id_societe': SOCIETE, 'nature': 'TVA', 'periode_debut': '2026-01-01',
             'periode_fin': '2026-12-31', 'rectificative': 1}
    monkeypatch.setattr(dd, 'depot', lambda conn, id_depot: avant)
    monkeypatch.setattr(dd, '_valider', lambda *a: ('2026-01-01', '2026-12-31', '2026-05-01'))
    conn = SimpleNamespace(execute=_leve(sqlite3.IntegrityError(TEMOIN)))
    with pytest.raises(dd.RefusDeclaration) as info:
        dd.corriger(conn, 1, '2026-05-01', rectificative=1)
    assert str(info.value) == TEXTE_CORRECTION and TEMOIN not in str(info.value)
    assert TEMOIN in caplog.text

@contextlib.contextmanager
def _base_fausse(conn):
    yield conn

def _associe_avec(monkeypatch, exception):
    from db.fiscal import associes
    conn = SimpleNamespace(execute=_leve(exception), rollback=lambda: None, commit=lambda: None)
    monkeypatch.setattr(associes, 'get_db_context', lambda *a, **k: _base_fausse(conn))
    return associes

def test_associe_une_erreur_interne_donne_le_message_generique_et_le_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    caplog.set_level(logging.INFO)
    associes = _associe_avec(monkeypatch, ValueError(TEMOIN))
    with pytest.raises(associes.EnregistrementAssocieRefuse) as info:
        associes.upsert_associe('ASS-FICTIF', SOCIETE, 'Nom fictif', 'Gérant', 10)
    assert str(info.value) == MESSAGE_ERREUR_INTERNE and TEMOIN not in str(info.value)
    assert TEMOIN in caplog.text

def test_associe_un_refus_metier_garde_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier
    associes = _associe_avec(monkeypatch, RefusMetier("Refus fictif de l'associé."))
    with pytest.raises(associes.EnregistrementAssocieRefuse) as info:
        associes.upsert_associe('ASS-FICTIF', SOCIETE, 'Nom fictif', 'Gérant', 10)
    assert str(info.value) == "Refus fictif de l'associé."

def test_balance_refusee_par_la_base_sans_le_texte_sqlite_et_avec_le_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import balance_importee as bi
    caplog.set_level(logging.INFO)

    @contextlib.contextmanager
    def atomique_qui_refuse(conn):
        raise sqlite3.IntegrityError(TEMOIN)
        yield

    monkeypatch.setattr(bi, '_atomique', atomique_qui_refuse)
    monkeypatch.setattr(bi, 'verifier_plancher', lambda *a: None)
    monkeypatch.setattr(bi, 'exercice_de', lambda *a: {})
    apercu = SimpleNamespace(
        controle=SimpleNamespace(equilibre=True, total_debit=0, total_credit=0), doublon=None, nature='cloture', source='fec',
        nom_fichier='balance-fictive.txt', empreinte='empreinte-fictive', encodage='utf-8', lignes=[],
        exercice={'id_societe': SOCIETE, 'id_exercice': 'EX-FICTIF'})
    with pytest.raises(bi.ImportBalanceInvalide) as info:
        bi.enregistrer_apercu(SimpleNamespace(), apercu)
    assert str(info.value) == TEXTE_BALANCE and TEMOIN not in str(info.value)
    assert TEMOIN in caplog.text

def test_reglage_miroir_refuse_par_la_base_sans_le_texte_sqlite_et_avec_le_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import comptes_miroir as cm
    caplog.set_level(logging.INFO)

    @contextlib.contextmanager
    def atomique_qui_refuse(conn):
        raise sqlite3.IntegrityError(TEMOIN)
        yield

    monkeypatch.setattr(cm, '_atomique', atomique_qui_refuse)
    monkeypatch.setattr(cm.sc, 'normaliser_reglage', lambda *a: ('SOC-A', '101', '', 'SOC-B', '102', ''))
    monkeypatch.setattr(cm, '_societe', lambda conn, id_societe: {'archive': 0, 'nom_societe': 'Société fictive'})
    monkeypatch.setattr(cm, 'reglages_actifs', lambda conn: [])
    with pytest.raises(cm.sc.ReglageInvalide) as ajout:
        cm.ajouter_reglage(SimpleNamespace(), 'SOC-A', '101', '', 'SOC-B', '102', '')
    assert ajout.value.message == TEXTE_REGLAGE_AJOUT and TEMOIN not in str(ajout.value)
    assert ajout.value.issue == 'Vérifiez les comptes et les entités saisis.'
    monkeypatch.setattr(cm, '_lignes', lambda conn, requete, params=(): [{'desactivee_le': None}])
    with pytest.raises(cm.sc.ReglageInvalide) as retrait:
        cm.retirer_reglage(SimpleNamespace(), '5')
    assert retrait.value.message == TEXTE_REGLAGE_RETRAIT and TEMOIN not in str(retrait.value)
    assert retrait.value.issue == "Rechargez l'écran."
    assert caplog.text.count(TEMOIN) >= 2

@pytest.mark.parametrize('nom_module', ['db.das2', 'db.echeances'])
def test_table_illisible_sans_le_texte_du_disque_et_avec_le_journal(nom_module, caplog):
    """Documentation retirée de la version publique."""
    import importlib
    module = importlib.import_module(nom_module)
    classe = module.TableDas2Invalide if nom_module == 'db.das2' else module.TableEcheancesInvalide
    caplog.set_level(logging.INFO)
    chemin = SimpleNamespace(name='table-fictive.csv', open=_leve(OSError(TEMOIN)))
    with pytest.raises(classe) as info:
        module._lire_csv(chemin, ('a', 'b'))
    assert str(info.value) == TEXTE_FICHIER_ILLISIBLE and TEMOIN not in str(info.value)
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('nom_module,nom_classe', [
    ('db.avis_taxe_fonciere', 'AvisInvalide'), ('db.ca3_deposees', 'TvaSaisieInvalide'),
    ('db.faits_cloture', 'FaitInvalide'), ('db.releves_liasse', 'RefusReleve'),
    ('db.methode_taxe_fonciere', 'AvisInvalide')])
def test_page_perimee_cite_la_constante_du_declencheur_et_le_journal(nom_module, nom_classe, caplog):
    """Documentation retirée de la version publique."""
    import importlib
    module = importlib.import_module(nom_module)
    declencheur = sorted(module.MESSAGES_DECLENCHEURS)[0]
    caplog.set_level(logging.INFO)
    conn = sqlite3.connect(':memory:')
    try:
        with pytest.raises(getattr(module, nom_classe)) as info:
            with module._atomique(conn):
                raise sqlite3.IntegrityError(declencheur)
    finally:
        conn.close()
    assert TEXTE_PAGE_PERIMEE.format(declencheur) in str(info.value)
    assert declencheur in caplog.text

def test_page_perimee_des_omissions_de_tva_cite_la_constante_du_declencheur(caplog):
    """Documentation retirée de la version publique."""
    from db import tva_omissions
    declencheur = sorted(tva_omissions.MESSAGES_DECLENCHEURS)[0]
    caplog.set_level(logging.INFO)
    conn = sqlite3.connect(':memory:')
    try:
        with pytest.raises(tva_omissions.TvaSaisieInvalide) as info:
            tva_omissions._ecrire(conn, _leve(sqlite3.IntegrityError(declencheur)))
    finally:
        conn.close()
    assert str(info.value) == TEXTE_PAGE_PERIMEE.format(declencheur)
    assert declencheur in caplog.text

def test_une_integrite_hors_declencheur_reste_une_integrite():
    """Documentation retirée de la version publique."""
    from db import ca3_deposees
    conn = sqlite3.connect(':memory:')
    try:
        with pytest.raises(sqlite3.IntegrityError) as info:
            with ca3_deposees._atomique(conn):
                raise sqlite3.IntegrityError(TEMOIN)
    finally:
        conn.close()
    assert str(info.value) == TEMOIN

def test_r3_une_integrite_hors_declencheur_des_omissions_de_tva_reste_une_integrite():
    """Documentation retirée de la version publique."""
    from db import tva_omissions
    conn = sqlite3.connect(':memory:')
    try:
        with pytest.raises(sqlite3.IntegrityError) as info:
            tva_omissions._ecrire(conn, _leve(sqlite3.IntegrityError(TEMOIN)))
    finally:
        conn.close()
    assert str(info.value) == TEMOIN
