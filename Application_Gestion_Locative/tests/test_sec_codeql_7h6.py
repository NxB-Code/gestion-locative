"""Documentation retirée de la version publique."""
import io
import textwrap
from pathlib import Path

import pytest

from tests.test_sec_codeql_7f2 import (DONNEES_DEPENSE, _annonces, _annonces_rendues, _corps, _inserer_depense,
                                       _lever_raise_value_error, _montant_en_base, _preparer_route_depenses)

APP = Path(__file__).resolve().parent.parent
TEXTE_REQUIS = "Le montant de la dépense est requis."
TEXTE_DECIMALES = "Deux chiffres au plus après la virgule."
TEXTE_DOSSIER_AUTRE = ("Dossier documentaire non autorisé. Rattachez le document à un bien ou à une société avant d'y joindre "
                       "un fichier.")
TEXTE_DOSSIER_BIEN = ("Dossier documentaire non autorisé. Le bien choisi ne permet pas de ranger un fichier : choisissez un "
                      "autre bien, ou une société, avant d'y joindre un fichier.")

def _inserer_document(identifiant, montant_cents=5000, archive=0, empreinte='', numero=''):
    import database
    database.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, date_emission, "
        "date_expiration, statut, notes, chemin_fichier, nom_affiche, montant_cents, numero_piece, hash_md5, archive) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (identifiant, 'bien', 'BIEN-FICTIF', 'Autre', 'fichier.pdf', '', '', 'Valide', '', '', '', montant_cents, numero,
         empreinte, archive))

def _montant_document(identifiant):
    import database
    return database.fetchone("SELECT montant_cents FROM documents WHERE id_document = ?", (identifiant,))['montant_cents']

def _poster_modification_base(app_test, monkeypatch, identifiant, donnees):
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    return app_test.post(f'/documents/{identifiant}/modifier', data=donnees)

@pytest.mark.parametrize('saisie,refus', [('0', TEXTE_REQUIS), ('0,00', TEXTE_REQUIS), ('0,004', TEXTE_DECIMALES)])
def test_depense_modifier_refuse_un_montant_nul_avant_l_ecriture(app_test, monkeypatch, saisie, refus):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, montant=saisie))
    texte = _corps(reponse) + ' '.join(_annonces(app_test))
    assert refus in texte and 'Résultat à vérifier' not in texte
    assert _montant_en_base() == 1000

@pytest.mark.parametrize('saisie,refus', [('0', TEXTE_REQUIS), ('0,004', TEXTE_DECIMALES)])
def test_depense_ajouter_donne_le_meme_refus_pour_un_montant_nul(app_test, monkeypatch, saisie, refus):
    """Documentation retirée de la version publique."""
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/ajouter', data=dict(DONNEES_DEPENSE, montant=saisie, libelle='Libelle nul ajout'))
    assert refus in _corps(reponse) + ' '.join(_annonces(app_test))
    assert _montant_en_base('Libelle nul ajout') is None

def test_depense_modifier_un_zero_saisi_reste_refuse_et_un_montant_lisible_passe(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, montant='12,50'))
    assert _montant_en_base() == 1250

def test_le_texte_montant_requis_est_une_constante_unique():
    """Documentation retirée de la version publique."""
    import routes.depenses as module
    assert module.MESSAGE_MONTANT_REQUIS == TEXTE_REQUIS
    assert (APP / 'routes' / 'depenses.py').read_text(encoding='utf-8').count(TEXTE_REQUIS) == 1

@pytest.mark.parametrize('saisie', ['-5', '-0,50'])
def test_documents_modifier_refuse_un_montant_negatif_sur_un_document_de_la_base(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    _inserer_document('DOC-H6-NEG')
    reponse = _poster_modification_base(app_test, monkeypatch, 'DOC-H6-NEG', {'montant_euros': saisie})
    assert reponse.status_code == 400 and 'Montant négatif invalide' in _corps(reponse)
    assert _montant_document('DOC-H6-NEG') == 5000

def _poster_ajout_sans_neutraliser_le_dossier(app_test, monkeypatch, donnees):
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    return app_test.post('/documents/ajouter', data=dict({'type_document': 'Autre'}, **donnees))

def test_documents_ajouter_sans_fichier_ne_controle_pas_le_dossier(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _poster_ajout_sans_neutraliser_le_dossier(app_test, monkeypatch, {
        'type_entite': 'syndic', 'id_entite': 'CON', 'montant_euros': '12,50', 'numero_piece': 'NUM-H6-SANS-FICHIER'})
    assert "avant d'y joindre un fichier" not in _corps(reponse) + ' '.join(_annonces(app_test))
    import database
    ligne = database.fetchone("SELECT montant_cents FROM documents WHERE numero_piece = ?", ('NUM-H6-SANS-FICHIER',))
    assert ligne is not None and ligne['montant_cents'] == 1250

def test_documents_ajouter_avec_fichier_dossier_refuse_garde_son_geste(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _poster_ajout_sans_neutraliser_le_dossier(app_test, monkeypatch, {
        'type_entite': 'syndic', 'id_entite': 'CON', 'numero_piece': 'NUM-H6-AVEC-FICHIER',
        'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    assert TEXTE_DOSSIER_AUTRE in _corps(reponse)
    import database
    assert database.fetchone("SELECT 1 FROM documents WHERE numero_piece = ?", ('NUM-H6-AVEC-FICHIER',)) is None

def test_documents_ajouter_document_deja_rattache_a_un_bien_ne_recoit_pas_le_conseil_de_rattacher(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _poster_ajout_sans_neutraliser_le_dossier(app_test, monkeypatch, {
        'type_entite': 'bien', 'id_entite': 'CON', 'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    corps = _corps(reponse)
    assert TEXTE_DOSSIER_BIEN in corps and 'Rattachez le document à un bien' not in corps

@pytest.mark.parametrize('url', ['/depenses/ajouter', '/depenses/DEP-FICTIVE/modifier'])
def test_depense_enregistrement_nature_inconnue_par_la_vraie_source(app_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post(url, data=dict(DONNEES_DEPENSE, nature_travaux='nature-inconnue-fictive'))
    assert 'Nature des travaux inconnue : choisissez dans la liste.' in _corps(reponse) + ' '.join(_annonces(app_test))

def test_rattacher_bien_piece_incompatible_par_la_vraie_source(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    _inserer_document('PJ-H6-ARCHIVEE', archive=1)
    database.execute("INSERT INTO societes (id_societe, nom_societe, archive) VALUES ('SOC-FICTIVE', 'Societe fictive', 0)")
    database.execute("INSERT INTO depenses (id_depense, date_depense, montant, libelle, id_societe, id_document_principal) "
                     "VALUES (?,?,?,?,?,?)", ('DEP-FICTIVE', '2026-03-01', 1000, 'Libelle fictif', 'SOC-FICTIVE',
                                              'PJ-H6-ARCHIVEE'))
    _preparer_route_depenses(monkeypatch)
    monkeypatch.setattr('routes.depenses.proposer_rattachement_bien_depense',
                        lambda d: {'statut': 'pret', 'candidat': {'id_bien': 'BIEN-FICTIF'}, 'raison': ''})
    app_test.post('/depenses/DEP-FICTIVE/rattacher-bien', data={'id_bien': 'BIEN-FICTIF', 'validation_humaine': '1'})
    assert _annonces(app_test) == ['Pièce incompatible avec la société ou le bien de la dépense. Choisissez une autre pièce '
                                   'ou retirez explicitement le lien ; aucun rattachement déplacé.']

def test_importer_formulaire_origine_inconnue_par_la_vraie_source(app_test):
    """Documentation retirée de la version publique."""
    reponse = app_test.get('/documents/importer?origine=inconnue')
    assert reponse.status_code == 400 and "Origine d'import inconnue." in _corps(reponse)

def test_importer_analyser_source_manquante_par_la_vraie_source(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as session:
        session['import_demande_JETON-H6'] = {'origine': 'bien', 'id_entite_source': '', 'etat': 'propre'}
    monkeypatch.setattr('routes.documents_import.est_carte_interne', lambda: True)
    monkeypatch.setattr('routes.documents_import.refus_carte_interne', lambda cle, action, message: 'CARTE:' + message)
    reponse = app_test.post('/documents/importer/analyser', data={'import_demande': 'JETON-H6', 'origine': 'bien'})
    assert "CARTE:L'entité source de l'import est manquante ou incompatible." in _corps(reponse)

def test_importer_preview_origine_inconnue_par_la_vraie_source(app_test):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as session:
        session['import_ia_SESSION-H6'] = {'origine': 'inconnue', 'id_entite_source': '', 'id_bien_prefer': ''}
    reponse = app_test.get('/documents/importer/preview/SESSION-H6')
    assert reponse.status_code == 400 and "Origine d'import inconnue." in _corps(reponse)

def test_importer_sauvegarder_contexte_origine_inconnue_par_la_vraie_source(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    with app_test.session_transaction() as session:
        session['import_ia_SESSION-H6'] = {'origine': 'inconnue', 'id_entite_source': '', 'comporte_ecart_bloquant': False}
    monkeypatch.setattr('routes.documents_import.documents_importer_preview', lambda *a, **k: _annonces_rendues())
    reponse = app_test.post('/documents/importer/sauvegarder', data={'id_session': 'SESSION-H6', 'id_bien': 'BIEN-FICTIF'})
    assert "Origine d'import inconnue." in _corps(reponse)

def test_importer_sauvegarder_ecriture_doublon_par_la_vraie_source(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_document('DOC-H6-EMPREINTE', empreinte='empreinte-fictive-h6')
    with app_test.session_transaction() as session:
        session['import_ia_SESSION-H6'] = {'origine': '', 'id_entite_source': '', 'comporte_ecart_bloquant': False,
                                           'hash_md5': 'empreinte-fictive-h6'}
    monkeypatch.setattr('routes.documents_import._contexte_import', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents_import.documents_importer_preview', lambda *a, **k: _annonces_rendues())
    app_test.post('/documents/importer/sauvegarder', data={'id_session': 'SESSION-H6', 'id_bien': 'BIEN-FICTIF'})
    assert _annonces(app_test)[0] == ("Ce document est deja en base (id : DOC-H6-EMPREINTE). "
                                      "Import ignore pour eviter les doublons.")

def test_le_detecteur_voit_un_raise_sans_appel_et_une_sous_classe_du_module(tmp_path):
    """Documentation retirée de la version publique."""
    source = textwrap.dedent('''
        class SaisieFausse(ValueError):
            pass

        class SaisieFausseBis(SaisieFausse):
            pass

        def appel():
            raise ValueError('x')

        def sans_appel():
            raise ValueError

        def sous_classe():
            raise SaisieFausse('x')

        def sous_sous_classe():
            raise SaisieFausseBis('x')

        def refus():
            raise RefusMetier('x')
    ''')
    chemin = tmp_path / 'module_fictif.py'
    chemin.write_text(source, encoding='utf-8')
    noms = {'appel', 'sans_appel', 'sous_classe', 'sous_sous_classe', 'refus'}
    assert sorted(fonction for fonction, _ligne in _lever_raise_value_error(chemin, noms)) == [
        'appel', 'sans_appel', 'sous_classe', 'sous_sous_classe']

def test_le_detecteur_couvre_ajouter_et_rattacher_de_depenses():
    """Documentation retirée de la version publique."""
    assert _lever_raise_value_error(APP / 'routes' / 'depenses.py', {'depense_ajouter', 'depense_rattacher_bien'}) == []
