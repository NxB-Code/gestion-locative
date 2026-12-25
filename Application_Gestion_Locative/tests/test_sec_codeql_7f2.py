"""Documentation retirée de la version publique."""
import ast
import contextlib
import html
import io
import types
from pathlib import Path

import pytest

from tests.test_sec_codeql_6a import _appels_str_de_l_exception

APP = Path(__file__).resolve().parent.parent
TEMOIN = "détail interne témoin C:/chemin/fictif"
TEXTE_REFUS = "Refus fictif écrit pour le bailleur : corrigez la saisie puis recommencez."

def _lever(exc):
    def _fonction(*args, **kwargs):
        raise exc
    return _fonction

def _annonces_rendues(*args, **kwargs):
    """Documentation retirée de la version publique."""
    from flask import get_flashed_messages
    return '\n'.join(get_flashed_messages())

def _annonces(app):
    with app.session_transaction() as session:
        return [texte for _, texte in session.get('_flashes', [])]

def _corps(reponse):
    return html.unescape(reponse.get_data(as_text=True))

class _Connexion:
    """Documentation retirée de la version publique."""

    def __init__(self, ligne=None):
        self.ligne = ligne

    def execute(self, *args, **kwargs):
        return self

    def fetchone(self):
        return self.ligne

    def fetchall(self):
        return [] if self.ligne is None else [self.ligne]

def _contexte(ligne=None):
    connexion = _Connexion(ligne)
    return lambda *a, **k: contextlib.nullcontext(connexion)

def _refus_metier(texte=TEXTE_REFUS):
    from services.refus_metier import RefusMetier
    return RefusMetier(texte)

def _lever_raise_value_error(chemin, noms):
    """Documentation retirée de la version publique."""
    arbre = ast.parse(chemin.read_text(encoding='utf-8'))
    nus = {'ValueError'}
    changement = True
    while changement:
        changement = False
        for classe in ast.walk(arbre):
            if (isinstance(classe, ast.ClassDef) and classe.name not in nus
                    and any(isinstance(base, ast.Name) and base.id in nus for base in classe.bases)):
                nus.add(classe.name)
                changement = True
    trouves = []
    for fonction in ast.walk(arbre):
        if isinstance(fonction, ast.FunctionDef) and fonction.name in noms:
            for noeud in ast.walk(fonction):
                if not isinstance(noeud, ast.Raise) or noeud.exc is None:
                    continue
                cible = noeud.exc.func if isinstance(noeud.exc, ast.Call) else noeud.exc
                if isinstance(cible, ast.Name) and cible.id in nus:
                    trouves.append((fonction.name, noeud.lineno))
    return trouves

def _classes():
    from db.depenses_rattachement import RattachementInvalide
    from db.depenses_teom import PartTeomInvalide
    from db.nature_travaux import NatureInvalide
    from db.pieces_operations import DepotRefuse
    return [PartTeomInvalide, NatureInvalide, DepotRefuse, RattachementInvalide]

@pytest.mark.parametrize('indice', range(4))
def test_chaque_classe_de_refus_est_un_refus_metier_et_un_value_error(indice):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    classe = _classes()[indice]
    assert issubclass(classe, RefusMetier) and issubclass(classe, ValueError)
    for attrapee in (ValueError, classe, RefusMetier):
        try:
            if classe.__name__ == 'RattachementInvalide':
                raise classe('V1', TEXTE_REFUS)
            raise classe(TEXTE_REFUS)
        except attrapee as exc:
            assert message_pour_utilisateur(exc) == TEXTE_REFUS == exc.message_utilisateur

def test_rattachement_invalide_garde_son_code():
    """Documentation retirée de la version publique."""
    from db.depenses_rattachement import RattachementInvalide
    exc = RattachementInvalide('V9', TEXTE_REFUS)
    assert exc.code == 'V9' and exc.message_utilisateur == TEXTE_REFUS

def test_valider_piece_leve_des_refus_metier_au_texte_inchange():
    """Documentation retirée de la version publique."""
    import services.depense_document as module
    from services.refus_metier import RefusMetier
    with pytest.raises(RefusMetier) as info:
        module.valider_piece(_Connexion(None), 'PJ-FICTIVE', 'SOC-FICTIVE', '')
    assert info.value.message_utilisateur == 'Pièce introuvable. Choisissez une pièce classée ou retirez explicitement le lien.'
    with pytest.raises(RefusMetier) as info:
        module.valider_piece(_Connexion({'id_document': 'PJ-FICTIVE', 'archive': 1, 'statut': 'Valide'}),
                             'PJ-FICTIVE', 'SOC-FICTIVE', '')
    assert info.value.message_utilisateur == 'Cette pièce est archivée. Choisissez une pièce active.'
    original = module.perimetre_document
    module.perimetre_document = lambda conn, doc: ([], None)
    try:
        with pytest.raises(RefusMetier) as info:
            module.valider_piece(_Connexion({'id_document': 'PJ-FICTIVE', 'archive': 0, 'statut': 'Valide'}),
                                 'PJ-FICTIVE', 'SOC-FICTIVE', '')
    finally:
        module.perimetre_document = original
    assert info.value.message_utilisateur == (
        'Pièce incompatible avec la société ou le bien de la dépense. Choisissez une autre pièce ou retirez '
        'explicitement le lien ; aucun rattachement déplacé.')

DONNEES_DEPENSE = {'montant': '10,00', 'date_depense': '2026-03-01', 'id_societe': '', 'id_bien': '', 'categorie': '',
                   'libelle': 'Libelle fictif', 'recuperable': '0'}
DEPENSE_FICTIVE = {'id_depense': 'DEP-FICTIVE', 'montant': 1000, 'date_depense': '2026-03-01', 'id_societe': '',
                   'id_bien': '', 'categorie': '', 'recuperable': 0, 'archive': 0, 'id_travaux': '', 'sans_travail': 0,
                   'id_facture_repartie': '', 'nature_travaux': '', 'part_teom': None, 'id_ligne_bancaire': ''}

def _poster_depense(app_test, monkeypatch, url, exc):
    monkeypatch.setattr('routes.depenses.render_operations', _annonces_rendues)
    monkeypatch.setattr('routes.depenses._bien_appartient_societe', lambda *a: True)
    monkeypatch.setattr('routes.depenses.lire_part_teom_du_formulaire', _lever(exc))
    monkeypatch.setattr('routes.depenses.get_depense', lambda identifiant: dict(DEPENSE_FICTIVE))
    return app_test.post(url, data=DONNEES_DEPENSE)

@pytest.mark.parametrize('url', ['/depenses/ajouter', '/depenses/DEP-FICTIVE/modifier'])
def test_depense_enregistrement_un_refus_garde_son_texte_a_l_ecran(app_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    reponse = _poster_depense(app_test, monkeypatch, url, _refus_metier())
    assert TEXTE_REFUS in _corps(reponse)

@pytest.mark.parametrize('url', ['/depenses/ajouter', '/depenses/DEP-FICTIVE/modifier'])
def test_depense_enregistrement_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog, url):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _poster_depense(app_test, monkeypatch, url, ValueError(TEMOIN))
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('url', ['/depenses/ajouter', '/depenses/DEP-FICTIVE/modifier'])
def test_depense_nature_invalide_garde_son_texte(app_test, monkeypatch, url):
    """Documentation retirée de la version publique."""
    from db.nature_travaux import NatureInvalide
    monkeypatch.setattr('routes.depenses.render_operations', _annonces_rendues)
    monkeypatch.setattr('routes.depenses._bien_appartient_societe', lambda *a: True)
    monkeypatch.setattr('routes.depenses.get_depense', lambda identifiant: dict(DEPENSE_FICTIVE))
    monkeypatch.setattr('routes.depenses.lire_nature_du_formulaire', _lever(NatureInvalide(TEXTE_REFUS)))
    reponse = app_test.post(url, data=DONNEES_DEPENSE)
    assert TEXTE_REFUS in _corps(reponse)

def _poster_rattacher(app_test, monkeypatch, exc):
    monkeypatch.setattr('routes.depenses.get_depense', lambda identifiant: dict(DEPENSE_FICTIVE, id_societe='SOC-FICTIVE'))
    monkeypatch.setattr('routes.depenses.refus_geste_part', lambda *a, **k: None)
    monkeypatch.setattr('routes.depenses._bien_appartient_societe', lambda *a: True)
    monkeypatch.setattr('routes.depenses.proposer_rattachement_bien_depense',
                        lambda d: {'statut': 'pret', 'candidat': {'id_bien': 'BIEN-FICTIF'}, 'raison': ''})
    monkeypatch.setattr('routes.depenses.backup_db', lambda *a, **k: None)
    monkeypatch.setattr('routes.depenses.get_db_context', _lever(exc))
    return app_test.post('/depenses/DEP-FICTIVE/rattacher-bien',
                         data={'id_bien': 'BIEN-FICTIF', 'validation_humaine': '1'})

def _poster_travail_paye(app_test, monkeypatch, remplacement_contexte, dep=None):
    monkeypatch.setattr('routes.depenses.get_depense',
                        lambda identifiant: dict(dep or DEPENSE_FICTIVE, id_bien='BIEN-FICTIF', id_societe='SOC-FICTIVE'))
    monkeypatch.setattr('routes.depenses.backup_db', lambda *a, **k: None)
    monkeypatch.setattr('routes.depenses.get_db_context', remplacement_contexte)
    return app_test.post('/depenses/DEP-FICTIVE/travail-paye', data={'id_travaux': 'TRAV-FICTIF'})

def test_rattacher_bien_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _poster_rattacher(app_test, monkeypatch, _refus_metier())
    assert _annonces(app_test) == [TEXTE_REFUS]

def test_rattacher_bien_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _poster_rattacher(app_test, monkeypatch, ValueError(TEMOIN))
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def test_travail_paye_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _poster_travail_paye(app_test, monkeypatch, _lever(_refus_metier()))
    assert _annonces(app_test) == [TEXTE_REFUS]

def test_travail_paye_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _poster_travail_paye(app_test, monkeypatch, _lever(ValueError(TEMOIN)))
    assert _annonces(app_test) == [MESSAGE_ERREUR_INTERNE]
    assert TEMOIN in caplog.text

def test_travail_paye_les_refus_ecrits_dans_la_route_gardent_leur_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    changee = "La dépense a changé depuis l'ouverture de la liste. Rechargez-la avant de réessayer."
    archivee = "Cette dépense est archivée : elle ne peut pas payer un travail."
    _poster_travail_paye(app_test, monkeypatch, _contexte(None))
    assert _annonces(app_test) == [changee]
    ligne = dict(DEPENSE_FICTIVE, id_bien='BIEN-FICTIF', id_societe='SOC-FICTIVE', archive=1)
    _poster_travail_paye(app_test, monkeypatch, _contexte(dict(ligne)), dep=dict(ligne))
    assert changee not in _annonces(app_test)[-1:] and _annonces(app_test)[-1] == archivee
    monkeypatch.setattr('routes.depenses._refus_lien_travail', lambda conn, d, id_travaux: ("Lien fictif refusé.", ''))
    ligne = dict(DEPENSE_FICTIVE, id_bien='BIEN-FICTIF', id_societe='SOC-FICTIVE')
    _poster_travail_paye(app_test, monkeypatch, _contexte(dict(ligne)), dep=dict(ligne))
    assert _annonces(app_test)[-1] == "Lien fictif refusé."

def test_depot_de_piece_un_refus_garde_son_texte_a_l_ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    monkeypatch.setattr(po, 'deposer_piece', _lever(po.DepotRefuse(TEXTE_REFUS)))
    app_test.post('/pieces/depense/DEP-FICTIVE/deposer', data={})
    assert _annonces(app_test) == ["Pièce non enregistrée : " + TEXTE_REFUS]

def _poster_ajout_document(app_test, monkeypatch, donnees):
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    monkeypatch.setattr('routes.documents.dossier_upload_confine', lambda *a: None)
    base = {'type_entite': 'bien', 'id_entite': 'BIEN-FICTIF', 'type_document': 'Autre'}
    return app_test.post('/documents/ajouter', data=dict(base, **donnees))

@pytest.mark.parametrize('donnees,texte', [
    ({'montant_euros': 'abc'}, "Montant illisible : « abc » n'est pas un montant en euros ; saisissez par exemple 123,45."),
    ({'montant_euros': '-5'}, 'Montant négatif invalide'),
    ({'date_emission': '2026-02-01', 'date_expiration': '2026-01-01'}, "Date d'expiration avant date d'émission"),
    ({'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.exe')}, 'Ce type de fichier n’est pas accepté.'),
])
def test_documents_ajouter_les_refus_ecrits_dans_la_route_gardent_leur_texte(app_test, monkeypatch, donnees, texte):
    """Documentation retirée de la version publique."""
    reponse = _poster_ajout_document(app_test, monkeypatch, donnees)
    assert texte in _corps(reponse)

def test_documents_ajouter_le_refus_de_doublon_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.doublons_depenses.doublons_de_document', lambda *a, **k: [])
    monkeypatch.setattr('routes.documents._refus_doublon_document', lambda *a, **k: (TEXTE_REFUS, False))
    reponse = _poster_ajout_document(app_test, monkeypatch, {})
    assert TEXTE_REFUS in _corps(reponse)

def test_documents_ajouter_un_refus_metier_leve_plus_bas_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.documents.valider_liaison_document_locataire', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents.valider_document_bail_unique_locataire', _lever(_refus_metier()))
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    monkeypatch.setattr('routes.documents.dossier_upload_confine', lambda *a: None)
    reponse = app_test.post('/documents/ajouter',
                            data={'type_entite': 'locataire', 'id_entite': 'LOC-FICTIF', 'type_document': 'Bail'})
    assert TEXTE_REFUS in _corps(reponse)

TEXTE_DOSSIER = "Dossier documentaire non autorisé. Rattachez le document à un bien ou à une société avant d'y joindre un fichier."

def test_documents_ajouter_dossier_refuse_donne_un_texte_fixe_avec_son_geste(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    monkeypatch.setattr('routes.documents.dossier_upload_confine', _lever(ValueError(TEMOIN)))

    reponse = app_test.post('/documents/ajouter',
                            data={'type_entite': 'syndic', 'id_entite': 'SYN-FICTIF', 'type_document': 'Autre',
                                  'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    assert TEXTE_DOSSIER in _corps(reponse) and TEMOIN not in _corps(reponse)
    assert TEMOIN in caplog.text

def test_r3_documents_ajouter_dossier_refuse_par_la_vraie_garde(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())

    reponse = app_test.post('/documents/ajouter', data={'type_entite': 'syndic', 'id_entite': 'CON', 'type_document': 'Autre',
                                                        'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    assert TEXTE_DOSSIER in _corps(reponse)

def test_documents_ajouter_une_erreur_interne_d_une_autre_source_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    monkeypatch.setattr('routes.documents._documents_contexte', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    monkeypatch.setattr('routes.documents.dossier_upload_confine', lambda *a: None)
    monkeypatch.setattr('routes.documents.valider_liaison_document_locataire', lambda *a, **k: None)
    monkeypatch.setattr('routes.documents.valider_document_bail_unique_locataire', _lever(ValueError(TEMOIN)))
    reponse = app_test.post('/documents/ajouter',
                            data={'type_entite': 'locataire', 'id_entite': 'LOC-FICTIF', 'type_document': 'Bail'})
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

DOCUMENT_FICTIF = {'id_document': 'DOC-FICTIF', 'type_entite': 'bien', 'id_entite': 'BIEN-FICTIF', 'type_document': 'Autre',
                   'statut': 'Valide', 'archive': 0, 'numero_piece': '', 'montant_cents': None, 'date_emission': '',
                   'date_expiration': '', 'hash_md5': '', 'nom_fichier': 'fichier.pdf'}

def _poster_modification_document(app_test, monkeypatch, donnees, **remplacements):
    monkeypatch.setattr('routes.documents.get_document', lambda identifiant: dict(DOCUMENT_FICTIF))
    monkeypatch.setattr('routes.documents.get_biens_par_document', lambda identifiant: [])
    monkeypatch.setattr('routes.documents.get_locataires_par_document', lambda identifiant: [])
    monkeypatch.setattr('routes.documents._marqueurs_import_auto', lambda ids: {})
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    for nom, valeur in remplacements.items():
        monkeypatch.setattr('routes.documents.' + nom, valeur)
    return app_test.post('/documents/DOC-FICTIF/modifier', data=donnees)

def test_documents_modifier_un_refus_de_liaison_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _poster_modification_document(app_test, monkeypatch, {'locataires_lies': 'LOC-FICTIF'},
                                            valider_liaison_document_locataire=_lever(_refus_metier()))
    assert TEXTE_REFUS in _corps(reponse)

def test_documents_modifier_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _poster_modification_document(app_test, monkeypatch, {'locataires_lies': 'LOC-FICTIF'},
                                            valider_liaison_document_locataire=_lever(ValueError(TEMOIN)))
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

def test_documents_modifier_dossier_refuse_donne_un_texte_fixe_avec_sa_consigne(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    reponse = _poster_modification_document(
        app_test, monkeypatch, {'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')},
        dossier_upload_confine=_lever(ValueError(TEMOIN)))
    corps = _corps(reponse)
    assert TEMOIN not in corps
    assert ("Dossier documentaire non autorisé. Rattachez le document à un bien ou à une société avant d'y joindre un "
            "fichier (cochez un bien dans « Rattachements »).") in corps
    assert TEMOIN in caplog.text

def test_importer_formulaire_abort_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('routes.documents_import._contexte_import', _lever(_refus_metier()))
    reponse = app_test.get('/documents/importer')
    assert reponse.status_code == 400 and TEXTE_REFUS in _corps(reponse)

def test_importer_formulaire_abort_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    monkeypatch.setattr('routes.documents_import._contexte_import', _lever(ValueError(TEMOIN)))
    reponse = app_test.get('/documents/importer')
    assert reponse.status_code == 400
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

def _poster_analyse_carte(app_test, monkeypatch, exc):
    with app_test.session_transaction() as session:
        session['import_demande_JETON-FICTIF'] = {'origine': '', 'id_entite_source': '', 'etat': 'propre'}
    monkeypatch.setattr('routes.documents_import.est_carte_interne', lambda: True)
    monkeypatch.setattr('routes.documents_import.refus_carte_interne', lambda cle, action, message: 'CARTE:' + message)
    monkeypatch.setattr('routes.documents_import._contexte_import', _lever(exc))
    return app_test.post('/documents/importer/analyser', data={'import_demande': 'JETON-FICTIF'})

def test_importer_analyser_un_refus_garde_son_texte_a_l_ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _poster_analyse_carte(app_test, monkeypatch, _refus_metier())
    assert 'CARTE:' + TEXTE_REFUS in _corps(reponse)

def test_importer_analyser_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _poster_analyse_carte(app_test, monkeypatch, ValueError(TEMOIN))
    assert TEMOIN not in _corps(reponse) and 'CARTE:' + MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

def _lire_preview(app_test, monkeypatch, exc):
    with app_test.session_transaction() as session:
        session['import_ia_SESSION-FICTIVE'] = {'origine': '', 'id_entite_source': '', 'id_bien_prefer': ''}
    monkeypatch.setattr('routes.documents_import._locataires_pour_bien', lambda *a, **k: [])
    monkeypatch.setattr('routes.documents_import._contexte_import', _lever(exc))
    return app_test.get('/documents/importer/preview/SESSION-FICTIVE')

def test_importer_preview_abort_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _lire_preview(app_test, monkeypatch, _refus_metier())
    assert reponse.status_code == 400 and TEXTE_REFUS in _corps(reponse)

def test_importer_preview_abort_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _lire_preview(app_test, monkeypatch, ValueError(TEMOIN))
    assert reponse.status_code == 400
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

def _sauvegarder_import(app_test, monkeypatch, exc_contexte=None, exc_ecriture=None, donnees_en_plus=None):
    with app_test.session_transaction() as session:
        session['import_ia_SESSION-FICTIVE'] = {'origine': '', 'id_entite_source': '', 'comporte_ecart_bloquant': False}
    monkeypatch.setattr('routes.documents_import.documents_importer_preview', lambda *a, **k: _annonces_rendues())
    monkeypatch.setattr('routes.documents_import._contexte_import',
                        _lever(exc_contexte) if exc_contexte else (lambda *a, **k: None))
    if exc_ecriture:
        monkeypatch.setattr('routes.documents_import._executer_ecriture_document_import', _lever(exc_ecriture))
    return app_test.post('/documents/importer/sauvegarder',
                         data=dict({'id_session': 'SESSION-FICTIVE', 'id_bien': 'BIEN-FICTIF', 'type_document': 'autre'},
                                   **(donnees_en_plus or {})))

def test_importer_sauvegarder_contexte_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _sauvegarder_import(app_test, monkeypatch, exc_contexte=_refus_metier())
    assert TEXTE_REFUS in _corps(reponse)

def test_importer_sauvegarder_contexte_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    reponse = _sauvegarder_import(app_test, monkeypatch, exc_contexte=ValueError(TEMOIN))
    assert TEMOIN not in _corps(reponse) and MESSAGE_ERREUR_INTERNE in _corps(reponse)
    assert TEMOIN in caplog.text

def test_importer_sauvegarder_ecriture_un_refus_garde_son_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _sauvegarder_import(app_test, monkeypatch, exc_ecriture=_refus_metier())
    assert _annonces(app_test)[0] == TEXTE_REFUS

def test_importer_sauvegarder_ecriture_une_erreur_interne_donne_le_message_generique(app_test, monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    _sauvegarder_import(app_test, monkeypatch, exc_ecriture=ValueError(TEMOIN))
    assert _annonces(app_test)[0] == MESSAGE_ERREUR_INTERNE and TEMOIN not in ' '.join(_annonces(app_test))
    assert TEMOIN in caplog.text

@pytest.mark.parametrize('origine,source,attendu', [
    ('inconnue', '', "Origine d'import inconnue."),
    ('bien', '', "L'entité source de l'import est manquante ou incompatible."),
])
def test_contexte_import_leve_des_refus_metier_au_texte_inchange(app_test, origine, source, attendu):
    """Documentation retirée de la version publique."""
    from routes.documents_import import _contexte_import
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    with pytest.raises(RefusMetier) as info:
        _contexte_import(origine, source)
    assert message_pour_utilisateur(info.value) == attendu

def test_contexte_import_source_disparue_est_un_refus_metier(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.documents_import as module
    from services.refus_metier import RefusMetier
    monkeypatch.setattr(module, 'fetchone', lambda *a, **k: None)
    with pytest.raises(RefusMetier) as info:
        module._contexte_import('bien', 'BIEN-FICTIF')
    assert info.value.message_utilisateur == "L'entité source de l'import n'existe plus."

def test_ecriture_import_doublon_par_empreinte_est_un_refus_metier(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import routes.documents_import as module
    from services.refus_metier import RefusMetier
    monkeypatch.setattr(module, 'get_document_par_hash_md5', lambda empreinte: {'id_document': 'DOC-FICTIF'})
    with pytest.raises(RefusMetier) as info:
        module._executer_ecriture_document_import({'hash_md5': 'empreinte-fictive'}, 'BIEN-FICTIF', '', 'autre', '', '',
                                                  None, None, '')
    assert info.value.message_utilisateur == ("Ce document est deja en base (id : DOC-FICTIF). "
                                              "Import ignore pour eviter les doublons.")

def _deposer(monkeypatch, exc):
    from db import pieces_operations as po
    monkeypatch.setattr(po, 'get_db_context', _contexte({'ident': 'DEP-FICTIVE', 'jour': '2026-03-01'}))
    monkeypatch.setattr('helpers.save_uploaded_file', _lever(exc))
    return po.deposer_piece('depense', 'DEP-FICTIVE', types.SimpleNamespace(filename='fichier.pdf'))

def test_depot_de_piece_un_refus_de_sauvegarde_garde_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    with pytest.raises(po.DepotRefuse) as info:
        _deposer(monkeypatch, _refus_metier())
    assert str(info.value) == TEXTE_REFUS

def test_depot_de_piece_une_erreur_interne_donne_le_message_generique(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    from services.refus_metier import MESSAGE_ERREUR_INTERNE, message_pour_utilisateur
    with pytest.raises(po.DepotRefuse) as info:
        _deposer(monkeypatch, ValueError(TEMOIN))
    assert message_pour_utilisateur(info.value) == MESSAGE_ERREUR_INTERNE
    assert TEMOIN not in str(info.value) and TEMOIN in caplog.text

def _valider_entete(monkeypatch, exc):
    import db.factures_reparties as module
    monkeypatch.setattr('services.depense_document.valider_piece', _lever(exc))
    entete = {'id_societe_nommee': 'SOC-FICTIVE', 'id_societe_payeuse': ''}
    with pytest.raises(module._Retour) as info:
        module._valider_piece_entete(_Connexion(), {'id_document_principal': 'PJ-FICTIVE'}, entete,
                                     [{'id_societe': 'SOC-FICTIVE'}])
    return info.value

def test_facture_repartie_un_refus_de_piece_garde_son_texte(monkeypatch):
    """Documentation retirée de la version publique."""
    retour = _valider_entete(monkeypatch, _refus_metier())
    assert retour.statut == 'refus' and retour.message == TEXTE_REFUS

def test_facture_repartie_une_erreur_interne_donne_le_message_generique(monkeypatch, caplog):
    """Documentation retirée de la version publique."""
    from services.refus_metier import MESSAGE_ERREUR_INTERNE
    retour = _valider_entete(monkeypatch, ValueError(TEMOIN))
    assert retour.statut == 'refus' and retour.message == MESSAGE_ERREUR_INTERNE
    assert TEMOIN not in retour.message and TEMOIN in caplog.text

FONCTIONS = [
    ('routes/depenses.py', {'depense_ajouter', 'depense_modifier', 'depense_rattacher_bien', 'depense_travail_paye',
                            'piece_operation_deposer'}),
    ('routes/documents.py', {'documents_ajouter', 'documents_modifier'}),
    ('routes/documents_import.py', {'documents_importer_formulaire', 'documents_importer_analyser',
                                    'documents_importer_preview', 'documents_importer_sauvegarder'}),
    ('db/pieces_operations.py', {'deposer_piece'}),
    ('db/factures_reparties.py', {'_valider_piece_entete'}),
]

@pytest.mark.parametrize('fichier,fonctions', FONCTIONS)
def test_aucun_texte_d_exception_dans_les_reponses_des_sites(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _appels_str_de_l_exception(APP / fichier, fonctions) == []

@pytest.mark.parametrize('fichier,fonctions', [
    ('routes/depenses.py', {'depense_ajouter', 'depense_modifier', 'depense_rattacher_bien', 'depense_travail_paye'}),
    ('routes/documents.py', {'documents_ajouter'}),
    ('routes/documents_import.py', {'_contexte_import', '_executer_ecriture_document_import'}),
    ('services/depense_document.py', {'valider_piece'}),
])
def test_aucun_refus_du_bailleur_n_est_un_value_error_nu(fichier, fonctions):
    """Documentation retirée de la version publique."""
    assert _lever_raise_value_error(APP / fichier, fonctions) == []

def test_r1_un_nom_de_fichier_vide_apres_securisation_est_un_refus_metier_avec_son_geste(monkeypatch):
    """Documentation retirée de la version publique."""
    import helpers
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    monkeypatch.setattr(helpers, 'allowed_file', lambda nom: True)
    monkeypatch.setattr(helpers, 'secure_filename', lambda nom: '')
    fichier = types.SimpleNamespace(filename='piece-fictive.pdf')
    with pytest.raises(RefusMetier) as refus:
        helpers.save_uploaded_file(fichier, 'document', 'DOC-FICTIF')
    assert message_pour_utilisateur(refus.value) == ('Le nom du fichier est vide après sécurisation : renommez le fichier '
                                                     'avec des lettres ou des chiffres, puis recommencez.')

def _verifier_refus(exc, texte):
    """Documentation retirée de la version publique."""
    from services.refus_metier import RefusMetier, message_pour_utilisateur
    assert isinstance(exc, RefusMetier) and isinstance(exc, ValueError)
    assert message_pour_utilisateur(exc) == texte

@pytest.mark.parametrize('saisie,montant,texte', [
    ('abc', 1000, "La part TEOM « abc » n'est pas un montant lisible : saisissez-la en euros "
                  "(0 s'il n'y a pas de TEOM sur l'avis), ou laissez le champ vide."),
    ('-5', 1000, "La part TEOM ne peut pas être négative : saisissez 0 s'il n'y a pas de TEOM sur l'avis."),
])
def test_temoin_part_teom_illisible_ou_negative(saisie, montant, texte):
    """Documentation retirée de la version publique."""
    from db.depenses_teom import valider_part_teom
    with pytest.raises(ValueError) as info:
        valider_part_teom(saisie, montant)
    _verifier_refus(info.value, texte)

def test_temoin_part_teom_superieure_au_montant():
    """Documentation retirée de la version publique."""
    from db.depenses_teom import valider_part_teom
    from helpers import montant_fr
    with pytest.raises(ValueError) as info:
        valider_part_teom('20', 1000)
    _verifier_refus(info.value, f"La part TEOM ({montant_fr(2000)}) dépasse le montant de la dépense ({montant_fr(1000)}) : "
                                "saisissez la TEOM seule, telle qu'elle figure sur l'avis, sans les frais de gestion.")

def test_temoin_nature_des_travaux_inconnue():
    """Documentation retirée de la version publique."""
    from db.nature_travaux import lire_nature_du_formulaire
    with pytest.raises(ValueError) as info:
        lire_nature_du_formulaire({'nature_travaux': 'nature-inconnue-fictive'}, '')
    _verifier_refus(info.value, 'Nature des travaux inconnue : choisissez dans la liste.')

def _base_rattachement(regime):
    import sqlite3
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE societes (id_societe TEXT, regime_fiscal TEXT)')
    conn.execute('CREATE TABLE associes (id_associe TEXT, id_societe TEXT)')
    conn.execute("INSERT INTO societes VALUES ('SOC-FICTIVE', ?)", (regime,))
    return conn

V9 = "La TVA doit être inférieure au montant TTC."
V6 = "Choisissez un associé de cette société."
V10_TIERS = ("Une facture au nom d'un tiers ne donne aucune TVA déductible à la société (R-001) : "
             "videz le champ « Dont TVA déductible ».")
CAS_RATTACHEMENT = [

    ('l142', 'V11', "Une part de facture répartie ne porte ni date du service, ni payeur, ni TVA : "
                    "ces informations relèvent de la facture répartie.",
     {'date_service': '2026-01-01'}, 'IR', 1000, {'id_facture_repartie': 'FAC-FICTIVE-1'}, '', False),
    ('l152', 'V1', "Date du service illisible : saisissez une date (JJ/MM/AAAA).",
     {'date_service': 'abc'}, 'IR', 1000, None, '', False),
    ('l154', 'V2', "Indiquez d'abord le premier jour de la prestation.",
     {'fin_service': '2026-01-10'}, 'IR', 1000, None, '', False),
    ('l156', 'V3', "La fin de la prestation précède son début.",
     {'date_service': '2026-02-01', 'fin_service': '2026-01-10'}, 'IR', 1000, None, '', False),
    ('l161', 'V12', "Un impôt ou une taxe se rattache à sa date de mise en recouvrement : pas de période (R-028, R-106).",
     {'date_service': '2026-01-01', 'fin_service': '2026-01-31'}, 'IR', 1000, None, '', True),
    ('l174', 'V6', V6, {'paye_par_choix': 'autre'}, 'IR', 1000, None, '', False),
    ('l182', 'V4', "L'exploitant n'existe que pour le LMNP (entreprise individuelle) : dans une société, "
                   "choisissez l'associé qui a payé.",
     {'paye_par_choix': 'exploitant'}, 'IR', 1000, None, '', False),
    ('l186', 'V5', "Une entreprise individuelle n'a pas d'associé : choisissez « L'exploitant ou sa famille ».",
     {'paye_par_choix': 'associe:A-FICTIF'}, 'LMNP', 1000, None, '', False),
    ('l190', 'V6', V6, {'paye_par_choix': 'associe:A-INCONNU'}, 'IR', 1000, None, '', False),
    ('l194', 'V7', "Initiales de la personne qui a payé : à renseigner.",
     {'paye_par_choix': 'tiers', 'payeur_libelle': ''}, 'IR', 1000, None, '', False),
    ('l196', 'V8', "Une dépense payée hors banque ne se rapproche pas d'une ligne de la banque de la société.",
     {'paye_par_choix': 'exploitant'}, 'LMNP', 1000, None, 'LIGNE-FICTIVE', False),
    ('l203', 'V10', "Nom porté sur la facture inconnu : choisissez « la société », « un tiers » ou « non vérifié ».",
     {'facture_au_nom': 'inconnu'}, 'IR', 1000, None, '', False),
    ('l212', 'V9', V9, {}, 'IR', 500, {'montant_tva_deductible': 500}, '', False),
    ('l214', 'V9', V9, {'montant_tva_deductible': '6'}, 'IR', 500, None, '', False),
    ('l217', 'V10', V10_TIERS, {'montant_tva_deductible': '1', 'facture_au_nom': 'tiers'}, 'IR', 1000, None, '', False),
    ('l229', 'V9', "TVA déductible illisible : saisissez-la en euros, ou laissez le champ vide.",
     {'montant_tva_deductible': 'abc'}, 'IR', 1000, None, '', False),
    ('l231', 'V9', "La TVA ne peut pas être négative.", {'montant_tva_deductible': '-5'}, 'IR', 1000, None, '', False),
]

def _categorie_rangee_en_227():
    from database import CATEGORIES_DEPENSES
    from db.fiscal._commun import REGIME_BIC_IS, SORT_CASE, sort_categorie
    return next(c for c in CATEGORIES_DEPENSES if sort_categorie(c, REGIME_BIC_IS) == (SORT_CASE, '227'))

@pytest.mark.parametrize('cas', CAS_RATTACHEMENT, ids=[c[0] for c in CAS_RATTACHEMENT])
def test_temoin_rattachement_chaque_refus_garde_son_code_et_son_texte(app_test, cas):
    """Documentation retirée de la version publique."""
    from db.depenses_rattachement import RattachementInvalide, lire_saisie_rattachement
    _, code, texte, formulaire, regime, montant, existante, ligne, impot = cas
    categorie = _categorie_rangee_en_227() if impot else ''
    with pytest.raises(RattachementInvalide) as info:
        lire_saisie_rattachement(formulaire, montant, _base_rattachement(regime), 'SOC-FICTIVE', categorie,
                                 ligne, dep_existante=existante)
    assert info.value.code == code
    _verifier_refus(info.value, texte)

@pytest.mark.parametrize('fichier,texte', [
    (None, 'Aucun fichier choisi.'),
    (types.SimpleNamespace(filename='fichier.exe'), "Type de fichier non autorisé (PDF, image, Word, Excel ou texte)."),
])
def test_temoin_depot_de_piece_refus_ecrits_dans_deposer_piece(monkeypatch, fichier, texte):
    """Documentation retirée de la version publique."""
    from db import pieces_operations as po
    monkeypatch.setattr(po, 'get_db_context', _contexte({'ident': 'DEP-FICTIVE', 'jour': '2026-03-01'}))
    with pytest.raises(po.DepotRefuse) as info:
        po.deposer_piece('depense', 'DEP-FICTIVE', fichier)
    _verifier_refus(info.value, texte)

CAS_CONTEXTE = [

    ('l79', '', '', 'BIEN-FICTIF', '', {}, "Le bien ou le locataire sélectionné n'existe plus."),
    ('l81', '', '', 'BIEN-FICTIF', 'LOC-FICTIF',
     {'biens': {'id_bien': 'BIEN-FICTIF', 'id_societe': 'SOC-FICTIVE'}, 'locataires': {'id_bien_affecte': 'AUTRE-BIEN'}},
     "Le locataire sélectionné ne correspond pas au bien."),
    ('l83', 'bien', 'BIEN-FICTIF', 'AUTRE-BIEN', '', {'biens': {'id_bien': 'X', 'id_societe': 'S'}},
     "Le bien sélectionné ne correspond pas à la fiche source."),
    ('l86', 'locataire', 'LOC-FICTIF', '', 'AUTRE-LOC', {'locataires': {'id_bien_affecte': ''}},
     "La sélection ne correspond pas au locataire source."),
    ('l88', 'societe', 'SOC-FICTIVE', 'BIEN-FICTIF', '',
     {'societes': {'nom_societe': 'Societe fictive'}, 'biens': {'id_societe': 'AUTRE-SOC'}},
     "Le bien sélectionné n'appartient pas à la société source."),
]

@pytest.mark.parametrize('cas', CAS_CONTEXTE, ids=[c[0] for c in CAS_CONTEXTE])
def test_temoin_contexte_import_chaque_refus_garde_son_texte(app_test, monkeypatch, cas):
    """Documentation retirée de la version publique."""
    import routes.documents_import as module
    _, origine, source, bien, locataire, lignes, texte = cas

    def _lecture(sql, params=()):
        for table, ligne in lignes.items():
            if 'FROM ' + table + ' ' in sql:
                return ligne
        return None

    monkeypatch.setattr(module, 'fetchone', _lecture)
    with pytest.raises(ValueError) as info:
        module._contexte_import(origine, source, bien, locataire)
    _verifier_refus(info.value, texte)

TEXTE_TRAVAIL_INCONNU = "Ce travail n'existe pas ou est archivé."

def _inserer_depense(montant=1000, id_bien=''):
    import database
    database.execute("INSERT INTO depenses (id_depense, date_depense, montant, libelle, id_bien) VALUES (?, ?, ?, ?, ?)",
                     ('DEP-FICTIVE', '2026-03-01', montant, 'Libelle fictif', id_bien))

def _montant_en_base(libelle='Libelle fictif'):
    import database
    ligne = database.fetchone("SELECT montant FROM depenses WHERE libelle = ?", (libelle,))
    return None if ligne is None else ligne['montant']

def _preparer_route_depenses(monkeypatch):
    monkeypatch.setattr('routes.depenses.render_operations', _annonces_rendues)
    monkeypatch.setattr('routes.depenses._bien_appartient_societe', lambda *a: True)
    monkeypatch.setattr('routes.depenses.backup_db', lambda *a, **k: None)

def test_temoin_depense_modifier_depense_changee_depuis_son_ouverture(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    import database
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    ouverte = dict(database.get_depense('DEP-FICTIVE'), libelle='Autre libelle fictif')
    monkeypatch.setattr('routes.depenses.get_depense', lambda identifiant: dict(ouverte))
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=DONNEES_DEPENSE)
    assert 'La dépense a changé depuis son ouverture. Rechargez-la avant de réessayer.' in _corps(reponse)

def test_temoin_depense_modifier_lien_de_travail_refuse_avec_le_vrai_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, id_travaux='TRAV-INCONNU'))
    assert TEXTE_TRAVAIL_INCONNU in _corps(reponse)

def test_temoin_depense_travail_paye_refus_du_vrai_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_depense(id_bien='BIEN-FICTIF')
    _preparer_route_depenses(monkeypatch)
    app_test.post('/depenses/DEP-FICTIVE/travail-paye', data={'id_travaux': 'TRAV-INCONNU'})
    assert _annonces(app_test) == [TEXTE_TRAVAIL_INCONNU]

def test_temoin_documents_ajouter_refus_de_doublon_du_vrai_texte(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('db.doublons_depenses.doublons_de_document',
                        lambda *a, **k: [{'identique': True, 'id_document': 'DOC-EXISTANT', 'nom_affiche': 'Nom fictif'}])
    reponse = _poster_ajout_document(app_test, monkeypatch, {})
    assert ("Ce document est déjà enregistré : même type, même numéro de pièce et même fichier que « Nom fictif » "
            "(DOC-EXISTANT). Rien n'a été enregistré. Si c'est une autre pièce, corrigez le numéro.") in _corps(reponse)

def _texte_montant_illisible(saisie):
    return f"Montant illisible : « {saisie} » n'est pas un montant en euros ; saisissez par exemple 123,45."

def _centimes_du_document(numero):
    import database
    ligne = database.fetchone("SELECT montant_cents FROM documents WHERE numero_piece = ?", (numero,))
    return None if ligne is None else ligne['montant_cents']

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000)])
def test_documents_ajouter_lit_le_montant_comme_euros_to_cents_ou_none(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    numero = f'NUM-{centimes}'
    _poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': numero})
    assert _centimes_du_document(numero) == centimes

@pytest.mark.parametrize('saisie', ['douze', 'inf', '1e400'])
def test_documents_ajouter_refuse_un_montant_illisible_en_nommant_le_champ(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    reponse = _poster_ajout_document(app_test, monkeypatch, {'montant_euros': saisie, 'numero_piece': 'NUM-REFUS'})
    assert reponse.status_code == 400 and _texte_montant_illisible(saisie) in _corps(reponse)
    assert _centimes_du_document('NUM-REFUS') is None

@pytest.mark.parametrize('saisie', ['douze', 'inf', '1e400'])
def test_documents_modifier_refuse_un_montant_illisible_au_lieu_de_l_ecarter(app_test, monkeypatch, saisie):
    """Documentation retirée de la version publique."""
    reponse = _poster_modification_document(app_test, monkeypatch, {'montant_euros': saisie})
    assert reponse.status_code == 400 and _texte_montant_illisible(saisie) in _corps(reponse)

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000)])
def test_documents_modifier_accepte_un_montant_lisible(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    import database
    database.execute(
        "INSERT INTO documents (id_document, type_entite, id_entite, type_document, nom_fichier, date_emission, "
        "date_expiration, statut, notes, chemin_fichier, nom_affiche, montant_cents, numero_piece, hash_md5) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ('DOC-FICTIF', 'bien', 'BIEN-FICTIF', 'Autre', 'fichier.pdf', '', '', 'Valide', '', '', '', 5000, '', ''))
    monkeypatch.setattr('routes.documents._documents_formulaire', lambda *a, **k: _annonces_rendues())
    reponse = app_test.post('/documents/DOC-FICTIF/modifier', data={'montant_euros': saisie})
    assert 'Montant illisible' not in _corps(reponse) and reponse.status_code in (200, 302)
    assert database.fetchone("SELECT montant_cents FROM documents WHERE id_document = ?",
                             ('DOC-FICTIF',))['montant_cents'] == centimes

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000)])
def test_depense_ajouter_lit_le_montant_lisible(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    _preparer_route_depenses(monkeypatch)
    app_test.post('/depenses/ajouter', data=dict(DONNEES_DEPENSE, montant=saisie, libelle='Libelle montant ajout'))
    assert _montant_en_base('Libelle montant ajout') == centimes

def test_depense_ajouter_refuse_un_montant_illisible_en_nommant_le_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/ajouter', data=dict(DONNEES_DEPENSE, montant='douze', libelle='Libelle refus ajout'))
    assert _texte_montant_illisible('douze') in _corps(reponse)
    assert _montant_en_base('Libelle refus ajout') is None

def test_depense_ajouter_montant_vide_reste_requis(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/ajouter', data=dict(DONNEES_DEPENSE, montant='', libelle='Libelle vide ajout'))
    assert 'Le montant de la dépense est requis.' in _corps(reponse)
    assert _montant_en_base('Libelle vide ajout') is None

@pytest.mark.parametrize('saisie,centimes', [('12,50', 1250), ('1 200', 120000)])
def test_depense_modifier_lit_le_montant_lisible(app_test, monkeypatch, saisie, centimes):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, montant=saisie))
    assert _montant_en_base() == centimes

def test_depense_modifier_refuse_un_montant_illisible_au_lieu_d_ecrire_zero(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, montant='douze'))
    assert _texte_montant_illisible('douze') in _corps(reponse)
    assert _montant_en_base() == 1000

def test_r3_depense_modifier_montant_vide_est_requis(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    _inserer_depense()
    _preparer_route_depenses(monkeypatch)
    reponse = app_test.post('/depenses/DEP-FICTIVE/modifier', data=dict(DONNEES_DEPENSE, montant=''))
    assert 'Le montant de la dépense est requis.' in _corps(reponse) + ' '.join(_annonces(app_test))
    assert _montant_en_base() == 1000

TEXTE_NOM_VIDE = ('Le nom du fichier est vide après sécurisation : renommez le fichier avec des lettres ou des chiffres, '
                  'puis recommencez.')

def test_documents_ajouter_nom_de_fichier_vide_garde_son_texte_a_l_ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('helpers.secure_filename', lambda nom: '')
    reponse = _poster_ajout_document(app_test, monkeypatch, {'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    assert TEXTE_NOM_VIDE in _corps(reponse) and reponse.status_code == 400

def test_documents_modifier_nom_de_fichier_vide_garde_son_texte_a_l_ecran(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    monkeypatch.setattr('helpers.secure_filename', lambda nom: '')
    reponse = _poster_modification_document(app_test, monkeypatch, {'fichier': (io.BytesIO(b'contenu fictif'), 'fichier.pdf')})
    assert TEXTE_NOM_VIDE in _corps(reponse) and reponse.status_code == 400

def test_importer_sauvegarder_annee_illisible_est_refusee_en_nommant_le_champ(app_test, monkeypatch):
    """Documentation retirée de la version publique."""
    reponse = _sauvegarder_import(app_test, monkeypatch, donnees_en_plus={'annee_document': 'deux mille'})
    assert ("Année illisible : « deux mille » n'est pas une année ; saisissez l'année en chiffres, ou laissez le champ vide."
            in _corps(reponse))
