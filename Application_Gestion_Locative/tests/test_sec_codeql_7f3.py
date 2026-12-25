"""Documentation retirée de la version publique."""
import ast
import html
import io
import logging
import sqlite3
import zipfile
from pathlib import Path

import pytest
from werkzeug.exceptions import NotFound

from services.refus_metier import MESSAGE_ERREUR_INTERNE, RefusMetier, message_pour_utilisateur
from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
VUE_ENSEMBLE = '/cartographie-patrimoine'
CHEMIN_ANCIEN_REPERE = '/cartographie-patrimoine/ancien-repere'
GESTE = ' Rechargez la page.'

def _corps(reponse):
    return html.unescape(reponse.get_data(as_text=True))

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def _abort_enregistre(monkeypatch, module):
    """Documentation retirée de la version publique."""
    recu = []

    def _abort(code, description=None, **_):
        recu.append((code, description))
        raise NotFound()

    monkeypatch.setattr(module, 'abort', _abort)
    return recu

def _semer_locataire(db_path, id_bien_affecte='BIEN-F3'):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR IGNORE INTO societes (id_societe, nom_societe) VALUES ('SOC-F3', 'SCI Fictive')")
    conn.execute("""INSERT OR IGNORE INTO biens (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base,
                    surface_m2, archive) VALUES ('BIEN-F3', 'Adresse fictive', 'SOC-F3', 70000, 6000, 50.0, 0)""")
    conn.execute("""INSERT OR IGNORE INTO locataires (id_locataire, identite_complete, id_bien_affecte,
                    date_entree_bail, date_expiration_bail, statut_locataire, loyer_hc_bail, charges_bail,
                    depot_garantie, loyer_hc_indexe, solde_report, charges_actuelles)
                    VALUES ('LOC-F3', 'Locataire Fictif', ?, '2026-01-01', '2027-01-01', 'Actif',
                    70000, 6000, 70000, 70000, 0, 6000)""", (id_bien_affecte,))
    conn.commit()
    conn.close()

def _classe(chemin):
    module, nom = chemin.rsplit('.', 1)
    return getattr(__import__(module, fromlist=[nom]), nom)

@pytest.mark.parametrize('chemin', ['services.registre_cpt.RegistreInvalide', 'importer.ValeurRefusee',
                                    'importer.RefusLigne'])
def test_classes_de_refus_converties_sont_des_refus_metier(chemin):
    """Documentation retirée de la version publique."""
    classe = _classe(chemin)
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)

FICHIERS_SANS_VALUE_ERROR_NU = ['db/exports.py', 'db/recovery_bundle.py', 'services/depot_garantie.py',
                                'services/espace_documents.py', 'services/espace_finances.py',
                                'services/documents_fiche.py', 'services/portefeuille_visuel.py',
                                'services/espaces_operationnels.py']

@pytest.mark.parametrize('fichier', FICHIERS_SANS_VALUE_ERROR_NU)
def test_aucun_raise_value_error_nu_dans_les_sources_de_refus(fichier):
    """Documentation retirée de la version publique."""
    arbre = ast.parse((APP / fichier).read_text(encoding='utf-8'))
    restants = [n.lineno for n in ast.walk(arbre) if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call)
                and isinstance(n.exc.func, ast.Name) and n.exc.func.id == 'ValueError']
    assert restants == []

FONCTIONS = [
    ('routes/dashboard.py', {'_analyser_lignes_acemoney', 'export_excel'}),
    ('routes/parametres.py', {'backup_complet_creer', 'backup_complet_restaurer', 'archives_restaurer',
                              '_rendre_espace_operationnel', '_rendre_portefeuille_fiche', 'cartographie_patrimoine',
                              'ancien_repere_vue_ensemble'}),
    ('validators.py', {'valider_locataire'}),
    ('importer.py', {'_controles_locataire', '_traiter_ligne', '_ouvrir_comptabilite_societe'}),
    ('services/registre_cpt.py', {'_ecriture'}),
    ('routes/baux.py', {'baux_importer', 'bail_upload_fichier'}),
    ('routes/edl.py', {'edl_nouveau'}),
    ('helpers_flash.py', {'traduire_erreur_db'}),
]

@pytest.mark.parametrize('fichier,fonctions', FONCTIONS)
def test_aucun_texte_d_exception_dans_les_reponses_des_sites(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

def test_traduire_erreur_db_n_emploie_plus_le_detail_sqlite_dans_son_texte_final():
    """Documentation retirée de la version publique."""
    source = (APP / 'helpers_flash.py').read_text(encoding='utf-8')
    assert 'Détail technique' not in source

def test_branche_finale_ne_montre_pas_le_detail_sqlite_et_le_journalise(app_test, caplog):
    """Documentation retirée de la version publique."""
    from flask import get_flashed_messages
    from helpers_flash import flash_db_error
    with app_test.application.test_request_context('/'):
        with caplog.at_level(logging.WARNING):
            flash_db_error(sqlite3.OperationalError(TEMOIN), 'ce bien')
        messages = get_flashed_messages()
    assert len(messages) == 1
    assert TEMOIN not in messages[0] and 'Détail technique' not in messages[0]

    assert 'Réessayez l\'enregistrement' in messages[0] and 'heure' in messages[0] and 'Traçabilité' not in messages[0]
    assert TEMOIN in caplog.text

def test_branches_reconnues_gardent_leur_texte():
    """Documentation retirée de la version publique."""
    from helpers_flash import traduire_erreur_db
    assert 'est déjà utilisé' in traduire_erreur_db(sqlite3.IntegrityError('UNIQUE constraint failed: biens.siret'), 'ce bien')
    assert 'référence vers une autre entité' in traduire_erreur_db(sqlite3.IntegrityError('FOREIGN KEY constraint failed'), 'ce bien')

TEXTE_DECLENCHEUR = "Part d'une facture répartie archivée : elle ne se désarchive pas."

def test_message_declencheur_reconnait_le_texte_d_un_declencheur_de_la_base(db_test):
    """Documentation retirée de la version publique."""
    from db.declencheurs_connus import message_declencheur
    conn = sqlite3.connect(db_test)
    try:
        assert message_declencheur(conn, sqlite3.IntegrityError(TEXTE_DECLENCHEUR)) == TEXTE_DECLENCHEUR
        assert message_declencheur(conn, sqlite3.IntegrityError(TEMOIN)) is None
        assert message_declencheur(conn, sqlite3.IntegrityError('CHECK constraint failed: x')) is None
    finally:
        conn.close()

def test_registre_traduire_texte_inconnu_ou_contrainte_donne_un_texte_fixe_et_va_au_journal(db_test, caplog):
    """Documentation retirée de la version publique."""
    from services import registre_cpt
    conn = sqlite3.connect(db_test)
    try:
        for texte in ('CHECK constraint failed: ' + TEMOIN, TEMOIN):
            caplog.clear()
            with caplog.at_level(logging.WARNING):
                resultat = registre_cpt._traduire(sqlite3.IntegrityError(texte), conn)
            assert TEMOIN not in resultat and 'constraint' not in resultat
            assert 'vérifiez les montants, les dates et les comptes' in resultat and 'journal' in resultat
            assert TEMOIN in caplog.text
    finally:
        conn.close()

def test_registre_traduire_garde_le_texte_d_un_declencheur_reconnu(db_test):
    """Documentation retirée de la version publique."""
    from services import registre_cpt
    conn = sqlite3.connect(db_test)
    try:
        assert registre_cpt._traduire(sqlite3.IntegrityError(TEXTE_DECLENCHEUR), conn) == TEXTE_DECLENCHEUR
    finally:
        conn.close()

def test_motif_base_texte_inconnu_donne_un_texte_fixe_et_le_declencheur_reste_montre(db_test, caplog):
    """Documentation retirée de la version publique."""
    import importer
    spec = {'colonnes': {}}
    conn = sqlite3.connect(db_test)
    try:
        with caplog.at_level(logging.WARNING):
            _, _, raison = importer._motif_base(sqlite3.OperationalError(TEMOIN), spec, conn)
        assert TEMOIN not in raison and 'journal' in raison and TEMOIN in caplog.text
        _, _, raison = importer._motif_base(sqlite3.IntegrityError(TEXTE_DECLENCHEUR), spec, conn)
        assert raison == 'refusé par la base de données : ' + TEXTE_DECLENCHEUR
        _, _, raison = importer._motif_base(sqlite3.IntegrityError('UNIQUE constraint failed: biens.id_bien'), spec, conn)
        assert raison == 'identifiant déjà utilisé'
    finally:
        conn.close()

CAS_DEPOT = [
    (None, 'Vide', 'Renseignez le nombre de mois de dépôt'),
    ('douze', 'Vide', 'doit être un nombre fini valide'),
    ('-1', 'Vide', 'positif ou nul'),
    ('5', 'Vide', 'Dépôt refusé : Vide, maximum 1 mois'),
    ('1', 'Vide', None),
]

@pytest.mark.parametrize('mois,regime,attendu', CAS_DEPOT)
def test_calculer_depot_refus_par_la_vraie_source(mois, regime, attendu):
    """Documentation retirée de la version publique."""
    from services.depot_garantie import calculer_depot
    if attendu is None:
        assert calculer_depot(mois, 70000, regime) == (1.0, 70000)
        return
    with pytest.raises(RefusMetier) as refus:
        calculer_depot(mois, 70000, regime)
    assert attendu in message_pour_utilisateur(refus.value)

def test_calculer_depot_montant_trop_eleve_est_un_refus_metier():
    """Documentation retirée de la version publique."""
    from services.depot_garantie import calculer_depot
    with pytest.raises(RefusMetier) as refus:
        calculer_depot('2', 9223372036854775807, 'Libre')
    assert message_pour_utilisateur(refus.value) == 'Le montant du dépôt est trop élevé.'

def test_validators_garde_le_texte_du_refus_et_cache_l_erreur_interne(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import validators
    from validators import ValidationError, valider_locataire
    form = {'identite_complete': 'Locataire Fictif', 'id_locataire': 'LOC-F3', 'nb_mois_dg': 'abc'}
    with pytest.raises(ValidationError) as erreur:
        valider_locataire(form, mode='creation', regime_location='Vide')
    assert 'Le nombre de mois de dépôt doit être un nombre fini valide.' in erreur.value.erreurs

    def _panne(*args, **kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr('services.depot_garantie.calculer_depot', _panne)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(ValidationError) as erreur:
            valider_locataire(dict(form, nb_mois_dg='1'), mode='creation', regime_location='Vide')
    assert MESSAGE_ERREUR_INTERNE in erreur.value.erreurs
    assert TEMOIN not in ' '.join(erreur.value.erreurs) and TEMOIN in caplog.text

ENTETE_ACEMONEY = 'Date,Categorie,Tiers,Commentaire,Retrait,Depot,Total\n'

@pytest.mark.parametrize('brut', ['douze', 'inf', 'nan'])
def test_acemoney_montant_illisible_nomme_la_colonne(brut):
    """Documentation retirée de la version publique."""
    from routes.dashboard import _analyser_lignes_acemoney
    csv = ENTETE_ACEMONEY + f'10/04/2026,Travaux,Artisan,Plomberie,{brut},,0\n'
    ligne = _analyser_lignes_acemoney(csv, 'SOC-F3')['lignes'][0]
    assert ligne['statut'] == 'erreur'
    assert 'colonne « Retrait »' in ligne['message'] and brut in ligne['message']
    assert 'could not convert' not in ligne['message']

@pytest.mark.parametrize('brut,centimes', [('12,50', 1250), ('1 200', 120000), ('950.00', 95000)])
def test_acemoney_formes_lues_sont_les_formes_converties(brut, centimes):
    """Documentation retirée de la version publique."""
    from routes.dashboard import _analyser_lignes_acemoney
    csv = ENTETE_ACEMONEY + f'10/04/2026,Travaux,Artisan,Plomberie,"{brut}",,0\n'
    ligne = _analyser_lignes_acemoney(csv, 'SOC-F3')['lignes'][0]
    assert ligne['statut'] == 'a_importer' and ligne['retrait_centimes'] == centimes

def test_acemoney_erreur_interne_donne_le_message_generique_et_va_au_journal(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard

    def _panne(valeur):
        raise ValueError(TEMOIN)
    monkeypatch.setattr(dashboard, '_normaliser_date_acemoney', _panne)
    csv = ENTETE_ACEMONEY + '10/04/2026,Travaux,Artisan,Plomberie,10,,0\n'
    with caplog.at_level(logging.WARNING):
        ligne = dashboard._analyser_lignes_acemoney(csv, 'SOC-F3')['lignes'][0]
    assert ligne['statut'] == 'erreur' and ligne['message'] == MESSAGE_ERREUR_INTERNE
    assert TEMOIN in caplog.text

def test_export_excel_refus_du_perimetre_garde_son_texte_jusqu_a_abort(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard
    recu = _abort_enregistre(monkeypatch, dashboard)
    app_test.get('/export/excel?id_societe=SOC-INCONNUE&id_bien=BIEN-INCONNU')
    app_test.get('/export/excel?id_locataire=LOC-INCONNU')
    assert recu == [(400, 'Le bien sélectionné n’appartient pas à la société sélectionnée.'),
                    (400, 'Locataire ou bail introuvable dans le périmètre sélectionné.')]

def test_export_excel_autres_refus_du_perimetre_par_la_vraie_source(db_test):
    """Documentation retirée de la version publique."""
    from db.exports import resoudre_perimetre_export
    import database
    _semer_locataire(db_test, id_bien_affecte=None)
    with pytest.raises(RefusMetier) as refus:
        resoudre_perimetre_export({'id_locataire': 'LOC-F3'})
    assert message_pour_utilisateur(refus.value) == 'Le locataire sélectionné doit être rattaché à un bien pour cet export filtré.'
    conn = sqlite3.connect(db_test)
    conn.execute("UPDATE locataires SET id_bien_affecte='BIEN-F3' WHERE id_locataire='LOC-F3'")
    conn.commit()
    conn.close()
    with pytest.raises(RefusMetier) as refus:
        resoudre_perimetre_export({'id_locataire': 'LOC-F3', 'id_bien': 'BIEN-AUTRE'})
    assert message_pour_utilisateur(refus.value) == 'Les filtres sélectionnés appartiennent à des périmètres différents.'

def test_export_excel_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.dashboard as dashboard
    recu = _abort_enregistre(monkeypatch, dashboard)

    def _panne(*args, **kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr('db.exports.fetchone', _panne)
    with caplog.at_level(logging.WARNING):
        app_test.get('/export/excel?id_locataire=LOC-F3')
    assert recu == [(400, MESSAGE_ERREUR_INTERNE)] and TEMOIN in caplog.text

TEXTE_PANNE_SAUVEGARDE = ("Sauvegarde complete refusee : vérifiez l'espace libre et les droits du dossier de sauvegarde ; "
                          "le détail est dans le journal.")

@pytest.mark.parametrize('panne,attendu', [
    (OSError(TEMOIN), TEXTE_PANNE_SAUVEGARDE),
    (sqlite3.OperationalError(TEMOIN), TEXTE_PANNE_SAUVEGARDE),
    (ValueError(TEMOIN), 'Sauvegarde complete refusee : ' + MESSAGE_ERREUR_INTERNE),
])
def test_sauvegarde_complete_panne_ne_montre_pas_le_detail(app_test, monkeypatch, tmp_path, caplog, panne, attendu):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.parametres.resoudre_destination_backup', lambda: str(tmp_path))

    def _panne(*args, **kwargs):
        raise panne
    monkeypatch.setattr('db.recovery_bundle.creer_ensemble', _panne)
    with caplog.at_level(logging.WARNING):
        reponse = app_test.post('/backup/complet/creer', data={'fermeture_autres_instances': 'oui'})
    assert reponse.status_code == 302
    messages = _annonces(app_test)
    assert messages == [attendu]
    assert TEMOIN in caplog.text

def _racine_de_restauration(monkeypatch, tmp_path):
    racine = tmp_path / 'racine'
    racine.mkdir()
    monkeypatch.setattr('db.recovery_bundle._racine_restauration', lambda: str(racine.resolve()))
    return racine

def test_restauration_complete_refus_hors_du_dossier_personnel_garde_son_texte(app_test, monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    _racine_de_restauration(monkeypatch, tmp_path)
    archive = tmp_path / 'ensemble.zip'
    archive.write_bytes(b'')
    (tmp_path / 'ailleurs').mkdir()
    app_test.post('/backup/complet/restaurer', data={'chemin_ensemble': str(archive),
                                                      'nouveau_dossier': str(tmp_path / 'ailleurs' / 'neuf')})
    assert any("Choisissez le nouveau dossier dans votre dossier personnel. Aucun dossier n'a été créé." in m
               for m in _annonces(app_test))

def test_restauration_complete_refus_du_manifeste_garde_son_texte(app_test, monkeypatch, tmp_path):
    """Documentation retirée de la version publique."""
    racine = _racine_de_restauration(monkeypatch, tmp_path)
    archive = tmp_path / 'ensemble.zip'
    with zipfile.ZipFile(archive, 'w') as ensemble:
        ensemble.writestr('manifest.json', '[]')
    app_test.post('/backup/complet/restaurer', data={'chemin_ensemble': str(archive),
                                                      'nouveau_dossier': str(racine / 'neuf')})
    assert any('Manifeste de sauvegarde invalide.' in m for m in _annonces(app_test))

def test_restauration_complete_fichier_non_zip_donne_un_texte_fixe(app_test, monkeypatch, tmp_path, caplog):
    """Documentation retirée de la version publique."""
    racine = _racine_de_restauration(monkeypatch, tmp_path)
    archive = tmp_path / 'ensemble.zip'
    archive.write_bytes(b'ceci n est pas un zip')
    with caplog.at_level(logging.WARNING):
        app_test.post('/backup/complet/restaurer', data={'chemin_ensemble': str(archive),
                                                          'nouveau_dossier': str(racine / 'neuf')})
    messages = ' '.join(_annonces(app_test))
    assert 'zip file' not in messages and "n'est pas un ensemble ZIP lisible" in messages

@pytest.mark.parametrize('panne', [OSError(TEMOIN), KeyError(TEMOIN), ValueError(TEMOIN)])
def test_restauration_complete_panne_interne_ne_montre_pas_le_detail(app_test, monkeypatch, tmp_path, caplog, panne):
    """Documentation retirée de la version publique."""
    racine = _racine_de_restauration(monkeypatch, tmp_path)
    archive = tmp_path / 'ensemble.zip'
    archive.write_bytes(b'')

    def _panne(*args, **kwargs):
        raise panne
    monkeypatch.setattr('db.recovery_bundle.restaurer_ensemble', _panne)
    with caplog.at_level(logging.WARNING):
        app_test.post('/backup/complet/restaurer', data={'chemin_ensemble': str(archive),
                                                          'nouveau_dossier': str(racine / 'neuf')})
    messages = ' '.join(_annonces(app_test))
    assert TEMOIN not in messages and 'le dossier actuel est conserve' in messages and 'journal' in messages
    assert TEMOIN in caplog.text

def test_archives_restaurer_declencheur_reconnu_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    def _refus(*args, **kwargs):
        raise sqlite3.IntegrityError(TEXTE_DECLENCHEUR)
    monkeypatch.setattr('routes.parametres.restaurer_entite', _refus)
    app_test.post('/archives/biens/BIEN-F3/restaurer')
    assert _annonces(app_test) == ['Restauration refusée : ' + TEXTE_DECLENCHEUR]

def test_archives_restaurer_texte_sqlite_inconnu_ne_sort_pas(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    def _refus(*args, **kwargs):
        raise sqlite3.IntegrityError('UNIQUE constraint failed: ' + TEMOIN)
    monkeypatch.setattr('routes.parametres.restaurer_entite', _refus)
    with caplog.at_level(logging.WARNING):
        app_test.post('/archives/biens/BIEN-F3/restaurer')
    messages = ' '.join(_annonces(app_test))

    assert TEMOIN not in messages and 'Restauration refusée' in messages and 'app_errors.log' in messages
    assert 'le détail est dans le journal' not in messages
    assert TEMOIN in caplog.text

def test_espace_navigation_refus_garde_son_texte_jusqu_a_abort(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    recu = _abort_enregistre(monkeypatch, parametres)
    app_test.get('/espace/finances?source=inconnue')
    assert recu == [(404, 'Source financière inconnue')]

def test_espace_navigation_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    recu = _abort_enregistre(monkeypatch, parametres)

    def _panne(*args, **kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr('services.espace_finances.construire_operations', _panne)
    with caplog.at_level(logging.WARNING):
        app_test.get('/espace/finances')
    assert recu == [(404, MESSAGE_ERREUR_INTERNE)] and TEMOIN in caplog.text

def test_portefeuille_fiche_refus_et_erreur_interne(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    recu = _abort_enregistre(monkeypatch, parametres)
    app_test.get('/portefeuille/biens/BIEN-INCONNU')
    assert recu and recu[0][0] == 404 and recu[0][1] != MESSAGE_ERREUR_INTERNE
    assert 'indisponible' in recu[0][1]

def test_portefeuille_fiche_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    recu = _abort_enregistre(monkeypatch, parametres)

    def _panne(*args, **kwargs):
        raise ValueError(TEMOIN)
    monkeypatch.setattr('services.portefeuille_visuel.construire_fiche_portefeuille', _panne)
    with caplog.at_level(logging.WARNING):
        app_test.get('/portefeuille/biens/BIEN-F3')
    assert recu == [(404, MESSAGE_ERREUR_INTERNE)] and TEMOIN in caplog.text

def test_services_des_espaces_refusent_par_des_refus_metier(db_test):
    """Documentation retirée de la version publique."""
    from services.espace_documents import construire_bibliotheque
    from services.espace_finances import construire_operations
    from services.portefeuille_visuel import construire_portefeuille_visuel
    for appel in (lambda: construire_portefeuille_visuel('SOC-INCONNUE'),
                  lambda: construire_bibliotheque('SOC-INCONNUE', '', ''),
                  lambda: construire_operations('SOC-INCONNUE', 'depenses', '', '')):
        with pytest.raises(RefusMetier):
            appel()

def _panne_de_la_carte(monkeypatch):
    import services.cartographie_patrimoine as carte

    def _echec(**_):
        raise RuntimeError(TEMOIN)
    monkeypatch.setattr(carte, 'construire_cartographie_patrimoine', _echec)

def test_point5_la_page_de_la_carte_part_du_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    _panne_de_la_carte(monkeypatch)
    with caplog.at_level(logging.WARNING):
        page = _corps(app_test.get(VUE_ENSEMBLE))
    assert page.count(MESSAGE_ERREUR_INTERNE + GESTE) >= 2
    assert 'Echec de generation' not in page and 'Cartographie indisponible' not in page and TEMOIN not in page
    assert TEMOIN in caplog.text

@pytest.fixture
def table_serveur(monkeypatch):
    """Documentation retirée de la version publique."""
    import services.cartographie_patrimoine as carte
    import routes.parametres as parametres
    class _Table(dict):
        appels = None

    table = _Table()
    table.appels = []
    monkeypatch.setattr(carte, 'construire_cartographie_patrimoine', lambda **_: {'societes': []})
    monkeypatch.setattr(parametres, '_enrichir_liens_cartographie_patrimoine', lambda _graphe: None)

    def _groupes(_graphe, id_societe, lecture):
        table.appels.append((id_societe, lecture))
        return [], table, None
    monkeypatch.setattr(parametres, '_groupes_vue_ensemble', _groupes)
    return table

def test_point6_echec_du_recalcul_a_son_propre_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _panne_de_la_carte(monkeypatch)
    reponse = app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=n1')
    assert reponse.status_code == 302 and reponse.headers['Location'].endswith(VUE_ENSEMBLE)
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE + GESTE]

def test_point6_cle_inconnue_garde_le_texte_plus_disponible(app_test, table_serveur):
    """Documentation retirée de la version publique."""
    page = _corps(app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=inconnue', follow_redirects=True))
    assert page.count('Cet ancien repère n’est plus disponible.') == 1 and 'Rechargez la page' not in page

def test_point18_la_cible_ne_survit_pas_a_l_echec_du_retour(app_test, table_serveur, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    table_serveur['n1'] = '/cartographie-patrimoine?lecture=intermediaire&nav_retour=jeton-fictif'

    def _echec(adresse, *args, **kwargs):
        raise RuntimeError(TEMOIN)
    monkeypatch.setattr(parametres, '_retour_vers_vue_ensemble', _echec)
    reponse = app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=n1')
    assert reponse.status_code == 302 and reponse.headers['Location'].endswith(VUE_ENSEMBLE)
    assert TEMOIN not in reponse.headers['Location'] and 'nav_retour' not in reponse.headers['Location']

def test_point19_le_retour_rend_la_societe_et_la_vue(app_test, table_serveur):
    """Documentation retirée de la version publique."""
    from urllib.parse import parse_qsl, urlsplit
    from services.navigation_unifiee import lire_retour
    table_serveur['n1'] = '/cartographie-patrimoine?lecture=detenteur&nav_retour=jeton-fictif'
    reponse = app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=n1&id_societe=SOC-F3&lecture=detenteur')
    assert table_serveur.appels[-1:] == [('SOC-F3', 'detenteur')]
    jeton = dict(parse_qsl(urlsplit(reponse.headers['Location']).query))['nav_retour']
    with app_test.application.test_request_context(VUE_ENSEMBLE):
        retour = lire_retour(jeton)
    cible = urlsplit(retour)
    assert cible.path == VUE_ENSEMBLE and dict(parse_qsl(cible.query)) == {'id_societe': 'SOC-F3', 'lecture': 'detenteur'}

def test_point19_sans_parametres_le_retour_reste_la_vue_d_ensemble(app_test, table_serveur):
    """Documentation retirée de la version publique."""
    from urllib.parse import parse_qsl, urlsplit
    from services.navigation_unifiee import lire_retour
    table_serveur['n1'] = '/cartographie-patrimoine?lecture=intermediaire&nav_retour=jeton-fictif'
    reponse = app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=n1')
    jeton = dict(parse_qsl(urlsplit(reponse.headers['Location']).query))['nav_retour']
    with app_test.application.test_request_context(VUE_ENSEMBLE):
        assert lire_retour(jeton) == VUE_ENSEMBLE
    assert table_serveur.appels[-1:] == [(None, 'societe')]

TEXTE_NOM_VIDE = ('Le nom du fichier est vide après sécurisation : renommez le fichier avec des lettres ou des chiffres, '
                  'puis recommencez.')

def test_bail_upload_fichier_nom_vide_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.baux.get_bail', lambda id_bail: {'id_locataire': 'LOC-F3'})
    monkeypatch.setattr('helpers.secure_filename', lambda nom: '')
    reponse = app_test.post('/bail/1/upload-fichier', data={'fichier_bail': (io.BytesIO(b'contenu fictif'), 'bail.pdf')},
                            content_type='multipart/form-data')
    assert reponse.status_code == 302
    assert TEXTE_NOM_VIDE in _annonces(app_test)

def test_baux_importer_nom_vide_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.baux as baux
    monkeypatch.setattr(baux, 'get_locataire', lambda id_locataire: {'id_locataire': id_locataire, 'identite_complete': 'Locataire Fictif'})
    monkeypatch.setattr(baux, '_blocage_dpe_import', lambda *args, **kwargs: None)
    monkeypatch.setattr(baux, '_rendre_fiche', lambda *args, **kwargs: '')
    importes = []
    monkeypatch.setattr(baux, 'importer_bail_ancien', lambda *args, **kwargs: importes.append(1) or (1, 0))
    monkeypatch.setattr('helpers.secure_filename', lambda nom: '')
    app_test.post('/locataire/LOC-F3/baux/importer', data={'fichier_bail': (io.BytesIO(b'contenu fictif'), 'bail.pdf')},
                  content_type='multipart/form-data')
    assert TEXTE_NOM_VIDE in _annonces(app_test) and importes == []

def test_edl_nouveau_nom_vide_garde_son_texte_et_ne_garde_aucun_edl(db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    import routes.edl as mod_edl
    from db import core as db_core
    from tests.test_correction_p5_05_edl_document import _build_edl_test_app, _seed_base_edl
    monkeypatch.setattr(db_core, 'DB_PATH', db_test)
    monkeypatch.setattr(database, 'DB_PATH', db_test)
    _seed_base_edl(db_test)
    monkeypatch.setattr(mod_edl, 'get_bien', lambda id_bien: {'id_bien': id_bien, 'adresse_complete': 'Adresse fictive'})
    monkeypatch.setattr(mod_edl, 'fetchall', lambda q, p=(): [{'id_locataire': 'LOC-EDL', 'identite_complete': 'Jean Dupont'}])
    monkeypatch.setattr('helpers.secure_filename', lambda nom: '')
    with _build_edl_test_app().test_client() as client:
        reponse = client.post('/bien/BIEN-EDL/edl/nouveau', content_type='multipart/form-data', data={
            'id_locataire': 'LOC-EDL', 'date_edl': '2026-04-12', 'type_edl': 'Entree', 'realise_par': '',
            'document_edl': (io.BytesIO(b'contenu fictif'), 'edl.pdf')})
    assert TEXTE_NOM_VIDE in _corps(reponse)
    conn = sqlite3.connect(db_test)
    try:
        assert conn.execute("SELECT COUNT(*) FROM etats_lieux WHERE id_bien='BIEN-EDL'").fetchone()[0] == 0
    finally:
        conn.close()

def _semer_societes(db_path, *identifiants):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_path)
    for identifiant in identifiants:
        conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                     "VALUES (?, ?, 'SCI', 'IR', 0)", (identifiant, 'Societe ' + identifiant))
        conn.execute("INSERT INTO biens (id_bien, adresse_complete, id_societe, loyer_hc_base, charges_base, surface_m2, "
                     "archive) VALUES (?, 'Adresse fictive', ?, 70000, 6000, 50.0, 0)", ('BIEN-' + identifiant, identifiant))
    conn.commit()
    conn.close()

def test_r2_point1_surface_zero_donne_le_texte_du_declencheur_par_la_vraie_route(app_test, db_test):
    """Documentation retirée de la version publique."""
    conn = sqlite3.connect(db_test)
    conn.execute("INSERT INTO societes (id_societe, nom_societe, forme_juridique, regime_fiscal, archive) "
                 "VALUES ('SOC-F3', 'Societe fictive', 'SCI', 'IR', 0)")
    conn.commit()
    conn.close()
    reponse = app_test.post('/biens/ajouter', data={'id_bien': 'BIEN-ZERO', 'adresse_numero_rue': 'Adresse fictive',
                                                    'type_lot': 'Appartement', 'regime_location': 'Vide',
                                                    'statut_bien': 'Loué', 'id_societe': 'SOC-F3', 'surface_m2': '0'})
    page = _corps(reponse) + ' '.join(_annonces(app_test))
    assert 'surface_m2 doit être > 0' in page and 'Réessayez' not in page
    conn = sqlite3.connect(db_test)
    try:
        assert conn.execute("SELECT COUNT(*) FROM biens WHERE id_bien='BIEN-ZERO'").fetchone()[0] == 0
    finally:
        conn.close()

def test_r2_point1_texte_inconnu_garde_le_repli_sans_le_detail(app_test, caplog):
    """Documentation retirée de la version publique."""
    from flask import get_flashed_messages
    from helpers_flash import flash_db_error
    with app_test.application.test_request_context('/'):
        with caplog.at_level(logging.WARNING):
            flash_db_error(sqlite3.IntegrityError(TEMOIN), 'ce bien')
        messages = get_flashed_messages()
    assert TEMOIN not in messages[0] and 'Réessayez' in messages[0] and TEMOIN in caplog.text

def test_r2_point2_le_repli_ne_promet_plus_le_journal(app_test):
    """Documentation retirée de la version publique."""
    from helpers_flash import traduire_erreur_db
    with app_test.application.test_request_context('/'):
        texte = traduire_erreur_db(sqlite3.OperationalError(TEMOIN), 'ce bien')
    assert 'Traçabilité' not in texte and 'journal' not in texte

    assert "Réessayez l'enregistrement" in texte and "notez l'heure" in texte
    assert 'app_errors.log' in texte and 'signalez' not in texte

def test_r2_point3_societe_inconnue_est_un_repere_disparu(app_test, db_test):
    """Documentation retirée de la version publique."""
    _semer_societes(db_test, 'SOC-A')
    reponse = app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=societe:SOC-A&id_societe=SOC-INCONNUE')
    assert reponse.status_code == 302
    assert reponse.headers['Location'].endswith(VUE_ENSEMBLE) and 'INCONNUE' not in reponse.headers['Location']
    annonces = _annonces(app_test)
    assert annonces == ['Cet ancien repère n’est plus disponible. Choisissez un dossier dans la vue d’ensemble.']
    suivie = app_test.get(reponse.headers['Location'])
    assert suivie.status_code == 200 and MESSAGE_ERREUR_INTERNE not in _corps(suivie)

def test_r2_point4_le_resultat_depend_de_id_societe_par_la_vraie_fonction(app_test, db_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.parametres as parametres
    import services.cartographie_patrimoine as carte
    _semer_societes(db_test, 'SOC-A', 'SOC-B')
    calcul_reel, groupes_reel = carte.construire_cartographie_patrimoine, parametres._groupes_vue_ensemble
    vus_calcul, retenues = [], []

    def _calcul(**kwargs):
        vus_calcul.append(kwargs.get('id_societe'))
        return calcul_reel(**kwargs)

    def _groupes(graphe, id_societe, lecture):
        resultat = groupes_reel(graphe, id_societe, lecture)
        retenues.append(resultat[2]['id_societe'] if resultat[2] else None)
        return resultat
    monkeypatch.setattr(carte, 'construire_cartographie_patrimoine', _calcul)
    monkeypatch.setattr(parametres, '_groupes_vue_ensemble', _groupes)
    for requete in ('&id_societe=SOC-A', '&id_societe=SOC-B', ''):
        app_test.get(CHEMIN_ANCIEN_REPERE + '?cle=societe:SOC-A' + requete)
    assert vus_calcul == ['SOC-A', 'SOC-B', None]
    assert retenues == ['SOC-A', 'SOC-B', None]

def test_r2_facultatif_restauration_d_archive_lecture_du_schema_en_panne(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    def _refus(*args, **kwargs):
        raise sqlite3.IntegrityError(TEMOIN)

    def _panne(*args, **kwargs):
        raise sqlite3.OperationalError('lecture du schéma impossible')
    monkeypatch.setattr('routes.parametres.restaurer_entite', _refus)
    monkeypatch.setattr('routes.parametres.message_declencheur', _panne)
    reponse = app_test.post('/archives/biens/BIEN-F3/restaurer')
    assert reponse.status_code == 302
    messages = ' '.join(_annonces(app_test))
    assert TEMOIN not in messages and 'Restauration refusée' in messages and 'app_errors.log' in messages

def test_r3_point1_un_seul_texte_de_repli_pour_les_deux_replis(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from helpers_flash import TEXTE_DETAIL_DANS_LE_FICHIER, traduire_erreur_db
    assert 'app_errors.log' in TEXTE_DETAIL_DANS_LE_FICHIER
    repli_base = traduire_erreur_db(sqlite3.OperationalError(TEMOIN), 'ce bien')

    def _refus(*args, **kwargs):
        raise sqlite3.IntegrityError(TEMOIN)
    monkeypatch.setattr('routes.parametres.restaurer_entite', _refus)
    app_test.post('/archives/biens/BIEN-F3/restaurer')
    repli_archive = ' '.join(_annonces(app_test))
    for repli in (repli_base, repli_archive):
        assert TEXTE_DETAIL_DANS_LE_FICHIER in repli
        assert 'Traçabilité' not in repli and 'signalez-la' not in repli and 'le détail est dans le journal' not in repli

def test_r3_point2_une_operational_error_n_ouvre_aucune_connexion(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from flask import get_flashed_messages
    import db.core as db_core
    from helpers_flash import flash_db_error
    ouvertures = []
    ouvrir = db_core.get_db_context

    def _espion(*args, **kwargs):
        ouvertures.append(1)
        return ouvrir(*args, **kwargs)
    monkeypatch.setattr(db_core, 'get_db_context', _espion)
    with app_test.application.test_request_context('/'):
        flash_db_error(sqlite3.OperationalError('database is locked'), 'ce bien')
        repli = get_flashed_messages()
    assert ouvertures == [] and 'Réessayez' in repli[0]
    with app_test.application.test_request_context('/'):
        flash_db_error(sqlite3.IntegrityError(TEXTE_DECLENCHEUR), 'ce bien')
        declencheur = get_flashed_messages()
    assert ouvertures == [1] and TEXTE_DECLENCHEUR in declencheur[0]
